"""Check the class-weighted comparison model separately from the source profiles."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_matchups as matchups


def load(name):
    return json.loads((ROOT / "src/weapons" / (name + ".json")).read_bytes())


class MatchupTests(unittest.TestCase):
    def test_damage_types_and_legacy_mode(self):
        for kind, expected, legacy in (("Cut", 1, 1), ("Chop", 1.10625, 1), ("Blunt", 1.2125, 1.2125)):
            for old, factor in ((False, expected), (True, legacy)):
                weapon = {"damageType": kind, "attacks": {"special": {"damage": 40}}}
                matchups.calculate_damage_output(weapon, legacy_damage=old)
                self.assertAlmostEqual(weapon["attacks"]["special"]["damage"], 40 * factor)

    def test_override_is_local_to_one_attack(self):
        weapon = load("longsword")
        slash = weapon["attacks"]["slash"]
        slash["light"]["damageTypeOverride"] = "Chop"
        legacy = copy.deepcopy(weapon)
        matchups.calculate_damage_output(weapon)
        matchups.calculate_damage_output(legacy, legacy_damage=True)
        self.assertEqual(slash["light"]["damage"], 40 * 1.10625)
        self.assertEqual(slash["heavy"]["damage"], 60)
        self.assertEqual(legacy["attacks"]["slash"]["light"]["damage"], 40)

    def test_unknown_label_is_not_assumed_to_be_cut(self):
        weapon = {"damageType": "Slash", "attacks": {"special": {"damage": 40}}}
        with self.assertRaisesRegex(ValueError, "Unknown damage type: Slash"):
            matchups.calculate_damage_output(weapon)
        matchups.calculate_damage_output(weapon, legacy_damage=True)
        self.assertEqual(weapon["attacks"]["special"]["damage"], 40 * 1.10625)

    def test_pair_scores_are_symmetric_and_profiles_do_not_change(self):
        weapons = [load(k) for k in ("axe", "heavy_mace", "longsword", "fists", "bow")]
        original = copy.deepcopy(weapons)
        for legacy in (False, True):
            rows = matchups.calculate_matchups(weapons, legacy_damage=legacy)
            self.assertEqual(len(rows), 4)
            for row in rows:
                self.assertEqual(row[row["name"]], 0)
                for other in rows:
                    self.assertEqual(row[other["name"]], -other[row["name"]])
        self.assertEqual(weapons, original)
