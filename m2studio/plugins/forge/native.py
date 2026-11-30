"""The Forge's native-file changeset, ``dlva-editor-changeset/1``, read by
the Studio.

The hosted Forge's Native editor stages a few typed fields in
``export_descr_unit.txt`` (soldier count, health, morale, recruitment
costs) and a campaign's ``descr_strat.txt`` (dates, years per turn, faction
treasuries) and exports the original and edited bytes with their SHA-256.
This is the same check the Forge's own companion makes, in Python: the
hashes, the encoding kept byte for byte, and a replay of only the allowed
fields, which must give exactly the edited file. A change hidden anywhere
else in the file is refused.

Applying goes through the Studio's save (backup, History, undo-a-save), and
only when the mod's file on disk is still exactly the changeset's original.
"""
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .workspace import ForgeError

SCHEMA = "dlva-editor-changeset/1"
EDITOR_VERSION = "1.0.0"
MAX_BYTES = 8 * 1024 * 1024
SHA = re.compile(r"^[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
KEYS = {"schema", "editor_version", "comparison_baseline", "engine", "scope", "file"}
FILE_KEYS = {"path", "encoding", "bom", "original_bytes", "original_sha256", "output_bytes",
             "output_sha256", "original_base64", "output_base64"}
STRAT_PATH = re.compile(r"^data/world/maps/campaign/[A-Za-z0-9_-]{1,80}/descr_strat\.txt$")
DIRECTIVE = re.compile(r"^([ \t]*)([A-Za-z_][A-Za-z_0-9]*)(?:([ \t]+)(.*?))?[ \t]*$")
CAMPAIGN_LINE = re.compile(r"^[ \t]*(campaign|start_date|end_date|timescale|faction|denari|denari_kings_purse)\b",
                           re.IGNORECASE)


def need(ok, message: str) -> None:
    if not ok:
        raise ForgeError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_path(value) -> str:
    need(isinstance(value, str) and len(value) < 240, "Choose a supported data-relative target path.")
    need("\\" not in value and ":" not in value and
         not any(p in ("", ".", "..") for p in value.split("/")), "Unsafe or noncanonical target path.")
    need(value == "data/export_descr_unit.txt" or STRAT_PATH.match(value),
         "Only export_descr_unit.txt and campaign descr_strat.txt are supported.")
    return value


# -- text ------------------------------------------------------------------------
@dataclass
class Codec:
    text: str
    encoding: str
    bom: bool
    newline: str


def decode(data: bytes) -> Codec:
    need(0 < len(data) <= MAX_BYTES, "Native files must be nonempty and at most 8 MiB.")
    encoding, bom, body = "utf-8", False, data
    if data[:2] == b"\xff\xfe":
        encoding, bom, body = "utf-16le", True, data[2:]
        need(len(body) % 2 == 0, "Truncated UTF-16LE file.")
    elif data[:2] == b"\xfe\xff":
        raise ForgeError("UTF-16BE is unsupported. Export a UTF-8 or UTF-16LE copy.")
    elif data[:3] == b"\xef\xbb\xbf":
        bom, body = True, data[3:]
    try:
        text = body.decode(encoding, errors="strict")
    except UnicodeDecodeError:
        raise ForgeError("Invalid encoding. UTF-8 or BOM-marked UTF-16LE only.") from None
    need("\0" not in text and not re.search(r"[\x01-\x08\x0b\x0c\x0e-\x1f]", text),
         "Binary or control bytes are not native text.")
    need(not text.lstrip().startswith("version https://git-lfs.github.com/spec/v1"),
         "Git LFS pointer detected. Load the actual native bytes.")
    need(not re.search(r"\r(?!\n)", text) and not ("\r\n" in text and re.search(r"(?<!\r)\n", text)),
         "Mixed or unsupported line endings. Use a consistent LF or CRLF copy.")
    return Codec(text, encoding, bom, "\r\n" if "\r\n" in text else "\n")


def encode(text: str, encoding: str, bom: bool) -> bytes:
    if encoding == "utf-8":
        return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")
    need(encoding == "utf-16le" and bom, "Unsupported encoding declaration.")
    return b"\xff\xfe" + text.encode("utf-16le")


# -- fields ----------------------------------------------------------------------
@dataclass
class Field:
    id: str
    record: str
    key: str
    label: str
    line: int
    start: int
    end: int
    value: str
    lo: Optional[float]
    hi: Optional[float]
    choices: Optional[Tuple[str, ...]] = None
    decimal: bool = False


def check_value(f: Field, value: str) -> None:
    need(isinstance(value, str) and 0 < len(value) <= 32 and value == value.strip(), "Enter a bounded field value.")
    if f.choices:
        need(value in f.choices, f"Choose one of: {', '.join(f.choices)}.")
        return
    need(re.fullmatch(r"\d+(?:\.\d+)?" if f.decimal else r"-?\d+", value),
         f"{f.label} must be a native {'decimal' if f.decimal else 'integer'}.")
    n = float(value) if f.decimal else int(value)
    need(f.lo <= n <= f.hi, f"{f.label} must be between {f.lo:g} and {f.hi:g}.")


@dataclass
class _Part:
    key: str
    raw: str
    offset: int
    tokens: List[Tuple[str, int, int]] = field(default_factory=list)


def _parts(line: str) -> Optional[_Part]:
    need(len(line) <= 16384, "A native line exceeds 16,384 characters.")
    content = line.split(";", 1)[0]
    if not content.strip():
        return None
    m = DIRECTIVE.match(content)
    need(m, "Malformed native directive: " + content[:80])
    offset = len(m.group(1)) + len(m.group(2)) + len(m.group(3) or "")
    raw = m.group(4) or ""
    part = _Part(m.group(2).lower(), raw, offset)
    pos = 0
    for piece in raw.split(","):
        lead = len(piece) - len(piece.lstrip())
        part.tokens.append((piece.strip(), offset + pos + lead, offset + pos + len(piece.rstrip())))
        pos += len(piece) + 1
    return part


def _field(fields, line, part, index, record, key, label, lo, hi, decimal=False):
    tok = part.tokens[index] if index < len(part.tokens) else None
    need(tok and tok[0], f"Missing {label} in {record}.")
    f = Field(f"{record}/{key}", record, key, label, line, tok[1], tok[2], tok[0], lo, hi, decimal=decimal)
    check_value(f, f.value)
    fields.append(f)


def _space_field(fields, line, part, index, record, key, label, lo, hi, choices=None):
    toks = list(re.finditer(r"\S+", part.raw))
    need(index < len(toks), f"Missing {label}.")
    t = toks[index]
    f = Field(f"{record}/{key}", record, key, label, line, part.offset + t.start(),
              part.offset + t.end(), t.group(0), lo, hi, choices)
    check_value(f, f.value)
    fields.append(f)


def _units(lines: List[str]):
    records, fields, ids = [], [], set()
    record, seen = None, set()
    for i, text in enumerate(lines):
        part = _parts(text)
        if not part:
            continue
        if part.key == "type":
            rid = part.raw.strip()
            need(rid and len(rid) <= 200 and rid.lower() not in ids, f"Missing or duplicate unit type: {rid}")
            ids.add(rid.lower())
            record, seen = rid, set()
            records.append(rid)
            continue
        need(record is not None, "Unit directives must follow a type record.")
        if part.key not in ("soldier", "stat_health", "stat_mental", "stat_cost"):
            continue
        need(part.key not in seen, f"Duplicate {part.key} in {record}.")
        seen.add(part.key)
        n = len(part.tokens)
        if part.key == "soldier":
            need(n == 4, "soldier requires model, count, extras and mass.")
            _field(fields, i, part, 1, record, "soldiers", "Soldiers", 1, 10000)
        elif part.key == "stat_health":
            need(n == 2, "stat_health requires soldier and mount health.")
            _field(fields, i, part, 0, record, "health", "Soldier health", 1, 10000)
            _field(fields, i, part, 1, record, "mount_health", "Mount health", 0, 10000)
        elif part.key == "stat_mental":
            need(3 <= n <= 4, "Unsupported stat_mental shape.")
            _field(fields, i, part, 0, record, "morale", "Morale", 0, 10000)
        else:
            need(6 <= n <= 8, "stat_cost requires 6 to 8 native values.")
            for k, tok in enumerate(part.tokens):
                need(re.fullmatch(r"\d+", tok[0]) and int(tok[0]) <= 10_000_000, f"Invalid stat_cost value {k + 1}.")
            _field(fields, i, part, 0, record, "recruit_turns", "Recruitment turns", 0, 10000)
            _field(fields, i, part, 1, record, "recruit_cost", "Recruitment cost", 0, 10_000_000)
            _field(fields, i, part, 2, record, "upkeep", "Upkeep", 0, 10_000_000)
    need(records and fields, "No editable native unit records were found.")
    return records, fields


def _campaign(lines: List[str]):
    records, fields, factions, seen = ["$campaign"], [], set(), set()
    faction, depth, campaign = None, 0, None
    for i, text in enumerate(lines):
        code = text.split(";", 1)[0]
        quoted = False
        for c in code:
            if c == '"':
                quoted = not quoted
            if not quoted and c == "{":
                depth += 1
            if not quoted and c == "}":
                depth -= 1
            need(depth >= 0, f"Unbalanced campaign braces at line {i + 1}.")
        need(not quoted, f"Unclosed campaign quote at line {i + 1}.")
        need(len(text) <= 16384, "A campaign line exceeds 16,384 characters.")
        if depth != 0 or not CAMPAIGN_LINE.match(code):
            continue
        part = _parts(text)
        if part.key == "campaign":
            need(campaign is None and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", part.raw.strip()),
                 "Missing or duplicate campaign identifier.")
            campaign = part.raw.strip()
            continue
        if part.key == "faction":
            faction = part.tokens[0][0] if part.tokens else ""
            need(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", faction) and faction.lower() not in factions,
                 "Invalid or duplicate campaign faction.")
            factions.add(faction.lower())
            records.append(faction)
            continue
        is_global = part.key in ("start_date", "end_date", "timescale")
        rid = "$campaign" if is_global else faction
        need(rid and f"{rid}/{part.key}" not in seen, f"Missing faction or duplicate {part.key}.")
        seen.add(f"{rid}/{part.key}")
        if part.key in ("start_date", "end_date"):
            need(len(part.raw.split()) == 2, "Dates require year and summer/winter.")
            start = part.key == "start_date"
            _space_field(fields, i, part, 0, rid, part.key + "_year", "Start year" if start else "End year",
                         -2147483648, 2147483647)
            _space_field(fields, i, part, 1, rid, part.key + "_season", "Start season" if start else "End season",
                         None, None, ("summer", "winter"))
        elif part.key == "timescale":
            _field(fields, i, part, 0, rid, "timescale", "Years per turn", 0.01, 1000, decimal=True)
        else:
            need(len(part.tokens) == 1, "Treasury requires one integer.")
            _field(fields, i, part, 0, rid, part.key, "Treasury" if part.key == "denari" else "King's purse",
                   -2147483648, 2147483647)
    need(depth == 0 and campaign is not None and any(f.key == "start_date_year" for f in fields)
         and any(f.key == "end_date_year" for f in fields),
         "Campaign must have balanced braces, campaign ID, start_date and end_date.")

    def find(key):
        return next((f.value for f in fields if f.record == "$campaign" and f.key == key), None)

    def when(year, season):
        return int(year) * 2 + (1 if season == "winter" else 0)
    need(when(find("start_date_year"), find("start_date_season")) <=
         when(find("end_date_year"), find("end_date_season")), "Campaign start must not be after its end.")
    return records, fields


@dataclass
class NativeDoc:
    path: str
    codec: Codec
    lines: List[str]
    records: List[str]
    fields: List[Field]


def open_native(data: bytes, path: str) -> NativeDoc:
    check_path(path)
    codec = decode(data)
    need(encode(codec.text, codec.encoding, codec.bom) == data, "Input cannot be preserved byte-exactly.")
    lines = re.split(r"\r?\n", codec.text)
    need(len(lines) <= 150000, "At most 150,000 native lines are supported.")
    records, fields = _units(lines) if path.endswith("/export_descr_unit.txt") else _campaign(lines)
    need(len({f.id for f in fields}) == len(fields), "Ambiguous editable field identity.")
    return NativeDoc(path, codec, lines, records, fields)


# -- the changeset ---------------------------------------------------------------
@dataclass
class NativeChange:
    path: str
    engine: str
    baseline: str
    before: bytes
    after: bytes
    #: (line number from 1, before, after)
    diff: List[Tuple[int, str, str]]
    #: (field label in its record, before, after)
    fields: List[Tuple[str, str, str]]


def _b64(value) -> bytes:
    need(isinstance(value, str), "Invalid base64 payload.")
    try:
        return base64.b64decode(value, validate=True)
    except ValueError:
        raise ForgeError("Invalid base64 payload.") from None


def validate(change: dict) -> NativeChange:
    need(isinstance(change, dict) and set(change) == KEYS, "Invalid changeset fields.")
    need(change["schema"] == SCHEMA and change["editor_version"] == EDITOR_VERSION
         and change["scope"] == "selected-native-file", "Unsupported changeset schema or scope.")
    need(change["engine"] in ("M2TW", "M2EX"), "Select M2TW or M2EX. RTW syntax is not supported.")
    need(isinstance(change["comparison_baseline"], str) and COMMIT.match(change["comparison_baseline"]),
         "The changeset has no 40-character comparison commit.")
    f = change["file"]
    need(isinstance(f, dict) and set(f) == FILE_KEYS, "Invalid file fields.")
    check_path(f["path"])
    need(isinstance(f["original_sha256"], str) and SHA.match(f["original_sha256"]) and
         isinstance(f["output_sha256"], str) and SHA.match(f["output_sha256"]), "Invalid file SHA-256.")
    before, after = _b64(f["original_base64"]), _b64(f["output_base64"])
    need(f["original_bytes"] == len(before) and f["output_bytes"] == len(after)
         and sha(before) == f["original_sha256"] and sha(after) == f["output_sha256"],
         "Changeset file size or SHA-256 mismatch.")
    orig, edit = open_native(before, f["path"]), open_native(after, f["path"])
    need(orig.codec.encoding == f["encoding"] and orig.codec.bom == f["bom"] and
         edit.codec.encoding == f["encoding"] and edit.codec.bom == f["bom"] and
         orig.codec.newline == edit.codec.newline, "Changeset encoding or line ending mismatch.")
    need(orig.records == edit.records, "Record identities changed outside supported edits.")
    need(len(orig.fields) == len(edit.fields), "Editable field set changed.")
    edited = {fl.id: fl for fl in edit.fields}
    differences = [fl for fl in orig.fields if fl.value != getattr(edited.get(fl.id), "value", None)]
    differences.sort(key=lambda fl: (fl.line, fl.start), reverse=True)
    replay = list(orig.lines)
    shown = []
    for fl in differences:
        new = edited.get(fl.id)
        need(new is not None, "Editable field was removed.")
        check_value(fl, new.value)
        replay[fl.line] = replay[fl.line][:fl.start] + new.value + replay[fl.line][fl.end:]
        record = "campaign" if fl.record == "$campaign" else fl.record
        shown.append((f"{record}: {fl.label}", fl.value, new.value))
    need(orig.codec.newline.join(replay) == edit.codec.text, "Changeset includes unsupported native changes.")
    diff = [(i + 1, a, b) for i, (a, b) in enumerate(zip(orig.lines, replay)) if a != b]
    return NativeChange(f["path"], change["engine"], change["comparison_baseline"], before, after,
                        diff, list(reversed(shown)))


def check_target(change: NativeChange, current: Optional[bytes], rollback: bool = False) -> None:
    """Refuse unless the mod's file is exactly what the change starts from."""
    expected = change.after if rollback else change.before
    need(current is not None, f"The mod has no {change.path}.")
    need(current == expected, f"{change.path} has changed since the changeset was made "
                              f"(SHA-256 {sha(current)[:12]}..., the changeset expects "
                              f"{sha(expected)[:12]}...). Refusing a stale "
                              f"{'rollback' if rollback else 'apply'}.")
