"""twex check, rule group "lang": the mod's other languages against English.

None of these stops the game: a key a translation leaves out shows in English,
a key with no text is dropped so the layer below shows. They are what a
player in that language sees wrong.

Written for this project.
"""
from __future__ import annotations

from . import api as la
from . import strings as st

CAP = 20


def run(c) -> None:
    m = c.mod
    eng = la.english_files(m)
    for name, p in eng.items():
        sf = st.parse(p)
        for k, ln in sf.empty[:CAP]:
            c.add("lang.no_text", "warning", f"{{{k}}} has no text: the engine drops it, so the game's own text "
                  "for that key shows (or the key itself, for a new one).", p, ln)
        for ln in sf.unclosed[:CAP]:
            c.add("lang.unclosed", "error", "A '{' with no '}' before the next '{': the key and the text after it "
                  "are read wrongly.", p, ln)
    for lang, d in la.language_dirs(m).items():
        files = {q.name.lower(): q for q in d.glob("*.txt")}
        for name, ep in eng.items():
            lp = files.get(name)
            ek = st.parse(ep).keys()
            if lp is None:
                if ek:
                    c.add("lang.file_missing", "note", f"{lang}: no {name}, so its {len(ek)} keys show in English for "
                          f"{lang} players.", d)
                continue
            lf = st.parse(lp)
            lk = lf.keys()
            miss = [k for k in ek if k not in lk]
            if miss:
                c.add("lang.keys_missing", "note", f"{lang}/{name}: {len(miss)} of English's {len(ek)} keys are missing "
                      f"(they show in English): {', '.join(miss[:6])}{' …' if len(miss) > 6 else ''}.", lp)
            for k, ln in lf.empty[:CAP]:
                c.add("lang.no_text", "warning", f"{{{k}}} has no text: the engine drops it, so the English shows.",
                      lp, ln)
            for ln in lf.unclosed[:CAP]:
                c.add("lang.unclosed", "error", "A '{' with no '}' before the next '{': the key and the text after "
                      "it are read wrongly.", lp, ln)
            n = 0
            for k, e in ek.items():
                if k in lk and st.placeholders(e.text) != st.placeholders(lk[k].text):
                    n += 1
                    if n <= CAP:
                        c.add("lang.placeholders", "warning", f"{{{k}}}: English has {st.placeholders(e.text) or 'no'} "
                              f"placeholders, this has {st.placeholders(lk[k].text) or 'none'}: numbers or names may "
                              "be missing or wrong in the game.", lp, lk[k].line)
