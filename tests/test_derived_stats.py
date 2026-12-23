"""Regression checks for complete and sparse swing inputs."""
import copy
import csv
from importlib import import_module
import json
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
