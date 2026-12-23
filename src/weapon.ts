import type { CharacterClass, CharacterSubclass } from "./classes.js";

export type Attacks = {
  jab?: AdditionalAbility;
  shove?: AdditionalAbility;
  sprintShove?: AdditionalAbility;
  horseSpecial?: AdditionalAbility;
  spearPlant?: AdditionalAbility;
  spearCharge?: AdditionalAbility;
  headbutt?: AdditionalAbility;
  shootBow?: AdditionalAbility;
  crossbowAttack?: AdditionalAbility;
  use?: AdditionalAbility;
  emote?: AdditionalAbility;
  fistSpecial?: AdditionalAbility;
  shootBallista?: AdditionalAbility;
  shootCatapult?: AdditionalAbility;
  average: Swing;
  slash: Swing;
  overhead: Swing;
  stab: Swing;
  sprintAttack?: SpecialAttack;
  sprintCharge?: SpecialAttack;
  special?: SpecialAttack;
  throw?: SpecialAttack;
};

type AttackCore = {
  damage: number;
  holding: number;
  windup: number;
  release: number;
  recovery: number;
  combo: number;
  thwack: number;
  riposte: number;
  turnLimitStrength: number;
  verticalTurnLimitStrength: number;
  reverseTurnLimitStrength: number;
};

// Direct ability rows have 29 fields. Direction markers remain strings.
export type AbilityFields = AttackCore & {
  feint: number;
  hitSuccess: number;
  blocked: number;
  worldHit: number;
  staminaCost: number;
  playRate: number;
  drawStrength: number;
  worldHitStartPercentage: number;
  worldHitStopPercentage: number;
  thwackOnHit: number;
  hitSuccessOnHit: number;
  direction: string;
  altDirection: string;
  cooldown: number;
  weaponTipCheckReverse: number;
  weaponTipCheckReverseAlt: number;
  weaponTipCheckDisable: number;
  comboFromBlocked: number;
};

type AttackOverrides = {
  cleaveOverride?: boolean;
  damageTypeOverride?: DamageType;
};

export type AdditionalAbility = AbilityFields & AttackOverrides & {
  staminaDamage?: number;
  range?: number;
};

// Keep the existing core sufficient for callers constructing attacks.
export type MeleeAttack = AttackCore & Partial<AbilityFields> & AttackOverrides & {
  staminaDamage: number;
};

export type SpecialAttack = MeleeAttack & { range?: number };

export type Swing<T = MeleeAttack> = {
  range: number;
  altRange: number;
  light: T;
  heavy: T;
};

export type Weapon = {
  id: string;
  name: string;
  aliases?: string[];
  alises?: string[]; // Original spelling on One Handed Spear.
  twoHanded?: boolean; // Independent of the handedness tag.
  classes: CharacterClass[];
  subclasses: CharacterSubclass[];
  weaponTypes: WeaponTag[];
  damageType: DamageType;
  staminaDamageNegation?: number;
  attacks: Attacks;
};

type DirectAttack = AbilityFields & MeleeAttack;
type AverageAttack = Omit<AbilityFields, "direction" | "altDirection"> & {
  staminaDamage: number;
};

type SwingName = "slash" | "overhead" | "stab";
type SpecialName = "sprintAttack" | "sprintCharge" | "special" | "throw";

// Stronger guarantees for the measured catalog than for user-created weapons.
export type CatalogAttacks = Omit<Attacks, SwingName | SpecialName | "average"> &
  Record<SwingName, Swing<DirectAttack>> &
  Partial<Record<SpecialName, SpecialAttack & AbilityFields>> & {
    average: Swing<AverageAttack>;
    jab: DirectAttack;
    shove: DirectAttack;
    sprintShove: DirectAttack;
  };

export type CatalogWeapon = Omit<Weapon, "attacks"> & { attacks: CatalogAttacks };

// Standalone JSON profiles can contain empty swing variants and retained averages.
type PartialSwing = {
  range?: number;
  altRange?: number;
  light?: Partial<AdditionalAbility>;
  heavy?: Partial<AdditionalAbility>;
};

export type StandaloneProfile = {
  id?: never;
  name: string;
  attacks: Partial<Record<SwingName | "average", PartialSwing>> &
    Partial<Record<Exclude<keyof Attacks, SwingName | "average">, AdditionalAbility>>;
};

export type ProjectileDamage = {
  head: number;
  torso: number;
  legs: number;
};

export enum DamageType {
  CUT = "Cut",
  CHOP = "Chop",
  BLUNT = "Blunt"
};

export enum WeaponType {
  AXE = "Axe",
  HAMMER = "Hammer",
  CLUB = "Club",
  TOOL = "Tool",
  POLEARM = "Polearm",
  SPEAR = "Spear",
  SWORD = "Sword",
  Dagger = "Dagger",
  BOW = "Bow",
  TWO_HANDED = "Two Handed",
  ONE_HANDED = "One Handed",
};

// These labels occur in weaponTypes but are not additional filter presets.
export const EXTRA_WEAPON_TAGS = [
  "Carryable", "Prop", "Mace", "Champion Weapon", "Man At Arms"
] as const;

export type WeaponTag = WeaponType | typeof EXTRA_WEAPON_TAGS[number];
