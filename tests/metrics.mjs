import assert from "node:assert/strict";

export function checkMetrics(api) {
  const { attackTiming, attackMetrics, ARCHER, KNIGHT, AVERAGE, LONGSWORD, AXE,
    HEAVY_MACE, FISTS, CANDELABRA, POLEHAMMER } = api;
  const slash = { swing: "slash", strength: "light" };
  const light = LONGSWORD.attacks.slash.light;
  assert.deepEqual(attackTiming(light), {
    releaseStartMs: 575, releaseEndMs: 1050, neutralMs: 1850, comboLinkMs: 1200,
  });
  assert.equal(attackTiming(POLEHAMMER.attacks.slash.light, true).releaseStartMs, 600);
  assert.equal(attackTiming(LONGSWORD.attacks.jab).releaseStartMs, undefined);
  assert.equal(attackTiming({ ...light, holding: 0 }).releaseStartMs, 225);
  assert.deepEqual(attackTiming({ ...light, recovery: -1 }), {
    releaseStartMs: 575, releaseEndMs: 1050, neutralMs: undefined, comboLinkMs: 1200,
  });

  const three = { targetCount: 3 };
  const axe = attackMetrics(AXE, slash, KNIGHT, three);
  assert.equal(axe.damagePerTarget, 62.5);
  assert.equal(axe.totalDamage, 187.5);
  assert.equal(axe.hitsToKill, 3);
  assert.equal(axe.totalStaminaDamage, 49.5);
  assert.equal(attackMetrics(HEAVY_MACE, slash, ARCHER, three).totalDamage, 40);
  assert.equal(attackMetrics(FISTS, slash, AVERAGE).hitsToKill, 8); // ceil((5 + 7 + 8 + 9) / 4)
  assert.equal(attackMetrics(FISTS, "throw", AVERAGE), undefined);
  assert.equal(attackMetrics(CANDELABRA, "spearCharge", ARCHER).damagePerTarget, undefined);
  assert.equal(attackMetrics(CANDELABRA, "spearCharge", ARCHER).staminaPerTarget, undefined);
  assert.equal(attackMetrics(LONGSWORD, "jab", ARCHER, three).totalDamage, undefined);
  const blocked = attackMetrics(POLEHAMMER, "special", KNIGHT, { defender: HEAVY_MACE });
  assert.equal(blocked.staminaPerTarget, 37.5);
  assert.equal(blocked.blockedStaminaPerTarget, 33.75);
  const mounted = attackMetrics(LONGSWORD, slash, ARCHER, { horsebackMultiplier: 1.5 });
  assert.equal(mounted.damagePerTarget, 60);
  assert.equal(mounted.staminaPerTarget, 18);
  assert.equal(mounted.hitsToKill, 2);
  const modified = structuredClone(LONGSWORD);
  modified.attacks.slash.light.damageTypeOverride = api.DamageType.BLUNT;
  assert.equal(attackMetrics(modified, slash, KNIGHT).damagePerTarget, 60);
  modified.attacks.slash.light.damage = 0;
  const zero = attackMetrics(modified, slash, KNIGHT);
  assert.equal(zero.totalDamage, 0);
  assert.equal(zero.hitsToKill, undefined);
  assert.throws(() => attackMetrics(AXE, slash, KNIGHT, { targetCount: 0 }), RangeError);
  assert.throws(() => attackMetrics(AXE, slash, KNIGHT, { horsebackMultiplier: NaN }), RangeError);

  let comparisons = 0;
  let explicitStops = 0;
  for (const weapon of api.ALL_WEAPONS) {
    for (const swing of ["slash", "overhead", "stab"]) {
      for (const strength of ["light", "heavy"]) {
        const attack = weapon.attacks[swing][strength];
        const selection = { swing, strength };
        for (const target of api.ALL_TARGETS) {
          const result = attackMetrics(weapon, selection, target, three);
          const single = attackMetrics(weapon, selection, target);
          const damage = attack.damage * target.damageMultiplier(attack.damageTypeOverride ?? weapon.damageType);
          assert.equal(result.damagePerTarget, damage);
          assert.equal(result.hitsToKill, single.hitsToKill);
          assert.equal(result.staminaPerTarget, attack.staminaDamage);
          assert.equal(result.totalDamage, result.cleaves ? damage * 3 : damage);
          if (attack.cleaveOverride === false) assert.equal(result.cleaves, false);
          comparisons++;
        }
        if (attack.cleaveOverride === false) explicitStops++;
      }
    }
  }
  assert.equal(comparisons, 1320);
  assert.equal(explicitStops, 6);
}
