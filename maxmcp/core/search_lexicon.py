"""Bilingual (Chinese + English) domain lexicon and synonym expansion for tool discovery.

Compatible with Python 3.9+ so both the MCP server (Python 3.13) and in-Max scripts
across 3ds Max 2023-2027 share identical search behavior.
"""

from __future__ import annotations

import re

_ASCII_WORD = re.compile(r"[a-z0-9_]+")
_STOP_WORDS = frozenset(
    "a an and as at by for from in into is it of on or the to with 3ds max tool tools mx sdk".split()
)

# Chinese domain keywords/phrases -> canonical English search tokens + target tool hints.
_ZH_LEXICON: tuple[tuple[str, str], ...] = (
    # Modeling & Topology
    ("布尔", "boolean subtract union intersect cutter boolean_operation"),
    ("挖洞", "boolean subtract cutter hole boolean_operation"),
    ("开孔", "boolean subtract cutter hole boolean_operation"),
    ("打孔", "boolean subtract cutter hole boolean_operation"),
    ("差集", "boolean subtract boolean_operation"),
    ("并集", "boolean union boolean_operation"),
    ("交集", "boolean intersect boolean_operation"),
    ("多边形", "poly mesh polygon editable mesh_edit inspect_mesh"),
    ("网格", "mesh poly vertices faces create_mesh inspect_mesh mesh_edit"),
    ("顶点", "vertex vertices poly conform edit_vertices mesh_edit"),
    ("切角", "chamfer bevel edge mesh_edit"),
    ("倒角", "bevel chamfer extrude bevel_profile mesh_edit"),
    ("挤出", "extrude poly spline add_modifier mesh_edit"),
    ("内插", "inset face poly mesh_edit"),
    ("桥接", "bridge poly edge face mesh_edit"),
    ("焊接", "weld vertex vertices mesh_edit"),
    ("环切", "loop ring cut slice poly mesh_edit"),
    ("放样", "loft section profile loft_mesh"),
    ("曲线", "curve spline bezier profile curve_model inspect_curve edit_curve"),
    ("样条", "spline knot curve shape draw_spline"),
    ("车削", "lathe spline revolve add_modifier"),
    ("扫掠", "sweep spline profile path add_modifier"),
    ("修改器", "modifier stack add_modifier set_modifier_property remove_modifier"),
    ("弯曲", "bend modifier angle add_modifier"),
    ("扭曲", "twist modifier add_modifier"),
    ("涡轮平滑", "turbosmooth subdivide smooth modifier add_modifier"),
    ("细分", "subdivide turbosmooth opensubdiv mesh smooth"),
    ("对称", "symmetry mirror modifier clone"),
    ("加壳", "shell thickness solidify modifier add_modifier"),
    ("塌陷", "collapse modifier stack collapse_modifier_stack"),
    ("穿模", "contact penetration intersection overlap collide contact_check"),
    ("碰撞检测", "contact intersection overlap contact_check"),
    ("接触", "contact touch gap penetration contact_check"),
    ("拓扑检查", "geometry qa manifold degenerate normal geometry_qa"),
    ("法线", "normal flip unify geometry_qa mesh_edit"),
    ("破面", "geometry qa open edge nonmanifold degenerate geometry_qa"),
    # Objects & Scene Organization
    ("创建", "create object primitive box sphere cylinder plane create_object"),
    ("盒子", "box cube create_object"),
    ("立方体", "box cube create_object"),
    ("球体", "sphere ball create_object"),
    ("圆柱", "cylinder tube create_object"),
    ("平面", "plane ground floor create_object"),
    ("移动", "move translate position transform transform_object"),
    ("旋转", "rotate rotation orientation Euler transform_object"),
    ("缩放", "scale size resize transform_object"),
    ("变换", "transform move rotate scale matrix transform_object"),
    ("朝向", "orientation axis forward up pivot analyze_node_orientation"),
    ("轴心", "pivot center align orientation"),
    ("对齐", "align snap contact position"),
    ("克隆", "clone copy instance reference array clone_objects"),
    ("复制", "clone copy duplicate clone_objects"),
    ("实例", "instance instances clone get_instances clone_objects"),
    ("阵列", "array clone offset count railclone clone_objects"),
    ("父子", "parent child link hierarchy set_parent get_hierarchy"),
    ("层级", "hierarchy parent children tree get_hierarchy"),
    ("成组", "group ungroup assembly manage_groups"),
    ("图层", "layer layers visibility manage_layers"),
    ("重命名", "rename batch name batch_rename_objects"),
    ("隐藏", "hide unhide visibility isolate set_visibility"),
    ("显示", "show unhide visibility set_visibility"),
    ("删除", "delete remove erase delete_objects"),
    ("选择", "select selection filter select_objects query_scene"),
    ("场景", "scene overview delta info reset save query_scene manage_scene"),
    ("撤销", "undo rollback step undo_last"),
    ("导入", "import merge file obj fbx smart_import merge_from_file"),
    ("合并", "merge max file scene merge_from_file"),
    # Materials & Shading
    ("材质", "material shader pbr physical assign_material set_material_property get_materials"),
    ("贴图", "texture bitmap map texmap uv pbr material_network"),
    ("纹理", "texture map bitmap osl pbr"),
    ("粗糙度", "roughness glossiness pbr material"),
    ("金属", "metalness metallic pbr material"),
    ("玻璃", "glass transmission ior refraction material"),
    ("透明", "opacity cutout alpha transmission material"),
    ("节点图", "network graph material shader wire inspect_material_network"),
    ("着色器", "shader osl material write_osl_shader introspect_osl"),
    ("展UV", "uv uvw unwrap map planar box"),
    # Lighting, Cameras & Rendering
    ("灯光", "light lighting area lamp intensity kelvin render_setup"),
    ("布光", "light studio three point sun environment render_setup"),
    ("太阳", "sun sky daylight azimuth elevation render_setup"),
    ("环境光", "environment hdri dome sky ibl render_setup"),
    ("相机", "camera cam fov target exposure depth render_setup"),
    ("摄像机", "camera cam fov aim exposure render_setup"),
    ("渲染", "render vray corona octane fstorm arnold quality render_setup"),
    ("曝光", "exposure ev camera tone highlight render_setup"),
    # Viewport & Visual Inspection
    ("视口", "viewport view camera frame orbit capture_viewport set_viewport agent_viewport"),
    ("截图", "capture screenshot viewport multi view annotate capture_viewport capture_multi_view"),
    ("多视角", "multi view angles grid front top three_quarter capture_multi_view"),
    ("四视图", "multi view front right top perspective capture_multi_view"),
    ("白模", "clay edges shading wireframe capture_multi_view capture_viewport"),
    ("线框", "wireframe edges shading viewport"),
    ("框选", "frame zoom fit bounds set_viewport agent_viewport"),
    ("拾取", "pick ray component screen pixel pick_component agent_viewport"),
    ("标注", "annotate marks som labels ruler axes capture_viewport"),
    ("坐标", "coordinate world screen project point transform agent_viewport"),
    # Animation & Controllers
    ("动画", "animation keyframe frame timeline controller keyframe_tracks"),
    ("关键帧", "keyframe keys track curve tangent bake keyframe_tracks"),
    ("时间轴", "timeline frame range fps keyframe_tracks"),
    ("控制器", "controller list bezier expression script constraint inspect_track_view"),
    ("连线", "wire parameter link expression wire_params list_wireable_params"),
    ("约束", "constraint path lookat position orientation controller"),
    ("烘焙", "bake resample keys animation keyframe_tracks"),
    # Third-party Plugins
    ("粒子", "tyflow particle flow event birth operator get_tyflow_info create_tyflow"),
    ("破碎", "tyflow voronoi fracture physx rigidbody set_tyflow_physx"),
    ("物理", "physx rigidbody simulation collision tyflow set_tyflow_physx"),
    ("散布", "scatter forest pack distribution surface scatter_forest_pack"),
    ("种树", "scatter forest pack vegetation trees cosmos scatter_forest_pack"),
    ("栏杆", "railclone parametric array spline style get_railclone_style set_railclone_style"),
    ("资产", "cosmos asset model library search download cosmos_search cosmos_download"),
    ("弹窗", "dialog modal prompt window blocked max_dialogs"),
    ("卡死", "hang busy unresponsive stack diagnostics get_bridge_status capture_hang_diagnostics"),
)

# English colloquial/synonym token -> canonical domain tokens.
_EN_SYNONYMS: dict[str, str] = {
    "cut": "boolean subtract cutter slice boolean_operation",
    "carve": "boolean subtract cutter boolean_operation",
    "hole": "boolean subtract cutter boolean_operation",
    "punch": "boolean subtract cutter boolean_operation",
    "csg": "boolean subtract union intersect boolean_operation",
    "bevel": "bevel chamfer extrude bevel_profile mesh_edit",
    "chamfer": "chamfer bevel edge mesh_edit",
    "extrude": "extrude mesh_edit add_modifier",
    "inset": "inset face poly mesh_edit",
    "subdivide": "turbosmooth smooth subdivide add_modifier",
    "duplicate": "clone copy instance clone_objects",
    "copy": "clone copy clone_objects",
    "array": "clone offset railclone clone_objects",
    "move": "transform translate position transform_object",
    "translate": "transform move position transform_object",
    "rotate": "transform rotation orientation transform_object",
    "resize": "transform scale size transform_object",
    "link": "parent hierarchy wire set_parent",
    "reparent": "parent hierarchy set_parent",
    "screenshot": "capture viewport image capture_viewport capture_multi_view",
    "snapshot": "capture viewport scene delta capture_viewport query_scene",
    "turntable": "capture multi view orbit frames capture_multi_view",
    "clay": "shading clay edges capture_multi_view capture_viewport",
    "annotate": "annotate marks labels som capture_viewport",
    "som": "annotate marks labels pick capture_viewport",
    "collide": "contact intersection overlap penetration contact_check",
    "collision": "contact intersection physx contact_check",
    "overlap": "contact overlap duplicate geometry_qa contact_check",
    "intersect": "boolean intersect contact contact_check boolean_operation",
    "penetration": "contact depth overlap contact_check",
    "hdri": "environment sky dome light render_setup",
    "sunlight": "sun sky daylight light render_setup",
    "daylight": "sun sky environment render_setup",
    "lighting": "light sun environment camera render_setup",
    "cam": "camera fov exposure aim render_setup",
    "shader": "material osl pbr network assign_material write_osl_shader",
    "albedo": "base color diffuse material pbr",
    "roughness": "material pbr physical roughness",
    "uv": "uvw unwrap texture map modifier",
    "unwrap": "uvw uv modifier edit",
    "fracture": "tyflow voronoi physx particle",
    "particles": "tyflow particle flow operator",
    "particle": "tyflow particles flow operator",
    "foliage": "scatter forest pack cosmos",
    "trees": "scatter forest pack cosmos",
    "undo": "undo rollback step undo_last",
    "dialog": "dialogs modal prompt blocked max_dialogs",
    "hung": "hang unresponsive diagnostics stack get_bridge_status capture_hang_diagnostics",
}


def stem_word(word: str) -> str:
    """Normalize a lowercase ASCII token with light plural/gerund stemming."""
    if len(word) > 5 and word.endswith("ing"):
        base = word[:-3]
        return base[:-1] if len(base) > 3 and base[-1] == base[-2] else base
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def tokenize_english(text: str) -> set[str]:
    """Extract normalized English words and split snake_case identifiers."""
    out: set[str] = set()
    for raw in _ASCII_WORD.findall(text.lower()):
        for part in raw.split("_"):
            if not part or part in _STOP_WORDS:
                continue
            out.add(part)
            stemmed = stem_word(part)
            if stemmed and stemmed not in _STOP_WORDS:
                out.add(stemmed)
    return out


def expand_query(query: str) -> tuple[set[str], set[str]]:
    """Return (primary_terms, expanded_synonym_terms) for a Chinese/English query."""
    lowered = query.lower()
    primary = tokenize_english(lowered)
    expanded: set[str] = set()

    # Match Chinese domain terms/phrases (substring match handles unspaced CJK naturally).
    for zh_phrase, expansion in _ZH_LEXICON:
        if zh_phrase in query:
            tokens = tokenize_english(expansion)
            # Direct tool-name tokens containing '_' in expansion get added as exact identifiers too.
            for raw in _ASCII_WORD.findall(expansion.lower()):
                if "_" in raw:
                    expanded.add(raw)
            expanded.update(tokens)

    # Expand English colloquial synonyms.
    for token in list(primary):
        syn = _EN_SYNONYMS.get(token)
        if syn:
            for raw in _ASCII_WORD.findall(syn.lower()):
                if "_" in raw:
                    expanded.add(raw)
            expanded.update(tokenize_english(syn))

    # Include raw snake_case identifiers typed directly by the caller (e.g. "boolean_operation").
    for raw in _ASCII_WORD.findall(lowered):
        if "_" in raw:
            primary.add(raw)

    expanded -= primary
    return primary, expanded
