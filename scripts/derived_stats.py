from common import SWINGS

BASE_STAMINA_DAMAGE_MULT = 0.3;

def stamina_damage(damage: int, damage_type: str) -> float:
    damage_type = damage_type.lower()
    if  damage_type == "chop":
        return damage * BASE_STAMINA_DAMAGE_MULT * 1.1;
    elif damage_type == "blunt":
        return damage * BASE_STAMINA_DAMAGE_MULT * 1.25;
    elif damage_type == "cut":
        return damage * BASE_STAMINA_DAMAGE_MULT;

    raise Exception(f"Unknown damage type: {damage_type}")

def make_stamina_damage(weapon):
    damage_type = weapon["damageType"]

    def add_stamina_damage(attack, damage_type: str):
        if attack.get("damage", -1) < 0:
            # A missing damage value is not negative stamina damage.
            attack.pop("staminaDamage", None)
            return
        attack_damage_type = attack["damageTypeOverride"] if "damageTypeOverride" in attack else damage_type
        attack["staminaDamage"] = stamina_damage(attack["damage"], attack_damage_type)

    for attack, attack_data in weapon["attacks"].items():
        if attack == "average":
            # average attack is calculated later
            continue
        if attack in ["slash", "overhead", "stab"]:
            add_stamina_damage(attack_data.get("light", {}), damage_type)
            add_stamina_damage(attack_data.get("heavy", {}), damage_type)
        else:
            add_stamina_damage(attack_data, damage_type)


def swing_means(groups, fields):
    """Require three numeric terms per field. Keep the stored numeric -1 convention."""
    result = {}
    for field in fields:
        values = [group.get(field) for group in groups]
        if len(values) == 3 and all(type(v) in (int, float) for v in values):
            # Keep the snapshot's left-to-right rounding across Python versions.
            result[field] = (values[0] + values[1] + values[2]) / 3
    return result


def range_means(attacks):
    return swing_means([attacks.get(s, {}) for s in SWINGS], ("range", "altRange"))


def make_average_attack(weapon):
    attacks = weapon["attacks"]
    average = {}
    for strength in ("light", "heavy"):
        groups = [attacks[s][strength] for s in SWINGS]
        fields = (k for k in groups[0] if k not in ("cleaveOverride", "damageTypeOverride"))
        average[strength] = swing_means(groups, fields)
    average.update(range_means(attacks))
    attacks["average"] = average
    
