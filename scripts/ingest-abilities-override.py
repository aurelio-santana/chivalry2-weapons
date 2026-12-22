import json
import re
import sys
import os
from collections.abc import Mapping
import argparse

from pathlib import Path
from common import LEGACY_ATTACKS, SWINGS
from derived_stats import make_average_attack, make_stamina_damage

def seconds_to_millis(n):
    return n * 1000 if n != -1 else -1

WEAPON_NAME_OVERRIDES = {
    "Longsword_Argon_Citadel": "Argon's Sword",
    "Greatsword_Malric": "Lion's Bane",
    "Carryable_Candelabra": "Candelabra",
}

def adapt_name(name: str) -> str:
    """Adapt weapon name to match the JSON file name."""
    return WEAPON_NAME_OVERRIDES[name] if name in WEAPON_NAME_OVERRIDES else pascal_to_space(name)

STAT_TRANSFORMS = {
    "windup": seconds_to_millis,
    "release": seconds_to_millis,
    "recovery": seconds_to_millis,
    "combo": seconds_to_millis,
    "holding": seconds_to_millis,
    "thwack": seconds_to_millis,
    "riposte": seconds_to_millis,
}

# When the stats on the left are undefined (-1 or 0), they should fall back to the stat on the right.
STAT_FALLBACKS = {
    "riposte": "windup",
    "thwack": "release"
}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input_json", required=True, help="Path to the input JSON file")
    parser.add_argument("-o", "--output_dir", required=True, help="Path to the output directory")
    parser.add_argument("-c", "--changelog_location", required=True, help="Text changelog path")
    parser.add_argument("--context", type=Path,
                        help="Raw roots, global defaults and compound rows (default: beside changelog)")
    args = parser.parse_args()
    rows = fetch_data(args.input_json)[0]["Rows"]
    weapons, context = collect_abilities(rows)
    context_path = args.context or Path(args.changelog_location).with_name("ability-context.json")
    context_path.parent.mkdir(parents=True, exist_ok=True)
    write_to_file(list(weapons.values()), args.output_dir, args.changelog_location)
    context_path.write_text(json.dumps(context, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def lowercase_first_char(in_str):
    return in_str[0].lower() + in_str[1:]


def fetch_data(path):
    with open(path, encoding="utf-8-sig") as user_file:
        return json.load(user_file)


def collect_abilities(rows):
    """Keep every row. Only direct owner.action rows belong in a weapon's attacks."""
    weapons = {}
    context = {"roots": {}, "defaults": {}, "compound": {}}
    owners = {}
    for key, raw in rows.items():
        parts = key.split(".")
        if len(parts) == 1:
            context["roots"][key] = raw
            continue
        if len(parts) > 2:
            # The meaning of the third segment is unknown. Never overwrite a direct row.
            context["compound"][key] = raw
            continue
        owner, kind = parts
        if owner == "Default":
            context["defaults"][key] = raw
            continue
        if not re.fullmatch(r"[A-Za-z0-9_]+", owner) or not kind:
            raise ValueError(f"Invalid ability key: {key}")
        name = owner.removeprefix("Weapon_")
        filename = pascal_to_camel(name)
        if not name or owners.setdefault(filename, owner) != owner:
            raise ValueError(f"Ambiguous weapon filename for {key}")
        weapon = weapons.setdefault(name, {"name": name, "attacks": {}})
        attacks = weapon["attacks"]
        ability = lowercase_first_char(kind)
        defaults = rows.get("Default." + kind, {})
        legacy = ability in LEGACY_ATTACKS
        item = transform(raw, legacy)
        fallback = transform(defaults, legacy)
        for field, value in item.items():
            if value == -1 and field in fallback:
                item[field] = fallback[field]

        swing = ability.removesuffix("Heavy")
        if swing in SWINGS:
            group = attacks.setdefault(swing, {})
            strength = "light" if ability == swing else "heavy"
            if strength in group:
                raise ValueError(f"Duplicate swing: {key}")
            group[strength] = item
        else:
            if ability == "average" or ability in attacks:
                raise ValueError(f"Reserved or duplicate ability: {key}")
            attacks[ability] = item
    return weapons, context


def transform(row, legacy):
    item = {lowercase_first_char(key): value for key, value in row.items()}
    for field, convert in STAT_TRANSFORMS.items():
        if field in item:
            item[field] = convert(item[field])
    # Preserve upstream substitutions only for the ten original attack kinds.
    if legacy:
        for field, source in STAT_FALLBACKS.items():
            if field in item and item[field] in (-1, 0) and source in item:
                item[field] = item[source]
    return item


def derive_stats(weapon):
    attacks = weapon["attacks"]
    if "id" in weapon and "damageType" in weapon:
        make_stamina_damage(weapon)
    if all(attacks.get(s, {}).get(t) for s in SWINGS for t in ("light", "heavy")):
        make_average_attack(weapon)


def write_to_file(data, foldername, changelog_location):
    try:
        if not os.path.exists(foldername):
            os.mkdir(foldername)

        changelog = {}
        for weapon in data:
            path = foldername + "/" + pascal_to_camel(weapon["name"]) + ".json"
            weapon["name"] = adapt_name(weapon["name"])
            exists = os.path.isfile(path)
            existing_data = {}
            if exists:
                existing_data = fetch_data(path)

            changes, merged = deep_merge(weapon["name"], existing_data, weapon)
            derive_stats(merged)
            if changes:
                changelog[weapon["name"]] = changes
            Path(path).write_text(json.dumps(merged, indent=2), encoding="utf-8")

        for (name, changes) in changelog.items():
            for change in changes:
                full_path = name + "." + '.'.join(change['path'])
		
                print(full_path + ": " + str(change['old']) + " -> " + str(change['new']))
        
        changelog_text = ""
        for (name, changes) in changelog.items():
            changelog_text += name + ":\n"
            for change in changes:
                new_string = str(change['new']) if not isinstance(change['new'], dict) else json.dumps(change['new'], indent=12)
                changelog_text += "\t" + '.'.join(change['path']) + ": " + str(change['old']) + " -> " + new_string + "\n"

        with open(changelog_location, "w", encoding="utf-8") as changelog_file:
            changelog_file.write(changelog_text)

    except IOError as e:
        print(e)
        sys.exit("Unable to write to JSON file!")


def pascal_to_camel(s):
    return re.sub(r'(?<!^)(?=[A-Z])', '_', s).lower()

def pascal_to_space(s):
    return re.sub(r'(?<!^)(?=[A-Z])', ' ', s).replace("  ", " ")

def deep_merge(name, dict1, dict2, path=None):
    "Deeply merge two dictionaries and print out the differences."

    changes = []

    if path is None: 
        path = []

    for key in dict2:
        value = dict2[key]
        if key in dict1:
            if isinstance(dict1[key], Mapping) and isinstance(value, Mapping):
                (new_changes, _) = deep_merge(name, dict1[key], value, path + [str(key)])
                changes += new_changes
            else: 
                if dict1[key] == value:
                    pass # same leaf value
                else:
                    changes.append({'path': path + [key], 'old': dict1[key], 'new': value})
                    dict1[key] = value
        else:
            changes.append({'path': path + [key], 'old': None, 'new': value})
            dict1[key] = value
    return (changes, dict1)

if __name__ == '__main__':
    main()

