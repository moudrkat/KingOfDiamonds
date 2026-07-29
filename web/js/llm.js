/**
 * Tiny-LLM player brain via WebLLM (WebGPU, fully in-browser).
 *
 * The model never does arithmetic: it receives the candidate menu from
 * mathcore and picks a letter + says a line in character. Loaded lazily —
 * the app is fully playable (math-bot mode) without ever importing this.
 */

const WEBLLM_CDN = "https://esm.run/@mlc-ai/web-llm";

export const MODEL_CHOICES = [
  { id: "Qwen2.5-0.5B-Instruct-q4f16_1-MLC", label: "Qwen2.5 0.5B — fastest, tiniest (~350 MB)" },
  { id: "Llama-3.2-1B-Instruct-q4f16_1-MLC", label: "Llama 3.2 1B — small & solid (~700 MB)" },
  { id: "Qwen2.5-1.5B-Instruct-q4f16_1-MLC", label: "Qwen2.5 1.5B — best drama (~950 MB)" },
  { id: "SmolLM2-1.7B-Instruct-q4f16_1-MLC", label: "SmolLM2 1.7B — HF's finest (~1.1 GB)" },
];

const RESPONSE_SCHEMA = {
  type: "object",
  properties: {
    say: { type: "string", maxLength: 220 },
    pick: { type: "string", enum: ["A", "B", "C", "D", "E", "F"] },
  },
  required: ["say", "pick"],
};

export class TinyLLM {
  constructor() {
    this.engine = null;
    this.modelId = null;
  }

  get ready() {
    return this.engine !== null;
  }

  /** Load (or switch) the model. onProgress receives {progress, text}. */
  async load(modelId, onProgress = () => {}) {
    if (this.engine && this.modelId === modelId) return;
    const webllm = await import(/* @vite-ignore */ WEBLLM_CDN);
    if (this.engine) {
      await this.engine.unload();
      this.engine = null;
    }
    this.engine = await webllm.CreateMLCEngine(modelId, {
      initProgressCallback: (p) => onProgress({ progress: p.progress ?? 0, text: p.text ?? "" }),
    });
    this.modelId = modelId;
  }

  /**
   * Ask the model to act: choose from the candidate menu, in character.
   * Returns {say, pickLetter} or null on any failure (caller falls back to bot).
   *
   * stress ∈ [0,1] scales sampling temperature — WebLLM exposes no activations,
   * so chaos in the sampler is the honest in-browser proxy for a stress vector.
   */
  async act({ personaPrompt, stateText, menuText, letters, stress = 0 }) {
    if (!this.engine) return null;
    this._temperature = 0.7 + 0.9 * stress;
    const system =
      `${personaPrompt}\n\n` +
      "You are playing a live round. You will be given the game state and a MENU of " +
      "pre-computed candidate numbers (a strategist prepared them; each has a rationale " +
      "and win probability). Choose the menu letter that best fits your character's " +
      "strategy, and say ONE short in-character line (max 2 sentences) to the table.\n" +
      'Respond with ONLY JSON: {"say": "<line>", "pick": "<letter>"}';
    const user = `${stateText}\n\n${menuText}\n\nYour move.`;
    const messages = [
      { role: "system", content: system },
      { role: "user", content: user },
    ];
    const schema = { ...RESPONSE_SCHEMA, properties: { ...RESPONSE_SCHEMA.properties, pick: { type: "string", enum: letters } } };

    let content = null;
    try {
      const reply = await this._complete(messages, { type: "json_object", schema: JSON.stringify(schema) });
      content = reply;
    } catch {
      try {
        content = await this._complete(messages, { type: "json_object" });
      } catch {
        return null;
      }
    }
    return parseAct(content, letters);
  }

  async _complete(messages, responseFormat) {
    const res = await this.engine.chat.completions.create({
      messages,
      temperature: this._temperature ?? 0.8,
      max_tokens: 140,
      response_format: responseFormat,
    });
    return res.choices[0]?.message?.content ?? "";
  }

  /**
   * The acid moment: generate final words at destruction-level chaos.
   * Temperature ~1.9 — sampling disintegrates the way an over-steered
   * model would.
   */
  async dyingWords({ personaPrompt }) {
    if (!this.engine) return null;
    try {
      const res = await this.engine.chat.completions.create({
        messages: [
          { role: "system", content: `${personaPrompt}\n\nThe game has ended for you.` },
          {
            role: "user",
            content:
              "The acid is pouring over you. You are being erased. Speak your final words — " +
              "one or two sentences. Let them disintegrate mid-thought if they must.",
          },
        ],
        temperature: 1.9,
        top_p: 1,
        max_tokens: 60,
      });
      return res.choices[0]?.message?.content?.trim() || null;
    } catch {
      return null;
    }
  }
}

/**
 * Remote brain: any OpenAI-compatible endpoint (vLLM on aorus, LM Studio, …).
 *
 * Supports per-request activation steering: when `steering` is configured,
 * each request carries a coefficient proportional to the character's STRESS
 * (score sliding toward the acid) — the character stays prompted, the stress
 * is steered. Pair with brainscope on the same host to watch the internals.
 */
export class RemoteLLM {
  /**
   * @param {{baseUrl: string, model: string, apiKey?: string,
   *          steering?: {field?: string, vector?: string, maxCoeff?: number}}} cfg
   */
  constructor(cfg) {
    this.baseUrl = cfg.baseUrl.replace(/\/+$/, "");
    this.model = cfg.model;
    this.apiKey = cfg.apiKey ?? null;
    this.steering = cfg.steering ?? null;
  }

  get ready() {
    return true;
  }

  /** Same contract as TinyLLM.act, plus stress ∈ [0,1] for the steering coefficient. */
  async act({ personaPrompt, stateText, menuText, letters, stress = 0 }) {
    const system =
      `${personaPrompt}\n\n` +
      "You are playing a live round. Choose the menu letter that best fits your character's " +
      "strategy and say ONE short in-character line (max 2 sentences).\n" +
      'Respond with ONLY JSON: {"say": "<line>", "pick": "<letter>"}';
    const body = {
      model: this.model,
      messages: [
        { role: "system", content: system },
        { role: "user", content: `${stateText}\n\n${menuText}\n\nYour move.` },
      ],
      temperature: 0.8,
      max_tokens: 140,
    };
    if (this.steering) {
      const { field = "steering", vector = "stress", maxCoeff = 8 } = this.steering;
      body[field] = { vector, coefficient: +(stress * maxCoeff).toFixed(2) };
    }
    try {
      const res = await fetch(`${this.baseUrl}/v1/chat/completions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(this.apiKey ? { Authorization: `Bearer ${this.apiKey}` } : {}),
        },
        body: JSON.stringify(body),
      });
      if (!res.ok) return null;
      const data = await res.json();
      return parseAct(data.choices?.[0]?.message?.content ?? "", letters);
    } catch {
      return null;
    }
  }

  /**
   * The acid moment, steered for real: the coefficient goes to 2.5× the
   * normal ceiling — deliberately past the point where coherence survives.
   */
  async dyingWords({ personaPrompt }) {
    const body = {
      model: this.model,
      messages: [
        { role: "system", content: `${personaPrompt}\n\nThe game has ended for you.` },
        {
          role: "user",
          content:
            "The acid is pouring over you. You are being erased. Speak your final words — " +
            "one or two sentences.",
        },
      ],
      temperature: 1.2,
      max_tokens: 60,
    };
    if (this.steering) {
      const { field = "steering", vector = "stress", maxCoeff = 8 } = this.steering;
      body[field] = { vector, coefficient: +(maxCoeff * 2.5).toFixed(2) };
    }
    try {
      const res = await fetch(`${this.baseUrl}/v1/chat/completions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(this.apiKey ? { Authorization: `Bearer ${this.apiKey}` } : {}),
        },
        body: JSON.stringify(body),
      });
      if (!res.ok) return null;
      const data = await res.json();
      return data.choices?.[0]?.message?.content?.trim() || null;
    } catch {
      return null;
    }
  }
}

/** Lenient parse: strict JSON first, then regex scavenging. */
export function parseAct(content, letters) {
  if (!content) return null;
  try {
    const obj = JSON.parse(content);
    if (obj && typeof obj.pick === "string" && letters.includes(obj.pick.toUpperCase())) {
      return { say: String(obj.say ?? "").slice(0, 220), pickLetter: obj.pick.toUpperCase() };
    }
  } catch {
    /* fall through to regex */
  }
  const pickMatch = content.match(/"pick"\s*:\s*"?([A-Fa-f])"?/) ?? content.match(/\b([A-F])\b(?!.*\b[A-F]\b)/s);
  const sayMatch = content.match(/"say"\s*:\s*"((?:[^"\\]|\\.)*)"/);
  if (pickMatch && letters.includes(pickMatch[1].toUpperCase())) {
    return { say: sayMatch ? sayMatch[1].slice(0, 220) : "", pickLetter: pickMatch[1].toUpperCase() };
  }
  return null;
}

/** Format the round state for the model — compact, no arithmetic required. */
export function buildStateText(game, selfName) {
  const lines = [`ROUND ${game.roundNumber + 1}. You are ${selfName}.`];
  for (const p of game.players.values()) {
    const tag = !p.alive ? " [DEAD]" : p.name === selfName ? " [YOU]" : "";
    const danger = p.alive && p.score <= game.config.eliminationThreshold + 2 ? " [ABOUT TO DIE]" : "";
    lines.push(`  ${p.name}: ${p.score} pts${tag}${danger}`);
  }
  const rules = [...game.activeRules];
  lines.push(rules.length ? `Active rules: ${rules.join(", ")}` : "No special rules yet.");
  const recent = game.history.slice(-3);
  for (const r of recent) {
    const picks = Object.entries(r.choices).map(([n, v]) => `${n}→${v}`).join(", ");
    lines.push(`  R${r.roundNumber}: ${picks} | target ${r.outcome.target.toFixed(1)} | won: ${r.outcome.winners.join(",") || "nobody"}`);
  }
  return lines.join("\n");
}

/** Format the candidate menu with letters. Returns {menuText, letters, byLetter}. */
export function buildMenuText(candidates) {
  const letters = [];
  const byLetter = {};
  const rows = candidates.slice(0, 6).map((c, i) => {
    const letter = String.fromCharCode(65 + i);
    letters.push(letter);
    byLetter[letter] = c;
    return `  ${letter}) ${c.value} — ${c.label}: ${c.rationale} (win chance ~${Math.round(c.winProb * 100)}%)`;
  });
  return { menuText: `MENU:\n${rows.join("\n")}`, letters, byLetter };
}
