"""Read-only provenance and integrity checks for the checked-in weapon data."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

from common import LEGACY_ATTACKS, SWINGS
from derived_stats import stamina_damage
from field_catalog import FIELDS, annotate, catalog
from process_range_save import AttackStats, parse_weapon_attack

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "raw_data/AbilitiesOverride.json"
CONTEXT = "processed_data/ability-context.json"
RANGES = "processed_data/range-output.json"
BASELINE = "tests/data_fingerprints.json"
TIMES = {"holding", "windup", "release", "recovery", "combo", "riposte", "thwack"}
SUBSTITUTES = {"riposte": "Windup", "thwack": "Release"}
OVERRIDES = {"cleaveOverride", "damageTypeOverride"}
METADATA = {"name", "id", "aliases", "alises", "weaponTypes", "classes", "subclasses",
            "twoHanded", "damageType", "staminaDamageNegation"}


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys)


def inputs(root):
    paths = [root / name for name in (SOURCE, CONTEXT, RANGES)]
    paths.extend((root / "raw_data/range_test_iterations").glob("*.json"))
    paths.extend(p for p in (root / "src/weapons").glob("*.json") if p.name != "changelog.json")
    return {p.relative_to(root).as_posix(): read(p) for p in sorted(paths)}


def fingerprints(data):
    result = {}
    for path, obj in data.items():
        encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
        result[path] = hashlib.sha256(encoded.encode()).hexdigest()
    return result


def check_snapshot(data, expected):
    current = fingerprints(data)
    for path in sorted(expected.keys() | current.keys()):
        if current.get(path) != expected.get(path):
            state = "missing" if path not in current else "new" if path not in expected else "changed"
            raise ValueError(f"{state} snapshot file: {path}")


def lower_first(key):
    return key[0].lower() + key[1:]


def resolve(rows, key, field):
    """Replay the legacy ordering independently of the importer's merge."""
    kind = key.split(".")[1]
    prop = lower_first(field)
    steps = []

    def take(row, name):
        value = rows[row][name]
        steps.append({"row": row, "field": name, "raw": value})
        if lower_first(name) in TIMES and value != -1:
            value *= 1000
            steps.append({"operation": "CONVERTED", "ms": value})
        return value

    def select(row):
        value = take(row, field)
        other = SUBSTITUTES.get(prop)
        if lower_first(kind) in LEGACY_ATTACKS and value in (-1, 0) and other in rows[row]:
            steps.append({"operation": "FALLBACK", "field": other})
            value = take(row, other)
        return value

    value = select(key)
    default = "Default." + kind
    if value == -1 and field in rows.get(default, {}):
        steps.append({"operation": "DEFAULT_LOOKUP", "row": default})
        value = select(default)
        if value != -1:
            steps.append({"operation": "INHERITED"})
    if value in (-1, "-1"):
        steps.append({"operation": "UNRESOLVED"})
    return value, steps


def action_path(owner, kind):
    stem = re.sub(r"(?<!^)(?=[A-Z])", "_", owner.removeprefix("Weapon_")).lower()
    action = lower_first(kind)
    swing = action.removesuffix("Heavy")
    if swing in SWINGS:
        action = swing + (".light" if action == swing else ".heavy")
    return f"{stem}.attacks.{action}"


def parameters(obj, prefix):
    # Lists of labels and aliases are one catalog parameter each.
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from parameters(value, prefix + "." + key)
    else:
        yield prefix, obj


def trace(data):
    """Index each output once and reject unaccounted or conflicting values."""
    profiles = {Path(k).stem: v for k, v in data.items() if k.startswith("src/weapons/")}
    actual = dict(parameters(data[CONTEXT], "context"))
    for stem, profile in profiles.items():
        actual.update(parameters(profile, stem))
    records = {}

    def add(path, value, source, **details):
        if path in records:
            raise ValueError(f"multiple sources for {path}")
        if path not in actual:
            raise ValueError(f"missing field: {path}")
        target = actual[path]
        if value != target or isinstance(value, bool) != isinstance(target, bool):
            raise ValueError(f"{path}: expected {value!r}, found {target!r}")
        records[path] = dict(path=path, value=target, source=source, **details)

    rows = data[SOURCE][0]["Rows"]
    owners = {}
    for key, row in rows.items():
        parts = key.split(".")
        if len(parts) != 2 or parts[0] == "Default":
            group = {1: "roots", 2: "defaults"}.get(len(parts), "compound")
            for field, value in row.items():
                add(f"context.{group}.{key}.{field}", value, "RAW",
                    file=SOURCE, row=key, field=field)
            continue
        prefix = action_path(*parts)
        stem = prefix.split(".")[0]
        if owners.setdefault(stem, parts[0]) != parts[0]:
            raise ValueError(f"ambiguous filename: {stem}")
        for field in row:
            expected, steps = resolve(rows, key, field)
            add(prefix + "." + lower_first(field), expected, "RAW", file=SOURCE, steps=steps)

    trace_ranges(data, add)
    for stem, profile in profiles.items():
        if stem not in owners:
            raise ValueError(f"unmatched profile: {stem}")
        for key in profile.keys() & METADATA:
            if key == "name":
                add(stem + ".name", profile[key], "LABEL", owner=owners[stem],
                    rule="adapt_name", file="scripts/ingest-abilities-override.py")
            else:
                add(stem + "." + key, profile[key], "CURATED", file="src/weapons/" + stem + ".json")
        trace_derived(stem, profile, add)
    extra = actual.keys() - records.keys()
    if extra:
        raise ValueError(f"untraced field: {min(extra)}")
    return records


def trace_ranges(data, add):
    samples = defaultdict(list)
    for path, obj in data.items():
        if not path.startswith("raw_data/range_test_iterations/"):
            continue
        for key, prop in obj["properties"]["WeaponData"]["str_props"].items():
            pair = parse_weapon_attack(key)
            if not pair:
                raise ValueError(f"invalid measurement: {key}")
            samples[pair].append({"file": path, "key": key, "raw": prop["value"]})

    processed = data[RANGES]["rangeData"]
    if set(samples) != {(name, attack) for name, group in processed.items() for attack in group}:
        raise ValueError("measurement groups differ from range-output.json")
    for (name, attack), points in samples.items():
        stats = AttackStats([p["raw"] for p in points]).to_dict()
        if stats != processed[name][attack]:
            raise ValueError(f"range statistics differ: {name} / {attack}")
        stem = name.lower().replace(" ", "_")
        swing = attack.removeprefix("Alt").strip().lower()
        prop = "altRange" if attack.startswith("Alt") else "range"
        add(f"{stem}.attacks.{swing}.{prop}", stats["averageRangeMeasurement"], "MEASURED",
            samples=points, via=[RANGES, name, attack, "averageRangeMeasurement"])


def trace_derived(stem, profile, add):
    attacks = profile["attacks"]
    prefix = stem + ".attacks."
    for action, group in attacks.items():
        if action == "average":
            continue
        variants = [("", group)]
        if action in SWINGS:
            variants = [("." + t, group[t]) for t in ("light", "heavy") if t in group]
        for suffix, item in variants:
            path = prefix + action + suffix
            for key in item.keys() & OVERRIDES:
                add(path + "." + key, item[key], "CURATED", file="src/weapons/" + stem + ".json")
            if "id" in profile and "damageType" in profile and item.get("damage", -1) >= 0:
                dtype = item.get("damageTypeOverride", profile["damageType"])
                origin = path + ".damageTypeOverride" if "damageTypeOverride" in item else stem + ".damageType"
                add(path + ".staminaDamage", stamina_damage(item["damage"], dtype), "DERIVED",
                    rule="stamina_damage", inputs=[path + ".damage", origin])

    if not all(attacks.get(s, {}).get(t) for s in SWINGS for t in ("light", "heavy")):
        # A merge can retain older summaries even when a fresh export lacks a swing.
        if "average" in attacks:
            for path, value in parameters(attacks["average"], prefix + "average"):
                add(path, value, "RETAINED", file="src/weapons/" + stem + ".json",
                    reason="incomplete swing inputs")
        return
    # Reproduce existing averages, including sentinels, without interpreting flags.
    groups = {s: dict(parameters(attacks[s], "")) for s in SWINGS}
    for key in groups["slash"]:
        if key.split(".")[-1] in OVERRIDES:
            continue
        values = [groups[s].get(key) for s in SWINGS]
        if any(type(value) not in (int, float) for value in values):
            continue
        add(prefix + "average" + key, (values[0] + values[1] + values[2]) / len(values), "DERIVED",
            rule="mean", inputs=[prefix + s + key for s in SWINGS], minusOneCount=values.count(-1))


def inheritance(rows, record):
    """Explain the selected source using the audited trace, without applying defaults again."""
    steps = record["steps"]
    first = steps[0]
    selected = next(step for step in reversed(steps) if "raw" in step)
    field = first["field"]
    default = "Default." + first["row"].split(".")[1]
    lookup = any(step.get("operation") == "DEFAULT_LOOKUP" for step in steps)
    substituted = selected["field"] != field

    if lookup:
        if record["value"] in (-1, "-1"):
            outcome = "default_marker"
        else:
            outcome = "default_fallback" if substituted else "default"
    elif record["value"] == "-1":
        outcome = "text_marker"
    elif record["value"] == -1:
        outcome = "missing_default_row" if default not in rows else "missing_default_field"
    else:
        outcome = "local_fallback" if substituted else "direct"

    return {"outcome": outcome, "selectedRow": selected["row"], "selectedField": selected["field"],
            "defaultRow": default, "lookup": lookup}


def inheritance_summary(rows, records):
    """Count each direct field once, even when both rows used a timing fallback."""
    actions = Counter()
    defaults = set()
    for key in rows:
        if key.count(".") != 1:
            continue
        owner, kind = key.split(".")
        if owner == "Default":
            defaults.add(kind)
        else:
            actions[kind] += 1

    totals = Counter()
    by_action = defaultdict(Counter)
    by_field = defaultdict(Counter)
    for record in records.values():
        if "steps" not in record:
            continue
        origin = record["steps"][0]
        kind = origin["row"].split(".")[1]
        outcome = inheritance(rows, record)["outcome"]
        totals[outcome] += 1
        by_action[kind][outcome] += 1
        by_field[origin["field"]][outcome] += 1

    return {"directRows": sum(actions.values()), "directFields": sum(totals.values()),
            "actionsWithoutDefault": {k: actions[k] for k in actions.keys() - defaults},
            "defaultsWithoutAction": sorted(defaults - actions.keys()),
            "outcomes": totals, "byAction": by_action, "byField": by_field}


def calculation(records, record):
    """Keep the stored value visible even when a quantitative mean is withheld."""
    if record["source"] == "RETAINED":
        return {"status": "retained", "result": None}
    values = [records[key]["value"] for key in record["inputs"]]
    if record["rule"] == "stamina_damage":
        return {"status": "stamina_estimate", "inputValues": values, "result": record["value"]}

    name = record["path"].rsplit(".", 1)[1]
    indicator = FIELDS[name].kind in ("numeric_flag", "possible_flag")
    count = record["minusOneCount"]
    if count:
        status = "all_markers" if count == len(values) else "mixed_markers"
    else:
        status = "indicator" if indicator else "complete_mean"
    return {"status": status, "inputValues": values, "indicator": indicator,
            "result": record["value"] if status == "complete_mean" else None}


def calculation_summary(records):
    totals = Counter()
    mixed = Counter()
    retained = Counter()
    stamina = Counter()
    for record in records.values():
        if record["source"] not in ("DERIVED", "RETAINED"):
            continue
        info = calculation(records, record)
        status = info["status"]
        totals[status] += 1
        if status == "mixed_markers":
            mixed[record["path"].rsplit(".", 1)[1]] += 1
        elif status == "retained":
            retained[record["path"].split(".", 1)[0]] += 1
        elif status == "stamina_estimate":
            stamina[info["inputValues"][1]] += 1
    return {"outcomes": totals, "mixedByField": mixed, "retainedByProfile": retained,
            "staminaByDamageType": stamina}


def summary(records):
    sources = Counter(r["source"] for r in records.values())
    operations = Counter()
    for record in records.values():
        operations.update({s["operation"] for s in record.get("steps", []) if "operation" in s})
    return {"fields": len(records), "sources": sources, "fieldsWithOperation": operations,
            "meansIncludingMinusOne": sum(r.get("minusOneCount", 0) > 0 for r in records.values()),
            "meansMixingMinusOne": sum(0 < r.get("minusOneCount", 0) < 3 for r in records.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--field", help="Exact field path, e.g. longsword.attacks.jab.release")
    group.add_argument("--jsonl", action="store_true", help="Emit one JSON object per parameter")
    group.add_argument("--fingerprints", action="store_true", help="Print candidate hashes for review")
    group.add_argument("--catalog", action="store_true", help="Show field definitions and token counts")
    parser.add_argument("--classify", action="store_true", help="Annotate --field or --jsonl output")
    parser.add_argument("--inheritance", action="store_true",
                        help="Summarize default resolution or annotate --field or --jsonl output")
    parser.add_argument("--calculations", action="store_true",
                        help="Summarize derived values or annotate --field or --jsonl output")
    args = parser.parse_args()
    if args.calculations and (args.catalog or args.fingerprints):
        parser.error("--calculations cannot be combined with --catalog or --fingerprints")
    if args.calculations and args.inheritance and not (args.jsonl or args.field is not None):
        parser.error("combine --calculations and --inheritance only with --field or --jsonl")
    if args.inheritance and (args.catalog or args.fingerprints):
        parser.error("--inheritance cannot be combined with --catalog or --fingerprints")
    if args.classify and not (args.jsonl or args.field is not None):
        parser.error("--classify requires --field or --jsonl")
    try:
        data = inputs(ROOT)
        records = trace(data)
        if args.fingerprints:
            print(json.dumps(fingerprints(data), sort_keys=True, indent=2))
            return 0
        check_snapshot(data, read(ROOT / BASELINE))
        rows = data[SOURCE][0]["Rows"]

        def report(record):
            if args.inheritance and "steps" in record:
                record = dict(record, inheritance=inheritance(rows, record))
            if args.calculations and record["source"] in ("DERIVED", "RETAINED"):
                record = dict(record, calculation=calculation(records, record))
            return annotate(record) if args.classify else record

        if args.catalog:
            print(json.dumps(catalog(rows, records), indent=2, sort_keys=True))
        elif args.jsonl:
            for key in sorted(records):
                print(json.dumps(report(records[key]), sort_keys=True))
        elif args.field is not None:
            if args.field not in records:
                raise ValueError(f"unknown field: {args.field}")
            print(json.dumps(report(records[args.field]), indent=2))
        elif args.inheritance:
            print(json.dumps(inheritance_summary(rows, records), sort_keys=True, indent=2))
        elif args.calculations:
            print(json.dumps(calculation_summary(records), sort_keys=True, indent=2))
        else:
            print(json.dumps(summary(records), sort_keys=True, indent=2))
        return 0
    except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError) as error:
        print(f"Audit failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
