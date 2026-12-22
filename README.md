# Chivalry 2 Weapons
This project provides a set of json files which contain all weapon data for chivalry 2 weapons, as well as some 
typescript classes to help work with the data, calculating things like damage bonus and stamina damage.

## Complete ability import (fork)

The importer discovers actions in `AbilitiesOverride.json` without an allowlist.
`scripts/common.py` keeps the original ten names for legacy timing rules and matchup
compatibility. Adding an action to the export does not give it a matchup weight.

The checked-in table has 1,037 rows. Their destinations are:

| Source keys | Rows | Destination |
| --- | ---: | --- |
| Direct owner/action pairs | 939 | 75 files in [src/weapons](src/weapons), under `attacks` |
| `Default.*` actions | 25 | [ability-context.json](processed_data/ability-context.json) → `defaults` |
| Owner rows and `Default` | 71 | Same file → `roots` |
| Keys with more than two segments | 2 | Same file → `compound`, keyed by full source name |

The context file preserves original spelling, units and sentinel values.
For example, `Default.Parry` describes a global row. It does not imply that
every weapon has a specific override. The compound row
`Weapon_Dagger.SprintCharge.SprintCharge` no longer replaces the direct
`Weapon_Dagger.SprintCharge` value. The same applies to
`BaseCarryable_TwoHanded.Slash.SprintCharge`.

The public TypeScript catalog still contains 44 entries. All 44 now expose
`attacks.jab`, `attacks.shove` and `attacks.sprintShove`. Other actions
are optional, including `horseSpecial`, `spearPlant` and `headbutt`.
Non-catalog records such as siege equipment are available as individual JSON files.

### Regenerate and verify with Python 3.9+

Run from the repository root. The first command updates existing JSON in place.
Use a separate output directory for a clean export without curated fields.

```sh
python scripts/ingest-abilities-override.py -i raw_data/AbilitiesOverride.json -o src/weapons -c processed_data/abilities-override-changelog.txt
python -B -m unittest discover -s tests -v
```

By default the context goes beside the changelog. Use `--context PATH` to
override it. Existing metadata, ranges and manual overrides are merged into
the output. A merge retains keys absent from a later source, so compare with
a fresh export when auditing deletions. The regression tests target the
versioned snapshot. Review counts and fixtures when replacing it.

Only `holding`, `windup`, `release`, `recovery`, `combo`, `thwack` and
`riposte` are converted from seconds to milliseconds. For example, Longsword
Jab has `windup: 300` (ms) and `cooldown: 1.2` (seconds). Numeric −1 may
inherit a value from the matching action default. Unresolved values remain
unknown. String directions are preserved. Only legacy actions substitute
windup for riposte and release for thwack on zero or −1. Where present,
`staminaDamage` is an estimate derived from damage type and damage.

## Using this in your own project
Add the npm package to your project: https://www.npmjs.com/package/chivalry2-weapons

Review the classes in src. Not much is documented, but it should be fairly straight forward. 
The weapon class maps 1:1 with the json files.

## Updating weapon attack data

1. Obtain AbilitiesOverride.json from the game files somehow. I've used FModel with great success.
2. Place it in the `raw_data` directory
3. Run `ingest-new-data.bat` from the project root directory
4. Submit a pull request

Changelog.txt will contain a readable set of stat changes.

`ingest-new-data.bat` processes WeaponLength measurements from `raw_data/range_test_iterations/` and writes the range statistics to `processed_data/range-output.json`.
