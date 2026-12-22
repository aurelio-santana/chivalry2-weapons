"""End-to-end checks for the versioned AbilitiesOverride export."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "raw_data/AbilitiesOverride.json"
WEAPONS = ROOT / "src/weapons"
CONTEXT = ROOT / "processed_data/ability-context.json"


def load(path):
    return json.loads(path.read_bytes())


def generate(source, dest):
    subprocess.run([
        sys.executable, "-B", str(ROOT / "scripts/ingest-abilities-override.py"),
        "-i", str(source), "-o", str(dest / "weapons"),
        "-c", str(dest / "changes.txt")
    ], check=True, stdout=subprocess.DEVNULL)


class AbilityImportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dest = Path(directory.name)
        self.out = self.dest / "weapons"

    def test_clean_export_covers_every_row(self):
        generate(SOURCE, self.dest)
        rows = load(SOURCE)[0]["Rows"]
        context = load(self.dest / "ability-context.json")
        self.assertEqual(context, load(CONTEXT))
        direct = set()
        for key, row in rows.items():
            parts = key.split(".")
            if len(parts) != 2 or parts[0] == "Default":
                group = {1: "roots", 2: "defaults"}.get(len(parts), "compound")
                self.assertEqual(context[group][key], row)
                continue
            owner, kind = parts
            name = re.sub(r"(?<!^)(?=[A-Z])", "_", owner.removeprefix("Weapon_")).lower()
            path = self.out / (name + ".json")
            field = kind[:1].lower() + kind[1:]
            tokens = [field]
            if kind in ("Slash", "Overhead", "Stab", "SlashHeavy", "OverheadHeavy", "StabHeavy"):
                tokens = [field.removesuffix("Heavy"), "heavy" if kind.endswith("Heavy") else "light"]
            actual = load(path)["attacks"]
            committed = load(WEAPONS / path.name)["attacks"]
            for token in tokens:
                actual, committed = actual[token], committed[token]
            self.assertEqual(len(actual), len(row), key)
            for field, value in actual.items():
                self.assertEqual(committed[field], value, (key, field))
            direct.add((name, *tokens))
        self.assertEqual(len(direct) + sum(map(len, context.values())), len(rows))
        self.assertEqual(len(direct), 939)
        self.assertEqual(len(list(self.out.glob("*.json"))), 75)

    def test_defaults_and_compound_keys(self):
        generate(SOURCE, self.dest)
        longsword = load(self.out / "longsword.json")["attacks"]
        jab = longsword["jab"]
        self.assertEqual((jab["windup"], jab["release"], jab["damage"]), (300, 250, 10))
        self.assertEqual(jab["riposte"], 0)
        self.assertEqual(jab["cooldown"], 1.2)
        self.assertEqual(longsword["slash"]["light"]["riposte"], 225)
        self.assertNotIn("parry", longsword)
        self.assertEqual(load(self.out / "dagger.json")["attacks"]["sprintCharge"]["damage"], 45)
        carry = load(self.out / "base_carryable__two_handed.json")
        self.assertEqual(carry["attacks"]["slash"]["light"]["damage"], 15)
        context = load(self.dest / "ability-context.json")
        self.assertEqual(context["defaults"]["Default.Parry"]["Recovery"], 0.7)
        self.assertEqual(context["compound"]["Weapon_Dagger.SprintCharge.SprintCharge"]["Damage"], 30)

    def test_new_kind_without_allowlist_or_swing(self):
        data = [{"Rows": {
            "Weapon_Test.FutureHeavy": {"Damage": -1, "Windup": 0.15, "Release": 0},
            "Default.FutureHeavy": {"Damage": 8, "Release": 0.3},
            "Weapon_Test.Unknown": {"Damage": -1}
        }}]
        source = self.dest / "fixture.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        generate(source, self.dest)
        attacks = load(self.out / "test.json")["attacks"]
        self.assertEqual(attacks["futureHeavy"], {"damage": 8, "windup": 150, "release": 0})
        self.assertEqual(attacks["unknown"], {"damage": -1})
        self.assertNotIn("average", attacks)

    def test_reimport_keeps_catalog_and_custom_fields(self):
        shutil.copytree(WEAPONS, self.out)
        generate(SOURCE, self.dest)
        for path in WEAPONS.glob("*.json"):
            self.assertEqual(load(path), load(self.out / path.name), path.name)
        self.assertEqual((self.dest / "changes.txt").read_text(), "")
        self.assertEqual(load(self.out / "longsword.json")["attacks"]["slash"]["range"], 196.13673)
        self.assertIs(load(self.out / "dagger.json")["attacks"]["slash"]["light"]["cleaveOverride"], False)


if __name__ == "__main__":
    unittest.main()
