/* yb-fr.js: French, by ear. Loaded before yb-words.js, which asks it whenever YB.words.lang is "fr".
   Pronunciations: rhymes-fr.txt (36,000 words from Lexique 3.83, CC BY-SA 4.0, see lexique-license.txt); slang-fr.json is
   hand-made (region, how coarse, what it means). A word in neither is read by spelling rules (guess) and marked as a guess.

   Letters (Lexique's own): vowels a i y u o O e E 2 9 °(schwa) 5(in) 1(un) @(an) §(on); glides j w 8; the rest consonants.

   A rhyme starts at the last vowel you hear, silent letters don't count: "vert" vER = "hiver" ivER. How rich it is = how many
   sounds are the same, counted from the end: 1 poor (ami / fini), 2 good (vert / hiver is ER), 3 or more rich (cheval / rival).

   Syllables, the silent e (mode): "sung" (rap, songs, talking): a silent e at the end of a word is not counted, and one inside
   is dropped after a single consonant (sam(e)di = 2). "verse" (classic poetry): it counts when the next word starts with a
   consonant sound, never before a vowel and never at the end of the line. */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {}, F = YB.fr = { ready: false, mode: 'sung' };
  var VOW = 'aiyuoOeE29°51@§', DATA_V = '1';
  var dict = null, order = [], loading = null, idx = null, slang = [], slangBy = {};
  F.REGIONS = { qc: 'Québec', mtl: 'Montréal', fr: 'France' };

  F.load = function () {
    if (dict) return Promise.resolve(F);
    if (loading) return loading;
    function get(n) { return fetch('_/theme/' + n + '?v=' + DATA_V).then(function (r) { if (!r.ok) throw new Error('Could not load the French dictionary.'); return n.slice(-4) === 'json' ? r.json() : r.text(); }); }
    loading = Promise.all([get('rhymes-fr.txt'), get('slang-fr.json')]).then(function (x) { F.fill(x[0], x[1]); return F; });
    loading.catch(function () { loading = null; });
    return loading;
  };
  F.fill = function (txt, sl) {
    dict = new Map();
    txt.split('\n').forEach(function (l, i) { var t = l.indexOf('\t'); if (t < 1) return; dict.set(l.slice(0, t), l.slice(t + 1).trim()); order.push(l.slice(0, t)); });
    slang = sl.words.map(function (x) { return { w: x[0], p: x[1], region: x[2], level: x[3], gloss: x[4] }; });
    slang.forEach(function (s) { slangBy[s.w] = s; });
    F.ready = true;
  };

  function clean(w) {
    return String(w || '').toLowerCase().replace(/[’‘]/g, "'").replace(/œ/g, 'oe').replace(/æ/g, 'ae').replace(/[^a-zà-öø-ÿ']/g, '').replace(/^'+|'+$/g, '');
  }
  F.clean = clean;

  /* ---------------------------------------------------------------- reading a word nobody listed: French spelling rules */
  var V = '[aeiouyàâäéèêëîïôöùûü]', FRONT = '[eiyéèêëîï]';
  var RULES = [
    ['eaux?', 'o'], ['aux?', 'o'], ['o[eê]u(?=[xdts]?$)', '2'], ['oeu', '9'], ['eu(?=[xts]?$)', '2'], ['eu(?=[lrvnf])', '9'], ['eu', '2'],
    ['ouill', 'uj'], ['euill?', '9j'], ['ueil', '9j'], ['[ae]ill', function (m) { return m[0] === 'a' ? 'aj' : 'Ej'; }], ['ail$', 'aj'], ['eil$', 'Ej'], ['(?:^|)ou(?=' + V + ')', 'w'], ['oû|où|ou', 'u'],
    ['oin', 'w5'], ['oi|oî', 'wa'], ['oy(?=' + V + ')', 'waj'], ['ay(?=' + V + ')', 'Ej'], ['uy(?=' + V + ')', '8ij'],
    ['ien(?![nmaeiouyéèê])', 'j5'], ['(?:aim|ain|ein|eim)(?![nmaeiouyéèêh])', '5'], ['(?:in|im|yn|ym)(?![nmaeiouyéèêhîïâ])', '5'],
    ['(?:un|um)(?![nmaeiouyéèêh])', '1'], ['(?:an|am|en|em)(?![nmaeiouyéèêhâ])', '@'], ['(?:on|om)(?![nmaeiouyéèêhâ])', '§'],
    ['ai(?=s?$)', 'E'], ['aî|ai|ei', 'E'], ['é', 'e'], ['[èêë]', 'E'], ['er$', 'e'], ['ez$', 'e'], ['et$', 'E'], ['es$', '~'], ['e$', '~'],
    ['e(?=(?:ll|tt|nn|ss|mm|rr|pp|ff|cc|x))', 'E'], ['e(?=[bcdfgjklmnpqrstvz][bcdfgjkmnpqstvz])', 'E'], ['e(?=[lrcf]$)', 'E'], ['e', '°'],
    ['gue?$', 'g'], ['que?$', 'k'], ['gu(?=' + FRONT + ')', 'g'], ['gn', 'N'], ['ge(?=[aoâô]|u(?!r))', 'Z'], ['g(?=' + FRONT + ')', 'Z'], ['gg?', 'g'], ['ch|sch|sh', 'S'], ['tch', 'tS'], ['ph', 'f'], ['th', 't'], ['qu|q|ck', 'k'],
    ['cc(?=' + FRONT + ')', 'ks'], ['c(?=' + FRONT + ')', 's'], ['ç', 's'], ['cc?', 'k'], ['ti(?=on)', 'sj'], ['ill(?=e)', 'ij'], ['j', 'Z'],
    ['s(?=ion)', 'z'], ['ss', 's'], ['x$', ''], ['x', 'ks'], ['i(?=' + V + ')', 'j'], ['[iîï]|y', 'i'], ['u(?=i)', '8'], ['[uûüù]', 'y'], ['[aàâä]', 'a'], ['o(?=[rlcfn])', 'O'], ['[oôö]', 'o'],
    ['h', ''], ['w', 'w'], ['ll', 'l'], ['rr?', 'R'], ['nn', 'n'], ['mm', 'm'], ['pp', 'p'], ['tt', 't'], ['ff', 'f'], ['bb', 'b'], ['dd', 'd'], ['zz?', 'z']
  ].map(function (r) { return [new RegExp(r[0].replace(/\^/g, '(?<![\\s\\S])'), 'y'), r[1]]; });
  function read(word) {
    var w = word, out = '', i = 0;
    if (/ing$/.test(w)) return read(w.slice(0, -3) + 'i') + 'G';
    w = w.replace(/aient$/, 'ait').replace(/([^aeiouyéèi])er[sdt]+$/, '$1erre').replace(/ect[s]?$/, 'è');
    w = w.replace(/([aeiouéèêr])nt$/, function (m, a) { return a === 'e' ? 'en' : a + 'nt'; }).replace(/([^aeiouyé]|ou|ai|eu|oi|é|i|u|a|o|an|on|en|in)[tdps]+s?$/, '$1').replace(/([éiuoa])e?s$/, function (m, a, i) { return a === 'u' && /[gq]/.test(w[i - 1]) ? 'ue' : a; }).replace(/([éiu])e$/, function (m, a, i) { return a === 'u' && /[gq]/.test(w[i - 1]) ? m : a; });
    if (!w) return '';
    while (i < w.length) {
      if (w[i] === 's' && i > 0 && new RegExp(V).test(w[i - 1]) && w[i + 1] && new RegExp(V).test(w[i + 1])) { out += 'z'; i++; continue; }
      var hit = false;
      for (var k = 0; k < RULES.length && !hit; k++) {
        var re = RULES[k][0]; re.lastIndex = i; var m = re.exec(w);
        if (m && m[0].length) { out += typeof RULES[k][1] === 'function' ? RULES[k][1](m[0]) : RULES[k][1]; i += m[0].length; hit = true; }
      }
      if (!hit) { if (/[a-z]/.test(w[i])) out += w[i]; i++; }
    }
    return out.replace(/~/g, '');
  }
  F.read = read;

  var CUT = { jusqu: 'Zysk', lorsqu: 'lORsk', puisqu: 'p8isk', quoiqu: 'kwak', presqu: 'pREsk', quelqu: 'kElk' };   // before an apostrophe
  /* say(word) -> {p, guess, slang} or null. Plurals and feminines of known words are known too. */
  function say(word) {
    var w = clean(word), e;
    if (!w) return null;
    if (CUT[w]) return { p: CUT[w], guess: false, slang: null };
    if (dict) {
      if ((e = dict.get(w))) return { p: e, guess: false, slang: slangBy[w] || null };
      if (slangBy[w]) return { p: slangBy[w].p, guess: false, slang: slangBy[w] };
      if (/[sx]$/.test(w)) { var s = w.slice(0, -1); if ((e = dict.get(s) || slangBy[s] && slangBy[s].p)) return { p: e, guess: false, slang: slangBy[s] || null }; }
    }
    return { p: read(w), guess: true, slang: null };
  }
  F.say = say;

  /* ---------------------------------------------------------------- syllables */
  var ASPIRE = new Set(('haut haute hauts hautes hauteur hauteurs hausse honte honteux honteuse héros hors haine haines haineux hache hall halle halles hibou hiboux hurler hurle hurles hurlent hurlement huit ' +
    'heurter heurte heurt hasard hasards haïr hais hait harceler harcèle housse hip hop halo hamac handicap handicapé hanche hanches hangar hanter hante hanté harpe hérisson homard hockey hublot huer hue ' +
    'huée hutte hurlant harnais harpon hâte hâter haricot haricots hareng hardi hargne hayon hennir héron hisser hocher hochet hoquet horde houle houppe huche halte haleter haletant hacker hamster hasch hot onze oui yaourt yoga yo ouistiti').split(' '));
  function startsWithVowel(w) {
    var c = clean(w); if (!c || ASPIRE.has(c)) return false;
    if (c[0] === 'y') return /^(yeux|y|yeuse|ypres)$/.test(c);
    return /^[aeiouhàâäéèêëîïôöùûü]/.test(c);
  }
  function vowels(p) { var n = 0; for (var i = 0; i < p.length; i++) if (VOW.indexOf(p[i]) >= 0) n++; return n; }
  function feminine(w, p) {   // ends in a silent e: porte, portes, parlent
    if (!p || VOW.indexOf(p[p.length - 1]) >= 0) return false;
    return /(?:e|es)$/.test(w) || /ent$/.test(w) && p.slice(-1) !== '@';
  }
  /* one word (no apostrophe in front, no hyphen) -> its syllables, with the word after it (null = the line ends here) */
  function count(w, next, mode) {
    var c = clean(w), s = say(c), p = s.p, n = 0, seen = 0;
    if (!p) return { n: 0, stress: '', guess: false };
    for (var i = 0; i < p.length; i++) {
      if (VOW.indexOf(p[i]) < 0) continue;
      if (p[i] === '°' && seen && mode !== 'verse') {
        var run = 0; for (var k = i - 1; k >= 0 && VOW.indexOf(p[k]) < 0; k--) run++;
        if (run < 2) continue;                      // sam(e)di; but ap-par-te-ment keeps it: three consonants would meet
      }
      n++; seen++;
    }
    if (!n && /^[a-z]$/.test(c)) return { n: 0, stress: '', guess: false };   // the t of a-t-il
    if (!n) n = 1;
    var little = n === 1 && STOP.has(c), st = little ? 'u' : new Array(n).join('0') + (s.guess ? '?' : n === 1 ? 's' : '1');
    if (s.guess) st = n === 1 ? 's' : new Array(n + 1).join('?');
    if (mode === 'verse') {
      var two = (p.match(/8(?=[^i])/g) || []).length; n += two; st = new Array(two + 1).join('0') + st;      // nu-ée, tu-er: two syllables in verse
      if (next != null && feminine(c, p) && (!/e$/.test(c) || !startsWithVowel(next))) { n++; st += '0'; }   // -es and -ent count before a vowel too: fleu-ves im-pas-sibles
    }
    return { n: n, stress: st, guess: s.guess };
  }
  var ELIDE = /^(?:qu|[cdjlmnsty])'(?=.)/i;
  /* "l'amour" -> ["amour"], "est-ce" -> ["est", "ce"] ; aujourd'hui, known as one word, stays */
  function parts(tok) {
    return String(tok).replace(/[’‘]/g, "'").split('-').reduce(function (a, x) {
      if (!x) return a;
      if (dict && dict.get(clean(x))) { a.push(x); return a; }
      while (ELIDE.test(x)) x = x.replace(ELIDE, '');
      x.split("'").forEach(function (y) { if (y) a.push(y); });
      return a;
    }, []);
  }
  F.parts = parts;
  /* tokens (words as typed) -> [{w, n, stress, guess}], silent e's seen in their place in the line */
  F.words = function (toks, mode) {
    mode = mode || F.mode;
    var flat = [];
    toks.forEach(function (t, i) { parts(t).forEach(function (x) { flat.push({ i: i, x: x, raw: t }); }); });
    var out = toks.map(function (t) { return { w: t, n: 0, stress: '', guess: false }; });
    flat.forEach(function (f, k) {
      var nx = flat[k + 1], next = nx ? (nx.i !== f.i && /^(?:qu|[cdjlmnst])['’]/i.test(nx.raw) ? 'c' : nx.x) : null, c = count(f.x, next, mode), o = out[f.i];
      if (mode !== 'verse' && f.x.toLowerCase() === 'ce' && k && /^est$/i.test(flat[k - 1].x) && nx && /^qu/i.test(nx.raw)) c = { n: 0, stress: '', guess: false };   // est-ce que = "esse que"
      o.n += c.n; o.stress += c.stress; o.guess = o.guess || c.guess;
    });
    return out;
  };

  /* ---------------------------------------------------------------- rhymes */
  function soft(v) { return v === '1' ? '5' : v === 'E' ? 'e' : v === '9' || v === '°' ? '2' : v === 'O' ? 'o' : v; }
  function lastVowel(p) { for (var i = p.length - 1; i >= 0; i--) if (VOW.indexOf(p[i]) >= 0 && (p[i] !== '°' || vowels(p) === 1)) return i; return -1; }
  function key(p) { var i = lastVowel(p); return i < 0 ? '' : p.slice(i).replace('°', '2'); }
  function near(p) { var k = key(p); return k ? soft(k[0]) + (k.length > 1 ? cls(k[k.length - 1]) : '') : ''; }
  function cls(c) { return 'ptkbdg'.indexOf(c) >= 0 ? 'T' : 'mnNG'.indexOf(c) >= 0 ? 'N' : 'lR'.indexOf(c) >= 0 ? 'L' : 'jw8'.indexOf(c) >= 0 ? 'J' : 'S'; }
  function tail(p, n) { var v = p.split('').filter(function (c) { return VOW.indexOf(c) >= 0 && c !== '°'; }).map(soft); return v.length >= n ? v.slice(-n).join('') : ''; }
  F.key = function (word) { var x = parts(word).pop(), s = x && say(x); return s && s.p ? key(s.p) : ''; };
  F.near = function (word) { var x = parts(word).pop(), s = x && say(x); return s && s.p ? near(s.p) : ''; };
  F.known = function (word) { var x = parts(word).pop(), s = x && say(x); return !!(s && !s.guess); };
  /* how many sounds two words share at the end, if they rhyme at all: 0 no rhyme, 1 poor, 2 good, 3+ rich */
  function shared(a, b) {
    if (!key(a) || key(a) !== key(b)) return 0;
    a = a.replace(/°/g, ''); b = b.replace(/°/g, ''); var n = 0;
    while (n < a.length && n < b.length && a[a.length - 1 - n] === b[b.length - 1 - n]) n++;
    return n;
  }
  F.rhyme = function (a, b) { var x = say(parts(a).pop()), y = say(parts(b).pop()); return x && y ? shared(x.p, y.p) : 0; };

  function index() {
    if (idx) return idx;
    idx = { k: new Map(), n: new Map(), t2: new Map(), t3: new Map(), p: new Map() };
    function add(m, k, w) { if (!k) return; var a = m.get(k); if (!a) m.set(k, a = []); a.push(w); }
    order.forEach(function (w) { var p = dict.get(w); add(idx.k, key(p), w); add(idx.n, near(p), w); add(idx.t2, tail(p, 2), w); add(idx.t3, tail(p, 3), w); add(idx.p, p, w); });
    return idx;
  }
  /* skip(word) -> true hides a word (a class room's word filter) */
  F.rhymes = function (text, limit, skip) {
    limit = limit || 40;
    var ws = []; String(text || '').trim().split(/\s+/).forEach(function (t) { ws = ws.concat(parts(t)); });
    ws = ws.map(clean).filter(Boolean);
    var word = ws[ws.length - 1] || '', r = { lang: 'fr', word: word, known: false, guess: true, syllables: 0, same: [], rich: [], good: [], poor: [], near: [], multi: [], unin: [], slang: [], feminine: false };
    if (!word || !dict) return r;
    index();
    var s = say(word), p = s.p, k = key(p), seenW = new Set([word]), seenP = new Set([p]);
    r.known = !s.guess; r.guess = s.guess; r.syllables = count(word, null, 'sung').n; r.feminine = feminine(word, p); r.sound = k; r.info = s.slang;
    function ok(w) { return !seenW.has(w) && (w.length > 1 || w === 'y') && !(skip && skip(w)); }
    r.same = (idx.p.get(p) || []).filter(ok).slice(0, 10).map(function (w) { seenW.add(w); return [w, r.syllables]; });
    function take(list, max, into) {   // one spelling per sound: été, étés, étée are one rhyme
      (list || []).forEach(function (w) {
        if (into().length >= max || !ok(w)) return;
        var q = dict.get(w); if (seenP.has(q) || STOP.has(w) && w.length < 4) return;
        into(w, q);
      });
    }
    var buckets = { rich: r.rich, good: r.good, poor: r.poor };
    (idx.k.get(k) || []).forEach(function (w) {
      if (!ok(w)) return;
      var q = dict.get(w); if (seenP.has(q)) return;
      var n = shared(p, q), b = buckets[n >= 3 ? 'rich' : n === 2 ? 'good' : 'poor'];
      if (b.length >= limit) return;
      seenP.add(q); seenW.add(w); b.push([w, count(w, null, 'sung').n]);
    });
    function simple(arr) { return function (w, q) { if (!w) return arr; seenP.add(q); seenW.add(w); arr.push([w, count(w, null, 'sung').n]); }; }
    if (k[0] === '1' || k[0] === '5') take(idx.k.get((k[0] === '1' ? '5' : '1') + k.slice(1)), 14, simple(r.unin));
    var all = ''; ws.slice(-3).forEach(function (w) { all += say(w).p; });
    if (tail(all, 3)) take(idx.t3.get(tail(all, 3)), 24, simple(r.multi));
    if (tail(all, 2) && r.multi.length < 10) take(idx.t2.get(tail(all, 2)), 24, simple(r.multi));
    take(idx.n.get(near(p)), 24, simple(r.near));
    r.slang = slang.filter(function (x) { return x.w !== word && shared(p, x.p) && !(skip && (x.level > 0 || skip(x.w))); })
      .sort(function (a, b) { return shared(p, b.p) - shared(p, a.p) || a.level - b.level; }).slice(0, 24);
    return r;
  };
  F.slang = function () { return slang; };

  var STOP = F.STOP = new Set(('le la les un une des du de au aux ce cet cette ces mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs je tu il elle on nous vous ils elles me te se y en et ou où ni ' +
    'mais donc or car que qui quoi dont si ne pas plus à dans par pour sur sous avec sans est es ai as a ont sont suis c d j l m n s t qu').split(' '));

  /* Is this French? Little words and accents decide; null = too short to say. */
  var FRW = new Set('le la les des du une est et je tu il elle nous vous dans pour sur avec pas que qui mon ma mes ton ta tes ses au aux ce cette on mais plus sans comme tout moi toi suis fait quand où c\'est j\'ai pis icitte'.split(' ')),
    ENW = new Set('the a and of to in is it you i my your on for with that this we they he she was are be but not all like when out up me so do no just can don\'t i\'m it\'s'.split(' '));
  F.detect = function (text) {
    var f = 0, e = 0;
    (String(text || '').toLowerCase().replace(/’/g, "'").match(/[a-zà-ÿœ']+/g) || []).forEach(function (w) { if (FRW.has(w)) f++; if (ENW.has(w)) e++; if (/[àâçéèêëîïôùûœ]/.test(w)) f += 0.7; if (/^(?:l|d|j|qu|n|m|s|t|c)'[a-zà-ÿ]/.test(w)) f++; });
    return f + e < 2 ? null : f > e ? 'fr' : 'en';
  };
})();
