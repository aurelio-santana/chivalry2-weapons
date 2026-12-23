"""Verify field coverage and preserve the distinction between types and meanings."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_data as audit
import field_catalog as fields


class FieldCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = audit.inputs(ROOT)
        cls.rows = data[audit.SOURCE][0]["Rows"]
        cls.records = audit.trace(data)
        cls.catalog = fields.catalog(cls.rows, cls.records)

    def info(self, path):
        return fields.classification(self.records[path])

    def test_all_input_and_output_fields_are_accounted_for(self):
        self.assertEqual(len(fields.ABILITY_FIELDS), 29)
        for row in self.rows.values():
            self.assertEqual({fields.field_name(k) for k in row}, fields.ABILITY_FIELDS.keys())
        self.assertEqual({name for name, spec in fields.FIELDS.items() if spec == fields.TIMING},
                         audit.TIMES)
        totals = {}
        for spec in self.catalog.values():
            for layer, counts in spec["observations"].items():
                totals[layer] = totals.get(layer, 0) + sum(counts.values())
        self.assertEqual(totals, dict(input=30073, profile=28429, mean=3632,
                                      context=2842, retained=216))
        self.assertEqual([k for k, v in self.catalog.items() if not v["observations"]],
                         ["damageTypeOverride"])
        for record in self.records.values():
            self.assertNotEqual(fields.classification(record)["basis"], "unexpected_type")

    def test_literals_do_not_collapse(self):
        tokens = [-1, "-1", 0, False, 1, True, "None", None, [], ["name"]]
        self.assertEqual(len({fields.literal(v) for v in tokens}), len(tokens))
        self.assertEqual(fields.literal(-1.0), fields.literal(-1))
        self.assertEqual(self.info("longsword.attacks.slash.light.direction")["literal"],
                         "text_minus_one")
        self.assertEqual(self.info("spear.attacks.slash.light.direction")["literal"], "text_none")
        self.assertEqual(self.info("dagger.attacks.slash.light.cleaveOverride")["literal"], "false")
        self.assertEqual(self.info("longsword.attacks.jab.riposte")["literal"], "zero")
        self.assertEqual(fields.describe("damage", False, "profile")["basis"], "unexpected_type")

    def test_unit_changes_only_at_the_profile_boundary(self):
        record = self.records["longsword.attacks.jab.release"]
        original = copy.deepcopy(record)
        annotated = fields.annotate(record)
        inputs = [s for s in annotated["steps"] if "raw" in s]
        self.assertEqual([s["classification"]["unit"] for s in inputs], ["not_applicable", "s"])
        self.assertEqual(annotated["classification"]["unit"], "ms")
        self.assertEqual(annotated["value"], 250)
        self.assertEqual(self.info("context.defaults.Default.Jab.Release")["unit"], "s")
        self.assertEqual(self.info("longsword.attacks.slash.range")["unit"], "cm")
        self.assertEqual(self.info("heavy_mace.staminaDamageNegation")["unit"], "percent")
        self.assertEqual(record, original)

    def test_unconfirmed_units_remain_unknown(self):
        for name in ("feint", "hitSuccess", "blocked", "worldHit", "cooldown"):
            spec = self.catalog[name]
            self.assertEqual((spec["rawUnit"], spec["profileUnit"], spec["candidateUnit"]),
                             ("unknown", "unknown", "s"))
        record = fields.annotate(self.records["longsword.attacks.jab.cooldown"])
        self.assertEqual(record["value"], 1.2)
        self.assertEqual(record["classification"]["unit"], "unknown")
        for name in ("turnLimitStrength", "worldHitStartPercentage", "comboFromBlocked"):
            self.assertEqual(self.catalog[name]["profileUnit"], "unknown")
        self.assertEqual(self.catalog["drawStrength"]["observations"]["input"],
                         {"numeric_minus_one": 1037})

    def test_aggregates_and_retained_fields_are_distinct(self):
        info = self.info("quarterstaff.attacks.average.light.weaponTipCheckReverseAlt")
        self.assertEqual(info["kind"], "mean_of_numeric_flag")
        self.assertEqual(info["minusOneInputs"], 1)
        self.assertEqual(self.info("bow.attacks.average.light.windup")["unit"], "unknown")
        self.assertEqual(self.info("bow.attacks.average.light.windup")["layer"], "retained")

    def test_no_silent_classification_of_new_fields(self):
        with self.assertRaisesRegex(ValueError, "unclassified ability field"):
            fields.catalog({"Default.Jab": {"FutureField": 1}}, {})
        with self.assertRaisesRegex(ValueError, "unclassified field"):
            fields.classification({"path": "axe.unknown", "value": -1, "source": "CURATED"})

    def test_cli_catalog_and_opt_in_annotations(self):
        cli = [sys.executable, "-B", str(ROOT / "scripts/audit_data.py")]
        self.assertEqual(json.loads(subprocess.check_output(cli + ["--catalog"])), self.catalog)
        key = "longsword.attacks.slash.light.riposte"
        result = json.loads(subprocess.check_output(cli + ["--field", key, "--classify"]))
        self.assertEqual(result, fields.annotate(self.records[key]))
        self.assertEqual(result["steps"][0]["classification"]["literal"], "zero")
        self.assertIn("FALLBACK", [step.get("operation") for step in result["steps"]])
        invalid = subprocess.run(cli + ["--classify"], capture_output=True)
        self.assertEqual(invalid.returncode, 2)


if __name__ == "__main__":
    unittest.main()
