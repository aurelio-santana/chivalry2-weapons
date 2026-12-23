import ARGONS_SWORD_IMPORT from "./weapons/longsword__argon__citadel.json" with { type: "json" };
import AXE_IMPORT from "./weapons/axe.json" with { type: "json" };
import BATTLE_AXE_IMPORT from "./weapons/battle_axe.json" with { type: "json" };
import CANDELABRA_IMPORT from "./weapons/carryable__candelabra.json" with { type: "json" };
import CUDGEL_IMPORT from "./weapons/cudgel.json" with { type: "json" };
import DAGGER_IMPORT from "./weapons/dagger.json" with { type: "json" };
import DANE_AXE_IMPORT from "./weapons/dane_axe.json" with { type: "json" };
import EXECUTIONERS_AXE_IMPORT from "./weapons/executioners_axe.json" with { type: "json" };
import FALCHION_IMPORT from "./weapons/falchion.json" with { type: "json" };
import FISTS_IMPORT from "./weapons/fists.json" with { type: "json" };
import GLAIVE_IMPORT from "./weapons/glaive.json" with { type: "json" };
import GOEDENDAG_IMPORT from "./weapons/goedendag.json" with { type: "json" };
import GREATSWORD_IMPORT from "./weapons/greatsword.json" with { type: "json" };
import HALBERD_IMPORT from "./weapons/halberd.json" with { type: "json" };
import HATCHET_IMPORT from "./weapons/hatchet.json" with { type: "json" };
import HEAVY_MACE_IMPORT from "./weapons/heavy_mace.json" with { type: "json" };
import CAVALRY_SWORD_IMPORT from "./weapons/heavy_cavalry_sword.json" with { type: "json" };
import HIGHLAND_SWORD_IMPORT from "./weapons/highland_sword.json" with { type: "json" };
import JAVELIN_IMPORT from "./weapons/javelin.json" with { type: "json" };
import KATARS_IMPORT from "./weapons/katars.json" with { type: "json" };
import KNIFE_IMPORT from "./weapons/knife.json" with { type: "json" };
import LONGSWORD_IMPORT from "./weapons/longsword.json" with { type: "json" };
import MACE_IMPORT from "./weapons/mace.json" with { type: "json" };
import MALLET_IMPORT from "./weapons/throwing_mallet.json" with { type: "json" };
import MALRICS_GREATSWORD_IMPORT from "./weapons/greatsword__malric.json" with { type: "json" };
import MAUL_IMPORT from "./weapons/maul.json" with { type: "json" };
import MESSER_IMPORT from "./weapons/messer.json" with { type: "json" };
import MORNING_STAR_IMPORT from "./weapons/morning_star.json" with { type: "json" };
import ONE_HANDED_SPEAR_IMPORT from "./weapons/one_handed_spear.json" with { type: "json" };
import PICKAXE_IMPORT from "./weapons/pickaxe.json" with { type: "json" };
import POLEAXE_IMPORT from "./weapons/pole_axe.json" with { type: "json" };
import POLEHAMMER_IMPORT from "./weapons/polehammer.json" with { type: "json" };
import QUARTERSTAFF_IMPORT from "./weapons/quarterstaff.json" with { type: "json" };
import RAPIER_IMPORT from "./weapons/rapier.json" with { type: "json" };
import SHORT_SWORD_IMPORT from "./weapons/short_sword.json" with { type: "json" };
import SHOVEL_IMPORT from "./weapons/shovel.json" with { type: "json" };
import SLEDGEHAMMER_IMPORT from "./weapons/sledgehammer.json" with { type: "json" };
import SWORD_IMPORT from "./weapons/sword.json" with { type: "json" };
import THROWING_AXE_IMPORT from "./weapons/throwing_axe.json" with { type: "json" };
import TWO_HANDED_HAMMER_IMPORT from "./weapons/two_handed_hammer.json" with { type: "json" };
import SPEAR_IMPORT from "./weapons/spear.json" with { type: "json" };
import WAR_AXE_IMPORT from "./weapons/war_axe.json" with { type: "json" };
import WAR_CLUB_IMPORT from "./weapons/war_club.json" with { type: "json" };
import WARHAMMER_IMPORT from "./weapons/warhammer.json" with { type: "json" };

import { CharacterClass, CharacterSubclass } from "./classes.js";
import { DamageType, EXTRA_WEAPON_TAGS, WeaponType } from "./weapon.js";
import type { CatalogWeapon, Weapon } from "./weapon.js";

// JSON imports widen enum values to strings. Check the structure at compile
// time and narrow only the labels against the corresponding value sets.
type ImportedWeapon = Omit<CatalogWeapon, "classes" | "subclasses" | "weaponTypes" | "damageType"> & {
  classes: string[];
  subclasses: string[];
  weaponTypes: string[];
  damageType: string;
};

const classes = new Set<string>(Object.values(CharacterClass));
const subclasses = new Set<string>(Object.values(CharacterSubclass));
const tags = new Set<string>([...Object.values(WeaponType), ...EXTRA_WEAPON_TAGS]);
const damageTypes = new Set<string>(Object.values(DamageType));

function checkLabels(w: ImportedWeapon): asserts w is CatalogWeapon {
  for (const [field, values, allowed] of [
    ["classes", w.classes, classes],
    ["subclasses", w.subclasses, subclasses],
    ["weaponTypes", w.weaponTypes, tags],
    ["damageType", [w.damageType], damageTypes],
  ] as const) {
    for (const value of values) {
      if (!allowed.has(value)) throw new Error(w.id + "." + field + ": unknown label " + value);
    }
  }
}

function catalogWeapon(profile: ImportedWeapon): CatalogWeapon {
  checkLabels(profile);
  return profile;
}

export const ARGONS_SWORD = catalogWeapon(ARGONS_SWORD_IMPORT);
export const AXE = catalogWeapon(AXE_IMPORT);
export const BATTLE_AXE = catalogWeapon(BATTLE_AXE_IMPORT);
export const CANDELABRA = catalogWeapon(CANDELABRA_IMPORT);
export const CUDGEL = catalogWeapon(CUDGEL_IMPORT);
export const DAGGER = catalogWeapon(DAGGER_IMPORT);
export const DANE_AXE = catalogWeapon(DANE_AXE_IMPORT);
export const EXECUTIONERS_AXE = catalogWeapon(EXECUTIONERS_AXE_IMPORT);
export const FALCHION = catalogWeapon(FALCHION_IMPORT);
export const FISTS = catalogWeapon(FISTS_IMPORT);
export const GLAIVE = catalogWeapon(GLAIVE_IMPORT);
export const GOEDENDAG = catalogWeapon(GOEDENDAG_IMPORT);
export const GREATSWORD = catalogWeapon(GREATSWORD_IMPORT);
export const HALBERD = catalogWeapon(HALBERD_IMPORT);
export const HATCHET = catalogWeapon(HATCHET_IMPORT);
export const HEAVY_MACE = catalogWeapon(HEAVY_MACE_IMPORT);
export const CAVALRY_SWORD = catalogWeapon(CAVALRY_SWORD_IMPORT);
export const HIGHLAND_SWORD = catalogWeapon(HIGHLAND_SWORD_IMPORT);
export const JAVELIN = catalogWeapon(JAVELIN_IMPORT);
export const KATARS = catalogWeapon(KATARS_IMPORT);
export const KNIFE = catalogWeapon(KNIFE_IMPORT);
export const LONGSWORD = catalogWeapon(LONGSWORD_IMPORT);
export const MACE = catalogWeapon(MACE_IMPORT);
export const MALLET = catalogWeapon(MALLET_IMPORT);
export const MALRICS_GREATSWORD = catalogWeapon(MALRICS_GREATSWORD_IMPORT);
export const MAUL = catalogWeapon(MAUL_IMPORT);
export const MESSER = catalogWeapon(MESSER_IMPORT);
export const MORNING_STAR = catalogWeapon(MORNING_STAR_IMPORT);
export const ONE_HANDED_SPEAR = catalogWeapon(ONE_HANDED_SPEAR_IMPORT);
export const PICKAXE = catalogWeapon(PICKAXE_IMPORT);
export const POLEAXE = catalogWeapon(POLEAXE_IMPORT);
export const POLEHAMMER = catalogWeapon(POLEHAMMER_IMPORT);
export const QUARTERSTAFF = catalogWeapon(QUARTERSTAFF_IMPORT);
export const RAPIER = catalogWeapon(RAPIER_IMPORT);
export const SHORT_SWORD = catalogWeapon(SHORT_SWORD_IMPORT);
export const SHOVEL = catalogWeapon(SHOVEL_IMPORT);
export const SLEDGEHAMMER = catalogWeapon(SLEDGEHAMMER_IMPORT);
export const SWORD = catalogWeapon(SWORD_IMPORT);
export const THROWING_AXE = catalogWeapon(THROWING_AXE_IMPORT);
export const TWO_HANDED_HAMMER = catalogWeapon(TWO_HANDED_HAMMER_IMPORT);
export const SPEAR = catalogWeapon(SPEAR_IMPORT);
export const WAR_AXE = catalogWeapon(WAR_AXE_IMPORT);
export const WAR_CLUB = catalogWeapon(WAR_CLUB_IMPORT);
export const WARHAMMER = catalogWeapon(WARHAMMER_IMPORT);

export const ALL_WEAPONS: CatalogWeapon[] = [
  ARGONS_SWORD,
  AXE,
  BATTLE_AXE,
  CANDELABRA,
  CUDGEL,
  CAVALRY_SWORD,
  DAGGER,
  DANE_AXE,
  EXECUTIONERS_AXE,
  FALCHION,
  FISTS,
  GLAIVE,
  GOEDENDAG,
  GREATSWORD,
  HALBERD,
  HATCHET,
  HEAVY_MACE,
  HIGHLAND_SWORD,
  JAVELIN,
  KATARS,
  KNIFE,
  LONGSWORD,
  MACE,
  MALLET,
  MALRICS_GREATSWORD,
  MAUL,
  MESSER,
  MORNING_STAR,
  ONE_HANDED_SPEAR,
  PICKAXE,
  POLEAXE,
  POLEHAMMER,
  QUARTERSTAFF,
  RAPIER,
  SHORT_SWORD,
  SHOVEL,
  SLEDGEHAMMER,
  SWORD,
  THROWING_AXE,
  TWO_HANDED_HAMMER,
  SPEAR,
  WAR_AXE,
  WAR_CLUB,
  WARHAMMER,
]

export function weaponByName(name: string): CatalogWeapon | undefined {
  return ALL_WEAPONS.find((w) => w.name === name);
}

export function weaponById(id: string): CatalogWeapon | undefined {
  return ALL_WEAPONS.find((w) => w.id === id);
}

// Alias matches may coincide with another weapon's canonical name.
export function weaponAliases(weapon: Pick<Weapon, "aliases" | "alises">): string[] {
  return [...new Set([...(weapon.aliases ?? []), ...(weapon.alises ?? [])])];
}
