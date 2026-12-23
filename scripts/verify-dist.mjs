import { readdirSync, readFileSync } from "node:fs";

// Only measured profiles have public IDs. Keep old build products and
// standalone records out of the archive without deleting local files.
const expected = new Set();
for (const file of readdirSync("src")) {
  if (file.endsWith(".ts")) {
    const name = file.slice(0, -3);
    expected.add(name + ".js");
    expected.add(name + ".d.ts");
  }
}
for (const file of readdirSync("src/weapons")) {
  if (!file.endsWith(".json") || file === "changelog.json") continue;
  const profile = JSON.parse(readFileSync("src/weapons/" + file, "utf8"));
  if ("id" in profile) expected.add("weapons/" + file);
}

function checkDirectory(prefix = "") {
  for (const entry of readdirSync("dist/" + prefix, { withFileTypes: true })) {
    const path = prefix + entry.name;
    if (entry.isDirectory() && path === "weapons") {
      checkDirectory(path + "/");
    } else if (!entry.isFile() || !expected.delete(path)) {
      throw new Error("Unexpected build output. Review dist/" + path + " before packing.");
    }
  }
}

checkDirectory();
if (expected.size) throw new Error("Missing build output: " + [...expected].join(", "));
