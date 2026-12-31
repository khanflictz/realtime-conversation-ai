"use strict";
// Listens in pieces of 160 ms, shows captions, and asks for a line while the other person is still finishing.
const $ = id => document.getElementById(id);
const RATE = 16000, PIECE = 2560;  // 160 ms
let style = "clear", styles = {}, knowsMe = false;
let ctx, stream, node, player, live = false, session = 0;
let queue = Promise.resolve();  // sound is sent one piece at a time, in order
let utterance = 0, speaking = false, quiet = 0, seconds = 0, before = [], partial = "", drafted = "", stoppedAt = 0, holding = false;
let who = null, lastWho = null, said = "", last = "", turn = 0, abort, now = null;

async function post(path, body = {}, raw = false) {
  const r = await fetch(path, {method: "POST", headers: {"X-Live": "1", "X-Me": raw && raw.me ? "1" : "0"}, body: raw ? body : JSON.stringify(body)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || "Error " + r.status);
  return d;
}
const norm = t => t.toLowerCase().replace(/[^a-z0-9 ]/g, "").trim();
const status = (text, on = false) => { $("status").textContent = text; $("status").className = on ? "live" : ""; };

// ---- Captions ----
function caption(speaker, text, done) {
  if (!now) {
    $("talk").querySelector(".empty")?.remove();
    now = document.createElement("p");
    now.append(document.createElement("b"), document.createElement("span"));
    $("talk").append(now);
  }
  now.className = (speaker || "unsure") + (done ? "" : " now");
  now.firstChild.textContent = speaker === "me" ? "You" : speaker === "them" ? "Them" : "Not sure who";
  now.lastChild.textContent = text;
  $("talk").scrollTop = $("talk").scrollHeight;
  if (done) now = null;
}
function setWho(w) {
  who = w;
  $("who").textContent = w === "me" ? "You" : w === "them" ? "Them" : lastWho ? (lastWho === "me" ? "That was you" : "That was them") : "Quiet";
}

// ---- Lines ----
async function suggest(text, from = 0, avoid = "") {
  const mine = ++turn;
  if (abort) abort.abort();
  abort = new AbortController();
  said = text;
  const t0 = performance.now();
  try {
    const r = await fetch("/reply", {method: "POST", signal: abort.signal, headers: {"X-Live": "1"}, body: JSON.stringify({said: text, style, avoid})});
    if (!r.ok) throw new Error((await r.json()).error || r.status);
    const reader = r.body.getReader(), decoder = new TextDecoder();
    for (let line = "", first = 0; ;) {
      const {done, value} = await reader.read();
      if (mine !== turn || done) return;
      if (!first) {
        first = performance.now();
        $("t-first").textContent = Math.round(first - t0) + " ms";
        if (from) $("t-wait").textContent = Math.round(first - from) + " ms";
      }
      line += decoder.decode(value, {stream: true});
      $("line").textContent = last = line = line.slice(line.lastIndexOf("\r") + 1);  // \r means start the line over
    }
  } catch (e) { if (e.name !== "AbortError" && mine === turn) $("line").textContent = "Error: " + e.message; }
}
function dropDraft() { turn++; if (abort) abort.abort(); drafted = ""; }

// ---- Sound ----
function later(job) { queue = queue.then(job).catch(e => status("Error: " + e.message)); }
function pcm(samples) {
  const out = new Int16Array(samples.length);
  samples.forEach((s, i) => { out[i] = Math.max(-1, Math.min(1, s)) * 32767; });
  return out.buffer;
}
function send(samples) {
  const mine = utterance, me = holding;
  later(async () => {
    if (mine !== utterance) return;
    const t0 = performance.now(), d = await post("/chunk", pcm(samples), {me});
    if (mine !== utterance) return;
    $("t-hear").textContent = Math.round(performance.now() - t0) + " ms";
    if (d.closed) { caption(d.closed.who, d.closed.text, true); drafted = ""; }
    if (d.who !== who) setWho(d.who);
    if (d.text) { partial = d.text; caption(d.who, partial, false); }
  });
}
function finish(me = holding) {
  const mine = session, from = stoppedAt, draft = drafted;
  speaking = false; quiet = seconds = 0; before = []; partial = drafted = ""; utterance++;
  later(async () => {
    const d = await post("/end", new ArrayBuffer(0), {me});
    if (mine !== session) return;
    if (!d.text) { now?.remove(); now = null; if (!speaking) setWho(null); return; }
    lastWho = d.who;
    caption(d.who, d.text, true);
    if (d.stop) { await end(); status("Stopped, because somebody asked not to be recorded."); return; }
    if (speaking) return;
    setWho(null);
    if (d.who === "them" && norm(d.text) !== norm(draft)) suggest(d.text, from);
    if (d.who !== "them" && draft) dropDraft();
  });
}
function piece(data) {
  const loud = Math.sqrt(data.reduce((a, s) => a + s * s, 0) / data.length), voiced = loud > +$("gate").value;
  $("level").value = loud;
  if (!speaking) {
    if (!voiced) { before.push(data); if (before.length > 2) before.shift(); return; }
    speaking = true; dropDraft();
    before.forEach(send); before = [];
  }
  send(data); seconds += data.length / RATE;
  if (voiced) {
    if (quiet && drafted) dropDraft();  // they went on talking
    quiet = 0; stoppedAt = performance.now();
  } else quiet++;
  if (quiet) {  // draft on the first quiet piece, and again if more words come through
    const mine = utterance, from = stoppedAt;
    later(async () => {
      if (mine === utterance && quiet && partial && who === "them" && norm(partial) !== norm(drafted)) { drafted = partial; suggest(partial, from); }
    });
  }
  if (quiet >= 5 || seconds > 12) finish();  // 0.8 seconds of quiet
}
async function openMic(use) {
  stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: false, noiseSuppression: true}});
  ctx = new AudioContext({sampleRate: RATE});
  await ctx.resume();
  node = ctx.createScriptProcessor(512, 1, 1);
  node.onaudioprocess = e => use(e.inputBuffer.getChannelData(0));
  ctx.createMediaStreamSource(stream).connect(node);
  node.connect(ctx.destination);
}
function closeSound() {
  clearInterval(player);
  stream?.getTracks().forEach(t => t.stop());
  ctx?.close();
  stream = ctx = node = player = null;
}

// ---- A call ----
async function begin(demo) {
  if (live) return;
  live = true; $("start").disabled = $("demo").disabled = $("learn").disabled = true;
  status(demo ? "Getting the demo ready..." : "Starting...");
  try {
    clear();
    await post("/call/start", {demo});
    if (demo) await playDemo();
    else {
      const pending = [];
      await openMic(data => { pending.push(...data); while (pending.length >= PIECE) piece(Float32Array.from(pending.splice(0, PIECE))); });
    }
  } catch (e) { closeSound(); live = false; idle(); status("Couldn't start: " + e.message); return; }
  status(demo ? "Demo call. Both voices are computer voices." : "Listening", true);
  $("who").hidden = false; setWho(null); $("stop").disabled = false;
}
// Plays the sound, and hands over each piece at the moment it is heard.
async function playDemo() {
  ctx = new AudioContext({sampleRate: RATE});
  const sound = await ctx.decodeAudioData(await (await fetch("/demo.wav")).arrayBuffer()), data = sound.getChannelData(0);
  const source = ctx.createBufferSource();
  source.buffer = sound; source.connect(ctx.destination);
  await ctx.resume();
  const from = ctx.currentTime; let at = 0;
  source.start(from);
  player = setInterval(() => {
    while (ctx && at + PIECE <= (ctx.currentTime - from) * RATE && at + PIECE <= data.length) { piece(data.slice(at, at + PIECE)); at += PIECE; }
    if (at + PIECE > data.length) end();
  }, 20);
}
function idle() {
  $("who").hidden = true; $("start").disabled = !$("ok").checked; $("demo").disabled = $("learn").disabled = false; $("stop").disabled = true; $("level").value = 0;
}
async function end() {
  if (!live) return;
  closeSound();
  if (speaking) finish();
  await queue.catch(() => {});
  session++; utterance++; speaking = false; live = false;
  $("ok").checked = false;
  idle(); $("start").disabled = $("demo").disabled = true;
  status("Writing the summary...");
  try {
    const d = await post("/call/end");
    if (d.turns) {
      $("summary").textContent = d.summary || "No summary this time.";
      $("notes").replaceChildren(...d.notes.map(([kind, text]) => {
        const li = document.createElement("li"), b = document.createElement("b");
        b.textContent = {fact: "Fact: ", todo: "To do: "}[kind];
        li.append(b, text); return li;
      }));
      $("after").showModal();
    }
    status("Off. Nothing is listening.");
  } catch (e) { status("Couldn't write the summary: " + e.message); }
  $("demo").disabled = false;
}
function clear() {
  $("talk").innerHTML = '<p class="empty">Captions show up here while people talk.</p>';
  $("line").textContent = "Your next line shows up here."; for (const t of ["hear", "first", "wait"]) $("t-" + t).textContent = "–";
  said = last = partial = drafted = ""; now = null; before = []; quiet = seconds = 0; lastWho = null;
}
$("ok").onchange = () => { if (!live) $("start").disabled = !$("ok").checked; else if (!$("ok").checked) end(); };
$("start").onclick = () => begin(false);
$("demo").onclick = () => begin(true);
$("stop").onclick = end;
$("after").onclose = () => { post("/call/clear").catch(() => {}); clear(); };
$("copy").onclick = () => navigator.clipboard.writeText([$("summary").textContent, ...[...$("notes").children].map(l => "- " + l.textContent)].join("\n"));
document.querySelectorAll("[data-close]").forEach(b => { b.onclick = () => b.closest("dialog").close(); });
$("who").onclick = async () => {
  if (!lastWho || speaking) return;
  lastWho = (await post("/swap", {who: lastWho === "them" ? "me" : "them"})).who;
  const p = $("talk").lastElementChild;
  p.className = lastWho; p.firstChild.textContent = lastWho === "me" ? "You" : "Them"; setWho(null);
  if (lastWho === "them") suggest(p.lastChild.textContent); else dropDraft();
};
$("typed").onkeydown = async e => {
  const text = e.target.value.trim();
  if (e.key !== "Enter" || !text) return;
  e.target.value = ""; now = null; caption("them", text, true);
  await post("/typed", {text}); suggest(text);
};

// ---- Styles and keys ----
function setStyle(s) {
  style = s;
  for (const b of $("styles").children) if (b.dataset.style) { b.classList.toggle("on", b.dataset.style === s); b.setAttribute("aria-pressed", b.dataset.style === s); }
  if (said) suggest(said);
}
const another = () => said && suggest(said, 0, last);
function button(key, text, run) {
  const b = document.createElement("button"), k = document.createElement("kbd");
  k.textContent = key; b.append(k, text); b.onclick = run; $("styles").append(b); return b;
}
addEventListener("keydown", e => {
  if (e.target.type === "text" || e.metaKey || e.ctrlKey || document.querySelector("dialog[open]")) return;
  if (e.code === "Space" && live) { e.preventDefault(); if (!holding) { if (speaking) finish(false); holding = true; } }
  else if (!e.repeat && Object.keys(styles)[e.key - 1]) setStyle(Object.keys(styles)[e.key - 1]);
  else if (!e.repeat && e.key === "r") another();
});
const release = () => { if (holding && speaking) finish(true); holding = false; };
addEventListener("keyup", e => { if (e.code === "Space") release(); });
addEventListener("blur", release);

// ---- My voice ----
const STEPS = [[12, "Talk normally about your day."], [6, "Now a little quieter."], [6, "Now a little louder."], [8, "Now say, with small gaps: yes, okay, right, sure, of course."]];
let recording = false;
function voiceState(on) {
  knowsMe = on; $("learn").textContent = on ? "My voice: on" : "Learn my voice"; $("forget").hidden = !on;
  $("hint").textContent = on ? "Your voice is skipped by itself. Hold Space if it slips." : "Hold Space while you talk, so your voice is skipped.";
}
$("learn").onclick = () => {
  $("voicetext").textContent = "Takes 32 seconds, just you talking. A voiceprint (a list of numbers) stays on this Mac. The recording does not.";
  $("voicebox").showModal();
};
$("record").onclick = async () => {
  if (recording || live) return;
  const parts = [];
  recording = true; $("record").disabled = true;
  try {
    await openMic(data => parts.push(Float32Array.from(data)));
    for (const [length, what] of STEPS)
      for (let left = length; left && recording; left--) { $("voicetext").textContent = what + " " + left; await new Promise(r => setTimeout(r, 1000)); }
    closeSound();
    if (recording) {
      const all = new Float32Array(parts.length * 512);
      parts.forEach((p, i) => all.set(p, i * 512));
      $("voicetext").textContent = "Learning...";
      await post("/voice/learn", pcm(all), {});
      voiceState(true); $("voicetext").textContent = "Got it. The recording is gone.";
    }
  } catch (e) { $("voicetext").textContent = e.message; }
  closeSound(); recording = false; $("record").disabled = false;
};
$("voicebox").onclose = () => { recording = false; };
$("forget").onclick = async () => { await post("/voice/forget"); voiceState(false); $("voicetext").textContent = "Forgotten."; };

post("/status").then(d => {
  styles = d.styles; $("demo").hidden = !d.demo; voiceState(d.voice);
  Object.entries(styles).forEach(([k, name], i) => { button(i + 1, name, () => setStyle(k)).dataset.style = k; });
  button("R", "Another", another); setStyle("clear");
}).catch(e => status("Can't reach the helper: " + e.message));
