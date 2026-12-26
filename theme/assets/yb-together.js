/* yb-together.js: the browser's half of "nobody loses a line". The server merges saves (server_code/Merge.py); this file
   has the same line-by-line rules for words typed WHILE a save or a co-writer's change was on its way, and puts new text
   into a textarea without moving the writer's cursor. Change it together with Merge.py.

   YB.together.rebase(baseJson, mineJson, theirsJson) -> JSON {sections, same, moved}
      base = the sections I last sent or got, mine = what is on the screen now, theirs = what the server has now;
      same = the screen already says all of it; moved = sections were added, removed or reordered (redraw them)
   YB.together.setText(textarea, text)   keeps the caret on the same word
   YB.together.place(textarea) / restore: remember and put back the cursor after a redraw */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {};

  function words(l) { return (l.toLowerCase().match(/[\p{L}\p{N}']+/gu) || []); }
  function sim(a, b) {
    if (a === b) return 1;
    if (!a.trim() || !b.trim()) return 0;
    var n = Math.min(a.length, b.length), p = 0, s = 0;
    while (p < n && a[p] === b[p]) p++;
    while (s < n - p && a[a.length - 1 - s] === b[b.length - 1 - s]) s++;
    var wa = words(a), wb = words(b), left = wb.slice(), hit = 0;
    wa.forEach(function (w) { var i = left.indexOf(w); if (i >= 0) { left.splice(i, 1); hit++; } });
    return Math.max((p + s) / Math.max(a.length, b.length), wa.length || wb.length ? 2 * hit / (wa.length + wb.length) : 0);
  }
  function align(base, now) {
    var n = base.length, m = now.length, fate = new Array(n).fill(null), ins = [], a = 0, z = 0, i, j;
    for (i = 0; i <= n; i++) ins.push([]);
    while (a < n && a < m && base[a] === now[a]) { fate[a] = a; a++; }
    while (z < n - a && z < m - a && base[n - 1 - z] === now[m - 1 - z]) { fate[n - 1 - z] = m - 1 - z; z++; }
    var bn = n - z - a, nn = m - z - a;
    if (!bn || !nn || bn * nn > 160000) { for (j = a; j < m - z; j++) ins[a].push(j); return { fate: fate, ins: ins }; }
    var cost = [], pair = [];
    for (i = 0; i <= bn; i++) { cost.push(new Array(nn + 1).fill(0)); pair.push(new Array(nn + 1).fill(0)); cost[i][0] = i; }
    for (j = 0; j <= nn; j++) cost[0][j] = j;
    for (i = 1; i <= bn; i++) for (j = 1; j <= nn; j++) {
      var s = sim(base[a + i - 1], now[a + j - 1]);
      pair[i][j] = s === 1 ? 0 : 1.7 - 1.3 * s;
      cost[i][j] = Math.min(cost[i - 1][j - 1] + pair[i][j], cost[i - 1][j] + 1, cost[i][j - 1] + 1);
    }
    i = bn; j = nn;
    while (i || j) {
      if (i && j && Math.abs(cost[i][j] - cost[i - 1][j - 1] - pair[i][j]) < 1e-9) { fate[a + i - 1] = a + j - 1; i--; j--; }
      else if (j && Math.abs(cost[i][j] - cost[i][j - 1] - 1) < 1e-9) { ins[a + i].unshift(a + j - 1); j--; }
      else i--;
    }
    return { fate: fate, ins: ins };
  }
  /* My typing since `base` on top of theirs. Lines we both changed: both stay, theirs first. */
  function mergeLines(base, mine, theirs) {
    var M = align(base, mine), T = align(base, theirs), out = [];
    for (var k = 0; k <= base.length; k++) {
      var here = [];
      T.ins[k].forEach(function (j) { here.push(out.length); out.push(theirs[j]); });
      M.ins[k].forEach(function (j) {
        var twin = here.filter(function (x) { return out[x] === mine[j]; })[0];
        if (twin != null) here.splice(here.indexOf(twin), 1); else out.push(mine[j]);
      });
      if (k === base.length) break;
      var b = base[k], m = M.fate[k] == null ? null : mine[M.fate[k]], t = T.fate[k] == null ? null : theirs[T.fate[k]];
      if (m === t || m === b) { if (t !== null) out.push(t); }
      else if (t === b) { if (m !== null) out.push(m); }
      else if (m === null || !m.trim()) out.push(t);
      else if (t === null || !t.trim()) out.push(m);
      else out.push(t, m);
    }
    return out;
  }
  /* The server trims a section and squeezes long gaps (common.text): compare with the same shape. */
  function clean(t) { return String(t || '').replace(/\r\n/g, '\n').trim().replace(/\n{3,}/g, '\n\n'); }
  function byId(l) { var o = {}; l.forEach(function (s) { o[s.id] = s; }); return o; }

  function rebase(base, mine, theirs) {
    var B = byId(base), M = byId(mine), T = byId(theirs), out = [], same = true;
    theirs.forEach(function (t) {
      var m = M[t.id], b = B[t.id];
      if (!m) { if (!b || clean(t.text) !== clean(b.text)) { out.push({ id: t.id, kind: t.kind, text: t.text }); same = false; } return; }
      var bt = b ? clean(b.text) : '', tt = clean(t.text), text;
      if (tt === bt && b) text = m.text;                       // nothing new from them: my text, cursor and spaces stay as they are
      else if (clean(m.text) === tt) text = m.text;
      else text = mergeLines(b ? bt.split('\n') : [], m.text.replace(/^\s+/, '').split('\n'), tt.split('\n')).join('\n');
      if (text !== m.text) same = false;
      var kind = b && m.kind !== b.kind ? m.kind : t.kind;
      if (kind !== m.kind) same = false;
      out.push({ id: t.id, kind: kind, text: text });
    });
    mine.forEach(function (m, x) {
      if (T[m.id]) return;
      var b = B[m.id];
      if (b && clean(m.text) === clean(b.text)) { same = false; return; }
      var at = 0;
      for (var p = x - 1; p >= 0; p--) { var hit = out.findIndex(function (s) { return s.id === mine[p].id; }); if (hit >= 0) { at = hit + 1; break; } }
      out.splice(at, 0, { id: m.id, kind: m.kind, text: m.text });
    });
    var ids = function (l) { return l.map(function (s) { return s.id; }).join(' '); };
    // I moved sections and they didn't: my order stays
    var common = base.filter(function (s) { return M[s.id] && T[s.id]; }).map(function (s) { return s.id; });
    var order = function (l) { return l.filter(function (s) { return common.indexOf(s.id) >= 0; }).map(function (s) { return s.id; }); };
    if (order(mine).join(' ') !== common.join(' ') && order(theirs).join(' ') === common.join(' ')) {
      var have = byId(out), want = order(mine).filter(function (i) { return have[i]; });
      out = out.map(function (s) { return common.indexOf(s.id) >= 0 ? have[want.shift()] : s; });
    }
    if (!out.length) { out = [{ id: 's0', kind: 'Verse', text: '' }]; }
    var moved = ids(out) !== ids(mine);
    return { sections: out, same: same && !moved, moved: moved };
  }

  function setText(ta, text) {
    if (ta.value === text) return;
    var on = document.activeElement === ta, spots = [ta.selectionStart, ta.selectionEnd], old = ta.value.split('\n'), now = text.split('\n'), A = align(old, now);
    var moved = spots.map(function (pos) {
      var l = 0, c = pos;
      while (l < old.length - 1 && c > old[l].length) { c -= old[l].length + 1; l++; }
      var to = A.fate[l];
      if (to == null) { to = Math.min(l, now.length - 1); c = 0; }
      for (var i = 0, p = 0; i < to; i++) p += now[i].length + 1;
      return p + Math.min(c, now[to].length);
    });
    ta.value = text;
    if (on) ta.setSelectionRange(moved[0], moved[1]);
  }

  YB.together = {
    rebase: function (b, m, t) { return JSON.stringify(rebase(JSON.parse(b), JSON.parse(m), JSON.parse(t))); },
    setText: setText, mergeLines: mergeLines, clean: clean,
    place: function (ta) { return JSON.stringify([ta.selectionStart, ta.selectionEnd, ta.value, window.scrollY]); },
    restore: function (ta, place) {
      var p = JSON.parse(place), text = ta.value;
      ta.value = p[2]; ta.focus({ preventScroll: true }); ta.setSelectionRange(p[0], p[1]); setText(ta, text);
    },
    id: function () { return 'n' + Date.now().toString(36).slice(-6) + Math.random().toString(36).slice(2, 7); }
  };

  /* small browser jobs for the Studio's dialogs */
  YB.saveText = function (name, text) {
    var a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
    a.download = 'yabanana-' + (String(name).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'words') + '.txt';
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
  };
  YB.whenText = function (iso) { return new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }); };
})();
