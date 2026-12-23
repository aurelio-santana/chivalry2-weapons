"""Field definitions and observational labels for the read-only data audit."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    kind: str
    json_type: str
    profile_unit: str
    basis: str
    raw_unit: str = "not_applicable"
    candidate_unit: str = ""


# Units describe the storage convention. They do not establish runtime behavior.
TIMING = Spec("duration", "number", "ms", "importer", "s")
POSSIBLE_TIME = Spec("possible_duration", "number", "unknown", "inferred", "unknown", "s")
TURN = Spec("turn_strength", "number", "unknown", "unspecified", "unknown")
PERCENT = Spec("percentage", "number", "unknown", "scale_unspecified", "unknown")
FLAG = Spec("numeric_flag", "number", "not_applicable", "observed", "not_applicable")
DIRECTION = Spec("direction", "string", "not_applicable", "observed")
RANGE = Spec("distance", "number", "cm", "measurement_protocol", "cm")
TEXT = Spec("label", "string", "not_applicable", "catalog")
LABELS = Spec("labels", "array", "not_applicable", "catalog")
BOOLEAN = Spec("boolean", "boolean", "not_applicable", "catalog")

ABILITY_FIELDS = {
    "holding": TIMING,
    "windup": TIMING,
    "release": TIMING,
    "recovery": TIMING,
    "combo": TIMING,
    "riposte": TIMING,
    "feint": POSSIBLE_TIME,
    "thwack": TIMING,
    "hitSuccess": POSSIBLE_TIME,
    "blocked": POSSIBLE_TIME,
    "worldHit": POSSIBLE_TIME,
    "damage": Spec("damage", "number", "HP", "comparison_model", "HP"),
    "staminaCost": Spec("cost", "number", "stamina", "field_name", "stamina"),
    "playRate": Spec("rate", "number", "multiplier", "field_name", "multiplier"),
    "drawStrength": Spec("strength", "number", "unknown", "unspecified", "unknown"),
    "worldHitStartPercentage": PERCENT,
    "worldHitStopPercentage": PERCENT,
    "turnLimitStrength": TURN,
    "verticalTurnLimitStrength": TURN,
    "reverseTurnLimitStrength": TURN,
    "thwackOnHit": FLAG,
    "hitSuccessOnHit": FLAG,
    "direction": DIRECTION,
    "altDirection": DIRECTION,
    "cooldown": POSSIBLE_TIME,
    "weaponTipCheckReverse": FLAG,
    "weaponTipCheckReverseAlt": FLAG,
    "weaponTipCheckDisable": FLAG,
    "comboFromBlocked": Spec("possible_flag", "number", "unknown", "inferred", "unknown"),
}

FIELDS = {
    **ABILITY_FIELDS,
    "range": RANGE,
    "altRange": RANGE,
    "staminaDamage": Spec("damage", "number", "stamina", "comparison_model"),
    "staminaDamageNegation": Spec("reduction", "number", "percent", "comparison_model"),
    "id": Spec("identifier", "string", "not_applicable", "catalog"),
    "name": TEXT,
    "aliases": LABELS,
    "alises": LABELS,  # Preserve the key as stored.
    "weaponTypes": LABELS,
    "classes": LABELS,
    "subclasses": LABELS,
    "damageType": TEXT,
    "damageTypeOverride": TEXT,
    "twoHanded": BOOLEAN,
    "cleaveOverride": BOOLEAN,
}


def field_name(name):
    return name[0].lower() + name[1:]


def literal(value):
    """Describe the actual JSON token before making any numeric comparison."""
    if value is None:
        return "null", "null"
    if isinstance(value, bool):
        return "boolean", "true" if value else "false"
    if isinstance(value, str):
        return "string", {"-1": "text_minus_one", "None": "text_none"}.get(value, "text")
    if isinstance(value, (float, int)):
        return "number", {-1: "numeric_minus_one", 0: "zero", 1: "one"}.get(value, "number")
    if isinstance(value, list):
        return "array", "list" if value else "empty_list"
    raise ValueError(f"unsupported parameter type: {type(value).__name__}")


def describe(name, value, layer):
    spec = FIELDS.get(name)
    if spec is None:
        raise ValueError(f"unclassified field: {name}")
    actual, token = literal(value)
    unit = spec.raw_unit if layer in ("input", "context") else spec.profile_unit
    result = {"field": name, "layer": layer, "kind": spec.kind, "basis": spec.basis,
              "jsonType": actual, "literal": token, "unit": unit}
    if layer == "retained":
        result.update(unit="unknown", basis="retained")
    elif actual != spec.json_type:
        result.update(unit="unknown", basis="unexpected_type")
    elif token in ("numeric_minus_one", "text_minus_one", "null"):
        result["unit"] = "not_applicable"
    elif spec.candidate_unit:
        result["candidateUnit"] = spec.candidate_unit
    return result


def classification(record):
    path = record["path"]
    name = field_name(path.rsplit(".", 1)[1])
    if path.startswith("context."):
        layer = "context"
    elif record["source"] == "RETAINED":
        layer = "retained"
    elif record.get("rule") == "mean":
        layer = "mean"
    else:
        layer = "profile"
    info = describe(name, record["value"], layer)
    if layer == "mean":
        # A numeric aggregate of indicators is not itself a switch.
        info["minusOneInputs"] = record["minusOneCount"]
        info["kind"] = "mean_of_" + info["kind"]
    return info


def annotate(record):
    """Annotate a copy. Keep both the original inputs and the operation order."""
    result = dict(record, classification=classification(record))
    if "steps" in record:
        steps = []
        for step in record["steps"]:
            if "raw" in step:
                raw = describe(field_name(step["field"]), step["raw"], "input")
                step = dict(step, classification=raw)
            steps.append(step)
        result["steps"] = steps
    return result


def catalog(rows, records):
    """Separate observations in the source table from the processed outputs."""
    stats = {name: {} for name in FIELDS}

    def count(info):
        group = stats[info["field"]].setdefault(info["layer"], Counter())
        group[info["literal"]] += 1

    for row in rows.values():
        for field, value in row.items():
            name = field_name(field)
            if name not in ABILITY_FIELDS:
                raise ValueError(f"unclassified ability field: {field}")
            count(describe(name, value, "input"))
    for record in records.values():
        count(classification(record))

    result = {}
    for name, spec in FIELDS.items():
        item = dict(kind=spec.kind, jsonType=spec.json_type, basis=spec.basis,
                    rawUnit=spec.raw_unit, profileUnit=spec.profile_unit)
        if spec.candidate_unit:
            item["candidateUnit"] = spec.candidate_unit
        item["observations"] = stats[name]
        result[name] = item
    return result
