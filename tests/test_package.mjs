import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const json = path => JSON.parse(readFileSync(path, "utf8"));
const pkg = json(join(root, "package.json"));
const lock = json(join(root, "package-lock.json"));
assert.equal(lock.version, pkg.version);
assert.equal(lock.packages[""].version, pkg.version);
assert.equal(lock.packages["node_modules/typescript"].version, pkg.devDependencies.typescript);

const temp = mkdtempSync(join(root, "tests/.pack-"));
const source = join(temp, "source");
const consumer = join(temp, "consumer");
const npm = [process.env.npm_execpath, "--offline", "--no-audit", "--no-fund",
  "--cache", join(temp, "cache")];
const pack = [...npm, "pack", "--json", "--silent", "--pack-destination", temp];

try {
  // Start without dist, using the compiler already installed by npm ci.
  mkdirSync(source);
  for (const name of ["package.json", "tsconfig.json", "LICENSE", "README.md", "src", "scripts/verify-dist.mjs"]) {
    cpSync(join(root, name), join(source, name), { recursive: true });
  }
  const [report] = JSON.parse(execFileSync(process.execPath, pack, { cwd: source, encoding: "utf8" }));
  const archive = join(temp, report.filename);
  const digest = createHash("sha512").update(readFileSync(archive)).digest("base64");
  assert.equal(report.integrity, "sha512-" + digest);
  const files = report.files.map(f => f.path);
  const expected = ["LICENSE", "README.md", "package.json"];
  for (const name of ["index", "weapon", "target", "classes", "all_weapons", "all_targets", "metrics"]) {
    expected.push("dist/" + name + ".js", "dist/" + name + ".d.ts");
  }
  const profiles = join(source, "src/weapons");
  for (const name of readdirSync(profiles)) {
    if (name.endsWith(".json") && name !== "changelog.json" && "id" in json(join(profiles, name))) {
      expected.push("dist/weapons/" + name);
    }
  }
  assert.equal(expected.length, 61);
  assert.deepEqual(files.sort(), expected.sort());

  // Install the tarball without lifecycle scripts. The consumer has no build step
  // for the library and imports only by package name.
  mkdirSync(consumer);
  writeFileSync(join(consumer, "package.json"), JSON.stringify({ private: true, type: "module" }));
  execFileSync(process.execPath, [...npm, "install", "--ignore-scripts", archive], { cwd: consumer });
  const installed = join(consumer, "node_modules", pkg.name);
  const manifest = json(join(installed, "package.json"));
  const entry = json(join(consumer, "package-lock.json")).packages["node_modules/" + pkg.name];
  assert.equal(manifest.version, pkg.version);
  assert.equal(entry.integrity, report.integrity);
  assert.equal(manifest.main, "./dist/index.js");
  assert.equal(manifest.types, "./dist/index.d.ts");
  assert.ok(existsSync(join(installed, manifest.types)));
  assert.ok(!existsSync(join(installed, "src")));
  const example = `
    import { ALL_WEAPONS, LONGSWORD, AXE, KNIGHT, AVERAGE, attackMetrics,
      attackTiming, weaponById, weaponAliases, ONE_HANDED_SPEAR } from "chivalry2-weapons";
    import type { CatalogWeapon } from "chivalry2-weapons";
    const weapons: CatalogWeapon[] = ALL_WEAPONS;
    if (weapons.length !== 44 || weaponById("l") !== LONGSWORD) throw Error("catalog");
    if (weaponAliases(ONE_HANDED_SPEAR).length !== 4) throw Error("aliases");
    if (AVERAGE.hp !== 136.25 || AVERAGE.stamina !== 80) throw Error("average target");
    if (attackTiming(LONGSWORD.attacks.slash.light).neutralMs !== 1850) throw Error("timing");
    const hit = attackMetrics(AXE, { swing: "slash", strength: "light" }, KNIGHT);
    if (hit?.damagePerTarget !== 62.5) throw Error("damage");
    // @ts-expect-error A swing requires a strength.
    if (false) attackMetrics(AXE, "slash", KNIGHT);
  `;
  writeFileSync(join(consumer, "consumer.ts"), example);
  const tsc = [join(root, "node_modules/typescript/bin/tsc"), "--strict", "--target", "ESNext", "consumer.ts"];
  execFileSync(process.execPath, [...tsc, "--module", "NodeNext"], { cwd: consumer, stdio: "inherit" });
  execFileSync(process.execPath, ["consumer.js"], { cwd: consumer, stdio: "inherit" });
  execFileSync(process.execPath, [...tsc, "--module", "ESNext", "--moduleResolution", "node", "--noEmit"],
    { cwd: consumer, stdio: "inherit" });

  // A stale output must stop packaging without deleting the file.
  const extra = join(source, "dist/weapons/unexpected.json");
  writeFileSync(extra, "{}");
  const invalid = spawnSync(process.execPath, [...npm, "pack", "--dry-run"], { cwd: source, encoding: "utf8" });
  assert.notEqual(invalid.status, 0);
  assert.match(invalid.stdout + invalid.stderr, /Unexpected build output.*unexpected\.json/);
  assert.equal(readFileSync(extra, "utf8"), "{}");
  console.log("Verified", report.filename, "with", files.length, "files and a standalone ESM consumer.");
} finally {
  rmSync(temp, { recursive: true, force: true });
}
