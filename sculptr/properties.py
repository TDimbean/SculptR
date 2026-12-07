from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from .catalog import HUNYUAN_LICENSE_URL, HUNYUAN_V2_LICENSE_URL
from .ui_helpers import IMAGE_VIEWS


def _default_models_directory():
    return bpy.utils.user_resource("DATAFILES", path="sculptr/models")


class SculptRPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    models_directory: StringProperty(
        name="Models Folder",
        description="Folder containing SculptR models, runtimes, and job state",
        default=_default_models_directory(),
        subtype="DIR_PATH",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "models_directory")
        notice = layout.box()
        # Passive attribution, nothing else: these rows state whose artifacts the
        # hub fetches. They authorize no action, and no gate reads them.
        notice.label(text="Hunyuan model license notice", icon="INFO")
        notice.label(text="This extension is only a hub for you to download and launch the models.")
        notice.label(text="License for their use can only be granted by Tencent")
        notice.label(text=f"Hunyuan 3D 2.1: {HUNYUAN_LICENSE_URL}")
        notice.label(text=f"Hunyuan 3D 2.0: {HUNYUAN_V2_LICENSE_URL}")


def _reduce_mesh_update(self, context):
    """Checking Reduce Mesh on an empty target lifts it to the 1,000 floor.

    The floor lives in the protocol and the property's own soft_min; a checkbox
    that armed a zero would submit the as-sampled mesh while the panel read as
    if it reduced, so the toggle answers that in the user's own words instead.
    """
    if self.reduce_mesh and int(self.vertex_target or 0) < 1_000:
        self.vertex_target = 1_000


class SculptRSettings(bpy.types.PropertyGroup):
    active_tab: EnumProperty(
        name="View",
        items=(
            ("GENERATE", "Generate", "Generate and enhance models"),
            ("MODELS", "Models", "Manage local model files"),
        ),
        default="GENERATE",
    )
    # The desired workflow: five independently checkboxed components, and the
    # only thing a toggle changes is this set. Nothing here downloads, deletes,
    # or rebuilds an environment -- the user presses Download, Update, or Clean
    # Up on the Models tab, and the engine re-derives the plan from these names
    # (see sculptr/workflow.py). Enabled, installed, verified and ready are four
    # different questions; this group answers only the first.
    workflow_background: BoolProperty(
        name="Background Removal",
        description="Cut the background out of the input images before generation",
        default=True,
    )
    workflow_shape_single: BoolProperty(
        name="Single-Image Geometry",
        description="Generate a mesh from one image (Hunyuan 2.1)",
        default=True,
    )
    workflow_shape_mv: BoolProperty(
        name="Four-View Geometry",
        description="Generate a mesh from four views (Hunyuan 2.0 multiview)",
        default=False,
    )
    workflow_texture_paint: BoolProperty(
        name="Texture Painting",
        description="Paint materials onto the generated mesh (Hunyuan PaintPBR)",
        default=False,
    )
    workflow_enhance_detail: BoolProperty(
        name="Enhance Detail",
        description="Refine the generated mesh (Hi3DGen)",
        default=False,
    )

    # The Mesh Generation stage's ONE global checkbox (T-074 P7). It is a derived
    # view over the two geometry identities, never a setting of its own: it reads
    # checked when either identity is in the plan, unchecking it takes both out,
    # and checking it puts the identity the generation mode already selects back
    # in -- so the stage control can exist without inventing a third truth that
    # `stage_selection` would then have to agree with. Dynamic means it is drawn
    # and clicked but never saved: a reload recomputes it from the two identities.
    def _mesh_stage_enabled_get(self) -> bool:
        return bool(self.workflow_shape_single or self.workflow_shape_mv)

    def _mesh_stage_enabled_set(self, value: bool) -> None:
        if not value:
            self.workflow_shape_single = False
            self.workflow_shape_mv = False
            return
        if self.workflow_shape_single or self.workflow_shape_mv:
            # Already on: the checkbox mirrors the plan, so checking it again
            # resolves nothing and changes nothing.
            return
        if str(getattr(self, "image_mode", "single")) == "four":
            self.workflow_shape_mv = True
        else:
            self.workflow_shape_single = True

    mesh_stage_enabled: BoolProperty(
        name="Mesh Generation",
        description=(
            "The whole mesh stage in one checkbox: checked when either geometry "
            "identity is in the plan, unchecking takes both out, checking puts the "
            "identity the generation mode selects back in"
        ),
        get=_mesh_stage_enabled_get,
        set=_mesh_stage_enabled_set,
    )
    # One property per view, declared and named in the canonical order the
    # engine consumes (`ui_helpers.IMAGE_VIEWS`): the suffix of each property is
    # the view the backend reads, so the panel, the picker and the payload
    # cannot mean different views.
    main_image: StringProperty(
        name="Front Image",
        description="The front view; the required input for single-image generation",
        subtype="FILE_PATH",
    )
    left_image: StringProperty(
        name="Left Image",
        description="The left view; an optional four-view input",
        subtype="FILE_PATH",
    )
    right_image: StringProperty(
        name="Right Image",
        description="The right view; an optional four-view input",
        subtype="FILE_PATH",
    )
    back_image: StringProperty(
        name="Back Image",
        description="The back view; an optional four-view input",
        subtype="FILE_PATH",
    )
    # The destination of a dropped file, stated before the drop: Blender 5.2
    # cannot tell which preview tile a drop happened over, so the view is the
    # user's selection and every row that mentions it reads these same words.
    last_image_slot: EnumProperty(
        name="Drop Destination",
        description=(
            "The view an image dropped onto the 3D viewport will fill; it replaces "
            "that view's file and stays selected until changed"
        ),
        # One vocabulary: the items ARE the canonical view identity in ui_helpers,
        # so a slot word cannot drift apart from the tiles, the pickers, or the
        # drop handler that reads this same property.
        items=tuple(
            (slot, word, f"A dropped image becomes the {word} view input")
            for slot, _view, word in IMAGE_VIEWS
        ),
        default="main",
    )
    # How large the sidebar draws a preview. `template_icon` scales Blender's
    # own 32-pixel preview of the file, so the number is 32 px per unit: 3 is 96
    # px, 4 is 128 px, 5 is 160 px. The control exists because the readable size
    # depends on the sidebar the user has open, and the tiles reserve the space
    # the icon needs at whatever size is chosen.
    preview_scale: IntProperty(
        name="Preview Size",
        description=(
            "Size of each view's thumbnail, in Blender preview units (32 px each): "
            "3 is 96 px, 4 is 128 px, 5 is 160 px; lower it when the sidebar is narrow"
        ),
        default=4,
        min=2,
        max=5,
    )
    image_arrangement: EnumProperty(
        name="Four-View Layout",
        description=(
            "How the four-view inputs are arranged: a 2x2 grid needs a wider "
            "sidebar, a stack fits any width"
        ),
        items=(
            ("grid", "2x2 Grid", "Two view tiles per row"),
            ("stack", "Stacked", "One view tile per row"),
        ),
        default="grid",
    )
    image_mode: EnumProperty(
        name="Geometry Input Mode",
        description=(
            "How many views this generation reads: Single Image sends the Front "
            "view alone, Four Views sends Front, Left, Back and Right. The tab "
            "greys a mode this store cannot run and says why, so the mode the "
            "panel draws and the route the engine takes are one decision"
        ),
        items=(
            ("single", "Single Image", "Generate from the Front view alone"),
            ("four", "Four Views", "Generate from the Front, Left, Back and Right views"),
        ),
        default="single",
    )
    quality: EnumProperty(
        name="Quality",
        items=(
            ("fast", "Fast", "Faster generation with fewer refinement steps"),
            ("high", "High", "Balanced quality and generation time"),
            ("ultra", "Ultra", "Maximum refinement and resource use"),
        ),
        default="high",
    )
    faces: IntProperty(
        # T-074 correction: a face count is NOT a vertex count -- the sampled
        # meshes carry no fixed vertex:face ratio, and the pinned backends
        # consume no face budget at all (both generations sample marching cubes
        # at a fixed octree resolution and export what they got). This value
        # stays only as the budget the job record has always carried; the live
        # topology control is `vertex_target` below, which the engine honours by
        # decimating the sampled mesh and reporting the counts it reached.
        name="Face Budget (recorded)",
        description=(
            "Legacy face-count budget recorded on the job for history. The pinned "
            "backends do not consume it and it promises no topology; mesh size is "
            "controlled by Target Vertices, which the engine decimates toward and "
            "then reports as the vertex and face counts actually reached"
        ),
        default=100_000,
        min=2_000,
        max=1_000_000,
        soft_min=10_000,
        soft_max=1_000_000,
        step=1_000,
    )
    vertex_target: IntProperty(
        # T-074: the requested minimum was 1,000 VERTICES, not 2,000 faces, and a
        # face target is not a vertex target. 0 leaves the mesh exactly as the
        # backend sampled it -- the high-quality behaviour every job had before
        # this control. Any positive value is the vertex count the engine
        # decimates the sampled mesh toward (pymeshlab quadric edge collapse);
        # exact topology is not always reachable, so the job reports the vertex
        # and face counts it actually reached instead of promising a number.
        name="Target Vertices",
        description=(
            "Vertex-count target for this generation. 0 keeps the mesh exactly as "
            "the backend sampled it. Any value from 1,000 upward decimates the "
            "sampled mesh toward that vertex count (within tolerance where exact "
            "topology is impossible) and the job then reports the vertex and face "
            "counts it actually reached"
        ),
        default=0,
        min=0,
        max=1_000_000,
        soft_min=1_000,
        soft_max=1_000_000,
        step=1_000,
    )
    reduce_mesh: BoolProperty(
        name="Reduce Mesh",
        default=False,
        description=(
            "Off keeps the mesh exactly as the backend sampled it. On decimates "
            "the sampled mesh toward the Target Vertices count below and the job "
            "reports the vertex and face counts it actually reached"
        ),
        update=_reduce_mesh_update,
    )
    use_texture: BoolProperty(name="Texture", default=True)
    texture_size: EnumProperty(
        name="Texture Size",
        items=(
            ("1024", "1K", "1024 pixel textures"),
            ("2048", "2K", "2048 pixel textures"),
            ("4096", "4K", "4096 pixel textures"),
        ),
        default="2048",
    )
    show_previous_sessions: BoolProperty(
        name="Previous Sessions",
        default=False,
        description=(
            "List the operations archived from earlier Blender sessions in the "
            "Tasks panel. Session-scoped by design: a fresh Blender starts with "
            "this off, so old failures never read as new ones"
        ),
    )
    seed: IntProperty(name="Seed", default=0, min=0, max=2_147_483_647)
    # No licensing intent lives in this scene group: an older build carried a
    # terms flag that every runner action read and that the Runner card drew as
    # an accept switch. It is gone with that row -- nothing reads it, so a scene
    # or .blend that saved the flag revives no control, and the deprecated
    # journal keys an older build wrote are dropped where a transfer record is
    # read (transfers.DEPRECATED_AUTHORITY_KEYS).
    # One hidden job id, same plumbing as the other job ids: the Runner card
    # reads the running provisioning job back from the snapshot, not a journal.
    runner_job_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    generation_job_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    enhance_job_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    utility_job_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    # The transport directory this generation wrote into, and what the import
    # side did with it. Neither survives a saved scene on purpose: an add-on
    # session that closed before importing leaves no trustworthy pointer behind,
    # so the recovery read walks the transport directories against the job
    # archive instead of reviving a stale path.
    transport_directory: StringProperty(name="Transport Directory", options={"HIDDEN", "SKIP_SAVE"})
    result_glb: StringProperty(name="Result", options={"HIDDEN", "SKIP_SAVE"})
    import_state: StringProperty(name="Import State", options={"HIDDEN", "SKIP_SAVE"})
    # The Blender side's own words for the last import: what it did, or why it
    # did not. The row that says `Import failed` has to name a cause the reader
    # can act on, and a scene property is the only place that fact can live
    # between the import and the draw, so the stage row shows this text.
    import_detail: StringProperty(name="Import Detail", options={"HIDDEN", "SKIP_SAVE"})


# The scene's own pointers to THIS document: which job this document queued, where
# its result waits, what the import did, and which files its inputs name. Opening
# another project clears these and nothing else -- an inference job belongs to the
# store, not to a window, and the generation settings a document starts with come
# from `persistence`, not from a scene that survived a Save.
SCENE_OWNED_PROPERTIES = (
    "generation_job_id",
    "enhance_job_id",
    "utility_job_id",
    "runner_job_id",
    "transport_directory",
    "result_glb",
    "import_state",
    "import_detail",
    "main_image",
    "left_image",
    "right_image",
    "back_image",
)


def get_preferences(context):
    return context.preferences.addons[__package__].preferences


def get_models_directory(context) -> Path:
    return Path(bpy.path.abspath(get_preferences(context).models_directory)).expanduser().resolve()


def register_properties():
    bpy.types.Scene.sculptr = PointerProperty(type=SculptRSettings)


def unregister_properties():
    if hasattr(bpy.types.Scene, "sculptr"):
        del bpy.types.Scene.sculptr


CLASSES = (SculptRPreferences, SculptRSettings)
