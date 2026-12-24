// The NanoVNA look-alike on the page: paints the picture bench_app.py makes, dot for dot, as large as it fits, and sends taps, slides and the lever back.
// The unit itself (its menus, traces, markers, sums) lives in the program (nano/); here is only its glass and its keys.
// Code written by Anthropic's Claude Opus.
const $ = id => document.getElementById(id), glass = $("glass"), pen = glass.getContext("2d");
let up = false, seen = -1, colours = null, picture = null, unit = null, turn = 0;            // turn: goes up when the face changes, so that an old question's answer is dropped

// ---- orders, one after another; of several slides that wait only the last is sent
const line = []; let busy = false;
function order(what, body = {}) {
  const last = line.at(-1);
  if (what === "touch" && body.how === "move" && last?.[0] === "touch" && last[1].how === "move") line.pop();
  line.push([what, body]); if (!busy) send();
}
async function send() {
  busy = true;
  while (line.length) {
    const [what, body] = line.shift();
    try { await fetch("/api/nano/" + what, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
    catch { line.length = 0; }                                                              // the program is gone: the asking for pictures says so
  }
  busy = false;
}

// ---- the picture
function fit() {                                                                            // every dot a whole number of the screen's own dots, so that all are alike
  if (!picture) return;
  const box = $("case").parentElement, k = window.devicePixelRatio || 1, side = 92, low = 104;
  const tall = matchMedia("(max-width: 1240px)").matches ? innerHeight * .72 : box.clientHeight;            // one column: the page scrolls, so the window says how high it may be
  const times = Math.max(1, Math.floor(Math.min((box.clientWidth - side) * k / picture.width, (tall - low) * k / picture.height)));
  const narrow = box.clientWidth < 600; $("case").classList.toggle("narrow", narrow);
  const wide = narrow ? Math.min(box.clientWidth - 26, picture.width * 2) : picture.width * times / k;                  // a phone is too narrow for whole dots: as wide as there is room
  glass.style.width = `${wide}px`; glass.style.height = `${wide * picture.height / picture.width}px`;
}
function paint(dots, wide, high) {
  if (!picture || picture.width !== wide || picture.height !== high) { picture = pen.createImageData(wide, high); glass.width = wide; glass.height = high; fit(); }
  const out = new Uint32Array(picture.data.buffer);
  for (let i = 0; i < dots.length; i++) out[i] = colours[dots[i]];
  pen.putImageData(picture, 0, 0);
}
async function look(mine) {
  while (up && mine === turn) {
    try {
      colours ??= (await (await fetch("/api/nano/colours")).json()).map(c => { const n = parseInt(c.slice(1), 16); return (0xff000000 | (n & 255) << 16 | (n >> 8 & 255) << 8 | n >> 16) >>> 0; });
      const r = await fetch(`/api/nano/screen?seen=${seen}`);
      if (mine !== turn) return;
      if (r.status === 200) {
        const dots = new Uint8Array(await r.arrayBuffer());
        if (mine !== turn) return;
        seen = +r.headers.get("X-N"); unit = JSON.parse(r.headers.get("X-Unit"));
        paint(dots, +r.headers.get("X-W"), +r.headers.get("X-H")); words(); window.nanoReady = true;
      } else if (r.status !== 204) throw 0;
    } catch { seen = -1; $("unit-now").textContent = "the bench program is not answering"; await new Promise(ok => setTimeout(ok, 1000)); }
  }
}

// ---- round the glass
const mhz = f => f < 1e6 ? `${(f / 1e3).toFixed(0)} kHz` : `${+(f / 1e6).toFixed(3)} MHz`;
function words() {
  for (const b of document.querySelectorAll("[data-model]")) b.classList.toggle("lit", b.dataset.model === unit.model);
  $("unit-power").classList.toggle("lit", unit.on); $("unit-power").textContent = unit.on ? "ON" : "OFF";
  $("unit-now").textContent = !unit.on ? "switched off" : unit.collecting ? `reading ${unit.collecting.toUpperCase()}: leave the plug alone` : unit.sweeping ? "sweeping" : "paused: menu, RESUME SWEEP";
  $("unit-past").hidden = !(unit.on && unit.past);
  $("unit-past").textContent = `It is set to ${mhz(unit.span[0])} to ${mhz(unit.span[1])}. The Pico makes 1 to 54 MHz; the rest reads as with nothing on the plug.`;
  glass.style.filter = unit.on ? `brightness(${.35 + .65 * unit.bright / 100 + (unit.bright === 70 ? .195 : 0)})` : "";
}
export function face(shown) {
  if (shown === up) return;
  up = shown; turn++;
  if (up) { seen = -1; look(turn); fit(); }
}
export const now = () => unit;

// ---- a finger or the mouse on the glass
const at = e => { const b = glass.getBoundingClientRect(); return { x: Math.floor((e.clientX - b.left) * glass.width / b.width), y: Math.floor((e.clientY - b.top) * glass.height / b.height) }; };
let down = false;
glass.onpointerdown = e => { if (e.button) return; down = true; glass.setPointerCapture(e.pointerId); order("touch", { ...at(e), how: "down" }); e.preventDefault(); };
glass.onpointermove = e => { if (down) order("touch", { ...at(e), how: "move" }); };
glass.onpointerup = glass.onpointercancel = e => { if (!down) return; down = false; order("touch", { ...at(e), how: "up" }); };

// ---- the lever: held, it goes on, faster the longer
let held = 0;
function push(way, again) { order("lever", { way, again }); }
for (const b of document.querySelectorAll("[data-lever]")) {
  const way = b.dataset.lever;
  b.onpointerdown = e => {
    if (e.button) return;
    b.setPointerCapture(e.pointerId); push(way, 0); clearTimeout(held);
    if (way !== "press") { let n = 0; const go = () => { if (line.length < 3) push(way, ++n); held = setTimeout(go, 70); }; held = setTimeout(go, 450); }
  };
  b.onpointerup = b.onpointercancel = b.onlostpointercapture = () => clearTimeout(held);
  b.onclick = e => { if (e.detail === 0) push(way, 0); };                                   // by the keyboard: Enter on the key itself
}
let repeated = 0;
addEventListener("keydown", e => {
  if (!up || e.target.closest?.("input,textarea,button") || e.ctrlKey || e.altKey || e.metaKey) return;
  const way = { ArrowLeft: "left", ArrowUp: "left", ArrowRight: "right", ArrowDown: "right", Enter: "press", " ": "press" }[e.key];
  if (!way) return;
  e.preventDefault(); repeated = e.repeat ? repeated + 1 : 0;
  if (way === "press" ? !e.repeat : line.length < 3) push(way, repeated);
});
glass.addEventListener("wheel", e => { e.preventDefault(); if (line.length < 3 && e.deltaY) push(e.deltaY > 0 ? "right" : "left", 0); }, { passive: false });

for (const b of document.querySelectorAll("[data-model]")) b.onclick = () => order("model", { model: b.dataset.model });
$("unit-power").onclick = () => order("power");
new ResizeObserver(fit).observe($("case").parentElement); addEventListener("resize", fit);
