"""The map collection: only what's inside the collection named after the map is built (exported, compiled,
baked, given nav and sound). Anything else in the scene (reference models, cameras, asset kits that collection
instances copy from) stays out of the map.

A scene made before this has no map collection: then the whole scene is the map, as it always was, and the build
log suggests Organize Scene. Organize Scene makes the collection and sorts what the map is built from into
collections by kind (the Add menu's categories); what isn't built stays outside.
"""
import bpy

KEY = "hl_map_collection"          # the scene's map collection (a pointer: renaming the map renames it)

# where each kind goes, under the map collection
WORLD, DETAIL, TERRAIN, LIGHTS, PROPS, MODELS = "World", "Detail", "Terrain", "Lights", "Props", "Custom Models"
ENTITIES, BRUSH_ENTITIES, VOLUMES, PREFABS, INSTANCES = "Entities", "Brush Entities", "Volumes", "Prefabs", "Instances"
CUTTERS = "Cutters"           # editing helpers: organized with the map, still excluded from export
VOLUME_CLASSES = {"hammerless_nav_region", "hammerless_nav_cut", "hammerless_no_bake", "hammerless_control"}


def select_new(context, obj) -> None:
    """Select an object the add-on has just made. It was linked into the active collection, which may be excluded
    from the view layer (unticked in the Outliner) or hidden: Blender then refuses to select it (an error, with the
    object already made). It goes into the scene's own collection as well then, so it shows and can be selected."""
    if obj.name not in context.view_layer.objects:
        if obj.name not in context.scene.collection.objects:
            context.scene.collection.objects.link(obj)
        context.view_layer.update()
    if obj.name in context.view_layer.objects:
        obj.select_set(True)


def map_collection(scene):
    """The scene's map collection, or None (a scene from before: the whole scene is the map)."""
    coll = scene.hammerless.map_collection
    if coll is not None and coll.name in bpy.data.collections and _linked(scene, coll):
        return coll
    return None


def _linked(scene, coll) -> bool:
    return coll in _all_children(scene.collection)


def _all_children(coll) -> set:
    out, stack = set(), list(coll.children)
    while stack:
        c = stack.pop()
        if c not in out:
            out.add(c)
            stack.extend(c.children)
    return out


def map_objects(scene) -> set:
    """Names of the objects the map is built from: the map collection's (with its sub-collections'), or the
    whole scene's when there's no map collection."""
    coll = map_collection(scene)
    objs = coll.all_objects if coll is not None else scene.objects
    names = {o.name for o in objs}
    return names & _ONLY[0] if _ONLY[0] is not None else names


_ONLY: list = [None]


class only_objects:
    """While open, the map is these objects alone (Export VMF > Selected): map_objects leaves the rest out, as if
    they were outside the map collection."""
    def __init__(self, names):
        self.names = set(names)

    def __enter__(self):
        _ONLY[0] = self.names
        return self

    def __exit__(self, *exc):
        _ONLY[0] = None
        return False


def in_map(obj, names: set) -> bool:
    return obj.name in names


def outside_but_built(scene) -> list:
    """Objects outside the map collection that would be built if they were in it (for the build log)."""
    from .extract import effective_role
    coll = map_collection(scene)
    if coll is None:
        return []
    inside = map_objects(scene)
    sources = _instance_sources(scene)
    return sorted(o.name for o in scene.objects
                  if o.name not in inside and o.visible_get() and o.name not in sources
                  and effective_role(o) not in ("IGNORE", "NONE") and o.parent is None)


def _instance_sources(scene) -> set:
    """Objects in collections that collection instances copy (an asset kit): they're built only as copies."""
    out = set()
    for o in scene.objects:
        src = o.instance_collection if o.instance_type == "COLLECTION" else None
        if src is not None:
            out.update(x.name for x in src.all_objects)
    return out


def sync_name(scene) -> None:
    """The map collection follows the map's name."""
    coll = map_collection(scene)
    name = scene.hammerless.map_name
    if coll is not None and name and coll.name != name:
        coll.name = name


# ---------------------------------------------------------------- organizing

def _world_category(obj):
    if obj.type != "MESH":
        return WORLD + "/Map Settings"
    materials = set()
    for index in {p.material_index for p in obj.data.polygons}:
        mat = obj.material_slots[index].material if index < len(obj.material_slots) else None
        if mat:
            materials.add((mat.hammerless.source_material.strip() or mat.name).replace("\\", "/").lower())
        else:
            materials.add("Unassigned Material")
    # Nodraw backs and skip sides do not obscure the brush's useful material (e.g. hint/skip brushes).
    significant = materials - {"tools/toolsnodraw", "tools/toolsskip"}
    if significant:
        materials = significant
    label = next(iter(materials)) if len(materials) == 1 else "Mixed Materials" if materials else "Unassigned Material"
    return WORLD + "/" + label


def _category_parts(category):
    # A Source material path is one collection label, not a further collection hierarchy.
    return category.split("/", 1) if category.startswith(WORLD + "/") else category.split("/")


def organize_preset_objects(context):
    """Explicit conversion also sorts hidden presets, preserving their visibility.

    Ordinary Organize deliberately leaves hidden objects alone. This targeted
    operation is for the objects the user has asked to convert and reorganize.
    """
    coll = map_collection(context.scene)
    if coll is None:
        organize(context)
        coll = map_collection(context.scene)
    objects = [o for o in coll.all_objects if o.hammerless.preset and o.parent is None
               and not o.library and not o.override_library]
    for obj in objects:
        category = _category(obj)
        if not category:
            continue
        invisible = not obj.visible_get()
        target = coll
        for part in _category_parts(category):
            target = _child(target, part)
        for item in [obj] + list(obj.children_recursive):
            if item.library or item.override_library:
                continue
            _freeze_settings(item)
            if target not in item.users_collection:
                target.objects.link(item)
            for old in list(item.users_collection):
                if old is not target and not old.library:
                    old.objects.unlink(item)
        if invisible:
            obj.hide_set(True)
    _drop_empty(context.scene, coll)


def _brush_entity_category(cls):
    if cls == "func_detail":
        return DETAIL
    if cls.startswith("trigger_"):
        return 'Gameplay/Triggers'
    if cls in {"fog_volume", "func_nav_blocker", "func_viscluster",
                                            "func_areaportal", "func_areaportalwindow", "func_occluder"}:
        return VOLUMES
    return BRUSH_ENTITIES


def _imported_categories(scene):
    """Stored solid IDs retain entity ownership even after users clear Blender parenting."""
    from .vmfimport import SOURCE_KEY, KIND, ID, INDEX, _document, _originals
    source = bpy.data.texts.get(scene.get(SOURCE_KEY, ""))
    if source is None:
        return {}
    doc = _document(source, scene.hammerless.lightmap_scale_imported)
    entities = _originals(scene.objects, "entity", INDEX)
    solids = {}
    categories = {}
    for index, entity in enumerate(doc.entities):
        brushes = entity.blocks("solid")
        if not brushes:
            continue
        obj = entities.get(index)
        cls = obj.hammerless.classname if obj is not None else entity.get("classname", "")
        category = _brush_entity_category(cls)
        if obj is not None:
            categories[obj.name] = category
        for brush in brushes:
            solids[int(brush.get("id"))] = category
    for obj in scene.objects:
        if obj.get(KIND) in ("solid", "disp") and obj.get(ID) in solids:
            categories[obj.name] = solids[obj.get(ID)]
    return categories


def _category(obj, imported=None) -> str | None:
    """Where an object goes under the map collection ("A/B": a collection inside another), or None: it isn't
    built, so it stays where it is. Cutter helpers are organized but remain excluded from the build."""
    from ..core.entities import CATALOG
    from .extract import detail_choice, effective_role
    from .vmfimport import KIND
    from .blockgrid import is_cutter
    hs = obj.hammerless
    if is_cutter(obj):
        return CUTTERS
    if imported and obj.name in imported:
        return imported[obj.name]
    kind = obj.get(KIND)
    if kind == "world":
        return _world_category(obj)
    if kind == "disp":
        return TERRAIN
    if kind == "solid":
        return _world_category(obj)
    if kind == "entity" and any(c.get(KIND) in ("solid", "disp") for c in obj.children):
        return _brush_entity_category(hs.classname or "")
    if hs.preset in ('SURVIVAL_START', 'SURVIVAL_ARENA'):
        return 'Gameplay/Survival'
    if hs.preset == 'ZOMBIE_SPAWN_AREA':
        return 'Gameplay/Spawn Areas'
    if hs.preset in ('ZOMBIE_LADDER', 'ZOMBIE_CLIMB', 'LADDER'):
        return 'Gameplay/Navigation'
    if hs.preset and hs.role == 'IGNORE':
        return 'Gameplay/Assemblies'
    if (hs.classname or '').startswith('trigger_'):
        return 'Gameplay/Triggers'
    if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
        return INSTANCES
    role = effective_role(obj)
    cls = hs.classname or ""
    if role == "BRUSH":
        return DETAIL if detail_choice(obj) == "DETAIL" else _world_category(obj)
    if role == "TERRAIN":
        return TERRAIN
    if role == "LIGHT":
        return LIGHTS
    if role == "MODEL":
        return MODELS
    if role == "BRUSH_ENTITY":
        return VOLUMES if cls in VOLUME_CLASSES else BRUSH_ENTITIES
    if role == "ENTITY":
        d = CATALOG.get(cls)
        if d is not None:
            if d.category == "Props":
                return PROPS
            if d.category == "Lights":
                return LIGHTS
            if d.category == "Brush Entities":
                return BRUSH_ENTITIES
            return f"{ENTITIES}/{d.category}"
        if cls.startswith("prop_"):
            return PROPS
        if cls.startswith("light"):
            return LIGHTS
        return f"{ENTITIES}/Other"
    return None


def _child(parent, name: str):
    """parent's sub-collection called name (made if missing; Blender may add .001 to keep names unique)."""
    for c in parent.children:
        if c.get("hl_category") == name:
            return c
    c = bpy.data.collections.new(name)
    c["hl_category"] = name
    parent.children.link(c)
    return c


def _freeze_settings(obj) -> None:
    """Roles and Detail settings that come from the object's collection go onto the object itself, so moving it
    out of that collection doesn't change how it's built."""
    from .extract import collection_role, detail_choice, effective_role
    hs = obj.hammerless
    if hs.role == "AUTO" and collection_role(obj) != "NONE":
        hs.role = effective_role(obj)
    if hs.brush_detail == "AUTO":
        choice = detail_choice(obj)
        if choice != "AUTO":
            hs.brush_detail = choice


def organize(context) -> dict:
    """Make the map collection and sort the scene into it. Returns counts for the report."""
    from .vmfimport import KIND
    from .blockgrid import is_cutter
    scene = context.scene
    name = scene.hammerless.map_name or "my_map"
    coll = map_collection(scene)
    if coll is None:
        coll = bpy.data.collections.new(name)
        scene.collection.children.link(coll)
        scene.hammerless.map_collection = coll
    sync_name(scene)
    sources = _instance_sources(scene)
    imported_categories = _imported_categories(scene)
    moved = left = 0
    imported = 0
    for obj in list(scene.objects):
        if obj.parent is not None:
            continue                  # (children go with their parent)
        # Individually hidden imported objects/cutters can be sorted without revealing them. Collections hidden
        # or excluded in the view layer stay untouched: moving out could make their objects visible.
        hidden_helper = (obj.get(KIND) is not None or is_cutter(obj)) and (
            not any(_layer_hidden(context.view_layer, c) for c in obj.users_collection))
        hidden_helper = hidden_helper and obj.name in context.view_layer.objects and (obj.hide_get() or obj.hide_viewport)
        if obj.name in sources or (not obj.visible_get() and not hidden_helper):
            left += 1
            continue                  # (hidden or an asset kit's: not built, stays outside)
        cat = _category(obj, imported_categories)
        if cat is None:
            left += 1
            continue
        target = coll
        for part in _category_parts(cat):
            target = _child(target, part)
        imported += obj.get(KIND) is not None
        for o in [obj] + list(obj.children_recursive):
            if o.library is not None or o.override_library is not None:
                continue                  # (linked: left where its file puts it)
            if is_cutter(o) and any(_layer_hidden(context.view_layer, c) for c in o.users_collection):
                continue                  # (an excluded local cutter must not become active by moving its owner)
            hidden = o.hide_get() if o.name in context.view_layer.objects else False
            _freeze_settings(o)
            if target not in o.users_collection:
                target.objects.link(o)
            for c in list(o.users_collection):
                if c is not target and c.library is None:
                    c.objects.unlink(o)
            if hidden:
                o.hide_set(True)
            moved += 1
    removed = _drop_empty(scene, coll)
    _known[scene.name] = {o.session_uid for o in scene.objects}
    for o in scene.objects:
        _sigs[o.session_uid] = _sig(o)
    # new objects (Shift+A, the Add panel) land in the map
    lc = _layer_collection(context.view_layer.layer_collection, coll)
    if lc is not None:
        context.view_layer.active_layer_collection = lc
    return {"moved": moved, "left": left, "imported": imported, "removed": removed}


def _top_collection(scene, coll):
    """The collection directly under the scene's that holds coll (or coll itself)."""
    for top in scene.collection.children:
        if top is coll or coll in _all_children(top):
            return top
    return None


def _drop_empty(scene, keep) -> int:
    """Remove collections left empty by organizing (no objects, nothing in them, no Hammerless settings)."""
    removed = 0
    changed = True
    while changed:
        changed = False
        for c in list(_all_children(scene.collection)):
            if c is keep or c.objects or c.children or c.users > 1:
                continue
            hs = getattr(c, "hammerless", None)
            if hs is not None and (hs.role != "NONE" or hs.brush_detail != "NONE"):
                continue
            if any(o.instance_collection == c for o in bpy.data.objects):
                continue
            bpy.data.collections.remove(c)
            removed += 1
            changed = True
    return removed


def _layer_collection(lc, coll):
    if lc.collection == coll:
        return lc
    for child in lc.children:
        found = _layer_collection(child, coll)
        if found is not None:
            return found
    return None


# ---------------------------------------------------------------- keeping it sorted

_known: dict = {}             # scene name -> its objects already seen (session ids: renaming isn't new)
_known_colls: dict = {}       # scene name -> its collections already seen (an appended collection is new)
_pending: dict = {}           # object session id -> True when new (else: its kind may have changed)
_timer = [False]
_new_colls: dict = {}         # scene name -> collections that appeared since the last sort
_sigs: dict = {}              # object session id -> its kind settings when last seen (see _sig)
_counts: dict = {}            # scene name -> (objects, collections) when last listed
_outside: dict = {}           # scene name -> objects updated in its depsgraph that aren't in it (instanced)


def _sig(obj) -> tuple:
    """What an object's kind (_category) comes from on the object itself: an update that leaves these alone
    (selecting, moving, editing the mesh) can't change where it goes. Cheap: no collection lookups."""
    hs = obj.hammerless
    return (hs.role, hs.classname, hs.preset, hs.brush_detail, obj.type, obj.instance_type,
            obj.instance_collection.name if obj.instance_collection is not None else "", bool(obj.get('hl_cutter')))


@bpy.app.handlers.persistent
def _on_undo(*_args):
    """Undo and redo bring objects back as they were: not new ones to sort (and no new undo step)."""
    _known.clear()
    _known_colls.clear()
    _pending.clear()
    _new_colls.clear()
    _sigs.clear()


def _sorted_place(coll, c) -> bool:
    """A collection objects are sorted into: the map collection itself or one of its kind collections."""
    return c is coll or (c.get("hl_category") is not None and c in _all_children(coll))


def _layer_hidden(view_layer, coll) -> bool:
    """The collection is excluded from the view layer or hidden in it (what's moved there would vanish)."""
    paths = []
    def find(lc, hidden=False):
        hidden = hidden or lc.exclude or lc.hide_viewport or lc.collection.hide_viewport
        if lc.collection == coll:
            paths.append(hidden)
        for ch in lc.children:
            find(ch, hidden)
    if view_layer is not None:
        find(view_layer.layer_collection)
    # A collection may be linked under more than one parent: any visible path counts.
    return bool(paths) and all(paths)


class _Batch:
    """What one sorting pass looks up for every object, worked out once."""

    def __init__(self, scene, new_colls=None):
        self.coll = map_collection(scene)
        self.sources = _instance_sources(scene)
        self.new_colls = new_colls or set()
        kids = set(_all_children(self.coll)) if self.coll is not None else set()
        self.places = {self.coll} | {c for c in kids if c.get("hl_category") is not None}
        self.hidden: dict = {}
        # (obj.users_collection walks every collection each time: one pass for the whole batch)
        self._users: dict = {}
        for c in [scene.collection] + list(bpy.data.collections):
            for o in c.objects:
                self._users.setdefault(o.session_uid, []).append(c)

    def users(self, obj) -> list:
        return self._users.get(obj.session_uid, [])

    def is_hidden(self, target) -> bool:
        if target.name not in self.hidden:
            self.hidden[target.name] = _layer_hidden(bpy.context.view_layer, target)
        return self.hidden[target.name]


def place(scene, obj, new: bool, sources: set | None = None, new_colls: set | None = None, batch=None) -> bool:
    """Put one object (and the objects parented under it) where its kind goes. A new object is moved from
    anywhere but a collection that came with it (an appended or imported collection: a reference, an asset
    kit); an existing one only from the map collection or its kind collections (not from collections you
    made inside the map). Returns whether it moved."""
    from .vmfimport import KIND
    batch = batch or _Batch(scene, new_colls)
    coll = batch.coll
    if coll is None or obj is None or obj.name not in scene.objects or obj.parent is not None:
        return False
    if batch.is_hidden(coll):
        return False
    if obj.library is not None or obj.override_library is not None:
        return False                  # (linked: not this file's to move)
    sources = batch.sources if sources is None else sources
    new_colls = batch.new_colls if new_colls is None else new_colls
    if obj.get(KIND) is not None or not obj.visible_get() or obj.name in sources:
        return False
    users = batch.users(obj)
    if new and new_colls and users and all(c.session_uid in new_colls for c in users):
        return False                  # (it came in its own collection: that collection decides)
    cat = _category(obj)
    if cat is None:
        return False
    if not new and not all(c in batch.places for c in users):
        return False
    probe = coll
    for part in _category_parts(cat):        # (a hidden or excluded kind collection, or one above it: left alone)
        probe = next((c for c in probe.children if c.get("hl_category") == part), None)
        if probe is None:
            break
        if batch.is_hidden(probe):
            return False
    target = coll
    for part in _category_parts(cat):
        target = _child(target, part)
    if list(users) == [target]:
        return False
    for o in [obj] + list(obj.children_recursive):
        if o is not obj and not new and not all(c in batch.places for c in batch.users(o)):
            continue
        if o.library is not None or o.override_library is not None:
            continue
        _freeze_settings(o)
        if target not in o.users_collection:
            target.objects.link(o)
        for c in list(o.users_collection):
            if c is not target and c.library is None:
                c.objects.unlink(o)
    return True


def place_blockout(context, obj) -> bool:
    """Place a newly drawn shape before its undo checkpoint, using the existing map layout.

    Local cutters stay with their owner, including custom collections. Ordinary
    shapes/global cutters use the same World/Detail/Cutters categories as Organize.
    Legacy scenes remain whole-scene maps until the user runs Organize Scene.
    """
    from . import blockcut, blockgrid
    if obj is None or obj.library is not None or obj.override_library is not None:
        return False
    if blockgrid.is_cutter(obj) and obj.get(blockcut.SCOPE) == 'LOCAL':
        owner = obj.get(blockcut.OWNER)
        if not isinstance(owner, bpy.types.Object) or owner.name not in context.scene.objects:
            return False
        targets = list(owner.users_collection)
        if not targets:
            return False
    else:
        coll = map_collection(context.scene)
        if coll is None or _layer_hidden(context.view_layer, coll):
            return False
        if place(context.scene, obj, new=True):
            return True
        if obj.name in coll.all_objects:
            return False
        # A hidden category must not hide a newly drawn shape. The visible map
        # root is a safe fallback which still includes the shape in exports.
        targets = [coll]
    old = list(obj.users_collection)
    if set(old) == set(targets):
        return False
    _freeze_settings(obj)            # retain Detail inherited from the original collection
    for target in targets:
        if target not in obj.users_collection:
            target.objects.link(obj)
    for collection in old:
        if collection not in targets and collection.library is None:
            collection.objects.unlink(obj)
    return True


def _apply_pending():
    _timer[0] = False
    scene = bpy.context.scene
    by_uid = {o.session_uid: o for o in scene.objects}
    moved = 0
    pending = dict(_pending)
    _pending.clear()                  # (first: an error below mustn't make it try again on every update)
    batch = _Batch(scene, _new_colls.pop(scene.name, set()))   # (once a batch: thousands of objects stay quick)
    for uid, new in pending.items():
        try:
            moved += place(scene, by_uid.get(uid), new, batch=batch)
        except (ReferenceError, RuntimeError, AttributeError):
            pass
    if moved:
        try:
            bpy.ops.ed.undo_push(message="Hammerless: sort into the map collection")
        except RuntimeError:
            pass
    return None


@bpy.app.handlers.persistent
def _on_depsgraph(scene, depsgraph):
    if map_collection(scene) is None:
        return
    counts = (len(scene.objects), len(bpy.data.collections))
    known_now = _known.get(scene.name)
    outside = _outside.setdefault(scene.name, set())   # (evaluated here but not the scene's: instanced collections)
    unknown = {u.id.original.session_uid for u in depsgraph.updates if isinstance(u.id, bpy.types.Object)} - (
        known_now or set()) - outside
    if _counts.get(scene.name) != counts or known_now is None or unknown:
        # (objects or collections added or removed: only then is every object listed, not on each move or
        # each of a build's scene updates)
        _counts[scene.name] = counts
        ids = {o.session_uid: o for o in scene.objects}
        outside |= unknown - ids.keys()            # (not listed again for these)
        known = _known.get(scene.name)
        _known[scene.name] = set(ids)
        colls = {c.session_uid for c in bpy.data.collections}
        known_colls = _known_colls.get(scene.name)
        _known_colls[scene.name] = colls
        if known is None:
            for o in ids.values():        # (first look at this scene: what's there stays where it is)
                _sigs[o.session_uid] = _sig(o)
            return
        if known_colls is not None and colls - known_colls and ids.keys() - known:
            # (collections that came with new objects, e.g. Append: kept until those are sorted)
            _new_colls.setdefault(scene.name, set()).update(colls - known_colls)
        for uid in ids.keys() - known:
            _pending[uid] = True
            _sigs[uid] = _sig(ids[uid])
    for u in depsgraph.updates:
        if isinstance(u.id, bpy.types.Object):    # (a settings change can come tagged as a transform one)
            o = u.id.original
            sig = _sig(o)
            if _sigs.get(o.session_uid) != sig:     # (its kind settings changed: maybe it goes elsewhere now)
                _sigs[o.session_uid] = sig
                _pending.setdefault(o.session_uid, False)
    if _pending and not _timer[0]:
        _timer[0] = True
        bpy.app.timers.register(_apply_pending, first_interval=0.0)


@bpy.app.handlers.persistent
def _on_load(*_args):
    _counts.clear()
    _outside.clear()
    _known.clear()
    _pending.clear()
    _known_colls.clear()
    _new_colls.clear()
    _sigs.clear()
    convert_old_volumes()
    from .lamps import convert_light_entities
    convert_light_entities()             # (light entities from older files: Blender lights now)
    from .logic import migrate_brains
    migrate_brains()                     # (world graphs from before brains: each gets its empty)
    from .lightpresets import PATTERNS, apply_pattern, preset_slot
    for o in bpy.data.objects:           # (lights given a Pattern before patterns were Behaviours)
        if (o.type == "LIGHT" and o.library is None and o.hammerless.light_pattern in PATTERNS
                and preset_slot(o) is None):
            apply_pattern(o)


def convert_old_volumes() -> int:
    """No Nav Volumes and No Bake Volumes become Control Volumes doing the same (nav, Not inside; light, its
    mode). Returns how many."""
    from ..core.control import _on
    from ..core.entities import CONTROL, NAV_CUT, NO_BAKE
    n = 0
    for o in bpy.data.objects:
        if o.library is not None or o.override_library is not None:
            continue                     # (linked: not this file's to change; still read as the old kind)
        cls = o.hammerless.classname
        if cls not in (NAV_CUT, NO_BAKE):
            continue
        kv = {k.key: k.value for k in o.hammerless.keyvalues}
        only = cls == NO_BAKE and _on(kv.get("invert", "0"))
        values = {"enabled": kv.get("enabled", "1"), "mode": "ONLY" if only else "EXCLUDE", "nav": "1" if cls == NAV_CUT else "0",
                  "light": "1" if cls == NO_BAKE else "0", "vis": "0", "sound": "0", "spawns": "0"}
        o.hammerless.keyvalues.clear()
        for k, v in values.items():
            item = o.hammerless.keyvalues.add()
            item.key, item.value = k, v
        o.hammerless.classname = CONTROL
        n += 1
    return n


class HL_OT_organize_scene(bpy.types.Operator):
    bl_idname = "hammerless.organize_scene"
    bl_label = "Organize Scene"
    bl_description = ("Put the map in a collection named after it, sorted by kind (world, detail, terrain, lights, "
                      "props, entities, volumes, prefabs, instances, including imported maps). Only what's in it is "
                      "built: things that aren't built (cameras, reference objects, hidden ones, asset kits) stay "
                      "outside. Ctrl+Z undoes it")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        r = organize(context)
        coll = map_collection(context.scene)
        self.report({"INFO"}, f"Organized into '{coll.name}': {r['moved']} object(s) sorted"
                              + (f", including {r['imported']} imported object group(s)" if r["imported"] else "")
                              + (f"; {r['left']} not built, left outside" if r["left"] else ""))
        return {"FINISHED"}


CLASSES = (HL_OT_organize_scene,)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.handlers.undo_post.append(_on_undo)
    bpy.app.handlers.redo_post.append(_on_undo)


def unregister():
    if _on_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    for h in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _on_undo in h:
            h.remove(_on_undo)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
