"""Check default resolution against the importer's output and the audited snapshot."""
from collections import Counter
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_data as audit

importer = import_module("ingest-abilities-override")
CLI = [sys.executable, "-B", str(ROOT / "scripts/audit_data.py"), "--inheritance"]


class InheritanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = audit.inputs(ROOT)
        cls.rows = data[audit.SOURCE][0]["Rows"]
        cls.records = audit.trace(data)

    def test_partition_and_coverage(self):
        report = audit.inheritance_summary(self.rows, self.records)
        self.assertEqual((report["directRows"], report["directFields"]), (939, 27231))
        self.assertEqual(report["outcomes"], {
            "direct": 5700, "local_fallback": 555, "default": 6316, "default_fallback": 89,
            "default_marker": 12186, "missing_default_row": 521, "text_marker": 1864,
        })
        for group in ("byAction", "byField"):
            self.assertEqual(sum(report[group].values(), Counter()), report["outcomes"])
        self.assertEqual(len(report["actionsWithoutDefault"]), 9)
        self.assertEqual(sum(report["actionsWithoutDefault"].values()), 23)
        self.assertIn("SpearPlant", report["actionsWithoutDefault"])
        self.assertEqual(len(report["defaultsWithoutAction"]), 10)
        self.assertIn("Parry", report["defaultsWithoutAction"])
        self.assertNotIn("Parry", report["byAction"])
        self.assertEqual(report, json.loads(subprocess.check_output(CLI)))

    def test_selected_source_reproduces_every_direct_value(self):
        for record in self.records.values():
            if "steps" not in record:
                continue
            result = audit.inheritance(self.rows, record)
            field = result["selectedField"]
            value = self.rows[result["selectedRow"]][field]
            convert = importer.STAT_TRANSFORMS.get(audit.lower_first(field))
            self.assertEqual(convert(value) if convert else value, record["value"], record["path"])
            self.assertEqual(result["lookup"], result["selectedRow"] == result["defaultRow"])

    def test_timing_precedence(self):
        local = self.records["longsword.attacks.slash.light.riposte"]
        self.assertEqual(local["value"], 225)
        self.assertEqual(audit.inheritance(self.rows, local), {
            "outcome": "local_fallback", "selectedRow": "Weapon_Longsword.Slash",
            "selectedField": "Windup", "defaultRow": "Default.Slash", "lookup": False,
        })
        key = "greatsword.attacks.sprintAttack.riposte"
        item = json.loads(subprocess.check_output(CLI + ["--classify", "--field", key]))
        self.assertEqual(item.pop("inheritance"), {
            "outcome": "default_fallback", "selectedRow": "Default.SprintAttack",
            "selectedField": "Windup", "defaultRow": "Default.SprintAttack", "lookup": True,
        })
        self.assertEqual(item, audit.annotate(self.records[key]))

    def test_markers_and_unavailable_defaults(self):
        cases = [
            ("longsword.attacks.slash.light.direction", "-1", "text_marker", False),
            ("longsword.attacks.stab.light.reverseTurnLimitStrength", -1, "default_marker", True),
            ("halberd.attacks.spearPlant.holding", -1, "missing_default_row", False),
            ("longsword.attacks.jab.riposte", 0, "direct", False),
        ]
        for path, value, outcome, lookup in cases:
            record = self.records[path]
            result = audit.inheritance(self.rows, record)
            self.assertEqual((record["value"], result["outcome"], result["lookup"]),
                             (value, outcome, lookup), path)

    def test_sparse_rows_and_exact_action_matching(self):
        rows = {
            "Default": {"Damage": 1},
            "Weapon_Test": {"Damage": 2},
            "Default.Slash": {"Damage": 3, "Release": 0.4},
            "Weapon_Test.SlashHeavy": {"Damage": -1, "Release": -1, "Windup": -1},
            "Default.SlashHeavy": {"Release": 0, "Windup": 0.2, "Holding": 0.3},
            "Weapon_Test.SlashHeavy.Other": {"Damage": 4},
        }
        weapons, _ = importer.collect_abilities(rows)
        actual = weapons["Test"]["attacks"]["slash"]["heavy"]
        self.assertEqual(actual, {"damage": -1, "release": 0, "windup": 200})
        for field in ("Damage", "Release", "Windup"):
            value, steps = audit.resolve(rows, "Weapon_Test.SlashHeavy", field)
            self.assertEqual(value, actual[audit.lower_first(field)])
            decision = audit.inheritance(rows, {"value": value, "steps": steps})
            expected = "missing_default_field" if field == "Damage" else "default"
            self.assertEqual(decision["outcome"], expected)

    def test_context_and_derived_fields_skip_annotation(self):
        for key in ("context.defaults.Default.Parry.Recovery", "dagger.attacks.sprintCharge.staminaDamage"):
            item = json.loads(subprocess.check_output(CLI + ["--field", key]))
            self.assertEqual(item, self.records[key])

    def test_conflicting_output_options(self):
        for flag in ("--catalog", "--fingerprints"):
            result = subprocess.run(CLI + [flag], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--inheritance cannot be combined", result.stderr)


if __name__ == "__main__":
    unittest.main()
