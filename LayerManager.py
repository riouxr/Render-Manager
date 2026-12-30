import bpy
import os
import pathlib
import inspect

# --------------------------------------------------------------------------
# GLOBAL CLIPBOARD + Helpers for Copy/Paste
# --------------------------------------------------------------------------
def get_latest_input(node):
    if bpy.app.version >= (5, 0, 0):
        return node.inputs[-2]
    else:
        return node.inputs[-1]

def get_output_slots(node):
    if bpy.app.version >= (5, 0, 0):
        return node.file_output_items
    else:
        return node.layer_slots

def get_output_slot_by_name(node, slot_name):
    slots = get_output_slots(node)
    for slot in slots:
        if slot.name == slot_name:
            target_slot = slot
            return target_slot

def create_mix_node(node_tree, use_clamp):

    if bpy.app.version >= (5, 0, 0):
        mix_node = node_tree.nodes.new('ShaderNodeMix')
        mix_node.clamp_result = use_clamp
        return mix_node

    else:
        mix_node = node_tree.nodes.new('CompositorNodeMixRGB')
        mix_node.use_clamp = use_clamp
        return mix_node


def get_pass_name(pass_name):
    if pass_name == "volume_direct": 
        if bpy.app.version >= (5, 0, 0):
            return "Volume Direct"
        else:
            return "VolumeDir"
    if pass_name == "volume_indirect": 
        if bpy.app.version >= (5, 0, 0):
            return "Volume Indirect"
        else:
            return "VolumeInd"

    if pass_name == "alpha": 
        if bpy.app.version >= (5, 0, 0):
            return "Alpha"
        else:
            return "Alpha"

    if pass_name == "normal": 
        if bpy.app.version >= (5, 0, 0):
            return "Normal"
        else:
            return "Normal"

    if pass_name == "diffuse_direct": 
        if bpy.app.version >= (5, 0, 0):
            return "Diffuse Direct"
        else:
            return "DiffDir"

    if pass_name == "diffuse_indirect": 
        if bpy.app.version >= (5, 0, 0):
            return "Diffuse Indirect"
        else:
            return "DiffInd"

    if pass_name == "diffuse_color": 
        if bpy.app.version >= (5, 0, 0):
            return "Diffuse Color"
        else:
            return "DiffCol"

    if pass_name == "glossy_direct": 
        if bpy.app.version >= (5, 0, 0):
            return "Glossy Direct"
        else:
            return "GlossDir"

    if pass_name == "glossy_indirect": 
        if bpy.app.version >= (5, 0, 0):
            return "Glossy Indirect"
        else:
            return "GlossInd"

    if pass_name == "glossy_color": 
        if bpy.app.version >= (5, 0, 0):
            return "Glossy Color"
        else:
            return "GlossCol"

    if pass_name == "transmission_direct": 
        if bpy.app.version >= (5, 0, 0):
            return "Transmission Direct"
        else:
            return "TransDir"

    if pass_name == "transmission_indirect": 
        if bpy.app.version >= (5, 0, 0):
            return "Transmission Indirect"
        else:
            return "TransInd"

    if pass_name == "transmission_color": 
        if bpy.app.version >= (5, 0, 0):
            return "Transmission Color"
        else:
            return "TransCol"

    if pass_name == "transparent": 
        if bpy.app.version >= (5, 0, 0):
            return "Transparent"
        else:
            return "Transp"




# --------------------------------------------------------------------------
# Passes turned on by Render Manager itself
# --------------------------------------------------------------------------
# Some options need render passes the artist did not ask for (the denoiser needs
# Normal, "Combine" needs direct + indirect + color). Those passes are remembered
# on the view layer so they can be:
#   - kept out of the EXR (they are only ingredients, not requested outputs)
#   - turned back off as soon as the option that needed them is turned off
AUTO_PASSES_KEY = "render_manager_auto_passes"


def auto_pass_id(prop_path, prop_name):
    return f"{prop_path}:{prop_name}"


def get_auto_passes(view_layer):
    return [p for p in str(view_layer.get(AUTO_PASSES_KEY, "")).split(",") if p]


def set_auto_passes(view_layer, pass_ids):
    if pass_ids:
        view_layer[AUTO_PASSES_KEY] = ",".join(pass_ids)
    elif AUTO_PASSES_KEY in view_layer:
        del view_layer[AUTO_PASSES_KEY]


def _pass_container(view_layer, prop_path):
    return getattr(view_layer, prop_path, None) if prop_path else view_layer


def restore_auto_passes(view_layer):
    """Turn off every pass Render Manager enabled last time, giving back the artist's own selection."""
    for pass_id in get_auto_passes(view_layer):
        prop_path, _, prop_name = pass_id.partition(":")
        container = _pass_container(view_layer, prop_path)
        if container is not None and hasattr(container, prop_name):
            setattr(container, prop_name, False)
    set_auto_passes(view_layer, [])


def auto_enable_pass(view_layer, prop_path, prop_name):
    """Enable a pass because an option needs it. Passes the artist already enabled are left alone."""
    container = _pass_container(view_layer, prop_path)
    if container is None or not hasattr(container, prop_name):
        return
    if getattr(container, prop_name):
        return
    setattr(container, prop_name, True)
    pass_ids = get_auto_passes(view_layer)
    pass_ids.append(auto_pass_id(prop_path, prop_name))
    set_auto_passes(view_layer, pass_ids)


def auto_pass_socket_names(view_layer):
    """Render Layers socket names of the passes Render Manager enabled by itself."""
    names = {
        ":use_pass_normal": "Normal",
        ":use_pass_diffuse_direct": get_pass_name("diffuse_direct"),
        ":use_pass_diffuse_indirect": get_pass_name("diffuse_indirect"),
        ":use_pass_diffuse_color": get_pass_name("diffuse_color"),
        ":use_pass_glossy_direct": get_pass_name("glossy_direct"),
        ":use_pass_glossy_indirect": get_pass_name("glossy_indirect"),
        ":use_pass_glossy_color": get_pass_name("glossy_color"),
        ":use_pass_transmission_direct": get_pass_name("transmission_direct"),
        ":use_pass_transmission_indirect": get_pass_name("transmission_indirect"),
        ":use_pass_transmission_color": get_pass_name("transmission_color"),
        "eevee:use_pass_transparent": get_pass_name("transparent"),
    }
    return {names[p] for p in get_auto_passes(view_layer) if p in names}


# Passes "Combine" needs for each combined output. A group is only combined when
# the artist enabled at least one of its passes on that layer.
COMBINE_GROUPS_CYCLES = [
    [("", "use_pass_diffuse_direct"), ("", "use_pass_diffuse_indirect"), ("", "use_pass_diffuse_color")],
    [("", "use_pass_glossy_direct"), ("", "use_pass_glossy_indirect"), ("", "use_pass_glossy_color")],
    [("", "use_pass_transmission_direct"), ("", "use_pass_transmission_indirect"), ("", "use_pass_transmission_color")],
]
COMBINE_GROUPS_EEVEE = [
    [("", "use_pass_diffuse_direct"), ("", "use_pass_diffuse_color")],
    [("", "use_pass_glossy_direct"), ("", "use_pass_glossy_color")],
]


def enable_combine_groups(view_layer, groups):
    for group in groups:
        wanted = any(
            getattr(_pass_container(view_layer, path), name, False)
            for path, name in group
            if _pass_container(view_layer, path) is not None
        )
        if wanted:
            for path, name in group:
                auto_enable_pass(view_layer, path, name)


def find_other_scene_layers(node_tree, scene):
    """(scene, view layer) for each Render Layers node in the tree that points at another scene."""
    found = []
    for node in node_tree.nodes:
        if node.bl_idname != "CompositorNodeRLayers":
            continue
        other = getattr(node, "scene", None)
        if other is None or other == scene:
            continue
        view_layer = other.view_layers.get(node.layer)
        if view_layer is not None and (other, view_layer) not in found:
            found.append((other, view_layer))
    return found


RENDER_MANAGER_CLIPBOARD = {}

def gather_layer_settings(layer):
    """
    Gather pass properties from a given layer (and sub-objects if needed),
    storing them in a dict. Adjust or add pass properties as desired.
    """
    data = {}
    props_to_copy = [
        ("", "use_pass_combined"),
        ("", "use_pass_z"),
        ("", "use_pass_mist"),
        ("", "use_pass_normal"),
        ("", "use_pass_position"),
        ("", "use_pass_uv"),
        ("", "use_pass_object_index"),
        ("", "use_pass_material_index"),
        ("", "use_pass_ambient_occlusion"),
        ("", "use_pass_emit"),
        ("", "use_pass_environment"),
        ("", "use_pass_diffuse_direct"),
        ("", "use_pass_diffuse_indirect"),
        ("", "use_pass_diffuse_color"),
        ("", "use_pass_glossy_direct"),
        ("", "use_pass_glossy_indirect"),
        ("", "use_pass_glossy_color"),
        ("", "use_pass_transmission_direct"),
        ("", "use_pass_transmission_indirect"),
        ("", "use_pass_transmission_color"),
        ("", "use_pass_subsurface_direct"),
        ("cycles", "use_pass_volume_direct"),
        ("cycles", "use_pass_volume_indirect"),
        ("", "use_pass_subsurface_indirect"),
        ("", "use_pass_subsurface_color"),
        ("", "use_pass_cryptomatte_object"),
        ("", "use_pass_cryptomatte_material"),
        ("", "use_pass_cryptomatte_asset"),
        ("", "pass_cryptomatte_depth"),
        ("", "pass_cryptomatte_accurate"),
        ("eevee", "use_pass_transparent"),
        ("cycles", "denoising_store_passes"),
        ("cycles", "use_pass_shadow_catcher"),
    ]

    for prop_path, prop_name in props_to_copy:
        container = getattr(layer, prop_path, None) if prop_path else layer
        if container and hasattr(container, prop_name):
            data[(prop_path, prop_name)] = getattr(container, prop_name)

    return data

def set_exr_compression(node, codec, level):
    """Set the EXR codec of a File Output node, plus the level for DWAA/DWAB.

    Blender has no dedicated DWA level property: it uses the format's quality.
    """
    node.format.exr_codec = codec
    if codec in {"DWAA", "DWAB"}:
        node.format.quality = level

def update_exr_compression(self, context):
    for scene in bpy.data.scenes:
        if bpy.app.version >= (5, 0, 0):
            node_tree = scene.compositing_node_group
        else:
            node_tree = scene.node_tree if scene.use_nodes else None
        if node_tree is None:
            continue
        for node in node_tree.nodes:
            if isinstance(node, bpy.types.CompositorNodeOutputFile):
                if "Color Output" in node.label:
                    codec = scene.render_manager.beauty_compression
                elif "Data Output" in node.label:
                    codec = scene.render_manager.data_compression
                elif "Noisy Output" in node.label or "Backup Output" in node.label:
                    codec = scene.render_manager.beauty_compression
                else:
                    continue
                set_exr_compression(node, codec, scene.render_manager.dwaa_compression_level)

def apply_layer_settings(layer, settings):
    """
    Apply the previously copied settings to layer.
    We skip any property that does not exist on this layer.
    """
    for (prop_path, prop_name), value in settings.items():
        container = getattr(layer, prop_path, None) if prop_path else layer
        if container and hasattr(container, prop_name):
            setattr(container, prop_name, value)

# --------------------------------------------------------------------------
# Helpers to get/set the "render use" property for a View Layer
# --------------------------------------------------------------------------

def get_use_prop(view_layer):
    """Get the render toggle property (varies by Blender version)."""
    if hasattr(view_layer, "use"):
        return view_layer.use
    elif hasattr(view_layer, "use_for_render"):
        return view_layer.use_for_render
    return True

def set_use_prop(view_layer, value):
    """Set the render toggle property (varies by Blender version)."""
    if hasattr(view_layer, "use"):
        view_layer.use = value
    elif hasattr(view_layer, "use_for_render"):
        view_layer.use_for_render = value

# --------------------------------------------------------------------------
# PASS DEFINITIONS + get_pass_groups_for_engine
# --------------------------------------------------------------------------

CYCLES_PASS_GROUPS = [
    ("Main Pass", [("", "use_pass_combined", "Combined")]),
    ("Data Passes", [
        ("", "use_pass_z", "Z"),
        ("", "use_pass_mist", "Mist"),
        ("", "use_pass_normal", "Normal"),
        ("", "use_pass_position", "Position"),
        ("", "use_pass_uv", "UV"),
        ("", "use_pass_vector", "Vector"),
        ("", "use_pass_object_index", "Object Index"),
        ("", "use_pass_material_index", "Material Index"),
        ("cycles", "denoising_store_passes", "Denoising Data"),
    ]),
    ("Light Passes", [
        ("", "use_pass_ambient_occlusion", "Ambient Occlusion"),
        ("", "use_pass_emit", "Emission"),
        ("", "use_pass_environment", "Environment"),
        ("", "use_pass_diffuse_direct", "Diffuse Direct"),
        ("", "use_pass_diffuse_indirect", "Diffuse Indirect"),
        ("", "use_pass_diffuse_color", "Diffuse Color"),
        ("", "use_pass_glossy_direct", "Glossy Direct"),
        ("", "use_pass_glossy_indirect", "Glossy Indirect"),
        ("", "use_pass_glossy_color", "Glossy Color"),
        ("", "use_pass_transmission_direct", "Transmission Direct"),
        ("", "use_pass_transmission_indirect", "Transmission Indirect"),
        ("", "use_pass_transmission_color", "Transmission Color"),
        ("cycles", "use_pass_volume_direct", "Volume Direct"),
        ("cycles", "use_pass_volume_indirect", "Volume Indirect"),
        ("cycles", "use_pass_shadow_catcher", "Shadow Catcher"),
    ]),
    ("Cryptomatte", [
        ("", "use_pass_cryptomatte_object", "Crypto Object"),
        ("", "use_pass_cryptomatte_material", "Crypto Material"),
        ("", "use_pass_cryptomatte_asset", "Crypto Asset"),
        ("", "pass_cryptomatte_depth", "Levels (Depth)"),
        ("", "pass_cryptomatte_accurate", "Accurate"),
    ]),
]

EEVEE_PASS_GROUPS = [
    ("Main Pass", [("", "use_pass_combined", "Combined")]),
    ("Data Passes", [
        ("", "use_pass_z", "Z"),
        ("", "use_pass_mist", "Mist"),
        ("", "use_pass_normal", "Normal"),
        ("", "use_pass_position", "Position"),
        ("", "use_pass_vector", "Vector"),
    ]),
    ("Light Passes", [
        ("", "use_pass_diffuse_direct", "Diffuse Light"),
        ("", "use_pass_diffuse_color", "Diffuse Color"),
        ("", "use_pass_glossy_direct", "Specular Light"),
        ("", "use_pass_glossy_color", "Specular Color"),
        ("", "use_pass_emit", "Emission"),
        ("", "use_pass_environment", "Environment"),
        ("", "use_pass_shadow", "Shadow"),
        ("", "use_pass_ambient_occlusion", "Ambient Occlusion"),
        ("eevee", "use_pass_transparent", "Transparent"),
    ]),
    ("Cryptomatte", [
        ("", "use_pass_cryptomatte_object", "Crypto Object"),
        ("", "use_pass_cryptomatte_material", "Crypto Material"),
        ("", "use_pass_cryptomatte_asset", "Crypto Asset"),
        ("", "pass_cryptomatte_depth", "Levels (Depth)"),
        ("", "pass_cryptomatte_accurate", "Accurate"),
    ]),
]


def get_pass_groups_for_engine(engine):
    """
    Return pass groups based on the engine name.
    Handles 'BLENDER_EEVEE_NEXT' or 'BLENDER_CYCLES' by substring check.
    """
    eng_up = engine.upper()
    if "CYCLES" in eng_up:
        return CYCLES_PASS_GROUPS
    elif "EEVEE" in eng_up:
        return EEVEE_PASS_GROUPS
    else:
        return []

# --------------------------------------------------------------------------
# Eevee-specific Denoise Helper
# --------------------------------------------------------------------------

def eevee_denoise_if_available(
    pass_name,
    per_layer_node,
    layer_color_node,
    node_tree,
    x_pos,
    y_pos,
    column_spacing,
    noisy_passes,
    y_offset=0
):
    if (
        pass_name in per_layer_node.outputs and
        not per_layer_node.outputs[pass_name].is_unavailable and
        "Normal" in per_layer_node.outputs and
        not per_layer_node.outputs["Normal"].is_unavailable and
        get_pass_name("diffuse_color") in per_layer_node.outputs and
        not per_layer_node.outputs[get_pass_name("diffuse_color")].is_unavailable
    ):
        denoise_pass(
            node_tree,
            pass_name,
            per_layer_node.outputs[pass_name],
            per_layer_node.outputs[get_pass_name("normal")],
            per_layer_node.outputs[get_pass_name("diffuse_color")],
            layer_color_node,
            x_pos + column_spacing + 300,
            y_pos + y_offset,
            noisy_passes,
        )
    else:
        pass

# --------------------------------------------------------------------------
# Switch View Layer Operators
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_switch_layer(bpy.types.Operator):
    """Switch View Layer"""
    bl_idname = "wm.switch_view_layer"
    bl_label = "Switch View Layer"
    layer_index: bpy.props.IntProperty()

    def execute(self, context):
        scene = context.scene
        vl = scene.view_layers[self.layer_index]
        context.window.view_layer = vl
        for screen in bpy.data.screens:
            for area in screen.areas:
                area.tag_redraw()
        return {"FINISHED"}

# --------------------------------------------------------------------------
# Reorder View Layer Operators
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_reorder_view_layer(bpy.types.Operator):
    """Reorder View Layer"""
    bl_idname = "wm.reorder_view_layer"
    bl_label = "Reorder View Layer"
    direction: bpy.props.EnumProperty(items=[("UP", "Up", "Up"), ("DOWN", "Down", "Down")])

    def execute(self, context):
        scene = context.scene
        active_index = None
        for i, vl in enumerate(context.scene.view_layers):
            if vl == context.view_layer:
                active_index = i
                break
        if self.direction == "DOWN" and len(context.scene.view_layers) > active_index + 1:
            scene.view_layers.move(active_index, active_index + 1)
        if self.direction == "UP" and active_index - 1 >= 0:
            scene.view_layers.move(active_index, active_index - 1)
        for screen in bpy.data.screens:
            for area in screen.areas:
                area.tag_redraw()
        return {"FINISHED"}

# --------------------------------------------------------------------------
# COPY & PASTE Operators
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_copy_layer_settings(bpy.types.Operator):
    """Copy all pass settings from this View Layer into an internal clipboard"""
    bl_idname = "wm.copy_layer_settings"
    bl_label = "Copy Layer Settings"
    layer_index: bpy.props.IntProperty()

    def execute(self, context):
        scene = context.scene
        vl = scene.view_layers[self.layer_index]
        global RENDER_MANAGER_CLIPBOARD
        RENDER_MANAGER_CLIPBOARD = gather_layer_settings(vl)
        self.report({"INFO"}, f"Copied settings from layer '{vl.name}'.")
        return {"FINISHED"}

class RENDER_MANAGER_OT_paste_layer_settings(bpy.types.Operator):
    """Paste the previously copied pass settings into this View Layer"""
    bl_idname = "wm.paste_layer_settings"
    bl_label = "Paste Layer Settings"
    layer_index: bpy.props.IntProperty()

    def execute(self, context):
        global RENDER_MANAGER_CLIPBOARD
        scene = context.scene
        vl = scene.view_layers[self.layer_index]
        if not RENDER_MANAGER_CLIPBOARD:
            self.report({"WARNING"}, "No copied settings found. Please copy first.")
            return {"CANCELLED"}
        apply_layer_settings(vl, RENDER_MANAGER_CLIPBOARD)
        self.report({"INFO"}, f"Pasted settings onto layer '{vl.name}'.")
        return {"FINISHED"}

# --------------------------------------------------------------------------
# Operator: Render Layer Settings (Spreadsheet)
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_keep_auto_pass(bpy.types.Operator):
    """Render Manager turned this pass on because Combine or Per Pass Denoising needs it. It is rendered but not written to the EXR, and it is turned off again when no longer needed. Click to keep it as a regular pass that is written to the EXR"""
    bl_idname = "wm.render_manager_keep_auto_pass"
    bl_label = "Keep Pass"
    bl_options = {"REGISTER", "UNDO"}

    layer_index: bpy.props.IntProperty()
    pass_id: bpy.props.StringProperty()

    def execute(self, context):
        view_layers = context.scene.view_layers
        if not 0 <= self.layer_index < len(view_layers):
            return {'CANCELLED'}
        vl = view_layers[self.layer_index]
        set_auto_passes(vl, [p for p in get_auto_passes(vl) if p != self.pass_id])
        self.report({'INFO'}, "Pass kept. Press Create Render Nodes to write it to the EXR.")
        return {'FINISHED'}


class RENDER_MANAGER_OT_view_layer_settings(bpy.types.Operator):
    """Show a pop-up table to toggle passes per View Layer."""
    bl_idname = "wm.view_layer_settings"
    bl_label = "Render Layer Settings"

    def invoke(self, context, event):
        screen_width = context.window.width
        max_width = screen_width - 20
        scene = context.scene
        view_layers = scene.view_layers
        num_view_layers = len(view_layers)
        base_width = 500
        column_width = 100
        total_width = base_width + (num_view_layers * column_width)
        width = min(total_width, max_width)
        return context.window_manager.invoke_props_dialog(self, width=width)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        view_layers = scene.view_layers
        if not view_layers:
            layout.label(text="No View Layers found.")
            return
        engine = scene.render.engine
        pass_groups = get_pass_groups_for_engine(engine)
        if not pass_groups:
            layout.label(text=f"No passes defined for engine: {engine}")
            return

        # Table header row
        header = layout.row(align=True)
        split = header.split(factor=0.2, align=True)
        split.label(text="Passes")
        sub = split.split(factor=1.0, align=True)
        for i, vl in enumerate(view_layers):
            if i < len(view_layers) - 1:
                col_split = sub.split(factor=1.0 / (len(view_layers) - i), align=True)
                col_split.label(text=vl.name)
                sub = col_split
            else:
                sub.label(text=vl.name)

        # Render On/Off and Copy/Paste Rows
        box_render_toggle = layout.box()
        row = box_render_toggle.row(align=True)
        row_split = row.split(factor=0.2, align=True)
        row_split.label(text="Rendering")
        sub_rend = row_split.split(factor=1.0, align=True)
        for i, vl in enumerate(view_layers):
            if i < len(view_layers) - 1:
                col_split = sub_rend.split(factor=1.0 / (len(view_layers) - i), align=True)
                if hasattr(vl, "use"):
                    col_split.prop(vl, "use", text="")
                elif hasattr(vl, "use_for_render"):
                    col_split.prop(vl, "use_for_render", text="")
                else:
                    col_split.label(text="N/A")
                sub_rend = col_split
            else:
                if hasattr(vl, "use"):
                    sub_rend.prop(vl, "use", text="")
                elif hasattr(vl, "use_for_render"):
                    sub_rend.prop(vl, "use_for_render", text="")
                else:
                    sub_rend.label(text="N/A")

        row_cp = box_render_toggle.row(align=True)
        row_cp_split = row_cp.split(factor=0.2, align=True)
        row_cp_split.label(text="Copy/Paste")
        sub_cp = row_cp_split.split(factor=1.0, align=True)
        for i, vl in enumerate(view_layers):
            if i < len(view_layers) - 1:
                col_split_cp = sub_cp.split(factor=1.0 / (len(view_layers) - i), align=True)
                row_icons = col_split_cp.row(align=True)
                op_copy = row_icons.operator("wm.copy_layer_settings", text="", icon="COPYDOWN")
                op_copy.layer_index = i
                op_paste = row_icons.operator("wm.paste_layer_settings", text="", icon="PASTEDOWN")
                op_paste.layer_index = i
                sub_cp = col_split_cp
            else:
                row_icons = sub_cp.row(align=True)
                op_copy = row_icons.operator("wm.copy_layer_settings", text="", icon="COPYDOWN")
                op_copy.layer_index = i
                op_paste = row_icons.operator("wm.paste_layer_settings", text="", icon="PASTEDOWN")
                op_paste.layer_index = i

        for group_title, pass_list in pass_groups:
            valid_rows = []
            for prop_path, prop_name, prop_label in pass_list:
                any_layer_has_it = False
                for vl in view_layers:
                    data_ref = getattr(vl, prop_path, None) if prop_path else vl
                    if data_ref and hasattr(data_ref, prop_name):
                        any_layer_has_it = True
                        break
                if any_layer_has_it:
                    valid_rows.append((prop_path, prop_name, prop_label))
            if not valid_rows:
                continue
            box = layout.box()
            box.label(text=group_title)
            for prop_path, prop_name, prop_label in valid_rows:
                row = box.row(align=True)
                row_split = row.split(factor=0.2, align=True)
                row_split.label(text=prop_label)
                sub2 = row_split.split(factor=1.0, align=True)
                for j, vl in enumerate(view_layers):
                    data_ref = getattr(vl, prop_path, None) if prop_path else vl
                    if j < len(view_layers) - 1:
                        subcol = sub2.split(factor=1.0 / (len(view_layers) - j), align=True)
                    else:
                        subcol = sub2
                    if data_ref and hasattr(data_ref, prop_name):
                        if auto_pass_id(prop_path, prop_name) in get_auto_passes(vl):
                            # Turned on by Render Manager, not by the artist
                            op = subcol.operator("wm.render_manager_keep_auto_pass", text="", icon='AUTO', depress=True)
                            op.layer_index = j
                            op.pass_id = auto_pass_id(prop_path, prop_name)
                        else:
                            subcol.prop(data_ref, prop_name, text="")
                    else:
                        subcol.label(text="")
                    sub2 = subcol

        box_overrides = layout.box()
        box_overrides.label(text="View Layer Overrides")
        row_material = box_overrides.row(align=True)
        row_material_split = row_material.split(factor=0.2, align=True)
        row_material_split.label(text="Material Override")
        sub_material = row_material_split.split(factor=1.0, align=True)
        for i, vl in enumerate(view_layers):
            if i < len(view_layers) - 1:
                col_split_material = sub_material.split(factor=1.0 / (len(view_layers) - i), align=True)
            else:
                col_split_material = sub_material
            if hasattr(vl, "material_override"):
                col_split_material.prop(vl, "material_override", text="")
            else:
                col_split_material.label(text="N/A")
            sub_material = col_split_material

        row_world = box_overrides.row(align=True)
        row_world_split = row_world.split(factor=0.2, align=True)
        row_world_split.label(text="World Override")
        sub_world = row_world_split.split(factor=1.0, align=True)
        for i, vl in enumerate(view_layers):
            if i < len(view_layers) - 1:
                col_split_world = sub_world.split(factor=1.0 / (len(view_layers) - i), align=True)
            else:
                col_split_world = sub_world
            if hasattr(vl, "world_override"):
                col_split_world.prop(vl, "world_override", text="")
            else:
                col_split_world.label(text="N/A")
            sub_world = col_split_world

        row_samples = box_overrides.row(align=True)
        row_samples_split = row_samples.split(factor=0.2, align=True)
        row_samples_split.label(text="Samples")
        sub_samples = row_samples_split.split(factor=1.0, align=True)
        for i, vl in enumerate(view_layers):
            if i < len(view_layers) - 1:
                col_split_samples = sub_samples.split(factor=1.0 / (len(view_layers) - i), align=True)
            else:
                col_split_samples = sub_samples
            if hasattr(vl, "samples"):
                col_split_samples.prop(vl, "samples", text="")
            else:
                col_split_samples.label(text="N/A")
            sub_samples = col_split_samples

    def execute(self, context):
        return {"FINISHED"}

# --------------------------------------------------------------------------
# Panel: Render Manager
# --------------------------------------------------------------------------

class RENDER_MANAGER_PT_panel(bpy.types.Panel):
    """Panel to list and toggle View Layers, plus open pass settings"""
    bl_label = "Render Manager"
    bl_idname = "RENDER_MANAGER_PT_panel"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "view_layer"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.label(text="View Layer Visibility:")
        main_row = layout.row()
        box = main_row.box()
        col = box.column()
        side_col = main_row.column(align=True)
        side_col.operator("wm.add_render_layer", text="", icon="ADD")
        side_col.operator("wm.remove_render_layer", text="", icon="REMOVE")
        side_col.separator()
        op = side_col.operator("wm.reorder_view_layer", icon="TRIA_UP", text="")
        op.direction = "UP"
        op = side_col.operator("wm.reorder_view_layer", icon="TRIA_DOWN", text="")
        op.direction = "DOWN"

        for i, vl in enumerate(context.scene.view_layers):
            row = col.row(align=True)
            if vl == context.view_layer:
                row.label(text="", icon="RADIOBUT_ON")
            else:
                op = row.operator("wm.switch_view_layer", text="", icon="RADIOBUT_OFF")
                op.layer_index = i
            row.prop(vl, "name", text="")
            row.prop(vl, "use", text="", icon="RESTRICT_RENDER_OFF")
            op = row.operator("wm.copy_layer_settings", text="", icon="COPYDOWN")
            op.layer_index = i
            op = row.operator("wm.paste_layer_settings", text="", icon="PASTEDOWN")
            op.layer_index = i

        box.separator()
        layout.separator()

        # ── Output path section ──────────────────────────────────────────────
        col = layout.column(heading="")
        col.prop(scene.render_manager, "use_native_output_filepath")

        try:
            native_dir, stem = get_native_output_stem(scene)
            has_native = True
        except Exception:
            has_native = False

        if scene.render_manager.use_native_output_filepath:
            # Show what Blender's native output path is (read-only hint)
            native_row = col.row()
            native_row.enabled = False
            native_row.prop(scene.render, "filepath", text="Native Path")

            # Live preview
            if has_native:
                preview_box = layout.box()
                preview_box.label(text="Output Preview:", icon="INFO")
                shown = 0
                for vl in scene.view_layers:
                    if not vl.use:
                        continue
                    clean = vl.name.split("_", 1)[-1] if vl.name.startswith("layers_") else vl.name
                    preview_path = os.path.join(native_dir, clean, f"{stem}_{clean}.####.exr").replace("\\", "/")
                    preview_box.label(text=preview_path, icon="FILE_FOLDER")
                    shown += 1
                    if shown >= 4:
                        remaining = sum(1 for v in scene.view_layers if v.use) - shown
                        if remaining:
                            preview_box.label(text=f"  … and {remaining} more layer(s)")
                        break
            else:
                col.label(text="(Save the file to see the preview)", icon="ERROR")
        else:
            # Manual mode — editable template field
            col.prop(scene.render_manager, "file_output_template")

            # Show resolved paths so the user can verify the {LayerName} substitution
            if has_native:
                ref_box = layout.box()
                ref_box.label(text="Resolved paths:", icon="INFO")
                shown = 0
                for vl in scene.view_layers:
                    if not vl.use:
                        continue
                    clean = vl.name.split("_", 1)[-1] if vl.name.startswith("layers_") else vl.name
                    resolved = scene.render_manager.file_output_template.replace("{LayerName}", clean)
                    ref_path = (resolved + ".####.exr").replace("\\", "/")
                    row = ref_box.row()
                    row.enabled = False
                    row.label(text=ref_path, icon="FILE_FOLDER")
                    shown += 1
                    if shown >= 4:
                        remaining = sum(1 for v in scene.view_layers if v.use) - shown
                        if remaining:
                            ref_box.label(text=f"  … and {remaining} more layer(s)")
                        break
        # ─────────────────────────────────────────────────────────────────────

        layout.operator("wm.view_layer_settings", text="Render Layer Settings", icon="MODIFIER")
        layout.operator("render_manager.collection_spreadsheet", text="Collection Manager", icon="OUTLINER_COLLECTION")
        layout.operator("wm.create_render_nodes", text="Create Render Nodes", icon="NODETREE")
        layout.prop(scene.render_manager, "separate_rgb_data")
        side_col.separator()
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column(heading="Compatibility")
        col.prop(scene.render_manager, "fixed_for_y_up")

        engine = scene.render.engine.upper()
        col = layout.column(heading="Combine Passes")
        if "CYCLES" in engine:
            col.prop(scene.render_manager, "combine_diff_glossy")
        elif "EEVEE" in engine:
            col.prop(scene.render_manager, "combine_diff_glossy_eevee")

        col = layout.column(heading="Per Pass Denoising")
        sub = col.row()
        sub.prop(scene.render_manager, "denoise")
        if "CYCLES" in engine:
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_image")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_diffuse")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_glossy")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_transmission")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_alpha")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_volumedir")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_volumeind")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_shadow_catcher")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_emit")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_environment")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_ao")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_lightgroup")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "lightgroup_include_combined")
            sub.active = scene.render_manager.denoise and scene.render_manager.denoise_lightgroup
        elif "EEVEE" in engine:
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_image")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_diffuse")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_glossy")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_transmission")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_alpha")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_emit")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_environment")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_shadow")
            sub.active = scene.render_manager.denoise
            sub = col.row()
            sub.prop(scene.render_manager, "denoise_ao")
            sub.active = scene.render_manager.denoise

        sub = col.row()
        sub.prop(scene.render_manager, "save_noisy_in_file")
        sub.active = scene.render_manager.denoise
        sub = col.row()
        sub.prop(scene.render_manager, "save_noisy_separately")
        sub.active = scene.render_manager.denoise
        col = layout.column(heading="Backup")
        sub = col.row()
        sub.prop(scene.render_manager, "backup_passes")
        col = layout.column(heading="Color Depth")
        sub = col.row()
        sub.prop(scene.render_manager, "color_depth_override", expand=True)
        col = layout.column(heading="EXR Compression")
        col.prop(scene.render_manager, "beauty_compression")
        col.prop(scene.render_manager, "data_compression")
        if scene.render_manager.beauty_compression in {"DWAA", "DWAB"} or scene.render_manager.data_compression in {"DWAA", "DWAB"}:
            col = layout.column(heading="Compression Level")
            col.prop(scene.render_manager, "dwaa_compression_level", slider=True)
# --------------------------------------------------------------------------
# Operator: Create new layer
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_add_render_layer(bpy.types.Operator):
    """Add a new render layer"""
    bl_idname = "wm.add_render_layer"
    bl_label = "New Render Layer"
    bl_icon = "RENDERLAYERS"
    bl_options = {"UNDO", "REGISTER"}

    def execute(self, context):
        scene = context.scene
        try:
            new_layer = scene.view_layers.new(name="New Layer")
            context.window.view_layer = new_layer
            self.report({"INFO"}, f"Created new render layer: {new_layer.name}")
        except AttributeError:
            self.report({"ERROR"}, "Unable to create a new render layer. Check Blender version.")
            return {"CANCELLED"}
        return {"FINISHED"}

# --------------------------------------------------------------------------
# Operator: Remove layer
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_remove_render_layer(bpy.types.Operator):
    """Remove render layer"""
    bl_idname = "wm.remove_render_layer"
    bl_label = "Remove Render Layer"
    bl_icon = "RENDERLAYERS"
    bl_options = {"UNDO", "REGISTER"}

    @classmethod
    def poll(cls, context):
        return len(context.scene.view_layers) > 1

    def execute(self, context):
        scene = context.scene
        scene.view_layers.remove(context.view_layer)
        return {"FINISHED"}

# --------------------------------------------------------------------------
# Operator: Debug Denoise Flags
# --------------------------------------------------------------------------

class RENDER_MANAGER_OT_debug_denoise_flags(bpy.types.Operator):
    """Debug: Print current denoise flag values to the console"""
    bl_idname = "wm.debug_denoise_flags"
    bl_label = "Debug Denoise Flags"

    def execute(self, context):
        scene = context.scene
        rm = scene.render_manager
        self.report({'INFO'}, "Denoise flags printed to console.")
        return {'FINISHED'}

# --------------------------------------------------------------------------
# Operator: Create Render Nodes
# --------------------------------------------------------------------------

def get_node_group_path():
    addon_dir = os.path.dirname(inspect.getfile(inspect.currentframe()))
    return os.path.join(addon_dir, "node_groups.blend")

def ensure_node_group(name):
    group = bpy.data.node_groups.get(name)
    if group is None:
        with bpy.data.libraries.load(get_node_group_path()) as (data_from, data_to):
            data_to.node_groups = [name]
    group = bpy.data.node_groups.get(name)
    group.use_fake_user = True
    return group 


def output_node_clear_slot(node):
    if bpy.app.version >= (5, 0, 0):
        node.file_output_items.clear()
    else:
        node.layer_slots.clear()

def output_node_new_slot(node, name):
    if bpy.app.version >= (5, 0, 0):
        slot = node.file_output_items.new("RGBA", name)
        return slot
    else:
        slot = node.layer_slots.new(name)
        return slot



def ensure_compositor_node_tree(scene):

    if bpy.app.version >= (5, 0, 0):
        if not scene.compositing_node_group:
            new_node_tree = bpy.data.node_groups.new("Render Node", "CompositorNodeTree")
            scene.compositing_node_group = new_node_tree
            new_node_tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        node_tree = scene.compositing_node_group
        return node_tree
    else:
        scene.use_nodes = True
        node_tree = scene.node_tree
        return node_tree

def create_output_node(node_tree):
    if bpy.app.version >= (5, 0, 0):
        composite_node = node_tree.nodes.new(type="NodeGroupOutput")
        return composite_node
    else:
        composite_node = node_tree.nodes.new(type="CompositorNodeComposite")
        return composite_node

def set_output_node_base_path(output_node, base_path, file_name):

    if bpy.app.version >= (5, 0, 0):
        output_node.directory = base_path
        output_node.file_name = file_name
    else:
        output_node.base_path = os.path.join(base_path, file_name)


def get_native_output_stem(scene):
    """Parse scene.render.filepath into (directory, stem).

    Returns the directory portion and a clean file stem (stripped of
    frame padding ``####`` and any trailing image extension) so that
    per-layer output names can be derived from the user's native
    Blender render path.
    """
    native_fp = scene.render.filepath or "//"
    native_dir = os.path.dirname(native_fp)
    native_file = os.path.basename(native_fp)

    # Strip trailing frame-padding characters and dots
    stem = native_file.rstrip("#").rstrip(".")

    # Strip common image extensions
    for ext in (".exr", ".EXR", ".png", ".PNG", ".jpg", ".JPG", ".jpeg", ".JPEG", ".tif", ".TIF"):
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break

    if not stem:
        # Fall back to the blend file name when the native path has no filename portion
        stem = os.path.splitext(os.path.basename(bpy.data.filepath))[0] if bpy.data.is_saved else "render"

    return native_dir or "//", stem


def _sync_template_from_native(self, context):
    """Update callback: when native mode is turned OFF, populate the
    editable template with what native mode would have produced so the
    user has a concrete starting point to edit."""
    if not self.use_native_output_filepath:
        try:
            native_dir, stem = get_native_output_stem(context.scene)
            nd = native_dir.rstrip("/\\")
            self.file_output_template = f"{nd}/{{LayerName}}/{stem}_{{LayerName}}"
        except Exception:
            pass


class RENDER_MANAGER_OT_create_render_nodes(bpy.types.Operator):
    """Create and connect file output nodes based on the selected File Handling mode."""
    bl_idname = "wm.create_render_nodes"
    bl_label = "Create Render Nodes"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if not bpy.data.is_saved:
            self.report({'ERROR'}, "Please save the file first.")
            return {'CANCELLED'}
        scene = context.scene
        node_tree = ensure_compositor_node_tree(scene)


        y_up = ensure_node_group("Y-Up")
        vector_node = ensure_node_group("Vector")
        # Render Layers nodes the artist added for other scenes are remembered
        # before the tree is rebuilt, and get their own row and file output.
        other_scene_layers = find_other_scene_layers(node_tree, scene)
        node_tree.nodes.clear()
        column_spacing = 300
        row_spacing = -600
        previous_alpha_node = None

        composite_node = create_output_node(node_tree)
        composite_node.location = (7 * column_spacing, 0)

        layer_entries = [(scene, vl) for vl in scene.view_layers] + other_scene_layers

        for i, (src_scene, vl) in enumerate(layer_entries):
            from_other_scene = src_scene != scene
            # Each scene renders with its own engine (e.g. Eevee masks next to a Cycles beauty)
            engine = src_scene.render.engine.upper()
            combine_diff_glossy_active = scene.render_manager.combine_diff_glossy and "CYCLES" in engine
            combine_diff_glossy_eevee_active = scene.render_manager.combine_diff_glossy_eevee and "EEVEE" in engine

            clean_layer_name = vl.name.split("_", 1)[-1] if vl.name.startswith("layers_") else vl.name
            if from_other_scene:
                clean_layer_name = f"{src_scene.name}_{clean_layer_name}"
            if not vl.use:
                continue

            used_slots = set()  # Reset per layer

            # Start from the artist's own pass selection: undo what the previous
            # run enabled by itself, then enable only what is needed this time.
            restore_auto_passes(vl)

            # Combine needs every sub-pass of a group, but only for the groups the
            # artist actually uses on this layer.
            if combine_diff_glossy_active:
                enable_combine_groups(vl, COMBINE_GROUPS_CYCLES)
            elif combine_diff_glossy_eevee_active:
                enable_combine_groups(vl, COMBINE_GROUPS_EEVEE)

            # Per-pass denoising does NOT force-enable render passes (diffuse, glossy,
            # etc.) — it respects each layer's existing pass configuration and only
            # denoises passes the user already enabled. However, the *guide* passes
            # that the denoiser needs (Normal, and Cycles' Denoising Data) are enabled
            # automatically when a pass that depends on them is being denoised.
            needs_normal_data = False
            if scene.render_manager.denoise and "EEVEE" in engine:
                if not from_other_scene:
                    scene.render.film_transparent = True
                if scene.render_manager.denoise_diffuse and vl.use_pass_diffuse_direct:
                    needs_normal_data = True
                if scene.render_manager.denoise_glossy and vl.use_pass_glossy_direct:
                    needs_normal_data = True
                if scene.render_manager.denoise_transmission and vl.eevee.use_pass_transparent:
                    needs_normal_data = True
                if scene.render_manager.denoise_alpha and vl.use_pass_diffuse_color:
                    needs_normal_data = True
                if scene.render_manager.denoise_emit and vl.use_pass_emit:
                    needs_normal_data = True
                if scene.render_manager.denoise_environment and vl.use_pass_environment:
                    needs_normal_data = True
                if scene.render_manager.denoise_shadow and vl.use_pass_shadow:
                    needs_normal_data = True
                if scene.render_manager.denoise_ao and vl.use_pass_ambient_occlusion:
                    needs_normal_data = True
                if needs_normal_data:
                    auto_enable_pass(vl, "", "use_pass_normal")

            # When outputting light groups with "Include Combined RGBA" enabled, make
            # sure the combined beauty pass is generated even if the artist disabled it
            # for a light-group-only workflow. Must run before the RLayers node is
            # created so the "Image" socket exists.
            if (scene.render_manager.denoise_lightgroup
                    and scene.render_manager.lightgroup_include_combined
                    and "CYCLES" in engine):
                vl.use_pass_combined = True

            # Create RLayers node after enabling passes
            x_pos = 0
            y_pos = i * row_spacing
            per_layer_node = node_tree.nodes.new(type="CompositorNodeRLayers")
            per_layer_node.scene = src_scene
            per_layer_node.layer = vl.name
            per_layer_node.location = (x_pos, y_pos)

            # Initialize File Output nodes
            separate_data = scene.render_manager.separate_rgb_data
            layer_color_node = node_tree.nodes.new("CompositorNodeOutputFile")
            layer_color_node.label = f"{clean_layer_name} Color Output"
            layer_data_node = None
            if separate_data:
                layer_data_node = node_tree.nodes.new("CompositorNodeOutputFile")
                layer_data_node.label = f"{clean_layer_name} Data Output"

            # ── Path resolution ──────────────────────────────────────────────
            if scene.render_manager.use_native_output_filepath:
                native_dir, stem = get_native_output_stem(scene)
                base_root = bpy.path.abspath(native_dir)
                layer_base_path = os.path.join(base_root, clean_layer_name)
                layer_filename        = f"{stem}_{clean_layer_name}.####.exr"
                layer_data_filename   = f"{stem}_{clean_layer_name}_data.####.exr"
                layer_noisy_filename  = f"{stem}_{clean_layer_name}_noisy.####.exr"
                layer_backup_filename = f"{stem}_{clean_layer_name}_backup.####.exr"
            else:
                resolved = scene.render_manager.file_output_template.replace("{LayerName}", clean_layer_name)
                resolved_abs = bpy.path.abspath(resolved)
                layer_base_path = os.path.dirname(resolved_abs)
                file_stem = os.path.basename(resolved_abs)
                layer_filename        = f"{file_stem}.####.exr"
                layer_data_filename   = f"{file_stem}_data.####.exr"
                layer_noisy_filename  = f"{file_stem}_noisy.####.exr"
                layer_backup_filename = f"{file_stem}_backup.####.exr"
            # ─────────────────────────────────────────────────────────────────

            os.makedirs(layer_base_path, exist_ok=True)
            abs_layer_base_path = bpy.path.abspath(layer_base_path)
            os.makedirs(abs_layer_base_path, exist_ok=True)

            set_output_node_base_path(layer_color_node, layer_base_path, layer_filename)
            if separate_data:
                set_output_node_base_path(layer_data_node, layer_base_path, layer_data_filename)



            layer_color_node.format.file_format = "OPEN_EXR_MULTILAYER"
            dwa_level = scene.render_manager.dwaa_compression_level
            set_exr_compression(layer_color_node, scene.render_manager.beauty_compression, dwa_level)
            if not separate_data:
                # Data passes are merged into this node; force 32-bit so passes
                # like Depth/Normal/Vector keep full float precision.
                layer_color_node.format.color_depth = "32"
            elif int(scene.render_manager.color_depth_override) == 0:
                layer_color_node.format.color_depth = scene.render.image_settings.color_depth
            else:
                layer_color_node.format.color_depth = scene.render_manager.color_depth_override
            output_node_clear_slot(layer_color_node)
            layer_color_node.location = (x_pos + 4 * column_spacing, y_pos)
            if separate_data:
                layer_data_node.format.file_format = "OPEN_EXR_MULTILAYER"
                set_exr_compression(layer_data_node, scene.render_manager.data_compression, dwa_level)
                layer_data_node.format.color_depth = "32"
                output_node_clear_slot(layer_data_node)
                layer_data_node.location = (x_pos + 5 * column_spacing, y_pos)

            # Pre-create expected slots, adjusted for engine and combine settings
            initial_slots = ["Image", "rgba", "Alpha"]
            if "CYCLES" in engine:
                if combine_diff_glossy_active:
                    initial_slots.extend(["Diffuse", "Glossy", "Transmission"])
                else:
                    initial_slots.extend([get_pass_name("diffuse_direct"), get_pass_name("diffuse_indirect"), get_pass_name("diffuse_color"), get_pass_name("glossy_direct"), get_pass_name("glossy_indirect"), get_pass_name("glossy_color"), get_pass_name("transmission_direct"), get_pass_name("transmission_indirect"), get_pass_name("transmission_color")])
            elif "EEVEE" in engine:
                if combine_diff_glossy_eevee_active:
                    initial_slots.extend(["Diffuse Combined", "Glossy Combined"])
                else:
                    initial_slots.extend([get_pass_name("diffuse_direct"), get_pass_name("diffuse_color"), get_pass_name("glossy_direct"), get_pass_name("glossy_color"), get_pass_name("transparent")])
            for slot_name in initial_slots:
                output_node_new_slot(layer_color_node, slot_name)

            # Handle Noisy and Backup Nodes
            if scene.render_manager.save_noisy_separately and scene.render_manager.denoise and a_denoising_operation_is_checked(scene):
                layer_noisy_node = node_tree.nodes.new("CompositorNodeOutputFile")
                layer_noisy_node.label = f"{clean_layer_name} Noisy Output"
                layer_noisy_node.format.file_format = "OPEN_EXR_MULTILAYER"
                set_exr_compression(layer_noisy_node, scene.render_manager.beauty_compression, dwa_level)
                
                set_output_node_base_path(layer_noisy_node, layer_base_path, layer_noisy_filename)

                layer_noisy_node.format.color_depth = layer_color_node.format.color_depth
                output_node_clear_slot(layer_noisy_node)
                layer_noisy_node.location = (x_pos + 6 * column_spacing, y_pos)
            if scene.render_manager.backup_passes:
                layer_backup_node = node_tree.nodes.new("CompositorNodeOutputFile")
                layer_backup_node.label = f"{clean_layer_name} Backup Output"
                layer_backup_node.format.file_format = "OPEN_EXR_MULTILAYER"
                set_exr_compression(layer_backup_node, scene.render_manager.beauty_compression, dwa_level)

                set_output_node_base_path(layer_backup_node, layer_base_path, layer_backup_filename)

                layer_backup_node.format.color_depth = "32"
                output_node_clear_slot(layer_backup_node)
                layer_backup_node.location = (x_pos - 1 * column_spacing, y_pos)

            # Handle Y-Up Fix
            y_ups = {}
            if scene.render_manager.fixed_for_y_up:
                for pass_name, label, offset in [
                    ("Position", "Y-Up Position", 40),
                    ("Normal", "Y-Up Normal", 10),
                    ("Vector", "Y-Up Vector", -20)
                ]:
                    if pass_name in per_layer_node.outputs:
                        y_up_node = node_tree.nodes.new("CompositorNodeGroup")
                        y_up_node.node_tree = y_up if pass_name != "Vector" else vector_node
                        y_up_node.location = (x_pos + column_spacing, y_pos + offset)
                        y_up_node.label = label
                        y_up_node.hide = True
                        y_ups[pass_name] = y_up_node
                        node_tree.links.new(per_layer_node.outputs[pass_name], y_up_node.inputs[0])

            # Create Alpha Over nodes (layers from other scenes are only written to
            # their own files, they are not merged into the final composite)
            if not from_other_scene:
                alpha_over = per_layer_node if i == 0 else node_tree.nodes.new("CompositorNodeAlphaOver")
                if i != 0:
                    alpha_over.location = (x_pos + 6 * column_spacing, y_pos)
                    node_tree.links.new(per_layer_node.outputs["Image"], alpha_over.inputs[1])
                if previous_alpha_node:
                    node_tree.links.new(previous_alpha_node.outputs["Image"], alpha_over.inputs[2])
                previous_alpha_node = alpha_over

            # Link Image and Alpha
            color_node_image_input_name = "rgba" if scene.render_manager.fixed_for_y_up else "Image"
            try:
                node_tree.links.new(per_layer_node.outputs["Image"], layer_color_node.inputs[color_node_image_input_name])
                node_tree.links.new(per_layer_node.outputs["Alpha"], layer_color_node.inputs["Alpha"])
                used_slots.add(color_node_image_input_name)
                used_slots.add("Alpha")
            except KeyError as e:
                self.report({'ERROR'}, f"Failed to link Image/Alpha to {color_node_image_input_name}: {str(e)}")
                return {'CANCELLED'}

            # Pass Definitions
            color_passes = [get_pass_name("diffuse_color"), get_pass_name("glossy_color"), get_pass_name("transmission_color")]
            data_passes = [
                "Depth", "Mist", "Position", "Normal", "UV", "Vector",
                "IndexOB", "IndexMA",
                "CryptoObject00", "CryptoObject01", "CryptoObject02",
                "CryptoMaterial00", "CryptoMaterial01", "CryptoMaterial02",
                "CryptoAsset00", "CryptoAsset01", "CryptoAsset02",
            ]
            # Denoising Data passes (Denoising Normal/Albedo/Depth) are only guide
            # inputs for the denoiser — they are never written to the output EXR.
            denoising_data_passes = ["Denoising Normal", "Denoising Albedo", "Denoising Depth"]
            noisy_passes = []
            backup_only_passes = ["Noisy Image", "Noisy Shadow Catcher"]

            # Per-pass denoising for Cycles does NOT force-enable render passes — it
            # respects each layer's existing pass configuration and only denoises
            # passes the user already enabled. The guide passes the denoiser needs
            # (Normal, and Denoising Data) ARE enabled automatically when a pass that
            # depends on them is being denoised.
            needs_denoising_data = False
            if scene.render_manager.denoise and "CYCLES" in engine:
                if scene.render_manager.denoise_image and vl.use_pass_diffuse_color:
                    auto_enable_pass(vl, "", "use_pass_normal")
                if scene.render_manager.denoise_diffuse and vl.use_pass_diffuse_direct:
                    needs_normal_data = combine_diff_glossy_active
                    needs_denoising_data = not combine_diff_glossy_active
                if scene.render_manager.denoise_glossy and vl.use_pass_glossy_direct:
                    needs_normal_data = combine_diff_glossy_active
                    needs_denoising_data = not combine_diff_glossy_active
                if scene.render_manager.denoise_transmission and vl.use_pass_transmission_direct:
                    needs_normal_data = combine_diff_glossy_active
                    needs_denoising_data = not combine_diff_glossy_active
                if scene.render_manager.denoise_lightgroup:
                    needs_denoising_data = True
                if scene.render_manager.denoise_volumedir and vl.cycles.use_pass_volume_direct:
                    needs_denoising_data = True
                if scene.render_manager.denoise_volumeind and vl.cycles.use_pass_volume_indirect:
                    needs_denoising_data = True
                if scene.render_manager.denoise_shadow_catcher and vl.cycles.use_pass_shadow_catcher:
                    auto_enable_pass(vl, "", "use_pass_normal")
                    needs_denoising_data = True
                if scene.render_manager.denoise_alpha and vl.use_pass_diffuse_color:
                    auto_enable_pass(vl, "", "use_pass_normal")
                    needs_denoising_data = True
                if needs_denoising_data:
                    auto_enable_pass(vl, "cycles", "denoising_store_passes")
                if needs_normal_data:
                    auto_enable_pass(vl, "", "use_pass_normal")

            # Passes Render Manager enabled by itself are ingredients for Combine and
            # the denoiser. They are not written to the EXR.
            auto_sockets = auto_pass_socket_names(vl)

            # Handle Color Passes
            for pass_name in color_passes:
                if pass_name == get_pass_name("diffuse_color"):
                    diffuse_direct_name = get_pass_name("diffuse_direct")
                    diffuse_color_name = get_pass_name("diffuse_color")
                    diffuse_indirect_name = get_pass_name("diffuse_indirect")
                    has_direct = diffuse_direct_name in per_layer_node.outputs and not per_layer_node.outputs[diffuse_direct_name].is_unavailable
                    has_color = diffuse_color_name in per_layer_node.outputs and not per_layer_node.outputs[diffuse_color_name].is_unavailable
                    if "EEVEE" in engine and combine_diff_glossy_eevee_active:
                        if has_direct and has_color:
                            multiply_diffuse_node = create_mix_node(node_tree, False)
                            multiply_diffuse_node.blend_type = 'MULTIPLY'
                            multiply_diffuse_node.label = "Multiply Diffuse Eevee"
                            multiply_diffuse_node.location = (x_pos + column_spacing + 100, y_pos - 120)
                            multiply_diffuse_node.hide = True
                            node_tree.links.new(per_layer_node.outputs[diffuse_direct_name], multiply_diffuse_node.inputs[1])
                            node_tree.links.new(per_layer_node.outputs[diffuse_color_name], multiply_diffuse_node.inputs[2])
                            input_slot = layer_color_node.inputs["Diffuse Combined"]
                            if scene.render_manager.denoise and scene.render_manager.denoise_diffuse:
                                normal_socket = per_layer_node.outputs.get(get_pass_name("normal"))
                                albedo_socket = per_layer_node.outputs.get(get_pass_name("diffuse_color"))
                                if normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, "Diffuse Combined", multiply_diffuse_node.outputs[0], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 150, noisy_passes)
                                    used_slots.add("Diffuse Combined")
                                else:
                                    node_tree.links.new(multiply_diffuse_node.outputs[0], input_slot)
                                    used_slots.add("Diffuse Combined")
                            else:
                                node_tree.links.new(multiply_diffuse_node.outputs[0], input_slot)
                                used_slots.add("Diffuse Combined")
                        else:
                            if has_direct or has_color:
                                input_slot = layer_color_node.inputs.get("Diffuse Color (Fallback)")
                                if input_slot:
                                    if has_direct:
                                        node_tree.links.new(per_layer_node.outputs[diffuse_direct_name], input_slot)
                                    elif has_color:
                                        node_tree.links.new(per_layer_node.outputs[diffuse_color_name], input_slot)
                                    used_slots.add("Diffuse Color (Fallback)")
                    elif "CYCLES" in engine and combine_diff_glossy_active:
                        if has_direct and has_color:
                            indirect_output = per_layer_node.outputs.get(diffuse_indirect_name, per_layer_node.outputs[diffuse_direct_name])
                            diffuse_combined_output = combine_inputs(node_tree, "Diffuse", per_layer_node.outputs[diffuse_direct_name], indirect_output, per_layer_node.outputs[diffuse_color_name], x_pos + column_spacing + 100, y_pos - 120)
                            input_slot = layer_color_node.inputs["Diffuse"]
                            if scene.render_manager.denoise_diffuse and scene.render_manager.denoise:
                                normal_socket = per_layer_node.outputs.get(get_pass_name("normal"))
                                albedo_socket = per_layer_node.outputs.get(get_pass_name("diffuse_color"))
                                if normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, "Diffuse", diffuse_combined_output.outputs[0], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 150, noisy_passes)
                                    used_slots.add("Diffuse")
                                else:
                                    node_tree.links.new(diffuse_combined_output.outputs[0], input_slot)
                                    used_slots.add("Diffuse")
                            else:
                                node_tree.links.new(diffuse_combined_output.outputs[0], input_slot)
                                used_slots.add("Diffuse")
                        else:
                            if has_color:
                                input_slot = layer_color_node.inputs.get("Diffuse Color (Fallback)")
                                if input_slot:
                                    node_tree.links.new(per_layer_node.outputs[diffuse_color_name], input_slot)
                                    used_slots.add("Diffuse Color (Fallback)")
                    else:
                        # Only process individual passes if not combining
                        if scene.render_manager.denoise and scene.render_manager.denoise_diffuse and not (combine_diff_glossy_active or combine_diff_glossy_eevee_active):
                            normal_socket = per_layer_node.outputs.get(get_pass_name("normal"))
                            albedo_socket = per_layer_node.outputs.get(get_pass_name("diffuse_color"))
                            if has_direct and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                denoise_pass(node_tree, get_pass_name("diffuse_direct"), per_layer_node.outputs[get_pass_name("diffuse_direct")], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 150, noisy_passes)
                                used_slots.add(get_pass_name("diffuse_direct"))
                            if has_color and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                denoise_pass(node_tree, get_pass_name("diffuse_color"), per_layer_node.outputs[get_pass_name("diffuse_color")], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 200, noisy_passes)
                                used_slots.add(get_pass_name("diffuse_color"))
                            if "CYCLES" in engine:
                                indirect_socket = per_layer_node.outputs.get(get_pass_name("diffuse_indirect"))
                                if indirect_socket and not indirect_socket.is_unavailable and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, get_pass_name("diffuse_direct"), indirect_socket, normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 250, noisy_passes)
                                    used_slots.add(get_pass_name("diffuse_indirect"))

                elif pass_name == get_pass_name("glossy_color"):
                    glossy_direct_name = get_pass_name("glossy_direct")
                    glossy_color_name = get_pass_name("glossy_color")
                    glossy_indirect_name = get_pass_name("glossy_indirect")
                    has_direct = glossy_direct_name in per_layer_node.outputs and not per_layer_node.outputs[glossy_direct_name].is_unavailable
                    has_color = glossy_color_name in per_layer_node.outputs and not per_layer_node.outputs[glossy_color_name].is_unavailable
                    if "EEVEE" in engine and combine_diff_glossy_eevee_active:
                        if has_direct and has_color:
                            multiply_glossy_node = create_mix_node(node_tree, False)
                            multiply_glossy_node.blend_type = 'MULTIPLY'
                            multiply_glossy_node.label = "Multiply Glossy Eevee"
                            multiply_glossy_node.location = (x_pos + column_spacing + 100, y_pos - 190)
                            multiply_glossy_node.hide = True
                            node_tree.links.new(per_layer_node.outputs[glossy_direct_name], multiply_glossy_node.inputs[1])
                            node_tree.links.new(per_layer_node.outputs[glossy_color_name], multiply_glossy_node.inputs[2])
                            input_slot = layer_color_node.inputs["Glossy Combined"]
                            if scene.render_manager.denoise and scene.render_manager.denoise_glossy:
                                normal_socket = per_layer_node.outputs.get("Normal")
                                albedo_socket = per_layer_node.outputs.get(get_pass_name("diffuse_color"))
                                if normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, "Glossy Combined", multiply_glossy_node.outputs[0], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 300, noisy_passes)
                                    used_slots.add("Glossy Combined")
                                else:
                                    node_tree.links.new(multiply_glossy_node.outputs[0], input_slot)
                                    used_slots.add("Glossy Combined")
                            else:
                                node_tree.links.new(multiply_glossy_node.outputs[0], input_slot)
                                used_slots.add("Glossy Combined")
                        else:
                            if has_direct or has_color:
                                input_slot = layer_color_node.inputs.get("Glossy Color (Fallback)")
                                if input_slot:
                                    if has_direct:
                                        node_tree.links.new(per_layer_node.outputs[glossy_direct_name], input_slot)
                                    elif has_color:
                                        node_tree.links.new(per_layer_node.outputs[glossy_color_name], input_slot)
                                    used_slots.add("Glossy Color (Fallback)")
                    elif "CYCLES" in engine and combine_diff_glossy_active:
                        if has_direct and has_color:
                            indirect_output = per_layer_node.outputs.get(glossy_indirect_name, per_layer_node.outputs[glossy_direct_name])
                            glossy_combined_output = combine_inputs(node_tree, "Glossy", per_layer_node.outputs[glossy_direct_name], indirect_output, per_layer_node.outputs[glossy_color_name], x_pos + column_spacing + 100, y_pos - 190)
                            input_slot = layer_color_node.inputs["Glossy"]
                            if scene.render_manager.denoise_glossy and scene.render_manager.denoise:
                                normal_socket = per_layer_node.outputs.get(get_pass_name("normal"))
                                albedo_socket = per_layer_node.outputs.get(get_pass_name("glossy_color"))
                                if normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, "Glossy", glossy_combined_output.outputs[0], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 300, noisy_passes)
                                    used_slots.add("Glossy")
                                else:
                                    node_tree.links.new(glossy_combined_output.outputs[0], input_slot)
                                    used_slots.add("Glossy")
                            else:
                                node_tree.links.new(glossy_combined_output.outputs[0], input_slot)
                                used_slots.add("Glossy")
                        else:
                            if has_color:
                                input_slot = layer_color_node.inputs.get("Glossy Color (Fallback)")
                                if input_slot:
                                    node_tree.links.new(per_layer_node.outputs[glossy_color_name], input_slot)
                                    used_slots.add("Glossy Color (Fallback)")
                    else:
                        if scene.render_manager.denoise and scene.render_manager.denoise_glossy and not (combine_diff_glossy_active or combine_diff_glossy_eevee_active):
                            normal_socket = per_layer_node.outputs.get(get_pass_name("normal"))
                            albedo_socket = per_layer_node.outputs.get(get_pass_name("glossy_color"))
                            if has_direct and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                denoise_pass(node_tree, get_pass_name("glossy_direct"), per_layer_node.outputs[glossy_direct_name], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 300, noisy_passes)
                                used_slots.add(get_pass_name("glossy_direct"))
                            if has_color and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                denoise_pass(node_tree, get_pass_name("glossy_color"), per_layer_node.outputs[get_pass_name("glossy_color")], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 350, noisy_passes)
                                used_slots.add(get_pass_name("glossy_color"))
                            if "CYCLES" in engine:
                                indirect_socket = per_layer_node.outputs.get(get_pass_name("glossy_indirect"))
                                if indirect_socket and not indirect_socket.is_unavailable and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, get_pass_name("glossy_indirect"), indirect_socket, normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 400, noisy_passes)
                                    used_slots.add(get_pass_name("glossy_indirect"))

                elif pass_name == get_pass_name("transmission_color"):
                    transmission_direct_name = get_pass_name("transmission_direct") if "CYCLES" in engine else get_pass_name("transparent")
                    transmission_indirect_name = get_pass_name("transmission_indirect") if "CYCLES" in engine else get_pass_name("transparent")
                    transmission_color_name = get_pass_name("transmission_color") if "CYCLES" in engine else get_pass_name("transparent")


                    has_direct = transmission_direct_name in per_layer_node.outputs and not per_layer_node.outputs[transmission_direct_name].is_unavailable
                    has_color = transmission_color_name in per_layer_node.outputs and not per_layer_node.outputs[transmission_color_name].is_unavailable
                    if (combine_diff_glossy_active and "CYCLES" in engine) or (combine_diff_glossy_eevee_active and "EEVEE" in engine):
                        if has_direct and has_color:
                            transmission_combined_output = combine_inputs(node_tree, "Transmission", per_layer_node.outputs[transmission_direct_name], per_layer_node.outputs.get(transmission_indirect_name, per_layer_node.outputs[transmission_direct_name]), per_layer_node.outputs[transmission_color_name], x_pos + column_spacing + 100, y_pos - 260)
                            # input_slot = layer_color_node.inputs["Transmission"]
                            input_slot = transmission_combined_output.inputs[0]
                            if scene.render_manager.denoise_transmission and scene.render_manager.denoise:
                                normal_socket = per_layer_node.outputs.get(get_pass_name("normal"))
                                albedo_socket = per_layer_node.outputs.get(get_pass_name("transmission_color") if "CYCLES" in engine else get_pass_name("diffuse_color"))
                                if normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, "Transmission", transmission_combined_output.outputs[0], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 450, noisy_passes)
                                    used_slots.add("Transmission")
                                else:
                                    node_tree.links.new(transmission_combined_output.outputs[0], input_slot)
                                    used_slots.add("Transmission")
                            else:
                                node_tree.links.new(transmission_combined_output.outputs[0], input_slot)
                                used_slots.add("Transmission")
                        else:
                            if has_color:
                                input_slot = layer_color_node.inputs.get("Transmission Color (Fallback)")
                                if input_slot:
                                    node_tree.links.new(per_layer_node.outputs[transmission_color_name], input_slot)
                                    used_slots.add("Transmission Color (Fallback)")
                    else:
                        if scene.render_manager.denoise_transmission and scene.render_manager.denoise and not (combine_diff_glossy_active or combine_diff_glossy_eevee_active):
                            normal_socket = per_layer_node.outputs.get("Normal")
                            albedo_socket = per_layer_node.outputs.get(get_pass_name("transmission_color") if "CYCLES" in engine else get_pass_name("diffuse_color"))
                            if has_direct and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                denoise_pass(node_tree, transmission_direct_name, per_layer_node.outputs[transmission_direct_name], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 450, noisy_passes)
                                used_slots.add(transmission_direct_name)
                            if has_color and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                denoise_pass(node_tree, transmission_color_name, per_layer_node.outputs[transmission_color_name], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 500, noisy_passes)
                                used_slots.add(transmission_color_name)
                            if "CYCLES" in engine:
                                indirect_socket = per_layer_node.outputs.get(transmission_indirect_name)
                                if indirect_socket and not indirect_socket.is_unavailable and normal_socket and albedo_socket and not normal_socket.is_unavailable and not albedo_socket.is_unavailable:
                                    denoise_pass(node_tree, transmission_indirect_name, indirect_socket, normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 550, noisy_passes)
                                    used_slots.add(transmission_indirect_name)

            # Handle Eevee-specific Denoising
            if scene.render_manager.denoise and "EEVEE" in engine:
                for pass_name, y_offset in [
                    ("Emit", -600),
                    ("Env", -650),
                    ("Shadow", -700),
                    ("AO", -750)
                ]:
                    denoise_property = f"denoise_{pass_name.lower()}" if pass_name != "Env" else "denoise_environment"
                    if getattr(scene.render_manager, denoise_property, False):
                        pass_available = pass_name in per_layer_node.outputs
                        normal_available = "Normal" in per_layer_node.outputs
                        diffcol_available = get_pass_name("diffuse_color") in per_layer_node.outputs
                        pass_unavailable = pass_available and hasattr(per_layer_node.outputs[pass_name], 'is_unavailable') and per_layer_node.outputs[pass_name].is_unavailable
                        normal_unavailable = normal_available and hasattr(per_layer_node.outputs["Normal"], 'is_unavailable') and per_layer_node.outputs["Normal"].is_unavailable
                        diffcol_unavailable = diffcol_available and hasattr(per_layer_node.outputs[get_pass_name("diffuse_color")], 'is_unavailable') and per_layer_node.outputs[get_pass_name("diffuse_color")].is_unavailable
                        if (
                            pass_available and
                            not pass_unavailable and
                            normal_available and
                            not normal_unavailable and
                            diffcol_available and
                            not diffcol_unavailable
                        ):
                            denoise_pass(
                                node_tree,
                                pass_name,
                                per_layer_node.outputs[pass_name],
                                per_layer_node.outputs["Normal"],
                                per_layer_node.outputs[get_pass_name("diffuse_color")],
                                layer_color_node,
                                x_pos + column_spacing + 300,
                                y_pos + y_offset,
                                noisy_passes,
                            )
                            used_slots.add(pass_name)
                        else:
                            if pass_name == "Env":
                                pass

            # Handle Cycles-specific Denoising for Emit, Env, AO
            if scene.render_manager.denoise and "CYCLES" in engine:
                for pass_name, y_offset in [
                    ("Emit", -600),
                    ("Env", -650),
                    ("AO", -700)
                ]:
                    denoise_property = f"denoise_{pass_name.lower()}" if pass_name != "Env" else "denoise_environment"
                    if getattr(scene.render_manager, denoise_property, False):
                        pass_available = pass_name in per_layer_node.outputs
                        normal_available = "Normal" in per_layer_node.outputs
                        diffcol_available = get_pass_name("diffuse_color") in per_layer_node.outputs
                        pass_unavailable = pass_available and hasattr(per_layer_node.outputs[pass_name], 'is_unavailable') and per_layer_node.outputs[pass_name].is_unavailable
                        normal_unavailable = normal_available and hasattr(per_layer_node.outputs["Normal"], 'is_unavailable') and per_layer_node.outputs["Normal"].is_unavailable
                        diffcol_unavailable = diffcol_available and hasattr(per_layer_node.outputs[get_pass_name("diffuse_color")], 'is_unavailable') and per_layer_node.outputs[get_pass_name("diffuse_color")].is_unavailable
                        if (
                            pass_available and
                            not pass_unavailable and
                            normal_available and
                            not normal_unavailable and
                            diffcol_available and
                            not diffcol_unavailable
                        ):
                            denoise_pass(
                                node_tree,
                                pass_name,
                                per_layer_node.outputs[pass_name],
                                per_layer_node.outputs["Normal"],
                                per_layer_node.outputs[get_pass_name("diffuse_color")],
                                layer_color_node,
                                x_pos + column_spacing + 300,
                                y_pos + y_offset,
                                noisy_passes,
                            )
                            used_slots.add(pass_name)
                        else:
                            if pass_name == "Env":
                                pass
                            elif pass_name == "AO":
                                pass

            # Handle Light Group Denoising
            # Cycles exposes one socket per light group, named "Combined_<GroupName>".
            # Match by prefix and handle every group (the old code only matched a group
            # literally named "LightG" and stopped after the first one).
            if scene.render_manager.denoise_lightgroup and scene.render_manager.denoise and "CYCLES" in engine:
                lg_y_offset = -750
                has_guides = (
                    "Denoising Normal" in per_layer_node.outputs
                    and "Denoising Albedo" in per_layer_node.outputs
                )
                for output_socket in per_layer_node.outputs:
                    if output_socket.name.startswith("Combined_") and not output_socket.is_unavailable:
                        lg_pass_name = output_socket.name
                        lg_y_pos = y_pos + lg_y_offset
                        if has_guides:
                            denoise_pass(node_tree, lg_pass_name, output_socket, per_layer_node.outputs["Denoising Normal"], per_layer_node.outputs["Denoising Albedo"], layer_color_node, x_pos + column_spacing + 300, lg_y_pos, noisy_passes)
                        else:
                            output_node_new_slot(layer_color_node, lg_pass_name)
                            node_tree.links.new(output_socket, get_latest_input(layer_color_node))
                        used_slots.add(lg_pass_name)
                        lg_y_offset -= 50

            # Handle Other Individual Pass Denoising
            if scene.render_manager.denoise:
                def try_denoise_pass(pass_name, normal_name, albedo_name, y_offset):
                    if (
                        pass_name in per_layer_node.outputs and
                        not per_layer_node.outputs[pass_name].is_unavailable and
                        normal_name in per_layer_node.outputs and
                        not per_layer_node.outputs[normal_name].is_unavailable and
                        albedo_name in per_layer_node.outputs and
                        not per_layer_node.outputs[albedo_name].is_unavailable
                    ):
                        denoise_pass(node_tree, pass_name, per_layer_node.outputs[pass_name], per_layer_node.outputs[normal_name], per_layer_node.outputs[albedo_name], layer_color_node, x_pos + column_spacing + 300, y_pos + y_offset, noisy_passes)
                        used_slots.add(pass_name)

                if "CYCLES" in engine and not combine_diff_glossy_active:
                    if scene.render_manager.denoise_diffuse:
                        try_denoise_pass(get_pass_name("diffuse_direct"), get_pass_name("normal"), get_pass_name("diffuse_color"), -150)
                        try_denoise_pass(get_pass_name("diffuse_indirect"), get_pass_name("normal"), get_pass_name("diffuse_color"), -200)
                        try_denoise_pass(get_pass_name("diffuse_color"), get_pass_name("normal"), get_pass_name("diffuse_color"), -250)
                    if scene.render_manager.denoise_glossy:
                        try_denoise_pass(get_pass_name("glossy_direct"), get_pass_name("normal"), get_pass_name("glossy_color"), -300)
                        try_denoise_pass(get_pass_name("glossy_indirect"), get_pass_name("normal"), get_pass_name("glossy_color"), -350)
                        try_denoise_pass(get_pass_name("glossy_color"), get_pass_name("normal"), get_pass_name("glossy_color"), -400)
                    if scene.render_manager.denoise_transmission:
                        try_denoise_pass(get_pass_name("transmission_direct"), get_pass_name("normal"),     get_pass_name("transmission_color"), -450)
                        try_denoise_pass(get_pass_name("transmission_indirect"), get_pass_name("normal"),   get_pass_name("transmission_color"), -500)
                        try_denoise_pass(get_pass_name("transmission_color"), get_pass_name("normal"),      get_pass_name("transmission_color"), -550)
                if scene.render_manager.denoise_alpha:
                    try_denoise_pass("Alpha", "Normal", get_pass_name("diffuse_color"), 0)
                if "CYCLES" in engine:
                    if scene.render_manager.denoise_volumedir:
                        try_denoise_pass(get_pass_name("volume_direct"), "Denoising Normal", "Denoising Albedo", -600)
                    if scene.render_manager.denoise_volumeind:
                        try_denoise_pass(get_pass_name("volume_indirect"), "Denoising Normal", "Denoising Albedo", -650)
                    if scene.render_manager.denoise_shadow_catcher:
                        try_denoise_pass("Shadow Catcher", "Denoising Normal", "Denoising Albedo", -700)
                    
                if scene.render_manager.denoise_image:
                    # The denoiser needs Normal and Albedo (diffuse color) guide
                    # sockets. A freshly created view layer may not have these passes
                    # enabled yet, so verify the sockets exist before wiring them up —
                    # otherwise Blender raises a KeyError and leaves the node tree in a
                    # broken state. If a guide pass is missing, fall back to linking the
                    # plain Image so the output is still valid.
                    diffuse_color_name = get_pass_name("diffuse_color")
                    normal_socket = per_layer_node.outputs.get("Normal")
                    albedo_socket = per_layer_node.outputs.get(diffuse_color_name)
                    noisy_socket = per_layer_node.outputs.get("Noisy Image")
                    guides_available = (
                        normal_socket is not None and not normal_socket.is_unavailable and
                        albedo_socket is not None and not albedo_socket.is_unavailable
                    )
                    if ("CYCLES" in engine and src_scene.cycles.use_denoising
                            and guides_available
                            and noisy_socket is not None and not noisy_socket.is_unavailable):
                        node_tree.links.new(per_layer_node.outputs["Image"], layer_color_node.inputs[color_node_image_input_name])
                        denoise_node = node_tree.nodes.new("CompositorNodeDenoise")
                        denoise_node.label = "Denoise Noisy Image"
                        denoise_node.location = (x_pos + column_spacing + 300, y_pos - 50)
                        denoise_node.hide = True
                        node_tree.links.new(noisy_socket, denoise_node.inputs["Image"])
                        node_tree.links.new(normal_socket, denoise_node.inputs["Normal"])
                        node_tree.links.new(albedo_socket, denoise_node.inputs["Albedo"])

                        output_node_new_slot(layer_color_node, color_node_image_input_name + " (Compositor Denoised)")
                        node_tree.links.new(denoise_node.outputs["Image"], layer_color_node.inputs[color_node_image_input_name + " (Compositor Denoised)"])

                        used_slots.add(color_node_image_input_name + " (Compositor Denoised)")
                        noisy_passes.append([noisy_socket, "Image"])
                    elif guides_available:
                        denoise_pass(node_tree, color_node_image_input_name, per_layer_node.outputs["Image"], normal_socket, albedo_socket, layer_color_node, x_pos + column_spacing + 300, y_pos - 50, noisy_passes)
                        used_slots.add(color_node_image_input_name)
                    else:
                        # Guide passes not available on this layer — link the plain
                        # Image so the layer still outputs a valid (undenoised) beauty.
                        node_tree.links.new(per_layer_node.outputs["Image"], layer_color_node.inputs[color_node_image_input_name])
                        used_slots.add(color_node_image_input_name)
                else:
                    node_tree.links.new(per_layer_node.outputs["Image"], layer_color_node.inputs[color_node_image_input_name])
                    used_slots.add(color_node_image_input_name)

            # Save Noisy Passes
            if scene.render_manager.save_noisy_in_file:
                for noisy_pass_array in noisy_passes:
                    noisy_pass = noisy_pass_array[0]
                    noisy_name = "Noisy " + noisy_pass_array[1]

                    output_node_new_slot(layer_color_node, noisy_name)
                    node_tree.links.new(noisy_pass, layer_color_node.inputs[noisy_name])

                    used_slots.add(noisy_name)
            if scene.render_manager.save_noisy_separately and scene.render_manager.denoise:
                for noisy_pass_array in noisy_passes:
                    noisy_pass = noisy_pass_array[0]
                    noisy_name = "Noisy " + noisy_pass_array[1]

                    output_node_new_slot(layer_noisy_node, noisy_name)
                    node_tree.links.new(noisy_pass, layer_noisy_node.inputs[noisy_name])

            # Connect Data Passes
            data_output_node = layer_data_node if separate_data else layer_color_node
            for pass_name in data_passes:
                if pass_name in auto_sockets:
                    continue
                if pass_name in per_layer_node.outputs:
                    data_slot = output_node_new_slot(data_output_node, pass_name)
                    # data_input = data_output_node.inputs[-1]
                    data_input = get_latest_input(data_output_node)

                    if scene.render_manager.fixed_for_y_up and pass_name in y_ups:
                        node_tree.links.new(y_ups[pass_name].outputs[0], data_input)
                    else:
                        node_tree.links.new(per_layer_node.outputs[pass_name], data_input)

                    # When combining, data slots live on the color node and must be
                    # marked used so the slot-cleanup pass below doesn't strip them.
                    if not separate_data:
                        used_slots.add(pass_name)

            # A layer without data passes does not need a data file at all
            if separate_data and len(get_output_slots(layer_data_node)) == 0:
                node_tree.nodes.remove(layer_data_node)
                layer_data_node = None

            # Connect Unlinked Passes
            # Denoising Data passes are guides only — never write them to the EXR,
            # so exclude them here too (otherwise the catch-all would re-add them).
            skip_unlinked = set(backup_only_passes) | set(denoising_data_passes) | auto_sockets
            for output_socket in per_layer_node.outputs:
                if not output_socket.is_unavailable and not output_socket.is_linked and output_socket.name not in skip_unlinked:
                    if output_socket.name not in layer_color_node.inputs:
                        try:
                            output_node_new_slot(layer_color_node, output_socket.name)
                            
                            node_tree.links.new(output_socket, get_latest_input(layer_color_node))
                            used_slots.add(output_socket.name)
                        except Exception:
                            pass
                    else:
                        node_tree.links.new(output_socket, layer_color_node.inputs[output_socket.name])
                        used_slots.add(output_socket.name)

            # Handle Backup Passes
            if scene.render_manager.backup_passes:
                for output_socket in per_layer_node.outputs:
                    if not output_socket.is_unavailable:
                        if output_socket.name not in [slot.name for slot in get_output_slots(layer_backup_node)]:
                            output_node_new_slot(layer_backup_node, output_socket.name)
                        node_tree.links.new(output_socket, layer_backup_node.inputs[output_socket.name])

            # Clean up unused slots
            slots_to_check = []
            if "CYCLES" in engine:
                slots_to_check = [
                    "Diffuse Color (Fallback)", "Glossy Color (Fallback)", "Transmission Color (Fallback)"
                ]
                if combine_diff_glossy_active:
                    slots_to_check.extend([get_pass_name("diffuse_direct"), get_pass_name("diffuse_indirect"), get_pass_name("diffuse_color"), get_pass_name("glossy_direct"), get_pass_name("glossy_indirect"), get_pass_name("glossy_color"), get_pass_name("transmission_direct"), get_pass_name("transmission_indirect"), get_pass_name("transmission_color")])
                else:
                    slots_to_check.extend(["Diffuse", "Glossy", "Transmission"])
            elif "EEVEE" in engine:
                slots_to_check = [
                    "Diffuse Color (Fallback)", "Glossy Color (Fallback)"
                ]
                if combine_diff_glossy_eevee_active:
                    slots_to_check.extend([get_pass_name("diffuse_direct"), get_pass_name("diffuse_color"), get_pass_name("glossy_direct"), get_pass_name("glossy_color"), get_pass_name("transparent")])
                else:
                    slots_to_check.extend(["Diffuse Combined", "Glossy Combined"])
            
            # Store used slots with their connections
            slot_connections = []
            for slot in get_output_slots(layer_color_node):
                if slot.name in used_slots:
                    input_socket = next((inp for inp in layer_color_node.inputs if inp.name == slot.name), None)
                    if input_socket and input_socket.is_linked:
                        source_socket = input_socket.links[0].from_socket if input_socket.links else None
                        slot_connections.append((slot.name, source_socket))
                    else:
                        slot_connections.append((slot.name, None))
            
            # Clear all slots
            output_node_clear_slot(layer_color_node)
            
            # Re-add used slots and reconnect
            for slot_name, source_socket in slot_connections:
                output_node_new_slot(layer_color_node, slot_name)
                if source_socket:
                    node_tree.links.new(source_socket, layer_color_node.inputs[slot_name])
            
            # Log removed slots
            for slot_name in slots_to_check:
                if slot_name not in used_slots:
                    pass
        if previous_alpha_node:
            node_tree.links.new(previous_alpha_node.outputs["Image"], composite_node.inputs[0])

        self.report({"INFO"}, "Created node setup for all render layers in spreadsheet layout.")
        return {"FINISHED"}
# --------------------------------------------------------------------------
# Helper Functions
# --------------------------------------------------------------------------

def combine_inputs(node_tree, group_name, input_slot1, input_slot2, input_slot3, x_pos, y_pos):
    combine_node = ensure_node_group("Combine_Passes")
    combine_nodegroup = node_tree.nodes.new("CompositorNodeGroup")
    combine_nodegroup.node_tree = combine_node
    combine_nodegroup.location = (x_pos, y_pos)
    combine_nodegroup.label = "Combine " + group_name
    combine_nodegroup.hide = True
    node_tree.links.new(input_slot1, combine_nodegroup.inputs[0])
    node_tree.links.new(input_slot2, combine_nodegroup.inputs[1])
    node_tree.links.new(input_slot3, combine_nodegroup.inputs[2])
    return combine_nodegroup

def denoise_pass(node_tree, slot_name, source_image_slot, source_normal_slot, source_albedo_slot, dest_node, x_pos, y_pos, noisy_passes):
    denoise_node = node_tree.nodes.new("CompositorNodeDenoise")
    denoise_node.label = "Denoise " + str(slot_name)
    denoise_node.location = (x_pos, y_pos)
    denoise_node.hide = True
    node_tree.links.new(source_image_slot, denoise_node.inputs["Image"])
    node_tree.links.new(source_normal_slot, denoise_node.inputs["Normal"])
    node_tree.links.new(source_albedo_slot, denoise_node.inputs["Albedo"])
    
    # Check if slot already exists

    target_slot = get_output_slot_by_name(dest_node, slot_name)

    
    # Create new slot only if it doesn't exist
    if target_slot is None:
        try:
            output_node_new_slot(dest_node, slot_name)
            target_slot = get_latest_input(dest_node)
        except RuntimeError as e:
            return
    
    # Find the corresponding input socket for the slot
    target_input_socket = None
    for input_socket in dest_node.inputs:
        if input_socket.name == slot_name:
            target_input_socket = input_socket
            break
    
    # Remove existing links to the target input socket
    if target_input_socket and target_input_socket.is_linked:
        for link in target_input_socket.links:
            node_tree.links.remove(link)
    
    # Connect denoised output to the target input socket
    if target_input_socket:
        node_tree.links.new(denoise_node.outputs["Image"], target_input_socket)
    else:
        return
    
    noisy_passes.append([source_image_slot, slot_name])

def a_denoising_operation_is_checked(scene):
    return any([
        scene.render_manager.denoise_image,
        scene.render_manager.denoise_diffuse,
        scene.render_manager.denoise_glossy,
        scene.render_manager.denoise_transmission,
        scene.render_manager.denoise_alpha,
        scene.render_manager.denoise_volumedir,
        scene.render_manager.denoise_volumeind,
        scene.render_manager.denoise_shadow_catcher,
        scene.render_manager.denoise_lightgroup,
        scene.render_manager.denoise_emit,
        scene.render_manager.denoise_environment,
        scene.render_manager.denoise_shadow,
        scene.render_manager.denoise_ao
    ])

# --------------------------------------------------------------------------
# Registration
# --------------------------------------------------------------------------

class RenderManagerSettings(bpy.types.PropertyGroup):
    beauty_compression: bpy.props.EnumProperty(
        name="Beauty Compression",
        description="Compression method for beauty EXR outputs",
        items=[
            ("NONE", "None", ""), ("RLE", "RLE", ""), ("ZIPS", "ZIPS", ""), ("ZIP", "ZIP", ""),
            ("PIZ", "PIZ", ""), ("PXR24", "PXR24", ""), ("B44", "B44", ""), ("B44A", "B44A", ""),
            ("DWAA", "DWAA", ""), ("DWAB", "DWAB", "")
        ],
        default="DWAA",
        update=update_exr_compression
    )
    data_compression: bpy.props.EnumProperty(
        name="Data Compression",
        description="Compression method for data EXR outputs",
        items=[
            ("NONE", "None", ""), ("RLE", "RLE", ""), ("ZIPS", "ZIPS", ""), ("ZIP", "ZIP", ""),
            ("PIZ", "PIZ", ""), ("PXR24", "PXR24", ""), ("B44", "B44", ""), ("B44A", "B44A", ""),
            ("DWAA", "DWAA", ""), ("DWAB", "DWAB", "")
        ],
        default="ZIP",
        update=update_exr_compression
    )
    dwaa_compression_level: bpy.props.IntProperty(
        name="DWAA Compression Level",
        description="Quality of DWAA/DWAB compression (0 = smallest files, 100 = best quality). Blender 4.2 ignores this setting",
        default=90,
        min=0,
        max=100,
        update=update_exr_compression
    )
    fixed_for_y_up: bpy.props.BoolProperty(
        name="Make Y Up",
        description="Enable to make the coordinate system compatible with software that assumes Y is up",
        default=False
    )
    combine_diff_glossy: bpy.props.BoolProperty(
        name="Combine Diff/Glossy/Trans",
        description="Combine diff and glossy channels together (Cycles)",
        default=True
    )
    combine_diff_glossy_eevee: bpy.props.BoolProperty(
        name="Combine Diff/Glossy (Eevee)",
        description="In Eevee, combine Diffuse Direct * Diffuse Color and Specular Direct * Specular Color",
        default=True
    )
    denoise: bpy.props.BoolProperty(
        name="Enable",
        description="Enable per-pass denoising operations",
        default=True
    )
    denoise_image: bpy.props.BoolProperty(name="Image", description="Denoises the image pass", default=True)
    denoise_alpha: bpy.props.BoolProperty(name="Alpha", description="Denoises the alpha channel pass", default=False)
    denoise_diffuse: bpy.props.BoolProperty(name="Diffuse", description="Denoises diffuse pass", default=True)
    denoise_glossy: bpy.props.BoolProperty(name="Glossy", description="Denoises glossy pass", default=True)
    denoise_transmission: bpy.props.BoolProperty(name="Transmission", description="Denoises transparent pass", default=True)
    denoise_emit: bpy.props.BoolProperty(name="Emission", description="Denoise emission pass", default=False)
    denoise_environment: bpy.props.BoolProperty(name="Environment", description="Denoise environment pass", default=False)
    denoise_shadow: bpy.props.BoolProperty(name="Shadow", description="Denoise shadow pass", default=False)
    denoise_ao: bpy.props.BoolProperty(name="AO", description="Denoise ambient occlusion pass", default=False)
    denoise_lightgroup: bpy.props.BoolProperty(
        name="Light Group",
        description="Denoises passes related to light groups (requires manual setup in compositor)",
        default=False
    )
    lightgroup_include_combined: bpy.props.BoolProperty(
        name="Include Combined RGBA with Light Groups",
        description="When light groups are output, also include the full combined RGBA "
                    "beauty in the EXR. Lets compositors see the final image without "
                    "summing the light groups. Increases file size",
        default=False
    )
    denoise_volumedir: bpy.props.BoolProperty(name="Volume Direct", description="Denoises Direct Volumetrics", default=False)
    denoise_volumeind: bpy.props.BoolProperty(name="Volume Indirect", description="Denoises Indirect Volumetrics", default=False)
    denoise_shadow_catcher: bpy.props.BoolProperty(name="Shadow Catcher", description="Denoises shadow catcher pass", default=False)
    save_noisy_in_file: bpy.props.BoolProperty(
        name="Embed Noisy Passes",
        description="Keeps the noisy passes as a backup in the same file",
        default=False
    )
    save_noisy_separately: bpy.props.BoolProperty(
        name="Save Noisy Passes Separately",
        description="Keeps the noisy passes as a backup in a separate file",
        default=False
    )
    backup_passes: bpy.props.BoolProperty(
        name="Original Passes (32bit Only)",
        description="Save a full copy of the unmodified passes into a separate file",
        default=False
    )
    separate_rgb_data: bpy.props.BoolProperty(
        name="Separate RGB/Data",
        description="Write data passes (Depth, Normal, Vector, Cryptomatte, etc.) into their own file output node instead of combining them with the color/beauty output",
        default=True
    )
    color_depth_override: bpy.props.EnumProperty(
        items=(("16", "16", ""), ("32", "32", "")),
        description="Use the color depth configured in the OpenEXR output settings",
        name="Color Depth"
    )
    file_output_template: bpy.props.StringProperty(
        name="Output Path Template",
        description=(
            "Path template for manual output. Use {LayerName} as a token — it is "
            "replaced with each view layer's name when nodes are created. "
            "Example: //renders/MyShot/{LayerName}/MyShot_{LayerName}"
        ),
        default="//RenderOutputs/{LayerName}/{LayerName}"
    )
    use_native_output_filepath: bpy.props.BoolProperty(
        name="Use Native Output Filepath",
        description=(
            "Derive output paths from Blender's native render output path "
            "(Output Properties → Output). The view layer name is appended as "
            "a subfolder and as a suffix to the filename stem, e.g. "
            "renders/MyShot/Env_All/MyShot_Env_All.####.exr"
        ),
        default=True,
        update=_sync_template_from_native
    )

classes = (
    RenderManagerSettings,
    RENDER_MANAGER_OT_create_render_nodes,
    RENDER_MANAGER_OT_copy_layer_settings,
    RENDER_MANAGER_OT_paste_layer_settings,
    RENDER_MANAGER_OT_keep_auto_pass,
    RENDER_MANAGER_OT_view_layer_settings,
    RENDER_MANAGER_OT_add_render_layer,
    RENDER_MANAGER_OT_remove_render_layer,
    RENDER_MANAGER_OT_switch_layer,
    RENDER_MANAGER_OT_reorder_view_layer,
    RENDER_MANAGER_OT_debug_denoise_flags,
    RENDER_MANAGER_PT_panel
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.render_manager = bpy.props.PointerProperty(type=RenderManagerSettings)

def unregister():
    del bpy.types.Scene.render_manager
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
