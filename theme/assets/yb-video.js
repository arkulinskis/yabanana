/* yb-video.js: the lyric video. A verse becomes an MP4 (1080 x 1920 or 1920 x 1080, 30 pictures a second), made in this browser:
   picture k is drawn and stamped at k / 30 s and the sound is mixed offline to the same length, so a slow computer only takes
   longer. Words light up on the beat's own steps, shared out by syllables like in Perform mode. With a take the voice is mixed in
   at its place against the beat; the words still follow the beat, not the voice.
     YB.video.can(size) -> Promise of true/false (WebCodecs with H.264 and AAC)
     YB.video.plan({lines, from, title, author, beat, bpm, bpl, scene, look, size, take}) -> the timeline
     YB.video.draw(ctx, plan, t) one picture · YB.video.make(plan, onProgress, signal) -> Promise {blob, seconds, width, height}
     YB.video.preview(canvas, plan, onEnd) -> stop() plays it live
   plan's from = the first line's number in the whole song, so a take of the whole song starts in the right place.
   The MP4 writer comes from VideoBlog Buddy's exact export (vb-export.js), our own code. */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {}, P = YB.player, V = YB.video = {}, FPS = 30, RATE = 48000, START = 0.005, MAX = 180;
  V.SIZES = { tall: [1080, 1920], wide: [1920, 1080] };
  V.MAX = MAX;
  var LOOKS = { night: { bg: '#15121f', ink: '#f6f1e4', dim: '#756d8c', lit: '#ffc21a', dot: '#ff5a92' },
    cream: { bg: '#fff7e0', ink: '#1d1830', dim: '#8d86a0', lit: '#b8174f', dot: '#ffc21a' } };
  var SCENE = { rap: { bg: '#e8a317', ink: '#1d1830', dim: '#8a5c00', lit: '#8f0f3c', dot: '#1d1830' },
    poetry: { bg: '#2f47b4', ink: '#ffffff', dim: '#a9b7f2', lit: '#ffd257', dot: '#ffd257' },
    pop: { bg: '#c81e5c', ink: '#ffffff', dim: '#f6b3cb', lit: '#ffd257', dot: '#ffd257' } };

  var checked = {};
  function config(W, H) {
    var k = W + 'x' + H;
    if (!checked[k]) checked[k] = (async function () {
      if (!window.VideoEncoder || !window.AudioEncoder || !window.VideoFrame || !window.AudioData || !window.OfflineAudioContext) return null;
      var audio = { codec: 'mp4a.40.2', sampleRate: RATE, numberOfChannels: 2, bitrate: 160000 };
      if (!(await AudioEncoder.isConfigSupported(audio)).supported) return null;
      for (var c of ['avc1.640028', 'avc1.4d0028', 'avc1.42e028']) {
        var video = { codec: c, width: W, height: H, bitrate: 6e6, framerate: FPS, avc: { format: 'avc' } };
        try { if ((await VideoEncoder.isConfigSupported(video)).supported) return { video: video, audio: audio }; } catch (e) { /* the next one */ }
      }
      return null;
    })()['catch'](function () { return null; });
    return checked[k];
  }
  V.can = function (size) { var s = V.SIZES[size] || V.SIZES.tall; return config(s[0], s[1]).then(function (c) { return !!c; }); };

  V.plan = function (o) {
    var b = YB.beat(o.beat), bpl = o.bpl || 1, sd = P.stepDur(b, o.bpm), bar = sd * b.steps, spl = b.steps * bpl, s = V.SIZES[o.size] || V.SIZES.tall;
    var fit = Math.max(1, Math.floor((MAX / bar - 2) / bpl)), src = (o.lines || []).filter(function (l) { return String(l || '').trim(); }), lines = src.slice(0, fit);
    var first = (o.from || 0) * bpl, late = first - Math.floor(first);   // half-bar lines: the verse may start in the middle of a bar
    var rows = lines.map(function (text, i) {
      var w = YB.words.beats(String(text).trim()), tot = w.reduce(function (a, x) { return a + Math.max(1, x.n); }, 0) || 1, acc = 0, t0 = START + (1 + late + i * bpl) * bar;
      return { text: String(text).trim(), t: t0, words: w.map(function (x) {
        var st = Math.round(acc / tot * spl); acc += Math.max(1, x.n);
        return { w: x.t, t: t0 + st * sd + (b.per % 2 === 0 && st % 2 === 1 ? b.swing * sd : 0) };
      }) };
    });
    var bars = Math.ceil(late + rows.length * bpl - 1e-6), secs = Math.round((START + (bars + 2) * bar) * FPS) / FPS;
    return { rows: rows, cut: src.length - lines.length, bar: bar, beatSecs: sd * b.per, end: START + (1 + late + rows.length * bpl) * bar, secs: secs, W: s[0], H: s[1], beat: b, bpm: o.bpm || b.bpm, bpl: bpl, from: Math.floor(first + 1e-6),
      title: o.title || 'Untitled', author: o.author || '', look: o.look === 'scene' ? SCENE[o.scene] || SCENE.rap : LOOKS[o.look] || LOOKS.night, take: o.take || null };
  };

  /* ---- one picture */
  var fonts = null;
  function ready() {
    if (!fonts) fonts = !document.fonts || !document.fonts.load ? Promise.resolve() : Promise.all(['800 90px "Bricolage Grotesque"', '700 40px "DM Sans"'].map(function (f) { return document.fonts.load(f); })).catch(function () {});
    return fonts;
  }
  V.ready = ready;
  function big(s) { return '800 ' + s + 'px "Bricolage Grotesque", "DM Sans", system-ui, sans-serif'; }
  function small(s) { return '700 ' + s + 'px "DM Sans", system-ui, sans-serif'; }
  function wrap(g, words, maxW) {
    var sp = g.measureText(' ').width, out = [[]], x = 0;
    words.forEach(function (w) { var n = g.measureText(w).width; if (x && x + n > maxW) { out.push([]); x = 0; } out[out.length - 1].push({ w: w, x: x, n: n }); x += n + sp; });
    out.forEach(function (r) { var l = r[r.length - 1]; r.width = l ? l.x + l.n : 0; });
    return out;
  }
  function fit(g, words, maxW, maxH, from, min) {
    for (var s = from; ; s -= 4) { g.font = big(s); var r = wrap(g, words, maxW); if (s <= min || (r.length * s * 1.14 <= maxH && r.every(function (x) { return x.width <= maxW; }))) return { size: s, rows: r }; }
  }
  V.draw = function (g, p, t) {
    var W = p.W, H = p.H, L = p.look, tall = H > W, m = Math.round(W * (tall ? 0.09 : 0.1)), maxW = W - 2 * m, u = tall ? W / 1080 : H / 1080, i, k = -1;
    g.fillStyle = L.bg; g.fillRect(0, 0, W, H); g.textBaseline = 'alphabetic'; g.textAlign = 'left';
    for (i = 0; i < p.rows.length; i++) if (t >= p.rows[i].t - 1e-6) k = i;
    // the beat: four dots at the bottom, the one that sounds now is full
    var beatN = Math.floor((t - START) / p.beatSecs + 1e-6), per = Math.round(p.bar / p.beatSecs), now = ((beatN % per) + per) % per, since = (t - START) - beatN * p.beatSecs, y0 = H - (tall ? 330 : 120) * u;
    for (i = 0; i < per; i++) { var on = i === now && t >= START, r = (on ? 15 + 9 * Math.max(0, 1 - since / 0.18) : 10) * u; g.fillStyle = on ? L.dot : L.dim; g.beginPath(); g.arc(m + 14 * u + i * 52 * u, y0, r, 0, 7); g.fill(); }
    g.fillStyle = L.ink; g.font = small(34 * u); g.textAlign = 'right'; g.fillText('yabanana.com', W - m, y0 + 12 * u); g.textAlign = 'left';
    var over = t >= p.end;
    if (k < 0 || over) {   // the first bar and the last: title and name
      var f = fit(g, p.title.split(/\s+/), maxW, H * 0.4, Math.round(150 * u), 48), y = H * 0.42 - f.rows.length * f.size * 0.57 + f.size;
      g.fillStyle = L.ink; f.rows.forEach(function (row, n) { row.forEach(function (w) { g.fillText(w.w, m + w.x, y + n * f.size * 1.14); }); });
      if (p.author) { g.font = small(48 * u); g.fillStyle = L.ink; g.fillText('by ' + p.author, m, y + f.rows.length * f.size * 1.14, maxW); }
      return;
    }
    // small on top: what song this is
    var top = tall ? 210 * u : 110 * u;
    g.font = small(36 * u); g.fillStyle = L.ink; g.fillText(p.title + (p.author ? ' · ' + p.author : ''), m, top, maxW);
    var row = p.rows[k], c = fit(g, row.words.map(function (x) { return x.w; }), maxW, H * (tall ? 0.36 : 0.42), Math.round((tall ? 118 : 132) * u), 40), lh = c.size * 1.14, yy = H * 0.47 - c.rows.length * lh / 2 + c.size * 0.8, n = 0;
    c.rows.forEach(function (line, ri) { line.forEach(function (w) {
      var lit = t >= row.words[n].t - 1e-6, age = t - row.words[n].t; n++;
      g.font = big(c.size); g.fillStyle = lit ? L.lit : L.ink; g.globalAlpha = lit ? 1 : 0.62;
      g.fillText(w.w, m + w.x, yy + ri * lh - (lit && age < 0.12 ? 10 * u * (1 - age / 0.12) : 0)); g.globalAlpha = 1;
    }); });
    function side(r, y, up) {
      if (!r) return; g.font = small((tall ? 44 : 42) * u); g.fillStyle = L.ink; g.globalAlpha = 0.72; var rows = wrap(g, r.text.split(/\s+/), maxW).slice(0, 2);
      rows.forEach(function (x, i) { var yl = y + (up ? i - rows.length + 1 : i) * 56 * u; x.forEach(function (w) { g.fillText(w.w, m + w.x, yl); }); }); g.globalAlpha = 1;
    }
    side(p.rows[k - 1], yy - c.size - 50 * u, true); side(p.rows[k + 1], yy + (c.rows.length - 1) * lh + 110 * u, false);
  };

  /* ---- the sound: the beat from a bar before the words, and the take in its place. -> Promise of an AudioBuffer (mono) */
  V.sound = async function (p) {
    var first = p.from, voice = p.take ? await YB.takes.sound(p.take) : null;
    if (voice && Math.abs(voice.bpm - p.bpm) > 0.01) throw new Error('This take was recorded at ' + voice.bpm + ' BPM and the song is at ' + p.bpm + ' now. Record a new one, or set the tempo back.');
    // chords go round every four bars, drum patterns every two: the words' first bar is bar `first` of the song, as when it was recorded
    return P.render({ key: p.beat.key, bpm: p.bpm, secs: p.secs + 0.4, from: first + 3, rate: RATE }, function (ctx, out) {
      if (!voice) return;
      var src = ctx.createBufferSource(), g = ctx.createGain(), b = ctx.createBuffer(1, voice.data.length, voice.rate); b.copyToChannel(voice.data, 0); src.buffer = b;
      var pick = Math.min(0.3, p.bar / 2), a = START + p.bar - pick, off = voice.mark + first * p.bar - pick, len = p.end - a + 0.3;
      g.gain.setValueAtTime(0, 0); g.gain.setValueAtTime(0, a); g.gain.linearRampToValueAtTime(1.25, a + 0.02); g.gain.setValueAtTime(1.25, a + len - 0.15); g.gain.linearRampToValueAtTime(0, a + len);
      src.connect(g); g.connect(out); src.start(a + Math.max(0, -off), Math.max(0, off), len);
    });
  };

  V.preview = function (canvas, p, onEnd) {
    canvas.width = p.W; canvas.height = p.H;
    var g = canvas.getContext('2d', { alpha: false }), A = P.audio(), src = null, t0 = 0, raf = 0, done = false;
    function stop() { if (done) return; done = true; cancelAnimationFrame(raf); try { src.stop(); } catch (e) {} still(canvas, p); if (onEnd) onEnd(); }
    Promise.all([V.sound(p), ready()]).then(function (r) {
      if (done) return;
      src = A.ctx.createBufferSource(); src.buffer = r[0]; src.connect(A.ctx.destination); t0 = A.ctx.currentTime + 0.05; src.start(t0);
      (function loop() { if (done) return; var t = A.ctx.currentTime - t0 - (A.ctx.outputLatency || 0); if (t >= p.secs || !canvas.isConnected) return stop(); V.draw(g, p, Math.max(0, t)); raf = requestAnimationFrame(loop); })();
    }).catch(function (e) { done = true; if (onEnd) onEnd(String(e && e.message || e)); });
    return stop;
  };
  /* a picture from the middle of the first line, for the dialog */
  function still(canvas, p) { canvas.width = p.W; canvas.height = p.H; var g = canvas.getContext('2d', { alpha: false }), r = p.rows[0], w = r && r.words[Math.floor(r.words.length / 2)]; ready().then(function () { V.draw(g, p, w ? w.t + 0.2 : 0); }); }
  V.still = still;

  function bytes(b) { return b instanceof ArrayBuffer ? new Uint8Array(b.slice(0)) : new Uint8Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); }
  var chan = new MessageChannel(), waiting = [];   // a pause that isn't slowed down in a background tab (timers are)
  chan.port1.onmessage = function () { var f = waiting.shift(); if (f) f(); };
  function breathe() { return new Promise(function (ok) { waiting.push(ok); chan.port2.postMessage(0); }); }

  V.make = async function (p, onProgress, signal) {
    var sig = signal || {}, fail = null, tell = onProgress || function () {}, clean = [], cfg = await config(p.W, p.H);
    if (!cfg) throw new Error('This browser can\'t make videos. Chrome and Edge can, on a computer or an Android phone.');
    if (!p.rows.length) throw new Error('Write a line first.');
    function check() { if (sig.aborted) throw Object.assign(new Error('Stopped.'), { cancelled: true }); if (fail) throw fail; }
    try {
      await ready(); tell(0.01);
      var total = Math.round(p.secs * FPS), mix = (await V.sound(p)).getChannelData(0), samples = Math.round(total / FPS * RATE), fade = Math.round(0.6 * RATE), i;
      check();
      for (i = 0; i < fade; i++) mix[samples - 1 - i] *= i / fade;
      var aud = [], asc = null, ae = new AudioEncoder({ error: function (e) { fail = e; }, output: function (c, meta) {
        if (meta && meta.decoderConfig && meta.decoderConfig.description) asc = bytes(meta.decoderConfig.description);
        var b = new Uint8Array(c.byteLength); c.copyTo(b); aud.push(b);
      } });
      clean.push(function () { if (ae.state !== 'closed') ae.close(); });
      ae.configure(cfg.audio);
      for (var a = 0; a < samples; a += 4800) {
        var z = Math.min(4800, samples - a), buf = new Float32Array(z * 2), part = mix.subarray(a, a + z); buf.set(part, 0); buf.set(part, z);
        var ad = new AudioData({ format: 'f32-planar', sampleRate: RATE, numberOfFrames: z, numberOfChannels: 2, timestamp: Math.round(a / RATE * 1e6), data: buf }); ae.encode(ad); ad.close();
      }
      await ae.flush(); check();
      var canvas = document.createElement('canvas'); canvas.width = p.W; canvas.height = p.H;
      var g = canvas.getContext('2d', { alpha: false }), file = writer({ W: p.W, H: p.H, fps: FPS, audio: aud, asc: asc || new Uint8Array([0x11, 0x90]) }), avcC = null, wake = null;
      var ve = new VideoEncoder({ error: function (e) { fail = e; if (wake) wake(); }, output: function (c, meta) {
        if (meta && meta.decoderConfig && meta.decoderConfig.description) avcC = bytes(meta.decoderConfig.description);
        var b = new Uint8Array(c.byteLength); c.copyTo(b); file.picture(b, c.timestamp, c.type === 'key'); if (wake) wake();
      } });
      clean.push(function () { if (ve.state !== 'closed') ve.close(); });
      ve.configure(cfg.video);
      var t0 = performance.now();
      for (var k = 0; k < total; k++) {
        check();
        V.draw(g, p, k / FPS);
        var f = new VideoFrame(canvas, { timestamp: Math.round(k * 1e6 / FPS), duration: Math.round(1e6 / FPS) });
        ve.encode(f, { keyFrame: k % (FPS * 2) === 0 }); f.close();
        while (ve.encodeQueueSize > 5) { check(); await new Promise(function (ok) { wake = function () { wake = null; ok(); }; }); }
        if (performance.now() - t0 > 60) { tell(0.05 + 0.94 * (k + 1) / total); await breathe(); t0 = performance.now(); }
      }
      await ve.flush(); check();
      if (!avcC) throw new Error('The browser\'s video encoder gave no pictures.');
      tell(1);
      return { blob: file.done(avcC), seconds: total / FPS, width: p.W, height: p.H };
    } finally { clean.forEach(function (f) { try { f(); } catch (e) { /* closing */ } }); }
  };

  /* ---------- the MP4 file: H.264 + AAC, index in front */
  function cat(list) { var n = 0, o = 0; list.forEach(function (x) { n += x.length; }); var r = new Uint8Array(n); list.forEach(function (x) { r.set(x, o); o += x.length; }); return r; }
  function u8() { return new Uint8Array(arguments); }
  function u16() { var a = arguments, r = new Uint8Array(a.length * 2), d = new DataView(r.buffer); for (var i = 0; i < a.length; i++) d.setUint16(i * 2, a[i] & 65535); return r; }
  function u32s(a) { var r = new Uint8Array(a.length * 4), d = new DataView(r.buffer); for (var i = 0; i < a.length; i++) d.setUint32(i * 4, a[i] >>> 0); return r; }
  function u32() { return u32s(Array.prototype.slice.call(arguments)); }
  function u64s(a) { var r = new Uint8Array(a.length * 8), d = new DataView(r.buffer); for (var i = 0; i < a.length; i++) { d.setUint32(i * 8, Math.floor(a[i] / 4294967296)); d.setUint32(i * 8 + 4, a[i] >>> 0); } return r; }
  function str(s) { return new Uint8Array(Array.from(s).map(function (c) { return c.charCodeAt(0); })); }
  function box(type) { var body = cat(Array.prototype.slice.call(arguments, 1)); return cat([u32(body.length + 8), str(type), body]); }
  function full(type, ver, flags) { return box.apply(null, [type, u32((ver << 24) | flags)].concat(Array.prototype.slice.call(arguments, 3))); }
  function runs(list) { var out = []; list.forEach(function (x) { var l = out[out.length - 1]; if (l && l[1] === x) l[0]++; else out.push([1, x]); }); return out; }
  function writer(o) {
    var VT = 90000, step = VT / o.fps, half = Math.round(o.fps / 2), parts = [], hold = [], held = 0, pos = 0, ai = 0, group = [];
    var V = { size: [], off: [], per: [], t: [], key: [] }, A = { size: [], off: [], per: [] };
    function put(tr, list) {
      if (!list.length) return;
      tr.off.push(pos); tr.per.push(list.length);
      list.forEach(function (d) { tr.size.push(d.length); hold.push(d); held += d.length; pos += d.length; });
      if (held > 8e6) { parts.push(new Blob(hold)); hold = []; held = 0; }   // the browser may keep finished parts on the disk
    }
    function turn(end) {
      put(V, group); group = [];
      var upto = end ? o.audio.length : Math.min(o.audio.length, Math.ceil(V.size.length / o.fps * RATE / 1024));
      if (upto > ai) { put(A, o.audio.slice(ai, upto)); ai = upto; }
    }
    return {
      picture: function (d, t, key) { group.push(d); V.t.push(t); V.key.push(key); if (group.length >= half) turn(false); },
      done: function (avcC) {
        turn(true);
        var vN = V.size.length, aN = A.size.length, ms = Math.round(vN / o.fps * 1000), MATRIX = u32(65536, 0, 0, 0, 65536, 0, 0, 0, 0x40000000), big = pos > 4.2e9;
        // some encoders store pictures out of order: then each one says how far its show time is from its place in the file
        var shift = V.t.map(function (t, i) { return Math.round(t * VT / 1e6) - i * step; }), mixed = shift.some(function (x) { return Math.abs(x) > 2; });
        function stsc(tr) { var out = [], prev = 0; tr.per.forEach(function (n, i) { if (n !== prev) { out.push(i + 1, n, 1); prev = n; } }); return full('stsc', 0, 0, u32(out.length / 3), u32s(out)); }
        function table(tr, n, stsd, stts, extra, base) {
          var offs = tr.off.map(function (x) { return x + base; });
          return box.apply(null, ['stbl', stsd, stts].concat(extra, [stsc(tr), full('stsz', 0, 0, u32(0, n), u32s(tr.size)), big ? full('co64', 0, 0, u32(offs.length), u64s(offs)) : full('stco', 0, 0, u32(offs.length), u32s(offs))]));
        }
        var dinf = box('dinf', full('dref', 0, 0, u32(1), full('url ', 0, 1)));
        var avc1 = box('avc1', new Uint8Array(6), u16(1), new Uint8Array(16), u16(o.W, o.H), u32(0x480000, 0x480000, 0), u16(1), new Uint8Array(32), u16(24, 65535), box('avcC', avcC), box('colr', str('nclx'), u16(1, 1, 1), u8(0)));
        function desc(tag, body) { return cat([u8(tag, 0x80, 0x80, 0x80, body.length), body]); }
        var esds = full('esds', 0, 0, desc(3, cat([u16(2), u8(0), desc(4, cat([u8(0x40, 0x15, 0, 0, 0), u32(192000, 160000), desc(5, o.asc)])), desc(6, u8(2))])));
        var mp4a = box('mp4a', new Uint8Array(6), u16(1), new Uint8Array(8), u16(2, 16, 0, 0), u32(RATE * 65536), esds);
        function trak(id, w, h, vol, scale, dur, name, kind, head, stbl) {
          return box('trak', full('tkhd', 0, 3, u32(0, 0, id, 0, ms, 0, 0), u16(0, id === 2 ? 1 : 0, vol, 0), MATRIX, u32(w * 65536, h * 65536)),
            box('edts', full('elst', 0, 0, u32(1, ms, 0, 65536))),
            box('mdia', full('mdhd', 0, 0, u32(0, 0, scale, dur), u16(0x55C4, 0)), full('hdlr', 0, 0, u32(0), str(kind), new Uint8Array(12), str(name + '\0')), box('minf', head, dinf, stbl)));
        }
        function moov(base) {
          var keys = []; V.key.forEach(function (x, i) { if (x) keys.push(i + 1); });
          var extra = [full('stss', 0, 0, u32(keys.length), u32s(keys))];
          if (mixed) { var rr = runs(shift); extra.push(full('ctts', 1, 0, u32(rr.length), u32s([].concat.apply([], rr)))); }
          var list = [full('mvhd', 0, 0, u32(0, 0, 1000, ms, 65536), u16(256, 0), u32(0, 0), MATRIX, new Uint8Array(24), u32(3)),
            trak(1, o.W, o.H, 0, VT, vN * step, 'Video', 'vide', full('vmhd', 0, 1, new Uint8Array(8)), table(V, vN, full('stsd', 0, 0, u32(1), avc1), full('stts', 0, 0, u32(1, vN, step)), extra, base))];
          if (aN) list.push(trak(2, 0, 0, 256, RATE, aN * 1024, 'Sound', 'soun', full('smhd', 0, 0, new Uint8Array(4)), table(A, aN, full('stsd', 0, 0, u32(1), mp4a), full('stts', 0, 0, u32(1, aN, 1024)), [], base)));
          return box.apply(null, ['moov'].concat(list));
        }
        var ftyp = box('ftyp', str('isom'), u32(512), str('isomiso2avc1mp41')), hd = big ? 16 : 8, base = ftyp.length + moov(0).length + hd;
        if (hold.length) parts.push(new Blob(hold));
        return new Blob([ftyp, moov(base), big ? cat([u32(1), str('mdat'), u64s([pos + 16])]) : cat([u32(pos + 8), str('mdat')])].concat(parts), { type: 'video/mp4' });
      }
    };
  }
})();
