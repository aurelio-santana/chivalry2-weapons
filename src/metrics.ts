import { ALL_TARGETS, AVERAGE } from "./all_targets.js";
import type { Target } from "./target.js";
import { DamageType } from "./weapon.js";
import type { AbilityFields, Attacks, Weapon } from "./weapon.js";

type SwingName = "slash" | "overhead" | "stab";
export type AttackSelection =
  | { swing: SwingName; strength: "light" | "heavy" }
  | Exclude<keyof Attacks, SwingName | "average">;

export type ComparisonOptions = {
  targetCount?: number;
  horsebackMultiplier?: number;
  defender?: Pick<Weapon, "staminaDamageNegation">;
};

function available(value: number | undefined): value is number {
  return value !== undefined && Number.isFinite(value) && value >= 0;
}

function add(a: number | undefined, b: number | undefined) {
  return available(a) && available(b) ? a + b : undefined;
}

function scale(value: number | undefined, factor: number | undefined) {
  if (!available(value) || !available(factor)) return undefined;
  const result = value * factor;
  return Number.isFinite(result) ? result : undefined;
}

type Phases = Pick<AbilityFields, "holding" | "windup" | "riposte" | "release" | "recovery" | "combo">;

/** Uninterrupted phase offsets from the start of Holding, in milliseconds. */
export function attackTiming(attack: Phases, riposte = false) {
  const releaseStartMs = add(attack.holding, riposte ? attack.riposte : attack.windup);
  const releaseEndMs = add(releaseStartMs, attack.release);
  return {
    releaseStartMs,
    releaseEndMs,
    neutralMs: add(releaseEndMs, attack.recovery),
    // Add the next attack's Holding separately when chaining two attacks.
    comboLinkMs: add(releaseEndMs, attack.combo),
  };
}

function defaultCleave(selection: AttackSelection, type: DamageType) {
  if (typeof selection !== "string") {
    return selection.strength === "heavy" || selection.swing === "stab"
      || type === DamageType.CUT || type === DamageType.CHOP;
  }
  if (["special", "throw", "sprintAttack", "sprintCharge"].includes(selection)) return false;
  // The comparator supplies no default for additional actions.
  return undefined;
}

function hitsToKill(target: Target, damageFor: (t: Target) => number | undefined) {
  const targets = target === AVERAGE ? ALL_TARGETS.filter(t => t !== AVERAGE) : [target];
  let sum = 0;
  for (const current of targets) {
    const perHit = damageFor(current);
    if (!available(perHit) || perHit === 0 || !available(current.hp)) return undefined;
    sum += Math.ceil(current.hp / perHit);
  }
  return targets.length > 0 && Number.isFinite(sum) ? Math.ceil(sum / targets.length) : undefined;
}

/** Potential output under the Polehammer comparison model, without display rounding. */
export function attackMetrics(
  weapon: Weapon, selection: AttackSelection, target: Target, options: ComparisonOptions = {},
) {
  const { targetCount = 1, horsebackMultiplier = 1, defender } = options;
  if (!Number.isSafeInteger(targetCount) || targetCount < 1) {
    throw new RangeError("targetCount must be a positive integer");
  }
  if (!available(horsebackMultiplier)) throw new RangeError("Invalid horsebackMultiplier");

  const attack = typeof selection === "string"
    ? weapon.attacks[selection]
    : weapon.attacks[selection.swing][selection.strength];
  if (!attack) return undefined;

  const type = attack.damageTypeOverride ?? weapon.damageType;
  const cleaves = attack.cleaveOverride ?? defaultCleave(selection, weapon.damageType);
  const count = targetCount === 1 || cleaves === false ? 1 : cleaves ? targetCount : undefined;
  const negation = defender?.staminaDamageNegation ?? 0;
  const damageFor = (t: Target) => scale(scale(attack.damage, t.damageMultiplier(type)), horsebackMultiplier);
  const damage = damageFor(target);
  const stamina = scale(attack.staminaDamage, horsebackMultiplier);
  return {
    damageType: type,
    cleaves,
    damagePerTarget: damage,
    totalDamage: scale(damage, count),
    hitsToKill: hitsToKill(target, damageFor),
    staminaPerTarget: stamina,
    totalStaminaDamage: scale(stamina, count),
    blockedStaminaPerTarget: stamina !== undefined && available(negation) && negation <= 100
      ? stamina * ((100 - negation) / 100) : undefined,
  };
}
