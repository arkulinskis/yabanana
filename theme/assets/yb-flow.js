/* yb-flow.js: the Flow map. For every line: its syllables bar by bar, the time they need at a pace you choose, the time the
   beat gives, and where there is room to breathe. English and French (YB.words / yb-fr.js count the syllables).
     YB.flow.map(lines, {beat, bpm, bpl, pace}) -> {bar, rows: [...], tight, guesses, long}
     YB.flow.html(map) / YB.flow.mount(el, {onFrench}) -> {set({lines, beat, bpm, bpl})}
   It is arithmetic, not listening: pace = syllables a second you say comfortably (yours to set), a breath = BREATH seconds. */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {}, esc = UI.esc, F = YB.flow = {};
  var BREATH = 0.35, RUN = 8, PACES = [[4, 'Slow'], [5.5, 'Talking'], [7, 'Fast'], [9, 'Chopper']];
  F.BREATH = BREATH; F.RUN = RUN;
  F.pace = function () { var p = UI.store.get('flowPace', 5.5); return PACES.some(function (x) { return x[0] === p; }) ? p : 5.5; };

  F.map = function (lines, o) {
    var b = YB.beat(o.beat), bpl = o.bpl || 1, bar = b.steps * YB.player.stepDur(b, o.bpm), pace = o.pace || F.pace();
    var out = { bar: bar, bpl: bpl, pace: pace, rows: [], tight: 0, guesses: [], long: 0 }, run = 0, n = 0;
    lines.forEach(function (text) {
      text = String(text || '').trim(); if (!text) return;
      var words = YB.words.beats(text), syl = words.reduce(function (a, w) { return a + w.n; }, 0), have = bpl * bar, need = syl / pace, spare = have - need;
      var parts = Math.max(1, bpl), per = [], acc = 0, k;
      for (k = 0; k < parts; k++) per.push(0);
      words.forEach(function (w) { w.at = syl ? acc / syl : 0; w.bar = Math.min(parts - 1, Math.floor(w.at * parts + 1e-6)); per[w.bar] += w.n; acc += w.n; w.breath = false; if (w.guess) out.guesses.push(w.t.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, '')); });
      var row = { n: ++n, text: text, words: words, syl: syl, per: per, bars: (out.rows.length * bpl) + 1, have: have, need: need, spare: spare, over: Math.max(0, Math.ceil((need - have) * pace - 0.01)), end: spare >= BREATH, inner: false };
      // a comma in the middle takes a breath too when there is time for two
      if (spare >= 2 * BREATH && words.length > 3) {
        var best = null;
        words.forEach(function (w, i) { if (i < words.length - 1 && i > 0 && /[,.;:!?\u2026\u2013)]$/.test(w.t) && (best === null || Math.abs(w.at - 0.5) < Math.abs(words[best].at - 0.5))) best = i; });
        if (best !== null) { words[best].breath = true; row.inner = true; }
      }
      run += need; row.run = run; row.long = run > RUN && !row.inner;
      if (row.long) out.long++;
      if (row.end) run = 0; else if (row.inner) run = need / 2;
      if (!row.end) out.tight++;
      out.rows.push(row);
    });
    return out;
  };

  function sec(x) { return x.toFixed(1) + ' s'; }
  F.html = function (m) {
    if (!m.rows.length) return '<p class="hint">Write a line and its flow shows here.</p>';
    var g = m.guesses.filter(function (w, i, a) { return w && a.indexOf(w) === i; });
    var sum = m.rows.length === m.tight ? 'No line leaves room to breathe at this pace.' : !m.tight ? 'Every line leaves room to breathe.' : UI.plural(m.tight, 'line') + ' without room to breathe.';
    return '<p class="yf-sum">One bar lasts ' + sec(m.bar) + '. ' + sum + (m.long ? ' <b>' + UI.plural(m.long, 'place') + ' where you would run out of air.</b>' : '') + '</p>' +
      '<ol class="yf-rows">' + m.rows.map(function (r) {
        var last = -1, cls = r.over ? 'over' : r.end ? 'ok' : 'tight';
        return '<li class="yf-row ' + cls + '"><div class="yf-line">' + r.words.map(function (w) {
          var h = (w.bar !== last && last >= 0 ? '<i class="yf-bar" title="next bar"></i>' : ''); last = w.bar;
          return h + '<span class="yf-w' + (w.guess ? ' guess' : '') + '"' + (w.guess ? ' title="Not in the dictionary: this count is a guess"' : '') + '>' + esc(w.t) + '<sub>' + (w.guess ? '~' : '') + w.n + '</sub></span>' + (w.breath ? '<b class="yf-air">breathe</b>' : '');
        }).join(' ') + (r.end ? ' <b class="yf-air">breathe</b>' : '') + '</div>' +
          '<div class="yf-meter" aria-hidden="true"><i style="width:' + Math.min(100, r.need / r.have * 100).toFixed(1) + '%"></i></div>' +
          '<p class="yf-say">' + (m.bpl < 1 ? 'Bar ' + Math.floor(r.bars) + (r.bars % 1 ? ', second half: ' : ', first half: ') + UI.plural(r.syl, 'syllable') : r.per.map(function (n, i) { return 'Bar ' + (r.bars + i) + ': ' + n; }).join(' · ') + (r.per.length === 1 ? ' syllable' + (r.syl === 1 ? '' : 's') : ' syllables')) +
          '. ' + (r.over ? '<b>' + r.over + ' too many at this pace</b> (needs ' + sec(r.need) + ', has ' + sec(r.have) + ')' : r.end ? sec(r.spare) + ' free' : 'only ' + sec(Math.max(0, r.spare)) + ' free, too short for a breath') + (r.long ? '. <b>' + sec(r.run) + ' in one breath by here</b>' : '') + '.</p></li>';
      }).join('') + '</ol>' +
      (g.length ? '<p class="hint">Counted by a spelling rule, so check them yourself: ' + g.slice(0, 12).map(function (w) { return '<b>' + esc(w) + '</b>'; }).join(', ') + (g.length > 12 ? ' and ' + (g.length - 12) + ' more' : '') + '.</p>' : '') +
      '<p class="hint">An estimate: syllables shared out evenly over the bar, a breath counted as ' + BREATH + ' s. Your own delivery decides.</p>';
  };

  F.mount = function (el, opts) {
    opts = opts || {};
    var d = null;
    function draw() {
      if (!d) return;
      var fr = YB.words.lang === 'fr', pace = F.pace(), mode = YB.fr ? YB.fr.mode : 'sung';
      el.innerHTML = '<div class="yf-ctl"><span class="lbl" id="yf-pace">Your pace</span><div class="ui-seg" role="group" aria-labelledby="yf-pace">' + PACES.map(function (p) {
        return '<button type="button" data-pace="' + p[0] + '" class="' + (p[0] === pace ? 'on' : '') + '" title="' + p[0] + ' syllables a second">' + p[1] + '</button>'; }).join('') + '</div>' +
        (fr ? '<span class="lbl" id="yf-e">Silent e</span><div class="ui-seg" role="group" aria-labelledby="yf-e"><button type="button" data-e="sung" class="' + (mode === 'sung' ? 'on' : '') + '">As spoken</button><button type="button" data-e="verse" class="' + (mode === 'verse' ? 'on' : '') + '">As in verse</button></div>' : '') + '</div>' +
        (fr ? '<p class="hint">' + (mode === 'verse' ? 'In verse, an e counts before a consonant (un<b>e</b> table) and drops before a vowel, before a silent h and at the end of the line.' : 'As spoken, the e at the end of a word doesn\'t count (un\' tabl\').') + '</p>' : '') + F.html(F.map(d.lines, d));
    }
    el.classList.add('yf');
    el.addEventListener('click', function (e) {
      var p = e.target.closest('[data-pace]'), v = e.target.closest('[data-e]');
      if (p) { UI.store.set('flowPace', +p.getAttribute('data-pace')); draw(); el.querySelector('[data-pace="' + p.getAttribute('data-pace') + '"]').focus(); }
      if (v) { YB.fr.mode = v.getAttribute('data-e'); UI.store.set('frE', YB.fr.mode); draw(); el.querySelector('[data-e="' + YB.fr.mode + '"]').focus(); if (opts.onFrench) opts.onFrench(YB.fr.mode); }
    });
    return { set: function (x) { d = x; YB.whenWords(function () { draw(); }); } };
  };
  /* The French e: what the writer chose, else as in verse for poetry and as spoken for rap and pop */
  F.french = function (scene) { if (YB.fr) YB.fr.mode = UI.store.get('frE', null) || (scene === 'poetry' ? 'verse' : 'sung'); };
})();
