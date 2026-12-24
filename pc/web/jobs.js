// The bench's third face: pick a job, get one big answer. Everything on it (which jobs, which fields, what the answer says) comes from the program (jobs.py); here it is only drawn,
// and in TRIM said aloud or sung: the browser's own voice and a tone that climbs as the SWR falls. With ?mute=1 in the address it makes no sound and only writes down what it would say.
// Code written by Anthropic's Claude Opus.
const $ = id => document.getElementById(id), MUTE = new URLSearchParams(location.search).get("mute") === "1";
const COLOURS = { good: "#5cff7a", fair: "#ffd34d", poor: "#ff9a62", plain: "#9aa3ae" };
let order = null, now = null, spoken = { at: 0, value: null }, talk = false, sing = false;
window.said = [];                                                                          // for the tests: what was said, and how high the tone was

const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const key = (text, act, lit) => { const b = make("button", "sb" + (lit ? " lit" : ""), text); b.onclick = act; return b; };
const send = body => order("job", body);
const both = k => async () => { if (await send(k.do) && k.also) await send(k.also); };

// ---- the list of jobs; the fields of the open one
let drawn = "";
function menu(j) {
  const as = JSON.stringify([j.menu, j.open]); if (as === drawn) return; drawn = as;
  $("job-menu").replaceChildren(...j.menu.map(m => { const b = make("button", "pick" + (m.job === j.open ? " lit" : "")); b.dataset.job = m.job; b.append(make("b", "", m.name), make("span", "", m.hint)); b.onclick = () => send({ do: "open", job: m.job }); return b; }));
}
let asked = "";
function asks(j) {
  const busy = $("job-asks").contains(document.activeElement) && document.activeElement.tagName === "INPUT", as = JSON.stringify([j.open, j.asks]);
  if (as === asked || busy) return; asked = as;                                            // never under the finger of somebody who types
  $("job-asks").hidden = !j.asks?.length;
  $("job-asks").replaceChildren(...(j.asks ?? []).map(a => {
    const l = make("label", "", a.label), box = a.kind === "pick" ? make("select") : make("input");
    if (a.kind === "pick") a.of.forEach(o => { const c = make("option", "", o); c.selected = o === a.value; box.append(c); });
    else { box.type = "number"; box.step = "any"; box.value = a.value ?? ""; box.placeholder = a.unit ?? ""; }
    box.dataset.fill = a.name; box.onchange = () => send({ do: "fill", name: a.name, value: box.value === "" ? null : a.kind === "pick" ? box.value : +box.value });
    if (a.kind === "number") box.onkeydown = e => { if (e.key === "Enter") { box.blur(); } };
    l.append(box); return l;
  }));
}

// ---- the answer
const squares = (n, tone) => { const s = make("span", "squares"); for (let i = 0; i < 5; i++) { const q = make("i"); if (i < n) q.style.background = COLOURS[tone]; s.append(q); } s.setAttribute("aria-label", `${n} of 5`); return s; };
function row(cls, ...parts) { const r = make("div", cls); r.append(...parts); return r; }
function answer(j) {
  const a = j.answer, box = $("job-answer"), out = [];
  if (!a) { box.replaceChildren(make("p", "none", j.running ? "Measuring." : j.open === "listen" && !j.can_listen ? "This Pico's program is too old to listen: plug it into this PC and press NEW PROGRAM on the bench's own page." : "Nothing measured yet.")); $("job-chart").hidden = true; return; }
  const top = make("div", "big");
  if (a.label) top.append(make("div", "cap", a.label));
  if (a.headline) { const h = make("div", "headline", a.headline); h.style.color = COLOURS[a.tone]; top.append(h); }
  if (a.big) {
    const line = make("div", "number"), n = make("b", "", a.big); n.style.color = COLOURS[a.tone]; line.append(n);
    if (a.unit) line.append(make("small", "", a.unit));
    const side = make("div", "side"); if (a.word) { const w = make("span", "word", a.word); w.style.color = COLOURS[a.tone]; side.append(w); } if (a.squares != null) side.append(squares(a.squares, a.tone));
    line.append(side); top.append(line);
  }
  out.push(top);
  if (a.steps) out.push(row("steps", ...a.steps.map((s, i) => { const r = make("div", "stepline"); r.append(make("span", "dim", i + 1), make("b", "", s.name), make("span", "", s.text)); r.lastChild.style.color = COLOURS[s.tone]; return r; })));
  for (const s of a.say ?? []) { const r = row("say2", make("b", "", s.text), make("span", "", s.small)); r.firstChild.style.color = COLOURS[s.tone]; out.push(r); }
  if (a.lines) out.push(row("lines", ...a.lines.map(l => row("", make("p", "", l.text), make("span", "chip", l.sure)))));
  if (a.facts?.length) { const d = make("dl", "facts"); a.facts.forEach(([k, v]) => d.append(make("dt", "", k), make("dd", "num", v))); out.push(d); }
  if (a.ways) out.push(...a.ways.map(w => { const r = make("div", "way"), t = make("span", "then", `to ${w.then}`); t.style.color = COLOURS[w.tone]; r.append(row("wayhead", make("b", "", w.title), t), ...w.how.map(h => make("p", "", h))); return r; }));
  if (a.list) out.push(row("rows", ...a.list.map(l => {
    const r = make(l.do ? "button" : "div", "bandrow"); r.append(make("b", "", l.name)); r.append(l.squares != null ? squares(l.squares, l.tone) : make("span", "dim", l.small ?? "")); const t = make("span", "num", l.text); t.style.color = COLOURS[l.tone]; r.append(t);
    if (l.do) r.onclick = async () => { if (await send({ do: "fill", name: "band", value: l.do.band })) { await send({ do: "open", job: l.do.job }); send({ do: "go" }); } }; return r;
  })));
  if (a.at) out.push(make("p", "dim when", j.running ? "measuring" : `measured at ${a.at}`));
  box.replaceChildren(...out); chart(a.chart);
}

// ---- its picture: SWR over frequency, over time, or the echo over the length of a cable
function chart(c) {
  $("job-chart").hidden = !c || c.rows.length < 2; if ($("job-chart").hidden) return;
  const e = $("c-job"), k = window.devicePixelRatio || 1, w = e.clientWidth, h = e.clientHeight; if (!w || !h) return;
  e.width = Math.round(w * k); e.height = Math.round(h * k);
  const g = e.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.font = "12px 'Bahnschrift','Segoe UI',sans-serif"; g.lineJoin = "round";
  $("job-chart-name").textContent = { swr: "SWR over MHz", time: "SWR, the last minutes", echo: "what comes back, by feet" }[c.kind];
  const L = 40, R = 14, T = 8, B = 24, rows = c.rows, low = rows[0][0], high = rows.at(-1)[0] > low ? rows.at(-1)[0] : low + 1, log = c.kind !== "echo", most = log ? 20 : Math.max(.1, ...rows.map(r => r[1])) * 1.1;
  const x = v => L + (v - low) / (high - low) * (w - L - R), y = v => h - B - (log ? Math.log(Math.min(Math.max(v, 1), 20)) / Math.log(20) : Math.max(v, 0) / most) * (h - B - T);
  if (c.band?.[0] != null) { g.fillStyle = "rgba(88,176,255,.10)"; g.fillRect(x(Math.max(low, c.band[0])), T, x(Math.min(high, c.band[1])) - x(Math.max(low, c.band[0])), h - B - T); }
  g.strokeStyle = "#23272d"; g.lineWidth = 1; g.fillStyle = "#8d96a3"; g.textBaseline = "middle"; g.textAlign = "right";
  const marks = !log ? [0, most / 2.2, most / 1.1] : y(1) - y(1.5) < 19 || y(1.5) - y(2) < 19 ? [1, 2, 5, 20] : [1, 1.5, 2, 3, 5, 10, 20];       // on a low chart fewer, so that none covers another
  for (const v of marks) { g.strokeStyle = log && v === 2 ? "#3a6b46" : "#23272d"; g.beginPath(); g.moveTo(L, y(v)); g.lineTo(w - R, y(v)); g.stroke(); g.fillText(log ? v : `${Math.round(100 * v)}%`, L - 6, y(v)); }
  const rough = (high - low) / Math.max(3, Math.floor(w / 80)), ten = 10 ** Math.floor(Math.log10(rough)), step = [1, 2, 5, 10].map(n => n * ten).find(n => n >= rough);
  g.textAlign = "center"; g.textBaseline = "top"; g.strokeStyle = "#23272d";
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) { g.beginPath(); g.moveTo(x(v), T); g.lineTo(x(v), h - B); g.stroke(); if (x(v) > L + 8 && x(v) < w - R - 6) g.fillText(+v.toFixed(4), x(v), h - B + 6); }
  for (const [at, colour] of [[c.target, "#ffd34d"], [c.end, "#ffd34d"]]) if (at != null && at >= low && at <= high) { g.strokeStyle = colour; g.setLineDash([5, 5]); g.beginPath(); g.moveTo(x(at), T); g.lineTo(x(at), h - B); g.stroke(); g.setLineDash([]); }
  g.strokeStyle = "#5cff7a"; g.lineWidth = 2.5; g.beginPath(); rows.forEach((r, i) => i ? g.lineTo(x(r[0]), y(r[1])) : g.moveTo(x(r[0]), y(r[1]))); g.stroke();
}

// ---- TRIM aloud: a value when it has changed enough to matter, not more often than one can listen
let air = null, tone = null;
function sound() {
  const live = up && now?.open === "trim" && now.running === "trim", v = now?.answer?.swr;
  if (sing && live && v && !MUTE) {
    air ??= new AudioContext(); if (!tone) { tone = { o: air.createOscillator(), g: air.createGain() }; tone.o.type = "triangle"; tone.g.gain.value = 0; tone.o.connect(tone.g).connect(air.destination); tone.o.start(); }
    tone.o.frequency.setTargetAtTime(pitch(v), air.currentTime, .05); tone.g.gain.setTargetAtTime(.06, air.currentTime, .05);
  } else if (tone) tone.g.gain.setTargetAtTime(0, air.currentTime, .05);
  if (sing && live && v && MUTE) window.said.push(["tone", Math.round(pitch(v))]);
  if (!talk || !live || !v) return;
  const t = performance.now(), before = spoken.value;
  if (before != null && (t - spoken.at < 1500 || Math.abs(v / before - 1) < .04 && t - spoken.at < 12000)) return;
  if (!MUTE && speechSynthesis.speaking) return;
  const words = (before != null && v < before * .96 ? "down, " : before != null && v > before * 1.04 ? "up, " : "") + (v > 20 ? "over twenty" : v >= 10 ? v.toFixed(0) : v.toFixed(v < 3 ? 2 : 1));
  spoken = { at: t, value: v }; window.said.push(["words", words]);
  if (!MUTE) { const u = new SpeechSynthesisUtterance(words); u.rate = 1.1; speechSynthesis.speak(u); }
}
export const pitch = v => 1000 * Math.min(Math.max(v, 1), 20) ** -.6;                       // 1000 hertz at 1, 500 near 3, 165 at 20: higher is better

let up = false, keysAs = "";
function keys(j, disabled) {
  const as = JSON.stringify([j.keys, j.running, disabled, talk, sing, j.open]); if (as === keysAs) return; keysAs = as;
  const all = (j.keys ?? []).map((k, i) => { const b = key(k.text, both(k), !!j.running && i === 0); b.disabled = !!j.running || disabled && k.do.do === "go"; return b; });
  if (j.open) { const stop = key("STOP", () => send({ do: "stop" })); stop.disabled = !j.running; all.push(stop); }
  if (j.open === "trim") all.push(key("TALK", () => { talk = !talk; spoken = { at: 0, value: null }; if (!talk && !MUTE) speechSynthesis.cancel(); keysAs = ""; keys(now, disabled); }, talk), key("TONE", () => { sing = !sing; keysAs = ""; keys(now, disabled); sound(); }, sing));
  $("job-keys").replaceChildren(...all);
}
export function face(shown, s, send_) {
  up = shown; order = send_; if (!shown) { sound(); return; }
  const j = now = s.job; menu(j);
  $("job-none").hidden = !!j.open; for (const id of ["job-head", "job-answer", "job-keys"]) $(id).hidden = !j.open;
  $("face-jobs").classList.toggle("opened", !!j.open);
  asks(j);
  if (!j.open) { $("job-chart").hidden = true; keysAs = ""; sound(); return; }
  $("job-name").textContent = j.title; $("job-hint").textContent = j.hint;
  keys(j, !s.pico || !!s.doing); answer(j); sound();
}
$("job-back").onclick = () => send({ do: "open", job: "" });
new ResizeObserver(() => up && now?.answer?.chart && chart(now.answer.chart)).observe($("face-jobs"));
window.trimPitch = pitch;
