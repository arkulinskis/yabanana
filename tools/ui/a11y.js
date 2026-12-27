/* Accessibility check (WCAG 2.2 A + AA), run inside the real app by tools/ui_test.py through tools/live/drive.mjs.
   1. axe-core (APP_MAKER/vendor/axe-core, injected by ui_test.py) on every page, signed out and signed in, light and
      dark: a "serious" or "critical" WCAG problem fails the run; smaller ones and best-practice hints are notes.
   2. Keyboard and screen-reader checks on the sign-in page: a real main heading, toggle buttons that say which one is
      on, autocomplete on the fields, the Google logo marked as decoration, errors read out, and the Privacy & Terms page
      keeping Tab inside.
   Add the app's own pages to PUBLIC and MEMBER below, and keyboard checks for its own pickers and forms
   (state.focus_key/refocus keep the focus on a choice when a RepeatingPanel redraws: test that here).
   Resolves to {ok, log}. Keep log lines ASCII (the Windows console). */
(async function () {
  /*AXE*/
  const PUBLIC = ['#landing', '#home', '#charts', '#charts/reviewed', '#beats', '#lab', '#room', '#auth', '#auth/signup'];
  const MEMBER = ['#home', '#studio', '#studio/new', '#bunch', '#profile', '#rooms'];
  // plus (below) a song page and a writer page for visitors, and a song in the editor for members
  const log = [], bad = [];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  const vis = (e) => e && e.getBoundingClientRect().width > 0;
  const ascii = (s) => String(s).normalize('NFD').replace(/[^\x20-\x7e]/g, '');
  const ok = (cond, msg) => { if (cond) log.push('ok   ' + msg); else { bad.push(msg); log.push('FAIL ' + msg); } };
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  async function page(hash, ready) {
    if (location.hash !== hash) window.UI_READY = false;
    location.hash = hash;
    await until(() => window.UI_READY && location.hash === hash && (!ready || ready()), hash, 60000);
    await sleep(900);
  }
  if (!window.axe) { const s = document.createElement('script'); s.textContent = window.__AXE_SRC; document.head.appendChild(s); }

  async function scan(hash, ready) {
    await page(hash, ready);
    for (const theme of ['light', 'dark']) { window.UI.setTheme(theme); await sleep(900); /* let colour transitions and toasts settle */ await axeRun(hash + ' ' + theme); }
    window.UI.setTheme('auto');
  }
  async function axeRun(hash) {
    const res = await window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] },
    });
    let serious = 0;
    for (const v of res.violations) {
      const wcag = v.tags.some((t) => /^wcag2/.test(t));
      const fail = wcag && (v.impact === 'serious' || v.impact === 'critical');
      const where = v.nodes.slice(0, 2).map((n) => ascii(n.target.join(' ')).slice(0, 70)).join(' | ');
      log.push((fail ? 'FAIL ' : 'note ') + hash + ' ' + v.id + ' (' + v.impact + ', ' + v.nodes.length + 'x): ' + where);
      if (fail) {
        serious++; bad.push(hash + ' ' + v.id);
        for (const n of v.nodes.slice(0, 3)) log.push('       ' + ascii(n.html).replace(/\s+/g, ' ').slice(0, 150) + ' :: ' + ascii((n.failureSummary || '').split(/\n/).slice(1).join(' ')).slice(0, 150));
      }
    }
    if (!serious) log.push('ok   ' + hash + ': no serious WCAG problems (' + res.passes.length + ' rules pass)');
  }

  try {
    // ---------------------------------------------------------------- the sign-in page
    await page('#auth', () => $$('.au-card input').length >= 2);
    ok(!!$('[role=heading][aria-level="1"]'), 'sign-in: the title is the main heading');
    const tabs = $$('.au-card .ui-seg button');
    ok(tabs.length === 2 && tabs[0].getAttribute('aria-pressed') === 'true' && tabs[1].getAttribute('aria-pressed') === 'false',
      'sign-in: Sign in / Create account say which one is chosen (aria-pressed)');
    ok(!$('.au-card [role=tablist]'), 'sign-in: no half-built tab list (the switch is a group of toggle buttons)');
    ok($$('.au-card input').some((i) => i.autocomplete === 'email') && $$('.au-card input').some((i) => i.autocomplete === 'current-password'),
      'sign-in: email and password have autocomplete');
    const g = $('.anvil-role-au-google img');
    ok(!g || g.getAttribute('alt') === '', 'sign-in: the Google logo is marked as decoration (alt="")');
    $$('.anvil-role-btn-block button').find((b) => vis(b) && /Sign in/.test(b.textContent)).click();  // empty form
    await until(() => $$('.au-card .anvil-role-msg-error').some(vis), 'the error');
    ok($$('.au-card .anvil-role-msg-error').find(vis).getAttribute('role') === 'alert', 'sign-in: the error is read out (role=alert)');
    const tick = $('.au-card input[type=checkbox]') || $('input[type=checkbox]');
    if (tick) {
      // a script's focus() doesn't always count as keyboard focus, so check the app's CSS: no app.css rule may drop the
      // outline of a focused tick box
      const kills = [];
      for (const sh of document.styleSheets) { if (!/app\.css/.test(sh.href || '')) continue; for (const r of sh.cssRules) if (r.selectorText && /:focus/.test(r.selectorText) && /outline:\s*(none|0)/.test(r.cssText) && /input|checkbox/.test(r.selectorText) && !/:not\(\[type=\"?checkbox\"?\]\)/.test(r.selectorText)) kills.push(r.selectorText); }
      ok(!kills.length, 'tick boxes keep their focus ring' + (kills.length ? ' (' + kills.join(', ') + ')' : ''));
    }

    // ---------------------------------------------------------------- Privacy & Terms keeps Tab inside
    const lk = $$('[data-lk-open]').find(vis);
    if (lk) {
      lk.click();
      await until(() => window.LegalKit && window.LegalKit.isOpen(), 'the Privacy page');
      const behind = Array.from(document.body.children).filter((e) => e.id !== 'lk-root' && e.tagName !== 'SCRIPT');
      ok(behind.length && behind.every((e) => e.inert), 'privacy page: the app behind it is inert (Tab stays inside)');
      window.LegalKit.close();
      ok(Array.from(document.body.children).every((e) => !e.inert), 'privacy page: closing it gives the app back');
    }

    // ---------------------------------------------------------------- axe on every page
    for (const h of PUBLIC) await scan(h);
    await page('#home', () => $$('.yb-card h3 a').length);
    const songHash = $('.yb-card h3 a').getAttribute('href');
    await scan(songHash, () => $('.yb-lyrics:not(.no-scheme)'));
    ok($$('[role=heading][aria-level="1"], h1').filter(vis).length === 1, 'song page: one main heading (the title)');
    const writerHash = $('.sg-by a.anvil-role-by-link').getAttribute('href');
    await scan(writerHash, () => $('.wr-head'));
    // the helper panel's tabs and chips say which one is chosen
    await page('#lab', () => $$('.yb-help .ui-tabs button').length === 5);
    const htabs = $$('.yb-help .ui-tabs button');
    ok(htabs.filter((b) => b.getAttribute('aria-pressed') === 'true').length === 1 && !$('.yb-help [role=tablist]'),
      'lab: the helper tabs are toggle buttons (one pressed, no half-built tab list)');
    ok(!!$('.yb-help input[aria-label]'), 'lab: the helper search box has a name');
    // sign up so the member pages can be checked too
    await page('#auth/signup', () => $$('.au-card input').length >= 3);
    const inputs = $$('.au-card input[type=text], .au-card input[type=email], .au-card input[type=password]');
    type(inputs[0], 'Access Tester'); type(inputs[1], 'a11y' + Date.now() + '@example.com'); type(inputs[2], 'Hb-' + Math.random().toString(36).slice(2) + '-Kq7');
    const box = $('.au-card input[type=checkbox]'); if (box && !box.checked) box.click();
    $$('.anvil-role-btn-block button').find((b) => /Create account/.test(b.textContent)).click();
    await until(() => location.hash === '#home' && window.UI_READY, 'signed in', 30000);
    // a toast that is fading out measures as low contrast
    await until(() => !$('[data-notify=container], .anvil-notification'), 'the toast to go');
    for (const h of MEMBER) await scan(h);
    await page('#studio/new', () => $$('.sd-pick button[data-new]').length === 3);
    $('.sd-pick button[data-new="pop"]').click();
    await until(() => /^#studio\/./.test(location.hash) && location.hash !== '#studio/new' && window.UI_READY && $$('.sd-sec').length, 'editor', 40000);
    const editorHash = location.hash;
    await scan(editorHash, () => $$('.sd-sec').length);
    ok($$('.sd-sec textarea').every((t) => t.getAttribute('aria-label')) && $$('.sd-sec select').every((s) => s.getAttribute('aria-label')),
      'editor: every lyrics box and section picker has a name');
    // a workshop room: the leader's page with the settings open, the door and the inside
    await page('#rooms', () => $('.wr-new .anvil-role-btn-lg button'));
    $('.wr-new .anvil-role-btn-lg button').click();
    await until(() => /^#rooms\/./.test(location.hash) && window.UI_READY && $('.wr-letters') && $('.wr-letters').textContent, 'a room', 40000);
    $('.wr-set').open = true;
    const code = $('.wr-letters').textContent.replace(' ', '');
    for (const theme of ['light', 'dark']) { window.UI.setTheme(theme); await sleep(900); await axeRun('room leader ' + theme); }
    await scan('#room/' + code, () => vis($('.anvil-role-wr-namebox')));
    type($('input.anvil-role-wr-namebox') || $('.anvil-role-wr-namebox input'), 'Leo');
    $$('.wr-door button').filter(vis).find((b) => /Come in/.test(b.textContent)).click();
    await until(() => vis($('.wr-wait')), 'inside the room');
    for (const theme of ['light', 'dark']) { window.UI.setTheme(theme); await sleep(900); await axeRun('room guest ' + theme); }
    window.UI.setTheme('auto');
    await page(editorHash, () => $$('.sd-sec').length);
    $$('.sd-preview').forEach((d) => { if (/Flow map/.test(d.textContent)) d.open = true; });
    // the editor's dialogs
    type($('.sd-sec textarea'), 'I left the porch light on for you\nand the moths held a meeting about it');
    await until(() => /^Saved/.test($('.sd-save').textContent.trim()), 'saved');
    for (const theme of ['light', 'dark']) { window.UI.setTheme(theme); await sleep(900); await axeRun('flow map ' + theme); }
    window.UI.setTheme('auto');
    for (const name of ['Write together', 'Drafts', 'Record a take', 'Say it', 'More for this song', 'Make a lyric video']) {
      if (name === 'Make a lyric video') { $('.sd-bar .anvil-role-ic-more button').click(); await until(() => vis($('.yb-more')), 'More'); await sleep(500); }
      $$('.sd-bar button, .sd-add button, .yb-more button').find((b) => b.textContent.trim() === name).click();
      if (name === 'Make a lyric video') await until(() => vis($('.yb-video')) && !vis($('.yb-more')), 'video');
      const dlg = () => $$('.dlg-h, .modal h2').find(vis);
      await until(dlg, name);
      await sleep(700);
      for (const theme of ['light', 'dark']) { window.UI.setTheme(theme); await sleep(700); await axeRun('dialog ' + name + ' ' + theme); }
      window.UI.setTheme('auto');
      Array.from(dlg().closest('.ui').querySelectorAll('button')).filter(vis).find((b) => /^(Done|Close|Cancel)$/.test(b.textContent.trim())).click();
      await until(() => !dlg(), name + ' closed');
      await sleep(500);
    }
    await scan(songHash, () => $('.sg-form'));
    log.push(bad.length ? 'PROBLEMS: ' + bad.join(' | ') : 'PASSED');
    return { ok: !bad.length, log: log };
  } catch (e) {
    log.push(String(e && e.message || e));
    return { ok: false, log: log };
  }
})();
