/* yb-nd.js: the Verse machine, the app's 3D centrepiece (three.js through ND.stage, nd-stage.js; load after it, deferred).
   A drum machine made of the writer's own words. One pad per syllable, stressed syllables stand taller, the words are
   printed across the pads. The plate is as wide as the beat's line: a line that hangs over the edge has too many
   syllables. Rhyming words share a colour and are joined by a cable. While the beat plays, the pads go down in step.

   YB.machine(el, opts) -> { set(data), focus(line), page(d), play(), dispose() }
     data = { lines: [{text, kind}], beat, bpm, bpl, target: [min, max] or null }
     opts = { owner: name for YB.player, onPick(word), onRead(info), label }
   The flat HTML version (.vm-flat) is the still picture: it shows before 3D is ready, without WebGL and in print.
   Everything a click on a pad does, buttons and the text itself do too. Python side: Components/Machine. */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {};
  var DEPTH = 1.16, PAD = 0.98, HI = 0.5, LO = 0.33;
  /* The Rhyme map's colours (.rh0 to .rh7 in app.css, light): the pads are cream in both themes. */
  var RHYME = ['#ffe066', '#ffb3cf', '#b8c7ff', '#a8ecc6', '#ffd0a8', '#d9c2ff', '#9fe3f0', '#f0e1a8'];

  /* Letters per syllable, for printing: kitchen, 2 -> ['kit', 'chen']. A spelling rule of thumb: it only decides where the
     letters go, the number of syllables comes from the dictionary. */
  function chunks(t, n) {
    if (n < 2) return [t];
    var v = [], re = /[aeiouyàâäéèêëíìîïóòôöúùûüāēīōū]+/gi, m;
    while ((m = re.exec(t))) v.push([m.index, m.index + m[0].length]);
    if (v.length > n && /[^aeiouyl]e\W*$/i.test(t)) v.pop();      // the silent e
    if (v.length !== n) {
      var cut = [], per = t.length / n; if (v.length > n) v.length = n; else { for (var i = 0; i < n; i++) cut.push(t.slice(Math.round(i * per), Math.round((i + 1) * per))); return cut; }
    }
    var at = [0];
    for (var k = 0; k < n - 1; k++) {
      var a = v[k][1], b = v[k + 1][0], mid = t.slice(a, b), c = mid.length < 2 ? a : b - 1;
      if (mid.length >= 2 && /(ch|sh|th|ph|wh|[bcdfgkpt][rl]|qu|st)$/i.test(mid) && mid.length > 1) c = b - 2;
      if (/^(ng|ck|gh)$/i.test(mid)) c = b;
      at.push(Math.max(at[k] + 1, c));
    }
    return at.map(function (x, i) { return t.slice(x, i + 1 < n ? at[i + 1] : undefined); });
  }

  /* One line -> words with their syllables: [{t: text with its punctuation, w, n, stress, cls}] */
  function wordsOf(marks) {
    var out = [], lead = '', isW = function (m) { return /[A-Za-zÀ-ÿ\u0100-\u017f]/.test(m.w); };
    var counted = YB.words.words(marks.filter(isW).map(function (m) { return m.w; })), at = 0;
    marks.forEach(function (m) {
      if (isW(m)) {
        var c = counted[at++], n = c.n, st = c.stress;
        if (!n) { n = 1; st = 's'; }
        out.push({ t: lead + m.w, w: m.w, n: n, stress: st, cls: m.cls }); lead = '';
      } else {
        var p = m.w.replace(/\s+/g, '');
        if (!p) return;
        if (/^["“‘(¿¡]/.test(p) && /\s/.test(m.w) || !out.length) lead += p; else out[out.length - 1].t += p;
      }
    });
    return out;
  }

  YB.machine = function (el, opts) {
    opts = opts || {};
    var P = YB.player, data = { lines: [], beat: 'boombap', bpm: 90, bpl: 1 }, parsed = [], pages = [], page = 0, cur = -1, curSyl = -1;
    var stage = null, three = null, dead = false, unsub = null, key = '', hop = null, picked = null;
    el.classList.add('vm');
    el.innerHTML = '<div class="nd-still vm-flat" aria-hidden="true"></div>';
    var flat = el.firstChild;

    function small() { return el.clientWidth < 600; }
    function target() { return data.target && data.target.length === 2 ? [+data.target[0], +data.target[1]] : YB.target(data.beat, data.bpl); }
    /* The plate: `hi` pads for one line, folded into rows of `per` when that is too many to read. */
    function plan() {
      var hi = target()[1], cap = small() ? 8 : 16, k = Math.max(1, Math.ceil(hi / cap));
      return { hi: hi, lo: target()[0], k: k, per: Math.ceil(hi / k), lines: Math.max(1, Math.floor((small() ? 4 : k > 1 ? 4 : 4) / k)) };
    }

    function parse() {
      var sch = YB.words.scheme(data.lines.map(function (l) { return l.text; }));
      parsed = data.lines.map(function (l, i) {
        var w = wordsOf(sch.marks[i]);
        return { text: l.text, kind: l.kind || '', words: w, n: w.reduce(function (a, x) { return a + x.n; }, 0), letter: sch.letters[i] };
      });
      var pl = plan(), at = -1;
      pages = [];
      parsed.forEach(function (l, i) {
        var last = pages[pages.length - 1];
        if (!last || last.length >= pl.lines || l.kind && i > at) { pages.push([i]); at = i; } else last.push(i);
      });
      page = Math.max(0, Math.min(page, pages.length - 1));
    }

    function drawFlat() {
      var pl = plan();
      flat.innerHTML = (pages[page] || []).map(function (i) {
        return '<div class="vm-row">' + parsed[i].words.map(function (w) {
          return '<span class="vm-w ' + w.cls + '" style="flex:' + w.n + ' 1 ' + (100 / pl.hi * w.n) + '%">' + UI.esc(w.t) + '</span>'; }).join('') + '</div>';
      }).join('');
    }

    function read() {
      if (!opts.onRead) return;
      var i = cur >= 0 ? cur : (pages[page] || [0])[0], l = parsed[i], t = target();
      opts.onRead({ page: page + 1, pages: pages.length, line: i + 1, lines: parsed.length, kind: kindAt(i), syllables: l ? l.n : 0,
        lo: t[0], hi: t[1], text: l ? l.text : '', playing: playing(), picked: picked });
    }
    function kindAt(i) { for (; i >= 0; i--) if (parsed[i] && parsed[i].kind) return parsed[i].kind; return ''; }
    function playing() { return !!(P.playing && P.owner === opts.owner && P.key === data.beat); }

    function redraw() { drawFlat(); if (three) three.rebuild(); read(); }

    function step(ev) {
      if (ev.type === 'state') { if (!playing()) { cur = curSyl = -1; if (three) three.light(); } read(); return; }
      if (!playing() || !parsed.length) return;
      if (three) three.led(ev.counting ? -1 : ev.step, ev.steps, ev.per);
      if (ev.counting) return;
      var b = YB.beat(ev.key), spl = b.steps * (data.bpl || 1), pos = ev.bar * b.steps + ev.step;
      var i = (startLine + Math.floor(pos / spl)) % parsed.length, f = (pos % spl) / spl;
      var n = parsed[i].n, slots = Math.max(n, 1), s = Math.min(n - 1, Math.floor(f * slots));
      if (i !== cur) {
        cur = i;
        var pg = pages.findIndex(function (p) { return p.indexOf(i) >= 0; });
        if (pg !== page) { page = pg; curSyl = s; redraw(); } else read();
      }
      if (s !== curSyl || ev.step === 0) { curSyl = s; if (three) three.light(); }
    }
    var startLine = 0;
    unsub = P.on(step);

    /* ------------------------------------------------------------------------------------------- the 3D part */
    function build(ctx) {
      var T = ctx.THREE, root = new T.Group(), body = new T.Group(), pads = [], leds = null, tex = null, texts = [], geos = {}, cables = [], idle = 0, born = 0;
      ctx.scene.add(root); root.add(body);
      ctx.scene.add(new T.HemisphereLight(0xffffff, 0xb9a98a, 1.55));
      var sun = new T.DirectionalLight(0xfff3dc, 2.1); sun.position.set(-5, 9, 5); ctx.scene.add(sun);
      var rim = new T.DirectionalLight(0xbfcaff, 0.7); rim.position.set(6, 4, -6); ctx.scene.add(rim);

      function round(w, d, r) {
        var s = new T.Shape(), x = w / 2, y = d / 2;
        s.moveTo(-x + r, -y); s.lineTo(x - r, -y); s.quadraticCurveTo(x, -y, x, -y + r); s.lineTo(x, y - r); s.quadraticCurveTo(x, y, x - r, y);
        s.lineTo(-x + r, y); s.quadraticCurveTo(-x, y, -x, y - r); s.lineTo(-x, -y + r); s.quadraticCurveTo(-x, -y, -x + r, -y);
        return s;
      }
      function slab(w, d, h, r, b) {   // a rounded block lying down, its top at y = h, its foot at y = 0
        var g = new T.ExtrudeGeometry(round(w - 2 * b, d - 2 * b, Math.max(0.01, r - b)), { depth: h - 2 * b, bevelEnabled: true, bevelSize: b, bevelThickness: b, bevelSegments: 3, curveSegments: 6 });
        g.rotateX(-Math.PI / 2); g.translate(0, b, 0); return g;
      }
      function padGeo(h) { return geos[h] || (geos[h] = slab(0.93, PAD, h, 0.13, 0.05)); }

      function clear() {
        body.children.slice().forEach(function (o) {
          body.remove(o); if (o.geometry && !o.userData.keep) o.geometry.dispose();
          [].concat(o.material || []).forEach(function (m) { m.dispose(); });
        });
        texts.forEach(function (t) { t.dispose(); }); texts = []; pads = []; cables = []; ctx.pickables.length = 0;
      }

      function rebuild() {
        clear();
        var pl = plan(), idx = pages[page] || [], dark = document.documentElement.classList.contains('ui-dark') || UI.isDark && UI.isDark();
        var rows = Math.max(idx.length, 1) * pl.k, per = pl.per, extra = 0;
        // ---- where every syllable goes
        var place = [];
        idx.forEach(function (li, r) {
          var c = 0;
          parsed[li].words.forEach(function (w, wi) {
            var spots = [];
            for (var s = 0; s < w.n; s++, c++) {
              var sub = Math.min(pl.k - 1, Math.floor(c / per)), col = c - sub * per;
              spots.push({ row: r * pl.k + sub, col: col, syl: c });
              extra = Math.max(extra, col + 1 - per);
            }
            place.push({ w: w, li: li, wi: wi, spots: spots });
          });
        });
        extra = Math.min(extra, 5);
        // ---- the letters: one picture for all pads
        var TW = small() ? 84 : 104, TH = Math.round(TW * PAD / 0.98), cols = per + Math.max(0, extra) + 1;
        var cv = document.createElement('canvas'); cv.width = cols * TW; cv.height = (rows + 1) * TH;
        var g = cv.getContext('2d'), plain = dark ? { bg: '#f6f1e4', ink: '#1d1830' } : { bg: '#fffdf4', ink: '#1d1830' };
        g.fillStyle = plain.bg; g.fillRect(0, 0, cv.width, cv.height);
        g.textAlign = 'center'; g.textBaseline = 'middle';
        place.forEach(function (p) {
          var lk = p.w.cls ? { bg: RHYME[+p.w.cls.slice(2)] || RHYME[0], ink: '#1d1830' } : plain;
          var parts = {}; p.spots.forEach(function (s) { (parts[s.row] = parts[s.row] || []).push(s); });
          Object.keys(parts).forEach(function (r) {
            var a = parts[r], x = a[0].col * TW, w = a.length * TW, y = r * TH;
            g.fillStyle = lk.bg; g.fillRect(x, y, w, TH);
          });
          var bits = chunks(p.w.t, p.w.n), size = TH * 0.47, room = TW * 0.86, fam = 'px "DM Sans", system-ui, sans-serif';
          g.font = '700 ' + size + fam;   // one size for the whole word, so it still reads as one
          var widest = Math.max.apply(null, bits.map(function (b) { return g.measureText(b).width; }));
          if (widest > room) size = Math.max(size * 0.72, size * room / widest);
          g.font = '700 ' + size + fam; g.fillStyle = lk.ink;
          p.spots.forEach(function (s, i) {
            var w = g.measureText(bits[i] || '').width, sq = Math.min(1, room / Math.max(1, w)), x = (s.col + 0.5) * TW, many = p.w.n > 1;
            if (many) x += (i === 0 ? 1 : i === p.w.n - 1 ? -1 : 0) * Math.max(0, (TW * 0.94 - w * sq) / 2 - TW * 0.09) * 0.75;   // letters lean together
            g.save(); g.translate(x, (s.row + 0.53) * TH); g.scale(sq, 1); g.fillText(bits[i] || '', 0, 0); g.restore();
          });
          p.look = lk;
        });
        tex = new T.CanvasTexture(cv); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 8; tex.generateMipmaps = true; texts.push(tex);

        // ---- the case
        var W = per + 1.0, D = rows * DEPTH + 1.75, H = 0.8, left = -per / 2, top = -(rows * DEPTH) / 2 - 0.12;
        var scene = { rap: '#ffc21a', poetry: '#5f78ea', pop: '#ff5c94' }[data.scene] || '#ffc21a';
        var caseM = new T.MeshStandardMaterial({ color: scene, roughness: 0.42, metalness: 0.05 });
        var box = new T.Mesh(slab(W + 0.5, D + 0.2, H, 0.55, 0.14), caseM); box.position.set(0, -H, 0.28); body.add(box);
        // the plate, painted: ruler, where a line should end, and the pads' hard sticker shadows
        var PX = 64, pc = document.createElement('canvas'); pc.width = Math.round(W * PX); pc.height = Math.round((rows * DEPTH + 0.62) * PX);
        var q = pc.getContext('2d'), X = function (c) { return (c + (W - per) / 2) * PX; }, Y = function (r) { return (r * DEPTH + 0.1) * PX; };
        q.fillStyle = '#241e3a'; q.fillRect(0, 0, pc.width, pc.height);
        for (var k = 0; k < rows; k++) {
          var lastRow = k % pl.k === pl.k - 1, loCol = pl.lo - (pl.k - 1) * per;
          if (lastRow) {
            q.fillStyle = 'rgba(255,194,26,.17)';
            q.fillRect(X(Math.max(0, loCol - (pl.lo === pl.hi ? 1 : 1))), Y(k), X(per) - X(Math.max(0, loCol - 1)), DEPTH * PX - 6);
          }
          q.fillStyle = 'rgba(255,255,255,.09)';
          for (var c0 = 0; c0 < per; c0++) q.fillRect(X(c0) + 2, Y(k) + 1, PX - 4, PAD * PX);
        }
        q.fillStyle = '#ffd86b'; q.font = '700 ' + PX * 0.3 + 'px "DM Sans", system-ui, sans-serif'; q.textAlign = 'center'; q.textBaseline = 'middle';
        for (var n = 1; n <= per; n++) {
          var num = (pl.k - 1) * per + n, mark = num === pl.lo || num === pl.hi;
          if (mark || num % 4 === 0) { q.globalAlpha = mark ? 1 : 0.6; q.fillText(String(num), X(n - 0.5), pc.height - PX * 0.24); }
        }
        q.globalAlpha = 1; q.fillStyle = 'rgba(0,0,0,.5)';
        place.forEach(function (p) { p.spots.forEach(function (s) { if (s.col < per + 0.5) q.fillRect(X(s.col) + 7, Y(s.row) + 8, PX * 0.95, PX * PAD); }); });
        var pt = new T.CanvasTexture(pc); pt.colorSpace = T.SRGBColorSpace; pt.anisotropy = 8; texts.push(pt);
        var plate = new T.Mesh(new T.PlaneGeometry(W, rows * DEPTH + 0.62), new T.MeshStandardMaterial({ map: pt, roughness: 0.8 }));
        plate.rotation.x = -Math.PI / 2; plate.position.set(0, 0.012, top + (rows * DEPTH + 0.62) / 2 - 0.1); body.add(plate);
        // the step lights on the front lip: the beat's own steps
        var steps = YB.beat(data.beat).steps, pr = YB.beat(data.beat).per, lg = slab(Math.min(0.5, (W - 1) / steps * 0.7), 0.2, 0.1, 0.08, 0.025);
        leds = new T.InstancedMesh(lg, new T.MeshStandardMaterial({ roughness: 0.35 }), steps);
        var m4 = new T.Matrix4(), zl = top + rows * DEPTH + 0.62 + 0.3;
        for (var i = 0; i < steps; i++) { m4.makeTranslation(-(W - 0.8) / 2 + (i + 0.5) * (W - 0.8) / steps, 0, zl); leds.setMatrixAt(i, m4); }
        body.add(leds); ledInfo = { n: steps, per: pr }; led(-1);

        // ---- the pads
        var white = new T.Color('#ffffff');
        place.forEach(function (p) {
          p.pads = p.spots.map(function (s, si) {
            if (s.col >= per + extra) return null;
            var strong = p.w.stress.charAt(si), h = strong === '1' || strong === 's' ? HI : LO, geo = padGeo(h).clone(), pos = geo.attributes.position, nor = geo.attributes.normal, uv = new Float32Array(pos.count * 2);
            for (var v = 0; v < pos.count; v++) {
              if (nor.getY(v) > 0.45) {
                uv[v * 2] = (s.col + 0.5 + pos.getX(v)) / cols; uv[v * 2 + 1] = 1 - (s.row + 0.5 + pos.getZ(v) / PAD) / (rows + 1);
              } else { uv[v * 2] = (s.col + 0.05) / cols; uv[v * 2 + 1] = 1 - (s.row + 0.05) / (rows + 1); }
            }
            geo.setAttribute('uv', new T.BufferAttribute(uv, 2));
            var mesh = new T.Mesh(geo, new T.MeshStandardMaterial({ map: tex, roughness: 0.6, color: white.clone() }));
            var lean = p.w.n > 1 ? (si === 0 ? 0.03 : si === p.w.n - 1 ? -0.03 : 0) : 0;
            mesh.position.set(left + s.col + 0.5 + lean, 0.02, top + (s.row + 0.5) * DEPTH);
            mesh.userData = { li: p.li, syl: s.syl, word: p.w, h: h, y: 0.02, v: 0, hop: 0, late: (s.row * 0.09 + s.col * 0.018) };
            body.add(mesh); pads.push(mesh); ctx.pickables.push(mesh); return mesh;
          }).filter(Boolean);
        });
        // ---- the cables: from each rhyming word to the next one of its colour
        var lastOf = {}, plugs = [];
        place.forEach(function (p) {
          if (!p.w.cls || !p.pads.length) return;
          var end = p.pads[p.pads.length - 1], a = lastOf[p.w.cls];
          lastOf[p.w.cls] = { end: end, w: p.w.w.toLowerCase() };
          if (!a || cables.length >= 12) return;
          var A = a.end.position, B = end.position, back = PAD / 2 - 0.13, ha = a.end.userData.h, hb = end.userData.h;
          var p0 = new T.Vector3(A.x + 0.33, ha + 0.03, A.z + (A.z < B.z ? back : -back)), p1 = new T.Vector3(B.x + 0.33, hb + 0.03, B.z - (A.z < B.z ? back : A.z > B.z ? -back : back));
          var len = p0.distanceTo(p1), up = 0.35 + Math.min(1.0, len * 0.14), side = A.x > B.x ? 0.5 : -0.1;
          if (Math.abs(A.x - B.x) < 1.2) side = 0.55;
          var curve = new T.CubicBezierCurve3(p0, new T.Vector3(p0.x + side, p0.y + up, p0.z + (p1.z - p0.z) * 0.2), new T.Vector3(p1.x + side, p1.y + up, p0.z + (p1.z - p0.z) * 0.8), p1);
          var col = new T.Color(p.look.bg); var hsl = {}; col.getHSL(hsl); col.setHSL(hsl.h, Math.min(1, hsl.s * 1.05 + 0.1), 0.5);
          var tube = new T.Mesh(new T.TubeGeometry(curve, 26, 0.045, 8), new T.MeshStandardMaterial({ color: col, roughness: 0.38 }));
          body.add(tube); cables.push(tube); plugs.push([p0, col], [p1, col]);
        });
        if (plugs.length) {
          var pm = new T.InstancedMesh(new T.CylinderGeometry(0.085, 0.1, 0.14, 14), new T.MeshStandardMaterial({ roughness: 0.4 }), plugs.length);
          plugs.forEach(function (x, i) { m4.makeTranslation(x[0].x, x[0].y, x[0].z); pm.setMatrixAt(i, m4); pm.setColorAt(i, x[1]); });
          body.add(pm); cables.push(pm);
        }
        // the soft shadow under the case
        var sc = document.createElement('canvas'); sc.width = sc.height = 128; var sg = sc.getContext('2d'), gr = sg.createRadialGradient(64, 64, 26, 64, 64, 64);
        gr.addColorStop(0, 'rgba(29,24,48,' + (dark ? .75 : .42) + ')'); gr.addColorStop(1, 'rgba(29,24,48,0)'); sg.fillStyle = gr; sg.fillRect(0, 0, 128, 128);
        var st = new T.CanvasTexture(sc); texts.push(st);
        var sh = new T.Mesh(new T.PlaneGeometry(W * 1.32, D * 1.42), new T.MeshBasicMaterial({ map: st, transparent: true, depthWrite: false }));
        sh.rotation.x = -Math.PI / 2; sh.position.set(0.25, -H - 0.02, 0.6); body.add(sh);
        frameBox = { x0: -(W + 0.5) / 2, x1: Math.max((W + 0.5) / 2, left + per + Math.max(0, extra)), y0: -H, y1: 0.75, z0: 0.28 - (D + 0.2) / 2, z1: 0.28 + (D + 0.2) / 2 };
        fit(); born = 0; light();
        if (ctx.still) pads.forEach(function (m) { m.position.y = m.userData.y; });
        if (stage) stage.redraw();
      }
      var frameBox = null, ledInfo = { n: 16, per: 4 };

      function fit() {   // the whole machine in view, whatever the shape of the space
        if (!frameBox) return;
        var b = frameBox, cam = ctx.camera, cx = (b.x0 + b.x1) / 2, cz = (b.z0 + b.z1) / 2, look = new T.Vector3(cx, -0.1, cz);
        var dir = new T.Vector3(0.03, 1, 0.62).normalize(), lo = 2, hi = 90, v = new T.Vector3();
        function over(d) {
          cam.position.copy(look).addScaledVector(dir, d); cam.lookAt(look); cam.updateMatrixWorld(); var r = { x0: 9, x1: -9, y0: 9, y1: -9 };
          [b.x0, b.x1].forEach(function (x) { [b.y0, b.y1].forEach(function (y) { [b.z0, b.z1].forEach(function (z) {
            v.set(x, y, z).project(cam); r.x0 = Math.min(r.x0, v.x); r.x1 = Math.max(r.x1, v.x); r.y0 = Math.min(r.y0, v.y); r.y1 = Math.max(r.y1, v.y); }); }); });
          return r;
        }
        for (var i = 0; i < 22; i++) { var mid = (lo + hi) / 2, r = over(mid); if (r.x1 - r.x0 > 1.93 || r.y1 - r.y0 > 1.86) lo = mid; else hi = mid; }
        r = over(hi); cam.setViewOffset(el.clientWidth, el.clientHeight, (r.x0 + r.x1) / 4 * el.clientWidth, -(r.y0 + r.y1) / 4 * el.clientHeight, el.clientWidth, el.clientHeight);
      }

      var off = new T.Color('#4a4264'), on = new T.Color('#ffc21a'), hot = new T.Color('#ff3d7f'), one = new T.Color('#7d7399');
      function led(s) {
        if (!leds) return;
        for (var i = 0; i < ledInfo.n; i++) leds.setColorAt(i, i === s ? (i % ledInfo.per === 0 ? hot : on) : i % ledInfo.per === 0 ? one : off);
        leds.instanceColor.needsUpdate = true; if (stage) stage.redraw();
      }
      function goal(m) {
        var u = m.userData;
        if (cur >= 0 && u.li === cur && u.syl === curSyl) return u.y - Math.min(0.2, u.h - 0.12);
        return u.y;
      }
      function light() {
        pads.forEach(function (m) {
          var u = m.userData, now = cur >= 0 && u.li === cur && u.syl === curSyl, rest = cur >= 0 && u.li !== cur;
          m.material.color.setScalar(rest ? 0.74 : 1); m.material.emissive.set(now ? '#ffb000' : '#000000'); m.material.emissiveIntensity = now ? 0.42 : 0;
          if (ctx.still) m.position.y = goal(m);
        });
        if (cur < 0) led(-1);
        if (stage) stage.redraw();
      }
      function frame(t, dt) {
        born += dt; idle += dt;
        pads.forEach(function (m) {
          var u = m.userData, k = Math.min(1, Math.max(0, (born - u.late) / 0.42)), drop = (1 - k) * (1 - k) * (1 - k) * 1.5;
          m.visible = born > u.late;
          if (u.hop > 0) u.hop = Math.max(0, u.hop - dt * 1.9);
          var want = goal(m) + Math.sin(u.hop * Math.PI) * 0.34;
          // at rest a slow wave runs over the pads now and then, like fingers trying the keys
          if (cur < 0) { var wv = (idle % 6.5) * 9 - (m.position.x - frameBox.x0) - u.li * 1.5; if (wv > 0 && wv < 1.6) want -= Math.sin(wv / 1.6 * Math.PI) * 0.1; }
          u.v += (want - (u.p == null ? want : u.p)) * Math.min(1, dt * 26); u.p = (u.p == null ? want : u.p) + u.v * 0.55; u.v *= 0.35;
          m.position.y = u.p + drop;
        });
        cables.forEach(function (c) { c.visible = born > 0.75; });
        root.rotation.y = Math.sin(t * 0.35) * 0.02;
      }
      function pickPad(o) {
        var w = o.userData.word, cls = w.cls;
        picked = { word: w.w, syllables: w.n, rhymes: cls ? uniq(parsed.reduce(function (a, l) { return a.concat(l.words.filter(function (x) { return x.cls === cls && x.w.toLowerCase() !== w.w.toLowerCase(); }).map(function (x) { return x.w; })); }, [])) : [] };
        pads.forEach(function (m) { if (m.userData.word === w || cls && m.userData.word.cls === cls) m.userData.hop = 1; });
        read(); if (opts.onPick) opts.onPick(w.w);
      }
      three = { rebuild: rebuild, light: light, led: led };
      rebuild();
      if (document.fonts && document.fonts.load) document.fonts.load('700 40px "DM Sans"').then(function () { if (!dead && three) rebuild(); }, function () {});
      return { frame: frame, resize: function () { var k = plan(); k = k.k + ':' + k.lines; if (k !== key) { if (key) { parse(); drawFlat(); rebuild(); read(); } key = k; } fit(); },
        pick: pickPad, dispose: function () { three = null; Object.keys(geos).forEach(function (h) { geos[h].dispose(); }); } };
    }
    function uniq(a) { return a.filter(function (x, i) { return a.indexOf(x) === i; }).slice(0, 4); }

    function retint() { if (three) three.rebuild(); }
    var mo = new MutationObserver(retint);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] });
    var mq = matchMedia('(prefers-color-scheme: dark)'); mq.addEventListener('change', retint);

    var api = {
      set: function (d) {
        for (var k in d) data[k] = d[k];
        data.lines = (data.lines || []).filter(function (l) { return l && String(l.text || '').trim(); });
        picked = null;
        YB.words.load().catch(function () {}).then(function () {   // without the dictionary: spelling rules, no rhymes
          if (dead) return;
          parse(); redraw(); el.classList.toggle('vm-empty', !parsed.length);
          if (!stage && window.ND && parsed.length) stage = ND.stage(el, { build: build, fov: 30 });
        });
      },
      focus: function (line) {   // show the page with this line (the one being written)
        if (playing()) return;
        var pg = pages.findIndex(function (p) { return p.indexOf(line) >= 0; });
        if (pg >= 0 && pg !== page) { page = pg; redraw(); }
      },
      page: function (d) { if (!pages.length) return; page = (page + d + pages.length) % pages.length; picked = null; if (playing()) P.stop(); redraw(); },
      play: function () {
        if (playing()) { P.stop(); return; }
        if (!parsed.length) return;
        startLine = (pages[page] || [0])[0]; cur = curSyl = -1; picked = null;
        P.start(data.beat, { bpm: data.bpm, owner: opts.owner, countIn: 1 }); read();
      },
      hop: function (cls) { hop = cls; },
      dispose: function () { dead = true; if (playing()) P.stop(); if (unsub) unsub(); unsub = null; mo.disconnect(); mq.removeEventListener('change', retint); if (stage) stage.dispose(); stage = null; three = null; }
    };
    return api;
  };
})();
