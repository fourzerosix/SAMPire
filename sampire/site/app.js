/* SAMPire site behavior: a playable browser drum machine (Web Audio, synthesized, no samples), live themes taken from
   SAMPire's real theme table, an animated waveform, scroll reveals, tabs, a lightbox and a few easter eggs. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* ------------------------------------------------------------------ themes */
  var THEMES = window.SAMPIRE_THEMES || {};
  function rgb(c) { return "rgb(" + c[0] + "," + c[1] + "," + c[2] + ")"; }
  function mix(a, b, f) { return [0, 1, 2].map(function (i) { return Math.round(a[i] * (1 - f) + b[i] * f); }); }
  function lum(c) { return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255; }
  function setTheme(name) {
    var t = THEMES[name]; if (!t) return;
    var s = document.documentElement.style, bg = t.bg, acc = t.accent, bd = t.border || mix(bg, acc, 0.45);
    var bright = lum(acc) < 0.35 ? mix(acc, [255, 255, 255], 0.5) : acc;
    s.setProperty("--bg", rgb(bg)); s.setProperty("--panel", rgb(mix(bg, [255, 255, 255], 0.06)));
    s.setProperty("--panel2", rgb(mix(bg, [255, 255, 255], 0.11))); s.setProperty("--line", rgb(mix(bg, bd, 0.65)));
    s.setProperty("--text", rgb(t.text || [236, 236, 236])); s.setProperty("--accent", rgb(bright));
    s.setProperty("--accent2", rgb(t.title || [255, 255, 255])); s.setProperty("--blood", rgb(mix(bright, bg, 0.35)));
    s.setProperty("--glow", "rgba(" + bright.join(",") + ",.35)");
    $$(".theme").forEach(function (b) { b.classList.toggle("on", b.dataset.t === name); });
    try { localStorage.setItem("sampire-theme", name); } catch (e) {}
    pads.forEach(function (p, i) { p.el.style.setProperty("--padc", padColor(i)); });
  }
  var tg = $("#themes");
  if (tg) {
    Object.keys(THEMES).forEach(function (n) {
      var t = THEMES[n], b = document.createElement("button");
      b.className = "theme"; b.dataset.t = n;
      b.innerHTML = '<i style="background:linear-gradient(90deg,' + t.a.map(rgb).join(",") + ')"></i>' + n;
      b.onclick = function () { setTheme(n); };
      tg.appendChild(b);
    });
  }

  /* ------------------------------------------------------------------ audio engine (synthesized) */
  var ctx, master, rec_dest, clickBus, noiseBuf, crusher, kit = "tr808", metroOn = false, bpm = 96, swing = 0;
  var KITS = {
    tr808: { name: "TR-808", kick: [160, 42, 0.75], snare: [185, 0.2, 0.22], hat: [7000, 0.05, 0.28], tom: 1, crush: 0 },
    tr909: { name: "TR-909", kick: [190, 50, 0.38], snare: [200, 0.26, 0.2], hat: [8500, 0.04, 0.22], tom: 1.2, crush: 0 },
    tr606: { name: "TR-606", kick: [140, 55, 0.25], snare: [220, 0.15, 0.15], hat: [9500, 0.025, 0.12], tom: 1.4, crush: 0 },
    linn: { name: "LinnDrum", kick: [120, 60, 0.3], snare: [170, 0.3, 0.22], hat: [8000, 0.045, 0.25], tom: .9, crush: 12 },
    sp1200: { name: "SP-1200", kick: [130, 48, 0.4], snare: [175, 0.28, 0.24], hat: [6500, 0.05, 0.3], tom: .9, crush: 7 },
    sp404: { name: "SP-404", kick: [150, 44, 0.55], snare: [190, 0.24, 0.25], hat: [7000, 0.05, 0.3], tom: 1, crush: 5 }
  };
  function init() {
    if (ctx) { if (ctx.state === "suspended") ctx.resume(); return; }
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    master = ctx.createGain(); master.gain.value = 0.85;
    var comp = ctx.createDynamicsCompressor(); comp.threshold.value = -10; comp.ratio.value = 4;
    crusher = ctx.createWaveShaper(); crusher.curve = crushCurve(0);
    master.connect(crusher); crusher.connect(comp); comp.connect(ctx.destination);
    rec_dest = ctx.createMediaStreamDestination(); comp.connect(rec_dest);   // the recorder taps the mix, never the click
    clickBus = ctx.createGain(); clickBus.connect(ctx.destination);          // the metronome goes to the speakers only
    var n = ctx.sampleRate * 1.5; noiseBuf = ctx.createBuffer(1, n, ctx.sampleRate);
    var d = noiseBuf.getChannelData(0); for (var i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
  }
  function crushCurve(bits) {
    var n = 2048, c = new Float32Array(n), q = bits ? Math.pow(2, bits - 1) : 0;
    for (var i = 0; i < n; i++) { var x = i / (n - 1) * 2 - 1; c[i] = q ? Math.round(x * q) / q : x; }
    return c;
  }
  function env(g, t, a, d, peak) { g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + d); }
  function osc(type, f0, f1, t, dur, peak, dest) {
    var o = ctx.createOscillator(), g = ctx.createGain(); o.type = type; o.frequency.setValueAtTime(f0, t);
    if (f1) o.frequency.exponentialRampToValueAtTime(f1, t + dur * 0.5);
    env(g, t, 0.002, dur, peak); o.connect(g); g.connect(dest || master); o.start(t); o.stop(t + dur + 0.05);
  }
  function noise(t, dur, peak, type, freq, q, dest) {
    var s = ctx.createBufferSource(); s.buffer = noiseBuf; var f = ctx.createBiquadFilter(), g = ctx.createGain();
    f.type = type; f.frequency.value = freq; f.Q.value = q || 0.8; env(g, t, 0.001, dur, peak);
    s.connect(f); f.connect(g); g.connect(dest || master); s.start(t, Math.random() * 0.5); s.stop(t + dur + 0.05);
  }
  var K;
  var SOUNDS = {
    kick: function (t, v) { osc("sine", K.kick[0], K.kick[1], t, K.kick[2], v); noise(t, 0.012, v * 0.3, "highpass", 3000); },
    kick2: function (t, v) { osc("sine", K.kick[0] * 1.3, K.kick[1] * 1.2, t, K.kick[2] * 0.6, v); },
    snare: function (t, v) { osc("triangle", K.snare[0], K.snare[0] * 0.6, t, K.snare[1] * 0.8, v * 0.6); noise(t, K.snare[2], v * 0.7, "highpass", 1800); },
    snare2: function (t, v) { osc("triangle", K.snare[0] * 1.3, 0, t, 0.08, v * 0.5); noise(t, K.snare[2] * 1.3, v * 0.8, "bandpass", 2500, 0.5); },
    clap: function (t, v) { [0, 0.011, 0.023].forEach(function (d) { noise(t + d, 0.02, v * 0.6, "bandpass", 1500, 1.2); }); noise(t + 0.034, 0.18, v * 0.55, "bandpass", 1400, 1.2); },
    rim: function (t, v) { osc("square", 1700, 0, t, 0.025, v * 0.35); osc("square", 480, 0, t, 0.03, v * 0.3); },
    hat: function (t, v) { metal(t, K.hat[1], v * 0.4); },
    hat2: function (t, v) { metal(t, K.hat[1] * 0.7, v * 0.3, 1.18); },
    open: function (t, v) { metal(t, K.hat[2] * 2.2, v * 0.4); },
    tom: function (t, v) { osc("sine", 190 * K.tom, 120 * K.tom, t, 0.35, v * 0.9); },
    tom2: function (t, v) { osc("sine", 120 * K.tom, 70 * K.tom, t, 0.45, v * 0.9); },
    cow: function (t, v) { osc("square", 560, 0, t, 0.35, v * 0.2); osc("square", 835, 0, t, 0.35, v * 0.2); },
    conga: function (t, v) { osc("sine", 330, 250, t, 0.22, v * 0.8); noise(t, 0.01, v * 0.2, "bandpass", 2000); },
    crash: function (t, v) { metal(t, 1.1, v * 0.35, 0.9); },
    perc: function (t, v) { osc("sine", 900, 600, t, 0.12, v * 0.5); },
    zap: function (t, v) { osc("sawtooth", 3000, 80, t, 0.3, v * 0.25); }
  };
  function metal(t, dur, peak, spread) {
    var hp = ctx.createBiquadFilter(), g = ctx.createGain(); hp.type = "highpass"; hp.frequency.value = K.hat[0] * 0.7;
    env(g, t, 0.001, dur, peak); hp.connect(g); g.connect(master);
    [263, 400, 421, 474, 587, 845].forEach(function (f) {
      var o = ctx.createOscillator(); o.type = "square"; o.frequency.value = f * 1.9 * (spread || 1); var og = ctx.createGain(); og.gain.value = 0.3;
      o.connect(og); og.connect(hp); o.start(t); o.stop(t + dur + 0.05);
    });
  }
  function click(t, accent) {
    var o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = accent ? 1760 : 1100; env(g, t, 0.001, 0.04, 0.4);
    o.connect(g); g.connect(clickBus); o.start(t); o.stop(t + 0.08);
  }
  function play(name, t, v) { init(); K = KITS[kit]; (SOUNDS[name])(t || ctx.currentTime, v || 0.9); }

  /* ------------------------------------------------------------------ pads and sequencer */
  var PADS = [["kick", "1", "kick"], ["kick2", "2", "kick2"], ["snare", "3", "snare"], ["clap", "4", "clap"],
              ["rim", "q", "rim"], ["hat", "w", "hat"], ["open", "e", "open hat"], ["tom", "r", "tom"],
              ["tom2", "a", "low tom"], ["cow", "s", "cowbell"], ["conga", "d", "conga"], ["crash", "f", "crash"],
              ["perc", "z", "perc"], ["zap", "x", "zap"], ["snare2", "c", "snare 2"], ["hat2", "v", "hat 2"]];
  var pg = $("#padgrid"), pads = [];
  function padColor(i) {
    var t = THEMES[safe("sampire-theme") || "sampire"] || THEMES.sampire; if (!t) return "#c0121c";
    var a = t.a.length > 3 ? t.a.slice(1, -1) : t.a, p = a[Math.min(a.length - 1, Math.floor((i % 4) * a.length / 4))];
    return rgb(p);
  }
  function safe(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  if (pg) PADS.forEach(function (p, i) {
    var b = document.createElement("button"); b.className = "pad"; b.innerHTML = "<small>" + p[1].toUpperCase() + "</small><span>" + p[2] + "</span>";
    b.style.setProperty("--padc", padColor(i)); b.setAttribute("aria-label", "pad " + (i + 1) + " " + p[2]);
    b.addEventListener("pointerdown", function (e) { e.preventDefault(); hit(i); }); pg.appendChild(b); pads.push({ el: b, snd: p[0], key: p[1] });
  });
  function flash(i) { var e = pads[i].el; e.classList.add("hit"); setTimeout(function () { e.classList.remove("hit"); }, 110); }
  function hit(i) { play(pads[i].snd); flash(i); }
  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || /input|select|textarea/i.test((e.target.tagName || ""))) return;
    var k = e.key.toLowerCase(), i = pads.findIndex(function (p) { return p.key === k; });
    if (i >= 0 && !e.repeat && onScreen($("#machine"))) { hit(i); return; }
    if (k === " " && onScreen($("#machine"))) { e.preventDefault(); toggle(); }
    if (k === "m" && onScreen($("#machine"))) { var m = $("#metro"); if (m) m.click(); }
  });
  function onScreen(el) { if (!el) return false; var r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }

  var ROWS = [["kick", 0, "kick", [0, 4, 7, 10]], ["snare", 2, "snare", [4, 12]], ["hat", 5, "hat", [0, 2, 4, 6, 8, 10, 12, 14]],
              ["clap", 3, "clap", [12]], ["open", 6, "open hat", [6, 14]], ["tom", 7, "tom", []]];
  var steps = ROWS.map(function (r) { var a = new Array(16).fill(false); r[3].forEach(function (s) { a[s] = true; }); return a; });
  var sg = $("#seq"), cells = [];
  if (sg) ROWS.forEach(function (r, ri) {
    var row = document.createElement("div"); row.className = "row"; row.innerHTML = '<span class="nm">' + r[2] + "</span>"; cells[ri] = [];
    for (var s = 0; s < 16; s++) (function (s) {
      var b = document.createElement("button"); b.setAttribute("aria-label", r[2] + " step " + (s + 1)); if (steps[ri][s]) b.className = "on";
      b.onclick = function () { steps[ri][s] = !steps[ri][s]; b.classList.toggle("on", steps[ri][s]); init(); if (steps[ri][s]) play(PADS[r[1]][0]); };
      row.appendChild(b); cells[ri][s] = b;
    })(s);
    sg.appendChild(row);
  });
  var playing = false, step = 0, next = 0, timer = null, countLeft = 0, countBeats = 0, recording = false, rec = null, chunks = [];
  function schedule() {
    while (next < ctx.currentTime + 0.12) {
      var spb = 60 / bpm / 4, t = next + (step % 2 ? swing * spb : 0);
      if (countLeft > 0) {                                   // count-in: clicks only, never recorded
        click(t, countLeft === countBeats); countLeft--; next += 60 / bpm; setTimeout(uiTick, 0);
        if (countLeft === 0) { step = 0; startRec(); }
        continue;
      }
      ROWS.forEach(function (r, ri) { if (steps[ri][step]) { play(PADS[r[1]][0], t, 0.85); } });
      if (metroOn && step % 4 === 0) click(t, step === 0);
      (function (s, when) { setTimeout(function () { mark(s); }, Math.max(0, (when - ctx.currentTime) * 1000)); })(step, t);
      step = (step + 1) % 16; next += spb;
    }
  }
  function uiTick() { var l = $("#lcd"); if (l && countLeft > 0) l.textContent = "COUNT " + countLeft; }
  function mark(s) { cells.forEach(function (r) { r.forEach(function (c, i) { c.classList.toggle("now", i === s); }); }); var l = $("#lcd"); if (l && playing) l.textContent = "PLAY  step " + (s + 1) + "/16"; }
  function toggle() {
    init(); K = KITS[kit];
    if (playing) { playing = false; clearInterval(timer); cells.forEach(function (r) { r.forEach(function (c) { c.classList.remove("now"); }); }); stopRec(); setLcd("STOP"); setBtn(false); return; }
    playing = true; step = 0; next = ctx.currentTime + 0.06; setBtn(true);
    if ($("#rec") && $("#rec").classList.contains("on") && $("#cnt") && $("#cnt").checked) { countBeats = countLeft = 4; }
    else if ($("#rec") && $("#rec").classList.contains("on")) startRec();
    timer = setInterval(schedule, 25);
  }
  function setBtn(on) { var b = $("#play"); if (b) { b.classList.toggle("on", on); b.textContent = on ? "Stop" : "Play"; } }
  function setLcd(t) { var l = $("#lcd"); if (l) l.textContent = t; }
  function startRec() {
    if (!window.MediaRecorder || recording) return; var armed = $("#rec"); if (!armed || !armed.classList.contains("on")) return;
    chunks = []; rec = new MediaRecorder(rec_dest.stream); rec.ondataavailable = function (e) { chunks.push(e.data); };
    rec.onstop = function () { var url = URL.createObjectURL(new Blob(chunks, { type: rec.mimeType })), a = $("#dl");
      if (a) { a.href = url; a.download = "sampire-beat." + (rec.mimeType.indexOf("ogg") >= 0 ? "ogg" : "webm"); a.hidden = false; } };
    rec.start(); recording = true;
  }
  function stopRec() { if (recording && rec) { rec.stop(); recording = false; } }
  var bind = function (id, ev, fn) { var e = $(id); if (e) e.addEventListener(ev, fn); };
  bind("#play", "click", toggle);
  bind("#metro", "click", function () { metroOn = !metroOn; this.classList.toggle("on", metroOn); init(); });
  bind("#rec", "click", function () { this.classList.toggle("on"); if (!window.MediaRecorder) setLcd("recording is not supported here"); });
  bind("#kit", "change", function () { kit = this.value; init(); crusher.curve = crushCurve(KITS[kit].crush); setLcd(KITS[kit].name); play("kick"); });
  bind("#bpm", "input", function () { bpm = +this.value; $("#bpmv").textContent = bpm; });
  bind("#swing", "input", function () { swing = this.value / 100; });
  bind("#tap", "click", function () { var n = performance.now(); (tap.t = (tap.t || []).filter(function (x) { return n - x < 2000; })).push(n);
    if (tap.t.length > 1) { var iv = (tap.t[tap.t.length - 1] - tap.t[0]) / (tap.t.length - 1); bpm = Math.max(50, Math.min(180, Math.round(60000 / iv))); $("#bpm").value = bpm; $("#bpmv").textContent = bpm; } });
  function tap() {}

  /* ------------------------------------------------------------------ hero waveform and drips */
  var cv = $("#wave");
  if (cv) {
    var g = cv.getContext("2d"), t0 = 0;
    (function draw() {
      var w = cv.width = cv.clientWidth * devicePixelRatio, h = cv.height = cv.clientHeight * devicePixelRatio, cs = getComputedStyle(document.documentElement);
      var col = cs.getPropertyValue("--accent").trim() || "#f33"; g.clearRect(0, 0, w, h); t0 += 0.02;
      g.fillStyle = col; var bars = Math.floor(w / (7 * devicePixelRatio));
      for (var i = 0; i < bars; i++) {
        var x = i / bars, e = Math.sin(x * 9 + t0) * 0.5 + Math.sin(x * 23 - t0 * 1.7) * 0.3 + Math.sin(x * 5 + t0 * 0.6) * 0.2;
        var amp = (0.12 + Math.abs(e) * (0.6 + 0.4 * Math.sin(t0 * 2 + x * 4))) * h * 0.5;
        g.globalAlpha = 0.35 + 0.65 * (amp / (h * 0.5)); g.fillRect(i * 7 * devicePixelRatio, h / 2 - amp, 4 * devicePixelRatio, amp * 2);
      }
      g.globalAlpha = 1; requestAnimationFrame(draw);
    })();
  }
  var dr = $(".drips");
  if (dr) for (var i = 0; i < 16; i++) { var d = document.createElement("i"); d.style.left = (3 + i * 6 + Math.random() * 4) + "%"; d.style.setProperty("--h", (30 + Math.random() * 110) + "px");
    d.style.animationDelay = (Math.random() * 7) + "s"; d.style.animationDuration = (6 + Math.random() * 5) + "s"; dr.appendChild(d); }

  /* ------------------------------------------------------------------ bats (click the logo, or press b) */
  function bats() {
    for (var i = 0; i < 7; i++) (function (i) { setTimeout(function () {
      var s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 46 24"); s.setAttribute("class", "bat");
      s.innerHTML = '<path d="M23 20 L20 12 L14 14 L10 6 L8 12 C4 9 2 11 0 13 C6 13 8 18 12 17 C14 15 18 17 23 20 C28 17 32 15 34 17 C38 18 40 13 46 13 C44 11 42 9 38 12 L36 6 L32 14 L26 12 Z"/>';
      s.style.setProperty("--x0", "-60px"); s.style.setProperty("--y0", (80 + Math.random() * innerHeight * 0.6) + "px"); s.style.animationDuration = (3 + Math.random() * 2.5) + "s";
      document.body.appendChild(s); setTimeout(function () { s.remove(); }, 6000); }, i * 260); })(i);
  }
  var wm = $(".wordmark"); if (wm) wm.addEventListener("click", bats);
  var seq = [], konami = "ArrowUpArrowUpArrowDownArrowDownArrowLeftArrowRightArrowLeftArrowRightba";
  document.addEventListener("keydown", function (e) { if (e.key === "b" && !onScreen($("#machine"))) bats(); seq.push(e.key); seq = seq.slice(-10);
    if (seq.join("") === konami) { setTheme("blood-moon"); bats(); } });

  /* ------------------------------------------------------------------ reveal, counters, tabs, lightbox, copy */
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }); }, { threshold: 0.12 });
    $$(".rv").forEach(function (e) { io.observe(e); });
    var co = new IntersectionObserver(function (es) { es.forEach(function (e) { if (!e.isIntersecting) return; co.unobserve(e.target);
      var to = +e.target.dataset.to, t = 0, el = e.target; (function step() { t += 0.04; var v = Math.round(to * (1 - Math.pow(1 - Math.min(t, 1), 3))); el.textContent = v.toLocaleString("en-US"); if (t < 1) requestAnimationFrame(step); })(); }); });
    $$("[data-to]").forEach(function (e) { co.observe(e); });
  } else { $$(".rv").forEach(function (e) { e.classList.add("in"); }); $$("[data-to]").forEach(function (e) { e.textContent = (+e.dataset.to).toLocaleString("en-US"); }); }
  $$(".tabs").forEach(function (tb) {
    $$("button", tb).forEach(function (b) { b.onclick = function () {
      $$("button", tb).forEach(function (x) { x.classList.toggle("on", x === b); });
      var scope = tb.parentElement; $$(".pane", scope).forEach(function (p) { p.classList.toggle("on", p.id === b.dataset.t); }); }; });
  });
  var lb = $("#lb"), lbi = lb && $("img", lb), lbc = lb && $(".cap", lb);
  function open(src, cap) { if (!lb) return; lbi.src = src; lbc.textContent = cap || ""; lb.classList.add("on"); }
  $$(".gallery a, .shot img").forEach(function (a) { a.addEventListener("click", function (e) { e.preventDefault(); var im = a.tagName === "IMG" ? a : $("img", a);
    open(a.getAttribute("href") || im.src, im.alt); }); });
  if (lb) { lb.addEventListener("click", function () { lb.classList.remove("on"); }); document.addEventListener("keydown", function (e) { if (e.key === "Escape") lb.classList.remove("on"); }); }
  $$(".filters button").forEach(function (b) { b.onclick = function () { $$(".filters button").forEach(function (x) { x.classList.toggle("on", x === b); });
    $$(".gallery a").forEach(function (a) { a.classList.toggle("hide", b.dataset.f !== "all" && a.dataset.c !== b.dataset.f); }); }; });
  $$("pre.cp").forEach(function (p) { var b = document.createElement("button"); b.className = "copy"; b.textContent = "copy"; p.appendChild(b);
    b.onclick = function () { var txt = $("code", p).innerText; (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).then(function () { b.textContent = "copied"; setTimeout(function () { b.textContent = "copy"; }, 1400); }, function () { b.textContent = "select it"; }); }; });

  var saved = safe("sampire-theme"); if (saved && THEMES[saved]) setTheme(saved);
})();
