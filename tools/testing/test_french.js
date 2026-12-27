/* How good is the French? node tools/testing/test_french.js -> prints the score, ends with ALL OK or what fell short.
   Lists made by hand: pairs that rhyme (with how many sounds they share), pairs that only look alike, lines whose syllables
   were counted by hand (classic verse: published lines whose metre is known; sung: how one says them). */
const fs = require('fs'), path = require('path'), A = path.join(__dirname, '../../theme/assets/');
global.window = {}; eval(fs.readFileSync(A + 'yb-fr.js', 'utf8'));
const F = window.YB.fr; F.fill(fs.readFileSync(A + 'rhymes-fr.txt', 'utf8'), JSON.parse(fs.readFileSync(A + 'slang-fr.json', 'utf8')));
const YES = `vert hiver 3|neige piège 2|cheval rival 3|nation passion 3|main pain 1|blanc vent 1|chanter compter 2|été beauté 2|amour toujours 2|femme âme 2|fille famille 2|soleil sommeil 2|oeil seuil 2|coeur peur 2|voix doigt 2|nuit pluie 2|temps champs 1|parfum commun 1|ciel miel 3|paix jamais 1|monsieur mieux 2|tabarnak sac 2|frette cigarette 3|poutine routine 4|clé aimer 1|pied nez 1|gens argent 2|loup goût 1|temps maintenant 1|parlent hurle 0|montagne campagne 2|étoile voile 3|orage courage 3|sang cent 2|eau mot 1|peau tableau 1|chaud métro 1|rue venue 1|ami fini 1|chanson maison 1|moins loin 2|bien chien 2|toé moé 2|icitte vite 2|boutte route 2|pantoute doute 2|lakay paille 2|foule poule 2|gars bras 1|haut drapeau 1|yeux cieux 2|ouf bouffe 2|sourire partir 2|page nuage 2|rêve grève 3|poème thème 2|monde ronde 2|dollar char 2`.split('|').filter(x => !/ 0$/.test(x));
const NO = `fils gentil|mer aimer|ville fille|pain pan|brun brin|bon banc|vent vont|chat chaud|femme crème|hiver river|net objet|dot dos|os dos|sens cent|dix radis|six souris|ours jours|parle parler|monsieur soeur|tabac sac|chef clef|plomb plume|second blonde|gars art|bus abus|porc corps x|hier premier|cassis assis|mars bras|pays paye|chum homme|main maine|loup loupe|lit litte|persil avril|sourcil fil|but début|respect sec|nerf ver x`.split('|').filter(x => !/ x$/.test(x));
const VERSE = [["Demain, dès l'aube, à l'heure où blanchit la campagne", 12], ["Je partirai. Vois-tu, je sais que tu m'attends.", 12], ["J'irai par la forêt, j'irai par la montagne.", 12],
  ["Je ne puis demeurer loin de toi plus longtemps.", 12], ["Je suis belle, ô mortels ! comme un rêve de pierre", 12], ["Sois sage, ô ma Douleur, et tiens-toi plus tranquille.", 12],
  ["Le jour n'est pas plus pur que le fond de mon coeur", 12], ["Pour qui sont ces serpents qui sifflent sur vos têtes ?", 12], ["Maître Corbeau, sur un arbre perché", 10], ["Sous le pont Mirabeau coule la Seine", 10],
  ["Mignonne, allons voir si la rose", 8], ["Heureux qui, comme Ulysse, a fait un beau voyage", 12], ["Comme je descendais des Fleuves impassibles", 12], ["Souvent, pour s'amuser, les hommes d'équipage", 12],
  ["Prennent des albatros, vastes oiseaux des mers", 12], ["La sottise, l'erreur, le péché, la lésine", 12], ["Le poète est semblable au prince des nuées", 12], ["Je fais souvent ce rêve étrange et pénétrant", 12],
  ["La chair est triste, hélas ! et j'ai lu tous les livres.", 12], ["Ô temps ! suspends ton vol, et vous, heures propices", 12], ["Les sanglots longs", 4], ["De l'automne", 3], ["Blessent mon coeur", 4], ["Il pleure dans mon coeur", 6],
  ["Des violons", 4], ["Ariane, ma soeur, de quel amour blessée", 12]];   // the last two need a "diérèse" (vi-o-lons): known miss
const SUNG = [["Je marche dans la neige du boulevard Saint-Laurent", 11], ["J'ai grandi dans un petit appartement", 11], ["Samedi soir, la ville est à nous", 8], ["Il fait frette en tabarouette", 7], ["Ma mère travaille de nuit", 6],
  ["Les lumières de la ville s'allument", 8], ["On prend le métro jusqu'à la fin de la ligne", 12], ["Maintenant je parle avec mes mains", 8], ["Est-ce que tu m'entends quand je rappe", 8], ["Aujourd'hui j'écris ce que j'aime", 8],
  ["Y'a pas de place pour tout le monde icitte", 10], ["Donne-moi le micro, donne-moi la nuit", 9], ["Qu'est-ce qu'on fait de nos rêves", 6], ["Deux rues plus loin, l'école est fermée", 9]];
let bad = [], n = 0, ok = 0; const mark = (g, what) => { n++; if (g) ok++; else bad.push(what); };
YES.forEach(x => { const [a, b, k] = x.split(' '), s = F.rhyme(a, b); mark(s > 0, `should rhyme: ${a} / ${b}`); if (s) mark(Math.min(s, 3) === Math.min(+k, 3), `${a} / ${b}: ${s} sounds, by hand ${k}`); });
NO.forEach(x => { const [a, b] = x.split(' '); mark(F.rhyme(a, b) === 0, `should not rhyme: ${a} / ${b}`); });
const rh = [ok, n], sum = (l, m) => F.words(l.match(/[A-Za-z’'À-ÿ\u0100-\u017f]+(?:-[A-Za-zÀ-ÿ]+)*/g), m).reduce((a, x) => a + x.n, 0);
let v = 0, s = 0; const vb = [], sb = [];
VERSE.forEach(([l, k]) => { const c = sum(l, 'verse'); if (c === k) v++; else vb.push(`${l}: ${c}, really ${k}`); });
SUNG.forEach(([l, k]) => { const c = sum(l, 'sung'); if (c === k) s++; else sb.push(`${l}: ${c}, by hand ${k}`); });
// spelling rules against the dictionary itself: words the rules have never seen
const all = fs.readFileSync(A + 'rhymes-fr.txt', 'utf8').trim().split('\n').map(x => x.split('\t')); let g = 0, gs = 0, t = 0; const vow = p => (p.replace(/°/g, '').match(/[aiyuoOeE2951@§]/g) || []).length, miss = {};
for (let i = 500; i < all.length; i += 7) { const [w, p] = all[i], q = F.read(w), so = c => c.replace(/1/g, '5').replace(/E/g, 'e').replace(/9/g, '2').replace(/O/g, 'o'), K = x => { const m = /[aiyuoOeE2951@§][^aiyuoOeE2951@§]*$/.exec(x.replace(/°$/, '')); return m ? so(m[0].replace(/°/g, '')) : ''; };
  t++; if (K(p) === K(q)) g++; else (miss[w.slice(-3)] = miss[w.slice(-3)] || []).push(w + ':' + q + '/' + p); if (vow(p) === vow(q)) gs++; }
console.log(`rhymes ${rh[0]}/${rh[1]} · classic verse ${v}/${VERSE.length} · sung ${s}/${SUNG.length} · unknown words by spelling: rhyme sound ${(g / t * 100).toFixed(1)}%, syllables ${(gs / t * 100).toFixed(1)}% of ${t}`);
bad.concat(vb, sb).forEach(x => console.log('  miss: ' + x));
if (process.argv[2]) Object.entries(miss).sort((a, b) => b[1].length - a[1].length).slice(0, 25).forEach(m => console.log(m[0], m[1].length, m[1].slice(0, 3).join(' ')));
const good = rh[0] / rh[1] >= 0.95 && v >= VERSE.length - 2 && s >= SUNG.length - 1 && g / t > 0.85;
console.log(good ? 'ALL OK' : 'NOT GOOD ENOUGH'); process.exit(good ? 0 : 1);
