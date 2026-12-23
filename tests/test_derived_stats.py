"""Regression checks for complete and sparse swing inputs."""
import copy
import csv
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_data as audit
import derived_stats as stats
from process_range_save import generate_csv

ranges = import_module("ingest-range-data")


class DerivedStatsTests(unittest.TestCase):
    def setUp(self):
        self.weapon = audit.read(ROOT / "src/weapons/longsword.json")
        self.attacks = self.weapon["attacks"]
        ranges.changelog.clear()
        self.addCleanup(ranges.changelog.clear)

    def test_sparse_light_does_not_change_heavy(self):
        del self.attacks["stab"]["light"]["windup"]
        previous = self.attacks["average"]
        stats.make_average_attack(self.weapon)
        average = self.attacks["average"]
        self.assertNotIn("windup", average["light"])
        self.assertEqual(average["heavy"], previous["heavy"])
        self.assertEqual(average["light"]["reverseTurnLimitStrength"], 33)

    def test_sparse_heavy_and_non_numeric_terms(self):
        del self.attacks["overhead"]["heavy"]["windup"]
        self.attacks["stab"]["heavy"]["riposte"] = False
        self.attacks["slash"]["heavy"]["release"] = "-1"
        for swing in stats.SWINGS:
            self.attacks[swing]["light"]["cleaveOverride"] = 1
        stats.make_average_attack(self.weapon)
        average = self.attacks["average"]
        self.assertFalse({"windup", "riposte", "release"} & average["heavy"].keys())
        self.assertNotIn("cleaveOverride", average["light"])
        traced = {}
        audit.trace_derived("longsword", self.weapon, lambda k, v, source, **kw: traced.update({k: v}))
        actual = dict(audit.parameters(average, "longsword.attacks.average"))
        self.assertEqual(actual, {k: v for k, v in traced.items() if ".average." in k})

    def test_ranges_are_independent(self):
        del self.attacks["overhead"]["altRange"]
        previous = self.attacks["average"]["range"]
        stats.make_average_attack(self.weapon)
        self.assertNotIn("altRange", self.attacks["average"])
        self.assertEqual(self.attacks["average"]["range"], previous)

    def test_stamina_override_zero_and_unavailable_damage(self):
        light = self.attacks["slash"]["light"]
        heavy = self.attacks["slash"]["heavy"]
        light.update(damage=40, damageTypeOverride="Blunt")
        heavy["damage"] = 0
        self.attacks["jab"]["damage"] = -1
        del self.attacks["shove"]["damage"]
        stats.make_stamina_damage(self.weapon)
        self.assertEqual(light["staminaDamage"], 15)
        self.assertEqual(heavy["staminaDamage"], 0)
        for kind in ("jab", "shove"):
            self.assertNotIn("staminaDamage", self.attacks[kind])
        stats.make_average_attack(self.weapon)
        self.assertEqual(self.attacks["average"]["light"]["staminaDamage"],
                         (15 + 50 * 0.3 + 55 * 0.3) / 3)

    def test_range_update_refreshes_means_and_logs_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "longsword.json"
            path.write_text(json.dumps(self.weapon), encoding="utf-8")
            values = dict.fromkeys(ranges.REQUIRED_HEADERS, None)
            values.update({"Slash": 210, "Alt Stab": 180})
            ranges.update_json_with_ranges(str(path), values)
            updated = audit.read(path)["attacks"]
            self.assertEqual(updated["average"]["light"], self.attacks["average"]["light"])
            for field in ("range", "altRange"):
                expected = (updated["slash"][field] + updated["overhead"][field]
                            + updated["stab"][field]) / 3
                self.assertEqual(updated["average"][field], expected)
                self.assertEqual(ranges.changelog["longsword.average_" + field],
                                 {"old_value": self.attacks["average"][field], "new_value": expected})
            ranges.changelog.clear()
            ranges.update_json_with_ranges(str(path), values)
            self.assertFalse(ranges.changelog)

    def test_replay_all_measured_profiles(self):
        with tempfile.TemporaryDirectory() as folder:
            csv_path = Path(folder) / "measurements.csv"
            generate_csv(audit.read(ROOT / audit.RANGES), csv_path)
            with csv_path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 44)
            for row in rows:
                path = Path(folder) / (row.pop("Name").lower().replace(" ", "_") + ".json")
                original = audit.read(ROOT / "src/weapons" / path.name)
                partial = copy.deepcopy(original)
                for key in (*stats.SWINGS, "average"):
                    for field in ("range", "altRange"):
                        del partial["attacks"][key][field]
                path.write_text(json.dumps(partial), encoding="utf-8")
                ranges.update_json_with_ranges(str(path), {k: float(v) for k, v in row.items()})
                self.assertEqual(audit.read(path), original, path.name)


class CalculationReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = audit.trace(audit.inputs(ROOT))
        cls.cli = [sys.executable, "-B", str(ROOT / "scripts/audit_data.py"), "--calculations"]

    def test_calculation_totals(self):
        report = json.loads(subprocess.check_output(self.cli))
        self.assertEqual(report, audit.calculation_summary(self.records))
        self.assertEqual(report["outcomes"], {
            "complete_mean": 2000, "indicator": 44, "mixed_markers": 231,
            "all_markers": 1357, "stamina_estimate": 611, "retained": 216,
        })
        self.assertEqual(report["staminaByDamageType"], {"Cut": 261, "Blunt": 195, "Chop": 155})
        self.assertEqual(sum(report["mixedByField"].values()), 231)
        self.assertEqual(sum(report["retainedByProfile"].values()), 216)

    def test_mixed_mean_preserves_stored_value(self):
        path = "longsword.attacks.average.light.reverseTurnLimitStrength"
        item = json.loads(subprocess.check_output(self.cli + ["--field", path, "--classify"]))
        self.assertEqual(item.pop("calculation"), {
            "status": "mixed_markers", "indicator": False, "inputValues": [50, 50, -1], "result": None,
        })
        self.assertEqual(item, audit.annotate(self.records[path]))
        self.assertEqual(item["value"], 33)

    def test_every_calculation_against_inputs(self):
        for record in self.records.values():
            if record["source"] not in ("DERIVED", "RETAINED"):
                continue
            info = audit.calculation(self.records, record)
            if record["source"] == "RETAINED":
                self.assertEqual(info, {"status": "retained", "result": None})
                continue
            values = info["inputValues"]
            if record["rule"] == "stamina_damage":
                damage, kind = values
                factor = {"Cut": 1, "Chop": 1.1, "Blunt": 1.25}[kind]
                self.assertEqual(info["result"], damage * 0.3 * factor, record["path"])
            elif -1 in values or info["indicator"]:
                self.assertIsNone(info["result"], record["path"])
            else:
                self.assertEqual(info["result"], (values[0] + values[1] + values[2]) / 3)

    def test_ambiguous_summary_options(self):
        for flag in ("--catalog", "--fingerprints", "--inheritance"):
            result = subprocess.run(self.cli + [flag], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--calculations", result.stderr)


if __name__ == "__main__":
    unittest.main()
