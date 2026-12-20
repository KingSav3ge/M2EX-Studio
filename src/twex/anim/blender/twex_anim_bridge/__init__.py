"""TWEX animation bridge for Blender: import a Medieval II / Rome battle clip that TWEX exported
(.twexanim.json), animate it, and export it back for TWEX to put into the .cas.

Install: Edit > Preferences > Add-ons > Install..., pick the zip TWEX writes
(twex anim blender-addon), and tick "Import-Export: TWEX animation bridge".
File > Import > TWEX clip (.twexanim.json); File > Export > TWEX clip.

Keep the bones as they are (names, parents, rest pose): TWEX refuses a clip whose bones changed, because
the game's skeleton wouldn't match it. Key rotations and locations in quaternion mode; one key per frame
is written back, at 20 frames a second.

Written for the TWEX project.
"""
bl_info = {
    "name": "TWEX animation bridge",
    "author": "TWEX (T!DEMarch Studios)",
    "version": (1, 1, 0),
    "blender": (2, 93, 0),
    "location": "File > Import / Export > TWEX clip (.twexanim.json)",
    "description": "Battle clips (.cas) from TWEX to Blender and back",
    "category": "Import-Export",
}

import json

try:
    import bpy
    from bpy.props import StringProperty
    from bpy_extras.io_utils import ExportHelper, ImportHelper
    from mathutils import Matrix, Quaternion, Vector
except ImportError:          # imported outside Blender (TWEX's tests use helpers only)
    bpy = None

from . import helpers

if bpy is not None:

    def _quarter():
        return Quaternion(helpers.QUARTER_X).to_matrix().to_4x4()

    def import_clip(context, path):
        d = helpers.read(path)
        nodes = d["nodes"]
        heads = helpers.rest_heads(nodes)
        name = (d.get("source") or "clip").replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0] or "clip"
        arm = bpy.data.armatures.new(name)
        obj = bpy.data.objects.new(name, arm)
        context.collection.objects.link(obj)
        context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="EDIT")
        ebs = []
        for k, n in enumerate(nodes):
            eb = arm.edit_bones.new(n["name"])
            eb.head = Vector(heads[k])
            eb.tail = Vector(heads[k]) + Vector((0.0, 0.0, helpers.bone_length(nodes, k, heads)))
            eb.roll = 0.0
            eb.matrix = Matrix.Translation(Vector(heads[k])) @ _quarter()
            ebs.append(eb)
        for k, n in enumerate(nodes):
            if 0 <= n["parent"] < k:
                ebs[k].parent = ebs[n["parent"]]
                ebs[k].use_connect = False
        names = [eb.name for eb in ebs]
        bpy.ops.object.mode_set(mode="POSE")
        frames = len(d["times"])
        scene = context.scene
        scene.render.fps = int(d.get("fps", 20))
        scene.frame_start, scene.frame_end = 0, max(frames - 1, 0)
        obj.animation_data_create()
        obj.animation_data.action = bpy.data.actions.new(name + "_action")
        for k, n in enumerate(nodes):
            pb = obj.pose.bones[names[k]]
            pb.rotation_mode = "QUATERNION"
            for f in range(frames):
                if n["rot"]:
                    pb.rotation_quaternion = helpers.quat_wxyz(n["rot"][min(f, len(n["rot"]) - 1)])
                    pb.keyframe_insert("rotation_quaternion", frame=f)
                if n["loc"]:
                    pb.location = n["loc"][min(f, len(n["loc"]) - 1)]
                    pb.keyframe_insert("location", frame=f)
        bpy.ops.object.mode_set(mode="OBJECT")
        obj["twex_meta"] = json.dumps({"source": d.get("source", ""), "cas_version": d.get("cas_version"),
                                       "times": d["times"], "fps": d.get("fps", 20),
                                       "nodes": [{"name": n["name"], "parent": n["parent"], "base": n["base"],
                                                  "rot": bool(n["rot"]), "loc": bool(n["loc"])} for n in nodes],
                                       "bone_names": names})
        if d.get("mesh"):
            _import_mesh(context, obj, d["mesh"], name)
        return obj

    def _import_mesh(context, arm_obj, mesh, name):
        verts, tris, groups = helpers.mesh_to_blender(mesh)
        me = bpy.data.meshes.new(name + "_model")
        me.from_pydata(verts, [], tris)
        me.update()
        mo = bpy.data.objects.new(name + "_model", me)
        context.collection.objects.link(mo)
        for bone, pairs in groups.items():
            vg = mo.vertex_groups.new(name=bone)
            for k, w in pairs:
                vg.add([k], w, "REPLACE")
        mod = mo.modifiers.new("Armature", "ARMATURE")
        mod.object = arm_obj
        mo.parent = arm_obj

    def export_clip(context, obj, path):
        meta = json.loads(obj.get("twex_meta", "{}"))
        if not meta:
            raise ValueError("this armature didn't come from a TWEX clip; import the clip first")
        scene = context.scene
        frames = scene.frame_end - scene.frame_start + 1
        keyed = _keyed_bones(obj)
        out_nodes = []
        cur = scene.frame_current
        samples = {n["name"]: {"rot": [], "loc": []} for n in meta["nodes"]}
        for f in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(f)
            for n in meta["nodes"]:
                pb = obj.pose.bones.get(n["name"])
                if pb is None:
                    raise ValueError("bone %s is missing; keep the bones as imported" % n["name"])
                rot_k, loc_k = keyed.get(n["name"], (n["rot"], n["loc"]))
                if rot_k:
                    q = pb.rotation_quaternion.normalized()
                    samples[n["name"]]["rot"].append(helpers.quat_ijkw(tuple(q)))
                if loc_k:
                    samples[n["name"]]["loc"].append(list(pb.location))
        scene.frame_set(cur)
        for n in meta["nodes"]:
            out_nodes.append({"name": n["name"], "parent": n["parent"], "base": n["base"],
                              "rot": samples[n["name"]]["rot"], "loc": samples[n["name"]]["loc"]})
        fps = scene.render.fps / (scene.render.fps_base or 1.0)
        times = meta["times"] if len(meta["times"]) == frames else [k / fps for k in range(frames)]
        helpers.write(path, {"format": helpers.FORMAT, "version": helpers.VERSION, "fps": meta.get("fps", 20),
                             "source": meta.get("source", ""), "cas_version": meta.get("cas_version"),
                             "times": times, "nodes": out_nodes})

    def _keyed_bones(obj):
        out = {}
        ad = obj.animation_data
        act = ad.action if ad else None
        if act is None:
            return out
        try:
            curves = list(act.fcurves)
        except AttributeError:             # newer Blender: curves live in the action's layers
            return out
        for fc in curves:
            dp = fc.data_path
            if not dp.startswith('pose.bones["'):
                continue
            bone = dp.split('"')[1]
            r, l_ = out.get(bone, (False, False))
            out[bone] = (r or dp.endswith("rotation_quaternion"), l_ or dp.endswith("location"))
        return out

    class TWEX_OT_import(bpy.types.Operator, ImportHelper):
        bl_idname = "twex.import_clip"
        bl_label = "Import TWEX clip"
        filename_ext = ".json"
        filter_glob: StringProperty(default="*.twexanim.json;*.json", options={"HIDDEN"})

        def execute(self, context):
            try:
                import_clip(context, self.filepath)
            except (ValueError, KeyError, OSError) as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            return {"FINISHED"}

    class TWEX_OT_export(bpy.types.Operator, ExportHelper):
        bl_idname = "twex.export_clip"
        bl_label = "Export TWEX clip"
        filename_ext = ".twexanim.json"
        filter_glob: StringProperty(default="*.twexanim.json", options={"HIDDEN"})

        def execute(self, context):
            obj = context.active_object
            if obj is None or obj.type != "ARMATURE":
                self.report({"ERROR"}, "Select the clip's armature first")
                return {"CANCELLED"}
            try:
                export_clip(context, obj, self.filepath)
            except (ValueError, KeyError, OSError) as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            return {"FINISHED"}

    def _menu_import(self, context):
        self.layout.operator(TWEX_OT_import.bl_idname, text="TWEX clip (.twexanim.json)")

    def _menu_export(self, context):
        self.layout.operator(TWEX_OT_export.bl_idname, text="TWEX clip (.twexanim.json)")

    def register():
        bpy.utils.register_class(TWEX_OT_import)
        bpy.utils.register_class(TWEX_OT_export)
        bpy.types.TOPBAR_MT_file_import.append(_menu_import)
        bpy.types.TOPBAR_MT_file_export.append(_menu_export)

    def unregister():
        bpy.types.TOPBAR_MT_file_export.remove(_menu_export)
        bpy.types.TOPBAR_MT_file_import.remove(_menu_import)
        bpy.utils.unregister_class(TWEX_OT_export)
        bpy.utils.unregister_class(TWEX_OT_import)

else:
    def register():
        raise RuntimeError("this is a Blender add-on; install it in Blender")

    def unregister():
        pass
