/* yb-takes.js: record a take over the beat. Everything stays in this browser (IndexedDB "yabanana-takes"): no recording is
   ever sent to Yabanana. The microphone opens when Record is pressed and closes when the take ends.
   The voice is stored on its own, with the place where the beat's first bar starts, so a take can be lined up afterwards
   and mixed with the beat into a WAV file (YB.player.render).

   YB.takes.record({user, song, title, beat, bpm, bpl, lines}, on)  on(event, value): "ready" "count" "live" "done" "error" "level"
   YB.takes.stop(keep) / list(user, song, cb) / play(id, cb) / nudge(id, ms, cb) / remove(id, cb) / mix(id, cb) / voice(id, cb)
   YB.takes.prompt(el, lines, beat, bpl) -> stop(): the words, line by line, while a take runs. Python: Dialogs/Takes.

   Punch in: YB.takes.punch({id, bar}, on) plays the take from the bar before (or counts in), records ONE bar and puts it in the
   take. The joins are laid in the quietest spot near the bar lines and faded over 12 ms, so nothing clicks. The result is a new
   take (parent = the old one, which stays); removing the new one is the undo.
   Slow practice: play(id, cb, speed) with speed 0.5 to 1 plays the beat slower (it is made live) and stretches the voice
   (overlapping pieces of 40 ms, moved to where they fit best), so neither changes pitch. */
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
  function info(t) { return { id: t.id, when: new Date(t.when).toISOString(), secs: t.secs, bpm: t.bpm, beat: t.beat, nudge: t.nudge || 0, size: t.blob.size, title: t.title, bpl: t.bpl || 0, lines: t.lines || [], parent: t.parent || null, bar: t.punched == null ? null : t.punched }; }
  function tell(cb, p) { p.then(function (v) { cb(null, v == null ? null : JSON.stringify(v)); }, function (e) { cb(String(e && e.message || e), null); }); }

  function micError(e) {
    if (e && (e.name === 'NotAllowedError' || e.name === 'SecurityError')) return 'The microphone is blocked. Allow it for this site in the browser\'s address bar, then press Record again.';
    if (e && (e.name === 'NotFoundError' || e.name === 'OverconstrainedError')) return 'No microphone found. Plug one in and press Record again.';
    if (e && e.name === 'NotReadableError') return 'Another program is using the microphone. Close it and press Record again.';
    return String(e && e.message || 'Recording didn\'t start.');
  }

  /* The microphone, recording from now on: begin(me, A) runs when it does, end(me, blob, type) when it stopped. */
  function capture(on, begin, end) {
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
        begin(me, A);
        me.zero = P.zero - me.t0;
        me.lag = Math.min(0.4, (A.ctx.outputLatency || 0) + (A.ctx.baseLatency || 0) + 0.02);  // you sing to what you hear, and that arrives a little late
        me.clock = setInterval(function () { if (A.ctx.currentTime - me.t0 > MAX) stop(true); }, 500);
      };
      rec.onstop = function () {
        var secs = A.ctx.currentTime - me.t0 - me.zero;
        close(me);
        if (!me.keep || secs < (me.least || 1)) { on('done', null); return; }
        end(me, new Blob(me.chunks, { type: rec.mimeType || type || 'audio/webm' }), secs);
      };
      stream.getAudioTracks()[0].onended = function () { stop(true); };   // the microphone was unplugged: keep what there is
      var src = A.ctx.createMediaStreamSource(stream), an = me.an = A.ctx.createAnalyser(), buf = new Float32Array(1024); an.fftSize = 1024; src.connect(an); me.src = src;
      me.meter = setInterval(function () { an.getFloatTimeDomainData(buf); var p = 0; for (var i = 0; i < buf.length; i++) p = Math.max(p, Math.abs(buf[i])); on('level', p); }, 90);
      me.off = P.on(function (ev) {
        if (ev.type === 'state' && !ev.playing && live === me) stop(true);
        if (ev.type === 'step' && !ev.counting && ev.bar >= (me.from || 0) && !me.told) { me.told = true; on('live', null); }
      });
      rec.start(1000);
      on('ready', null);
    }).catch(function (e) { if (live === me) close(me); on('error', micError(e)); });
  }
  function add(take, on) { return run('readwrite', function (s) { return s.add(take); }).then(function (id) { on('done', id); }, function (e) { on('error', String(e.message)); }); }
  function record(o, on) {
    capture(on, function () { P.start(o.beat, { bpm: o.bpm, countIn: 1, owner: OWNER }); on('count', null); }, function (me, blob, secs) {
      add({ user: o.user, song: o.song, title: o.title, beat: o.beat, bpm: P.bpm, bpl: o.bpl || 1, lines: o.lines || [], blob: blob, zero: me.zero, lag: me.lag, nudge: 0, secs: Math.round(secs * 10) / 10, when: Date.now() }, on);
    });
  }

  /* ---- punch in one bar */
  function barSecs(t) { var b = YB.beat(t.beat); return b.steps * P.stepDur(b, t.bpm); }
  /* where to join near sample `at`: the middle of the quietest 12 ms in both recordings, from 110 ms before to 60 ms after */
  function quiet(old, neu, at, shift, sr) {
    var w = Math.round(sr * 0.012), best = at, low = Infinity, i, k;
    for (i = at - Math.round(sr * 0.11); i <= at + Math.round(sr * 0.06); i += Math.round(sr * 0.003)) {
      if (i < w) continue;
      var e = 1e-9 * Math.abs(i - at) / sr;
      for (k = -w; k < w; k += 3) { var a = old[i + k] || 0, b = neu[i + k - shift] || 0; e += a * a + b * b; }
      if (e < low) { low = e; best = i; }
    }
    return best;
  }
  /* old with old[a..b] replaced by neu (neu's sample 0 sits at old's sample `shift`); equal-power fades of 12 ms around both joins */
  function splice(old, neu, a, b, shift, sr) {
    a = quiet(old, neu, a, shift, sr); b = Math.max(a + Math.round(sr * 0.1), quiet(old, neu, b, shift, sr));
    var n = Math.max(old.length, Math.min(b + sr, neu.length + shift)), out = new Float32Array(n), h = Math.round(sr * 0.006);
    for (var i = 0; i < n; i++) {
      var k = i < a - h || i >= b + h ? 0 : i < a + h ? (i - a + h) / (2 * h) : i >= b - h ? (b + h - i) / (2 * h) : 1, o = i < old.length ? old[i] : 0;
      out[i] = k <= 0 ? o : k >= 1 ? neu[i - shift] || 0 : o * Math.cos(k * Math.PI / 2) + (neu[i - shift] || 0) * Math.sin(k * Math.PI / 2);
    }
    return { data: out, a: a, b: b };
  }
  function punch(o, on) {
    if (live) return;
    stopPlay();
    var A = P.audio();
    get(o.id).then(function (t) { return decoded(t, A.ctx).then(function (buf) {
      var bar = barSecs(t), k = o.bar, m0 = mark(t), s0 = k * bar, s1 = s0 + bar;
      capture(on, function (me) {
        me.from = k; me.least = s1 - 0.05;   // stopped before the bar was over: nothing changes
        P.start(t.beat, k ? { bpm: t.bpm, from: k - 1, owner: OWNER } : { bpm: t.bpm, countIn: 1, owner: OWNER });
        on(k ? 'before' : 'count', null);
        if (k) {   // the bar before, from the old take, so you come in as you would
          var src = A.ctx.createBufferSource(); src.buffer = buf; var g = A.ctx.createGain(), t0 = P.zero + s0; g.gain.value = 1.1; src.connect(g); g.connect(A.ctx.destination);
          var from = m0 + s0 - bar; g.gain.setValueAtTime(1.1, t0 - 0.05); g.gain.linearRampToValueAtTime(0, t0 - 0.005);
          src.start(P.zero + s0 - bar + Math.max(0, -from), Math.max(0, from)); src.stop(t0);
        }
        me.ends = setTimeout(function () { stop(true); }, (P.zero + s1 + 0.35 - A.ctx.currentTime) * 1000);   // a little more than the bar: what you sing arrives late, and the join looks around the bar line
      }, function (me, blob) {
        decoded({ blob: blob }, A.ctx).then(function (neu) {
          var sr = buf.sampleRate, old = mono(buf), m1 = me.zero + me.lag, lead = Math.max(0, Math.round(-m0 * sr));
          if (lead) { var o2 = new Float32Array(old.length + lead); o2.set(old, lead); old = o2; }
          var z = Math.round(m0 * sr) + lead, r = splice(old, mono(neu), z + Math.round(s0 * sr), z + Math.round(s1 * sr), z - Math.round(m1 * sr), sr);
          add({ user: t.user, song: t.song, title: t.title, beat: t.beat, bpm: t.bpm, bpl: t.bpl || 1, lines: t.lines || [], blob: wavOf(r.data, sr), zero: z / sr, lag: 0, nudge: 0,
            secs: Math.round((r.data.length - z) / sr * 10) / 10, when: Date.now(), parent: t.id, punched: k }, on);
        }).catch(function (e) { on('error', String(e.message)); });
      });
    }); }).catch(function (e) { on('error', String(e.message || e)); });
  }

  /* ---- slower at the same pitch: overlapping pieces, each moved a little to where it fits the last one best */
  function stretch(x, speed, sr) {
    var N = 2 * Math.round(sr * 0.02), hop = N / 2, seek = Math.round(sr * 0.01), n = Math.round(x.length / speed), out = new Float32Array(n + N), win = new Float32Array(N), prev = 0, first = true, i;
    for (i = 0; i < N; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / N);
    function fit(p, like, st) { var sum = 0, en = 1e-6; for (var j = 0; j < hop; j += st) { var y = x[p + j] || 0; sum += y * (x[like + j] || 0); en += y * y; } return sum / Math.sqrt(en); }
    for (var o = 0; o < n; o += hop, first = false) {
      var ideal = Math.round(o * speed), best = ideal, top = -Infinity, d, s;
      if (!first) {
        var like = prev + hop, mid = ideal;
        for (d = -seek; d <= seek; d += 6) if (ideal + d >= 0 && (s = fit(ideal + d, like, 8)) > top) { top = s; mid = ideal + d; }
        for (top = -Infinity, d = -5; d <= 5; d++) if (mid + d >= 0 && (s = fit(mid + d, like, 2)) > top) { top = s; best = mid + d; }
      }
      for (i = 0; i < N; i++) out[o + i] += (x[best + i] || 0) * (first && i < hop ? 1 : win[i]);
      prev = best;
    }
    return out.subarray(0, n);
  }
  function mono(buf) {
    if (buf.numberOfChannels < 2) return buf.getChannelData(0);
    var a = buf.getChannelData(0), b = buf.getChannelData(1), o = new Float32Array(a.length); for (var i = 0; i < a.length; i++) o[i] = (a[i] + b[i]) / 2; return o;
  }

  function close(me) {
    clearTimeout(me.ends); clearInterval(me.clock); clearInterval(me.meter); if (me.off) me.off();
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
  function begin(id, cb, speed) {
    stopPlay();
    speed = speed && speed < 1 ? Math.max(0.5, speed) : 1;
    var A = P.audio();
    get(id).then(function (t) { return decoded(t, A.ctx).then(function (buf) {
      stopPlay();
      if (speed < 1) { var slow = stretch(mono(buf), speed, buf.sampleRate), sb = A.ctx.createBuffer(1, slow.length, buf.sampleRate); sb.copyToChannel(slow, 0); buf = sb; }
      var src = A.ctx.createBufferSource(), g = A.ctx.createGain(); src.buffer = buf; g.gain.value = 1.25; src.connect(g); g.connect(A.ctx.destination);
      P.start(t.beat, { bpm: t.bpm * speed, owner: OWNER });
      var m = mark(t) / speed; src.start(P.zero + Math.max(0, -m), Math.max(0, m));
      play = { src: src, cb: cb, id: id };
      play.off = P.on(function (ev) { if (ev.type === 'state' && !ev.playing) stopPlay(); });
      src.onended = function () { if (play && play.src === src) stopPlay(); };
      cb('playing');
    }); }).catch(function (e) { cb('error:' + e.message); });
  }

  function wav(buf) { return wavOf(buf.getChannelData(0), buf.sampleRate); }
  function wavOf(d, rate) {
    var out = new DataView(new ArrayBuffer(44 + d.length * 2)), s = function (o, t) { for (var i = 0; i < t.length; i++) out.setUint8(o + i, t.charCodeAt(i)); };
    s(0, 'RIFF'); out.setUint32(4, 36 + d.length * 2, true); s(8, 'WAVEfmt '); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
    out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); s(36, 'data'); out.setUint32(40, d.length * 2, true);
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
    record: record, punch: punch, stop: stop, wav: wavOf, save: save, _splice: splice, _stretch: stretch,
    /* A take's voice for the lyric video: {data, rate, mark: seconds into it where bar 0 is} */
    sound: function (id) { var A = P.audio(); return get(id).then(function (t) { return decoded(t, A.ctx).then(function (buf) { return { data: mono(buf), rate: buf.sampleRate, mark: mark(t), beat: t.beat, bpm: t.bpm }; }); }); },
    /* The bars of a take with the words that belong to them, for "Redo one bar": [{bar, text}] */
    bars: function (o) {
      var bpl = o.bpl || 1, n = Math.max(1, Math.ceil((o.secs - 0.3) / barSecs(o))), out = [], lines = o.lines || [];
      for (var k = 0; k < n && k < 200; k++) {
        var text = '';
        if (bpl < 1) text = [lines[2 * k], lines[2 * k + 1]].filter(Boolean).join(' / ');
        else if (bpl > 1) { var l = lines[Math.floor(k / 2)]; if (l) { var w = YB.words.beats(l), tot = w.reduce(function (a, x) { return a + x.n; }, 0) || 1, acc = 0; text = w.filter(function (x) { var half = acc / tot >= 0.5 ? 1 : 0; acc += x.n; return half === k % 2; }).map(function (x) { return x.t; }).join(' '); } }
        else text = lines[k] || '';
        out.push({ bar: k, text: text });
      }
      return out;
    }, recording: function () { return !!live; },
    list: function (user, song, cb) { tell(cb, run('readonly', function (s) { return s.getAll(); }).then(function (all) { return all.filter(function (t) { return t.user === user && t.song === song; }).reverse().map(info); })); },
    play: begin, stopPlay: stopPlay,
    nudge: function (id, ms, cb) { tell(cb, change(id, function (t) { t.nudge = Math.max(-300, Math.min(300, ms)); })); },
    remove: function (id, cb) { if (play && play.id === id) stopPlay(); tell(cb, run('readwrite', function (s) { return s.delete(id); })); },
    voice: function (id, cb) { tell(cb, get(id).then(function (t) { save(t.blob, nameOf(t) + '-voice.' + (/wav/.test(t.blob.type) ? 'wav' : /mp4/.test(t.blob.type) ? 'm4a' : /ogg/.test(t.blob.type) ? 'ogg' : 'webm')); })); },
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
