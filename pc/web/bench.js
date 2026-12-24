// The antenna bench's page: draws what bench_app.py tells and sends its orders. It works nothing out: SWR, impedance and the best spot come from the program.
// Code written by Anthropic's Claude Opus.
import { face as nanoFace } from "/nano.js";
import { face as jobsFace } from "/jobs.js";
const $ = id => document.getElementById(id);
const BANDS = [["ALL", 1, 54], ["2 - 30", 2, 30], ["80 M", 3, 4.5], ["40 M", 6.5, 8], ["20 M", 13, 15.5], ["CB", 25, 29], ["10 M", 27, 31], ["6 M", 48, 54]];
const LAID = ["#58b0ff", "#ffd34d", "#ff8ad0", "#b48cff", "#6fe0d0"];                  // kept runs over the live one
const LIVE = "#5cff7a", GRID = "#23272d", DIM = "#8d96a3";
let s = null, seen = -1, spot = null, again = false, careful = false, boxed = false, word = ""; 

async function order(what, body = {}) {
  try {
    const r = await fetch("/api/" + what, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const answer = await r.json();
    say(r.ok ? "" : answer.error);
    return r.ok;
  } catch { say("the bench program is not answering"); return false; }
}
const say = (words = "") => { $("told").textContent = $("job-told").textContent = words; $("told").classList.toggle("bad", !!words); $("job-told").hidden = !words; };

// ---- numbers in words
const good = v => v < 1.5 ? "good" : v < 3 ? "fair" : "poor";
const swrText = v => v >= 99 ? "99+" : v >= 10 ? v.toFixed(0) : v.toFixed(2);
const ago = up => up < 90 ? `${up} s` : up < 5400 ? `${Math.round(up / 60)} min` : `${(up / 3600).toFixed(1)} h`;
function zText([mhz, , , , r, x]) {
  if (Math.abs(r) > 9000 || Math.abs(x) > 9000) return ["open", "nothing there takes the signal"];
  const sign = x < 0 ? "\u2212" : "+";
  return [`${r.toFixed(0)} ${sign} j${Math.abs(x).toFixed(0)} \u03a9`, Math.abs(x) < 8 ? "in tune" : x > 0 ? "a coil: the wire is too long" : "a capacitor: the wire is too short"];
}

// ---- drawing
function canvas(id) {
  const c = $(id), k = window.devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * k) || c.height !== Math.round(h * k)) { c.width = Math.round(w * k); c.height = Math.round(h * k); }
  const g = c.getContext("2d");
  g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h);
  g.font = "12px 'Bahnschrift','Segoe UI',sans-serif"; g.lineJoin = "round";
  return [g, w, h];
}
function steps(low, high, most) {                                                      // round numbers for a scale
  const rough = (high - low) / most, ten = 10 ** Math.floor(Math.log10(rough)), step = [1, 2, 5, 10].map(n => n * ten).find(n => n >= rough);
  const out = []; for (let v = Math.ceil(low / step - 1e-9) * step; v <= high + 1e-9; v += step) out.push(+v.toFixed(6)); return out;
}
function span() {
  const all = s.shown.map(r => r.rows).filter(r => r.length > 1).map(r => [r[0][0], r.at(-1)[0]]);
  if (s.over) all.push(s.over);                                                        // what was asked for, not what has come in: the scale stands still while it measures
  const low = all.length ? Math.min(...all.map(r => r[0])) : +$("from").value || 2, high = all.length ? Math.max(...all.map(r => r[1])) : +$("to").value || 30;
  return high > low ? [low, high] : [low - .5, low + .5];
}
const L = 40, R = 14, T = 8, B = 24;
const upSwr = v => Math.log(Math.min(Math.max(v, 1), 20)) / Math.log(20);                // 1 at the bottom, 20 at the top, finer near 1
function frame(g, w, h, low, high) {
  g.fillStyle = DIM; g.strokeStyle = GRID; g.lineWidth = 1; g.textAlign = "center"; g.textBaseline = "top";
  const x = f => L + (f - low) / (high - low) * (w - L - R);
  for (const f of steps(low, high, Math.max(3, Math.floor(w / 80)))) { g.beginPath(); g.moveTo(x(f), T); g.lineTo(x(f), h - B); g.stroke(); g.fillText(f, x(f), h - B + 6); }
  g.textAlign = "right"; g.textBaseline = "middle";
  return x;
}
function line(g, rows, x, y, colour, wide = 2) {
  g.strokeStyle = colour; g.lineWidth = wide; g.beginPath(); rows.forEach((r, i) => i ? g.lineTo(x(r), y(r)) : g.moveTo(x(r), y(r))); g.stroke();
}
function within(g, w, h, paint) {                                                       // a tone just outside the wished span is measured too: the curve ends at the frame all the same
  g.save(); g.beginPath(); g.rect(L, T - 3, w - L - R, h - T - B + 6); g.clip(); paint(); g.restore();
}
function drawSwr() {
  const [g, w, h] = canvas("c-swr"), [low, high] = span(), x = frame(g, w, h, low, high), y = v => h - B - upSwr(v) * (h - B - T);
  g.fillStyle = "rgba(61,220,90,.07)"; g.fillRect(L, y(2), w - L - R, y(1) - y(2));
  for (const v of [1, 1.5, 2, 3, 5, 10, 20]) { g.strokeStyle = v === 2 ? "#3a6b46" : GRID; g.beginPath(); g.moveTo(L, y(v)); g.lineTo(w - R, y(v)); g.stroke(); g.fillStyle = v === 2 ? LIVE : DIM; g.fillText(v, L - 7, y(v)); }
  within(g, w, h, () => {
  s.shown.forEach((r, i) => line(g, r.rows, p => x(p[0]), p => y(p[3]), LAID[i % LAID.length], 1.5));
  if (s.live.length > 1) {                                                              // how far off it may be: a pale band round the line
    g.fillStyle = "rgba(92,255,122,.16)"; g.beginPath(); s.live.forEach((p, i) => i ? g.lineTo(x(p[0]), y(p[8])) : g.moveTo(x(p[0]), y(p[8]))); [...s.live].reverse().forEach(p => g.lineTo(x(p[0]), y(p[7]))); g.fill();
  }
  if (s.live.length) line(g, s.live, p => x(p[0]), p => y(p[3]), LIVE, 2.5);
  });
  if (s.target >= low && s.target <= high) { g.strokeStyle = "#ffd34d"; g.lineWidth = 1; g.setLineDash([5, 5]); g.beginPath(); g.moveTo(x(s.target), T); g.lineTo(x(s.target), h - B); g.stroke(); g.setLineDash([]); }
  const at = here(); if (at) { g.strokeStyle = "#e8ebef"; g.lineWidth = 1; g.beginPath(); g.moveTo(x(at[0]), T); g.lineTo(x(at[0]), h - B); g.stroke(); dot(g, x(at[0]), y(at[3])); }
}
const dot = (g, x, y, colour = "#fff") => { g.fillStyle = colour; g.beginPath(); g.arc(x, y, 5, 0, 7); g.fill(); g.strokeStyle = "#08090a"; g.lineWidth = 2; g.stroke(); };
function drawSmith() {
  const [g, w, h] = canvas("c-smith"), r = Math.min(w, h) / 2 - 16, X = w / 2, Y = h / 2, at = (a, b) => [X + a * r, Y - b * r];
  g.save(); g.beginPath(); g.arc(X, Y, r, 0, 7); g.fillStyle = "#0c0e11"; g.fill(); g.clip(); g.strokeStyle = "#2b3038"; g.lineWidth = 1;
  for (const v of [.2, .5, 1, 2, 5]) { g.beginPath(); g.arc(X + r * v / (1 + v), Y, r / (1 + v), 0, 7); g.stroke(); for (const sign of [1, -1]) { g.beginPath(); g.arc(X + r, Y - sign * r / v, r / v, 0, 7); g.stroke(); } }
  g.beginPath(); g.moveTo(X - r, Y); g.lineTo(X + r, Y); g.stroke();
  g.strokeStyle = "#3a6b46"; g.beginPath(); g.arc(X, Y, r / 3, 0, 7); g.stroke();                    // SWR 2
  s.shown.forEach((run, i) => line(g, run.rows, p => at(p[1], p[2])[0], p => at(p[1], p[2])[1], LAID[i % LAID.length], 1.5));
  if (s.live.length) line(g, s.live, p => at(p[1], p[2])[0], p => at(p[1], p[2])[1], LIVE, 2.5);
  g.restore(); g.strokeStyle = "#4a515c"; g.lineWidth = 1.5; g.beginPath(); g.arc(X, Y, r, 0, 7); g.stroke();
  g.fillStyle = DIM; g.textBaseline = "middle"; g.textAlign = "center"; g.fillText("coil", X, Y - r - 8); g.fillText("capacitor", X, Y + r + 8);
  g.textAlign = "left"; g.fillText("short", 2, Y - r + 4); g.textAlign = "right"; g.fillText("open", w - 2, Y - r + 4);
  const p = here(); if (p) dot(g, ...at(p[1], p[2]));
}
function drawHear() {
  const [g, w, h] = canvas("c-hear"), [low, high] = span(), x = frame(g, w, h, low, high), y = v => h - B - Math.min(Math.max(v, 0), 90) / 90 * (h - B - T);
  for (const v of [0, 30, 60, 90]) { g.strokeStyle = v === 30 ? "#5d5230" : GRID; g.beginPath(); g.moveTo(L, y(v)); g.lineTo(w - R, y(v)); g.stroke(); g.fillStyle = DIM; g.fillText(v, L - 7, y(v)); }
  const heard = s.live.length ? s.live.map(p => [p[0], p[6]]) : s.hear;                  // a step of the setting draws here as it goes
  if (heard.length) within(g, w, h, () => line(g, heard, p => x(p[0]), p => y(p[1]), "#58b0ff", 2));
}
function drawWave() {
  const [g, w, h] = canvas("c-wave"); $("wave-at").textContent = s.wave ? `at ${s.wave.mhz} MHz` : "after the first sweep";
  const y = v => h - B - v * (h - B - T);
  g.textAlign = "right"; g.textBaseline = "middle";
  for (const [v, t] of [[0, "0"], [.5, "1.65"], [1, "3.3 V"]]) { g.strokeStyle = GRID; g.lineWidth = 1; g.beginPath(); g.moveTo(L, y(v)); g.lineTo(w - R, y(v)); g.stroke(); g.fillStyle = DIM; g.fillText(t, L - 6, y(v)); }
  if (!s.wave) return;
  const names = ["screw 1", "screw 2", "copy"], colours = [LIVE, "#ff8ad0", "#5b6470"];
  for (const i of [2, 1, 0]) line(g, s.wave.pins[i].map((v, n) => [n, v]), p => L + p[0] / 119 * (w - L - R), p => y(p[1]), colours[i], 2);
  g.textBaseline = "top"; g.textAlign = "left"; let at = L; names.forEach((n, i) => { g.fillStyle = colours[i] === "#5b6470" ? "#9aa3ae" : colours[i]; g.fillText(n, at, h - B + 6); at += g.measureText(n).width + 16; });
}
const here = () => { const rows = s?.live ?? []; if (!rows.length) return null; const f = spot ?? s.target ?? s.best?.mhz; return f == null ? null : rows.reduce((a, b) => Math.abs(b[0] - f) < Math.abs(a[0] - f) ? b : a); };

// ---- the words round the drawings
function tiles() {
  const v = s.vitals, on = !!s.pico, f = v.c == null ? null : v.c * 9 / 5 + 32;
  const all = [[on && f != null ? `${f.toFixed(0)}\u00b0` : "--", "chip, \u00b0F"], on && v.by === "Wi-Fi" ? [v.wifi ?? "--", "Wi-Fi, dBm"] : [on && v.volts ? v.volts.toFixed(2) : "--", "volts in"], [on ? v.mhz : "--", "MHz clock"], [s.speed ? s.speed.toFixed(0) : "--", "tones a s"],
    [on ? `${Math.round(100 * v.memory_free / v.memory)}%` : "--", "memory free"], [on ? `${Math.round(100 * v.disk_free / v.disk)}%` : "--", "storage free"], [on ? ago(v.up_s) : "--", "awake"], [on ? v.id.slice(-4) : "--", "its number"]];
  $("tiles").replaceChildren(...all.map(([big, small]) => { const t = document.createElement("div"), b = document.createElement("b"), n = document.createElement("span"); t.className = "tile"; b.textContent = big; n.textContent = small; t.append(b, n); return t; }));
  $("python").textContent = on ? `MicroPython ${v.python}` : "";
  $("pico").textContent = on ? s.pico + (v.by === "Wi-Fi" ? " on Wi-Fi" : "") : s.trouble ? "NO PICO" : "looking for the Pico"; $("pico").classList.toggle("new", !on);
  $("trouble").textContent = s.trouble; $("trouble").hidden = !s.trouble;                                          // what is wrong gets a line of its own under the top one: it can be long
}
function runs() {
  $("runs").replaceChildren(...s.runs.map(r => {
    const box = document.createElement("div"), key = document.createElement("button"), name = document.createElement("b"), file = document.createElement("a"), gap = document.createElement("span"), small = document.createElement("small");
    const i = s.shown.findIndex(x => x.id === r.id);
    box.className = "run"; key.className = "sb" + (r.shown ? " lit" : ""); key.textContent = "SHOW"; key.onclick = () => order("show", { id: r.id, on: !r.shown });
    name.textContent = r.name; if (i >= 0) name.style.color = LAID[i % LAID.length];
    file.textContent = ".s1p"; file.href = `/api/s1p?id=${encodeURIComponent(r.id)}`; file.download = `${r.id}.s1p`; file.title = "the file other antenna programs read";
    small.textContent = `${r.best ? `${r.best.mhz.toFixed(2)} MHz, SWR ${swrText(r.best.swr)}` : ""}  \u00b7  ${r.at.slice(5, 16)}`; box.append(key, name, file, gap, small); return box;
  }));
  if (!s.runs.length) { const p = document.createElement("p"); p.className = "none"; p.textContent = "Nothing kept yet. Measure an antenna, name it, press KEEP."; $("runs").append(p); }
}
function star(v) {                                                                     // the SWR as people say it, 1.24:1, above everything else on the page
  const to1 = document.createElement("small"); to1.textContent = v == null ? "" : ":1";
  $("swr").replaceChildren(v == null ? "--" : swrText(v), to1);
  $("swr").className = $("swr-word").className = v == null ? "" : good(v);
  $("swr-word").textContent = v == null ? "" : { good: "very good", fair: "usable", poor: "poor match" }[good(v)];
  $("mark").hidden = v == null; if (v != null) $("mark").style.left = `${100 * upSwr(v)}%`;
}
window.star = star;                                                                    // for the layout checker
function answer() {
  const b = s.best, p = here(), set = (id, words) => $(id).textContent = words;
  set("best", b?.none ? "none" : b ? b.mhz.toFixed(b.mhz < 10 ? 3 : 2) : "--");
  const step = { open: "OPEN", short: "SHORT", known: "RESISTOR", more: "ONE MORE" }[s.doing];
  const whole = s.kind === "proof" && s.proof != null && !s.doing && spot == null;                                          // a resistor has no best spot: the middle of all
  const j = spot == null && !whole ? s.judged : null, off = s.target && spot == null && !whole && s.live.length > 1 && !j;   // j: at the wished frequency; off: it was not measured there
  star(whole ? s.proof : j ? j.swr : off ? null : p?.[3]);
  if (step) { const small = document.createElement("small"); small.textContent = "%"; $("swr").replaceChildren(Math.round(100 * s.part), small); }
  set("at", step ? `SETTING UP: ${step}` : !p && s.ready ? "READY TO MEASURE" : whole ? "PROOF, IN THE MIDDLE" : off ? `${s.target} NOT MEASURED` : j ? `SWR AT ${s.target} MHz` : spot == null && b?.none ? "NO MATCH ANYWHERE" : spot == null || !p ? "SWR AT ITS BEST" : `SWR AT ${p[0].toFixed(3)} MHz`);
  set("under", b?.under2 ? `${b.from.toFixed(2)} to ${b.to.toFixed(2)}` : b ? "nowhere" : "--"); set("wide", b?.under2 ? `${((b.to - b.from) * 1000).toFixed(0)} kHz` : "");
  const [z, word] = j ? zText([0, 0, 0, 0, j.r, j.x]) : p && !off ? zText(p) : ["--", ""]; set("z", z); set("z-word", word);
  const h = j?.hint, fine = j && !h && !j.wider;                                          // which way to cut, as the program judged it
  set("hint", h ? `${h.do === "SHORTEN" ? "SHORTER" : "LONGER"} ${h.percent} %` : fine ? (j.swr < 2 ? "RIGHT THERE" : "") : ""); $("hint").classList.toggle("good", !!fine);
}
let doorSeen = false;                                                                  // the strip for the phone: open when its key was pressed here
function phone() {
  const p = s.phone, near = location.hostname === "127.0.0.1" || location.hostname === "localhost";
  $("phone").hidden = !near; $("phone").classList.toggle("lit", p.open); $("phone-strip").hidden = !near || !doorSeen;
  $("phone-word").textContent = p.open ? p.number ? `On the phone, on the home Wi-Fi, open ${p.at} and type` : `${p.word ? p.word + " " : ""}The door is open at ${p.at} for ${p.phones === 1 ? "one phone" : `${p.phones} phones`} it knows.` : `${p.word ? p.word + " " : ""}The door is closed: no phone can reach the bench.`;
  $("phone-number").textContent = p.number; $("phone-number").hidden = !p.number; $("phone-close").disabled = !p.open; $("phone-forget").disabled = !p.phones; $("phone-open").textContent = p.open ? "NEW NUMBER" : "OPEN IT";
}
function faces() {                                                                      // which of the bench's faces is up; the program knows it, so that every page and Claude see the same
  for (const b of document.querySelectorAll("[data-face]")) { b.classList.toggle("lit", b.dataset.face === s.face); const m = $("face-" + b.dataset.face); if (m) m.hidden = b.dataset.face !== s.face; }
  nanoFace(s.face === "nano"); jobsFace(s.face === "jobs", s, order); $("part").parentElement.hidden = $("doing").hidden = s.face === "nano";                    // the unit has a line of its own for how far a sweep is
}
function draw() {
  if (!s) return;
  faces(); phone();
  if (!boxed) { boxed = true; if (s.target) $("target").value = s.target; if (s.set_at.known) $("ohm").value = s.ohm; ohmWord(); }                // the size that was said last, not always 50
  tiles(); answer(); runs();
  $("part").style.width = `${100 * s.part}%`;
  const busy = { open: "reading OPEN", short: "reading SHORT", known: "reading the resistor", more: "reading one more", sweep: "measuring", newest: "a new program for the Pico", job: s.job?.running === "trim" ? "live" : "measuring" }[s.doing];
  $("doing").textContent = busy ? busy === "live" ? busy : `${busy} ${Math.round(100 * s.part)} %` : s.live_at && s.face === "bench" ? `measured ${s.live_at.slice(11)}` : "";
  $("at-more").textContent = s.more.length ? `done: ${s.more.join(", ")} ohm` : s.ready ? "not needed" : "after the three"; $("at-more").className = s.more.length ? "done" : "not"; document.querySelector("[data-set=more]").classList.toggle("lit", s.doing === "more");
  if (document.activeElement !== $("wire")) $("wire").value = s.wire;
  $("at-wire").textContent = s.wire ? "taken out by a sum" : "none taken out"; $("at-wire").className = s.wire ? "done" : "not";
  for (const step of ["open", "short", "known"]) { const at = $("at-" + step); at.textContent = s.set_at[step] ? `done ${s.set_at[step].slice(5, 16)}` : "not done"; at.className = s.set_at[step] ? "done" : "not"; document.querySelector(`[data-set=${step}]`).classList.toggle("lit", s.doing === step); }
  $("proved").textContent = s.proof == null ? "not done" : `read ${s.proof_said}`; $("proved").className = s.proof == null ? "not" : Math.abs(s.proof - 2) < .1 ? "done" : "poor";
  $("proof").classList.toggle("lit", s.doing === "sweep" && s.kind === "proof");
  $("health").textContent = s.health || (s.ready ? "Set. Do it again if the wires change." : "Do the three in order, then the proof."); $("health").classList.toggle("bad", !!s.health); $("health").title = s.notes;
  for (const b of document.querySelectorAll("[data-set], #proof, #start, #wire-learn")) b.disabled = !s.pico || !!s.doing && b.id !== "start";
  $("start").classList.toggle("lit", s.doing === "sweep" && s.kind !== "proof"); $("stop").disabled = !s.doing;
  $("newer").hidden = !(s.pico && s.old_program || s.empty || s.doing === "newest"); $("newest").disabled = !s.newer || !!s.doing; $("newest-word").textContent = s.doing === "newest" ? "going onto the Pico" : s.empty ? "it has none yet" : s.newer ? "it can listen then, and is faster" : "plug it into this PC for a newer one";
  $("pretend").hidden = !s.pretend; for (const b of document.querySelectorAll("[data-plug]")) b.classList.toggle("lit", b.dataset.plug === s.plug);
  if (s.word !== word) { word = s.word; say(word); }
  $("table").textContent = s.doing === "table" ? "putting the table on the Pico" : s.table_on_pico ? "table on the Pico" : s.ready ? "table on the PC only" : "";
  if (s.face === "bench") { drawSwr(); drawSmith(); drawHear(); drawWave(); }                // hidden canvases have no size to draw in
}

// ---- keys
for (const [name, from, to] of BANDS) { const b = document.createElement("button"); b.className = "sb"; b.textContent = name; b.onclick = () => { $("from").value = from; $("to").value = to; bands(); start(); }; $("bands").append(b); }
const bands = () => [...$("bands").children].forEach((b, i) => b.classList.toggle("lit", +$("from").value === BANDS[i][1] && +$("to").value === BANDS[i][2]));
const start = () => { spot = null; return order("sweep", { from: +$("from").value, to: +$("to").value, points: +$("points").value, again, careful }); };
document.querySelectorAll("[data-set]").forEach(b => b.onclick = () => order("set", { what: b.dataset.set, ohm: +$(b.dataset.set === "more" ? "more-ohm" : "ohm").value }));
$("phone").onclick = () => { doorSeen = !doorSeen; phone(); }; for (const [id, what] of [["phone-open", "open"], ["phone-close", "close"], ["phone-forget", "forget"]]) $(id).onclick = () => order("phone", { do: what });
$("newest").onclick = () => order("newest"); $("wire-learn").onclick = () => order("wire", { learn: true }); $("wire").onchange = () => order("wire", { inches: +$("wire").value });
$("start").onclick = start; $("stop").onclick = () => order("stop");
$("again").onclick = () => $("again").classList.toggle("lit", again = !again); $("careful").onclick = () => $("careful").classList.toggle("lit", careful = !careful);
$("proof").onclick = () => { spot = null; return order("sweep", { from: 2, to: 30, points: 57, again: false, careful: true, proof: true }); };
$("from").oninput = $("to").oninput = bands;
$("aim").onsubmit = async e => {                                                       // the wished frequency, and an eighth to each side of it, so that the dip is seen too
  e.preventDefault(); const v = $("target").value === "" ? null : +$("target").value;
  if (!await order("target", { mhz: v }) || v == null) return;
  $("from").value = Math.max(1, v * .88).toFixed(1); $("to").value = Math.min(54, v * 1.12).toFixed(1); bands(); start();
};
const ohmWord = () => { $("ohm-word").textContent = { 50: "ohms, two 100s", 330: "ohms, one 330" }[+$("ohm").value] ?? "ohms"; };
$("ohm").oninput = ohmWord;
$("save").onsubmit = async e => { e.preventDefault(); if (await order("save", { name: $("name").value })) $("name").value = ""; };
const point = e => { const c = $("c-swr"), box = c.getBoundingClientRect(), [low, high] = span(); spot = low + (e.clientX - box.left - L) / (box.width - L - R) * (high - low); spot = Math.min(high, Math.max(low, spot)); answer(); drawSwr(); drawSmith(); };
$("c-swr").onpointermove = e => s?.live.length && point(e); $("c-swr").onpointerdown = e => s?.live.length && point(e);
$("c-swr").onpointerleave = () => { spot = null; if (s) { answer(); drawSwr(); drawSmith(); } };
for (const [name, what] of [["OPEN", "open"], ["SHORT", "short"], ["50 OHM", "50"], ["100 OHM", "100"], ["DIPOLE 7.1", "dipole"], ["RING", "ring"], ["COIL", "loop"], ["CABLE", "cable"], ["CUT CABLE", "cut"]]) {
  const b = document.createElement("button"); b.className = "sb"; b.textContent = name; b.dataset.plug = what; b.onclick = () => order("pretend", { on_the_plug: what }); $("pretend").append(b);
}
document.querySelectorAll(".marks span").forEach(m => { m.style.left = `${100 * upSwr(+m.textContent)}%`; });
for (const b of document.querySelectorAll("[data-face]")) b.onclick = () => order("face", { face: b.dataset.face });
bands(); new ResizeObserver(draw).observe(document.body); document.fonts?.ready.then(draw);

// ---- asks how it stands; faster while something runs
async function look() {
  try {
    const got = await (await fetch(`/api/state?seen=${seen}`)).json();
    if (Object.keys(got).length > 1) { s = got; seen = got.n; draw(); window.ready = true; }
  } catch { seen = -1; if (s) { s.pico = ""; s.trouble = "the bench program is not running"; s.doing = ""; draw(); } }
  setTimeout(look, s?.doing ? 150 : 600);
}
look();
