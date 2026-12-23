"""The TWIT bridge's sums, kept free of Blender so TWIT's tests can check them.

The game's space is y up, z forward, x to the soldier's right. Blender's is z
up, -y forward. A quarter turn about X takes one to the other:
(x, y, z) -> (x, -z, y). Every bone rests at its base pose place, turned that
quarter turn, so a pose bone's rotation and location in Blender are the clip's
own quaternion and translation key, unchanged.

Written for the TWIT project.
"""
import json
import math

FORMAT, VERSION = "twit-anim", 1
FORMATS = (FORMAT, "twex-anim")            # the second: clip files written up to 1.3.3
QUARTER_X = (math.sqrt(0.5), math.sqrt(0.5), 0.0, 0.0)     # w, x, y, z: +90 degrees about X


def to_blender(v):
    return (v[0], -v[2], v[1])


def to_game(v):
    return (v[0], v[2], -v[1])


def rest_places(nodes):
    """Each bone's base pose place in the game's space, adding the base poses down the hierarchy."""
    world = []
    for k, n in enumerate(nodes):
        b = n["base"]
        p = n["parent"]
        world.append([world[p][i] + b[i] for i in range(3)] if 0 <= p < k else list(b))
    return world


def rest_heads(nodes):
    return [list(to_blender(w)) for w in rest_places(nodes)]


def quat_wxyz(q_ijkw):
    """The clip's (i, j, k, w) as Blender's (w, x, y, z)."""
    return (q_ijkw[3], q_ijkw[0], q_ijkw[1], q_ijkw[2])


def quat_ijkw(q_wxyz):
    return [q_wxyz[1], q_wxyz[2], q_wxyz[3], q_wxyz[0]]


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") not in FORMATS:
        raise ValueError("not a TWIT clip file (.twitanim.json)")
    if int(d.get("version", 0)) > VERSION:
        raise ValueError("written by a newer TWIT; update the add-on")
    return d


def write(path, d):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, separators=(",", ":"))


def bone_length(nodes, k, heads):
    """A length to draw bone k with: the distance to its first child, else a short stub."""
    for j, n in enumerate(nodes):
        if n["parent"] == k:
            d = math.dist(heads[k], heads[j])
            if d > 1e-3:
                return d
    return 0.05


def mesh_to_blender(mesh):
    """A TWIT mesh block's vertices in Blender's space, its triangles, and per bone the (vertex, weight) list."""
    verts = [to_blender(v) for v in mesh["vertices"]]
    groups = {}
    for k, (a, b, w) in enumerate(mesh["skin"]):
        if a:
            groups.setdefault(a, []).append((k, float(w)))
        if b and b != a and w < 0.9999:
            groups.setdefault(b, []).append((k, 1.0 - float(w)))
    return verts, [tuple(t) for t in mesh["triangles"]], groups
