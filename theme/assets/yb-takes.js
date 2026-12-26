/* yb-takes.js: record a take over the beat. Everything stays in this browser (IndexedDB "yabanana-takes"): no recording is
   ever sent to Yabanana. The microphone opens when Record is pressed and closes when the take ends.
   The voice is stored on its own, with the place where the beat's first bar starts, so a take can be lined up afterwards
   and mixed with the beat into a WAV file (YB.player.render).

   YB.takes.record({user, song, title, beat, bpm, bpl, lines}, on)  on(event, value): "ready" "count" "live" "done" "error" "level"
   YB.takes.stop(keep) / list(user, song, cb) / play(id, cb) / nudge(id, ms, cb) / remove(id, cb) / mix(id, cb) / voice(id, cb)
   YB.takes.prompt(el, lines, beat, bpl) -> stop(): the words, line by line, while a take runs. Python: Dialogs/Takes. */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {}, P = YB.player, OWNER = 'take';
  var MAX = 300, db = null, live = null, play = null;

  function open() {
    if (db) return Promise.resolve(db);
    return new Promise(function (ok, no) {
      if (!window.indexedDB) return no(new Error('This browser can\'t keep recordings (private window?).'));
      var r = indexedDB.open('yabanana-takes', 1);
      r.onupgradeneeded = function () { r.result.createObjectStore('takes', { keyPath: 'id', autoIncrement: true }); };
      r.onsuccess = function () { db = r.result; ok(db); };
      r.onerror = function () { no(new Error('This browser can\'t keep recordings (private window?).')); };
    });
  }
  function run(mode, fn) {
    return open().then(function (d) {
      return new Promise(function (ok, no) {
        var tx = d.transaction('takes', mode), q = fn(tx.objectStore('takes'));
        tx.oncomplete = function () { ok(q && q.result); };
        tx.onerror = tx.onabort = function () { var e = tx.error || {}; no(new Error(e.name === 'QuotaExceededError' ? 'This device has no room left for the take. Delete an old one and try again.' : 'The take could not be saved on this device.')); };
      });
    });
  }
  function get(id) { return run('readonly', function (s) { return s.get(id); }).then(function (t) { if (!t) throw new Error('That take isn\'t on this device any more.'); return t; }); }
  function change(id, f) { return get(id).then(function (t) { f(t); return run('readwrite', function (s) { return s.put(t); }); }); }
  function info(t) { return { id: t.id, when: new Date(t.when).toISOString(), secs: t.secs, bpm: t.bpm, beat: t.beat, nudge: t.nudge || 0, size: t.blob.size, title: t.title }; }
  function tell(cb, p) { p.then(function (v) { cb(null, v == null ? null : JSON.stringify(v)); }, function (e) { cb(String(e && e.message || e), null); }); }

  function micError(e) {
    if (e && (e.name === 'NotAllowedError' || e.name === 'SecurityError')) return 'The microphone is blocked. Allow it for this site in the browser\'s address bar, then press Record again.';
    if (e && (e.name === 'NotFoundError' || e.name === 'OverconstrainedError')) return 'No microphone found. Plug one in and press Record again.';
    if (e && e.name === 'NotReadableError') return 'Another program is using the microphone. Close it and press Record again.';
    return String(e && e.message || 'Recording didn\'t start.');
  }

  function record(o, on) {
    if (live) return;
    if (!navigator.mediaDevices || !window.MediaRecorder) { on('error', 'This browser can\'t record. Try a recent Chrome, Edge, Firefox or Safari.'); return; }
    stopPlay();
    var me = live = { on: on, keep: true, chunks: [] };
    var A = P.audio();   // inside the click, so the browser lets it sound
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }).then(function (stream) {
      if (live !== me) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
      me.stream = stream;
      var type = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].filter(function (t) { return MediaRecorder.isTypeSupported(t); })[0];
      var rec = me.rec = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 128000 } : {});
      rec.ondataavailable = function (e) { if (e.data && e.data.size) me.chunks.push(e.data); };
      rec.onerror = function () { stop(true); };
      rec.onstart = function () {
        me.t0 = A.ctx.currentTime;
        P.start(o.beat, { bpm: o.bpm, countIn: 1, owner: OWNER });
        me.zero = P.zero - me.t0;
        me.lag = Math.min(0.4, (A.ctx.outputLatency || 0) + (A.ctx.baseLatency || 0) + 0.02);  // you sing to what you hear, and that arrives a little late
        on('count', null);
        me.clock = setInterval(function () { if (A.ctx.currentTime - me.t0 > MAX) stop(true); }, 500);
      };
      rec.onstop = function () {
        var secs = A.ctx.currentTime - me.t0 - me.zero;
        close(me);
        if (!me.keep || secs < 1) { on('done', null); return; }
        var blob = new Blob(me.chunks, { type: rec.mimeType || type || 'audio/webm' });
        run('readwrite', function (s) { return s.add({ user: o.user, song: o.song, title: o.title, beat: o.beat, bpm: P.bpm, blob: blob, zero: me.zero, lag: me.lag, nudge: 0, secs: Math.round(secs * 10) / 10, when: Date.now() }); })
          .then(function (id) { on('done', id); }, function (e) { on('error', String(e.message)); });
      };
      stream.getAudioTracks()[0].onended = function () { stop(true); };   // the microphone was unplugged: keep what there is
      var src = A.ctx.createMediaStreamSource(stream), an = me.an = A.ctx.createAnalyser(), buf = new Float32Array(1024); an.fftSize = 1024; src.connect(an); me.src = src;
      me.meter = setInterval(function () { an.getFloatTimeDomainData(buf); var p = 0; for (var i = 0; i < buf.length; i++) p = Math.max(p, Math.abs(buf[i])); on('level', p); }, 90);
      me.off = P.on(function (ev) {
        if (ev.type === 'state' && !ev.playing && live === me) stop(true);
        if (ev.type === 'step' && !ev.counting && !me.told) { me.told = true; on('live', null); }
      });
      rec.start(1000);
      on('ready', null);
    }).catch(function (e) { if (live === me) close(me); on('error', micError(e)); });
  }
  function close(me) {
    clearInterval(me.clock); clearInterval(me.meter); if (me.off) me.off();
    if (me.src) me.src.disconnect();
    if (me.stream) me.stream.getTracks().forEach(function (t) { t.onended = null; t.stop(); });
    if (live === me) live = null;
    if (P.playing && P.owner === OWNER) P.stop();
  }
  function stop(keep) {
    var me = live; if (!me) return;
    me.keep = keep !== false;
    if (me.rec && me.rec.state !== 'inactive') { try { me.rec.stop(); } catch (e) { close(me); } live = null; if (P.playing && P.owner === OWNER) P.stop(); } else close(me);
  }

  function stopPlay() { if (play) { var p = play; play = null; try { p.src.stop(); } catch (e) {} if (p.off) p.off(); if (P.playing && P.owner === OWNER) P.stop(); p.cb('ended'); } }
  function decoded(t, ctx) { return t.blob.arrayBuffer().then(function (b) { return new Promise(function (ok, no) { ctx.decodeAudioData(b, ok, function () { no(new Error('This take can\'t be read any more.')); }); }); }); }
  /* seconds into the recording where the beat's bar 0 is */
  function mark(t) { return t.zero + t.lag - (t.nudge || 0) / 1000; }
  function begin(id, cb) {
    stopPlay();
    var A = P.audio();
    get(id).then(function (t) { return decoded(t, A.ctx).then(function (buf) {
      stopPlay();
      var src = A.ctx.createBufferSource(), g = A.ctx.createGain(); src.buffer = buf; g.gain.value = 1.25; src.connect(g); g.connect(A.ctx.destination);
      P.start(t.beat, { bpm: t.bpm, owner: OWNER });
      var m = mark(t); src.start(P.zero + Math.max(0, -m), Math.max(0, m));
      play = { src: src, cb: cb, id: id };
      play.off = P.on(function (ev) { if (ev.type === 'state' && !ev.playing) stopPlay(); });
      src.onended = function () { if (play && play.src === src) stopPlay(); };
      cb('playing');
    }); }).catch(function (e) { cb('error:' + e.message); });
  }

  function wav(buf) {
    var d = buf.getChannelData(0), out = new DataView(new ArrayBuffer(44 + d.length * 2)), s = function (o, t) { for (var i = 0; i < t.length; i++) out.setUint8(o + i, t.charCodeAt(i)); };
    s(0, 'RIFF'); out.setUint32(4, 36 + d.length * 2, true); s(8, 'WAVEfmt '); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
    out.setUint32(24, buf.sampleRate, true); out.setUint32(28, buf.sampleRate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); s(36, 'data'); out.setUint32(40, d.length * 2, true);
    for (var i = 0; i < d.length; i++) out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, d[i])) * 32767, true);
    return new Blob([out.buffer], { type: 'audio/wav' });
  }
  function save(blob, name) {
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
  }
  function nameOf(t) { return (String(t.title || 'take').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'take') + '-' + new Date(t.when).toISOString().slice(0, 16).replace(/[T:]/g, '-'); }

  YB.takes = {
    can: function () { return !!(navigator.mediaDevices && window.MediaRecorder && window.indexedDB); },
    record: record, stop: stop, recording: function () { return !!live; },
    list: function (user, song, cb) { tell(cb, run('readonly', function (s) { return s.getAll(); }).then(function (all) { return all.filter(function (t) { return t.user === user && t.song === song; }).reverse().map(info); })); },
    play: begin, stopPlay: stopPlay,
    nudge: function (id, ms, cb) { tell(cb, change(id, function (t) { t.nudge = Math.max(-300, Math.min(300, ms)); })); },
    remove: function (id, cb) { if (play && play.id === id) stopPlay(); tell(cb, run('readwrite', function (s) { return s.delete(id); })); },
    voice: function (id, cb) { tell(cb, get(id).then(function (t) { save(t.blob, nameOf(t) + '-voice.' + (/mp4/.test(t.blob.type) ? 'm4a' : /ogg/.test(t.blob.type) ? 'ogg' : 'webm')); })); },
    mix: function (id, cb) {
      stopPlay();
      var A = P.audio();
      tell(cb, get(id).then(function (t) { return decoded(t, A.ctx).then(function (buf) {
        var m = mark(t), secs = Math.max(1, buf.duration - Math.max(0, m)) + 0.6;
        return P.render({ key: t.beat, bpm: t.bpm, secs: secs }, function (ctx, out) {
          var src = ctx.createBufferSource(), g = ctx.createGain(); src.buffer = buf; g.gain.value = 1.25; src.connect(g); g.connect(out); src.start(0.005 + Math.max(0, -m), Math.max(0, m));
        }).then(function (mixed) { var w = wav(mixed); save(w, nameOf(t) + '.wav'); return { size: w.size, secs: mixed.duration }; });
      }); }));
    },
    /* The words while a take runs: this line, the next one, and a count-in. */
    prompt: function (el, lines, beatKey, bpl) {
      var b = YB.beat(beatKey), cur = -2;
      function draw(i, count) {
        el.innerHTML = count ? '<span class="tk-count">' + count + '</span><span class="tk-next">' + UI.esc(lines[0] || '') + '</span>'
          : '<span class="tk-now">' + UI.esc(lines[i] || (i >= lines.length ? 'That was the last line. Keep going or stop.' : '')) + '</span><span class="tk-next">' + UI.esc(lines[i + 1] || '') + '</span>';
      }
      draw(0);
      return P.on(function (ev) {
        if (P.owner !== OWNER && ev.type === 'step') return;
        if (ev.type === 'state') { if (!ev.playing) { cur = -2; draw(0); } return; }
        if (ev.counting) { draw(0, Math.floor(ev.step / b.per) + 1); return; }
        var i = Math.floor((ev.bar * b.steps + ev.step) / (b.steps * (bpl || 1)));
        if (i !== cur) { cur = i; draw(i); }
      });
    }
  };
  window.addEventListener('hashchange', function () { stop(true); stopPlay(); });
})();
