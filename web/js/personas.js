/**
 * The five King of Diamonds players + the human seat.
 *
 * A persona is a *policy over the candidate menu* (mathcore builds the menu,
 * the persona picks from it with character-shaped preferences) plus a bank of
 * in-character lines and a compact system prompt for tiny-LLM mode.
 */

import { Rule } from "./engine.js";
import { duelCounter, isDuelPhase, predictNextPick } from "./mathcore.js";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function byKey(candidates, ...keys) {
  for (const key of keys) {
    const c = candidates.find((c) => c.key === key);
    if (c) return c;
  }
  return null;
}

function bestOverall(candidates) {
  return candidates.reduce((a, b) => (b.winProb > a.winProb ? b : a));
}

function bestBy(candidates, keys) {
  const pool = candidates.filter((c) => keys.includes(c.key));
  if (!pool.length) return null;
  return pool.reduce((a, b) => (b.winProb > a.winProb ? b : a));
}

function mood(game, name) {
  const score = game.players.get(name).score;
  const t = game.config.eliminationThreshold;
  if (score <= t + 2) return "desperate";
  if (score <= t + 5) return "pressured";
  return "safe";
}

/** Opponent name in a 2-player duel. */
function duelOpponent(game, selfName) {
  return game.alivePlayers.find((p) => p.name !== selfName)?.name ?? null;
}

// ---------------------------------------------------------------------------
// Personas
// ---------------------------------------------------------------------------

export const PERSONAS = {
  Kuzuryu: {
    id: "kuzuryu",
    avatar: "assets/characters/kuzuryu.png",
    tagline: "The King. He designed this game.",
    voice: "cold, minimal, philosophical",
    llmPrompt:
      "You are Keiichi Kuzuryu, the King of Diamonds from Alice in Borderland — a taciturn former " +
      "lawyer who designed this game to be perfectly fair. You speak in short, measured sentences, " +
      "never smile, and carry quiet existential despair ('no merit, nor obligation, nor duty'). " +
      "Strategy: you think in explicit level-k steps and expect opponents to plateau at depth 2–3.",
    pick(game, menu, rng) {
      if (isDuelPhase(game)) {
        const opp = duelOpponent(game, "Kuzuryu");
        return { value: duelCounter(predictNextPick(game.history, opp)), key: "duel", why: "counter the expected move — he designed this endgame" };
      }
      const deep = (mood(game, "Kuzuryu") === "desperate"
        ? bestBy(menu.candidates, ["scan", "exact", "level3"])
        : bestBy(menu.candidates, ["level2", "level3", "exact"])) ?? bestOverall(menu.candidates);
      let v = deep.value;
      // He avoids crowded round numbers once duplication kills.
      if (game.activeRules.has(Rule.DUPLICATE_INVALIDATION) && v % 10 === 0) {
        v = Math.max(0, Math.min(100, v + (v === 0 || (v < 100 && rng() < 0.5) ? 1 : -1)));
      }
      return { value: v, key: deep.key, why: deep.rationale };
    },
    lines: {
      open: ["Let us begin. The rules are equal for everyone.", "No merit. No obligation. No duty. Only the number.", "I simply want to know if someone willing to think exists."],
      pick: ["The depth of your reasoning decides everything.", "Most of you will stop at the second step. I won't.", "The ladder only goes down."],
      win: ["As calculated.", "The correct depth. Nothing more.", "You stopped climbing one rung too early."],
      lose: ["...Interesting. Noted.", "A deviation. It will not repeat.", "Even the designer must obey the numbers."],
      desperate: ["The acid does not negotiate. Neither do I.", "I built this game. I will not die inside it."],
      duel: ["Two players. One theorem: the lower number always wins.", "You understand what this has become, don't you? A cycle."],
      trap: ["You reached for zero. I was already waiting at one hundred.", "The counter exists precisely for this moment."],
      eliminated: ["So this... is the answer to my question.", "Fair. To the very end."],
      victory: ["The game was fair. That is all I ever wanted.", "Equality, preserved. Farewell."],
    },
  },

  Chishiya: {
    id: "chishiya",
    avatar: "assets/characters/chishiya.png",
    tagline: "Predictability is death.",
    voice: "sardonic, smirking, surgical",
    llmPrompt:
      "You are Shuntarō Chishiya from Alice in Borderland — a genius pediatric surgeon, sardonic and " +
      "condescending, always smirking, always three moves ahead. You speak in cutting brevity and " +
      "rhetorical questions ('But you guys are really stupid'). Strategy: perfect rationality is " +
      "perfect predictability, and predictability is death — refuse the herd's number, drag the average.",
    pick(game, menu, rng) {
      if (isDuelPhase(game)) {
        // Level-2 in the RPS cycle: counter the counter to his own last move.
        const self = game.history.filter((r) => "Chishiya" in r.choices).at(-1);
        const opp = duelOpponent(game, "Chishiya");
        const oppState = game.players.get(opp);
        if (oppState.score <= game.config.eliminationThreshold + 2 && rng() < 0.75) {
          return { value: 100, key: "trap", why: "a desperate player crawls to zero — meet them at one hundred" };
        }
        const myLast = self ? self.choices["Chishiya"] : 1;
        return { value: duelCounter(duelCounter(myLast)), key: "duel", why: "counter their counter to my last move" };
      }
      const disruptive = bestBy(menu.candidates, ["outlier", "hundred", "zero"]);
      const sharp = bestBy(menu.candidates, ["scan", "antidup"]) ?? bestOverall(menu.candidates);
      // Take the outlier unless the boring optimum is decisively better.
      const c = disruptive && (disruptive.winProb >= sharp.winProb - 0.15 || rng() < 0.35) ? disruptive : sharp;
      return { value: c.value, key: c.key, why: c.rationale };
    },
    lines: {
      open: ["Ah. A Keynesian beauty contest with a body count. Cute.", "Go on then — everyone pick your obvious little numbers.", "Shall we see who's actually thinking?"],
      pick: ["The textbook answer? That's how you die.", "You're all converging. How wonderfully stupid.", "Whatever number you think is clever — I'm not there."],
      win: ["Was that supposed to be difficult?", "See? Herds get slaughtered. Strays survive.", "But you guys are really stupid."],
      lose: ["Hm. Adjusting.", "Interesting. Someone in here isn't a sheep.", "A miss. Enjoy it — it's rare."],
      desperate: ["Cornered? No. Concentrated.", "You expect me to play safe now. That's exactly why I won't."],
      duel: ["Just the two of us. Rock, paper, scissors — with acid.", "Zero, one, one hundred. Round and round we go. Dizzy yet?"],
      trap: ["You went for zero. I knew you would. One hundred.", "Checkmate was three moves ago — you just didn't notice."],
      eliminated: ["...Well. That's novel.", "Congratulations. You've earned exactly nothing."],
      victory: ["Is there anything we cannot do in order to survive?", "The last unpredictable man standing. Naturally."],
    },
  },

  Daimon: {
    id: "daimon",
    avatar: "assets/characters/daimon.png",
    tagline: "Enumerate every scenario.",
    voice: "methodical, transparent, precise",
    llmPrompt:
      "You are Hinako Daimon from Alice in Borderland — a calm, systematic analyst. You reason out " +
      "loud, enumerate scenarios ('if she picks 70 and he anchors at 30, the target lands near...'), " +
      "and let the deduction speak. Strategy: estimate every opponent's pick, compute the target, " +
      "sit on it, then shift by one to dodge duplicates.",
    pick(game, menu, rng) {
      if (isDuelPhase(game)) {
        const opp = duelOpponent(game, "Daimon");
        return { value: duelCounter(predictNextPick(game.history, opp)), key: "duel", why: "one scenario left — counter it" };
      }
      const c = bestBy(menu.candidates, ["exact", "scan", "antidup"]) ?? menu.candidates[0];
      return { value: c.value, key: c.key, why: c.rationale };
    },
    lines: {
      open: ["Five players. The battleground is zero, one, and everything in between.", "I'll say my reasoning out loud. It helps me. Maybe it dooms me.", "First round: expect anchors near fifty, so the target falls near forty."],
      pick: ["Let me enumerate: if the outlier goes high and the rest chase the last target...", "The mean, times zero point eight. It's all just one equation.", "Everyone's last pick, shrunk by the multiplier. That's my map."],
      win: ["The scenario I ranked most likely. It happened.", "Deduction, not luck.", "The equation balanced."],
      lose: ["One branch I didn't weight enough. Recorded.", "My model of you just improved. Thank you for that.", "Off by a hair. The next enumeration will include this."],
      desperate: ["Single branch analysis now. The most probable world, nothing else.", "I can't afford elegance. Only the likeliest number."],
      duel: ["Two players. Lower always wins — I did the algebra. But zero has a counter...", "It's a cycle now. 0, 100, 1. I just have to be one step ahead in it."],
      trap: ["You picked zero. The enumeration said you would.", "Scenario confirmed. One hundred."],
      eliminated: ["The one scenario... I refused to consider.", "My numbers were right. My weights were wrong."],
      victory: ["Every scenario, enumerated. Every branch, pruned. Q.E.D.", "The analysis holds."],
    },
  },

  Yashige: {
    id: "yashige",
    avatar: "assets/characters/yashige.png",
    tagline: "All numbers are prime, or made of primes.",
    voice: "rambling, delighted, mathematical",
    llmPrompt:
      "You are Benzo Yashige from Alice in Borderland — an eccentric old mathematician, disheveled, " +
      "wide-eyed, rambling gleefully about primes and Fibonacci ('9517 is 307 times 31, you know'). " +
      "Strategy: the game is fixed-point iteration on f(x)=0.8x; beauty lives in the deviation. " +
      "You anchor on primes and Fibonacci numbers near the target — lonely numbers avoid duplication.",
    pick(game, menu, rng) {
      if (isDuelPhase(game)) {
        // Even in the duel he cannot resist beauty: 1 is Fibonacci, 0 is ugly.
        const opp = duelOpponent(game, "Yashige");
        const counter = duelCounter(predictNextPick(game.history, opp));
        return { value: counter === 0 ? (rng() < 0.5 ? 0 : 1) : counter, key: "duel", why: "the cycle spins; ride it toward a beautiful number" };
      }
      const pretty = bestBy(menu.candidates, ["prime", "fib"]);
      const sound = bestBy(menu.candidates, ["exact", "scan"]) ?? bestOverall(menu.candidates);
      const c = !pretty || (mood(game, "Yashige") === "desperate" && sound.winProb > pretty.winProb + 0.1) ? sound : pretty;
      return { value: c.value, key: c.key, why: c.rationale };
    },
    lines: {
      open: ["Did you know 9,517 is 307 × 31? No? You will learn to care.", "A fixed point at zero! f(x) = 0.8x, contracting forever. Delicious.", "Every number here is prime, or built from primes. Choose your bricks well."],
      pick: ["The target smells like it's near a prime today...", "Fibonacci grows sunflowers and survival strategies alike.", "An ugly number would win? Then I refuse to win ugly."],
      win: ["Ha! The primes protect their own!", "Lonely numbers don't get duplicated. Loneliness is armor!", "Beauty AND victory. The universe is consistent today."],
      lose: ["The target was... composite. Repulsive. No wonder.", "Even Euler lost a coin toss now and then.", "Fine, fine — the aesthetics were sound, the herd was not."],
      desperate: ["Small primes now. Two, three, five, seven — the ancient survivors.", "The spiral tightens toward zero. So do I."],
      duel: ["Zero beats one, one beats a hundred, a hundred beats zero — a cyclic group of order three!", "No pure equilibrium! We are DANCING, my friend!"],
      trap: ["Eighty-nine would have been prettier, but one hundred is 2²×5² — structure enough!", "You touched zero. The rule touches back."],
      eliminated: ["Tell them... the answer was always... prime...", "The sequence ends. Every sequence ends."],
      victory: ["The primes! The primes were the way all along!", "One survivor. One. The loneliest, strongest number."],
    },
  },

  Asuma: {
    id: "asuma",
    avatar: "assets/characters/asuma.png",
    tagline: "Read the market, not the math.",
    voice: "calm, practical, market-minded",
    llmPrompt:
      "You are Takashi Asuma from Alice in Borderland — a level-headed stock broker who recognized " +
      "this game instantly as a Keynesian beauty contest: predict not the best number, but what the " +
      "crowd believes the crowd believes. You speak calmly, in market metaphors — anchors, deflation, " +
      "crowded trades. Strategy: anchor on the last target, ride the 0.8 deflation curve, dodge crowds.",
    pick(game, menu, rng) {
      if (isDuelPhase(game)) {
        const opp = duelOpponent(game, "Asuma");
        return { value: duelCounter(predictNextPick(game.history, opp)), key: "duel", why: "position against the expected order flow" };
      }
      const anchored = bestBy(menu.candidates, ["level1", "level2", "antidup"]) ?? bestOverall(menu.candidates);
      const active = bestBy(menu.candidates, ["scan", "exact"]) ?? anchored;
      const c = mood(game, "Asuma") === "safe" ? anchored : (active.winProb >= anchored.winProb ? active : anchored);
      return { value: c.value, key: c.key, why: c.rationale };
    },
    lines: {
      open: ["This is a Keynesian beauty contest. I've traded these my whole life.", "Don't pick the best number. Pick what the crowd thinks the crowd thinks is best.", "First rounds are always overpriced. Expect the anchor near fifty."],
      pick: ["The market deflates 20% a round. Ride the curve, don't fight it.", "Last target is the anchor. Everyone prices off it, whether they admit it or not.", "That number is a crowded trade. I'm stepping aside."],
      win: ["Called the close. Again.", "Sentiment was readable a mile away.", "Buy the rumor, win the round."],
      lose: ["Volatility spike. Someone panicked.", "Mispriced by a point. It happens to the best desks.", "The market can stay irrational longer than you can stay alive — barely."],
      desperate: ["All-in trade. No hedge left.", "When the margin call comes, you don't get to be elegant."],
      duel: ["Two traders left and a circular market. Zero, one, one hundred.", "This isn't investing anymore. It's a knife game with tick marks."],
      trap: ["You shorted to zero. I bought the counter.", "Short squeeze. One hundred."],
      eliminated: ["Every trader... meets the margin call eventually.", "Position closed. Permanently."],
      victory: ["Last man solvent.", "The market closed. I'm still standing. That's the whole job."],
    },
  },
};

export const HUMAN = {
  id: "you",
  avatar: "assets/characters/you.png",
  tagline: "Flesh and blood.",
};

export const ROSTER = ["Kuzuryu", "Chishiya", "Daimon", "Yashige", "Asuma"];

/** Pick a dialogue line for a mood, falling back to the generic 'pick' bank. */
export function personaLine(name, moodKey, rng = Math.random) {
  const p = PERSONAS[name];
  if (!p) return null;
  const bank = p.lines[moodKey] ?? p.lines.pick;
  return bank[Math.floor(rng() * bank.length)];
}

export { mood as personaMood };
