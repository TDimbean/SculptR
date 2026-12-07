"""No runner action waits on a statement: the gate is gone in every layer.

The live panel drew an accept switch and a blocked reason on the Runner card;
the same verdict was re-implemented independently in the shared views, the
command payload, the protocol type check, and the engine's provisioning. This
pins the removal in each layer, so no older path can re-arm a decision, and it
pins the migration the durable journals need: an older build wrote a place and an
acceptance into them, and those keys must never come back as a control.

Nothing here fetches bytes: provisioning after the removal goes straight to the
network, so the layers are typed rather than driven end to end.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sculptr import runtime_manifest
from sculptr.runtime import (
    eligible_profiles,
    estimate,
    journal_entries,
    license_notice,
    status,
)
from sculptr.runtime_manifest import LICENSES
from sculptr.transfers import (
    DEPRECATED_AUTHORITY_KEYS,
    SCHEMA,
    IntentJournal,
    TransferStateJournal,
    _authority,
    _write,
    intent_path,
    state_path,
    transfer_id,
)
from sculptr.engine.protocol import CommandError, _validate_runner

# The modules a live Blender session loads and draws from. `transfers.py` is
# absent on purpose: it owns the migration, so it is the one module allowed to
# name the legacy keys, and a separate test pins that it names only those.
LIVE_MODULES = (
    "ui.py",
    "properties.py",
    "operators.py",
    "bridge.py",
    "runtime.py",
    "runtime_manifest.py",
    "engine/runtime_setup.py",
    "engine/protocol.py",
    "engine/daemon.py",
)
# The identifiers and words the removed controls were built from. A name that
# survives in any of these modules means a control, or a decision, survived too.
FORBIDDEN_NAMES = (
    "runner_terms_acknowledged",
    "runner_territory",
    "territor",
    "license_gate",
    "acknowledgement_required",
    "nothing_eligible",
    "RuntimeGateError",
    "blocked_profiles",
    "Accept terms",
)


class LiveCodeNamesNothing(unittest.TestCase):
    def test_no_live_module_names_a_removed_control(self) -> None:
        package = Path(__file__).resolve().parents[1] / "sculptr"
        for name in LIVE_MODULES:
            source = (package / name).read_text(encoding="utf-8")
            for forbidden in FORBIDDEN_NAMES:
                self.assertNotIn(
                    forbidden,
                    source,
                    msg=f"{name} still names {forbidden}",
                )

    def test_the_ui_never_draws_a_switch_on_the_engine_or_component_cards(self) -> None:
        # A switch is drawn by `prop(..., toggle=True)`: the Engine card owns one
        # transaction and a component card owns one workflow entry, so no drawn
        # property on either is a statement to satisfy.
        source = (Path(__file__).resolve().parents[1] / "sculptr" / "ui.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source, filename="ui.py")
        cards = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            # CHANGED WITH T-074 P7: the panel's drawers are the Engine card, the
            # stage card and the component body it composes -- one definition each.
            and node.name in {"_draw_engine_card", "_draw_stage_card", "_draw_component_body"}
        ]
        self.assertEqual(
            len(cards),
            3,
            msg="the Engine card, the stage card and the component body must each be defined exactly once",
        )
        offenders = []
        for card in cards:
            for call in ast.walk(card):
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)):
                    continue
                if call.func.attr != "prop":
                    continue
                if any(keyword.arg == "toggle" for keyword in call.keywords):
                    offenders.append(call.lineno)
        self.assertEqual(offenders, [])


class SharedViewsTakeNoStatement(unittest.TestCase):
    def test_the_views_ask_nothing_of_the_user(self) -> None:
        # An older build passed an acceptance to each of these views. The arity
        # is the pin: a second argument is a statement, and none is needed.
        for view in (estimate, eligible_profiles, status):
            with self.assertRaises(TypeError):
                view("nt-x86_64", True)

    def test_no_view_reports_a_blocked_set(self) -> None:
        self.assertNotIn("blocked_profiles", estimate("nt-x86_64"))
        for info in eligible_profiles("nt-x86_64").values():
            self.assertNotIn("gate", info)
        with TemporaryDirectory() as root:
            # An empty models root has never provisioned anything: the view still
            # answers, and it answers without a reason about a policy.
            self.assertNotIn("blocked", status(root))

    def test_a_notice_names_itself_and_judges_nothing(self) -> None:
        for rule in LICENSES:
            notice = license_notice(rule)
            self.assertEqual(notice["license"], LICENSES[rule]["name"])
            for verdict in ("allowed", "reason", "message", "blocked"):
                self.assertNotIn(verdict, notice)


class CommandPayload(unittest.TestCase):
    def test_provisioning_states_only_the_workers_it_covers(self) -> None:
        _validate_runner(
            {
                "action": "runtime_install",
                "job_id": "j" * 32,
                "payload": {"profiles": ["hunyuan", "hi3d"]},
            },
            "runtime_install",
        )

    def test_an_older_payload_is_accepted_and_ignored(self) -> None:
        # The keys an older build sent (a place, an acceptance, who declared it)
        # are typed here and narrowed away by the bridge, so reviving an old
        # command cannot revive an older decision either.
        _validate_runner(
            {
                "action": "runtime_repair",
                "job_id": "j" * 32,
                "payload": {
                    "profiles": ["hunyuan"],
                    "acknowledged": True,
                    "territory": "united-states",
                    "declared_by": "user",
                },
            },
            "runtime_repair",
        )

    def test_a_missing_profile_list_is_still_refused(self) -> None:
        # Narrowing the payload must not narrow the transaction: provisioning
        # without a worker to provision is a malformed request, not a policy one.
        with self.assertRaises(CommandError):
            _validate_runner(
                {"action": "runtime_install", "job_id": "j" * 32, "payload": {}},
                "runtime_install",
            )


class DurableJournals(unittest.TestCase):
    def test_legacy_authority_keys_are_dropped_where_a_record_is_read(self) -> None:
        with TemporaryDirectory() as root:
            pinned = list(journal_entries("nt-x86_64", ("hunyuan",)))
            identifier = transfer_id("runner", pinned)
            legacy = {
                "schema": SCHEMA,
                "transfer_id": identifier,
                "model_id": "runner",
                "request": "requested",
                "pinned": pinned,
                "authorization": {
                    "territory": "united-states",
                    "acknowledged": True,
                    "declared_by": "user",
                    "license_authorized": True,
                },
            }
            _write(intent_path(root, identifier), legacy)
            _write(state_path(root, identifier), dict(legacy))
            record = IntentJournal(root).load(identifier)
            self.assertEqual(sorted(record["authorization"]), ["license_authorized"])
            state = TransferStateJournal(root).load(identifier)
            self.assertEqual(sorted(state["authorization"]), ["license_authorized"])

    def test_the_authority_helper_never_invents_a_key(self) -> None:
        self.assertEqual(
            _authority({"authorization": {"license_required": True}}),
            {"license_required": True},
        )
        self.assertEqual(_authority({}), {})

    def test_the_deprecated_keys_are_exactly_the_legacy_ones(self) -> None:
        # The model-level authorization keys the download engine still needs stay
        # out of the deprecated set, so pruning cannot silence them by accident.
        self.assertEqual(
            set(DEPRECATED_AUTHORITY_KEYS),
            {"territory", "region", "country", "acknowledged", "declared_by"},
        )


class ProvisioningIdentity(unittest.TestCase):
    def test_adapter_code_is_never_a_downloaded_artifact(self) -> None:
        provisioned = {
            entry["artifact_id"]
            for entry in journal_entries("nt-x86_64", ("hunyuan", "hi3d"))
        }
        self.assertTrue(all(name not in provisioned for name in runtime_manifest.ADAPTERS))
        self.assertTrue(
            any(
                entry["kind"] == "source_archive"
                for entry in journal_entries("nt-x86_64", ("hi3d",))
            )
        )


if __name__ == "__main__":
    unittest.main()
