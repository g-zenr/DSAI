const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e; };
const row = values => { const tr = document.createElement("tr"); values.forEach(v => tr.append(el("td", show(v)))); return tr; };
const show = v => v ?? "unavailable";
const getJson = async url => (await fetch(url)).json();
const names = { CUDA0: "ROG graphics (RTX 4050)", RPC0: "Acer graphics (over network)", CPU_Mapped: "ROG system memory" };
let last = {};
const pings = [];
function inline(text) {
  return text.split("\n").flatMap((line, i) => {
    const heading = line.match(/^#{1,6}\s+(.*)/);
    const parts = (heading ? heading[1].replaceAll("**", "") : line).split("**");
    const nodes = heading ? [el("strong", parts.join(""))] : parts.map((p, j) => j % 2 ? el("strong", p) : document.createTextNode(p));
    return i ? [document.createTextNode("\n"), ...nodes] : nodes;
  });
}
function formatted(text) {
  return text.split(/^```.*$/m).flatMap((part, i) => i % 2 ? [el("code", part.replace(/^\n|\n$/g, ""))] : inline(part));
}
const totals = {runs: 0, prompt: 0, answer: 0};
const handled = {};
let lastHandled = {};
let lastSpeed = null;
let busy = false;
function ready(state) {
  $("submit").disabled = busy || state !== "ready";
  $("submit").textContent = state === "loading" ? "Loading…" : "Send";
}
const laptops = {CUDA0: "ROG (RTX 4050)", RPC0: "Acer (RTX 2050)"};
function devices() {
  const layers = last.layers ?? {};
  const all = Object.values(layers).reduce((a, b) => a + b, 0);
  $("devices").replaceChildren(...Object.entries(layers).map(([d, n]) => row([laptops[d] ?? d, n,
    `${Math.round(100 * n / all)}%`, lastSpeed ?? "-", lastHandled[d] ?? "-", handled[d] ?? 0])));
}

let drawn = "";
function layerStrip() {
  const entries = Object.entries(last.layers ?? {});
  const key = JSON.stringify(entries);
  if (key === drawn) return;
  drawn = key;
  let number = 0;
  $("layers").replaceChildren(...entries.flatMap(([d, n]) => Array.from({length: n}, () => {
    const block = el("span", String(++number), d.startsWith("RPC") ? "block acer" : "block");
    block.title = `Layer ${number}: ${laptops[d] ?? d}`;
    return block;
  })));
  let from = 1;
  $("layertext").textContent = entries.length
    ? entries.map(([d, n]) => { const part = `${laptops[d] ?? d}: layers ${from} to ${from + n - 1}`; from += n; return part; }).join(" · ") + ". Each token passes through them in order."
    : "Shown once the model has loaded.";
}

function compare(rows) {
  const models = {};
  rows.forEach(r => {
    const speed = r.summary.generation_tps?.median;
    const side = /^ROG only/.test(r.execution_mode) ? "rog" : /^(both|distributed)/.test(r.execution_mode) ? "pair" : null;
    if (speed === undefined || !side) return;
    models[r.model] ??= {rog: [], pair: []};
    models[r.model][side].push(speed);
  });
  const span = v => v.length > 1 ? `${Math.min(...v)} to ${Math.max(...v)}` : String(v[0]);
  $("compare").replaceChildren(...Object.entries(models).filter(([, m]) => m.rog.length && m.pair.length).map(([name, m]) => {
    const ratio = Math.max(...m.pair) / m.rog[0];
    const verdict = ratio > 1.25 ? "Two laptops faster" : ratio < 0.8 ? "ROG alone faster" : "About the same";
    return row([name.replace(".gguf", ""), span(m.rog), span(m.pair), verdict]);
  }));
}

const runs = [["Time", "Mode", "Model", "Question", "Prompt tokens", "Answer tokens", "Total tokens", "First word ms", "Tokens/s", "Total ms", "Ping ms"]];
$("csv").addEventListener("click", () => {
  // A leading = + - or @ would be read as a formula by a spreadsheet.
  const cell = v => `"${String(v ?? "").replace(/^[=+\-@]/, "'$&").replaceAll('"', '""')}"`;
  const link = el("a", "");
  link.href = URL.createObjectURL(new Blob([runs.map(r => r.map(cell).join(",")).join("\r\n")], {type: "text/csv"}));
  link.download = "my-runs.csv";
  link.click();
  URL.revokeObjectURL(link.href);
});
let abort = null;
$("stop").addEventListener("click", () => abort?.abort());
$("prompt").addEventListener("keydown", e => {
  if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
  e.preventDefault();
  if (!$("submit").disabled) $("form").requestSubmit();
});
$("examples").addEventListener("click", e => {
  if (e.target.tagName !== "BUTTON") return;
  $("prompt").value = e.target.textContent;
  if ($("submit").disabled) $("prompt").focus(); else $("form").requestSubmit();
});
document.querySelector("nav").addEventListener("click", e => {
  const view = e.target.dataset?.view;
  if (!view) return;
  document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b === e.target));
  ["chat", "hood"].forEach(id => { $(id).hidden = id !== view; });
});

let talk = [];
const empty = $("empty");
$("new").addEventListener("click", () => {
  abort?.abort();
  talk = [];
  $("messages").replaceChildren(empty);
});
function bubble(cls) {
  const box = el("div", "", `msg ${cls}`);
  empty.remove();
  $("messages").append(box);
  return box;
}
// Old turns are dropped so the chat plus a long answer still fits in the model's context.
function recent(messages, limit = 6000) {
  const kept = [...messages];
  while (kept.length > 1 && kept.reduce((n, m) => n + m.content.length, 0) > limit) kept.splice(0, 2);
  return kept;
}

async function status() {
  try {
    const s = await getJson("/api/status");
    last = s;
    ready(s.inference_server);
    pings.push(s.ping_ms); if (pings.length > 24) pings.shift();
    const ok = pings.filter(p => p !== null);
    $("overview").textContent = `Mode: ${s.execution_mode} · Model server: ${s.inference_server} · Model: ${s.model} · Ping to Acer: ${s.ping_ms === null ? "no reply" : s.ping_ms + " ms"} (recent worst ${ok.length ? Math.max(...ok) : "-"} ms, ${pings.length - ok.length} of ${pings.length} lost) · Updated ${new Date(s.timestamp).toLocaleTimeString()}`;
    const chip = (text, cls) => el("span", text, `chip ${cls}`);
    const state = s.inference_server === "ready" ? "good" : s.inference_server === "loading" ? "wait" : "bad";
    $("chips").replaceChildren(chip(`Model ${s.inference_server}`, state), chip(s.model.replace(".gguf", ""), ""),
      chip(s.execution_mode, ""), chip(s.ping_ms === null ? "Acer: no reply" : `Acer ping ${s.ping_ms} ms`, s.ping_ms === null ? "bad" : ""));
    $("nodes").replaceChildren(...s.nodes.map(n => {
      const card = el("div", "", `card ${n.role}${n.state === "not in use" ? " off" : ""}`);
      card.append(el("strong", n.name), el("div", `${n.role} · ${n.state}${n.ip ? " · " + n.ip : ""}`));
      n.gpus.forEach(x => card.append(el("div", x.name),
        el("div", `VRAM ${show(x.used_mib)}/${show(x.total_mib)} MiB · ${show(x.util_pct)}% busy · ${show(x.temp_c)} °C`)));
      if (!n.gpus.length) card.append(el("div", "Live GPU use can't be read from here."));
      return card;
    }));
    $("alloc").replaceChildren(...Object.entries(s.allocation).map(([d, a]) => row([names[d] ?? d, a.model ?? "-", a.KV ?? "-", a.compute ?? "-"])));
    devices();
    layerStrip();
  } catch { $("overview").textContent = "STALE: dashboard server unreachable"; $("chips").replaceChildren(el("span", "Page server unreachable", "chip bad")); }
}

async function history() {
  const rows = await getJson("/api/results");
  compare(rows);
  $("results").replaceChildren(...rows.map(r => row([r.test_id, r.execution_mode, r.model, r.summary.ttft_ms?.median,
    r.summary.generation_tps?.median, r.summary.latency_ms?.median, r.gpu_peak.used_mib, r.errors.length])));
}

async function logs() {
  const level = $("level").value;
  const lines = await getJson("/api/logs");
  $("logs").textContent = lines.filter(l => !level || l.includes(`"level": "${level}"`)).join("\n") || "No entries";
}

$("form").addEventListener("submit", async e => {
  e.preventDefault();
  const prompt = $("prompt").value.trim();
  if (!prompt || busy) return;
  busy = true;
  $("submit").disabled = true;
  $("prompt").value = "";
  const question = {role: "user", content: prompt};
  const sent = recent([...talk, question]);
  const history = talk;
  bubble("user").textContent = prompt;
  const box = bubble("bot");
  const body = el("span", ""), meta = el("span", "", "meta");
  box.append(body, meta);
  const scroll = () => { $("messages").scrollTop = $("messages").scrollHeight; };
  const started = Date.now();
  const timer = setInterval(() => { meta.textContent = `Waiting for the first word… ${Math.round((Date.now() - started) / 1000)} s`; }, 500);
  meta.textContent = "Waiting for the first word…";
  scroll();
  let r, partial = "";
  const render = () => {
    const atEnd = $("messages").scrollHeight - $("messages").scrollTop - $("messages").clientHeight < 80;
    body.replaceChildren(...formatted(partial));
    if (atEnd) scroll();
  };
  abort = new AbortController();
  $("stop").hidden = false;
  try {
    const res = await fetch("/api/infer", {signal: abort.signal, method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({messages: sent, length: $("length").value, stream: true})});
    if (!res.ok) r = await res.json();
    else {
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (let chunk = await reader.read(); !chunk.done; chunk = await reader.read()) {
        const lines = (buffer + chunk.value).split("\n");
        buffer = lines.pop();
        for (const item of lines.map(JSON.parse)) {
          if (item.piece) { clearInterval(timer); meta.textContent = "Writing…"; partial += item.piece; render(); }
          else r = item.done ?? item;
        }
      }
    }
    r ??= {error: "The connection closed before the answer finished."};
  } catch (err) { r = {error: err.name === "AbortError" ? "Stopped by you." : String(err)}; }
  clearInterval(timer);
  $("stop").hidden = true;
  busy = false;
  $("submit").disabled = false;
  // Keep a turn in memory only if some answer arrived, and only if the chat was not cleared meanwhile.
  const answer = r.error ? partial : r.text;
  if (answer && talk === history) talk = [...talk, question, {role: "assistant", content: answer}];
  if (r.error) {
    meta.textContent = r.error.includes("503") ? "The model is still loading. Wait until the top says 'Model ready', then send again." : /cut off|closed connection|Connection refused|10061/.test(r.error) ? "The model server stopped, possibly because the link to the Acer dropped. Check the Acer's worker, then run start-ui.ps1 again." : r.error;
  } else {
    partial = r.text;
    render();
    const total = r.prompt_tokens === null ? null : r.prompt_tokens + r.generated_tokens;
    const speed = r.generation_tps?.toFixed(1) ?? null;
    meta.textContent = `${show(r.generated_tokens)} tokens · ${show(speed)} tokens/s · ${(r.latency_ms / 1000).toFixed(1)} s${r.hit_limit ? " · stopped at the length limit" : ""}`;
    lastHandled = {};
    lastSpeed = speed;
    if (total !== null) Object.keys(last.layers ?? {}).forEach(d => { lastHandled[d] = total; handled[d] = (handled[d] ?? 0) + total; });
    devices();
    totals.runs += 1; totals.prompt += r.prompt_tokens ?? 0; totals.answer += r.generated_tokens ?? 0;
    $("count").textContent = `${totals.runs} questions · ${totals.prompt} tokens in · ${totals.answer} tokens out`;
    const short = prompt.length > 40 ? prompt.slice(0, 40) + "…" : prompt;
    const values = [new Date().toLocaleTimeString(), last.execution_mode, short, r.prompt_tokens, r.generated_tokens, total, r.ttft_ms, speed, r.latency_ms, last.ping_ms];
    $("runs").prepend(row(values));
    runs.push([values[0], values[1], last.model, prompt, ...values.slice(3)]);
  }
  scroll();
  status(); logs();
});
$("level").addEventListener("change", logs);
status(); history(); logs();
setInterval(() => { status(); logs(); }, 5000);
