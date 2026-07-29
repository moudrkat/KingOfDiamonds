/**
 * Game engine — pure JS port of game/resolver.py, game/rules.py, game/engine.py.
 *
 * resolveRound() is pure; the Game class owns state.
 */

export const Rule = Object.freeze({
  DUPLICATE_INVALIDATION: "duplicate_invalidation",
  EXACT_MATCH_BONUS: "exact_match_bonus",
  ZERO_HUNDRED_COUNTER: "zero_hundred_counter",
});

export const RULE_INFO = Object.freeze({
  [Rule.DUPLICATE_INVALIDATION]: {
    name: "Duplicate Invalidation",
    short: "Same number = invalidated",
    description:
      "If two or more players choose the same number, their selections are invalidated. " +
      "They are disqualified from winning and each lose 1 point.",
  },
  [Rule.EXACT_MATCH_BONUS]: {
    name: "Exact Match Bonus",
    short: "Exact match = double penalty",
    description:
      "If the winner's chosen number exactly matches the target, all losers lose 2 points instead of 1.",
  },
  [Rule.ZERO_HUNDRED_COUNTER]: {
    name: "Zero-Hundred Counter",
    short: "100 beats 0",
    description:
      "If any player chooses 0, another player can win the round by choosing 100, " +
      "overriding the closest-to-target rule.",
  },
});

const RULE_PROGRESSION = [
  [1, Rule.DUPLICATE_INVALIDATION],
  [2, Rule.EXACT_MATCH_BONUS],
  [3, Rule.ZERO_HUNDRED_COUNTER],
];

export function rulesForEliminationCount(count) {
  return RULE_PROGRESSION.filter(([t]) => count >= t).map(([, r]) => r);
}

const EPSILON = 1e-9;

export function computeTarget(choices, multiplier) {
  const values = Object.values(choices);
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  return mean * multiplier;
}

export function findDuplicatePlayers(choices) {
  const counts = new Map();
  for (const n of Object.values(choices)) counts.set(n, (counts.get(n) ?? 0) + 1);
  return new Set(
    Object.entries(choices)
      .filter(([, n]) => counts.get(n) > 1)
      .map(([name]) => name)
  );
}

export function findZeroHundredWinner(choices, eligible) {
  const hasZero = Object.values(choices).some((n) => n === 0);
  if (!hasZero) return null;
  const hundredPickers = Object.entries(choices)
    .filter(([name, n]) => n === 100 && eligible.has(name))
    .map(([name]) => name);
  return hundredPickers.length === 1 ? hundredPickers[0] : null;
}

export function findClosestToTarget(choices, target, eligible) {
  if (eligible.size === 0) return [];
  let minDist = Infinity;
  for (const name of eligible) minDist = Math.min(minDist, Math.abs(choices[name] - target));
  return [...eligible].filter((name) => Math.abs(Math.abs(choices[name] - target) - minDist) < EPSILON);
}

/**
 * Resolve one round. Pure function.
 * @param {Object<string, number>} choices  player name -> integer choice
 * @param {Set<string>} activeRules  set of Rule values
 * @param {number} multiplier
 * @returns {{target: number, winners: string[], invalidated: string[], penalties: Object<string, number>, isExactMatch: boolean}}
 */
export function resolveRound(choices, activeRules, multiplier = 0.8) {
  const target = computeTarget(choices, multiplier);
  const allPlayers = new Set(Object.keys(choices));
  let eligible = new Set(allPlayers);
  let invalidated = new Set();

  if (activeRules.has(Rule.DUPLICATE_INVALIDATION)) {
    invalidated = findDuplicatePlayers(choices);
    eligible = new Set([...eligible].filter((p) => !invalidated.has(p)));
  }

  let winners = [];
  if (activeRules.has(Rule.ZERO_HUNDRED_COUNTER)) {
    const zh = findZeroHundredWinner(choices, eligible);
    if (zh !== null) winners = [zh];
  }
  if (winners.length === 0) winners = findClosestToTarget(choices, target, eligible);

  let isExactMatch = false;
  if (activeRules.has(Rule.EXACT_MATCH_BONUS) && winners.length > 0) {
    isExactMatch = winners.some((name) => Math.abs(choices[name] - target) < EPSILON);
  }

  const loserPenalty = isExactMatch ? -2 : -1;
  const penalties = {};
  for (const player of allPlayers) {
    if (winners.includes(player)) penalties[player] = 0;
    else if (invalidated.has(player)) penalties[player] = -1;
    else penalties[player] = loserPenalty;
  }

  return {
    target,
    winners: [...winners].sort(),
    invalidated: [...invalidated].sort(),
    penalties,
    isExactMatch,
  };
}

export const DEFAULT_CONFIG = Object.freeze({
  minChoice: 0,
  maxChoice: 100,
  multiplier: 0.8,
  eliminationThreshold: -10,
});

/** King of Diamonds game state machine. */
export class Game {
  constructor(playerNames, config = {}) {
    if (playerNames.length < 2) throw new Error("At least 2 players required");
    if (new Set(playerNames).size !== playerNames.length) throw new Error("Player names must be unique");

    this.config = { ...DEFAULT_CONFIG, ...config };
    this.players = new Map(playerNames.map((name) => [name, { name, score: 0, alive: true }]));
    this.activeRules = new Set(config.startingRules ?? []);
    this.history = [];
    this.roundNumber = 0;
    this.totalEliminations = 0;
    this.finished = false;
  }

  get alivePlayers() {
    return [...this.players.values()].filter((p) => p.alive);
  }

  get aliveNames() {
    return this.alivePlayers.map((p) => p.name);
  }

  get winner() {
    if (!this.finished) return null;
    return this.alivePlayers[0] ?? null;
  }

  /** Play one round with a choices object covering exactly the alive players. */
  playRound(choices) {
    if (this.finished) throw new Error("Game is finished");
    const aliveSet = new Set(this.aliveNames);
    const providedSet = new Set(Object.keys(choices));
    if (aliveSet.size !== providedSet.size || [...aliveSet].some((n) => !providedSet.has(n))) {
      throw new Error("Choices must cover exactly the alive players");
    }
    for (const [name, n] of Object.entries(choices)) {
      if (!Number.isInteger(n) || n < this.config.minChoice || n > this.config.maxChoice) {
        throw new Error(`Invalid choice ${n} for ${name}`);
      }
    }

    this.roundNumber += 1;
    const outcome = resolveRound(choices, this.activeRules, this.config.multiplier);

    for (const [name, delta] of Object.entries(outcome.penalties)) {
      this.players.get(name).score += delta;
    }

    const eliminations = [];
    for (const p of this.alivePlayers) {
      if (p.score <= this.config.eliminationThreshold) {
        p.alive = false;
        this.totalEliminations += 1;
        eliminations.push(p.name);
      }
    }

    const rulesAdded = [];
    for (const rule of rulesForEliminationCount(this.totalEliminations)) {
      if (!this.activeRules.has(rule)) {
        this.activeRules.add(rule);
        rulesAdded.push(rule);
      }
    }

    if (this.alivePlayers.length <= 1) this.finished = true;

    const record = {
      roundNumber: this.roundNumber,
      choices: { ...choices },
      outcome,
      eliminations,
      rulesAdded,
      scoresAfter: Object.fromEntries([...this.players.values()].map((p) => [p.name, p.score])),
      activeRules: [...this.activeRules],
    };
    this.history.push(record);
    return record;
  }
}
