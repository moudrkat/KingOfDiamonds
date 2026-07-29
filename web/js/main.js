/**
 * Orchestrator — wires engine, mathcore, personas, brains, viz, and ui
 * into the cinematic round loop.
 */

import { Game, Rule } from "./engine.js";
import { EquilibriumSim, buildCandidates, isDuelPhase } from "./mathcore.js";
import { HUMAN, PERSONAS, ROSTER, personaLine, personaMood } from "./personas.js";
import { MODEL_CHOICES, RemoteLLM, TinyLLM, buildMenuText, buildStateText } from "./llm.js";
import { SteeredLLM } from "./steered.js";
import { CobwebChart, ConvergenceChart, DepthGauges, DuelCycle, EquilibriumStrip } from "./viz.js";
import * as ui from "./ui.js";

const COLORS = {
  Kuzuryu: "#3987e5",
  Chishiya: "#d95926",
  Daimon: "#199e70",
  Yashige: "#c98500",
  Asuma: "#d55181",
  You: "#008300",
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------------------------------------------------------------------------
// Session
// ---------------------------------------------------------------------------

class Session {
  constructor({ mode, brain, speed }) {
    this.mode = mode;
    this.brain = brain; // null = math bots, else TinyLLM | RemoteLLM
    this.speed = speed;
    this.running = false;

    const duel = mode === "duel";
    this.playerNames = duel ? ["Chishiya", "You"] : mode === "table-you" ? [...ROSTER, "You"] : [...ROSTER];
    this.game = new Game(this.playerNames, {
      eliminationThreshold: duel ? -5 : -10,
      startingRules: duel ? [Rule.DUPLICATE_INVALIDATION, Rule.EXACT_MATCH_BONUS, Rule.ZERO_HUNDRED_COUNTER] : [],
    });

    this.meta = this.playerNames.map((name) => ({
      name,
      color: COLORS[name],
      avatar: name === "You" ? HUMAN.avatar : PERSONAS[name].avatar,
    }));

    ui.buildCards(this.meta, this.game.config.eliminationThreshold);
    ui.renderRulesBar(this.game.activeRules);
    ui.initHistoryTable(this.playerNames);

    this.convergence = new ConvergenceChart(document.getElementById("convergence"), this.meta);
    this.cobweb = new CobwebChart(document.getElementById("cobweb"));
    this.depth = new DepthGauges(document.getElementById("depth"), this.meta);
    this.strip = new EquilibriumStrip(document.getElementById("equilibrium"));
    this.duelCycle = new DuelCycle(document.getElementById("duel"));
    this.restartEquilibrium();
    if (isDuelPhase(this.game)) this.duelCycle.show();
  }

  d(ms) {
    return sleep(ms * this.speed);
  }

  restartEquilibrium() {
    const sim = new EquilibriumSim(this.game.alivePlayers.length, new Set(this.game.activeRules));
    this.strip.run(sim);
  }

  stressOf(name) {
    const score = this.game.players.get(name).score;
    return Math.min(1, Math.max(0, score / this.game.config.eliminationThreshold));
  }

  moodKey(name) {
    if (this.game.roundNumber === 0) return "open";
    if (isDuelPhase(this.game)) return "duel";
    const m = personaMood(this.game, name);
    return m === "desperate" ? "desperate" : "pick";
  }

  /** Decide one AI player's pick (+ line). Falls back to the persona bot on LLM failure. */
  async decide(name) {
    const menu = buildCandidates(this.game, name);
    const persona = PERSONAS[name];
    const botMove = persona.pick(this.game, menu, Math.random);
    let value = botMove.value;
    let line = personaLine(name, this.moodKey(name));

    if (this.brain) {
      const { menuText, letters, byLetter } = buildMenuText(menu.candidates);
      const act = await this.brain.act({
        personaPrompt: persona.llmPrompt,
        stateText: buildStateText(this.game, name),
        menuText,
        letters,
        stress: this.stressOf(name),
      });
      if (act) {
        value = byLetter[act.pickLetter].value;
        if (act.say) line = act.say;
      }
    }
    return { value, line };
  }

  async runRound() {
    if (this.running || this.game.finished) return;
    this.running = true;
    ui.els.nextBtn().classList.add("hidden");
    ui.clearRoundStates();
    ui.hideTarget();
    ui.setRoundBanner(`ROUND ${this.game.roundNumber + 1}`);
    ui.setPhase("the players are choosing…");

    const alive = this.game.aliveNames;
    for (const name of alive) ui.setThinking(name, true);

    // Human chooses in parallel with the AI table.
    const humanPromise = alive.includes("You") ? ui.requestHumanPick() : null;

    const decisions = {};
    for (const name of alive) {
      if (name === "You") continue;
      decisions[name] = await this.decide(name);
      ui.setThinking(name, false);
      ui.speak(name, null);
      await this.d(350);
    }
    if (humanPromise) {
      decisions["You"] = { value: await humanPromise, line: null };
      ui.setThinking("You", false);
    }

    // Dramatic reveal, one by one.
    ui.setPhase("reveal");
    for (const name of alive) {
      ui.revealPick(name, decisions[name].value, decisions[name].line);
      await this.d(650);
    }

    const choices = Object.fromEntries(alive.map((n) => [n, decisions[n].value]));
    const record = this.game.playRound(choices);
    const out = record.outcome;

    // Target count-up.
    await this.d(400);
    ui.showTarget(out.target, Math.max(200, 1400 * this.speed));
    await this.d(1600);

    ui.setOutcome(out.winners, out.invalidated, out.isExactMatch);
    ui.setPhase(this.describeOutcome(record));
    if (this.duelCycleVisible()) this.duelCycle.fire(record.choices);

    // Winner / trap lines.
    const zhFired = out.winners.length === 1 && record.choices[out.winners[0]] === 100 && Object.values(record.choices).includes(0);
    for (const w of out.winners) {
      if (w !== "You") ui.speak(w, personaLine(w, zhFired ? "trap" : "win"));
    }

    await this.d(700);
    ui.updateScores(record.scoresAfter, this.game.config.eliminationThreshold, this.game.aliveNames);
    ui.appendHistoryRow(record, this.playerNames);
    this.convergence.update(this.game.history);
    this.cobweb.update(this.game.history);
    this.depth.update(this.game.history);
    this.strip.mark(record.choices, (n) => COLORS[n]);

    // Eliminations, rule unlocks, endgame transitions.
    for (const name of record.eliminations) {
      await this.d(500);
      if (name !== "You") {
        // Final output, MEGASTEERED to chaos: a real steered model gets a
        // destructive coefficient; WebLLM gets destruction-level temperature;
        // math bots fall back to the scripted last words.
        let line = personaLine(name, "eliminated");
        let steered = false;
        if (this.brain?.dyingWords) {
          ui.setPhase(`${name} is dissolving — final output megasteered…`);
          const dying = await this.brain.dyingWords({ personaPrompt: PERSONAS[name].llmPrompt });
          if (dying) {
            line = dying;
            steered = true;
          }
        }
        if (steered) ui.speakDying(name, line);
        else ui.speak(name, line);
      }
      ui.eliminate(name);
      ui.setPhase(`${name} is eliminated. The acid pours.`);
      await this.d(1800);
    }
    for (const rule of record.rulesAdded) {
      ui.renderRulesBar(this.game.activeRules);
      ui.flashRuleUnlock(rule);
      await this.d(1200);
    }
    if (record.eliminations.length || record.rulesAdded.length) this.restartEquilibrium();
    if (this.duelCycleVisible()) this.duelCycle.show();

    if (this.game.finished) {
      const victor = this.game.winner;
      if (victor) {
        ui.crownVictor(victor.name);
        ui.setRoundBanner("GAME OVER");
        ui.setPhase(`${victor.name} survives the King of Diamonds.`);
        if (victor.name !== "You") ui.speak(victor.name, personaLine(victor.name, "victory"));
      } else {
        ui.setRoundBanner("GAME OVER");
        ui.setPhase("Nobody survives. The game keeps its diamonds.");
      }
      this.strip.stop();
      this.running = false;
      return;
    }

    this.running = false;
    if (ui.els.autoPlay().checked) {
      await this.d(1400);
      this.runRound();
    } else {
      ui.els.nextBtn().classList.remove("hidden");
    }
  }

  duelCycleVisible() {
    return isDuelPhase(this.game);
  }

  describeOutcome(record) {
    const out = record.outcome;
    const bits = [];
    if (out.winners.length === 0) bits.push("nobody wins");
    else bits.push(`${out.winners.join(" & ")} take${out.winners.length === 1 ? "s" : ""} the round`);
    if (out.isExactMatch) bits.push("EXACT MATCH — double penalty");
    if (out.invalidated.length) bits.push(`invalidated: ${out.invalidated.join(", ")}`);
    return bits.join(" · ");
  }
}

// ---------------------------------------------------------------------------
// Setup wiring
// ---------------------------------------------------------------------------

function radioValue(name) {
  return document.querySelector(`input[name="${name}"]:checked`)?.value;
}

function populateModels() {
  const sel = document.getElementById("model-select");
  for (const m of MODEL_CHOICES) {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = m.label;
    sel.appendChild(opt);
  }
}

async function prepareBrain() {
  const kind = radioValue("brains");
  if (kind === "bots") return null;
  if (kind === "remote") {
    const baseUrl = document.getElementById("remote-url").value.trim();
    const model = document.getElementById("remote-model").value.trim();
    if (!baseUrl || !model) {
      alert("Remote mode needs a base URL and a model name.");
      return undefined;
    }
    const steerOn = document.getElementById("remote-steer").checked;
    return new RemoteLLM({
      baseUrl,
      model,
      steering: steerOn ? { vector: document.getElementById("remote-vector").value.trim() || "stress", maxCoeff: 8 } : null,
    });
  }
  if (kind === "steered") {
    const llm = new SteeredLLM({
      modelUrl: document.getElementById("steered-model").value.trim(),
      vectorUrl: document.getElementById("steered-vector").value.trim() || null,
    });
    const prog = document.getElementById("llm-progress");
    const fill = document.getElementById("llm-progress-fill");
    const text = document.getElementById("llm-progress-text");
    prog.classList.remove("hidden");
    try {
      await llm.load(({ progress, text: t }) => {
        fill.style.width = `${Math.round(progress * 100)}%`;
        text.textContent = t;
      });
    } catch (err) {
      alert(`Steered model failed to load (${err?.message ?? err}) — falling back to math bots.`);
      return null;
    }
    prog.classList.add("hidden");
    return llm;
  }
  // Tiny LLM in-browser.
  if (!navigator.gpu) {
    alert("WebGPU is not available in this browser — falling back to math bots.");
    return null;
  }
  const llm = new TinyLLM();
  const prog = document.getElementById("llm-progress");
  const fill = document.getElementById("llm-progress-fill");
  const text = document.getElementById("llm-progress-text");
  prog.classList.remove("hidden");
  try {
    await llm.load(document.getElementById("model-select").value, ({ progress, text: t }) => {
      fill.style.width = `${Math.round(progress * 100)}%`;
      text.textContent = t;
    });
  } catch (err) {
    alert(`Model failed to load (${err?.message ?? err}) — falling back to math bots.`);
    return null;
  }
  prog.classList.add("hidden");
  return llm;
}

function init() {
  populateModels();
  ui.renderRulesBar(new Set());

  // No WebGPU → WebLLM can't run at all; gray it out with an explanation
  // instead of failing after a click. Steered mode still works via slow WASM.
  if (!navigator.gpu) {
    const llmRadio = document.querySelector('input[name="brains"][value="llm"]');
    llmRadio.disabled = true;
    llmRadio.closest("label").insertAdjacentHTML(
      "beforeend",
      ' <span class="hint">— needs WebGPU (Chrome/Edge 113+; on Linux enable chrome://flags Vulkan)</span>'
    );
    document
      .querySelector('input[name="brains"][value="steered"]')
      .closest("label")
      .insertAdjacentHTML("beforeend", ' <span class="hint">— no WebGPU here: will run on CPU, slowly</span>');
  }

  const brainRadios = document.querySelectorAll('input[name="brains"]');
  const refreshBrainUI = () => {
    const v = radioValue("brains");
    document.getElementById("model-select").classList.toggle("hidden", v !== "llm");
    document.getElementById("remote-config").classList.toggle("hidden", v !== "remote");
    document.getElementById("steered-config").classList.toggle("hidden", v !== "steered");
  };
  brainRadios.forEach((r) => r.addEventListener("change", refreshBrainUI));
  refreshBrainUI();

  async function startGame(overrides = {}) {
    const brain = "brain" in overrides ? overrides.brain : await prepareBrain();
    if (brain === undefined) return false; // invalid remote config
    ui.els.setup().classList.add("hidden");
    ui.els.game().classList.remove("hidden");
    ui.els.dashboard().classList.remove("hidden");
    const session = new Session({
      mode: overrides.mode ?? radioValue("mode"),
      brain,
      speed: overrides.speed ?? parseFloat(radioValue("speed")),
    });
    session.runRound();
    document.getElementById("next-btn").addEventListener("click", () => session.runRound());
    return true;
  }

  // One-click paths: math bots, cinematic pace, drama immediately.
  document.getElementById("quick-watch").addEventListener("click", () => {
    document.getElementById("auto-play").checked = true;
    startGame({ mode: "table", brain: null, speed: 1 });
  });
  document.getElementById("quick-duel").addEventListener("click", () => startGame({ mode: "duel", brain: null, speed: 1 }));

  document.getElementById("start-btn").addEventListener("click", async () => {
    const btn = document.getElementById("start-btn");
    btn.disabled = true;
    const ok = await startGame();
    if (!ok) btn.disabled = false;
  });

  document.getElementById("reset-btn").addEventListener("click", () => location.reload());
}

init();
