"""The Blender bridge: battle clips to Blender and back without breaking them.

TWIT writes a clip as a small JSON file (``.twitanim.json``) that the TWIT
Blender add-on (src/twit/anim/blender/twit_anim_bridge) imports as an armature
and an action, and exports back after the animator's changes. TWIT then puts
the keys back into the original .cas, keeping everything else of that file
(its scene chunk, other chunks, node flags and property texts) as it was, so a
clip that went to Blender and back unchanged is the same bytes.

The values cross unchanged. Each bone's rest pose in Blender is its base pose
place, turned the same way for every bone (a quarter turn about X, so the
game's y-up, z-forward space stands up in Blender's z-up, -y-forward view).
With that rest, a pose bone's rotation is the clip's own quaternion and its
location the clip's own translation key, so nothing is converted and nothing
drifts. The scene root the exporter adds is a bone too, so the hierarchy
stays exactly as it was.

The file:

    {"format": "twit-anim", "version": 1, "fps": 20, "source": "...",
     "cas_version": 3.22, "times": [...],
     "nodes": [{"name", "parent", "base": [x, y, z],
                "rot": [[i, j, k, w], ...] or [], "loc": [[x, y, z], ...] or []}],
     "mesh": {...}}            # optional: a model to animate against

Written for this project.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import struct
from typing import Dict, List, Optional, Sequence

from . import cas as cas_mod

FORMAT, VERSION = "twit-anim", 1
FORMATS = (FORMAT, "twex-anim")            # the second: clip files written up to 1.3.3
SUFFIX = ".twitanim.json"
ADDON_DIR = Path(__file__).parent / "blender" / "twit_anim_bridge"


class BridgeError(ValueError):
    pass


def _f(x: float) -> float:
    """A float32 value as the nearest short decimal that reads back as the same float32."""
    v = struct.unpack("<f", struct.pack("<f", x))[0]
    for digits in range(6, 10):
        s = float(f"{v:.{digits}g}")
        if struct.pack("<f", s) == struct.pack("<f", v):
            return s
    return v


def to_json(a: cas_mod.CasAnim, mesh: Optional[dict] = None) -> dict:
    out = {"format": FORMAT, "version": VERSION, "fps": cas_mod.FPS, "source": a.source,
           "cas_version": a.version, "times": [_f(t) for t in a.times], "nodes": []}
    for n in a.nodes:
        out["nodes"].append({"name": n.name, "parent": n.parent, "base": [_f(x) for x in n.base_pose],
                             "rot": [[_f(x) for x in q] for q in n.rkeys],
                             "loc": [[_f(x) for x in t] for t in n.tkeys]})
    if mesh:
        out["mesh"] = mesh
    return out


def write_json(a: cas_mod.CasAnim, path, mesh: Optional[dict] = None) -> Path:
    p = Path(path)
    p.write_text(json.dumps(to_json(a, mesh), separators=(",", ":")), encoding="utf-8")
    return p


def read_json(path) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("format") not in FORMATS:
        raise BridgeError(f"{path}: not a TWIT clip file (format {d.get('format')!r})")
    if int(d.get("version", 0)) > VERSION:
        raise BridgeError(f"{path}: written by a newer bridge (version {d.get('version')}); update TWIT")
    return d


def problems(d: dict) -> List[str]:
    out = []
    nodes = d.get("nodes") or []
    n_keys = len(d.get("times") or [])
    if not nodes:
        out.append("no bones")
    for k, n in enumerate(nodes):
        if not (-1 <= int(n.get("parent", -1)) < k):
            out.append(f"bone {n.get('name')}: its parent comes after it")
        for what in ("rot", "loc"):
            keys = n.get(what) or []
            if keys and len(keys) != n_keys:
                out.append(f"bone {n.get('name')}: {len(keys)} {what} keys for {n_keys} frames")
        for q in n.get("rot") or []:
            if len(q) != 4 or abs(math.sqrt(sum(x * x for x in q)) - 1.0) > 0.01:
                out.append(f"bone {n.get('name')}: a rotation that isn't a unit quaternion")
                break
    return out


def from_json(d: dict, template: Optional[cas_mod.CasAnim] = None) -> cas_mod.CasAnim:
    """A clip from the bridge file. With the original .cas as a template, everything but the keys and times
    comes from it (bones are matched by name, so a renamed or added bone is refused rather than guessed)."""
    bad = problems(d)
    if bad:
        raise BridgeError("; ".join(bad[:5]))
    nodes = d["nodes"]
    times = [float(t) for t in d["times"]]
    if template is None:
        names = [n["name"] for n in nodes]
        a = cas_mod.new_anim(names, [int(n["parent"]) for n in nodes],
                             [[tuple(q) for q in n["rot"]] for n in nodes],
                             [[tuple(t) for t in n["loc"]] for n in nodes],
                             [tuple(n["base"]) for n in nodes], len(times),
                             version=float(d.get("cas_version") or cas_mod.DEFAULT_VERSION),
                             source=d.get("source", ""))
        a.times = times
        a.scene_end = times[-1] if times else 0.0
        return a
    a = template.copy()
    if [n.name for n in a.nodes] != [n["name"] for n in nodes]:
        raise BridgeError("the bones differ from the template .cas (names or order); export it again from TWIT "
                          "or leave the template out")
    if [n.parent for n in a.nodes] != [int(n["parent"]) for n in nodes]:
        raise BridgeError("the bone hierarchy differs from the template .cas")
    a.times = times
    for n, src in zip(a.nodes, nodes):
        n.rkeys = [tuple(float(x) for x in q) for q in src["rot"]]
        n.tkeys = [tuple(float(x) for x in t) for t in src["loc"]]
        n.base_pose = tuple(float(x) for x in src["base"])
    return a


def mesh_json(ml, bone_names: Sequence[str]) -> dict:
    """A battle model for the animator to watch: its vertices in the bind pose, its triangles (the first
    variation of each group) and each vertex's two bones and weight, by bone name."""
    from . import mesh as mesh_mod
    m = ml.meshes[0]
    pos = m.stream(mesh_mod.POSITION, ("3f",))
    sb = mesh_mod.slot_bones(m, bone_names)
    main, second, weight = mesh_mod.slots_of(m)
    tris = mesh_mod.triangles(m, mesh_mod.pick_variations(m))
    return {"vertices": [[_f(pos.data[3 * k + i]) for i in range(3)] for k in range(m.num_vertices)],
            "triangles": [list(t) for t in tris],
            "skin": [[bone_names[sb[a]] if a in sb else None, bone_names[sb[b]] if b in sb else None, _f(w)]
                     for a, b, w in zip(main, second, weight)],
            "source": ml.source}


def rest_heads(d: dict) -> List[List[float]]:
    """Where each bone's head sits in Blender at rest: its base pose place in the game's space, turned a
    quarter turn about X ((x, y, z) -> (x, -z, y)). The add-on uses the same sums."""
    world: List[List[float]] = []
    for k, n in enumerate(d["nodes"]):
        b = n["base"]
        p = n["parent"]
        w = [world[p][i] + b[i] for i in range(3)] if 0 <= p < k else list(b)
        world.append(w)
    return [[w[0], -w[2], w[1]] for w in world]


def install_addon(dest) -> List[Path]:
    """Copy the add-on folder to dest (zip it there with --zip, or point Blender's add-on install at it)."""
    dest = Path(dest) / ADDON_DIR.name
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(ADDON_DIR.glob("*.py")):
        (dest / f.name).write_bytes(f.read_bytes())
        out.append(dest / f.name)
    return out


def addon_zip() -> bytes:
    """The add-on as a zip Blender's Install button takes."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(ADDON_DIR.glob("*.py")):
            z.write(f, f"{ADDON_DIR.name}/{f.name}")
    return buf.getvalue()
