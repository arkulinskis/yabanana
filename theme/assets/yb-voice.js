/* yb-voice.js: say it, don't type it. Freestyle and get the lines as text to edit. Two ways, and the writer chooses:
     'device'   the microphone is recorded, then Whisper (an open speech model) writes it down inside this browser. The model comes
                once from Hugging Face (about 80 MB) with transformers.js from jsDelivr; the sound never leaves the computer.
     'browser'  the browser's own speech recognition: quick, no download, but Chrome, Edge and Safari may send the sound to Google,
                Microsoft or Apple. Only after the writer said yes to that (Dialogs/SayIt).
   Nothing goes to Yabanana, and nothing is kept: only the lines the writer puts in the song.
     YB.voice.can() -> {device, browser}
     YB.voice.start({way, lang, beat, bpm, bpl, target}, on)   on(event, value): count live level time words busy lines error
     YB.voice.stop() / cancel()
     YB.voice.lines(words, {bar, bpl, target, onBeat}) -> [text]   words = [[start, end, word]] (seconds from bar 0) or plain text */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {}, P = YB.player, V = YB.voice = {}, OWNER = 'say', MAX = 90;
  V.MAX = MAX;
  V.MODEL = 'onnx-community/whisper-base_timestamped';
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  V.can = function () { return { device: !!(navigator.mediaDevices && window.MediaRecorder && window.Worker && window.WebAssembly), browser: !!SR }; };

  var WORKER = [
    "import { pipeline, env } from 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.0.2';",
    'env.allowLocalModels = false; let asr = null;',
    'self.onmessage = async (e) => { const { id, audio, model, language } = e.data; try {',
    "  if (!asr) asr = await pipeline('automatic-speech-recognition', model, { dtype: 'q8', progress_callback: (p) => self.postMessage({ id, type: 'load', p }) });",
    "  self.postMessage({ id, type: 'run' });",
    '  const o = { language, task: "transcribe", chunk_length_s: 30, stride_length_s: 5 }; let out, word = true;',
    "  try { out = await asr(audio, { ...o, return_timestamps: 'word' }); } catch (err) { word = false; out = await asr(audio, { ...o, return_timestamps: true }); }",
    "  self.postMessage({ id, type: 'done', word, chunks: out.chunks || [], text: out.text || '' });",
    "} catch (err) { self.postMessage({ id, type: 'error', error: String(err && err.message || err) }); } };"].join('\n');
  var worker = null, jobs = {}, seq = 0;
  function whisper(audio, lang, on) {
    if (V._asr) return V._asr(audio, lang);   // tests
    return new Promise(function (ok, no) {
      if (!worker) {
        worker = new Worker(URL.createObjectURL(new Blob([WORKER], { type: 'text/javascript' })), { type: 'module' });
        worker.onmessage = function (e) { var j = jobs[e.data.id]; if (j) j(e.data); };
        worker.onerror = function () { Object.keys(jobs).forEach(function (k) { jobs[k]({ type: 'error', error: 'The speech model couldn\'t load. Are you online?' }); }); worker = null; };
      }
      var id = ++seq, size = {}, told = '';
      jobs[id] = function (m) {
        if (m.type === 'load') {
          if (m.p && m.p.status === 'progress' && m.p.total) { size[m.p.file] = [m.p.loaded, m.p.total]; var a = 0, b = 0; Object.keys(size).forEach(function (k) { a += size[k][0]; b += size[k][1]; }); var say = 'Getting the speech model, only this first time: ' + Math.round(a / 1e6) + (b > 5e6 ? ' of ' + Math.round(b / 1e6) : '') + ' MB'; if (say !== told) on('busy', told = say); }
        } else if (m.type === 'run') on('busy', 'Writing down what you said…');
        else { delete jobs[id]; if (m.type === 'done') ok(m); else no(new Error('Writing it down didn\'t work here: ' + m.error)); }
      };
      worker.postMessage({ id: id, audio: audio, model: V.MODEL, language: lang === 'fr' ? 'french' : 'english' }, [audio.buffer]);
    });
  }

  /* -------------------------------------------------- words -> lines */
  function tidy(line) {
    var s = line.replace(/\s+/g, ' ').replace(/\s+([,.!])/g, '$1').replace(/^[\s,.;:!?-]+/, '').replace(/[\s,.;:]+$/, '');
    return s.charAt(0).toLocaleUpperCase() + s.slice(1);
  }
  V.lines = function (words, o) {
    o = o || {};
    if (typeof words === 'string') words = words.trim().split(/\s+/).filter(Boolean).map(function (w) { return [null, null, w]; });
    var most = (o.target && o.target[1]) || 14, dur = (o.bar || 0) * (o.bpl || 1), out = [], cur = [], n = 0, slot = null, last = null;
    function end() { if (cur.length) out.push(tidy(cur.join(' '))); cur = []; n = 0; }
    words.forEach(function (w) {
      var syl = Math.max(1, YB.words.beats(w[2]).reduce(function (a, x) { return a + x.n; }, 0)), timed = w[0] != null;
      if (o.onBeat && timed && dur) {   // a line is as long as the beat says; a word just before the bar line belongs to the next line
        var s = Math.floor((w[0] + Math.min(0.22, dur * 0.1)) / dur);
        if (slot !== null && s > slot) end();
        slot = slot === null ? s : Math.max(slot, s);
      } else if (cur.length && ((timed && last != null && w[0] - last > 0.65) || n + syl > most || (/[.!?]$/.test(cur[cur.length - 1]) && n >= 4))) end();
      cur.push(w[2]); n += syl; last = w[1];
    });
    end();
    return out.filter(function (l) { return /[\p{L}\p{N}]/u.test(l); });
  };

  /* -------------------------------------------------- listening */
  var live = null;
  function finish(me) {
    clearInterval(me.meter); clearInterval(me.clock);
    if (me.off) me.off(); if (me.src) me.src.disconnect();
    if (me.stream) me.stream.getTracks().forEach(function (t) { t.onended = null; t.stop(); });
    if (P.playing && P.owner === OWNER) P.stop();
    if (live === me) live = null;
  }
  function micSays(e) {
    var n = e && (e.name || e.error);
    if (n === 'NotAllowedError' || n === 'not-allowed' || n === 'service-not-allowed') return 'The microphone is blocked. Allow it for this site in the browser\'s address bar, then try again.';
    if (n === 'NotFoundError' || n === 'audio-capture') return 'No microphone found. Plug one in and try again.';
    if (n === 'network') return 'The browser couldn\'t reach its speech service. Try the way that works on this device.';
    return String(e && e.message || 'Listening didn\'t start.');
  }
  function beatOn(me, o) { if (o.beat) P.start(o.beat, { bpm: o.bpm, countIn: 1, owner: OWNER }); }

  V.start = function (o, on) {
    if (live) return;
    var b = YB.beat(o.beat || 'boombap'), bar = b.steps * P.stepDur(b, o.bpm), cut = { bar: bar, bpl: o.bpl, target: o.target, onBeat: !!o.beat };
    var me = live = { on: on, keep: true };
    if (o.way === 'browser') return browser(me, o, cut, on);
    var A = P.audio(), chunks = [];
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: !!o.beat, noiseSuppression: true, autoGainControl: true } }).then(function (stream) {
      if (live !== me) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
      me.stream = stream;
      var rec = me.rec = new MediaRecorder(stream), t0 = 0, zero = 0;
      rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
      rec.onstart = function () {
        t0 = A.ctx.currentTime; beatOn(me, o); zero = o.beat ? P.zero - t0 : 0; on(o.beat ? 'count' : 'live', null);
        me.clock = setInterval(function () { var s = A.ctx.currentTime - t0 - zero; on('time', Math.max(0, s)); if (s > MAX) V.stop(); }, 250);
      };
      rec.onstop = function () {
        finish(me);
        if (!me.keep) { on('lines', null); return; }
        on('busy', 'Reading the sound…');
        new Blob(chunks, { type: rec.mimeType }).arrayBuffer().then(function (x) { return new OfflineAudioContext(1, 16000, 16000).decodeAudioData(x); }).then(function (buf) {
          var d = buf.getChannelData(0).slice(), top = 0, i, e = 0; for (i = 0; i < d.length; i++) { top = Math.max(top, Math.abs(d[i])); e += d[i] * d[i]; }
          if (top < 0.01 || Math.sqrt(e / d.length) < 0.0008) throw new Error('We couldn\'t hear anything. Check the microphone and try again.');   // silence makes the model invent words
          if (top < 0.5) for (i = 0; i < d.length; i++) d[i] *= 0.5 / top;
          return whisper(d, o.lang, on);
        }).then(function (m) {
          var words = [];
          (m.chunks || []).forEach(function (c) {
            var t = c.timestamp || [], s = t[0] || 0, e = t[1] == null ? s + 0.4 : t[1], ws = String(c.text || '').trim().split(/\s+/).filter(function (w) { return w && !/^[\[(].*[\])]$/.test(w); }), k = (e - s) / (ws.length || 1);
            ws.forEach(function (w, i) { words.push([s + i * k - zero - (o.beat ? 0.05 : 0), s + (i + 1) * k - zero, w]); });
          });
          on('lines', JSON.stringify(V.lines(words, cut)));
        }).catch(function (e) { on('error', String(e && e.message || e)); });
      };
      stream.getAudioTracks()[0].onended = function () { V.stop(); };
      var src = me.src = A.ctx.createMediaStreamSource(stream), an = A.ctx.createAnalyser(), buf = new Float32Array(1024); an.fftSize = 1024; src.connect(an);
      me.meter = setInterval(function () { an.getFloatTimeDomainData(buf); var p = 0; for (var i = 0; i < buf.length; i++) p = Math.max(p, Math.abs(buf[i])); on('level', p); }, 90);
      me.off = P.on(function (ev) { if (ev.type === 'step' && P.owner === OWNER && !ev.counting && !me.told) { me.told = true; on('live', null); } if (ev.type === 'state' && !ev.playing && live === me && o.beat) V.stop(); });
      rec.start(1000);
    }).catch(function (e) { finish(me); on('error', micSays(e)); });
  };

  function browser(me, o, cut, on) {
    var r = me.sr = new SR(), done = '', stopped = false, t0 = Date.now();
    r.lang = o.lang === 'fr' ? 'fr-CA' : 'en-US'; r.continuous = true; r.interimResults = true;
    r.onstart = function () { if (!me.told) { me.told = true; on('live', null); if (o.beat) P.start(o.beat, { bpm: o.bpm, owner: OWNER }); } };
    r.onresult = function (e) { var now = ''; for (var i = e.resultIndex; i < e.results.length; i++) { var t = e.results[i][0].transcript.trim(); if (e.results[i].isFinal) done += (done ? '\n' : '') + t; else now += ' ' + t; } on('words', (done.replace(/\n/g, ' ') + now).trim().slice(-160)); };
    r.onerror = function (e) { if (e.error === 'no-speech' || e.error === 'aborted') return; stopped = true; finish(me); on('error', micSays(e)); };
    r.onend = function () {
      if (stopped) return;
      if (!me.end && live === me && Date.now() - t0 < MAX * 1000) { try { r.start(); return; } catch (e) { /* it ends here */ } }   // it stops by itself after a silence
      stopped = true; finish(me);
      if (!me.keep) { on('lines', null); return; }
      var out = []; done.split('\n').forEach(function (s) { out = out.concat(V.lines(s, cut)); });
      if (out.length) on('lines', JSON.stringify(out)); else on('error', 'Nothing was understood. Try again, a little closer to the microphone.');
    };
    me.clock = setInterval(function () { on('time', (Date.now() - t0) / 1000); if (Date.now() - t0 > MAX * 1000) V.stop(); }, 250);
    try { r.start(); } catch (e) { finish(me); on('error', micSays(e)); }
  }
  V.stop = function (keep) {
    var me = live; if (!me) return;
    me.keep = keep !== false; me.end = true;
    if (me.sr) { try { me.sr.stop(); } catch (e) { finish(me); } }
    else if (me.rec && me.rec.state !== 'inactive') me.rec.stop();
    else { finish(me); me.on('lines', null); }
  };
  V.cancel = function () { V.stop(false); };
  window.addEventListener('hashchange', V.cancel);
})();
