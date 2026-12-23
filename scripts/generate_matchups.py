import json
import argparse
import os
import copy
from typing import Callable

from common import LEGACY_ATTACKS, write_dicts_to_csv

# slashHeavy, stabHeavy, and overheadHeavy get filtered out, because after processing they are nested under the heavy key
VALID_PROCESSED_ATTACKS = [name for name in LEGACY_ATTACKS if not name.endswith("Heavy")]

MATCHUP_STAT_WEIGHTS = {
    # Riposte replaces windup when riposting. 
    "windup": -0.125, "riposte": -0.125, 
    "release": 0.25, 
    "recovery": -0.25, 
    "combo": -0.25, 

    "damage": 1, 

    "staminaDamage": 1, 

    "range": 1, 
    "altRange": 1 
}


MATCHUP_ATTACK_WEIGHTS = {
    "average": 0,
    "slash": 1,
    "overhead": 1,
    "stab": 1,
    "special": 0,
    "sprintAttack": 0,
    "sprintCharge": 0,
    "throw": 0,
}

HEAVY_WEIGHT = 1
LIGHT_WEIGHT = 1

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-w", "--weapons_dir", required=True, help="Path to the weapons directory")
    parser.add_argument("-o", "--output", required=True, help="Where to put the file")
    parser.add_argument("--legacy-damage", action="store_true",
                        help="Reproduce the old Slash check and ignore damage type overrides")
    args = parser.parse_args()
    
    weapons_location = args.weapons_dir + "/" if args.weapons_dir[-1] != "/" else args.weapons_dir
    output_file_path = args.output

    weapons = []
    weapons_files = os.listdir(weapons_location)
    for weapon_file in weapons_files:
        if weapon_file[-5:] != ".json":
            continue

        with open(weapons_location + weapon_file, "r") as f:
            weapons.append(json.load(f))
    
    matchups = calculate_matchups(weapons, legacy_damage=args.legacy_damage)
    write_dicts_to_csv(matchups, output_file_path, ["name"] + list(map(lambda r: r["name"], matchups)) + ["average_matchup", "winning_matchups", "losing_matchups", "tied_matchups"])


def calculate_matchups(weapons, *, legacy_damage=False):
    weapons = list(filter(lambda w : "id" in w, weapons))
    matchups = []
    for weapon in weapons:
        current_matchups = {}
        current_matchups["name"] = weapon["name"]
        for other_weapon in weapons:
            current_matchups[other_weapon["name"]] = calculate_matchup(
                weapon, other_weapon, legacy_damage=legacy_damage)

        matchup_numbers = [v for k, v in current_matchups.items() if type(v) in [int, float]]

        current_matchups["winning_matchups"] = len([v for v in matchup_numbers if v > 0.01])
        current_matchups["losing_matchups"] = len([v for v in matchup_numbers if v < -0.01])
        current_matchups["tied_matchups"] = len(weapons) - current_matchups["winning_matchups"] - current_matchups["losing_matchups"]
        current_matchups["average_matchup"] = sum(matchup_numbers) / len(matchup_numbers);

        matchups.append(current_matchups)
    
    matchups.sort(key=lambda x: x["average_matchup"], reverse=True)
    return matchups

def calculate_matchup(weapon, other_weapon, *, legacy_damage=False):
    matchup = 0
    
    # We're about to mutate the weapon dicts, so we need to copy them first
    weapon = copy.deepcopy(weapon)
    other_weapon = copy.deepcopy(other_weapon)

    calculate_damage_output(weapon, legacy_damage=legacy_damage)
    calculate_damage_output(other_weapon, legacy_damage=legacy_damage)
    calculate_stamina_damage_output(weapon, other_weapon)

    for attack_name in VALID_PROCESSED_ATTACKS:
        if not MATCHUP_ATTACK_WEIGHTS[attack_name]:
            continue
        attack = weapon["attacks"][attack_name]
        other_attack = other_weapon["attacks"][attack_name]
        matchup += calculate_matchup_stats(weapon, other_weapon, attack_name, attack, other_attack)
    return matchup

def calculate_matchup_stats(weapon, other_weapon, attack_name, source_weapon_attack, other_weapon_attack):
    if attack_name not in VALID_PROCESSED_ATTACKS or MATCHUP_ATTACK_WEIGHTS[attack_name] == 0:
        return 0
    
    matchup = 0

    attack_weight = MATCHUP_ATTACK_WEIGHTS[attack_name]

    if attack_name in ["slash", "overhead", "stab", "average"]:
        matchup += calculate_matchup_winner(
            attack_weight * MATCHUP_STAT_WEIGHTS["range"], 
            source_weapon_attack["range"], 
            other_weapon_attack["range"]
        ) 
        
        matchup += calculate_matchup_winner(
            attack_weight * MATCHUP_STAT_WEIGHTS["altRange"], 
            source_weapon_attack["altRange"], 
            other_weapon_attack["altRange"]
        )
        
        for stat in MATCHUP_STAT_WEIGHTS:
            other_value = other_weapon_attack["light"].get(stat, 0)
            value = source_weapon_attack["light"].get(stat, 0)
            weight = attack_weight * MATCHUP_STAT_WEIGHTS[stat] * LIGHT_WEIGHT
            matchup += calculate_matchup_winner(weight, value, other_value)

        for stat in MATCHUP_STAT_WEIGHTS:
            other_value = other_weapon_attack["heavy"].get(stat, 0)
            value = source_weapon_attack["heavy"].get(stat, 0)
            weight = attack_weight * MATCHUP_STAT_WEIGHTS[stat] * HEAVY_WEIGHT
            matchup += calculate_matchup_winner(weight, value, other_value)

        

    else:
        for stat in MATCHUP_STAT_WEIGHTS:
            other_value = other_weapon_attack.get(stat, 0)
            value = source_weapon_attack.get(stat, 0)
            weight = attack_weight * MATCHUP_STAT_WEIGHTS[stat]
            matchup += calculate_matchup_winner(weight, value, other_value)

    return matchup

def calculate_matchup_winner(weight, a, b):
    if a > b:
        return weight
    elif a < b:
        return -weight
    else:
        return 0

# Equal weights for Archer, Vanguard, Footman and Knight in src/all_targets.ts.
AVERAGE_DAMAGE_MULTIPLIERS = {
    "Cut": 1,
    "Chop": (1 + 1 + 1.175 + 1.25) / 4,
    "Blunt": (1 + 1 + 1.35 + 1.5) / 4,
}


def calculate_damage_output(weapon, *, legacy_damage=False):
    def scale(attack):
        kind = weapon["damageType"]
        if legacy_damage:
            multiplier = {"Blunt": 1.2125, "Slash": 1.10625}.get(kind, 1)
        else:
            kind = attack.get("damageTypeOverride", kind)
            if kind not in AVERAGE_DAMAGE_MULTIPLIERS:
                raise ValueError(f"Unknown damage type: {kind}")
            multiplier = AVERAGE_DAMAGE_MULTIPLIERS[kind]
        attack["damage"] *= multiplier

    apply_to_all_attacks(weapon, scale)
    
def calculate_stamina_damage_output(weapon: dict, other_weapon: dict) -> None:
    weapon_stamina_damage_multiplier = (100 - other_weapon.get("staminaDamageNegation", 0)) / 100
    other_weapon_stamina_damage_multiplier = (100 - weapon.get("staminaDamageNegation", 0)) / 100

    apply_to_all_attacks(weapon, lambda attack: attack.update({"staminaDamage": attack["staminaDamage"] * weapon_stamina_damage_multiplier}))
    apply_to_all_attacks(other_weapon, lambda attack: attack.update({"staminaDamage": attack["staminaDamage"] * other_weapon_stamina_damage_multiplier}))


def apply_to_all_attacks(weapon: dict, func: Callable[[dict], None]) -> None:
    for attack_name, attack in weapon["attacks"].items():
        if attack_name in ["slash", "overhead", "stab", "average"]:
            func(attack["light"])
            func(attack["heavy"])
        elif attack_name in VALID_PROCESSED_ATTACKS:
            func(attack)
        
if __name__ == '__main__':
    main()
