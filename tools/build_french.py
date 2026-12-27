"""Build theme/assets/rhymes-fr.txt (French pronunciations) from Lexique 3.83.

    python tools/build_french.py <Lexique383.tsv>      download: http://www.lexique.org/databases/Lexique383/Lexique383.tsv

Lexique 3.83 (Boris New, Christophe Pallier and others, http://www.lexique.org) is under CC BY-SA 4.0: rhymes-fr.txt is
adapted from it and stays under the same licence (theme/assets/lexique-license.txt; credited in the footer and the helper).
What changed: only the spelling and the pronunciation are kept, for the KEEP most frequent forms (films + books), one
pronunciation per spelling (the most frequent), most common first; a closed 2 before a final R is written 9 (peur, vapeur). One line per word: spelling, tab, pronunciation in
Lexique's own letters: a i y u o O e E 2 9 ° vowels, 5 = in, 1 = un, @ = an, § = on, j w 8 glides, the rest consonants.
The slang list (slang-fr.json) is hand-made for Yabanana and has nothing to do with Lexique.
"""
import collections
import csv
import pathlib
import re
import sys

KEEP = 36000
OUT = pathlib.Path(__file__).resolve().parent.parent / "theme" / "assets" / "rhymes-fr.txt"
WORD = re.compile(r"^[a-zàâäçéèêëîïôöùûüÿœæ']+$")



def sound(w, c):
    """The most frequent pronunciation. "peur" p2R -> p9R: before a final R the vowel is always the open one."""
    return FIX.get(w) or re.sub("2R$", "9R", c.most_common(1)[0][0])


forms = collections.defaultdict(collections.Counter)
with open(sys.argv[1], encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        w = r["ortho"].strip().lower()
        if WORD.match(w) and r["phon"]:
            forms[w][r["phon"]] += float(r["freqfilms2"] or 0) + float(r["freqlivres"] or 0) + 1e-6
FIX = {"cassis": "kasis"}   # Lexique has the town; the fruit is said with its s
rows = sorted(forms.items(), key=lambda x: (-sum(x[1].values()), x[0]))[:KEEP]
OUT.write_bytes(("\n".join("%s\t%s" % (w, sound(w, c)) for w, c in rows) + "\n").encode("utf-8"))
print(len(rows), "words,", OUT.stat().st_size, "bytes; letters:", "".join(sorted({ch for _, c in rows for p in c for ch in p})))
