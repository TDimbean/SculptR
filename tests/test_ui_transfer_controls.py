"""One card owns the transfer lifecycle: the component card, and nothing else.

The same download was offered twice -- Resume/Pause/Discard on the transfer row
under the Folder tab *and* Cancel/Pause/Resume on the model card under Models.
Two owners for one action means two states that can disagree, and the reader has
to hunt for the button that matches the card they are looking at. So the binding
shape is now stronger than "the other section only reports": there is no other
section. One card per workflow component, and every lifecycle press a transfer
has is drawn from the one component card that carries it -- and `resume_transfer`
left the panel entirely, so it can come back nowhere.

The scan is structural over `sculptr/ui.py`, because the rule is about where a
control is drawn, not about how it behaves. The two-step discard is pinned too:
deleting committed gigabytes still needs a second click, and a control that lost
that pair is a different, worse control.

`ui_helpers.transfer_resumable` fed only the Resume button that used to sit on
the transfer row, so its name must not survive either.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from sculptr.ui_helpers import ACTIVE_STATUSES

ROOT = Path(__file__).resolve().parents[1] / "sculptr"
UI_SOURCE = ROOT / "ui.py"
HELPERS_SOURCE = ROOT / "ui_helpers.py"

# Every action a transfer can be pressed through. The component card owns the
# ones it draws, and nothing else in the panel may press any of them.
LIFECYCLE_OPERATORS = (
    "sculptr.resume_transfer",
    "sculptr.pause_transfer",
    "sculptr.discard_transfer",
)

# The card must still be able to delete a transfer, and delete it in two steps.
CONFIRM_PAIR_TEXTS = ("Confirm Discard", "Keep", "Discard")
# A transfer whose bytes are already installed or already discarded has nothing
# left for Discard to remove.
DISCARD_EXCLUDED_STATES = ("installed", "discarded")


def _named_draw_units(tree):
    """Every function and method in the module, by simple name."""
    units = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            units.setdefault(node.name, []).append(node)
    return units


def _operator_targets(node):
    """The operator names an expression tree presses, via `.operator("...")`."""
    names = []
    for inner in ast.walk(node):
        if not (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)):
            continue
        if inner.func.attr != "operator" or not inner.args:
            continue
        first = inner.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            names.append(first.value)
    return names


def _string_constants(node):
    values = []
    for inner in ast.walk(node):
        if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
            values.append(inner.value)
    return values


class TransferControlTests(unittest.TestCase):
    def test_no_transfer_row_collection_survives(self):
        # The panel used to draw the same transfer twice: a read-only row card
        # under the Folder tab next to the model card that owns the actions. One
        # card per model is the rule now, so the row collection must be gone
        # entirely -- a second report of the same bytes is a second thing that
        # can disagree with the card, and the model card carries the status, the
        # progress, and the reason already.
        source = UI_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(UI_SOURCE))
        rows = _named_draw_units(tree).get("_draw_transfer_rows", [])
        self.assertEqual(rows, [], msg="the download rows are still drawn somewhere")
        self.assertNotIn(
            "Downloads (",
            source,
            msg="a second transfer collection came back under some other name",
        )
        # The lifecycle operators may only be pressed from the model card, which
        # the next test pins; nothing here duplicates them.
        card_units = [
            unit
            for units in _named_draw_units(tree).values()
            for unit in units
            if "sculptr.model_action" in _operator_targets(unit)
        ]
        self.assertEqual(len(card_units), 1, msg="more than one unit owns model actions")
        pressed = [
            name
            for units in _named_draw_units(tree).values()
            for unit in units
            if unit is not card_units[0]
            for name in _operator_targets(unit)
            if name in LIFECYCLE_OPERATORS
        ]
        self.assertEqual(
            pressed,
            [],
            msg=f"a helper outside the card presses {set(pressed)}",
        )

    def test_only_the_component_card_presses_the_lifecycle(self):
        source = UI_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(UI_SOURCE))
        units = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        card_units = [
            node for node in units if "sculptr.model_action" in _operator_targets(node)
        ]
        self.assertEqual(len(card_units), 1, msg="more than one unit owns model actions")
        card = card_units[0]
        pressed = _operator_targets(card)
        self.assertIn(
            "sculptr.cancel_job",
            pressed,
            msg="the component card lost its Cancel over a transfer in flight",
        )
        for name in ("sculptr.pause_transfer", "sculptr.discard_transfer"):
            self.assertIn(name, pressed, msg=f"{name} is no longer on the component card")
        for node in units:
            if node is card:
                continue
            strays = [name for name in _operator_targets(node) if name in LIFECYCLE_OPERATORS]
            self.assertEqual(
                strays,
                [],
                msg=f"{node.name} presses {strays} outside the component card",
            )
        # Resume belongs to the ONE card that owns a paused transfer: the string
        # may appear in `_draw_component_card` and nowhere else in the panel. The
        # runner's own transaction resumes through `runtime_action`, which names
        # no transfer id, so it is not a second owner of these bytes.
        # CHANGED WITH T-074 P7: the lifecycle presses live in the shared
        # component body the stage cards compose, and nowhere else.
        self.assertEqual(
            [node.name for node in units if "resume_transfer" in ast.dump(node)],
            ["_draw_component_body"],
            msg="a resume press came back to the panel outside the component body",
        )

    def test_the_card_still_deletes_in_two_steps(self):
        source = UI_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(UI_SOURCE))
        card = next(
            node
            for name, nodes in _named_draw_units(tree).items()
            for node in nodes
            if name == "_draw_component_body"
        )
        texts = _string_constants(card)
        for text in CONFIRM_PAIR_TEXTS:
            self.assertIn(text, texts, msg=f"the discard flow lost {text}")
        self.assertTrue(
            any(
                isinstance(inner, ast.Call)
                and isinstance(inner.func, ast.Name)
                and inner.func.id == "discard_armed"
                for inner in ast.walk(card)
            ),
            msg="the pending discard is no longer read back from the card",
        )
        # The states that must not arm Discard are one membership rule: the card
        # gates live work on `IN_PROGRESS_STATUSES` (work still moving) and a
        # stopped-but-unfinished transfer on the `paused` state; the settled states
        # are in neither, so Discard exists only while the transfer is unfinished.
        self.assertTrue(
            any(
                isinstance(inner, ast.Name) and inner.id == "IN_PROGRESS_STATUSES"
                for inner in ast.walk(card)
            ),
            msg="the card no longer gates its transfer controls on the live-state set",
        )
        self.assertTrue(
            any(
                isinstance(inner, ast.Constant) and inner.value == "paused"
                for inner in ast.walk(card)
            ),
            msg="a stopped transfer lost the state that keeps its controls",
        )
        for state in DISCARD_EXCLUDED_STATES:
            self.assertNotIn(
                state,
                ACTIVE_STATUSES,
                msg=f"Discard is offered for a {state} transfer again",
            )
        for state in ("paused", "downloading"):
            self.assertIn(
                state,
                ACTIVE_STATUSES,
                msg=f"an unfinished {state} transfer no longer arms Discard",
            )

    def test_the_folder_drawer_names_the_change_button_and_gates_it(self):
        """The control says what it changes, and its grey state is the real gate.

        "Change" by itself names no noun, so the reader guesses; the drawer's own
        gate is `has_active_jobs`, the same busy notion `BridgeClient.blocking_work`
        enforces when the operator runs (and reports the same list it names), so a
        live button is never one the engine would then refuse. The reason row is
        built by `folder_hint`, which states the blocker's own identity and state
        -- a fixed "Download running" sentence was a claim about a download nobody
        was running.
        """
        source = UI_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(UI_SOURCE))
        drawers = [
            node
            for name, nodes in _named_draw_units(tree).items()
            for node in nodes
            if name == "draw" and "sculptr.change_models_folder" in _operator_targets(node)
        ]
        self.assertEqual(
            len(drawers), 1, msg="the change button moved out of the Folder drawer"
        )
        drawer = drawers[0]
        texts = _string_constants(drawer)
        self.assertIn("Change Folder", texts, msg="the button lost its noun")
        self.assertTrue(
            any(
                isinstance(inner, ast.Call)
                and isinstance(inner.func, ast.Name)
                and inner.func.id == "folder_hint"
                for inner in ast.walk(drawer)
            ),
            msg="the drawer no longer says why the button is grey",
        )
        self.assertTrue(
            any(
                isinstance(inner, ast.Call)
                and isinstance(inner.func, ast.Name)
                and inner.func.id == "has_active_jobs"
                for inner in ast.walk(drawer)
            ),
            msg="the button is no longer gated on the busy snapshot",
        )
        self.assertTrue(
            any(
                isinstance(inner, ast.Assign)
                and any(
                    isinstance(target, ast.Attribute) and target.attr == "enabled"
                    for target in inner.targets
                )
                and isinstance(inner.value, ast.UnaryOp)
                and isinstance(inner.value.op, ast.Not)
                for inner in ast.walk(drawer)
            ),
            msg="nothing disables the change button while work is active",
        )

        for path in (UI_SOURCE, HELPERS_SOURCE):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("transfer_resumable", text, msg=f"{path} keeps a helper nothing calls")

    def test_the_drawn_icons_are_names_this_blender_accepts(self):
        """Every icon the panel hands Blender must exist in this build's enum.

        An unknown icon raises inside draw(), and a raise anywhere in a panel's
        draw aborts that panel: the Runner card asked for a glyph this build
        calls no name for, and the Models tab stopped drawing with nothing on
        screen to say why. The accepted names are ones this build drew without
        error; a name the panel invents is caught here instead of in the GUI.
        """
        used = set()
        for source in (UI_SOURCE, HELPERS_SOURCE, ROOT / "properties.py"):
            used |= _icon_slots(ast.parse(source.read_text(encoding="utf-8"), filename=str(source)))
        unexpected = sorted(used - ICON_NAMES_ACCEPTED)
        self.assertEqual(unexpected, [], msg=f"an icon this build cannot draw: {unexpected}")
        for path in (UI_SOURCE, HELPERS_SOURCE):
            self.assertNotIn(
                "WRENCH",
                path.read_text(encoding="utf-8"),
                msg=f"{path} still asks for the glyph this build rejected",
            )


# Icon names this build accepts, each one drawn without error in Blender 5.2.3
# (hash e13b728c6880). The list is not decorative: an icon outside the build's
# enum raises inside draw(), and one raise inside the Models tab aborted every
# card after it -- the Runner card asked for "WRENCH", this build names no such
# glyph, and the panel died mid-draw with no hint on screen. `QUIT` was added
# when the Stop Engine action landed; the whole accepted set is checked against
# this build's own RNA enum by tests/test_ui_icons_blender_enum.py, which asks
# Blender rather than trusting this list.
ICON_NAMES_ACCEPTED = frozenset(
    {
        "QUIT",
        "CHECKMARK",
        "ERROR",
        "INFO",
        "PLAY",
        "PAUSE",
        "CANCEL",
        "TRASH",
        "IMPORT",
        "FILE_FOLDER",
        "FILE_REFRESH",
        "FILE_TICK",
        "X",
        "IMAGE_DATA",
        "OUTLINER_OB_MESH",
        "TEXTURE",
        "MOD_REMESH",
        "LOOP_BACK",
        "DISCLOSURE_TRI_RIGHT",
        "RADIOBUT_OFF",
        "VIEWZOOM",
        "TIME",
        "TOOL_SETTINGS",
    }
)


def _icon_slots(tree):
    """Every string a module hands Blender as an icon: the icon= keyword, the
    third slot of a press tuple that names an operator, and the values of a
    module-level *_ICONS table."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "icon" and isinstance(keyword.value, ast.Constant):
                    found.add(str(keyword.value.value))
        if isinstance(node, ast.Tuple) and len(node.elts) >= 3:
            head, icon = node.elts[0], node.elts[2]
            if (
                isinstance(head, ast.Constant)
                and isinstance(head.value, str)
                and str(head.value).startswith("sculptr.")
                and isinstance(icon, ast.Constant)
                and isinstance(icon.value, str)
            ):
                found.add(str(icon.value))
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            named = any(
                isinstance(target, ast.Name) and target.id.endswith("ICONS")
                for target in node.targets
            )
            if named:
                for value in node.value.values:
                    if isinstance(value, ast.Constant):
                        found.add(str(value.value))
    return {name for name in found if name}


if __name__ == "__main__":
    unittest.main()
