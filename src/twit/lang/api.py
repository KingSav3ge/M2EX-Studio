"""Language functions for the command line (twit lang ...), the MCP tools
(twit_lang_*) and the window's Languages tab.

Written for this project.
"""
from __future__ import annotations

import codecs
import csv
import io
from pathlib import Path
from typing import Dict, Optional, Tuple

from .. import save
from . import strings as st


def _mod(mod, base_data=None):
    from ..actions import open_mod
    return open_mod(mod, base_data)


def _text_dir(m) -> Path:
    return m.data / "text"


def english_files(m) -> Dict[str, Path]:
    """The mod's English strings files by name: data/text/X, with data/text/english/X taking over when both are
    there (the engine reads the flat one, then the language folder's on top)."""
    out: Dict[str, Path] = {}
    t = _text_dir(m)
    if t.is_dir():
        for p in sorted(t.glob("*.txt")):
            out[p.name.lower()] = p
        eng = next((q for q in t.iterdir() if q.is_dir() and q.name.lower() == "english"), None)
        if eng:
            for p in sorted(eng.glob("*.txt")):
                out[p.name.lower()] = p
    return out


def language_dirs(m) -> Dict[str, Path]:
    t = _text_dir(m)
    if not t.is_dir():
        return {}
    return {q.name.lower(): q for q in sorted(t.iterdir()) if q.is_dir() and q.name.lower() != "english"
            and any(q.glob("*.txt"))}


def _english_keys(m, name: str) -> Dict[str, st.Entry]:
    """English keys for a file as the game would have them in the mod: the game's own English, then the mod's."""
    keys: Dict[str, st.Entry] = {}
    for d in reversed(m.data_dirs[1:]):
        for rel in (f"text/english/{name}", f"text/{name}"):
            p = _find_in(d, rel)
            if p:
                keys.update(st.parse(p).keys())
    own = english_files(m).get(name.lower())
    if own:
        keys.update(st.parse(own).keys())
    return keys


def _find_in(d: Path, rel: str) -> Optional[Path]:
    p = d / rel
    if p.is_file():
        return p
    parent = d / Path(rel).parent
    if parent.is_dir():
        low = Path(rel).name.lower()
        return next((q for q in parent.iterdir() if q.name.lower() == low and q.is_file()), None)
    return None


def lang_overview(mod, base_data=None) -> dict:
    """Which languages the mod ships, and for each its files and how many of English's keys it has."""
    m = _mod(mod, base_data)
    eng = english_files(m)
    out = {"mod": str(m.root), "english_files": len(eng),
           "english_keys": sum(len(st.parse(p).keys()) for p in eng.values()), "languages": []}
    for lang, d in language_dirs(m).items():
        files = {p.name.lower(): p for p in d.glob("*.txt")}
        have = total = 0
        for name, p in eng.items():
            ek = st.parse(p).keys()
            total += len(ek)
            if name in files:
                lk = st.parse(files[name]).keys()
                have += sum(1 for k in ek if k in lk)
        out["languages"].append({"language": lang, "files": len(files), "files_missing": sorted(set(eng) - set(files)),
                                 "keys_translated": have, "of": total,
                                 "percent": round(100 * have / total, 1) if total else None})
    if not out["languages"]:
        out["note"] = ("The mod ships English only. Players with another language see the game's own text in their "
                       "language where the mod didn't change a key, and the mod's English where it did.")
    return out


def lang_compare(mod, language: str, file: str = "", base_data=None, limit: int = 100) -> dict:
    """One language against English, file by file: keys missing (shown in English in the game), keys English
    doesn't have, keys left the same as English, keys with no text (dropped by the engine), duplicates,
    unclosed '{', and placeholders (%d, %s, \\n) that differ from English."""
    m = _mod(mod, base_data)
    d = language_dirs(m).get(language.lower())
    eng = english_files(m)
    if d is None:
        raise ValueError(f"the mod has no data/text/{language} folder with text in it")
    files = {p.name.lower(): p for p in d.glob("*.txt")}
    names = [file.lower()] if file else sorted(set(eng) | set(files))
    out = []
    for name in names:
        ep, lp = eng.get(name), files.get(name)
        if ep is None and lp is None:
            continue
        ek = st.parse(ep).keys() if ep else {}
        if lp is None:
            out.append({"file": name, "missing_file": True, "keys_in_english": len(ek)})
            continue
        lf = st.parse(lp)
        lk = lf.keys()
        same = [k for k in ek if k in lk and lk[k].text.strip() == ek[k].text.strip() and len(ek[k].text) > 3]
        ph = [{"key": k, "english": st.placeholders(ek[k].text), "translation": st.placeholders(lk[k].text),
               "line": lk[k].line} for k in ek if k in lk and st.placeholders(ek[k].text) != st.placeholders(lk[k].text)]
        lower = {k.lower(): k for k in ek}
        case = [{"key": k, "english_key": lower[k.lower()]} for k in lk if k not in ek and k.lower() in lower]
        out.append({"file": name, "encoding": lf.encoding, "keys": len(lk), "keys_in_english": len(ek),
                    "missing": [k for k in ek if k not in lk][:limit],
                    "missing_count": sum(1 for k in ek if k not in lk),
                    "extra": [k for k in lk if k not in ek and k.lower() not in lower][:limit],
                    "case_differs": case[:limit], "same_as_english": len(same),
                    "no_text": [{"key": k, "line": ln} for k, ln in lf.empty][:limit],
                    "duplicates": [{"key": k, "line": ln, "first": f} for k, ln, f in lf.duplicates][:limit],
                    "unclosed_lines": lf.unclosed[:limit], "placeholders_differ": ph[:limit]})
    return {"language": language, "files": out}


def lang_export(mod, language: str, out, only_missing: bool = False, base_data=None, do_save: bool = False) -> dict:
    """A sheet for translators (CSV, UTF-8 with BOM so spreadsheets read it): file, key, English, translation."""
    m = _mod(mod, base_data)
    d = language_dirs(m).get(language.lower()) or (m.data / "text" / language)
    rows = [("file", "key", "english", language)]
    for name, ep in english_files(m).items():
        ek = st.parse(ep).keys()
        lp = _find_in(d, name) if d.is_dir() else None
        lk = st.parse(lp).keys() if lp else {}
        for k, e in ek.items():
            t = lk[k].text if k in lk else ""
            if only_missing and t:
                continue
            rows.append((name, k, e.text, t))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerows(rows)
    data = codecs.BOM_UTF8 + buf.getvalue().encode("utf-8")
    dest = Path(out).resolve()
    p = save.plan_files(dest.parent, {dest.name: data}, f"translation sheet {language}", {dest.name: f"{len(rows) - 1} lines"})
    from ..actions import commit
    return commit(p, do_save, {"lines": len(rows) - 1})


def lang_import(mod, language: str, sheet, base_data=None, do_save: bool = False) -> dict:
    """Read a filled-in sheet (as lang_export writes it) into data/text/<language>/: changed keys are replaced on
    their lines, new keys are added at the end of the file, everything else is kept. Empty cells are skipped."""
    m = _mod(mod, base_data)
    raw = Path(sheet).read_bytes()
    text = raw.decode("utf-8-sig", "replace")
    r = csv.reader(io.StringIO(text))
    head = next(r, None)
    if not head or len(head) < 4:
        raise ValueError("the sheet needs the columns file, key, english and the translation")
    by_file: Dict[str, Dict[str, str]] = {}
    for row in r:
        if len(row) >= 4 and row[0] and row[1] and row[3].strip():
            by_file.setdefault(row[0].lower(), {})[row[1]] = row[3].replace("\r", "").replace("\n", "\\n")
    d = language_dirs(m).get(language.lower()) or (m.data / "text" / language)
    files: Dict[str, bytes] = {}
    why: Dict[str, str] = {}
    changed = added = 0
    for name, vals in by_file.items():
        target = _find_in(d, name) if d.is_dir() else None
        rel = m.rel(target) if target else (Path("data") / "text" / language / name).as_posix()
        new, c, a = _merge(target, vals)
        if c or a:
            files[rel] = new
            why[rel] = f"{c} changed, {a} added"
            changed += c
            added += a
    p = save.plan_files(m.root, files, f"translation {language}", why)
    from ..actions import commit
    return commit(p, do_save, {"changed": changed, "added": added})


def _merge(path: Optional[Path], vals: Dict[str, str]) -> Tuple[bytes, int, int]:
    if path is None:
        return st.encode(sorted(vals.items())), 0, len(vals)
    raw = path.read_bytes()
    text, enc = st.decode(raw)
    sf = st.parse(path)
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    starts = sorted((e.line, e.key) for e in sf.entries)
    nxt = {ln: (starts[i + 1][0] if i + 1 < len(starts) else len(lines) + 1) for i, (ln, _k) in enumerate(starts)}
    keys = sf.keys()
    changed = 0
    for k, v in vals.items():
        if k in keys and keys[k].text != v:
            ln = keys[k].line
            span = 1
            # a text spread over several lines: replace them all, up to the next entry or a blank line
            while ln - 1 + span < nxt[ln] - 1 and lines[ln - 1 + span].strip() and "{" not in lines[ln - 1 + span]:
                span += 1
            lines[ln - 1:ln - 1 + span] = ["{" + k + "}" + v] + [None] * (span - 1)
            changed += 1
    lines = [x for x in lines if x is not None]
    new_keys = [(k, v) for k, v in vals.items() if k not in keys]
    while lines and lines[-1] == "":
        lines.pop()
    lines += ["{" + k + "}" + v for k, v in new_keys]
    out = nl.join(lines) + nl
    if enc.startswith("utf-16-le"):
        data = (codecs.BOM_UTF16_LE if "BOM" in enc and "without" not in enc else b"") + out.encode("utf-16-le")
    elif enc.startswith("utf-16-be"):
        data = codecs.BOM_UTF16_BE + out.encode("utf-16-be")
    elif enc.startswith("utf-8 with"):
        data = codecs.BOM_UTF8 + out.encode("utf-8")
    elif enc == "utf-8":
        data = out.encode("utf-8")
    else:
        data = out.encode("cp1252", "replace")
    return data, changed, len(new_keys)
