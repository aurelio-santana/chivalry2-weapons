"""Regression checks for provenance, overrides and snapshot drift."""
import copy
import json
import re
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_data as audit


class ProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.inputs(ROOT)
        cls.records = audit.trace(cls.data)
        cls.baseline = audit.read(ROOT / audit.BASELINE)

    def test_snapshot_and_complete_field_coverage(self):
        audit.check_snapshot(self.data, self.baseline)
        self.assertEqual(len(self.baseline), 79)
        self.assertEqual(audit.summary(self.records)["sources"], {
            "RAW": 30073, "DERIVED": 4243, "MEASURED": 264,
            "LABEL": 75, "CURATED": 248, "RETAINED": 216,
        })
        for r in self.records.values():
            for key in r.get("inputs", []):
                self.assertIn(key, self.records)
        self.assertEqual(len(self.records), 35119)

    def test_default_after_legacy_substitution(self):
        record = self.records["greatsword.attacks.sprintAttack.riposte"]
        self.assertEqual(record["value"], 600)
        steps = record["steps"]
        self.assertEqual([s["operation"] for s in steps if "operation" in s], [
            "FALLBACK", "DEFAULT_LOOKUP", "FALLBACK", "CONVERTED", "INHERITED",
        ])
        self.assertEqual(steps[-3], {"row": "Default.SprintAttack", "field": "Windup", "raw": 0.6})

    def test_numeric_and_text_sentinels_and_zero(self):
        jab = self.records["longsword.attacks.jab.release"]
        self.assertEqual(jab["steps"][0]["raw"], -1)
        self.assertEqual(jab["value"], 250)
        self.assertEqual(jab["steps"][-1]["operation"], "INHERITED")
        self.assertEqual(self.records["longsword.attacks.jab.riposte"]["value"], 0)
        self.assertEqual(self.records["longsword.attacks.jab.cooldown"]["value"], 1.2)
        direction = self.records["longsword.attacks.slash.light.direction"]
        self.assertEqual(direction["value"], "-1")
        self.assertEqual(direction["steps"][-1]["operation"], "UNRESOLVED")
        self.assertEqual(len(direction["steps"]), 2)
        missing = self.records["longsword.attacks.stab.light.reverseTurnLimitStrength"]
        self.assertEqual(missing["steps"][-1]["operation"], "UNRESOLVED")
        self.assertNotIn("INHERITED", [s.get("operation") for s in missing["steps"]])

    def test_context_and_direct_rows_are_separate(self):
        key = "context.compound.Weapon_Dagger.SprintCharge.SprintCharge.Damage"
        self.assertEqual(self.records[key]["value"], 30)
        self.assertEqual(self.records["dagger.attacks.sprintCharge.damage"]["value"], 45)
        self.assertEqual(self.records["context.defaults.Default.Parry.Recovery"]["value"], 0.7)

    def test_range_stamina_and_legacy_mean(self):
        measured = self.records["longsword.attacks.slash.range"]
        self.assertEqual(measured["samples"][0]["key"], "LONGSWORD-Slash")
        self.assertEqual(measured["value"], 196.13673)
        derived = self.records["dagger.attacks.sprintCharge.staminaDamage"]
        self.assertEqual(derived["inputs"], ["dagger.attacks.sprintCharge.damage", "dagger.damageType"])
        self.assertEqual(derived["value"], 13.5)
        mean = self.records["longsword.attacks.average.light.reverseTurnLimitStrength"]
        self.assertEqual((mean["value"], mean["minusOneCount"]), (33, 1))
        self.assertEqual(audit.summary(self.records)["meansMixingMinusOne"], 231)

    def test_retained_values_are_not_claimed_as_calculations(self):
        names = {k.split(".")[0] for k, v in self.records.items() if v["source"] == "RETAINED"}
        self.assertEqual(names, {"bow", "war_bow", "crossbow", "heavy_crossbow"})
        self.assertEqual(self.records["dagger.attacks.slash.light.cleaveOverride"]["source"], "CURATED")

    def test_semantic_drift_is_located(self):
        changes = [
            ("src/weapons/longsword.json", ("attacks", "jab", "release"), 251, "jab.release"),
            ("src/weapons/dagger.json", ("attacks", "sprintCharge", "staminaDamage"), 9, "staminaDamage"),
            (audit.CONTEXT, ("defaults", "Default.Parry", "Recovery"), 700, "Default.Parry"),
            (audit.RANGES, ("rangeData", "LONGSWORD", "Slash", "max"), 0, "LONGSWORD"),
        ]
        for file, path, replacement, expected in changes:
            with self.subTest(file=file):
                data = dict(self.data)
                item = data[file] = copy.deepcopy(data[file])
                for key in path[:-1]:
                    item = item[key]
                item[path[-1]] = replacement
                with self.assertRaisesRegex(ValueError, expected):
                    audit.trace(data)

    def test_snapshot_guards_curated_fields_and_file_inventory(self):
        path = "src/weapons/longsword.json"
        changed = dict(self.data)
        changed[path] = dict(self.data[path], aliases=[])
        with self.assertRaisesRegex(ValueError, "changed snapshot file"):
            audit.check_snapshot(changed, self.baseline)
        del changed[path]
        with self.assertRaisesRegex(ValueError, "missing snapshot file"):
            audit.check_snapshot(changed, self.baseline)
        with self.assertRaisesRegex(ValueError, "new snapshot file"):
            audit.check_snapshot(dict(self.data, unexpected={}), self.baseline)

    def test_reject_duplicate_keys_and_untraced_data(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            json.loads('{"damage":1,"damage":2}', object_pairs_hook=audit.unique_keys)
        data = dict(self.data)
        path = "src/weapons/axe.json"
        data[path] = dict(data[path], unknown=1)
        with self.assertRaisesRegex(ValueError, "untraced field: axe.unknown"):
            audit.trace(data)

    def test_public_catalog_references(self):
        source = (ROOT / "src/all_weapons.ts").read_text(encoding="utf-8")
        imports = dict(re.findall(r'import (\w+) from "\./weapons/([^"]+\.json)"', source))
        constants = dict(re.findall(r"export const (\w+) = catalogWeapon\((\w+)\)", source))
        body = source.split("ALL_WEAPONS: CatalogWeapon[] = [", 1)[1].split("]", 1)[0]
        names = [item.strip() for item in body.split(",") if item.strip()]
        paths = ["src/weapons/" + imports[constants[name]] for name in names]
        self.assertEqual(len(paths), 44)
        self.assertEqual(len(set(paths)), len(paths))
        self.assertEqual(set(paths), {p for p, obj in self.data.items()
                                      if p.startswith("src/weapons/") and "id" in obj})
        self.assertEqual(len({self.data[path]["id"] for path in paths}), len(paths))
        for path in paths:
            attacks = self.data[path]["attacks"]
            for swing in ("slash", "overhead", "stab"):
                for key in ("light", "heavy", "range", "altRange"):
                    self.assertIn(key, attacks[swing], (path, swing))

    def test_field_cli(self):
        cmd = [sys.executable, "-B", str(ROOT / "scripts/audit_data.py"), "--field"]
        key = "longsword.attacks.jab.release"
        output = subprocess.check_output(cmd + [key])
        self.assertEqual(json.loads(output), self.records[key])
        error = subprocess.run(cmd + ["unknown"], capture_output=True)
        self.assertNotEqual(error.returncode, 0)
        self.assertIn(b"unknown field", error.stderr)


if __name__ == "__main__":
    unittest.main()
