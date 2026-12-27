---
name: yabanana
description: Context, workflow and recipes for Yabanana (folder yabanana-forms), the user's Anvil app built as native Anvil Forms. A song-writing community for rappers, poets and pop writers: lyrics over 12 theory-based beats, dictionary-based rhyme/simile/metaphor helpers, a public Stage with upvotes, reviews, promotions and remixes. Load this before any feature request, bug fix, restyle, content change or deploy for this app.
---

# Yabanana: working on the app

**What it is:** Writers (three communities: Rap, Poetry, Pop) write lyrics in the Studio over one of 12 beats synthesized
in the browser, helped by a pronouncing dictionary (rhymes, syllables, meter) and a hand-written word bank (similes,
metaphors, theme palettes, sparks). No AI: the user wants prepared dictionaries (an LLM may come later). Shared songs go
on the Stage (random songs, open to visitors), where members upvote (saved to their Bunch), review, promote (Spotlight)
and remix them. Charts, writer pages, Beats & theory and a Rhyme lab round it out; admins moderate songs and reports.

**Where it lives:**
- Folder `C:\Users\arkvi\Documents\CLAUDE\yabanana-forms\` = the git clone of **github.com/arkulinskis/yabanana**.
  "git" layout: the folder *is* the Anvil app. Live at https://yabanana.com (Anvil pulls `master`).
- **Native Anvil Forms on `master`** (converted on branch `forms` 2026-11-04, merged by the user; the old JavaScript
  folder `yabanana\` is retired). Deploy = push `master` (apps.json `deploy: master`).
- Made from `APP_MAKER\template-forms`. Anvil's own agent skills describe the same model
  (`APP_MAKER\vendor\anvil-agent-references\skills\client-forms` ...; ANVIL_NOTES.md, "Native Anvil Forms").
- **README.md** lists every feature. Keep it up to date.

**What the user wants:** design direction "Sticker Stage": banana cream background #fff7e0, ink #1d1830, banana yellow
brand #ffc21a, pop pink accent #ff3d7f, scene colours Rap gold #e8a317 / Poetry ink-blue #3e5bd8 / Pop pink #ff3d7f
(dark: #15121f background). Fonts: Bricolage Grotesque (headings), DM Sans (body), Fraunces (lyrics, italic excerpts;
never for user-typed Latvian text: it misdraws macrons). Shapes: 2px ink outlines, hard offset shadows (4px 4px 0), pill
buttons that lift on hover, washi-tape strips on song cards. Appeal to all three communities equally. Homepage = random
songs naming the writer, upvotes for members, upvoted songs saved to the member (the Bunch). Prepared dictionaries, not
an LLM. Claude assumes details and builds; Claude deploys. Mobile-first: every page must fit 390 px. Light and dark.

## Workflow for any change

1. `git pull --ff-only` (Anvil commits "Edited ..." when the user changes something in the IDE; read those commits).
2. Edit: a page's template and Python side by side (`client_code/Pages/X/form_template.html` + `__init__.py`).
3. `python tools/check.py` (no -I) -> **ALL CHECKS PASSED**: Anvil's validator (type-checks every template and Python
   file), JS syntax of the engines, asset hashes (`tools/assets.py`), server tests (tools/testing/test_server.py).
4. `python -I tools/ui_test.py` (Docker Desktop running) -> **ALL UI TESTS PASSED**: the app in the Anvil App Server
   (container `yabanana-dev`, http://localhost:3127) driven by headless Chrome: tools/ui/flow.js (the whole journey:
   visitor pages, join nudge, sign-up, a song from scratch with helper insert + beat picker + share + Perform, review,
   upvote, promote, Bunch, charts, profile, writer page, delete, sign out), phone.js (true 390 px, every page, the
   helper sheet), admin.js, a11y.js (axe WCAG 2.2 AA on every page, light + dark). Server edits need `--restart`.
   `--only flow.js` runs one; `--shots DIR` = every screen, desktop + phone, light + dark, visitor + member: Read them.
5. Commit only your files as arkulinskis with the Co-Authored-By line; push `master`.
   New tables/columns: tell the user to accept the **Schema Mismatch** alert ("The schema of the source code is correct").

## Architecture

```
anvil.yaml               startup: module `startup`; db_schema (unchanged from the JS version); head_html: SEO block,
                         fonts, Prepsto, legal-kit.js, icons.css, app.css, app-kit.js, yb-beats/words/shared/perform.js
client_code/
  startup.py             UI.toast -> state.toast (the engines' messages), legal kit, get_me, router.start()
  router.py              PAGES, NAV (members: Stage/Studio/Charts/Bunch), PUBLIC_NAV (visitors: Stage/Charts/Beats/Rhyme lab),
                         _form(name, args) (#studio -> Studio, #studio/new -> StudioNew, #studio/<id> -> Editor),
                         go / href / link(Link, page, ...) / set_title / open_replacing
  state.py               me(), call(), call_quiet(), toast(), store_get/set (same browser keys as before), a11y helpers
  auth.py                sign in / up / reset / Continue with Google / sign out
  yb.py                  SCENES, MOODS, KINDS, beats() (read from the JS engine), ripeness, confetti, perform,
                         lyrics_html, when_words, on_upvote / upvote_changed (every banana for a song updates together)
  Layouts/Shell          header (menu, Write button, account menu), footer, phone tab bar; refresh(page) also puts
                         `page-<name>` on the frame (.page-landing, .page-studio)
  Pages/                 Landing, Stage (#home), Song, Studio, StudioNew, Editor, Charts, Bunch, Writer, Beats, Lab,
                         Profile, Admin (overview, songs, reports, feedback, users, demo), Auth, Challenge
  Components/            BeatChip, Steps, Upvote, Avatar, SceneBadge, ScenePicker, Rating, Lyrics, Helper
  Items/                 SongCard, FreshRow, ChartRow, StudioSong, SectionEditor, ReviewRow, CritBar, MoreLink,
                         BeatCard, BeatOption, AdminSongRow, ReportRow, FeedbackRow, UserRow, NavLink
  Dialogs/               JoinNudge, ReportSong, BeatPicker, ShareLink
server_code/             Songs, Community, Moderation, Accounts, Admin, DemoData, Feedback, common, SchemaCheck,
                         Challenges (Weekly Bar Challenge), SongLinks (/s/<slug> + /songs.xml),
                         legal_server (kit), seo_routes (kit)
theme/assets/            app.css (tokens + pages + role layer), icons.css (tools/build_icons.py from app-kit.js),
                         app-kit.js, the engines yb-*.js, rhymes.txt + wordbank.json (dictionaries), icons, og-image
```

**The JavaScript engines** (kept as JS because they draw, play sound or search 24,000 words on every keystroke):
- `yb-beats.js`: `YB.BEATS` (12 beats: patterns, chords, theory), the Web Audio synth, `YB.player` (start/stop/toggle,
  step events, stops on every route change), `YB.beatChip` (the ▶ pill; any `[data-play-beat]` button toggles the
  player, caught in the capture phase so a chip in a clickable card never opens the card), `YB.stepsHtml` /
  `YB.lightSteps(root, onlyKey)`.
- `yb-words.js`: `YB.words` (rhymes.txt loader, syllables, stress, perfect/near/multi rhymes, meter, rhyme scheme),
  `YB.bank` (wordbank.json), `YB.helper` (the helper panel; `YB.mountHelper` for Components/Helper), `YB.flowHtml`
  (the Studio flow strip), `YB.checkHtml` (Rhyme lab line checker), `YB.whenWords(cb)`, `YB.target`.
- `yb-shared.js`: `YB.lyricsHtml` (rhyme map), `YB.confetti` / `confettiAt`, `YB.insertAtCaret`, `YB.wordAtCaret`,
  `YB.autosize` (caret offsets are the browser's own UTF-16 positions, so they stay in JS).
- `yb-perform.js`: `YB.perform(song)`: full-screen karaoke over the beat (Space plays, Esc / route change closes).
Python reaches them through `yb.py` (data goes over as JSON: `yb.to_js`). A JS promise returned to Python is awaited
on the spot, so the engines take callbacks instead (`YB.whenWords(cb)`).

**Tables** (`db_schema` in anvil.yaml; all `client: none`): `users` (+ display_name, is_admin, is_demo, last_seen,
legal_*, scene, bio), `app_settings`, `feedback`, `songs` (owner, title, scene, mood, beat, bpm, bars_per_line,
sections = [{kind, text}], status draft|published, created/updated/published, upvotes, review_count, rating (cached:
Songs.recount), featured, hidden, remix_of, is_demo), `upvotes` (the Bunch), `reviews` (r1-r3, text, fav_line),
`promotions`, `reports`, `challenge_entries` (song, user, week "2026-W47", created, is_demo). Added 2026-11-20:
`songs.ask` (the writer's question) and `reviews.rework_line`, read with `C.col` and written with `C.set_col`, and the
`challenge_entries` table reached through `C.table(...)`, so the live app keeps working until the user accepts the
Schema Mismatch alert.

## The 2026-11-20 features (where they live)

- **Weekly Bar Challenge** (`server_code/Challenges.py`): 16 challenges in `CHALLENGES` (title, rule, spark, lines, a
  `check` the Studio runs, a beat per scene). Weeks are ISO weeks in UTC; week 1 = the week the feature first ran
  (app setting `challenge_epoch`), so the first live week is always `CHALLENGES[0]` "Flip it: GLASS", the prompt the
  demo entries (`DemoData.CHALLENGE_SONGS`, loaded by `load_challenge`, or by `Challenges.ensure_demo` for an app whose
  demo loaded earlier) were written for. Pin a challenge to a week with the app setting `challenge_override` =
  `{"2026-W48": "keys"}`. One entry per member per week (`start_challenge_song` returns the same draft); an entry counts
  once shared before the week ends; ranking = bananas created before week end + 7 days, then rating. Client:
  `client_code/challenge.py` (take), `Components/ChallengeBanner` (Stage, Studio), the 4th card on `Pages/StudioNew`,
  `Pages/Challenge` + `Items/ChallengeWeek`, `ChartRow` period "challenge". The editor's rule note and live checks:
  `YB.challengeHtml` in yb-words.js; a syllable rule also retargets the flow strip (`YB.flowHtml(..., target)`).
  **New challenge:** append to `CHALLENGES` (never reorder: the rotation is by position), with a `check` kind that
  `YB.challengeHtml` knows (word/times, syll, words, mono, start, bookend, ban, colour, end).
- **Lyric cards + song links:** `Dialogs/ShareSong` (+ `Items/CardLine`) draws with `theme/assets/yb-card.js`
  (`YB.card.render/save/share/canShare`; lyrics in Fraunces only when all text is Latin-1). `server_code/SongLinks.py`
  serves `/s/<slug>` (slug = row id without brackets, comma -> "-"; public songs only, else a 404 that never says a
  draft exists) with og/twitter tags, MusicComposition JSON-LD and the lyrics as text, then `location.replace` to
  `#song/<id>`; `/songs.xml` lists shared songs. It's kept out of `seo_routes.py` (the SEO kit rewrites that file).
  `yb.song_link(id)` builds the link. `get_song` returns `fav_counts` (the card starts on the most-picked line).
- **Feedback loop:** `songs.ask` (Editor "Ask your reviewers", pinned on the song page), `reviews.rework_line`
  (validated against the song's lines like `fav_line`), the Stage's `lonely` rail (`Songs.lonely_songs`: unreviewed,
  never the caller's, recent reviewers first; `#song/<id>/review` scrolls to the form), and the Studio's "New since your
  last visit" (`Songs.my_activity(since)`, events on MY songs by OTHER people, max 20, since clamped to 60 days; the
  browser keeps `activitySeen`).

## The December 2026 round (branch `new-dawn`)

- **Saving merges, it never overwrites.** `save_song(song_id, data, base)` gets the words the browser started from; `Merge.py`
  merges line by line inside one transaction (both versions stay when two people changed the same line) and answers with the
  `desk` (words, settings, `rev`). `Pages/Editor` keeps `_base` / `_meta`, sends only changed settings, and lays the answer over
  what was typed meanwhile (`YB.together.rebase` in yb-together.js; the cursor stays). Unsaved words also sit in the browser
  (`_keep_copy`). Every section has an `id`; `by` = the writer of each line ("" = the owner). Change Merge.py only with its
  fuzz test in test_server.py.
- **Write together** (`Together.py`, `Dialogs/Together`, `Pages/Join` = `#join/<code>`): an invite link works once. Editors ask
  `together_sync` every 3 s (9 s when quiet, never in a hidden tab, never without a co-writer or an open link). Only the owner
  shares, deletes, invites. Names: `song_dict["with"]`. "Is it my own song?" = `Songs.wrote`, never `owner ==`.
- **Drafts** (`Drafts.py`, `Dialogs/Drafts`): dated copies, 12 or 200 per song. Wording rule: a dated draft is supporting
  evidence, NOT a copyright registration; never promise protection.
- **Takes** (yb-takes.js, `Dialogs/Takes`): recordings stay in the browser (IndexedDB), never uploaded.
- **Verse machine** (yb-nd.js `YB.machine`, `Components/Machine`, on ND.stage from nd-stage.js): syllables = pads, rhymes = cables,
  plays the beat. Landing (made-up examples only, never real lyrics; first scene random), Editor, Song page (button).
- **Bin** (status "trash", 30 days), **Download everything** (`export_songs`), **Follow** (`Follows.py`, Stage rail).
- **Lifetime $9** (`lifetime_config.py`; off until the App Secret `stripe_secret_key`): more drafts, more co-writers. Bananas,
  rankings and the Spotlight are never for sale. Reading, restoring and downloading your own words is never locked.
- New tables: `song_versions`, `song_writers`, `follows`, `lifetime_purchases`; columns `songs.co / invite / rev`.

### Round 2 of `new-dawn` (the ten board ideas, 2026-12-26)

- **TransactionConflict must never be swallowed**: `C.col` / `C.set_col` / `C.row_by_id` re-raise it, and writes that can meet go through
  `C.again(fn, *args)` (8 tries). Read rows again inside the transaction with `get_by_id`.
- **Workshop rooms** (`Rooms.py`, `WordFilter.py`; `Pages/Rooms`, `Pages/RoomLead` = `#rooms/<id>`, `Pages/Room` = `#room/<code>`,
  `Components/RoomForm`, yb-room.js): lobby -> writing -> review -> show -> closed, decided by the server. Guests have no account: a random
  pass in their browser, only its hash in `room_people`. The leader's page never shows verse texts during lobby, writing or show
  unless asked (projector!). Never add: guest emails, recordings, chat, a way onto the Stage. Safety settings stay free. Erasing happens when
  somebody opens the app (`Rooms.purge` in `get_me`): there is no background job, say so in texts.
- **WordFilter**: whole words only. A new word goes through the "harmless words" test in test_server.py (assassin, Scunthorpe, p'tits).
- **Verse for a friend** (`Friend.py`, `Pages/Verse`, a part of `Dialogs/Together`): a friend's lines carry `by = "guest:<name>"` or `"guest:"`.
- **Language**: `YB.words.setLang`; `router.show` resets it to English before each page, a page with somebody's words sets it from
  `songs.lang` or `YB.words.langOf`. French engine yb-fr.js + rhymes-fr.txt (built by tools/build_french.py from Lexique 3.83, CC BY-SA 4.0:
  keep the credit and lexique-license.txt) + slang-fr.json (our own). Test: `node tools/testing/test_french.js`.
- **Flow map** yb-flow.js · **Say it** yb-voice.js, `Dialogs/SayIt` (Whisper on the device; browser recognition only after the tick) · **Lyric video**
  yb-video.js, `Dialogs/LyricVideo` · **Redo one bar / speed** in yb-takes.js (`punch`, `bars`, `play(id, cb, speed)`).
- **Mood packs**: `pack` on a beat in yb-beats.js + `YB.PACKS`, and `PACKS` / `PAID_PACKS` in Songs.py. Listening is always free; `save_song`
  keeps the words and answers `beat_locked` when a paid beat is refused.
- **Leader pack** $29 once (`lifetime_config.LEADER*`, `Lifetime.leader`, `lifetime.leader_offer()`): includes the $9; `lifetime_purchases.product`.
- New tables: `rooms`, `room_people`, `friend_verses`; columns `songs.lang`, `lifetime_purchases.product`.

## How things are done here

The template-forms rules apply (one Form per page with the Shell layout, RepeatingPanel + `Items/` for lists, `Dialogs/`
+ `alert(..., role="app-dialog")`, Labels for changing text, Buttons with roles, `state.call` for server calls). Yabanana
specifics, learned in the conversion:
- **Links to app pages: `router.link(self.x_link, "song", id)`**, never `link.url = ...` alone: an Anvil Link with a url
  gets `target="_blank"` and opens a new tab. flow.js checks no `#...` link has a target.
- **Song cards open on a click anywhere**: SongCard listens on its root node in Python (`anvil:on-dom:` on a template's
  ROOT element isn't wired up on the App Server). Read text selection with `getSelection().toString()`, not `str()`.
- **Read `event.currentTarget` before any server call** (the browser clears it while Python waits).
- **Item timers** (SectionEditor's caret/flow `setTimeout`s) can fire after a redraw removed the item: `self.parent` is
  then None (`_tell` checks).
- **Labels' text follows the Label's role**: app.css makes `.anvil-label > .anvil-label-text` inherit font, colour and
  alignment, so old rules aimed at plain `<span>`s (`.sg-nums span`) can't shrink a number. Anvil also writes
  `text-align: left` on every Label/Link; app.css lets them follow the container.
- Grids around lists go on the panel's role: `.anvil-role-yb-cards > div`, `st-rail`, `st-fresh`, `ch-list`, `bt-grid`.
- Toggle groups (`.ui-seg`, `.yb-scenes-pick`, the helper's tabs and chips) get aria-pressed from the "on" class
  (TOGGLES in app-kit.js). Avatar initials take their colour from the avatar's own scene class, not the card's.

## Recipes

- **New page:** `Pages/X` (template with `<anvil-form layout="Yabanana.Layouts.Shell">` + `__init__.py` taking `args`),
  register it in router.py (`PAGES`, `_form`, NAV/PUBLIC_NAV if needed), add its address to tools/ui/phone.js and
  a11y.js, its journey to flow.js.
- **New server function:** in a server module + tests in tools/testing/test_server.py (happy path, bad input, someone not
  allowed; public ones in `PUBLIC`). Return `C.ok(...)` / `C.fail("...")`, never emails.
- **New table or column:** `db_schema` in anvil.yaml, then the Schema Mismatch step. Personal data -> the legal kit.
- **New beat:** an entry in `BEATS` in theme/assets/yb-beats.js AND its key + default BPM in `BEATS` in
  server_code/Songs.py (save_song rejects unknown keys). Poetry beats: `poetic: true`, and the key in `POETIC` in
  yb-words.js for meter checking. `python tools/assets.py`.
- **More similes / metaphors / themes / sparks:** theme/assets/wordbank.json, then bump `DATA_V` in yb-words.js.
- **Rebuild the rhyme dictionary:** old folder's tools/build_words.py (download links inside) writes rhymes.txt; copy it
  to theme/assets, bump `DATA_V`.
- **Review criteria:** `CRITERIA` in Songs.py. **Counts on songs** are cached: `Songs.recount(song)` after changes.
- **Demo content:** DemoData.py (`is_demo=True`, `DEMO_TABLES`, children first). get_stage / shuffle / get_charts call
  `DemoData.ensure_loaded()`, so the first visitor sees demo songs.
- **Restyle:** tokens at the top of app.css (light and dark blocks), fonts in head_html, the spinner in theme.css,
  `LEGAL_THEME` in startup.py. **Icon:** theme/assets/icon.svg, `python -I tools/make_icons.py`, `python tools/assets.py`.
- **App icon set (UI.ICONS in app-kit.js):** add one, `python tools/build_icons.py` (assets.py runs it).

## Gotchas

- `python -I` hides PyYAML: check.py and assets.py run without `-I`; ui_test.py with `-I`.
- Never write Anvil's theme-colour token pattern (percent, `color:`, name, percent) in theme.css.
- Headless Chrome needs `--autoplay-policy=no-user-gesture-required` for the beat player (drive.mjs has it).
- The local App Server 1.18 lags hosted Anvil (anvil-dropzone wrappers, notification markup): test on the user's Anvil
  link of the branch too for big changes.
- Admins: the App Secret `admin_emails` lists addresses, and only a PROVEN one is promoted (Google sign-in, or a
  confirmed email: confirmation is off, so a password sign-up with the admin's address is never promoted). Ticking
  `is_admin` in the users table works too. Locally the App Server gets `--secret admin_emails=admin@example.com`.
- Never name a Form attribute `style`, `size` or similar: templated Forms already have some (`self.style` is a Style
  object; ShareSong uses `card_style` / `card_size`). Skulpt also failed on a `lambda` that read an annotated local
  (`favs: dict = ...; max(favs, key=lambda k: favs[k])`): use a loop.

## Privacy & Terms (legal kit)

From `C:/Users/arkvi/Documents/CLAUDE/APP_MAKER/legal-kit`: change `apps/yabanana.json`, then there
`python -I build.py yabanana && python -I install.py yabanana`, then `python tools/assets.py` and deploy. Sign-up keeps the tick box (`legal.consent_field()` in Pages/Auth).
Feedback = Prepsto only ("Submit feedback", code gncbgnf).
