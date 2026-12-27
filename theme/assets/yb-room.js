/* yb-room.js: small browser pieces for the workshop rooms (Pages/Rooms, RoomLead, Room).
     YB.room.clock(el, ends, now, onEnd) -> stop()   counts down by the server's clock (ends, now = ISO times), not by this device's
     YB.room.skip(packed) -> function(word)          words the room's filter holds back, so the rhyme helper doesn't suggest them
     YB.room.print(data) / save(data) / html(data)   the booklet: one plain page, always dark ink on white paper
         data = {title, theme, leader, date, lang, verses: [{name, text}]} (name "" = without names) */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {}, R = YB.room = {}, esc = UI.esc;

  R.clock = function (el, ends, now, onEnd) {
    var t0 = performance.now(), left = Date.parse(ends) - Date.parse(now), id = 0, said = false;
    function tick() {
      var s = Math.max(0, Math.ceil((left - (performance.now() - t0)) / 1000));
      el.textContent = Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2);
      el.classList.toggle('soon', s <= 60);
      if (!s && !said) { said = true; clearInterval(id); if (onEnd) onEnd(); }
    }
    id = setInterval(tick, 250); tick();
    return function () { clearInterval(id); };
  };

  R.skip = function (packed) {
    var set = {};
    try { JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(packed || ''), function (c) { return c.charCodeAt(0); }))).forEach(function (w) { set[w] = 1; }); } catch (e) { return null; }
    function plain(w) { return String(w).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
    return function (word) { return plain(word).split(/[^a-z0-9']+/).some(function (w) { return set[w]; }) || !!set[plain(word)]; };
  };

  R.html = function (d) {
    var fr = d.lang === 'fr';
    return '<!DOCTYPE html><html lang="' + (fr ? 'fr' : 'en') + '"><head><meta charset="utf-8"><title>' + esc(d.title) + '</title><style>' +
      '@page{margin:18mm}html{color-scheme:light}body{margin:0 auto;max-width:42rem;padding:24px;background:#fff;color:#1d1830;font:16px/1.6 Georgia,"Times New Roman",serif}' +
      'h1{font:800 2.2rem/1.1 "Trebuchet MS",Verdana,sans-serif;margin:0 0 .4rem}.about{margin:0 0 2rem;padding:0 0 1rem;border-bottom:3px solid #ffc21a}.about p{margin:.2rem 0;white-space:pre-line}' +
      'section{break-inside:avoid;margin:0 0 2rem}h2{font:700 1.1rem/1.3 "Trebuchet MS",Verdana,sans-serif;margin:0 0 .3rem}section p{margin:0;white-space:pre-line;overflow-wrap:anywhere}footer{font-size:.8rem;color:#5e5872}' +
      '@media print{body{padding:0}}</style></head><body><header class="about"><h1>' + esc(d.title) + '</h1>' + (d.theme ? '<p>' + esc(d.theme) + '</p>' : '') +
      '<p>' + esc([d.leader, d.date].filter(Boolean).join(' · ')) + '</p></header><main>' +
      d.verses.map(function (v) { return '<section>' + (v.name ? '<h2>' + esc(v.name) + '</h2>' : '') + '<p>' + esc(v.text) + '</p></section>'; }).join('') +
      '</main><footer>' + (fr ? 'Écrit ensemble dans un atelier Yabanana' : 'Written together in a Yabanana room') + '</footer></body></html>';
  };
  R.print = function (d) {
    var old = document.getElementById('yb-print'), f = document.createElement('iframe');
    if (old) old.remove();
    f.id = 'yb-print'; f.setAttribute('aria-hidden', 'true'); f.tabIndex = -1; f.title = 'Booklet';
    f.style.cssText = 'position:fixed;left:-10000px;top:0;width:800px;height:1000px;border:0';
    f.onload = function () { try { f.contentWindow.focus(); f.contentWindow.print(); } catch (e) { UI.toast('Printing didn\'t open. Download the booklet and print it from there.', 'error'); } };
    f.srcdoc = R.html(d); document.body.appendChild(f);
  };
  R.save = function (d) {
    var a = document.createElement('a'), name = String(d.title).toLowerCase().normalize('NFD').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'booklet';
    a.href = URL.createObjectURL(new Blob([R.html(d)], { type: 'text/html' })); a.download = 'yabanana-' + name + '.html';
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000);
  };
})();
