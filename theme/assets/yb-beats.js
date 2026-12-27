/* yb-beats.js: the beats (12 + the mood packs, YB.PACKS) and the sound engine (Web Audio: every drum and chord is synthesized live, no audio files).
   YB.BEATS (definitions + the theory behind each), YB.beat(key), YB.player (start/stop/toggle, step events),
   YB.beatChip (the play button the BeatChip component draws), YB.stepsHtml / YB.lightSteps (step lights).
   Moved unchanged from the old web/pages/_beats.html. Server keys must match BEATS in server_code/Songs.py. */
(function () {
  'use strict';
  var YB = window.YB = window.YB || {};

  /* ---------------------------------------------------------------- the beats
     steps: steps per bar; per: steps per beat (4 = 16ths, 2 = 8ths, 3 = triplets); swing 0..0.35.
     Drum strings: one char per step ('x' hit, 'X' accent, 'o' open hat, 'r' roll, '.' rest); a string 2 bars long alternates.
     chords: one per bar (cycled); keys: 'keys' stabs on chordPat, 'pad' held, 'pluck', 'arp' (one note per hit).
     bass: hits on bassPat at the bar's root ('X' = octave up); bassType '808' or 'synth'.
     target: syllables per LINE at the default bars per line (lines). */
  var BEATS = [
    { key: 'boombap', name: 'Boom Bap', scene: 'rap', bpm: 90, steps: 16, per: 4, swing: .16, lines: 1, target: [10, 16],
      kick: 'x......x..x.....', snare: '....x.......x...', hat: 'x.x.x.x.x.x.x.xo', chords: ['Am7', 'Dm7', 'Fmaj7', 'E7'], keys: 'keys', chordPat: 'x.........x.....',
      bass: 'x......x..x.....', bassType: 'synth',
      feel: 'Dusty, head-nodding, built for storytelling.',
      meter: 'BOOM . . bap . . BOOM-BOOM bap',
      theory: 'Hip-hop\'s backbone: kick on 1, snare on 2 and 4, with a lazy swing on the hi-hats. One line per bar, and the last syllable of the line lands on (or just before) the snare on 4. Ten to sixteen syllables per bar is the classic pocket.',
      tryLine: 'Fourth floor walk-up, radiator banging out a backbeat' },
    { key: 'trap', name: 'Trap 140', scene: 'rap', bpm: 140, steps: 16, per: 4, swing: 0, lines: 1, target: [12, 20],
      kick: 'x......x..x.....x.....x...x..x..', snare: '........x...............x.......', hat: 'x.x.x.x.x.xrx.x.x.x.x.x.rrx.x.x.', chords: ['Cm', 'Ab', 'Eb', 'Bb'], keys: 'pad',
      bass: 'x......x..x.....', bassType: '808',
      feel: 'Rolling hi-hats, booming 808, half-time snare.',
      meter: 'ta-ka-ta-ka (triplet flows over half time)',
      theory: 'Fast tempo, slow feel: the snare hits once per bar (beat 3), so the bar feels half as fast as the hi-hats. That space invites triplet flows: three syllables per beat ("Mi-gos flow"). Hi-hat rolls mark the end of a phrase.',
      tryLine: 'Counting hi-hats like they\'re sheep but I never get to sleep' },
    { key: 'drill', name: 'Drill', scene: 'rap', bpm: 142, steps: 16, per: 4, swing: 0, lines: 1, target: [10, 16],
      kick: 'x.....x...x.....x.......x.x.....', snare: '........x..x............x.......', hat: 'x..x..x.x..x.x..x..x..x.x..x.xr.', chords: ['Gm', 'Eb', 'Cm', 'D'], keys: 'pad',
      bass: 'x.....x...x.....', bassType: '808',
      feel: 'Dark, sliding 808s, off-beat snares.',
      meter: 'DUM . . da-DUM . da . (syncopated)',
      theory: 'Drill moves the snare off the grid (beat 3 and the "e" of 3) and lets the hats skip in triplets. Lines get choppy and punchy: short phrases, hard stops, room for ad-libs. Minor chords with a raised 7th (the D) give the eerie pull.',
      tryLine: 'Took the stairs \'cause the elevator never came' },
    { key: 'lofi', name: 'Lo-fi Rain', scene: 'rap', bpm: 78, steps: 16, per: 4, swing: .3, lines: 1, target: [8, 14], crackle: true,
      kick: 'x.......x.x.....', snare: '....x.......x...', hat: 'x.xxx.x.x.xxx.x.', chords: ['Fmaj7', 'Em7', 'Dm7', 'Cmaj7'], keys: 'keys', chordPat: 'x.......x.......',
      bass: 'x.......x.x.....', bassType: 'synth',
      feel: 'Warm, swung, a little sleepy. Vinyl crackle included.',
      meter: 'laid-back, behind the beat',
      theory: 'Major-seventh chords walking down (IV-iii-ii-I in C) give that sunny-sad lo-fi colour. Heavy swing means the off-beats arrive late: deliver your words a hair behind the beat and leave space between lines.',
      tryLine: 'Rain on the corner store, the neon says it\'s open' },
    { key: 'fourfloor', name: 'Four on the Floor', scene: 'pop', bpm: 120, steps: 16, per: 4, swing: 0, lines: 1, target: [6, 12],
      kick: 'x...x...x...x...', snare: '....x.......x...', clap: '....x.......x...', hat: '..o...o...o...o.', chords: ['C', 'G', 'Am', 'F'], keys: 'pluck', chordPat: 'x..x..x.x..x..x.',
      bass: '..x...x...x...x.', bassType: 'synth',
      feel: 'Kick on every beat, made for dancing.',
      meter: 'ONE two THREE four',
      theory: 'The "four-chord song": I-V-vi-IV (C, G, Am, F) under a kick on every beat. Pop melodies love short lines (6 to 12 syllables), repeated hooks, and open vowels (ooh, ay, oh) on the long notes. Put the title in the chorus, at least twice.',
      tryLine: 'There\'s glitter in the gutter, there\'s a bassline in the rain' },
    { key: 'ballad', name: 'Piano Ballad', scene: 'pop', bpm: 72, steps: 16, per: 4, swing: 0, lines: 1, target: [5, 10],
      kick: 'x.......x.......', snare: '', rim: '....x.......x...', hat: '', chords: ['Am', 'F', 'C', 'G'], keys: 'arp', chordPat: 'x.x.x.x.x.x.x.x.',
      bass: 'x.......x.......', bassType: 'synth',
      feel: 'Slow, open, room to hold a note.',
      meter: 'one . . . two . . . (long notes)',
      theory: 'vi-IV-I-V (Am, F, C, G) is the sad-hopeful turn behind countless ballads. At a slow tempo, fewer syllables land harder: five to ten per bar, with the emotional word on the downbeat. Leave the last bar of a section empty so the song can breathe.',
      tryLine: 'Three little dots like footsteps on the phone' },
    { key: 'dembow', name: 'Dembow', scene: 'pop', bpm: 96, steps: 16, per: 4, swing: 0, lines: 1, target: [8, 14],
      kick: 'x...x...x...x...', snare: '...x..x....x..x.', hat: 'x.x.x.x.x.x.x.x.', chords: ['Am', 'F', 'C', 'G'], keys: 'pluck', chordPat: 'x.......x.......',
      bass: 'x...x...x...x...', bassType: '808',
      feel: 'The reggaeton heartbeat: boom-ch-boom-chick.',
      meter: 'BOOM-ch-BOOM-chick',
      theory: 'Dembow is a tresillo (3+3+2) on the snare over a steady kick. It pulls words into a bouncing 3-3-2 shape, so phrases that group syllables in threes ride it perfectly. Repetition is a feature: chant-like hooks win.',
      tryLine: 'Muévelo, muévelo, the whole street\'s in motion' },
    { key: 'disco', name: 'Disco Strut', scene: 'pop', bpm: 116, steps: 16, per: 4, swing: 0, lines: 1, target: [8, 12],
      kick: 'x...x...x...x...', clap: '....x.......x...', hat: 'xxoxxxoxxxoxxxox', chords: ['Dm7', 'G7', 'Cmaj7', 'Am7'], keys: 'keys', chordPat: '..x...x...x...x.',
      bass: 'x.X.x.X.x.X.x.X.', bassType: 'synth',
      feel: 'Octave bass, open hats, mirror ball.',
      meter: 'ONE-and TWO-and (octave bounce)',
      theory: 'ii-V-I-vi in C (Dm7, G7, Cmaj7, Am7) borrowed from jazz, with an octave-jumping bass and open hats on the off-beats. Syncopated chord stabs leave gaps: fill them with call-and-response lines.',
      tryLine: 'Under the banana moon we move a little slower' },
    { key: 'iambic', name: 'Iambic Heartbeat', scene: 'poetry', bpm: 96, steps: 10, per: 2, swing: 0, lines: 1, target: [10, 10], beatsPerBar: 5, poetic: true,
      kick: '.x.x.x.x.x', tick: 'x.x.x.x.x.', chords: ['D', 'Bm', 'G', 'A'], keys: 'pad',
      feel: 'da-DUM five times: the sound of a sonnet.',
      meter: 'da-DUM da-DUM da-DUM da-DUM da-DUM',
      theory: 'Iambic pentameter: five iambs (unstressed-STRESSED) per line, ten syllables. Each bar here is one line: soft ticks for the unstressed syllables, a heartbeat for the stressed ones. Shakespeare\'s sonnets, Wordsworth, half of English poetry walk at this pace.',
      tryLine: 'I hold the hands of strangers until dawn' },
    { key: 'trochaic', name: 'Trochaic March', scene: 'poetry', bpm: 104, steps: 8, per: 2, swing: 0, lines: 1, target: [7, 8], poetic: true,
      kick: 'x.x.x.x.', tick: '.x.x.x.x', chords: ['Em', 'Em', 'C', 'D'], keys: 'pad',
      feel: 'DUM-da four times: spells, nursery rhymes, marches.',
      meter: 'DUM-da DUM-da DUM-da DUM-(da)',
      theory: 'Trochaic tetrameter: four trochees (STRESSED-unstressed), often with the last soft syllable dropped, so 7 or 8 syllables. It sounds like a chant or a spell ("Double, double, toil and trouble"). Starting every line on a strong beat makes it insistent.',
      tryLine: 'Tell the owls the house is sleeping' },
    { key: 'dactyl', name: 'Dactyl Waltz', scene: 'poetry', bpm: 92, steps: 6, per: 3, swing: 0, lines: 2, target: [11, 12], poetic: true,
      kick: 'x..x..', tick: '.xx.xx', chords: ['G', 'Em', 'C', 'D'], keys: 'keys', chordPat: 'x.....',
      feel: 'DUM-da-da, rolling like a waltz or a wave.',
      meter: 'DUM-da-da DUM-da-da DUM-da-da DUM-da',
      theory: 'Dactyls (STRESSED-unstressed-unstressed) roll in threes, like a waltz. Here a 6/8 bar holds two of them, and a line of four dactyls (dactylic tetrameter) spans two bars, often ending short: "Lanterns go drifting out over the harbor."',
      tryLine: 'Lanterns go drifting out over the harbor' },
    { key: 'anapest', name: 'Anapest Gallop', scene: 'poetry', bpm: 100, steps: 12, per: 3, swing: 0, lines: 1, target: [11, 12], poetic: true,
      kick: '..x..x..x..x', tick: 'xx.xx.xx.xx.', chords: ['C', 'Am', 'F', 'G'], keys: 'pluck', chordPat: 'x.....x.....',
      feel: 'da-da-DUM, galloping: limericks and bedtime stories.',
      meter: 'da-da-DUM da-da-DUM da-da-DUM da-da-DUM',
      theory: 'Anapests (unstressed-unstressed-STRESSED) gallop forward: "\'Twas the night before Christmas" rides them. Four anapests make twelve syllables per line, one bar here, each foot a triplet ending on the kick. Great for comic and narrative verse.',
      tryLine: 'There\'s a cat on the roof who collects every moon' },

    /* ---- mood packs (YB.PACKS): four beats each, written for Yabanana and played by the synth below, no samples */
    { key: 'nightbus', pack: 'after', name: 'Night Bus', scene: 'rap', bpm: 84, steps: 16, per: 4, swing: .24, lines: 1, target: [9, 15], crackle: true,
      kick: 'x.....x...x.....x.....x..x......', snare: '....x.......x...', hat: 'x.x.x.xxx.x.x.x.', chords: ['Dm9', 'Bbmaj7', 'Gm7', 'Am7'], keys: 'bell', chordPat: 'x.....x...x.....',
      bass: 'x.....x...5.....', bassType: 'synth', feel: 'Empty seats, wet windows, a slow head-nod.', meter: 'boom . . bap . . boom bap',
      theory: 'A minor ninth chord leaves a note hanging, so the loop never quite settles. The second kick comes early: start your line on it and you sound a step ahead of the bus.', tryLine: 'Last stop lights and nobody pulls the cord' },
    { key: 'velvet', pack: 'after', name: 'Velvet Two-Step', scene: 'pop', bpm: 98, steps: 16, per: 4, swing: .2, lines: 1, target: [7, 12],
      kick: 'x.........x.....', clap: '....x.......x...', hat: 'x.xxx.x.x.xxx.xo', shaker: '..x...x...x...x.', chords: ['Ebmaj7', 'Dm7', 'Cm7', 'Bbmaj7'], keys: 'organ', chordPat: 'x..x......x.....',
      bass: 'x..x....5.x...X.', bassType: 'synth', feel: 'Soft organ, skipping hats, close to the mic.', meter: 'ONE . . and . THREE-and',
      theory: 'Four chords step down one at a time, so the music sighs by itself. Kick on 1 and just after 3 leaves a hole in the middle: put the important word there.', tryLine: 'You left your voice on the edge of my cup' },
    { key: 'rooftop', pack: 'after', name: 'Rooftop Upright', scene: 'rap', bpm: 92, steps: 16, per: 4, swing: .3, lines: 1, target: [10, 16],
      kick: 'x.......x..x....', rim: '....x.......x..x', hat: 'x..xx..xx..xx..x', chords: ['Gm7', 'C7', 'Fmaj7', 'Dm7'], keys: 'keys', chordPat: '...x......x.....',
      bass: 'x...3...5...7...', bassType: 'pluck', feel: 'A walking bass, brushes and city air.', meter: 'walk walk walk walk',
      theory: 'The bass plays every beat (root, third, fifth, seventh) and carries the pulse, so the drums can relax. Talk across it: long sentences sit better than short punches.', tryLine: 'Counting water towers like they owe me a view' },
    { key: 'candle', pack: 'after', name: 'Candle in Six', scene: 'poetry', bpm: 58, steps: 12, per: 3, swing: 0, lines: 1, target: [8, 12],
      kick: 'x.....x.....', rim: '...x.....x..', shaker: 'x.xx.xx.xx.x', chords: ['F', 'Am', 'Dm', 'Bb'], keys: 'arp', chordPat: 'xxxxxxxxxxxx',
      bass: 'x.....5.....', bassType: 'synth', feel: 'Slow and rocking, made for one voice.', meter: 'ONE-two-three FOUR-five-six',
      theory: 'Twelve small steps in groups of three make a rocking bar. Words with a soft middle (lantern, harbour, remember) fall into it by themselves.', tryLine: 'My mother kept the summer in a jar' },

    { key: 'sunbounce', pack: 'block', name: 'Sun Bounce', scene: 'pop', bpm: 104, steps: 16, per: 4, swing: .06, lines: 1, target: [7, 13],
      kick: 'x...x...x...x...', rim: 'x..x..x...x.x...', shaker: 'x.xxx.xxx.xxx.xx', chords: ['F', 'Bb', 'C', 'Bb'], keys: 'marimba', chordPat: 'x..x..x..x..x.x.',
      bass: 'x..x..x.....5.X.', bassType: 'synth', feel: 'Wooden keys, bright clicks, windows down.', meter: 'three-three-four-two-four',
      theory: 'The clicks play a clave: five hits spread unevenly over the bar. Sing on them, not on the kick, and even a plain line starts to dance.', tryLine: 'Everybody on the stairs knows the second part' },
    { key: 'brasslane', pack: 'block', name: 'Organ Lane', scene: 'rap', bpm: 96, steps: 16, per: 4, swing: .14, lines: 1, target: [10, 16],
      kick: 'x..x......x.....x..x..x...x.....', snare: '....x.......x...', clap: '....x.......x...', hat: 'x.x.x.x.x.x.x.x.', chords: ['E7', 'E7', 'A7', 'B7'], keys: 'organ', chordPat: 'x..x..x.........',
      bass: 'x..x....5.7.....', bassType: 'synth', feel: 'Loud organ stabs and a parade of claps.', meter: 'BAM . . BAM . . BAM',
      theory: 'Three stabs, then half a bar of nothing: call, then room for an answer. Rap into the gap and let the crowd have the stabs.', tryLine: 'Whole block out, somebody tell the band' },
    { key: 'skatefunk', pack: 'block', name: 'Skate Funk', scene: 'pop', bpm: 112, steps: 16, per: 4, swing: .1, lines: 1, target: [8, 13],
      kick: 'x.....x.x.......', snare: '....x..x....x...', hat: 'x.x.xxx.x.x.xxxo', chords: ['Am7', 'Am7', 'D7', 'Em7'], keys: 'pluck', chordPat: '..x..x....x..x..',
      bass: 'x.x5..X.x..7.5..', bassType: 'pluck', feel: 'A bass that talks back.', meter: 'ONE . . . and-a TWO',
      theory: 'Everything lands hard on the ONE, then scatters. Start each line on the ONE as well and you can wander for the rest of the bar without getting lost.', tryLine: 'Knees taped up and the pavement still sings' },
    { key: 'jumprope', pack: 'block', name: 'Double Rope', scene: 'rap', bpm: 126, steps: 16, per: 4, swing: 0, lines: 1, target: [8, 14],
      kick: 'x.....x.x.....x.', clap: '....x..x.x..x...', shaker: 'x.x.x.x.x.x.x.x.', chords: ['C', 'C', 'F', 'G'], keys: 'marimba', chordPat: 'x...x.....x.....',
      bass: 'x.....x.x.......', bassType: '808', feel: 'Hand claps, a chant, two ropes turning.', meter: 'clap . . clap . clap . . clap',
      theory: 'A schoolyard clap pattern. Short lines that repeat a word win here, because everyone can join in the second time.', tryLine: 'Turn it, turn it, don\'t you let it touch the ground' },

    { key: 'undertow', pack: 'thunder', name: 'Undertow', scene: 'rap', bpm: 136, steps: 16, per: 4, swing: 0, lines: 1, target: [12, 20],
      kick: 'x.........x.....x.....x...x.....', snare: '........x.......', hat: 'x.x.x.xrx.x.x.x.x.xrx.x.x.xrrrx.', chords: ['Fm', 'Fm', 'Db', 'C'], keys: 'pad',
      bass: 'x.........x...5.', bassType: '808', feel: 'Deep water, half time, very little light.', meter: 'BOOM . . . . CRACK',
      theory: 'One snare per bar and a bass that keeps ringing. There is a lot of room, so silence works as well as speed: try stopping one beat early.', tryLine: 'Smile on the surface and a mile underneath' },
    { key: 'ironworks', pack: 'thunder', name: 'Ironworks', scene: 'rap', bpm: 148, steps: 16, per: 4, swing: 0, lines: 1, target: [10, 17],
      kick: 'x..x..x.x..x....', snare: '........x......x', tom: '............x.xx', rim: 'x...x...x...x...', chords: ['Bm', 'Bm', 'G', 'F#'], keys: 'organ', chordPat: 'x...............',
      bass: 'x..x..x.x..x....', bassType: '808', feel: 'Metal, sparks, a machine that does not stop.', meter: 'dum-dum-dum dum-dum CRACK',
      theory: 'The kick runs in threes against a steady click in fours. Lock your syllables to one of the two and stay there. Switching halfway is the trick to save for last.', tryLine: 'Clock in, clock out, the hammer knows my name' },
    { key: 'wolfmoon', pack: 'thunder', name: 'Wolf Moon', scene: 'poetry', bpm: 76, steps: 16, per: 4, swing: 0, lines: 1, target: [8, 13],
      kick: 'x.......x.......', tom: '......x..x....x.', shaker: '....x.......x...', chords: ['Dm', 'Dm', 'Bb', 'Am'], keys: 'pad',
      bass: 'x...............', bassType: 'synth', feel: 'Low drums far away, one long chord.', meter: 'DUM . . . DUM . . .',
      theory: 'Hardly any rhythm, so your stresses are the drums. Read a line aloud, find the two loudest words and drop them on the two big hits.', tryLine: 'The forest counts us each time we come home' },
    { key: 'lastlight', pack: 'thunder', name: 'Last Light', scene: 'pop', bpm: 88, steps: 16, per: 4, swing: 0, lines: 1, target: [6, 11],
      kick: 'x.......x.x.....', snare: '....x.......x...', tom: '..............xx', hat: 'x...x...x...x...', chords: ['Em', 'C', 'Am', 'B7'], keys: 'arp', chordPat: 'x.x.x.x.x.x.x.x.',
      bass: 'x.......x.x.....', bassType: 'synth', feel: 'Dark keys, big drums, a chorus on its way.', meter: 'ONE . two . THREE-and four',
      theory: 'The B7 at the end leans hard back to the start, so the last line of every four gets the most weight. Put your title there.', tryLine: 'If this is the end then turn the engine on' }
  ];
  /* Four beats at a time. free: everyone; the others are part of lifetime access (the server checks: Songs.PACK_BEATS). */
  YB.PACKS = [
    { key: 'after', name: 'After Hours', mood: 'Dreamy, nostalgic', free: true },
    { key: 'block', name: 'Block Party', mood: 'Playful, hype', free: false },
    { key: 'thunder', name: 'Thunder', mood: 'Dark, defiant', free: false }];
  var BY = {};
  BEATS.forEach(function (b) { BY[b.key] = b; b.beatsPerBar = b.beatsPerBar || b.steps / b.per; });
  YB.BEATS = BEATS;
  YB.beat = function (key) { return BY[key] || BY.boombap; };

  /* ---------------------------------------------------------------- notes + chords */
  var NOTE = { C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11 };
  var QUAL = { '': [0, 4, 7], m: [0, 3, 7], '7': [0, 4, 7, 10], m7: [0, 3, 7, 10], m9: [0, 3, 7, 10, 14], maj7: [0, 4, 7, 11], sus2: [0, 2, 7], sus4: [0, 5, 7] };
  function chord(name) {
    var m = /^([A-G][b#]?)(.*)$/.exec(name) || [0, 'C', ''];
    var root = NOTE[m[1]], ints = QUAL[m[2]] || QUAL[''];
    var base = 48 + root + (root < 4 ? 12 : 0);
    return { root: root, notes: ints.map(function (i) { return base + i; }) };
  }
  function hz(midi) { return 440 * Math.pow(2, (midi - 69) / 12); }

  /* ---------------------------------------------------------------- the synth */
  var A = null;
  function audio() {
    if (!A) {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      var ctx = new Ctx(), comp = ctx.createDynamicsCompressor(), master = ctx.createGain();
      comp.threshold.value = -14; comp.ratio.value = 4;
      master.gain.value = UI.store.get('volume', 0.8);
      var trim = ctx.createGain(); master.connect(trim); trim.connect(comp); comp.connect(ctx.destination);
      var buf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate), d = buf.getChannelData(0);
      for (var i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      A = { ctx: ctx, master: master, trim: trim, noise: buf };
    }
    if (A.ctx.state === 'suspended') A.ctx.resume();
    return A;
  }
  function env(g, t, peak, attack, decay) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(Math.max(peak, 0.0002), t + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, t + attack + decay);
  }
  function osc(type, f, t, dur, peak, attack, dest) {
    var o = A.ctx.createOscillator(), g = A.ctx.createGain();
    o.type = type; o.frequency.setValueAtTime(f, t);
    env(g, t, peak, attack || 0.005, dur);
    o.connect(g); g.connect(dest || A.master);
    o.start(t); o.stop(t + (attack || 0.005) + dur + 0.05);
    return o;
  }
  function noise(t, dur, peak, filter, freq, q) {
    var s = A.ctx.createBufferSource(), f = A.ctx.createBiquadFilter(), g = A.ctx.createGain();
    s.buffer = A.noise; f.type = filter; f.frequency.value = freq; if (q) f.Q.value = q;
    env(g, t, peak, 0.002, dur);
    s.connect(f); f.connect(g); g.connect(A.master);
    s.start(t, Math.random() * 0.5); s.stop(t + dur + 0.05);
  }
  var V = {
    kick: function (t, v) { var o = osc('sine', 150, t, 0.42, 0.95 * v, 0.003); o.frequency.exponentialRampToValueAtTime(42, t + 0.13); },
    heart: function (t, v) { var o = osc('sine', 95, t, 0.3, 0.8 * v, 0.004); o.frequency.exponentialRampToValueAtTime(48, t + 0.12); noise(t, 0.03, 0.05 * v, 'lowpass', 900); },
    snare: function (t, v) { noise(t, 0.18, 0.5 * v, 'highpass', 1100); osc('triangle', 190, t, 0.09, 0.3 * v); },
    clap: function (t, v) { [0, 0.011, 0.022].forEach(function (d) { noise(t + d, d === 0.022 ? 0.16 : 0.02, 0.45 * v, 'bandpass', 1300, 0.9); }); },
    rim: function (t, v) { noise(t, 0.04, 0.35 * v, 'bandpass', 2600, 3); osc('square', 1700, t, 0.02, 0.05 * v); },
    tick: function (t, v) { noise(t, 0.035, 0.18 * v, 'bandpass', 3400, 4); osc('sine', 2200, t, 0.025, 0.05 * v); },
    hat: function (t, v, open) { noise(t, open ? 0.3 : 0.045, (open ? 0.16 : 0.22) * v, 'highpass', 7200); },
    crackle: function (t) { if (Math.random() < 0.35) noise(t + Math.random() * 0.1, 0.008, 0.06 + Math.random() * 0.08, 'highpass', 2500); },
    bass808: function (t, midi, dur) { var o = osc('sine', hz(midi + 2), t, dur, 0.75, 0.005); o.frequency.exponentialRampToValueAtTime(hz(midi), t + 0.06); },
    bassSynth: function (t, midi, dur) {
      var o = A.ctx.createOscillator(), f = A.ctx.createBiquadFilter(), g = A.ctx.createGain();
      o.type = 'sawtooth'; o.frequency.value = hz(midi); f.type = 'lowpass'; f.frequency.setValueAtTime(900, t); f.frequency.exponentialRampToValueAtTime(220, t + dur);
      env(g, t, 0.28, 0.01, dur); o.connect(f); f.connect(g); g.connect(A.master); o.start(t); o.stop(t + dur + 0.1);
    },
    keys: function (t, notes, dur) { notes.forEach(function (n) { osc('triangle', hz(n), t, dur, 0.09, 0.008); osc('sine', hz(n + 12), t, dur * 0.6, 0.03, 0.008); }); },
    pluck: function (t, notes, dur) {
      notes.forEach(function (n) {
        var o = A.ctx.createOscillator(), f = A.ctx.createBiquadFilter(), g = A.ctx.createGain();
        o.type = 'square'; o.frequency.value = hz(n + 12); f.type = 'lowpass'; f.frequency.setValueAtTime(3200, t); f.frequency.exponentialRampToValueAtTime(400, t + 0.25);
        env(g, t, 0.05, 0.004, Math.min(dur, 0.4)); o.connect(f); f.connect(g); g.connect(A.master); o.start(t); o.stop(t + 0.5);
      });
    },
    tom: function (t, v) { var o = osc('sine', 128, t, 0.34, 0.6 * v, 0.003); o.frequency.exponentialRampToValueAtTime(70, t + 0.18); noise(t, 0.04, 0.08 * v, 'lowpass', 1400); },
    shaker: function (t, v) { noise(t, 0.06, 0.09 * v, 'bandpass', 6200, 1.2); },
    marimba: function (t, notes) { notes.forEach(function (n) { osc('sine', hz(n + 12), t, 0.32, 0.12, 0.002); osc('sine', hz(n + 12) * 3.93, t, 0.07, 0.045, 0.001); }); },
    organ: function (t, notes, dur) { notes.forEach(function (n) { [[1, 0.055], [2, 0.03], [3, 0.018]].forEach(function (h) { osc('sine', hz(n) * h[0], t, dur, h[1], 0.012); }); }); },
    bell: function (t, notes, dur) {   // two sines, one bending the other: a soft electric piano
      notes.forEach(function (n) {
        var c = A.ctx.createOscillator(), m = A.ctx.createOscillator(), mg = A.ctx.createGain(), g = A.ctx.createGain(), f = hz(n + 12);
        c.frequency.value = f; m.frequency.value = f * 2; mg.gain.setValueAtTime(f * 1.1, t); mg.gain.exponentialRampToValueAtTime(1, t + 0.5);
        env(g, t, 0.075, 0.004, dur); m.connect(mg); mg.connect(c.frequency); c.connect(g); g.connect(A.master); c.start(t); m.start(t); c.stop(t + dur + 0.1); m.stop(t + dur + 0.1);
      });
    },
    bassPluck: function (t, midi, dur) { osc('triangle', hz(midi), t, Math.max(0.22, dur), 0.42, 0.004); osc('sine', hz(midi), t, Math.max(0.3, dur * 1.3), 0.3, 0.004); noise(t, 0.015, 0.05, 'bandpass', 1800, 1); },
    pad: function (t, notes, dur) {
      notes.forEach(function (n) {
        [-6, 6].forEach(function (cents) {
          var o = A.ctx.createOscillator(), f = A.ctx.createBiquadFilter(), g = A.ctx.createGain();
          o.type = 'sawtooth'; o.frequency.value = hz(n); o.detune.value = cents; f.type = 'lowpass'; f.frequency.value = 850;
          g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(0.022, t + Math.min(0.35, dur / 3));
          g.gain.setValueAtTime(0.022, t + dur * 0.8); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.25);
          o.connect(f); f.connect(g); g.connect(A.master); o.start(t); o.stop(t + dur + 0.3);
        });
      });
    }
  };

  /* ---------------------------------------------------------------- the player (lookahead scheduler) */
  function at(pat, bar, step, steps) {
    if (!pat) return '.';
    var bars = Math.max(1, Math.round(pat.length / steps));
    return pat.charAt((bar % bars) * steps + step) || '.';
  }
  var P = YB.player = { playing: false, key: null, bpm: 0, listeners: [], owner: null };
  var timer = null, nextTime = 0, step = 0, bar = 0, countIn = 0, arpI = 0;

  /* How loud each beat is made, so that none is quieter than the next (measured on the rendered loops). */
  var LEVEL = P.LEVEL = { trap: .78, drill: .85, dembow: .78, fourfloor: .86, rooftop: .8, skatefunk: .82, jumprope: .84, ironworks: .56, undertow: .88, candle: 1.5, velvet: 1.2,
    wolfmoon: 1.2, ballad: 1.3, iambic: 1.2, trochaic: 1.2, dactyl: 1.2, anapest: 1.2 };

  function emit(ev) { P.listeners.slice().forEach(function (fn) { try { fn(ev); } catch (e) { console.error(e); } }); }
  P.on = function (fn) { P.listeners.push(fn); return function () { P.listeners = P.listeners.filter(function (f) { return f !== fn; }); }; };
  P.stepDur = function (b, bpm) { return 60 / (bpm || b.bpm) / b.per; };

  function schedule(b, t) {
    var sd = P.stepDur(b, P.bpm), counting = bar < 0, accent;
    if (counting) {
      if (step % b.per === 0) (step === 0 ? V.rim : V.tick)(t, step === 0 ? 1 : 0.8);
      return;
    }
    function hit(pat, fn, vol) { var c = at(pat, bar, step, b.steps); if (c === 'x' || c === 'X') fn(t, c === 'X' ? vol * 1.2 : vol); return c; }
    hit(b.kick, b.poetic ? V.heart : V.kick, 1);
    hit(b.snare, V.snare, 0.9);
    hit(b.clap, V.clap, 0.8);
    hit(b.rim, V.rim, 0.7);
    hit(b.tick, V.tick, 1);
    hit(b.tom, V.tom, 0.9);
    hit(b.shaker, V.shaker, step % b.per === 0 ? 1 : 0.7);
    var h = at(b.hat, bar, step, b.steps);
    accent = step % b.per === 0 ? 1 : 0.7;
    if (h === 'x' || h === 'X') V.hat(t, accent);
    else if (h === 'o') V.hat(t, 0.9, true);
    else if (h === 'r') { for (var r = 0; r < 3; r++) V.hat(t + r * sd / 3, 0.6); }
    if (b.crackle) V.crackle(t);
    var ch = chord(b.chords[((bar % b.chords.length) + b.chords.length) % b.chords.length]);
    var barDur = sd * b.steps;
    if (step === 0 && bar % 4 === 0) arpI = 0;   // a four-bar loop repeats exactly
    if (b.keys === 'pad' && step === 0) V.pad(t, ch.notes, barDur);
    else if (b.chordPat && at(b.chordPat, bar, step, b.steps) === 'x') {
      if (b.keys === 'bell') V.bell(t, ch.notes, sd * 6);
      else if (b.keys === 'organ') V.organ(t, ch.notes, sd * 2.4);
      else if (b.keys === 'marimba') V.marimba(t, ch.notes);
      else if (b.keys === 'arp') { V.keys(t, [ch.notes[arpI % ch.notes.length] + (arpI % 6 >= 3 ? 12 : 0)], sd * 3); arpI++; }
      else if (b.keys === 'pluck') V.pluck(t, ch.notes, sd * 2);
      else V.keys(t, ch.notes, sd * 4);
    }
    var bc = at(b.bass, bar, step, b.steps);
    if (bc !== '.') {   // x root, X octave, 3 5 7 the chord's own third, fifth and seventh
      var up = { X: 12, '3': ch.notes[1] - ch.notes[0], '5': ch.notes[2] - ch.notes[0], '7': 10 }[bc] || 0, root = 36 + ch.root + up;
      if (b.bassType === '808') V.bass808(t, root, sd * 5);
      else if (b.bassType === 'pluck') V.bassPluck(t, root, sd * 2.6);
      else V.bassSynth(t, root, sd * 1.6);
    }
  }

  function tick() {
    var b = BY[P.key];
    if (!b || !A) return;
    var sd = P.stepDur(b, P.bpm);
    while (nextTime < A.ctx.currentTime + 0.12) {
      var swingDelay = (b.per % 2 === 0 && step % 2 === 1) ? b.swing * sd : 0;
      var t = nextTime + swingDelay;
      schedule(b, t);
      (function (ev, when) {
        setTimeout(function () { if (P.playing && P.key === ev.key) emit(ev); }, Math.max(0, (when - A.ctx.currentTime) * 1000));
      })({ type: 'step', key: P.key, step: step, bar: bar, steps: b.steps, per: b.per, counting: bar < 0 }, t);
      nextTime += sd;
      step++;
      if (step >= b.steps) { step = 0; bar++; }
    }
  }

  /* start(key, {bpm, countIn: bars, from: bar, owner}) -> true if it started */
  P.start = function (key, opts) {
    opts = opts || {};
    P.stop(true);
    if (!audio()) { UI.toast('Your browser can\'t play sound here.', 'error'); return false; }
    var b = YB.beat(key);
    P.key = b.key; P.bpm = Math.max(25, Math.min(180, opts.bpm || b.bpm)); A.trim.gain.value = LEVEL[b.key] || 1; P.owner = opts.owner || null;
    countIn = opts.countIn || 0; step = 0; var from = opts.from || 0; bar = from - countIn; arpI = 0;   // from: start in the middle (a bar number)
    nextTime = A.ctx.currentTime + 0.08;
    P.zero = nextTime + (countIn - from) * b.steps * P.stepDur(b, P.bpm);  // when bar 0 starts, on the audio clock (yb-takes.js lines voices up with it)
    P.playing = true;
    timer = setInterval(tick, 25); tick();
    emit({ type: 'state', playing: true, key: P.key, owner: P.owner });
    return true;
  };
  P.stop = function (quiet) {
    if (timer) clearInterval(timer);
    timer = null;
    var was = P.playing;
    P.playing = false;
    if (was && !quiet) emit({ type: 'state', playing: false, key: P.key, owner: P.owner });
    if (was && quiet) emit({ type: 'state', playing: false, key: P.key, owner: P.owner, switching: true });
  };
  P.toggle = function (key, opts) {
    if (P.playing && P.key === key && (!opts || !opts.owner || opts.owner === P.owner)) { P.stop(); return false; }
    return P.start(key, opts);
  };
  P.setBpm = function (bpm) { P.bpm = Math.max(25, Math.min(180, bpm)); };
  P.setVolume = function (v) { UI.store.set('volume', v); if (A) A.master.gain.value = v; };
  P.volume = function () { return UI.store.get('volume', 0.8); };
  P.audio = audio;
  /* The beat as sound data, faster than real time: render({key, bpm, secs, from: first bar, rate, fade: seconds at the end}, more(ctx, out)) -> promise of an AudioBuffer (mono).
     `more` may add other sources to the same mix (a recorded voice). The synth above plays into an offline context. */
  P.render = function (o, more) {
    P.stop();
    var live = audio(), Off = window.OfflineAudioContext || window.webkitOfflineAudioContext, b = YB.beat(o.key);
    var rate = o.rate || 44100, ctx = new Off(1, Math.ceil(o.secs * rate), rate), master = ctx.createGain(), comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -14; comp.ratio.value = 4; master.gain.value = o.level == null ? 0.7 : o.level; master.connect(comp); var trim = ctx.createGain(); trim.gain.value = LEVEL[b.key] || 1; master.disconnect(); master.connect(trim); trim.connect(comp); comp.connect(ctx.destination);
    A = { ctx: ctx, master: master, trim: trim, noise: live.noise };
    try {
      P.bpm = o.bpm || b.bpm; bar = 0; arpI = 0;
      var sd = P.stepDur(b, P.bpm);
      for (var n = 0, t = 0.005; t < o.secs - 0.3; n++, t += sd) {
        step = n % b.steps; bar = (o.from || 0) + Math.floor(n / b.steps);
        schedule(b, t + (b.per % 2 === 0 && step % 2 === 1 ? b.swing * sd : 0));
      }
    } finally { A = live; step = bar = 0; }
    if (more) more(ctx, ctx.destination);
    return ctx.startRendering().then(tame);
  };
  /* A file must never clip: louder than 0.95 somewhere = the whole thing a little quieter. */
  function tame(buf) {
    var d = buf.getChannelData(0), top = 0, i;
    for (i = 0; i < d.length; i++) top = Math.max(top, Math.abs(d[i]));
    if (top > 0.95) for (i = 0; i < d.length; i++) d[i] *= 0.95 / top;
    return buf;
  }
  /* Four bars that loop without a seam: three rounds are played, the middle one is kept, so the tails of the last bar ring
     into the first. -> promise {data: Float32Array, rate, secs} */
  P.loop = function (key, bpm) {
    var b = YB.beat(key), len = 4 * b.steps * P.stepDur(b, bpm), n = Math.round(len * 44100), at = Math.round((len + 0.005) * 44100);
    return P.render({ key: b.key, bpm: bpm || b.bpm, secs: len * 2 + 0.5 }).then(function (buf) { return { data: buf.getChannelData(0).slice(at, at + n), next: buf.getChannelData(0).slice(at + n, at + n + 400), rate: 44100, secs: len }; });
  };
  P.time = function () { return A ? A.ctx.currentTime : 0; };
  // Stop when leaving a page (route change) unless something asked to keep playing.
  window.addEventListener('hashchange', function () { if (P.playing) P.stop(); });

  /* ---------------------------------------------------------------- shared bits of UI */
  YB.beatChip = function (key, bpm, owner) {
    var b = YB.beat(key), on = P.playing && P.key === b.key && P.owner === (owner || null);
    return '<button type="button" class="yb-beatchip' + (on ? ' on' : '') + '" data-play-beat="' + b.key + '" data-bpm="' + (bpm || b.bpm) + '"' +
      (owner ? ' data-owner="' + UI.esc(owner) + '"' : '') + ' style="--bpm:' + (bpm || b.bpm) + '" aria-label="Play the ' + UI.esc(b.name) + ' beat">' +
      '<span class="pb">' + UI.icon(on ? 'stop' : 'play') + '</span><span class="bn">' + UI.esc(b.name) + '</span><span class="bpm">' + (bpm || b.bpm) + '</span></button>';
  };
  YB.stepsHtml = function (b) {
    var out = '';
    for (var i = 0; i < b.steps; i++) {
      var strong = b.poetic ? at(b.kick, 0, i, b.steps) === 'x' : i % b.per === 0;
      out += '<i data-s="' + i + '" class="' + (strong ? 'acc' : '') + (i === 0 ? ' beat1' : '') + '"></i>';
    }
    return '<div class="yb-steps" style="--n:' + b.steps + '">' + out + '</div>';
  };
  // Light up the step grids inside `root` while the player runs. Returns an unsubscribe function.
  // onlyKey (optional): only while that beat plays (Components/Steps passes its own beat, so the Beats page lights one card).
  YB.lightSteps = function (root, onlyKey) {
    return P.on(function (ev) {
      var off = ev.type === 'state' && !ev.playing || (onlyKey && ev.key !== onlyKey);
      if (off) { root.querySelectorAll('.yb-steps i.now').forEach(function (i) { i.classList.remove('now'); }); return; }
      if (ev.type !== 'step') return;
      root.querySelectorAll('.yb-steps').forEach(function (g) {
        var on = g.querySelector('i.now'); if (on) on.classList.remove('now');
        var cell = g.querySelector('i[data-s="' + ev.step + '"]'); if (cell && !ev.counting) cell.classList.add('now');
      });
    });
  };
  // Any [data-play-beat] button anywhere toggles that beat.
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-play-beat]');
    if (!b) return;
    e.preventDefault(); e.stopPropagation();
    P.toggle(b.getAttribute('data-play-beat'), { bpm: +b.getAttribute('data-bpm') || null, owner: b.getAttribute('data-owner') || null });
  }, true);
  P.on(function (ev) {
    if (ev.type !== 'state') return;
    document.querySelectorAll('[data-play-beat]').forEach(function (btn) {
      var on = ev.playing && btn.getAttribute('data-play-beat') === ev.key && (btn.getAttribute('data-owner') || null) === (ev.owner || null);
      btn.classList.toggle('on', on);
      var pb = btn.querySelector('.pb'); if (pb) pb.innerHTML = UI.icon(on ? 'stop' : 'play');
    });
  });
})();
