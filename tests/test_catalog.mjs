import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { checkMetrics } from "./metrics.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const tsc = join(root, "node_modules/typescript/bin/tsc");
const profiles = join(root, "src/weapons");
const json = path => JSON.parse(readFileSync(path, "utf8"));
const files = readdirSync(profiles).filter(f => f.endsWith(".json") && f !== "changelog.json");
const entries = files.map(file => [file, json(join(profiles, file))]);
const standalone = entries.filter(([, data]) => !("id" in data));
const catalog = entries.filter(([, data]) => "id" in data);
assert.equal(standalone.length, 31);
assert.equal(catalog.length, 44);

// Compile a consumer against the emitted declarations and all standalone JSON.
function checkTypes(folder) {
  const imports = standalone.map(([file], i) =>
    `import p${i} from "../../src/weapons/${file}" with { type: "json" };`);
  const consumer = join(folder, "consumer.ts");
  writeFileSync(consumer, [
    ...imports,
    `import { ALL_WEAPONS, LONGSWORD, CANDELABRA, WeaponType, KNIGHT,
      attackTiming, attackMetrics } from "./dist/index.js";
    import type { StandaloneProfile, Weapon, WeaponTag, Swing, Attacks, AbilityFields } from "./dist/index.js";
    // Structural assignment alone would allow silently ignoring extra JSON keys.
    const actions: (keyof Attacks)[] = ${JSON.stringify([...new Set(entries.flatMap(([, w]) => Object.keys(w.attacks)))])};
    const fields: (keyof AbilityFields)[] = ${JSON.stringify(abilityFields())};
    const standalone: StandaloneProfile[] = [${standalone.map((_, i) => "p" + i).join(",")}];
    const weapons: Weapon[] = ALL_WEAPONS;
    const swing: Swing = LONGSWORD.attacks.slash;
    const direction: string = LONGSWORD.attacks.stab.heavy.direction;
    const cost: number = LONGSWORD.attacks.jab.staminaCost;
    const flag: number = LONGSWORD.attacks.shove.thwackOnHit;
    const average: number = LONGSWORD.attacks.average.light.cooldown;
    const estimate: number | undefined = CANDELABRA.attacks.spearCharge?.staminaDamage;
    const tags: WeaponTag[] = [WeaponType.SWORD, "Man At Arms"];
    const releaseMs: number | undefined = attackTiming(LONGSWORD.attacks.jab).releaseStartMs;
    const hit = attackMetrics(LONGSWORD, { swing: "slash", strength: "light" }, KNIGHT);
    const damage: number | undefined = hit?.damagePerTarget;
    // @ts-expect-error An average is not a direct attack.
    attackMetrics(LONGSWORD, "average", KNIGHT);
    // @ts-expect-error A swing requires a strength.
    attackMetrics(LONGSWORD, "slash", KNIGHT);
    // @ts-expect-error A standalone profile lacks required catalog metadata.
    const invalid: Weapon = standalone[0];
    // @ts-expect-error Public entries have an ID.
    const notStandalone: StandaloneProfile = LONGSWORD;
    // @ts-expect-error Direction labels are absent from averages.
    LONGSWORD.attacks.average.light.direction;
    // @ts-expect-error A missing stamina estimate must be handled.
    const required: number = CANDELABRA.attacks.spearCharge!.staminaDamage;
    // @ts-expect-error Arbitrary labels cannot enter the tag set.
    const unknownTag: WeaponTag = "Unknown";
    `
  ].join("\n"));
  execFileSync(process.execPath, [tsc, "--strict", "--noEmit", "--module", "NodeNext",
    "--target", "ESNext", "--resolveJsonModule", consumer], { cwd: root, stdio: "inherit" });
}

function abilityFields() {
  const rows = json(join(root, "raw_data/AbilitiesOverride.json"))[0].Rows;
  const fields = new Set(Object.values(rows).flatMap(row => Object.keys(row)));
  assert.equal(fields.size, 29);
  return [...fields].map(key => key[0].toLowerCase() + key.slice(1));
}

const folder = mkdtempSync(join(root, "tests/.catalog-"));
try {
  const out = join(folder, "dist");
  execFileSync(process.execPath, [tsc, "--outDir", out], { cwd: root, stdio: "inherit" });
  checkTypes(folder);
  const entry = join(out, "index.js");
  const api = await import(pathToFileURL(entry).href);
  checkMetrics(api);
  const targets = [api.ARCHER, api.VANGUARD, api.FOOTMAN, api.KNIGHT];
  for (const field of ["hp", "stamina"]) {
    assert.equal(api.AVERAGE[field], targets.reduce((sum, t) => sum + t[field], 0) / targets.length);
  }
  for (const [type, multiplier] of [["Cut", 1], ["Chop", 1.10625], ["Blunt", 1.2125]]) {
    assert.equal(api.AVERAGE.damageMultiplier(type), multiplier);
  }
  const { ALL_WEAPONS, weaponByName, weaponById, weaponAliases } = api;
  assert.equal(ALL_WEAPONS.length, 44);
  assert.deepEqual(readdirSync(join(out, "weapons")).sort(), catalog.map(([file]) => file).sort());
  for (const [file, data] of catalog) {
    const weapon = weaponById(data.id);
    assert.deepEqual(weapon, data, file);
    assert.equal(weaponByName(data.name), weapon);
    assert.ok(ALL_WEAPONS.includes(weapon));
    assert.ok(Object.values(api).includes(weapon), file);
  }
  assert.equal(weaponById("unknown"), undefined);
  assert.equal(weaponByName("Greatsword"), api.GREATSWORD);
  assert.ok(weaponAliases(api.MALRICS_GREATSWORD).includes("Greatsword"));
  assert.equal(weaponByName("1h spear"), undefined);
  assert.deepEqual(weaponAliases(api.ONE_HANDED_SPEAR), api.ONE_HANDED_SPEAR.alises);
  assert.deepEqual(weaponAliases({ aliases: ["a"], alises: ["a", "b"] }), ["a", "b"]);
  assert.deepEqual(weaponAliases({}), []);
  assert.equal(api.LONGSWORD.twoHanded, false);
  assert.ok(api.LONGSWORD.weaponTypes.includes(api.WeaponType.TWO_HANDED));
  assert.equal(api.CANDELABRA.attacks.spearCharge.staminaDamage, undefined);
  const tags = new Set(ALL_WEAPONS.flatMap(w => w.weaponTypes));
  for (const tag of api.EXTRA_WEAPON_TAGS) {
    assert.ok(tags.has(tag));
    assert.ok(!Object.values(api.WeaponType).includes(tag));
  }

  // A fresh process reads each deliberately corrupted copy without module caching.
  const path = join(out, "weapons/axe.json");
  const original = json(path);
  for (const field of ["classes", "subclasses", "damageType", "weaponTypes"]) {
    const invalid = field === "damageType" ? "Unknown" : ["Unknown"];
    writeFileSync(path, JSON.stringify({ ...original, [field]: invalid }));
    const attempt = spawnSync(process.execPath, [entry], { encoding: "utf8" });
    assert.notEqual(attempt.status, 0);
    assert.ok(attempt.stderr.includes("a." + field + ": unknown label Unknown"));
  }
  console.log("Checked 44 catalog weapons, 31 standalone profiles and 4 invalid label cases.");
} finally {
  rmSync(folder, { recursive: true, force: true });
}
