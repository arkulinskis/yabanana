"""The word filter of a workshop room (Rooms.py). It looks at whole words, so "class", "Scunthorpe" or "concours" pass.

    find(text, lang, add, off) -> the words in the text that are on the list, as they were written
    words(lang)                -> the built-in list for a language, for the leader to read

What it sees through: capitals, accents, plurals, letters swapped for signs (sh1t, a$$), letters repeated three times or more
(fuuuck), a star in the middle (f*ck) and letters with spaces or dots between them. What it can't see: meaning, names, a
new spelling. It holds a verse back for the leader to look at, it never deletes or rewrites one.
The lists are our own, written by hand. Words with an everyday meaning too (chatte, queue, cock-a-doodle...) are left out;
the leader adds or takes off words for their own room.
"""
import re
import unicodedata

EN = """ass asses asshole arsehole arse bastard bitch bitches bitching bitchy blowjob bollocks boner bullshit clit cock cocks
cocksucker coon crackhead cum cumming cunt cunts deepthroat dick dickhead dildo dyke fag faggot faggy fuck fucked fucker fuckers
fuckin fucking fucks fuckboy goddamn gook handjob hooker horny jackass jerkoff jizz kike motherfucker motherfuckers motherfucking
nigga niggas nigger niggers paki piss pissed porn porno prick pussy pussies rape raped rapist retard retarded shit shits shitty shitted
shitting shithead skank slut slutty spic tits titties tranny twat wank wanker wetback whore whores wtf stfu""".split()
FR = """batard batards bite bites bitch bougnoule bordel branler branleur branleuse chiant chiante chier chiasse chienne
con conne connard connasse connerie couille couilles couillon cul culs debile encule enculer enculee enculeur enfoire fif foutre fdp gouine
gueule merde merder merdique mongol negre negres nique niquer niquez ntm partouze pede pedes petasse pisser porno putain pute
putes queutard salaud salope salopes sodomiser suceur suceuse tapette tarlouze tg trouduc viol violer violeur youpin
calice calisse caliss criss crisse crissement ciboire estie esti ostie osti hostie tabarnak tabarnac tabarnaque
viarge plotte plottes graine noune agace-pissette""".split()
MAX_OWN = 200
SIGNS = {"@": "a", "4": "a", "3": "e", "1": "i", "0": "o", "5": "s", "$": "s", "7": "t", "€": "e"}
WORD = re.compile(r"[^\W_]+(?:[*@$€!][^\W_]*)*|[@$€][^\W_]+(?:[*@$€!][^\W_]*)*")
SPACED = re.compile(r"(?<![^\W_])(?:[^\W\d_][ .\-_*]{1,2}){2,}[^\W\d_](?![^\W_])")


def plain(word):
    """Small letters without accents."""
    s = unicodedata.normalize("NFD", str(word).lower().replace("œ", "oe").replace("æ", "ae"))
    return "".join(c for c in s if not unicodedata.combining(c))


def words(lang):
    return sorted(set(FR if lang == "fr" else EN))


def own(value):
    """A leader's own list, from what they typed: words split at spaces, commas and lines."""
    raw = value if isinstance(value, list) else re.split(r"[\s,;]+", str(value or ""))
    out = []
    for w in raw:
        w = re.sub(r"[^a-z\-']", "", plain(str(w)[:40]))
        if len(w) > 1 and w not in out:
            out.append(w)
    return out[:MAX_OWN]


def banned(lang, add=(), off=()):
    """Both languages: strong words of the other one too, but not the ones that are harmless there (con, bite, cul)."""
    both = set(EN) | set(FR)
    if lang == "fr":
        both -= {"ass", "coon", "dyke", "spic", "prick", "retard", "tits"}   # en retard, les p'tits
    else:
        both -= {"con", "cul", "culs", "bite", "bites", "fif", "graine", "mongol", "debile", "viol", "violer", "tg", "gueule", "calice",
                 "calisse", "chienne", "criss", "esti", "hostie"}
    return (both | set(add or ())) - set(off or ())


def _forms(token):
    """The ways one written word may have been meant."""
    t = plain(token)
    out = {t, re.sub(r"[!*]+$", "", t)}
    out |= {"".join(SIGNS.get(c, "i" if c == "!" else c) for c in re.sub(r"!+$", "", x)) for x in list(out)}
    for x in list(out):
        if re.search(r"(.)\1\1", x):
            out |= {re.sub(r"(.)\1{2,}", r"\1\1", x), re.sub(r"(.)\1{2,}", r"\1", x)}
    return out


def _hit(token, bad):
    for f in _forms(token):
        if f in bad or (len(f) > 3 and f.endswith("s") and f[:-1] in bad):
            return True
        if "*" in f and len(f) > 2 and re.search(r"[a-z]", f):
            rx = re.compile("^" + "".join("[a-z]" if c == "*" else re.escape(c) for c in f) + "$")
            if len(f.replace("*", "")) >= 2 and any(rx.match(b) for b in bad):
                return True
    return False


def find(text, lang="en", add=(), off=()):
    bad, out = banned(lang, add, off), []
    text = unicodedata.normalize("NFC", str(text or ""))
    found = [m.group(0) for m in WORD.finditer(text) if _hit(m.group(0), bad)]
    found += [m.group(0) for m in SPACED.finditer(text) if re.sub(r"[ .\-_*]", "", plain(m.group(0))) in bad]
    for w in found:
        if w not in out:
            out.append(w)
    return out[:20]
