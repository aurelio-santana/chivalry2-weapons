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

### TypeScript catalog and standalone profiles

`ALL_WEAPONS`, the named weapon exports and successful ID or name lookups
provide `CatalogWeapon`. Each catalog entry has measured swings, an average,
Jab, Shove and SprintShove. Other actions depend on the profile. For example,
Candelabra has a SpearCharge with no stamina estimate. `Weapon` still accepts
manually constructed attacks with the original core fields.

- `AbilityFields` covers all 29 direct fields, including string directions
  and numeric indicators. Averages have no direction labels.
- `StandaloneProfile` describes the 31 JSON profiles without IDs. Read these
  files individually. Swing variants can be empty and ranges can be absent.
- `weaponTypes` now has type `WeaponTag[]`. Consumers that declared it as
  `WeaponType[]` should use `WeaponTag[]` or narrow to the enum first.
  `EXTRA_WEAPON_TAGS` holds the five other labels. Enumerating `WeaponType`
  still gives the original filters. The optional `twoHanded` flag is kept
  separately. Longsword stores false alongside the Two Handed tag.
- `weaponAliases(weapon)` combines `aliases` and the stored `alises` spelling
  without changing either list. Name and ID lookups remain exact. Greatsword
  is also an alias of Lion's Bane, so an alias alone can be ambiguous.

The compiler checks the structure of each imported profile. On module load
the catalog checks class, subclass, weapon and damage labels against known
values. An unknown label reports the weapon ID, field and offending value.

Run `npm ci` and `npm run test:catalog` with a Node.js version supporting
JSON import attributes. The test builds a temporary copy, checks the emitted
declarations, compares the exports with the JSON files and tries invalid labels
on copies. Tested with Node.js 24 and the locked TypeScript 5.6.3.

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
Jab has `windup: 300` (ms) and `cooldown: 1.2` (unchanged, possibly seconds). Numeric −1 may
inherit a value from the matching action default. Unresolved values remain
unknown. String directions are preserved. Only legacy actions substitute
windup for riposte and release for thwack on zero or −1. Where present,
`staminaDamage` is an estimate derived from damage type and damage.

## Audit the data and trace a field

Run from the repository root with Python 3.9 or newer. These commands read the
checked-in data and print results to standard output.

```sh
python -B scripts/audit_data.py
python -B scripts/audit_data.py --field longsword.attacks.jab.release
python -B scripts/audit_data.py --field context.defaults.Default.Parry.Recovery
python -B scripts/audit_data.py --jsonl
```

The first command checks the snapshot and summarizes coverage. The second
shows how a numeric −1 led to a lookup of `Default.Jab.Release`, where 0.25
seconds became 250 ms. The third reads the untouched context value. Use
`--jsonl` for one record per output parameter in sorted path order. A path
starts with the JSON filename stem or `context`. Lists count as one parameter.

| Source | How to read the record |
| --- | --- |
| RAW | Follow the source row and field. Direct actions list transformations in order. A lookup counts as inheritance only when it supplies a value. |
| MEASURED | Follow the measurement keys and the intermediate range statistics. |
| DERIVED | Follow the input paths for stamina damage or the three terms of a mean. |
| CURATED | Catalog metadata or overrides preserved by the merge. Their earlier origin is unknown. |
| LABEL | Owner key and display name in the profile. |
| RETAINED | Existing summaries without all six swing inputs. A fresh import cannot reproduce them. |

Operation counts overlap. `UNRESOLVED` marks a remaining numeric or text −1
on a direct action. Its meaning is unknown. `minusOneCount` shows how many
inputs to an existing mean equal −1. The audit preserves these inputs and
makes no claim that the mean is appropriate for that field.

Checks cover the ability export, measurement files, processed context and
ranges, and every weapon profile. The changelog is excluded. The command
exits with an error on drift or an unknown field. The tests also check
the catalog, clean generation and repeat imports.

The [snapshot](tests/data_fingerprints.json) uses SHA-256 over compact JSON
with sorted keys. Object order, whitespace and line endings are ignored.
For a deliberate data update, inspect the input and output diffs, run
`python -B scripts/audit_data.py --fingerprints` to print candidate hashes,
and review changed entries before updating the snapshot and regression tests.
This option checks field consistency but skips the previous hash comparison.
A matching hash establishes consistency with the reviewed data only.

### Field definitions, units and special values

```sh
python -B scripts/audit_data.py --catalog
python -B scripts/audit_data.py --field longsword.attacks.jab.release --classify
python -B scripts/audit_data.py --jsonl --classify
```

The [field catalog](scripts/field_catalog.py) lists the 29 ability fields and
additional profile fields. It includes `damageTypeOverride` even though this
snapshot has no examples. An empty observation map means no occurrences.
Unknown keys require a definition before they can be classified.

Each entry describes the expected JSON type, quantity, basis and units.
Counts are separated by layer. The `input` layer covers the entire raw table.
The four output layers are `context` (raw copies), `profile`, `mean` and
`retained`. Count inputs separately from outputs to avoid double counting.
The optional annotations describe the actual value and each raw lookup.
Without these options the existing audit format is unchanged.

| Fields | Evidence and limits |
| --- | --- |
| Holding, Windup, Release, Recovery, Combo, Riposte, Thwack | The importer converts seconds to milliseconds. Untouched context rows stay in source units. |
| Feint, HitSuccess, Blocked, WorldHit, Cooldown | The importer keeps the original numbers. Seconds are a candidate unit only. |
| Range, alternate range, damage, stamina and negation | The measurement protocol and comparison model use cm, HP, stamina points and percent as applicable. |
| Turn limits, DrawStrength, world hit percentages | The table alone does not establish the angular units, strength units or percentage scale. |
| Hit and tip indicators, ComboFromBlocked | Preserve numeric codes. A zero or one does not establish a boolean contract. ComboFromBlocked is only a possible flag. |

A literal label describes representation. For example, numeric `-1` can trigger
a default lookup, while the string `"-1"` remains text. The string `"None"`
is distinct from JSON null. Zero can trigger a legacy substitution for
Riposte or Thwack, or survive unchanged. Read the operation steps for the
actual decision. Boolean false, a missing field and an empty list are
distinct. No missing parameter is inserted. Unresolved markers have no
physical unit. Retained summaries keep unknown units. For calculated means,
`minusOneInputs` records how many terms were −1, even for numeric flags.

### How a direct action gets its value

```sh
python -B scripts/audit_data.py --inheritance
python -B scripts/audit_data.py --inheritance --field greatsword.attacks.sprintAttack.riposte
python -B scripts/audit_data.py --inheritance --jsonl --classify
```

The summary counts each direct field once, grouped by action and by raw field
name. It also lists actions without a matching default (with row counts) and
defaults without a direct action. With `--field` or `--jsonl`, only direct
action fields receive an `inheritance` object. Read `selectedRow` and
`selectedField` together to find the final raw input, including a marker.
`defaultRow` names the candidate, even if absent. `lookup` tells you whether
the importer used its field. The existing `steps` show intermediate attempts.

For the ten legacy actions, a zero or numeric −1 in Riposte or Thwack first
selects Windup or Release from the same row when available. Only a remaining
numeric −1 can select the original field on the exact `Default.<Action>` row.
The same timing rules apply within that row. For example, Greatsword SprintAttack
has −1 for both Riposte and Windup. Its default Riposte also has −1, so the
default Windup of 0.6 seconds supplies the final 600 ms.

| Outcome | Direct fields | Final selection |
| --- | ---: | --- |
| `direct` | 5,700 | Original field, including any unit conversion |
| `local_fallback` | 555 | Another timing field on the direct row |
| `default` | 6,316 | Same field on the matching default |
| `default_fallback` | 89 | Another timing field on the matching default |
| `default_marker` | 12,186 | Default lookup still ends in a marker |
| `missing_default_row` | 521 | Numeric −1 with no matching action default |
| `missing_default_field` | 0 | Numeric −1 with a default row missing that field |
| `text_marker` | 1,864 | String `"-1"` bypasses numeric lookup |

These counts describe the checked-in snapshot. Roots and compound keys stay
in context. A default alone creates neither an action nor a missing field.
The report describes importer behavior only. The meaning of unresolved values
in gameplay remains unknown.

### Review means and stamina estimates

```sh
python -B scripts/audit_data.py --calculations
python -B scripts/audit_data.py --calculations --field longsword.attacks.average.light.reverseTurnLimitStrength
python -B scripts/audit_data.py --calculations --jsonl --inheritance --classify
```

The summary groups mixed means by field, retained values by profile and
stamina estimates by damage type. With `--field` or `--jsonl`, derived and
retained records receive a `calculation` object. Its `inputValues` follow
the order of the original `inputs` paths when available.

The top-level `value` always shows the stored number. The optional
`calculation.result` is a conservative view. For example, the Longsword
inputs `[50, 50, -1]` give a stored mean of 33. The report returns
`mixed_markers` and a null result. It leaves the meaning of −1 open and
never substitutes zero or averages just the remaining terms.

| Status | Fields | Result in this view |
| --- | ---: | --- |
| `complete_mean` | 2,000 | Mean of three terms without −1 or indicator codes |
| `mixed_markers` | 231 | Null when one or two terms are −1 |
| `all_markers` | 1,357 | Null when all three terms are −1 |
| `indicator` | 44 | Null for indicator fields with no −1 |
| `retained` | 216 | Null for old summaries without all six swing profiles |
| `stamina_estimate` | 611 | Base damage × 0.3 × type factor |

Marker status takes precedence. The separate `indicator` flag includes
both numeric and possible flags from the field catalog. A complete mean
does not confirm the unit or gameplay meaning of its inputs.

The importer computes each light and heavy mean separately, in Slash,
Overhead, Stab order. A missing or nonnumeric term prevents generation of
that field. Numeric −1 still participates in stored means for compatibility.
The range import also refreshes complete normal and alternate range means
in existing summaries and logs each change. Its CSV command requires pandas.

The stamina estimate uses the action's damage type override when present,
otherwise the profile's type. The factors are 1 for Cut, 1.1 for Chop and
1.25 for Blunt. The importer requires a profile ID and damage type, and
skips missing or negative damage. Zero damage gives zero stamina damage.

### Class averages and matchup scores

The average target has 136.25 HP and 80 stamina, the arithmetic means of
Archer, Vanguard, Footman and Knight. The constructor takes HP first.
The same four classes contribute equally to the damage multipliers for
Cut (1), Chop (1.10625) and Blunt (1.2125).

```sh
python -B scripts/generate_matchups.py -w src/weapons -o matchups.csv
python -B scripts/generate_matchups.py -w src/weapons -o legacy.csv --legacy-damage
```

The default comparison uses the attack's damage type override when present
and the weapon type otherwise. Earlier scores used the weapon type alone
and checked for `Slash` instead of `Chop`. The legacy option reproduces
that behavior. The weights, attack selection and tie threshold are unchanged.
Scores express the weighted comparison of two profiles. They are not win
probabilities. The summary counts each weapon's self-comparison as a tie.

### Attack timing and target comparisons

The [metric helpers](src/metrics.ts) implement the phase definitions and
comparison formulas used by [Polehammer](https://polehammer.net/). They
read a profile without changing it. These are model estimates. The example
uses the local output of `npm run build` from the repository root.

```ts
import { AXE, HEAVY_MACE, KNIGHT, LONGSWORD, attackMetrics, attackTiming } from "./dist/index.js";

const offsets = attackTiming(LONGSWORD.attacks.slash.light);
// releaseStartMs 575, releaseEndMs 1050, neutralMs 1850, comboLinkMs 1200
const hit = attackMetrics(AXE, { swing: "slash", strength: "light" }, KNIGHT,
  { targetCount: 3, defender: HEAVY_MACE });
// 62.5 damage per target, 187.5 total, 3 hits to kill one Knight
const jab = attackMetrics(LONGSWORD, "jab", KNIGHT);
```

Offsets start at the beginning of Holding. Pass `true` as the second
argument to replace Windup with Riposte. After Release, add Recovery
for a return to neutral or Combo for the link to another attack. To find
the next release start, add the next attack's `releaseStartMs` to the
first attack's `comboLinkMs`. A missing or negative phase makes dependent
offsets unavailable. These sums assume an uninterrupted release. Thwack
depends on when contact interrupts the attack.

An absent action returns `undefined`. For a present action:

- `damagePerTarget` uses the target multiplier for the attack's damage type
  override or the weapon's type, then `horsebackMultiplier` (default 1).
  `staminaPerTarget` scales the stored block damage estimate by the same
  horseback factor. `blockedStaminaPerTarget` applies the defender's percent
  negation to that estimate, without rounding intermediate numbers.
- `totalDamage` and `totalStaminaDamage` use `targetCount` (default 1)
  only for attacks that cleave. Explicit overrides, including false, take
  precedence. Heavy swings and stabs default to cleaving. Light slashes
  and overheads use the weapon's Cut or Chop type. Special, sprint attack,
  sprint charge and throw default to one target. For additional actions
  without a cleave rule, multi-target totals remain undefined.
- `hitsToKill` rounds up the hits for one target. For `AVERAGE`, round up
  each class separately, then round up their mean. Zero damage gives zero
  output and no finite hit count. Missing estimates and negative markers
  stay unavailable. The aggregate `average` profile is not a direct action.

## Using this in your own project

This fork keeps the module name `chivalry2-weapons`. Version
`2.0.0-fork.1` is a prerelease with a wider weapon tag type and ESM JSON
import attributes. A consumer pinned to the community package at 1.0.6
needs an explicit dependency change. The commands below use a local archive.

From a clean checkout, with Node.js 24 and npm 11:

```sh
npm ci
npm run test:catalog
npm run test:package
npm pack
```

Keep lifecycle scripts enabled when **building from source**. The `prepare`
script compiles the library and checks `dist/` before packing. If it reports
an unexpected file, review that file or build in a fresh checkout. The check
leaves the file in place. The archive includes seven ESM modules, their
TypeScript declarations and the 44 catalog JSON files. The 31 standalone
profiles remain available in the source repository.

Copy the resulting archive to the consumer's root directory. Install and
check the public entry point without running install scripts:

```sh
npm install --ignore-scripts ./chivalry2-weapons-2.0.0-fork.1.tgz
node --input-type=module -e "import { ALL_WEAPONS } from 'chivalry2-weapons'; console.log(ALL_WEAPONS.length)"
```

Expect 44. Keep the archive available at the recorded path for subsequent
installs. The consumer resolves `dist/index.js` and `dist/index.d.ts` by
package name. The [package test](tests/test_package.mjs) checks the archive
inventory and integrity, installs it offline and runs a typed consumer.
See the [catalog types](src/weapon.ts) and [lookups](src/all_weapons.ts).

## Updating weapon attack data

1. Obtain AbilitiesOverride.json from the game files somehow. I've used FModel with great success.
2. Place it in the `raw_data` directory
3. Run `ingest-new-data.bat` from the project root directory
4. Submit a pull request

Changelog.txt will contain a readable set of stat changes.

`ingest-new-data.bat` processes WeaponLength measurements from `raw_data/range_test_iterations/` and writes the range statistics to `processed_data/range-output.json`.
