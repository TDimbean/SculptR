# Todos

## Active

- [x] T-075 Generation Recovery, Session-Scoped Tasks and UI Usability (2026-12-06): P0 root cause (cleanup deleted the venv base build; exit 103) fixed + recovered + verified end-to-end in the child; P1 session-scoped Tasks; P2 per-artifact location rows; P3 one vertex-target field behind Reduce Mesh; P4 texture+resolution one row; P5 read-only review (no failed cleanup records; headline was archive). Suite 8 baseline failed / 753 passed; deployed identity verified; human GUI acceptance owed (`.handoff/manual-gui-checks-t075.md`). Log `log/2026-12-06-t075.md`.

- [~] T-074 P7/P8 completion + bug-handoff prep (sessions 2026-12-05 + 2026-12-06 resume; logs
      `log/2026-12-05-5ei3.md`, `log/2026-12-06-t074.md`). VERIFICATION CLOSED 2026-12-06: suite
      `Ran 742 tests` with ONLY the 8 recorded environmental failures (names+causes identical to the
      2026-12-04 baseline; 39 new regression tests green, nothing weakened); graphify 3882/10866/141;
      deploy synced with Blender closed (repo=30 copied=7 mismatch=0 extra=0); real-Blender 5.2.3
      headless probe on the INSTALLED copy 35/35 PASS (`unsloth-tmp/t074_gui_acceptance.py`/`.json`);
      GUI checklist `.handoff/manual-gui-checks-t074.md` written. REMAINING: human GUI acceptance
      only (checklist sections 1-3). T-075 must NOT start before the review gate.
      LANDED (uncommitted): workflow.STAGES four stages; mesh union checkbox (`mesh_stage_enabled`, dynamic);
      `sculptr.stage_variant` + `sculptr.stage_expand` operators; single-mode drop clamp; faces floor 2000 +
      "Target Faces" terminology; stage cards with selector + expandable dependency/file list + diagnostics;
      P8: L/R/B drop controls hidden in single mode, historical `Images prepared` row gated on filled inputs,
      tile fixed heights removed; Bug A fixed (spurious `operator.model_id` on `sculptr.location_action`).
      DONE 2026-12-06 (details in `log/2026-12-06-t074.md`): full-suite green modulo baseline; Bug A
      regression test (`tests/test_location_action_props.py`, 9); SECOND location-operator exception
      fixed — `execute` returned `{"WINDOW_UPDATE"}`, not a valid Blender 5.2 operator identifier, at
      two exits; both now FINISHED, AST + behaviour + real-Blender regression-pinned; 1,000-VERTEX
      target implemented accurately: `vertex_target` property (0 = as sampled), engine decimates the
      sampled mesh toward N via the ALREADY-PINNED pymeshlab (quadric edge collapse, +-10% tolerance,
      failure keeps the sampled mesh and says so), export sentence reports ACTUAL vertex+face counts,
      protocol floor 1,000 / ceiling 1,000,000, `faces` demoted to legacy recorded budget (no 2:1
      assumption, quality options untouched); P7/P8 focused tests (`tests/test_vertex_target.py` 18,
      `tests/test_ui_stage_cards.py` 12). Do NOT start T-075.
  - [x] Bug A — Models panel draw exception (`SCULPTR_OT_location_action` has no `model_id`): FIXED in
        ui.py; regression test landed (`tests/test_location_action_props.py`: AST discipline + real
        Blender RNA check that the property is absent).
  - [x] Bug C-of-the-day — `SCULPTR_OT_location_action.execute: incompatible return value:
        'WINDOW_UPDATE'`: FIXED (both exits now FINISHED; every operator exit in the package audited;
        regression-pinned in tests/test_location_action_props.py + probe check
        `execute_no_invalid_result_identifier`). Locate/Relocate stay functional and a repeated or
        errored-then-retried Locate registers a place exactly once (behaviour tests through the real
        locations state machine).
        ADDENDUM CLOSED 2026-12-06 session 2 (`log/2026-12-06-t074.md` "Addendum session 2"):
        contract completed against Blender 5.2's REAL enum -- five members
        (RUNNING_MODAL/CANCELLED/FINISHED/PASS_THROUGH/INTERFACE), read from the build's own
        validation; per-kind outcomes now answer FINISHED on completion / CANCELLED+WARNING on
        refusal (`_LOCATION_SUCCESS_MARKERS`; old code answered FINISHED for every dict); audit
        re-run (change_models_folder clean; probe scans every package exit literal against the real
        enum every run); requirement 5 answered (the errored call HAD registered the place -- the
        return check ran after the body; already-registered + verify-before-write prevent
        duplicate/overwrite, pinned twice); Locate/Relocate verified IN REAL BLENDER via bpy.ops
        dispatch (registration, repeat-no-duplicate, invalid-file/missing-target/unknown-action
        refusals, relocate happy+refused, verify, managed, unregister) -- probe 35 -> 49, all PASS
        on the installed copy; tests 9 -> 18 (real-enum set, tightened refusals, invoke() contract
        incl. picker RUNNING_MODAL + confirm arm + fall-through); suite 8 env-baseline + 743 passed;
        deploy synced; NOTE: scripted bpy.ops skips invoke() (docs: buttons use operator_context,
        file selector calls execute on confirm) -- picker OPENING stays human-owed in checklist 3.
  - [ ] Bug B — "Review cleanup fails 54 tasks": evidence captured 2026-12-06 (user-reported from the
        GUI session; paths `storage.py` plan_cleanup(582)/apply_cleanup(675), daemon `storage_cleanup`
        dispatch (2054); no live capture beyond the sentence exists). No destructive cleanup.
        Investigate inside T-075.
  - [ ] Bug C — "Background preparation exited with code 103" (daemon.py:3421): evidence captured
        2026-12-06 — the raise fires when the segmenter child exits WITHOUT writing
        `views-state.json` (job_directory contract; spawn ~daemon.py:3393); child returncode 103,
        no state file. Do not touch FeyNoBg/checkpoints/runner env. Investigate inside T-075.
- [ ] T-075 — Cleanup Review and Generation Failure Diagnostics (next focused task; NOT started).

- [ ] T-073 P5 integration closeout (session 2026-12-04; log `log/2026-12-04-t073.md`).
      DONE: Locate/Relocate via native file picker (operators+ui); async full digest verification
      (`verify_artifacts` engine job, byte/file progress in Tasks row, cancel between files);
      `_selected_root` fixed (loader root = shared PARENT of checkpoint dirs; root-level license
      docs never block; split/mixed refusals by name); runner env `.unpacked` repaired from local
      archive. Suite 702, 8 pre-existing environmental failures, 0 new.
      BLOCKED/REPORTED: full external-checkpoint generation E2E -- machine commit exhaustion
      (llama-server 16.4 GB) crashes the fp32 DiT build identically for managed AND external
      paths and for pure upstream code; NOT a SculptR defect. Re-run after freeing ~8 GB with the
      STANDALONE test: `unsloth-tmp\run_t073_e2e.bat` (or `python unsloth-tmp/t073_e2e_standalone.py all`);
      it gates on >=10 GB commit free, refuses otherwise, cleans up its registrations, and reports
      source paths / loader root / memory / final status / GLB validity to t073_e2e_report.json.
      OWED (human, visible window only): picker opens for Locate/Relocate; Verify Checksums row
      shows bytes in Tasks; cancel mid-verify stops truthfully. Do NOT start P7/P8.
  - [x] CLOSEOUT PART 2 (2026-12-05, user items 1-5) DONE -- see log `log/2026-12-04-t073.md`
        "Closeout part 2". Deploy: repo=30, installed sha256-identical (Blender closed).
        REAL BUG FIXED: location_action `path` prop used invalid subtype "path" -> Blender 5.2
        failed its registration; now FILE_PATH; proven by headless probe on the INSTALLED copy,
        28/28 PASS (t073_gui_acceptance.py/.json). Cancellation: already 2 MiB-block granular,
        no change needed. Regression: 8 failed/694 passed, same eight environmental names as
        baseline, 0 new. graphify updated (3749 nodes). Standalone E2E prepared + dry-run proved
        gate/cleanup (refused at 8.4 GB commit; llama-server untouched, 19.6 GB).

- [ ] T-072 SculptR modular model registry, per-job workflows, project isolation (session 2026-11-29-t072; log `log/2026-11-29-t072.md`).
      Gates: P0 project ownership (a generated asset never crosses projects) | P1 durable settings (global + last-used, versioned atomic, debounced, never a Blender save) |
      P2 per-job workflow-stage checkboxes | P3 automatic input inspection | P4 generic model registry by stage | P5 artifact management/external locations |
      P6 Models page redesign + task-queue dead-lock recovery (`1 queued · install lock names no live process (left by 13920)`) | P7 disabled-control explanations | P8 image layout/input-mode clarity.
      Do-nots binding: never rewrite the working inference implementations; no downloads, no model pin change, no destructive live-store cleanup, no commit/push; suite never weakened;
      no Blender scene-data API call from a background thread; stop for review after the architecture audit + Phase A.
      - [x] ARCHITECTURE AUDIT + PHASE A (safety + persistence) DONE -- see `log/2026-11-29-t072.md`. Confirmed cause of the cross-project import, the structures reused,
        and the new ownership/persistence modules are recorded there. REVIEW DECISIONS 1-7 APPLIED on top of Phase A (strict live-runtime automatic-import ownership,
        object marker `sculptr_job` for idempotency, engine journal as the single `import_state` authority, no project-ownership backfill, no second readiness evaluator,
        last-used settings only, external checkpoints shareable while runtime environments stay isolated). Suite `Ran 624 tests in 51.824s OK`; graph 3270/8317/134; deploy 29/29 identical, 0 blender processes.
      - [x] PHASE B REVIEW ADJUSTMENTS APPLIED (suite `Ran 639 tests in 51.802s OK`): normalized per-job workflow authoritative (no raw checkbox record),
          trio agreement (`workflow`+`geometry_component`+`model_id`) enforced at the engine boundary, both submit and engine gates retained,
          `provisioning` still accepts both geometry checkpoints, `StageCombinationRefused` → `_failure_code` `stages_impossible` / phase `stages`
          (existing structured-error mechanism, no parallel channel), and the legacy fallback changed: `stage_view` takes NO panel stage view,
          a record that cannot attribute a stage answers `Unknown` (new state, distinct from `Skipped`/`Unavailable`).
          graph 3318 nodes / 8451 edges / 123 communities; deploy `repo=29 copied=5 mismatch=0 extra=0`, 0 blender processes.
      - [x] P4 GENERIC MODEL REGISTRY BY WORKFLOW STAGE DONE: `readiness.stage_readiness(models_root, requirements)` is the ONLY readiness decision
          for a stage (installs/verified/environments/ready decided from handed requirements, never from a store read of its own);
          `workflow.component_requirements` states the ask from `COMPONENTS` + derived profiles; `workflow.component_state` delegates
          (`workflow.py` no longer imports `artifact_truth` at all); `workflow.stage_registry(models_root, platform)` is the generic
          stage-oriented surface (one row per stage in registry order, model identities keyed per row) that P6/snapshot/task queue will read.
          Provisioning + registry still hold BOTH geometry checkpoints side by side while one job refuses them.
          New `tests/test_stage_registry_readiness.py` (9): delegation proof, requirements carry no verdict, stage rows == card rows,
          missing artifacts never ready with an actionable blocker, capability gap out of `ready`, glob-only manifest stays undetermined.
          Suite `Ran 648 tests in 53.328s OK` (639 + 9, 0 failed, nothing weakened); graph 3344 nodes / 8512 edges / 127 communities;
          deploy `repo=29 copied=2 mismatch=0 extra=0`, 0 blender processes, installed tree byte-compiles 29/29.
      - [x] P6 SHARED SNAPSHOT READING + STAGE-REGISTRY INTEGRATION + INSTALL-LOCK IDENTITY DONE: `stage_readiness(models_root, requirements, truths=None)`,
          `component_state(..., truths=)`, `stage_registry(..., truths=)` (evaluates `model_artifacts` ONCE per reading and shares it), `aggregate(..., truths=)`.
          `bridge.workflow_view` now reads `stage_registry(root, key, truths=self._readiness()[0])` -- the superseded per-component `workflow_component_state` loop and
          the bridge's `WORKFLOW_COMPONENTS` import are gone; the store is walked once per snapshot; `bridge._install_lock` and the daemon's `_install_lock_holder`
          share ONE rule `process.lock_identity(pid, acquired_at)` (no parallel lock authority).
          Historical vs current separated: `stage_view` marks `Unknown` (+ secondary `detail_secondary` capability note) only for a job record that names no stages;
          `Skipped` still requires the record; an idle panel still answers `Unavailable` directly; `ui.py` draws `detail · detail_secondary`.
          Install-lock recovery: `process_creation_time` (Windows GetProcessTimes creation ticks, WOW64 epoch 1601-01-01 = 11,644,473,600 s from 1970, empirically confirmed;
          Linux /proc; future-time refusal) + `lock_identity`; `_runtime_lock` reclaims only when state != held (corpse OR recycled pid) and logs `holder_identity`;
          `_provisioning_running` refuses a recycled holder; Tasks head-line splits "no live process (left by 13920)" vs "left by an ended process (pid 13920 recycled)".
          New pins 20: `test_snapshot_readiness_agreement.py` (6: consumers agree for one set of truths / rows follow handed evidence / no second decision symbol survives
          in the registry / no cached residue across refreshes / scoped caller choice / geometry pair independently provisionable),
          `test_install_lock_identity.py` (8), `test_historical_and_capability_rows.py` (6).
          Fixture restated: `tests/test_task_queue_lifecycle.py` holder acquisition moved to the reading's own moment (a lock cannot predate its holder's beginning).
          Suite `Ran 669 tests in 53.070s OK` (648 + 20 + 1 idle-panel pin, 0 failed, nothing weakened); graph 3405 nodes / 8653 edges / 135 communities;
          deploy `repo=29 copied=7 mismatch=0 extra=0`, 0 blender processes, installed tree byte-compiles 29/29.
      - [ ] STOP FOR REVIEW after P6 -- then P5 (artifact management + externally located verified checkpoints shareable with tools like ComfyUI while
          SculptR's installed Python/PyTorch runtime environments stay isolated; do not assume separately installed Python packages can be shared),
          P7 (mutually-exclusive geometry selection semantics in the Generate panel, never mutating properties during drawing; disabled-control explanations),
          P8 (image layout/input-mode clarity), P3 (automatic input inspection), plus the Models card LAYOUT regrouping by stage (deferred here, not silently folded into P6).
      - [ ] P7 owes mutually-exclusive geometry selection semantics in the Generate panel (never mutate properties during drawing) + disabled-control explanations.
      - [ ] P3-P8 + acceptance E2E owed after the review; registry (`workflow.COMPONENTS`/`readiness`) stays the only readiness authority.

- [x] T-071 SculptR progress-style enum: Models tab read `Presentation: this Blender build does not accept the type 'Bar'.` (session 2026-11-29-t071; log `log/2026-11-29-t071.md`).
      Gates: audit every `UILayout.progress()` call + dynamic style | hand RNA identifiers | recovery stops reporting a resolved style error |
      proof against the real Blender 5.2 API (not mocked layouts) | regression coverage blocking invalid identifiers | suite green + deploy re-synced with Blender closed.
      Do-nots binding: no model provisioning/downloads/inference/task-scheduler changes; suite never weakened.
      - [x] ALL GATES DONE -- audit: 5 progress calls in `sculptr/ui.py` (only `_row_progress` carries `type=`; 556/1668/2115/2323 take Blender's default), one dynamic producer `_card_activity`;
        `ui_helpers` now owns `PROGRESS_BAR/PROGRESS_RING/PROGRESS_STYLES/PROGRESS_STYLE_DEFAULT/PROGRESS_STYLE_NAMES` + `progress_style`; `_card_activity` returns the identifiers;
        `_row_progress` checks the style BEFORE the enum call, keeps the slot with Blender's default, still recovers a real TypeError, and `_resolve_progress_style` retracts a resolved style sentence
        (an icon gap that never drew cleanly is never silenced); real 5.2 metadata from the installed build: enum `('BAR','RING')` default `'BAR'`, installed vocabulary matches, `progress_style('Bar') is None`,
        `_card_activity` source returns no display name, `register()` ok with `SCULPTR_PT_models` present;
        suite `Ran 601 tests in 51.982s OK` (590 + 11 new, 0 failed, nothing weakened); deploy 27/27 sha256-identical with 0 blender processes; `graphify update .` -> 3118 nodes / 8024 edges / 124 communities.
      - [ ] human GUI check owed: the Models tab must read no `Presentation: ... type ...` sentence over a live job (headless Blender exposes no UILayout instance, so no program can prove the drawn row).

- [x] T-070 SculptR restore trustworthy generation state, Blender import, cache operations (session 2026-11-29-t070; log `log/2026-11-29-t070.md`).
      Gates: P0 import chain to the real failing boundary (Blender 5.2 glTF importer on the MAIN thread) | P1 one job authority for the five stage rows + full lifecycle |
      P2 real-time progress reaches the UI through the bridge poll | P3 Models tab shows all five components | P4 Clear Cache measured/cancellable/never deletes a live job's workspace |
      P5 verification (known GLB first, then real generation E2E, failed import + Retry Import, suite green, deploy hashes).
      Do-nots binding: no inference/FeyNoBg/planner rewrite, no live destructive cleanup, no commit/push, no model pin change, no downloads, suite never weakened.
      - [x] P0 DONE -- real cause: `JobStateWriter` sealed the job on the segmenter's forwarded `completed` (`_forward_preprocess_state`), so the write carrying `output` was dropped;
        the job archived `completed` at `phase="preprocess"` with no `output`, the poll read `recovering`, `bpy.ops.import_scene.gltf` never ran. Fix: `JobStateWriter._job_status`
        maps a mid-job `completed` for an inference action to that action's progress status (only `finalize` closes the record). Import hardened for Blender 5.2.3 LTS facts
        (scene owns `objects` + `view_layers`, `select_set/select_get`, NO `scene.render.textures`): FINISHED required, mesh datablocks added, nonempty vertices, present in a view layer,
        selectable; `scene.render.textures.pack()` replaced by image-node dependency evidence (`_transport_images_still_needed`) that decides keep/clean of the job's transport folder.
      - [x] P1 DONE -- rows already read one job (`find_job(_SNAPSHOT, generation_job_id)`); they disagreed because the ENGINE record was stale/mid-stage. Lifecycle now persists
        `queued -> preprocessing -> inference -> postprocessing -> import_pending -> importing -> imported` + failure/cancellation, with stage start/update stamps, worker identity, counters, current activity, failure reason;
        a completed stage is never reset to Waiting; `Mesh Generation - Completed` only from a real inference success; overall `Completed` only with a successful import; geometry+import-failure reads
        `Geometry completed / Blender import failed / Recovery available` with the recorded cause; `Import Detail` (hidden SKIP_SAVE) carries the Blender-side cause.
      - [x] P2 DONE -- `_poll_runtime` (ui.py:196-219) is the one main-thread timer (0.2 s first, 0.5 s persistent) that carries the bridge read and the repaint; `_tag_view3d_redraw()` fires
        only on snapshot change or non-empty `blocking_work` (idle store paints nothing); `blocking_work` rows carry `files_done/files_total/message/phase/waiting_for_lock`, drawn as `N of M done` + elapsed words.
      - [x] P3 DONE (code) -- no filter can hide a Models card; the only mechanism that yields "tab drawn, zero cards" is a raise inside `draw`, and `_draw_task_queue` is its first statement.
        Unguarded RNA calls now routed through guards: `_row_label` (queue row, component operation row), `_row_progress` (the only `progress(type=)` keyword in ui.py, never GUI-verified, falls back to Blender's default and keeps the slot).
        Live-GUI proof owed: user's console traceback / hash compare of the installed copy.
      - [x] P4 DONE (measured) -- live read-only facts: `.sculptr/cache` = 4 files / 3,074 B (walk 0.000 s); uv cache is `.sculptr/runner/cache` = 57,166 files / 17.2 GB (0.413 s) and is NOT in Clear Cache's reach;
        `.sculptr/runner` = 137,480 files / 52.2 GB (0.995 s warm, 5.71 s cold) is what the accounting walk costs. Real defect: job workspaces live at `.sculptr/cache/jobs/<id>` INSIDE the cache, so the old blind `rmtree` could delete a running generation's views.
        `system.clear_cache(models_root, progress, cancelled, protected)` now enumerates with counts, reports `Clearing cache - N / M files` and `... - 18 seconds elapsed` through the daemon's own `progress` closure, spares live job workspaces (`_protected_cache_paths`),
        prunes only emptied directories bottom-up, honours cancellation between files, and returns files/bytes/removed/skipped/timings; the busy case says "Clear Cache did not start - another operation still holds the store" with `phase="waiting"` and is logged separately.
      - [x] P5 DONE (headless) -- known GLB imports through the add-on's own `_import_glb` (evidence in `unsloth-tmp/t070_p5_e2e.log`); failed import (truncated copy) + `Retry Import` on isolated fixtures, no live transport touched;
        real generation replaying the archived command; five stage rows printed from the bridge snapshot at every poll; deploy synced with Blender closed, 27/27 sha256 identical.
      - Suite: 579 -> 586 tests, `python -m unittest discover -s tests` OK (new `tests/test_clear_cache_reporting.py` 4 tests, `tests/test_auto_import_verification.py` rebuilt on real 5.2 shapes, `tests/test_engine_runtime_state_forwarding.py` pins the sealing defect).
- [ ] T-069 SculptR actual component checkboxes, live activity indicators, central task queue (session 2026-11-28-t069; log `log/2026-11-28-t069.md`).
      Gates: A real BoolProperty checkboxes | B activity indicators (no fabricated %, no background bpy loops) | C always-visible Tasks queue
      derived from the engine/bridge registry (no second scheduler) | D honest Cancel (job id, queued vs running, non-interruptible steps) |
      E lock-holder invariant (name process+job+moment, stale-lock recovery by holder not age) | F one snapshot everywhere | G simpler UI.
      Do-nots binding: no inference/download/model redesign, no destructive live cleanup, no model removal, no pinned-runtime change,
      no unnecessary downloads, no commit/push, suite green, tests never weakened.
      - [x] A DONE -- `CARD_PROPERTY` (ui.py) binds the five components to the `workflow_*` BoolProperties on `bpy.context.scene.sculptr`;
        the card header draws `UILayout.prop(settings, property, text=label)` (tooltip = the property's existing `description`, which already
        says a toggle changes only the plan), `header.label()` only as fallback. Live Blender 5.2 probe: five BOOL props, declared defaults,
        each write reads back -> real RNA checkboxes.
      - [x] B DONE -- `_card_activity`: queued = clock word + readiness Bar (no animation); running+counters = real Bar from the engine's
        own counters (`3 of 7 files`, bytes) + phase words; running without counters = `progress(type="Ring")` whose factor is
        `(time.monotonic() % 1.6)/1.6` computed in the DRAW path (pure arithmetic, no `bpy`), redraw requested ONLY while
        `blocking_work` is non-empty in the existing 0.5 s timer poll; completed/failed = CHECKMARK/ERROR icon + last reading.
        `status_label(status, progress=None, ...)` prints a percentage ONLY when a fraction was reported (the old `Checking (0%)` is gone).
      - [x] C+D+E+F DONE -- one authority: engine lock file (`pid epoch job_id action subject`) = lock identity, `BridgeClient._blocking_work(lock)`
        = live operations (enriched, `_queue_order` = running then queued by `created_at`, positions set there), `snapshot()` publishes
        `blocking_work` + `install_lock` read ONCE (same in `_empty_snapshot`); the Models tab's `Tasks` section (always first, above the cards,
        header counts + holder clause, 3 rows + collapsed History row, Cancel/Details per row) consumes that same snapshot; Cancel calls
        `bridge.cancel(job_id)` (signal file + pending drop + `cancel_requested` log); queued cancel in the engine removes the request
        without starting a worker and leaves terminal Cancelled; `cancel_effect` = deferred for `unpacking/installing/uninstalling`
        ("Cancel acts when this step ends"), unavailable for transfer records ("no Cancel: no worker owns it") and NO button drawn there;
        T-068's `OPERATION_SLOTS` section removed. Geometry law held: no new `box()`, History is a row, units/card <= 12.
      - [x] Verification DONE -- `compileall` silent; suite `Ran 579 tests in 52.927s OK` (559 preserved + 20 new, 0 failed, 0 skipped);
        restated pins marked `CHANGED WITH T-069` (five stub Recorders take Blender's real `progress(type=)` enum; card-keyed test Recorder
        takes `prop()`; lock-reclaim test now pins the lock-file identity; `test_integration_blender_pipeline.py` sampler race made deterministic);
        new `tests/test_ui_task_queue.py` (16) + `tests/test_task_queue_lifecycle.py` (4, real EngineDaemon + real pids + real lock file);
        live Blender probe `unsloth-tmp/t069_live_panel_probe.py`; deployed copy re-synced while Blender CLOSED, 27/27 sha256 identical
        (ui.py 4a888f017b4e, ui_helpers.py f3d699b53490, bridge.py 2e7638bceb4b, properties.py d35284c0e765, engine\daemon.py 71bb3dd9d7c7);
        `graphify update .` -> 3013 nodes / 7832 edges / 121 communities.
      - [ ] Human step owed: GUI click-through in Blender 5.2 -- Tasks rows during two installs on one lock (holder named with pid+job+moment),
        queued Cancel clicked (row gone, nothing touched), `Cancel acts when this step ends` mid-install, Ring spinner with no percentage,
        checkbox click re-plans only (installed/verified stay shown), Generate + Folder gates agree with the Tasks rows. STOP -- no commit/push,
        no downloads, no destructive cleanup.


- [x] T-068 SculptR "make the UI explain the actual system" (session 2026-11-28-x7d2; log `log/2026-11-28-x7d2.md`).
      Gates: P0 operator crash | P1 geometry-input selector | P2 five stage rows | P3 live-operation truth + queue view | P4 Four-View Check vs old session | P5 cleanup verbs/scope | P6 readiness summary.
      Do-nots binding: no inference rewrite (Hunyuan/FeyNoBg), no pinned runtime change, no downloads, no asset removal, no destructive live cleanup, no commit/push, suite green, tests never weakened.
      - [x] P0 DONE -- `ui.py:_draw_storage_cleanup` handed `UILayout.operator` custom kwargs (`decision=`, `tier=`), which Blender 5.2 RNA rejects (`TypeError: ... invalid keyword argument(s)`); bl_rna proves the accepted params are only `operator,text,text_ctxt,translate,icon,emboss,depress,icon_value,search_weight,properties`. Fix = create-then-assign (`preview = actions.operator(...); preview.decision = "preview"; preview.tier = "manual"`), audited all 34 `.operator(` sites: 454/455 were the only kw sites; `_row_operator` passes name/text/icon only.
      - [x] P1 DONE -- new `image_mode` EnumProperty (`single`/`four`, properties.py) + `SCULPTR_OT_select_image_mode`; Generate tab draws two mode buttons whose `enabled` reflects the component's checkbox AND its readiness, with `_geometry_mode_reason` naming exactly why a mode is grey; single mode = one Front preview+picker, four mode = four slots each owning Choose/Replace/Clear; Settings gate reads the mode, and a mode/file mismatch refuses instead of silently switching the inference payload; drag-and-drop row kept as secondary.
      - [x] P2 DONE -- `stages.py` five always-present rows (`clean/shape/enhance/paint/finalize`) each with title + configured backend (`Hunyuan 2.1 (one view|four views)`, `FeyNoBg`, `Hi3DGen`, `PaintPBR`, `Blender glTF importer`) + state + real counters only; `Unavailable` for the two components this build has no runtime for (distinct from `Skipped` = user disabled); `Waiting — waiting for the mesh` etc; whole-run Completed only after `import_state` completed.
      - [x] P3 DONE -- live trace (unsloth-tmp/t068_live_ops.txt): engine session 76e2aa21… pid 15192, real ops 17:19:26 + 17:19:31 `check_model hunyuan_mv`, 17:20:43 `storage_cleanup_preview tier=manual files=61911 bytes=17580702814`, engine_exit 17:21:08 `interrupted=[]`; all 7 runner transfer records `superseded=True`; 16 archive rows matched ACTIVE_STATUSES (`paused`) -> the phantom busy gate. New Models-tab Operations section from the bridge's own `blocking_work` (fixed 2 slots, exact counts `Operations — n active, m queued` / `Operations — none running`), per-op action/state/wait reason/queue position/counters/last-activity + Details/Cancel; Retry stays on the owning card (test_ui_transfer_controls pins one unit owning `sculptr.model_action`).
      - [x] P4 DONE -- root cause proven: `_models_from_jobs` dropped fresh `check_model` rows because their `transfer_id` is empty and the model had a current transfer id, so an older `paused`/interrupted row shadowed the new verdict. Fix: rows carrying a `superseded` transfer id are history; the transfer-overlay loop now skips `superseded is True` records too (the live runner had no current id at all, so seven archived transactions re-animated as `retrying`). Real sequential proof (unsloth-tmp/probe_two_checks.py + two_checks.json): job 5b2b7a24… feynobg `installed 4/4` and job d057fd6f… hunyuan_mv `not_downloaded · Verification failed · LICENSE`; live merged rows after: feynobg newest Check 20:13:48 4/4, hunyuan_mv newest Check 20:13:47, no runner row, `_blocking_work` = 0.
      - [x] P5 DONE -- one review destination: Folder tab buttons renamed `Review Cleanup` (preview) / `Clean Up Files` (apply, TRASH), both `sculptr.cleanup_storage` tier=manual, the same operator the Engine card's `Review Cleanup` press feeds; preview row states scope (rebuildable caches, duplicate copies, abandoned parts) + candidate file count + bytes + when measured (`_reclaimable_reading` now returns manual bytes, manual files, scanned_at). Automatic tier stays engine-owned (its own startup pass), so no second "Clear Cache" verb was invented; per-component `Remove` remains the uninstall verb, drawn only for disabled components. NO live cleanup executed.
      - [x] P6 DONE -- Models tab summary rows separate the five questions: `Store — <install truth>`, `Workflow — <mode> · N components enabled`, `Runtime — n of m worker environments healthy`, `Operations — …`, `Generation — Available` or the blocker named in its own words (`_generation_gate` uses the same facts the Generate button obeys).
      - [x] Verification DONE -- suite `Ran 559 tests in ~52s OK` (558 baseline + 1 net new after coherent restatements: `test_generation_stage_rows.py` paint row `Unavailable` vs `Skipped`, five-row/backend pins, `test_generate_tab_tiles_and_gate.py` `image_mode="four"` fixtures + `_other_work_notice` authority fallback); real Blender 5.2.3 (e13b728c6880) proof `unsloth-tmp/t068_blender_proof.py`: deployed package registers, `image_mode` default `single`, assignment works, `sculptr.select_image_mode` FINISHED; deployed copy re-synced (27/27 hash-identical).
      - [ ] Human step owed: GUI click-through in Blender 5.2 -- Models tab Operations/summary rows, Generate mode selector (grey Four Views with the reason), Progress five stage rows during a real run, `Review Cleanup` preview row wording, and a fresh Four-View Check after an older interrupted install. STOP -- no commit/push, no downloads, no destructive cleanup.

- [x] T-067 SculptR GUI operator crash, cleanup truth and layout repair (session 2026-11-28-7kqm; log `log/2026-11-28-7kqm.md`).
      Gates: P0 real traceback fix + execute()-level tests | P1 cleanup chain truth | P2 cleanup feedback states + fresh measure | P3 queue/blocker wording that names the operation | P4 image-tile layout. Do-nots binding: no second feature cycle, no destructive live cleanup, no eligibility-rule change to move the number, no commit/push, suite stays green, tests never weakened.
      - [x] P0 DONE -- root cause: `sculptr/operators.py` never imported `IMAGE_SLOTS` from `.ui_helpers` (only `IMAGE_VIEWS`), so `SCULPTR_OT_set_drop_view.execute` raised `NameError: name 'IMAGE_SLOTS' is not defined` at line 447/449 -- the crash the user hit on the fourth view button. Fix = one import line; no contradictory mapping invented. Same-class latent crash found by AST scan: `transfer_busy` missing from `ui.py`'s ui_helpers import (used by `_other_work_notice`). Package-wide AST scan of `sculptr/**/*.py` now reports zero undefined names. New `tests/test_image_slot_operators.py` (10) calls each operator's `execute()` directly (not registration/draw): four destination buttons land on their own view, picker/clear touch one tile, drop lands on the stated destination, replaced file named, missing file refused naming the reason, invented slot (`centre`) returns FINISHED at the canonical view without raising, one vocabulary (`ui_helpers.IMAGE_SLOTS` == `_slot_property` props == `properties.last_image_slot` items, which are now DERIVED from `IMAGE_VIEWS`).
      - [x] P1 DONE -- chain traced with evidence, not assumption: `Clean up now` drew `actions.operator("sculptr.cleanup_storage", ...)` with NO `decision` kw, so both buttons submitted `decision="preview"` (operator default). Live proof: every `storage_cleanup` row in the live store is `phase=preview`, `completed_bytes=0` (16 rows, newest 2026-11-26 09:33 UTC-ish epoch 1795846396, `total_bytes=17,580,708,478` / 61,919 files) and the engine log recorded `storage_cleanup_preview` and never `storage_cleanup_applied`. Nothing was ever removed -> the sampler measurement was never invalidated -> the Folder panel kept quoting the cached `cleanup.manual_bytes` (~16.4 GB). Fix: `decision="apply"` kw on the `Clean up now` button; plus daemon `invalidate_storage()` now runs for ANY apply pass (was only when `removed_files`), so a zero-removal apply still re-measures. Eligibility rules untouched. New `tests/test_cleanup_apply_accounting.py` (6) drives the real `EngineDaemon._storage_cleanup` over a temp store: preview names bytes and touches nothing; unconfirmed apply refuses with `manual_cleanup_unconfirmed`; confirmed apply removes exactly the quoted bytes (`completed_bytes == plan.reclaimable_bytes`), keeps installed artifacts; second apply = 0 bytes and the row says `removed 0 file(s)`; vanished candidate = `storage_cleanup_race_lost`, no false `applied` claim; two apply passes -> exactly 2 `invalidate_storage()` calls and a re-plan says 0 bytes / 0 files.
      - [x] P2 DONE -- `_cleanup_report()` now states the seven states from the job rows' numbers: queued / `Cleaning: the engine is removing files now` / `Cleanup completed · X GB reclaimed` / `Partial · X reclaimed · Y left` / `Nothing removed · <one of three plain reasons>` / failed row carries ` · failed` / `Last cleanup: preview, <date>` (a preview is never presented as current). `_reclaimable_bytes()` returns `(bytes, scanned_at)` and the row prints `, measured <YYYY-MM-DD HH:MM>`, so a cached figure is identified, not passed off as fresh.
      - [x] P3 DONE -- `ui_helpers.OPERATION_WORDS` + `operation_words()` are now ONE identity for the gate, the Folder warning and the component card's queue sentence (catalog display names, e.g. `Model check FeyNoBg Background Removal behind Storage clean-up: queued`, `Transfer Hunyuan More Views`, verb `Checking` for a running check); card no longer said `waiting for Running` -- it names the operation. Suffix split `FOLDER_GATE_SUFFIX` ("pause, resume or discard it") used ONLY when a transfer (which owns controls) blocks, else `FOLDER_GATE_WAIT_SUFFIX` ("wait for it to finish") -- the old sentence recommended controls that do not exist for a cleanup/check. `blocking_label` fits WHOLE labels to the row budget and counts the rest (`(+n more)`), never an ellipsis inside an operation name; restated pins in `test_busy_gate_reason_words.py` (incl. new `test_a_queued_operation_names_the_operation_it_waits_for`) and `test_operation_card_words.py`, all marked CHANGED WITH THE T-067 GATE-WORD REPAIR.
      - [x] P4 DONE -- tiles own their view name (`header label(word, IMAGE_DATA)`), large `template_icon(scale=2..5)`, one concise state row (`Empty`/`Original`/`Prepared`/`Invalid · reason` alone -- no duplicated view name, no `No image yet` filler), Choose/Replace + Clear inside the same box, `ui_units_y` reserves the icon height (no fixed-height hack), 2x2 grid or stacked per `image_arrangement`; the two drag-and-drop paragraphs moved into `SCULPTR_OT_set_drop_view.bl_description` (tooltip) and the mode label no longer repeats the four view names; `Selected destination:` row kept. Pins restated in `test_input_preview_cache.py` + `test_generate_tab_tiles_and_gate.py` (tooltip assertions read the operator's own `bl_description`).
      - [x] Verification DONE -- suite `Ran 558 tests in ~52.5s OK` (542 preserved + 16 new, 0 failures, nothing skipped); 10 stale pins restated honestly with CHANGED-WITH-T-067 comments. Real Blender 5.2.3 (hash e13b728c6880) probe `unsloth-tmp/t067_blender_probe.py` on the INSTALLED copy: four `set_drop_view` execute -> FINISHED with the right slot word, `choose_image left` FINISHED writes only `left_image`, `clear_image back` FINISHED leaves the others, invented slot refused by the RNA enum; `cleanup_storage` in a batch probe raises `bpy_prop_collection key "sculptr" not found` because the extension is imported but not *enabled* there (preferences artifact of the probe, not the product path -- live GUI rows prove the submit works). Installed extension re-synced with Blender CLOSED: 28/28 files hash-identical to repo (5 drifted before: `operators.py`, `properties.py`, `ui.py`, `ui_helpers.py`, `engine/daemon.py`).
      - [ ] Human step owed: GUI click-through in real Blender 5.2 -- four view buttons, Clean up now vs Preview (watch `Cleanup queued` -> `Cleaning` -> `Cleanup completed · X GB reclaimed` and the `, measured <date time>` line), the grey Generate gate reason row, and the narrow/wide image panel. STOP -- no commit/push, no downloads, no destructive cleanup.

- [x] T-066 SculptR real GUI acceptance repair (session 2026-11-26-k3wq; log `log/2026-11-26-k3wq.md`).
      Gates: A diagnose layout calls (overlap/tiny thumbs/mystery rectangle) | B repair image tiles + drop behavior |
      C reproduce + repair model operation queue lifecycle | D polish card states/labels/tooltips | E run suite + manual checklist.
      Do-nots binding: no inference rewrite, no downloads, no deletion of installed assets, no destructive cleanup,
      no pinned runtime version change, no commit/push, existing 533-test suite stays green, do NOT weaken tests.
      - [x] A DONE -- mystery rectangle PROVEN = `SCULPTR_PT_root.draw` always drew `layout.box()` labelled `_runtime_message() or " "`; fixed to a box only with a sentence; icon enum only on the alert branch. Tiny thumbs PROVEN = thumbnail carried in `label(icon_value=)` (5.2 draws ~16 px glyph); overlap PROVEN = fixed `ui_units_y` shared label + picker row outside tiles. 5.2 constraints recorded: no `bpy.ui_layers`/`bpy.ui_extensions` (no rect introspection), preview pool `load` = 32x32 only, size enums refused, no `bpy.actions` drop coords, `ctypes.windll.winpapi` unusable (dock cannot be forced open from code).
      - [x] B DONE -- per-slot `_input_tile` boxes (header `IMAGE_DATA` + `template_icon(scale=2..5)` + `View · State` + Choose/Replace + slot-owned Clear), 2x2 grid or stacked (`preview_scale`, `image_arrangement` props), canonical identity order front,left,right,back everywhere, `Selected destination: <view>` + per-view buttons (per-tile drop targeting impossible -> explicit destination), help rows naming Blender's limit.
      - [x] C DONE -- probe re-run (`two_checks.json`): job A `dffaed35…` queued -> checking/verifying `2/4` files -> installed `4/4` w/ `updated_at`; job B `e60de691…` queued -> `Verification failed · LICENSE`; distinct ids, no interruption (per-model claim), interference was UI ownership loss. Bridge `_blocking_work` now carries `queue_position`+`waiting_for`; `_models_from_jobs` rows carry `files_done`/`files_total`/`views_prepared`/`action`/`updated_at`; daemon `COUNTER_KEYS`+`COUNTER_TEXT_KEYS`; hub/segmenter emit real file/view counters; `_component_operation`/`_queue_position_and_waiter` render Queued/Checking/Verified/Failed + `n / m files verified` + `last checked HH:MM` + Retry/Details.
      - [x] D DONE -- operation row + Retry/Details + Check disabled while queued/running; 26/26 operators carry `bl_description` (FileHandler intentionally none).
      - [x] E DONE -- suite `Ran 542 tests in 51.979s OK` (533 preserved + `tests/test_operation_card_words.py` 9); 10 stale pins restated with `CHANGED WITH THE LAYOUT REPAIR (T-066)` + 2 real protocol fixes; extension re-synced (28 files, 0 mismatches). Manual checklist: `.handoff/manual_gui_checklist.md`.
      - [ ] Human step owed: visual pass in real Blender 5.2 per that checklist (the only thing no tool on this machine could do -- the sidebar dock never opens under synthesized pointer, shots identical to pre-repair).

- [>] T-065 SculptR modular workflow manager + Blender-native generation UX (session 2026-11-26-9fxr; log `log/2026-11-26-9fxr.md`).
      Gates: A audit capability vs manifests | B declarative registry + planner + Models cards | C 4 stage rows + Generate/Cancel | D preview tiles + honest drop | E main-thread auto-import + transport lifetime | F busy gate + VRAM honesty + tests.
      Do-nots binding: no inference rewrite, no redownload of verified assets, no destructive cleanup, no Blender APIs off the main thread, no commit/push, existing 449-test suite preserved (only 2 exact-sequence progress assertions restated for the added `sampling` report).
      - [x] A DONE -- capability table + locked decisions in the log (`texture_paint`/`enhance_detail` = NOT implemented, refused by name; PaintPBR reference 21 GB vs 16 GB card).
      - [x] B-part1 DONE -- `sculptr/workflow.py` registry + planner (dedupe proven: single+multiview = one env, 7 artifacts, 2,810,739,262 B), `sculptr/stages.py` rows, engine counter plumbing (`images_completed`/`images_total`/`images_removed`/`images_preserved`/`stage_started_at` through `COUNTER_KEYS`), actions `component_remove` + `transport_finalize` typed in `protocol.py` and implemented in `daemon.py`, bridge mirrors both, `storage.propose` extracted-staging claim now verified against a named archive. Suite `Ran 449 tests in 51.424s OK`.
      - [x] B-part2 DONE -- `bridge.workflow_view(enabled)` + `snapshot(workflow=)` (`states`/`aggregate`, `platform`), unconfigured-root guard (`states {}`, `aggregate None` -- fixed 21 ERRORs from `artifact_truth(None)`); Models tab = 5 component cards + ONE `Runtime/Engine` card (`Download Missing`, `Review Cleanup`); `_draw_runner_card`/`ui._runner_view` deleted; `_poll_runtime` passes the scene's checkboxes; `hardware_words` VRAM honesty row (§9); icons restricted to the audited set (`RADIOBUT_OFF`, `IMAGE_DATA`).
      - [x] C DONE (code) -- `SCULPTR_PT_progress` draws the 4 always-present rows from `stages.stage_view`; `Generate Model`<->`Cancel` share one slot; `_other_work_notice` + extended `blocking_label` = the precise grey-button reason (§8). Real-subprocess cancel test still owed in F.
      - [x] D DONE (code) -- labelled/sized tiles: Blender 5.2 probed headless (no `bpy.utils.previews`, no `UILayout.image`/`image_from_index`, no `bpy.path.get_thumbnail`) so NO pixels faked; single large square + `Front | Left | Back | Right`; slot words `Empty`/`Original`/`Ready`/`Invalid · reason`; tile line `Removing Background · n of m images` / `Prepared · ...`; pickers UNDER tiles; drop wording says a drop fills the next empty slot and is NOT per-tile.
      - [x] E DONE (code) -- `bpy.app.timers` `_auto_import` in `sculptr/__init__.py` -> `operators._auto_import_poll`: `_import_glb` verifies mesh datablocks + packs textures, `_finalize_transport` submits `transport_finalize` (`job_id`+`directory`+`decision`), daemon proves ownership from the job archive's `output`; `.sculptr/transport/<uuid>` per job (`.sculptr/outputs` still readable); new operators `retry_import`, `save_glb`; recovery walks the archive when no scene pointer survived.
      - [x] F DONE -- new test files (19+5+7+9+5+7 = 51 cases, all green): `test_worker_cancellation.py` (real subprocess through `_run_inference_worker` with `inference_runner_override` stub child; cancel at 0.6 s -> `CancelledError`, child's `finished` marker never written, wait < 4 s, default seam = production `inference_runner.py`/`segmenter_runner.py`); `test_generation_stage_rows.py` (4 always-present rows, stale preprocessing message never rides the mesh row, fraction only from worker counters, `sampling` = indeterminate + `elapsed Ns` from `stage_started_at`, worker-exit-0 != done, import completed/failed words, disabled BG = skipped, paint row says "no PaintPBR runtime"); `test_transport_and_removal_safety.py` (enabled-component protocol refusal, plan decides which pinned paths survive incl. shared attribution files, install marker follows the paths it attests, unenumerable pins remove nothing, transport clean only when the job archive's `output` owns the dir, failed job keeps its dir, foreign dir stays); `test_workflow_card_words.py` (aggregate headline + singular/plural verb fix, `Workflow invalid` carries the rule, Unchecked != Missing, unimplemented never `Ready`, glob-only = "cannot verify offline (manifest stated as a glob)", 21 GB reference vs 16 GB card = untested/unsupported, no total readable says so, unconfigured store reports platform + empty states); `test_storage_staging_truth.py` (staging claim only with the named archive on disk); `test_busy_gate_reason_words.py` (Generation/Component removal/Transport clean-up words + job's own message, blocker count survives the row limit). Suite `Ran 500 tests in 52.094s OK` (449 preserved + 4 sequence restatements + 47 new). Remaining human step: GUI click-through in real Blender 5.2 (no headless popup redraw).
      - [x] F-extra DONE -- `test_install_plan_union.py` (8): planner = union over the registry (mv artifact paths subset of single-view, 1 shared environment, same 2,810,739,262 B; uv binary names both consumers; paths(A+B)=paths(A)|paths(B) for 3 pairs); plan signature = (enabled, platform) only, so a checkbox change cannot start a download or measure the store; pair bytes 5,732,429,310 B < 5,787,564,859 B of halves (shared toolchain counted once); texture_paint adds 0 runtime/0 envs and lands in cannot_run never can_install; enhance_detail plans dinov2 bytes yet cannot_run; plan_is_valid rules (empty, geometry mode). Suite `Ran 508 tests in 51.276s OK`; graphify 2697 nodes / 7118 edges / 100 communities.
      - [>] F-extra-2 OWED/DONE split -- DONE: `test_generate_tab_tiles_and_gate.py` (8) pins §4 tiles/slot states/counters/drop wording + §6 Generate<->Cancel one slot + §8 grey-button blame; fixed a real §4 inconsistency (four-view tile drew `Front | Left | Right | Back`, engine reads front,left,back,right -> tile now `Front | Left | Back | Right`; drop label keeps `Front, Left, Right, Back` = `IMAGE_SLOTS` fill order). NOW PINNED by `test_result_keeping_and_recovery.py` (7): download_missing queueing, retry_import, save_glb, `_auto_import_poll` recovery + import + no-repeat. ALSO PINNED by `test_generate_payload_wiring.py` (5): payload carries checked component NAMES only, views select `shape_mv`/`hunyuan_mv` vs `shape_single`/`hunyuan`, BG-off travels as `auto_remove_background is False`, invalid input refused naming the slot, job pointers + `.sculptr/transport` (never `.sculptr/outputs`) recorded in the queuing frame. Suite `Ran 528 tests in 52.102s OK`; graphify 2768 / 7257 / 110. REAL BUG FIXED: `_auto_import_poll` read `jobs` before assignment on the job-pointer path (UnboundLocalError -> auto-import never ran); snapshot read hoisted above the branch. Suite `Ran 523 tests in 52.178s OK`; graphify 2748 nodes / 7225 edges / 102 communities. Suite `Ran 516 tests in 52.326s OK`; graphify 2724 nodes / 7170 edges / 98 communities.

- [x] T-064 SculptR multiview inference + storage reconciliation (session 2026-11-26-7fqd; log `log/2026-11-26-7fqd.md`).
      Gates: P1 fix multiview inference at the real contract (production path, installed adapter, real GLB) | P2 reconcile storage accounting + transfer identity | P3 verify every proposed deletion read-only. Do-nots: no cleanup execution, no unrelated refactor, no commit/push, single-view/FeyNoBg/readiness behaviour unchanged, GLB must hold inspectable mesh.
      - [x] P1 DONE -- reproduced with the PRODUCTION worker (interpreter from `runner/state.json` cu124/torch-2.5.1, daemon env allowlist, cwd job dir, 4 real PNG views 640x480/512x512/480x640/512x384): `returncode 1`, `Backend failed: 'Image' object has no attribute 'items'`, `error_code=backend_failed` (`t064_repro.log`, 95.7 s) -- same signature as jobs 3df5fc1e / e2c533f1. Cause read at the adapter's pinned revision f8db6309 (no signature guessing): `hunyuan3d-dit-v2-mv/config.yaml` names `MVImageProcessorV2`, whose `__call__(image_dict)` iterates `image_dict.items()` with `view2idx={front:0,left:1,back:2,right:3}`; `prepare_image` wraps a non-list as `[image]`, so the backend's `list[PIL]` hit `.items()`. Fix is the data contract in `engine/sculptr_hunyuan_backend.py`: `image_contract` per identity (`CONTRACT_SINGLE_IMAGE`/`CONTRACT_VIEW_MAPPING`) + `_prepare_images` -> `{tag: PIL}` for multiview (tags and original pixel sizes preserved, no resize/crop/mirror; missing view refused by name; RGBA-without-alpha refused) and image-or-list for single-view; `run_action` passes `image=images`. Real inference proof: `returncode 0` 334.2 s, `t064-mv-verify.glb` 8,994,136 B = 1 mesh / 249,815 vertices / 499,628 triangles / index max 249,814 / POSITION spans [1.7329,1.9533,1.9873] / BIN 8,993,316 B. New `tests/test_hunyuan_image_contract.py` 6 cases; `tests/test_background_removal.py` assertions adapted honestly (shape-specific, not weaker). Suite `Ran 449 tests in 51.074s OK` (443 + 6), nothing skipped or weakened.
      - [x] P2 DONE -- one timestamp + one rule set: engine scan == independent `os.stat` inode walk (naive 71,833,968,108 B / 137,771 paths; deduped and `sculptr_bytes` 71,719,962,847 B; shared 114,005,261 B over 281 paths, 276 groups / 557 paths / 137,490 distinct inodes; only 2 same-name-same-size collisions across categories). The 77,035,424,768 B engine reading (2026-11-25T19:17:49) is an OLDER SNAPSHOT, not a double count: 114 MB duplication cannot hide 5.32 GB. Churn measured: 36,791 files / 12,351,264,144 B created after that scan (uv `archive-v0` rebuilt 20:03-20:16 for the segment cu126/torch-2.8.0 provisioning = 20,935 files / 9,821,271,848 B; `wheels/hi3d` staged wheels 2,509,165,682 B at 21:1x; job outputs) and 17,666,726,065 B of older paths gone since; every `storage_cleanup_startup` says `considered=0 removed=0 reclaimed=0` and the only engine removals are `job_workspace_cleaned removed=4/4/1` -> uv pruned its own cache entries. `runner.partial` CORRECTED location = `models\.sculptr\runner\runner.partial` (9 `.staged` files, 5,319,904,944 B, ages 0.63-5.23 d); all 9 sit at CURRENT pin paths with the pinned length and their final installed -> leftovers of completed installs, not resumable work. All 7 runner transfer records superseded vs the current 14-path / 8,440,780,243 B manifest (`adapters/hi3dgen` 20,802,027 vs 41,828,375 B, totals 5,263,473,541 vs 8,440,780,243); `t-21256f87...` retrying / `t-bbcf089e...` paused -> superseded, and no live process (`Get-Process`, `tasklist` empty, engine not running) owns the bytes: held-unknown, never active-and-resumable. `hi3d.partial\trellis-normal-v0-1` 181,905,881 B / 5 files (10.82 d, nlink 1): belongs to a superseded trellis/yoso manifest -- `installs/hi3d.json` attests 25 paths but only the 4 dinov2 pins exist (21 absent, 5,277,700,667 B attested), current pins = 4 dinov2 paths installed; engine reason "pinned original still on disk" is false there; no pinned archive to rebuild from -> held as unknown.
      - [x] P3 DONE (read-only) -- `t064_cleanup_proof.py` verified both claims per proposed path. 14/14 pinned runner artifacts present with pinned length AND sha256 (8,440,780,243 B) so reconstruction rests on proven bytes. uv archive-v0 10,221,830,466 B / 34,090 files: 34,090/34,090 proven no dependency (single inode owner, no inode shared with any path under `runner\envs`). Extracted `.unpacked` trees 639,333,993 B / 5,026 proposed: 5,021/5,026 proven (each traced to its pinned sibling, e.g. `uv\uv-x86_64-pc-windows-msvc.zip.unpacked\uv.exe <- ...zip` 15,567,875 B digest-verified). HELD: the 5 hi3d staging files / 181,905,881 B. Verified-safe proposal 10,679,258,578 B / 39,111 files (store 71,719,962,847 -> 61,040,704,269 B counted-once); automatic tier 0 B; nothing executed.
      - [ ] Human steps only: GUI click-through (Blender 5.2 cannot redraw a popup headlessly) + authorization if the verified proposal should ever run. STOP -- no downloads, no deletions, no commit/push, no unrelated refactor.
- [x] T-063 SculptR model readiness + storage reconciliation (session 2026-11-26-7fqd; log `log/2026-11-26-7fqd.md`).
      Gates: P1 trace the false install requirement | P2 one authoritative readiness | P3 read-only storage audit + proposal | P4 smallest fix + regression tests. No downloads, no deletions, no commit/push.
      - [x] P1 DONE -- false predicate found with evidence, before any code change: `ui._model_installed` read `find_model_state(_SNAPSHOT)["status"]`, whose model rows come from `bridge._models_from_jobs` (bridge.py:1550); `_TRANSFER_MODEL_STATUS` (bridge.py:145) has no `installed` key and `generate`/`enhance` jobs carry an EMPTY `transfer_id`, so a non-lifecycle job re-decided a MODEL row (`running`/`completed`/`failed`) -> "Install Hunyuan (More Views)" while artifacts verified. Pinned manifests, live paths, attested sizes/hashes, journal states + transfer identities, runner health (3 profiles healthy) all recorded in the log. Readiness evaluated before preprocessing; daemon never verified artifacts.
      - [x] P2 DONE -- new `sculptr/readiness.py` is the single authority (files present / verified install / healthy runner / generation readiness / history-only). Stages: verified, missing_artifact, unattested_artifact, corrupted_artifact, superseded_manifest, unknown_manifest, runner_unhealthy, runner_environment_missing. Shared store-root documents never block (lengths differ per identity on disk); glob-only manifests (texture) answer None. Consumed by bridge snapshot (`model_truth` + `generation_readiness` in `snapshot()` and `_empty_snapshot()`), `ui._generation_prerequisite` (names the exact component), daemon `_inference` gate BEFORE preprocessing (`model_artifacts_missing` code), and `_segment_checkpoint_present` reuses the same truth -- no second calculation.
      - [x] P4 DONE -- `tests/test_generation_readiness.py` 21 cases (bytes-not-directories, restart keeps readiness, preprocessing invisible to truth, history cannot invalidate a verified asset, missing checkpoint still blocks naming the path, runner problem reported as runner, model_id + pinned paths survive `_run_job`, blocked prerequisite rendered as one Blender row by `ui_helpers.readiness_line`). Full suite `Ran 443 tests in 49.922s OK` (422 + 21). Two honest repairs found on the way: `daemon.py:2478/2491` passed `kind=` to `DiagnosticsLog.event(kind, *, level, **fields)` -> TypeError on every segment auto-provision (renamed log field to `what=`); `tests/test_background_removal.py` replaced module-level `daemon.runner_read_state`/`environment_interpreter` without restoring them (now saved + restored in `finally`).
      - [x] P3 DONE (read-only) -- whole store measured: 137,771 files, logical 71,833,968,108 B, counted-once 71,719,962,847 B, 276 hardlink groups / 557 paths = 114,005,261 B (the engine's own startup figure 77,035,424,768 B double-counts uv's hardlink cache). Per-directory logical vs physical (4096 clusters), ownership + currently-required for every directory; all 3 runner envs referenced by `runner/state.json` (no obsolete runtime); `runner.partial` 5,319,904,944 B active/resumable. VAE 2.0 vs 2.1: v2-1 pinned only by `hunyuan` (single-view 2.1, adapter hunyuan3d-2.1), v2-0 pinned only by `hunyuan_mv` (multiview, adapter hunyuan3d-2) -- both required, neither redundant. Cleanup proposal awaiting authorization: 10,679,260,233 B / 39,113 files (uv archive-v0 entries no longer hardlinked 10,221,830,466 B + extracted `.unpacked` trees whose pinned archives stay 457,429,767 B); HELD as unknown: `hi3d.partial` 181,905,881 B (21 of 25 files `installs/hi3d.json` attests, the superseded trellis/yoso identity, are absent from the store, so the engine's "original still on disk" reason is false there -- `storage.propose` extracted_staging claim unverified).
      - [ ] Remaining human steps only: GUI click-through (Blender 5.2 cannot redraw a popup headlessly) and authorization for the proposed cleanup. STOP -- no downloads, no deletions, no commit/push, no further refactor.
      Do-nots binding: never mutate user originals, delete installed weights/envs, act on the cleanup plan, alter the downloader, commit/push without authorization.


- [>] T-062 Background removal + Blender empty-icon fix (session 2026-11-25-b4k7; task doc next sculptr.md).
      Gates: A UI empty-icon enum crash | B FeyNobg feasibility | C job-owned preprocessing + backend wiring | D lifecycle/cleanup | E acceptance.
      - [x] Gate A DONE: Root panel `icon="ERROR" if (...) else ""` (ui.py:978) handed Blender the empty string, which 5.2 rejects as an icon enum -> TypeError inside draw() -> whole sidebar aborted. Fix: the icon keyword is present ONLY in the error state; `_row_label`/`_row_operator` now omit a falsy icon instead of passing "" (which faulted-then-logged a spurious gap). Real 5.2 enum probe confirms "" rejected, ERROR accepted. New `tests/test_ui_root_panel_icon.py` (8 cases: clean/error draw both states, fixed geometry, guard never hands "", real rejected glyph recovered, real enum). Suite 393 -> 401 OK. Installed copy synced + hash-equal.
      - [x] Gate B DONE (on paper): FeyNobg = BiRefNet, pin commit c1fd67fbefe3efeb78fe2a003270fb5350a0bb1c, safetensors 262,809,058 params / ~1.05 GB, files config.json+model.safetensors+preprocessor_config.json, license apache-2.0 (model + nobg 0.3.2 lib). Deps torch>=2.0/torchvision>=0.15/loadimg/huggingface_hub. Official process()->RGBA at original dims. Kept FeyNobg default (BEN2 only if proven incompatible -- NOT proven). GPU install/inference/VRAM UNVERIFIED here (sandbox blocks DNS, runner not provisioned) -- reported, not switched.
      - [x] Gate C DONE: engine/segmentation.py prepare_views decision table (RGB/opaque->remove, meaningful->bypass original untouched, multiview per-view order+slots+dims preserved, empty/corrupt/mask-refuse before backend). engine/segmenter_runner.py isolated pure adapter. Daemon _preprocess_views substitutes processed RGBA paths into request.json BEFORE backend dispatch (verified: real _prepare_images accepts the processed path, still refuses a bare RGB original). Suite +16 = 417 OK.
      - [x] Gate D DONE: progress phase "Preparing image i/N · Removing background", cancel between views (CancelledError -> _terminate), GPU reclaimed via worker exit, job-owned preprocessed/ cleanup on success/backend-fail/cancel via _inference try/finally + real _remove_job_workspace (symlink/junction/traversal guarded, never reaches originals/outputs). 3 finally tests + _remove_job_workspace guard test green.
      - [x] Gate E-part1 PROVISIONING CODED: catalog.py FEYNOBG_FILES + "feynobg" ModelSpec (repo feyninc/FeyNobg @c1fd67fbefe3efeb78fe2a003270fb5350a0bb1c, target_prefix feynobg -> models/feynobg/, pinned sha256 7ee18138... for model.safetensors read from that revision's LFS pointer, non-LFS files verified by blobId) -> Models card states come free from MODELS enumeration. runtime_manifest.py PROFILES["segment"] (cp310 + torch 2.4.0+cu124 = shares the PROVEN hi3d stack, wheels tuples now ("hi3d","segment") on both platforms; pins numpy/pillow/pyyaml/safetensors/tqdm + hf 1.22.0 + tokenizers 0.22.2 + regex 2025.11.3 + transformers 5.5.0 + loadimg 0.5.0 + nobg 0.3.2; licence apache-2.0 added to LICENSES). daemon.py: SEGMENT_PROFILE/SEGMENT_MODEL_ID + _segment_environment/_provision_segment_runtime(lock+RunnerInstaller.provision+health)/_segment_checkpoint_present/_provision_segment_checkpoint(reuses _download, same transfer_id rule) wired at top of _preprocess_views; _check directory fixed to models root (prefix lives inside local_path). segmenter_runner.py now loads OFFLINE BiRefNet.from_pretrained(models/feynobg) + process(path, return_type=cutout, batch_size=1), reports device/peak_memory_bytes/inference_seconds. NOT YET RUN (as coded 16:05): real checkpoint download + real deps + real inference -- now RUN, see the RESOLVED block below.
      - [x] Gate E (measured proof) DONE 2026-11-25 17:47: real checkpoint install+integrity (`verified=true`, no re-fetch of verified bytes), real dep provisioning on the cu126 stack, real JPEG->RGBA inference (4 views, 3,365,163,008 B peak, 21-28 s), and a real GENERATION through `_run_job`: `preprocessing_completed` -> `inference_start` on the hunyuan env -> `inference_completed` -> `gate-e-gen.glb` 27,573,536 B (magic glTF) -> `job_workspace_cleaned removed=4 failures=0`, originals byte-unchanged, weights+both envs retained. Backend-failure path also proven to clean (`model_id` absent -> `inference_failed code=backend_failed`, workspace still cleaned). Suite 422 OK.
      - [ ] Gate E REMAINING: real-GUI acceptance click-through checklist only (Blender 5.2 has no headless popup redraw). STOP after E, no speculative refactor.
      - **BLOCKER PROVEN 2026-11-25 16:35 (checkpoint cannot run on the current stack).** Evidence, `models/feynobg` + runner venv `stack-cpython-3.10-cu124-torch-2.4.0`:
        - Checkpoint `model.safetensors` = 930 tensors, keys `bb.swin.encoder.layers.N.blocks.N.attention.{q,k,v,o}_proj` + `mlp.fc1/fc2` (transformers modern Swin naming, `swin` child level present); `config.json` declares `nobg_version: "0.2.0"`.
        - nobg 0.3.2 + transformers 5.5.0 builds `bb.encoder.layers.N...attention.self.query` + `intermediate.dense` (transformers 4.x Swin naming, no `swin` child): overlap 405/930, `missing_in_checkpoint=553`, `unused_in_checkpoint=525` -> encoder randomly initialized -> `alpha_mean=0.0`, all 1012036 front-view pixels alpha 0.
        - nobg's `_remap_legacy_state_dict` (`nobg/birefnet/modeling_birefnet.py`) maps custom `bb.patch_embed.*` -> `bb.swin.embeddings.*` only; no 4.x <-> modern bridge, no bridge for this checkpoint.
        - transformers releases scanned from PyPI wheels (naming in `modeling_swin.py` + real import test on torch 2.4.0+cu124, cp310): 5.5.0-5.8.1 = legacy naming (imports fine, wrong layout); 5.9.0-5.20.2 = modern naming (right layout) but **import fails on torch 2.4.0** (`DTensor`, `torch.float8_e8m0fnu`, `torch.distributed.tensor.device_mesh` -> torch >= 2.5/2.6/2.7); 5.21+ and 5.24 declare `requires_python >= 3.11` (cp310 cannot take them).
        - Latest `nobg` on PyPI = 0.3.2; every release >= 0.2.0 needs `transformers >= 5.4`, so no nobg version bridges this either.
        - **NEXT MOVE RESOLVED 2026-11-25 17:00 (measured, done).** Verified empirically in `unsloth-tmp/nobg_scratch_check.py` first, then shipped: `segment` now has its OWN stack `stack-cpython-3.10-cu126-torch-2.8.0` -- cu124 publishes NO cp310 wheel above torch 2.4.0, so the index moved to `cu126`: `torch-2.8.0+cu126-cp310-cp310-win_amd64.whl` (sha256 3b43acaa..., 2,915,462,477 B) + `torchvision-0.23.0+cu126` (sha256 089d3fbe..., 6,227,571 B), wheels tuples reverted to ("hi3d",) for the 2.4.0 pair, uv+cpython artifacts widened to ("hunyuan","hi3d","segment"). Scratch result: `ckpt=930 model=930 overlap=930 strict_ok=True`, alpha min 3.9e-09 / max 0.9999986 / mean 0.2265 -> real matte. cp310 floors kept: hub 1.31.0, tokenizers 0.23.2, safetensors 0.8.0, regex 2025.11.3, transformers 5.20.2, + `requests==2.34.2` (loadimg imports requests at module top; uv does not pull it transitively) and torchvision is required (nobg needs `torchvision.ops.deform_conv2d`).
        - Live provisioning on the new stack PROVED (job pwsh-ef74d76384394e29, exit 0): checkpoint `already installed -- no bytes fetched`, uv+python `stage_reuse`, torch+torchvision `download_complete verified=true`, `transfer_closed completed_bytes=2976825597`, `segment profile healthy=True dir=...\envs\stack-cpython-3.10-cu126-torch-2.8.0 cuda_available=True`.
        - Real inference PROVED (`unsloth-tmp/gate_e_inference.py` under that interpreter, job pwsh-625930df09274434 exit 0): 4 real Hi3DGen photos -> `returncode=0 status=completed removed=4 preserved=0 device=NVIDIA GeForce RTX 3080 Laptop GPU peak_memory_bytes=3365163008 inference_seconds=27.9`; every output RGBA at source dims, transparent+opaque pixels nonzero, `matches_source=True`, sources byte-unchanged. Daemon path (`gate_e_daemon_path.py`, 22.9 s) returned the processed-inputs map and logged `preprocessing_completed removed=4 peak_memory_bytes=3365163008 inference_seconds=20.900`.
        - Suite re-run after the manifest change: `Ran 422 tests OK` (417 + 5 new `tests/test_segment_stack_choice.py`); three fixtures that hardcoded the old two-profile runner set / five cards were re-derived from manifest+catalog, nothing weakened.
      Do-nots binding: never mutate user originals, delete installed weights/envs, broad live-store cleanup, alter downloader, commit/push without authorization.

- [x] T-061 SculptR round-3 manual acceptance: telemetry / engine lifecycle / storage cleanup (session 2026-11-25-t061).
      DONE for all three issues, suite `Ran 393 tests OK` (T-060 end 383 -> +10: +1 `test_resource_sampling_truthful.py` 9->10,
      +3 `test_integration_blender_pipeline.py` 5->8, +6 restated at the new boundary; nothing removed or weakened).
      Verify-first found the DEPLOYED extension 5 files behind the repo (bridge.py, engine/daemon.py, engine/storage.py,
      engine/system.py, ui_helpers.py) -- every earlier "fixed" claim had been measured against repo code.
      (1) Telemetry: first `resources.json` 36-40 s after `engine_started` live -- `sample()` embedded the ~124k-file
      store walk (18-38 s) and `_start_sampler()` sat behind `_startup_storage_cleanup()`. Split: metrics-only `sample()`
      + `measure_storage()`, second daemon thread `sculptr-storage` writing `session/storage.json` on `(scanned_at,status)`
      change, `_start_sampler()` moved before the startup work, bridge reads `storage.json` with the old single-document
      field as fallback. Live re-measure: first reading 0-5 s, ages 0.0-1.1 s, values change, rows name source + age.
      (2) Lifecycle measured as a state machine (isolated store, timestamps): stop held 0.438 s -> acknowledged
      `phase=shutdown` + `engine_exit_record_kept` + `probe(pid)==EXITED`; second stop 0.001 s no-op; restart 0.026 s;
      one engine at a time; 0 `shutdown_grace_exceeded`, 0 `engine_already_running`, no session dirs left.
      The inconsistency the user saw is the SAME event as (3): cleanup pruned `session/<id>/states` (2026-11-23
      14:55/15:30/21:52) -> ack raised -> Stop timed out at the equal 10 s deadline -> child terminated, no exit record.
      (3) Cleanup: reproduced the old deployed failure (flat `storage_cleanup` command -> automatic/preview defaults,
      panel said `would free N ...; nothing removed` for Apply, log never recorded `storage_cleanup_applied`) and
      verified the current build on an ISOLATED store only: manual preview `would free 1 file(s) (4096 bytes)` files
      intact -> confirmed apply `removed 1 file(s)` (only the duplicate `.staged`; installed artifact kept) -> repeat
      `removed 0 file(s)`; removals limited to the emptied staging tree; `states`/`signals`/`commands` intact; stop
      acknowledged after the pass. NEVER ran destructive cleanup on the live store; historical 38,768 files / 13.66 GB
      still unverified as a fresh number (read-only live measurement: `sculptr_bytes=56,454,752,120`).
      UNVERIFIED, reported as missing observations: real-GUI pixel layout (wrapped `draw` records 0 units, `popup_menu`
      blocks), Stop with a live mid-download worker, two-`BridgeClient()` engine visibility (GUI uses the singleton).
      Phase 3 (background removal) NOT started, forbidden. Details: `.handoff/log/2026-11-25-t061.md`.

- [ ] T-060 SculptR targeted regression repair after the FAILED real manual GUI test (session 2026-11-23-e7k2).
      Phase 1 + the three Phase-2 defects DONE (suite `Ran 382 tests in 39.093s OK`, baseline 353 + 29 new guards);
      P3 (background removal) is NOT started -- it waits for the user's explicit authorization (2026-11-23 21:30).
      Phase 1 DONE (suite `Ran 371 tests in 36.263s OK`, baseline 353 + 18 new guards, nothing removed/weakened):
      - P0 Runner card icon crash: closed by RNA-enum validation. `tests/test_ui_icons_blender_enum.py` asks Blender
        itself for the accepted icon set (1033 names from the parse error of `icon="ZZ_NOT_AN_ICON_ZZ"`); `WRENCH` is
        NOT in that enum and is already absent from the repo, so the deployed copy (22/22 hash-equal) means the crashed
        session held a pre-fix module in memory. Presentation guard `_row_label` / `_row_operator` + `_PRESENTATION_GAPS`
        in `ui.py`: one bad attribute cannot make a card unusable and the sentence surfaces on the Root error row.
      - P1 false busy gate: single authority `BridgeClient._blocking_work()` (honors `superseded` + `_reconciled_state`
        + engine liveness); `has_busy_work()` delegates; `snapshot()` carries `blocking_work`; Folder hint generated by
        `ui_helpers.folder_hint` (<=70 glyphs, names the blocker); operator says what it is holding.
        Live proof: 9 durable records, one resumable (`retrying` runner `t-21256f87...`) and superseded -> gate OFF.
      - P1 storage accounting: root cause was `engine/system.py:49` calling bare `_merged_transfer_records` (NameError
        swallowed by a narrow catch -> sampler thread dead -> telemetry N/A AND store unmeasured). Fixed; `_storage()`
        caches with interval `max(30, min(600, walk_seconds * 8))` and states `status` + `reason` + `measured_seconds`;
        `invalidate_storage()` after startup cleanup / cleanup apply / model install / transfer finish.
        Live walk cost: 18.02 s for 56,454,749,256 B / ~124k files -> 144 s interval; no scan in any draw path.
      - P1 telemetry: `daemon._sample_loop()` catches `Exception`, logs `resources_stale` (reason + backoff), thread stays
        alive; readings real (`GlobalMemoryStatusEx`, `GetSystemTimes`, `nvidia-smi` -> `0, 14203, 16384`).
      NEW guards: `tests/test_resource_sampling_truthful.py` (9), `tests/test_bridge_gate_identity.py` (4),
      `tests/test_ui_icons_blender_enum.py` (3), `tests/test_ui_icon_presentation_guard.py` (3), `folder_hint` length case in
      `test_ui_notice_rows.py`. Real GUI draw NOT automatable (see log 2026-11-23-e7k2: wrapped `draw` records 0 units,
      `popup_menu` blocks on click) -> visual layout MANUALLY UNVERIFIED.
      - [x] P2 Phase 2 shutdown freeze -- DONE. Root cause is arithmetic, not a teardown bug: the engine's drain
        budget (`EngineDaemon.shutdown_grace`, env `SCULPTR_SHUTDOWN_GRACE`, 10 s) EQUALS the bridge's
        `process.wait(timeout=SHUTDOWN_GRACE_SECONDS)` in `_request_shutdown`, which runs on Blender's MAIN thread via
        `sculptr/__init__.unregister()` -> equal deadlines mean the client always times out
        (`15:29:31.345 shutdown_grace_exceeded reason=bridge_stop grace=10.000` then terminate+wait(2)+kill+wait(2)
        = up to ~14 s frozen). Fix: the shutdown command carries a bounded `grace` (typed in `protocol.validate_command`),
        the engine clamps to the smaller budget and names a worker that misses it (`workers_abandoned grace=1.500`),
        the client waits `grace + 2.0`; constants 4.0 request / 1.5 disable / 6.0 wait (10.0 stays the ceiling).
        New `SCULPTR_OT_stop_engine` states status BEFORE the teardown and re-checks `engine_alive`.
        MEASURED: engine returned in 1.53 s against a handed 1.5 s budget (10.03 s at the old budget) with the exit
        record and the abandoned worker both kept; `sculptr.unregister()` itself = 0.0001 s with no engine attached.
        Guard: `tests/test_shutdown_bounded.py` (4).
      - [x] P2 duplicate status rows -- DONE. `_restated_notice(notice, status_row)` in `ui._draw_engine_status` drops the
        notice clause that restates the status row (the source stays `operators.py:162 set_engine_notice`, semantics kept);
        a notice that adds information keeps its own words, a pure duplicate leaves the fixed `NOTICE_SLOT`.
        `Engine running (pid 3428)` is now drawn exactly once. Guard: `tests/test_ui_error_rows.py`.
      - [x] P2 clipped/unbounded errors -- DONE. `ui_helpers.card_line` (70 chars, `…` tail; Blender elides an overflowing
        label in the MIDDLE so the tail must survive), `brief_cause`, `notice_line`, `job_detail_line` (whole parts kept,
        most-actionable first -- a naive tail cut destroyed the instruction). The live refusal renders
        `supply a transparent background · Stage: inference` (49 chars). `Details` (`sculptr.open_diagnostics`, icon
        `FILE_FOLDER`) lives IN THE SAME ROW, so card geometry is unchanged across healthy/failed transitions; blank
        rows (`NOTICE_SLOT`/`BLANK_SLOT`) are deliberate fixed slots. Guards: `tests/test_ui_error_rows.py` (5).
      - [ ] P3 Phase 3 background removal for RGB inputs: backend refusal `input view front has no alpha ... supply a
        transparent background` (2026-11-23 15:34:04.950, `code=backend_failed returncode=1`). Candidate family rembg +
        open-weight U2-Net; MUST verify BOTH library license AND weights license before selecting; never silently pick
        BRIA RMBG-2.0 (non-commercial). All-opaque alpha is NOT sufficient; RGBA PNG + cached mask, original kept, mask
        inspectable/replaceable, preference on/off, missing weights -> a request to download, not a Python exception.
      - [ ] P4 final validation of all seven defects + complete suite.
      Do-nots still binding: no manual cleanup tier executed (manual plan 38,768 files / 13,659,954,982 B), no weight
      deletion/redownload, original input images untouched, no commit/push (none authorized), no unrelated refactors.


      Phase A audit DONE (see log 2026-11-22-m5tz: 94.19 GiB = whole models-root tree; 44.2 GB abandoned
      hunyuan.partial; 10.34 GB uv cache; 4 duplicate/superseded runner transfer identities).
      Backend phase B progress (2026-11-22 m5tz, suite green 289):
      - NEW `sculptr/engine/storage.py`: one walk, 13 categories, `(st_dev, st_ino)` dedup via `os.stat`
        (Windows DirEntry.stat returns ino 0 -- proved in the audit); ownership rules (.sculptr tree,
        `<store>/<id>.partial` stores, finals matched to catalog+record pinned paths, else foreign=0 here);
        `plan_cleanup` automatic tier = quarantined `.part.unverified-*` + abandoned `.part` of transfers
        whose records are all terminal (`transfer_inactive` reads STATE not intent `requested`, which stays
        set for installed models), gated by age >= 6 h, nlink == 1, mtime older than 15 min, not referenced
        by any record's payload paths, store not blocked by a live transfer or a live provisioning lock;
        manual tier = same-size `.staged` duplicates, `*.unpacked` trees whose pinned archive is on disk,
        uv cache entries older than 24 h. `apply_cleanup` unlinks per file, logs each + totals, prunes only
        emptied dirs inside that store. Live root: automatic plan = 7 files / 44,585,562,768 B; manual adds
        5022 unpacked + 33,739 cache entries = 55,434,778,488 B.
      - `system.py ResourceSampler._storage` delegates to it and reports `used` (tree, back-compat) PLUS
        `sculptr_bytes`/`foreign_bytes`/`shared_bytes`/`free`/`categories`; sampler thread reads merged
        journals read-only. `protocol.py`: `storage_cleanup` action added to ALLOWED (excluded from RUNNER_ACTIONS)
        with `_validate_storage` (tier automatic|manual, decision preview|apply; apply+manual refused).
      - `daemon.py`: `_startup_storage_cleanup()` after the authority scrub, before the first sweep (engine lock
        held); `_storage_cleanup` job (preview never removes, apply = automatic tier); `_installer_lock_holder`
        + `_provisioning_running` read the O_EXCL lock's `<pid> <epoch>`; `_runtime_lock` staleness is now
        PID LIVENESS (`process_alive`), not a 6 h age window -- root cause of "Another runner install is
        already running" confirmed and fixed; `_command_deferral_waiting` + `_requeue_command` queue a
        provisioning request behind a live install instead of failing it (`runner_provisioning_busy`).
      - `bridge.py`: `_normalize_storage` keeps the split keys; `_empty_snapshot` shape extended.
      - [x] T-048a Backend storage accounting + startup cleanup -- CLOSED 23:05: `engine/storage.py` (scan by
            category, inode dedup via `os.stat`, ownership derived from journals), `system.py` `ResourceSampler`
            delegates + reports the split, `protocol.py` `storage_cleanup` action (tier/decision, manual apply
            needs `payload.user_confirmed`), `daemon.py` `_startup_storage_cleanup()` on the held engine lock
            before any sweep, `_storage_cleanup` job (preview writes counts, apply logs removals), `apply_cleanup`
            removes per file and logs. Live numbers: before 101,153,948,785 B (94.19 GiB) -> removed 7 files /
            44,585,562,768 B -> after 56,568,386,017 B (52.68 GiB); volume free 150,570,573,824 -> 196,231,962,624
            of 1,022,607,298,560; second plan pass = 0 candidates (idempotent).
      - [x] T-048b Runner identity/recovery/lock -- CLOSED 23:05: superseded-manifest rule moved to per-payload
            identity (`storage.current_pins` + `superseded(record, models_root)`: digest/size/path per pinned
            payload, so an older build that omitted a projection field stays resumable while a re-pinned wheel is
            retired); `_resume_transfers` skips superseded records with one `superseded_transfer` log line each;
            installer lock reclaimed by pid liveness (`_installer_lock_holder`, `process_alive`) instead of the
            `mtime < 6 h` guess, deferred requests (`RUNNER_LOCK_DEFER_SECONDS`, `_command_deferrals`,
            `_requeue_command`, `runner_command_deferred`) instead of the "Another runner install is already
            running" dead end; `bridge.resume_transfer` routes `runner` through `runtime_install` with the pinned
            profiles (was `download_model` -> `Unknown model: runner`); `runtime_manifest.ARTIFACT_LABELS`/
            `ARTIFACT_PURPOSE` + `_artifact_text` emit `label`/`purpose` (outside `journal_entries`, so durable
            transfer ids unchanged), `runtime.artifact_plan` orders them for the card.
      - [x] T-048c UI cards + geometry -- checkpoint 23:05, closed by the entry below (23:31) and extended 00:06:
            Downloads (`n`) row collection deleted from the Folder
            panel (`_draw_transfer_rows` gone; `test_ui_transfer_controls` + `test_ui_reason_slots` restated to pin
            the stronger rule: no second transfer collection, notice slots pinned on the Runner card + model card);
            Runner card rewritten as `_runner_view` (state read once -> headline/reason/artifact/detail/bar/presses)
            + fixed draw slots, headline names the artifact in flight with aggregate bytes
            (`Downloading PyTorch 2.5.1 — 2.42 GB / 4.90 GB`, `Artifact 2 of 4 · <why>`), health folded into one
            bounded row, storage line splits SculptR bytes from volume/free (`ui_helpers.storage_label`),
            `_draw_storage_cleanup` reports reclaimable bytes + Preview/Clean-up buttons feeding
            `SCULPTR_OT_cleanup_storage` (preview always; apply only after `invoke_confirm`), `bridge.ALLOWED_ACTIONS`
            mirrors `storage_cleanup`. Still open: model-card conditional rows (progress/Discard-Keep columns change
            geometry per state).
      - [x] T-048c UI cards + geometry -- CLOSED 23:31: as above plus `_runner_job` now refuses a terminal job
            (a closed transaction is history, not the card's state) and falls through to the runner's own durable
            state; model card progress bar is drawn every frame (installed reads as a full bar with its size, so
            the buttons never shift); details are bounded to one purpose/stage line and open further in Diagnostics
            rather than expanding inside the card (stated limitation, not a missing feature).
      - [x] T-048d State/presentation separation -- CLOSED 23:31: `storage.current_pins` + `superseded` read the
            intent's pinned spelling, then the state manifest, then committed payload paths, and compare per payload
            (path/digest/length) with the pinned aggregate as the second spelling; live verdicts
            (unsloth-tmp/superseded_probe.json): runner t-bbcf089e / t-4cd38612 / t-21256f87 superseded TRUE,
            current runner t-cd8d884f FALSE, all four model records FALSE. `scan` credits one inode once
            (`total_bytes` naive, `deduped_bytes` real, `shared_bytes` 113,655,113 over 276 paths), `system.py`
            reports `used` = deduped, `bridge._normalize_storage` carries tree/deduped/cleanup. Superseded
            transfers log one `superseded_transfer` line and never resume.
      - [x] T-048c1 Card words are state-derived -- CLOSED 2026-11-23 00:06: `ui_helpers.PROVISIONING_PHASE_WORDS`
            covers the phases the engine really reports (downloading / unpacking / installing / verifying /
            uninstalling) with `PROVISIONING_PHASE_FALLBACK = "working on"` for the rest; `_runner_view` reads the
            job's `phase` and names the artifact in the headline only while the phase is a transfer phase, otherwise
            it quotes the engine's own message ("Building the hunyuan environment"), and when the state word and the
            phase word agree the doubled word is dropped. Stubbed-Blender draws of three states keep the SAME 11
            slots: `Retrying: downloading uv package manager 0.13.9 — 2.42 GB / 4.90 GB`, `In Progress: Building the
            hunyuan environment`, `Verifying: 4.90 GB / 4.90 GB`; the artifact slot reads `Artifact 1 of 12 · <label>`.
            New structural case `test_the_card_names_the_phase_the_engine_reported`. Suite `Ran 303 tests in 24.3s` OK.
      - [x] T-048c2 Card geometry enforced by a test -- CLOSED 2026-11-23 00:16: new `tests/test_ui_card_geometry.py`
            draws the model card (six states: downloading / paused / retrying / failed / installed / not_downloaded,
            every catalog model) and the Runner card (seven states including running-downloading, running-installing,
            verifying, paused, failed, installed, retrying-stalled) through a recording layout and compares only the
            VERTICAL units (box / row / actions-row / progress) -- buttons may swap and change width inside the one
            actions row, rows may not move. It found a real defect: the Runner card drew its progress row only while
            `view["bar"]` was not None, so an idle/installed card had no bar and its button row sat one row higher;
            fixed in `_runner_view` (every branch states a bar: 0.0 for not-downloaded and for the platform with no
            pinned manifest, 1.0 for installed) and drawn unconditionally. The module also pins counts: one box per
            catalog model plus exactly one Runner box, one progress and one actions row per card, bounded details
            (<= 10 vertical units for the Runner card). Suite `Ran 306 tests in 25.5s` `OK`.
      - [x] T-048c4 Engine block and Folder section geometry -- CLOSED 2026-11-23 00:31: two conditional vertical blocks
            reflowed the Folder section on an engine state change: `_draw_engine_failure` drew a whole extra box (up to
            4 labels plus its own Recover/Diagnostics row) only while a recorded death existed, and `_draw_engine_status`
            drew a heartbeat row only while alive+heartbeat and a notice row only while a notice existed. Both folded into
            fixed slots: heartbeat joins the status row (`Engine running (pid 4242) · Heartbeat 3s`), the recorded death
            joins the notice slot (ONE reading of the engine state -- the old box was a second place that could disagree
            and moved every section under it), notice drawn every frame with NOTICE_SLOT when empty, recovery still
            reachable through the existing lifecycle row (Start/Recover enabled when stopped). `_draw_engine_failure`
            deleted, its call removed, no reference left. `tests/test_ui_card_geometry.py` gained 2 cases: engine block
            over 8 alive/heartbeat/failure/notice variants keeps one (row, row, actions) shape and states `Engine `
            exactly once with the death readable where the reader can act; the Folder section keeps its units up to the
            action row when a job starts and states the storage line exactly once idle and busy. Suite
            `Ran 308 tests in 25.6s` `OK`. Batch Blender 5.2 registration probe after the surgery:
            `classes: 31 panels_in_ui: 8 failures: 0`.
      - [x] T-048c5 Cleanup race handling -- CLOSED 2026-11-23 00:37: `apply_cleanup` reported a candidate another
            owner had already removed (a second engine, or a manual click while a startup pass runs) as an error
            string from `_stat`'s FileNotFoundError, so a race this pass WON read as a cleanup failure. Split:
            FileNotFoundError logs `storage_cleanup_race_lost`, claims no bytes and no error; any other OSError still
            records the failure and leaves the file. `path.unlink()` kept strict (no `missing_ok=True`) so a file that
            vanished between the stat and the unlink is never counted as reclaimed twice. New case
            `test_a_file_another_owner_already_took_is_not_counted_or_reported_as_failure` in
            `tests/test_download_architecture_recovery.py` (15 cases in that module): `removed_files == 0`,
            `removed_bytes == 0`, `errors == []`, log gains `storage_cleanup_race_lost`, never
            `storage_cleanup_file_removed`. Suite `Ran 309 tests in 25.6s` `OK`. Live startup pass re-run over the
            real models root after the edit stays idempotent: `considered=0 bytes=0 removed=0 reclaimed=0
            sculptr_bytes=56454731080 foreign_bytes=0 shared_bytes=113655113 errors=0`.
      - [x] T-048c6 Persisted state reconciled with the real files -- CLOSED 2026-11-23 00:52: nothing compared a
            persisted record with the disk, so a state journal reading `installed` while its credited file was gone
            (deleted after the fact) left the card saying "Installed" with nothing behind it and nothing to press.
            Added `EngineDaemon._reconcile_installed_payloads()`, called in `run()` BEFORE the startup cleanup so the
            cleanup plan reads states that agree with the disk: for each `INSTALLED` state journal it stats every
            payload entry flagged `installed` at `<models>/<local_path>` and compares the recorded size; the runner
            channel is skipped (its truth is the environment probe; its paths are relative to the runner root, joining
            them here would answer wrongly) and superseded records are skipped (absent files are history). A missing
            or wrong-sized payload flips the record to `failed` with `error_code="payload_missing"` and the message
            "Installed bytes are no longer on disk; press Retry to fetch them again", logs `installed_payload_missing`
            and `installed_payload_reconciled`, and re-fetches nothing. Two cases in
            `tests/test_download_architecture_recovery.py` (17 in that module): missing bytes -> journal flips to
            `failed`, answerable reason, Retry named, no tree deleted; healthy bytes -> NO event and the record stays
            `installed`. Fixture trap found on the first run: `journal.mark_file(record, ...)` RETURNS the updated
            record and must be reassigned, otherwise the later `finish` rewrites the journal from a stale record and
            loses the `installed` flags. LIVE safety pass (`unsloth-tmp/probe_reconcile_live.py`) over the real models
            root: `events: []` -- every installed record's payloads are present at the recorded sizes, nothing
            rewritten. Suite `Ran 311 tests in 25.8s` `OK`.
      - [x] T-048c7 Reconciled truth reaches the card -- CLOSED 2026-11-23 00:57: new `tests/test_ui_installed_truth.py`
            (3 cases) draws the real model card through a recording layout and captures each drawn operator's later
            `action`/`model_id`/`transfer_id` assignments through a closure-built Press object, so the claim is about
            the CONTROLS the reader sees, not about the journal alone. Pinned: a record the engine reconciled
            (`failed` + `error_code="payload_missing"` + the engine's own message) offers Retry (`set action == retry`
            drawn), prints that reason ("no longer on disk", names "Retry"), and never draws the disabled "Installed"
            control; a healthy `installed` record keeps the disabled "Installed" control, states `... on disk` on a
            full bar, and is never offered a Retry that would re-fetch bytes that exist; the two truths draw different
            cards. Gotcha: a class overriding `__setattr__` cannot keep its own recorder handle -- the constructor's
            assignment is intercepted -- so the handle is captured by a closure instead. Suite
            `Ran 314 tests in 25.5s` `OK`.
      - [x] T-048c8 What the GUI criterion can be proven by (negative finding) -- CLOSED 2026-11-23 01:00: a WINDOWED
            Blender 5.2 session launched detached (`unsloth-tmp/ui_draw_recorder.py`, no `-b`) wraps the model card's
            `draw` -- assigned as a plain function because `register_class` rejects a bound method
            (`expected Panel ... "draw" attribute to be a function, not a method`) -- plus `ui._draw_runner_card`,
            registers all classes and properties, sets `active_tab = "MODELS"`, and records each call Blender makes.
            Over 12-15 s idle: registration reports no failures and NOT ONE draw frame appears. Blender 5.2 has no
            headless redraw request: `bpy.context.request_redraw` absent, the window manager's 119 attributes contain
            no redraw/request/dirty entry point (only `preview*`, `invoke_*`, `event_timer_*`, `draw_cursor_*`), and
            `scene.frame_set` does not dirty the side bar. Recorded so no later session re-hunts it: the drawn rows,
            live pause/resume/retry presses and cleanup preview + confirm REQUIRE a human in Blender. Accurate enable
            step for the manual checklist: the add-on's own `register()` = property/operator/UI classes +
            `register_properties()` + `start_runtime_poll()` + the deferred engine-bootstrap timer.
      - [x] T-048c9 Model truth vs runner truth drawn and pinned -- CLOSED 2026-11-23 01:16: `tests/test_ui_installed_truth.py`
            3 -> 5 cases. Two behavioural facts became visible while writing them: `_runner_job` scans only ACTIVE
            jobs, so a TERMINAL (failed) runner transaction is the card's own only through the route a real panel
            takes -- the settings' saved `runner_job_id` matched by `find_job` (`job_id`/`id`) -- and only that route
            reaches the `failed` view (cause + stage slot + "Saved bytes stay. Retry, then Repair; engine.log holds
            detail." + Retry wired to `action == "install"` on the runner channel). New cases pin: the failing
            Runner card (alert, non-empty reason, non-empty stage, Retry wired to install, no disabled "Installed");
            and the cross-talk rule per card -- the recorded frame split at each `box` by `_card_slices` must be one
            slice per catalog model plus ONE Runner slice, no model slice wires `action install|retry` or the runner's
            `job_id`, and every model card keeps its disabled "Installed", its `... on disk` full bar, and an empty
            reason slot that did NOT borrow the runner's failure. Gotcha: the Runner card draws in the SAME frame
            after the model cards, so a whole-frame "no install action" claim is false by construction; scope claims
            per card slice. Suite `Ran 316 tests in 25.8s` `OK`.
      - [x] T-048e Tests for the ten behaviours -- CLOSED 23:58: `tests/test_download_architecture_recovery.py`
            now 13 cases: hardlink dedup vs the naive tree + foreign bytes never offered for removal, abandoned
            bytes reclaimed once and idempotently (logged), saved prefixes never candidates, live runner bytes
            protected while its transfer can resume, re-pinned manifest retires vs an older spelling staying
            resumable, the manual tier needing the user's confirmation at the wire, preview leaving every file
            in place, one Runner card and no transfer rows and the dead-end sentence absent, artifact label/purpose
            outside the identity, PLUS the lock race exercised on a real `EngineDaemon` (a holder the OS cannot
            find is reclaimed and logged `runtime_lock_reclaimed`; a request that loses the lock keeps its queued
            command file, logs `runner_command_deferred` with `retry_in`, and runs on the next sweep once the lock
            is free and the window has passed -- the window is 15 s live, shortened to 0.05 s inside the test and
            restored in a finally), and one pinned profile set coalescing to one job while a narrower set stays a
            distinct job in both flat and nested spellings. Two existing panel tests restated for the stronger
            rule; none weakened, deleted or skipped. Suite `Ran 302 tests in 25.2s` `OK`, zero failures, zero skips.
      - [x] T-048e1 The engine's own startup pass, live -- CLOSED 23:58: `unsloth-tmp/probe_engine_startup_cleanup.py`
            drives `EngineDaemon._startup_storage_cleanup()` over the LIVE models root with the live diagnostics
            log: `storage_cleanup_startup considered=0 bytes=0 removed=0 reclaimed=0 sculptr_bytes=56454730904
            foreign_bytes=0 shared_bytes=113655113 errors=0` (idempotent, 9 merged records, automatic plan 0 files).
            Attribution fact stated in the report: `scan()` without the journal records under-claims ownership
            (model_weights 13 378 720 199 attributed, 13 382 832 696 left foreign) because half the weight files
            are credited by their journals rather than by name -- the conservative direction, and `system.py`
            always passes the merged records, so the panel figure is the attributed one.
      - [x] T-048f Completion report + Blender verification as far as this environment permits -- CLOSED 2026-11-23 01:22:
            the full completion report (root causes confirmed vs observed-not-proven, measured disk before/after the
            startup cleanup with the category split, files changed, the new download state/recovery behaviour, the card
            architecture, verbatim test results with zero failures/skips, limitations, and the six manual Blender steps)
            is written to `.handoff/log/2026-11-22-m5tz.md` under "T-048f -- COMPLETION REPORT", and the manual steps are
            pinned there under "MANUAL BLENDER CHECKLIST". Blender verification got as far as this environment allows:
            real 5.2 batch registration of all 31 classes with 0 failures, and the PROVEN headless limit from T-048c8
            (a windowed detached run records zero panel draw frames; no redraw-request API exists in 5.2), so the
            rendered panel stays a human step.
      - [x] T-048g Manual cleanup tier proven end to end on the live store -- CLOSED 2026-11-23 01:31:
            `unsloth-tmp/live_manual_cleanup_probe.py` runs a real `storage_cleanup` command through
            `protocol.validate_command` and `EngineDaemon._run_job` (the dispatcher branch, with
            `daemon_module.JobStateWriter` patched by a recording factory so the job states the card would show are
            captured verbatim), over the LIVE models root in its own probe session journal. Measured: preview
            completed with `Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed`
            (`completed_bytes=0`), live log event `storage_cleanup_preview tier=manual files=38768 bytes=13659954982`,
            12.22 s plan scan (the card never pays it: `ResourceSampler._storage()` caches 10 s and the card reads
            `storage["cleanup"]["manual_bytes"]`); unconfirmed manual apply refused on the wire
            (`CommandError: The manual tier needs the user's confirmation, not a job's`), zero updates, 0.0 s; live
            scan before/after identical in every category file count (journals 216, package_cache 34,396, staged 7,
            extracted 5,022, foreign 0) with the plan unchanged at 38,768 / 13,659,954,982 B -- only +102 B in total
            from the user's live engine appending its own log. Nothing removed, measured.
      - [x] T-048h The cleanup answer reaches the panel; a hidden conditional row fixed -- CLOSED 2026-11-23 01:41:
            `ui._cleanup_report()` returns the newest TERMINAL (`completed`/`failed`) `storage_cleanup` job message
            (whitespace-normalized, clipped to 70 chars, empty while a request is still running) and `_draw_storage_cleanup`
            draws it as a THIRD always-present slot (answer / plan / action row), so pressing "Preview cleanup" puts the
            engine's own sentence `Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed` where the
            buttons are, not only in the log. The strengthened claim `assertEqual(busy_units, idle_units)` (whole
            vertical-unit list, replacing a compare that stopped at the first "actions") found a REAL defect the earlier
            test could not see: `SCULPTR_PT_folder.draw` ended with `if busy: hint = layout.row()`, a row that exists
            only while a job runs -- a new vertical block after the buttons on every busy transition. Fixed the
            established way: the hint row is drawn EVERY frame (sentence when busy, `NOTICE_SLOT` when not,
            `hint.alert = busy`). Pre-existing pins stayed green unchanged: `tests/test_ui_notice_rows.py` requires that
            exact 65-char sentence in `ui.py` and <= `MAX_LABEL_CHARS` 70; `tests/test_ui_transfer_controls.py` requires
            it as a string constant in the change-button drawer with `has_active_jobs` gating. Only my geometry claim was
            restated, strictly stronger. Limitation: the row repeats the LAST cleanup answer until a new request
            supersedes it. `Ran 317 tests in 26.018s` `OK`; touched `sculptr/ui.py`, `tests/test_ui_card_geometry.py`.
      - [x] T-048i Layout law audited by AST, Root panel fixed -- CLOSED 2026-11-23 01:50: `unsloth-tmp/audit_layout_branch.py`
            parses `sculptr/ui.py` and reports every `layout.row()`/`box()`/`column()` created ONLY inside an `if`, per
            function -- auditing the law instead of trusting that a test happened to pick the right states. Four sites
            reported; the one in scope was `SCULPTR_PT_root.draw` drawing `if _RUNTIME_ERROR: error = layout.box()`, a
            box that exists only while a register-time failure is recorded. The Root panel sits above every child
            section, so that box moved the whole sidebar: the box and its label row are now drawn every frame
            (`alert = bool(_RUNTIME_ERROR)`, text `_RUNTIME_ERROR or NOTICE_SLOT`, `icon="ERROR"` only with an error),
            pinned by `test_the_root_panel_does_not_grow_when_the_engine_import_fails` (units equal clean vs broken, the
            failure stated exactly once, a healthy import states none). Left alone deliberately, recorded as scope
            boundaries rather than edited: `_draw_job_card` (Cache/Generation/Enhancement utility job cards for one-shot
            actions, not model downloads and not the runner transaction) and `SCULPTR_PT_image.draw` (the GENERATE tab's
            own panel) -- both outside the ten areas; the model card's `actions.column()` calls inside one aligned
            actions row are allowed by the established decision (only vertical units are pinned). Geometry module 7 cases;
            suite `Ran 318 tests in 24.672s` `OK` exit 0; Blender batch `classes: 31 panels_in_ui: 8 failures: 0`;
            graph 1 902 / 5 184 / 86.
      - [x] T-048k Live state-to-presentation defects found by driving the real bridge, and fixed -- CLOSED 2026-11-23 02:12:
            PROBE: `unsloth-tmp/probe_live_card_truth.py` + `probe_live_runner_card.py` drive the real `BridgeClient` read
            path (`_model_root` set directly, only the pure read `_empty_snapshot()`, no engine) over the user's models
            root and draw the Runner card through the stubbed-Blender Recorder of `tests/test_ui_card_geometry.py`.
            BEFORE: the live Runner card said `Not Downloaded` and pressed `Download & Install Runner` over 5,519,090,195 B
            of installed artifacts; the runner row was keyed on `t-21256f87` (`retrying`, "No progress since the last
            resume...") -- an identity the user no longer has. AFTER: `Installed` · `Runner version runner-1-2026-11` ·
            `2 of 2 workers healthy` · Repair/Update/Uninstall, units `('box','row','row','row','row','progress','actions')`,
            row keyed on the installed current transfer `t-cd8d884f0db763d54b2187018255b390`.
            ROOT CAUSE 1: `runtime.status()` read `state["installed_at"]` and `state["ready"]`; grep proves `installed_at`
            was READ-ONLY repo-wide (1 hit = the reader) and `ready` never produced, while `RunnerInstaller._persist`
            writes only schema/version/runner_version/platform/profiles/weights_downloaded/note -- so an installed runner
            could never be reported installed. Fixed at the writer: `_persist` stamps `installed_at` (`previous.get(...)
            or time.time()`, runs after every pinned artifact closed + `_close_transfer` + environments built + health
            checked) and the uninstall path sets `installed_at = None`; the reader admits an older state only when the
            state names a version whose interpreter is really on disk, and derives `ready_profiles` from
            `profiles[*]["healthy"]`.
            ROOT CAUSE 2 (the "old completed jobs" criterion, live): the archive holds 200 job states, 141 `model_id
            == "runner"` (resume-bug leftovers plus my earlier probes), newest `failed` with `transfer_id t-4cd38612`,
            stamped LATER than the durable record. Identity rule with the engine's `superseded` as the single authority
            (`from .engine.storage import superseded as _transfer_superseded` in bridge.py): `transfer_records()` caches
            `_transfers_current` via `_current_transfer_ids` (newest non-superseded id per model, computed on the cache
            refresh, not per frame); the snapshot carries `current_transfer_ids`; `_models_from_jobs(jobs, transfers,
            current_ids)` skips (a) non-current transfer records, (b) TERMINAL jobs whose transfer_id is not the
            model's current identity; `_transfers_by_model()` replaces both `{model_id: record}` comprehensions in
            `snapshot()` and `_empty_snapshot()` so `transfer_for_model` reads the current record; `ui_helpers.find_model_state`
            applies the same rule in its job-scan fallback.
            TESTS (nothing weakened): `ModelRowTruth` (2 cases) in test_download_architecture_recovery, `InstalledClaim`
            (2 cases) in test_runtime_state, 1 installed-runner card case in test_ui_installed_truth. Modules 7 OK / 6 OK;
            suite `Ran 323 tests in 25.462s` `OK` exit 0 (320 -> 321 -> 323). Files: runtime.py, engine/runtime_setup.py,
            bridge.py, ui_helpers.py + those three test modules. LIMITATION: the ~180 junk job states stay on disk as
            diagnostic history (cleanup never deletes journals); what changed is that no card can be decided by them.
      - [x] T-048m "No card decided by archived job rows", proved on the live store and closed at the state layer -- CLOSED 2026-11-23 02:55:
            LIVE: `probe_live_model_rows.py` + `probe_runner_job_source.py` rebuild the rows the bridge merges today from the
            user's `.sculptr/jobs` archive (200 states). Before: the `runner` MODEL ROW read `failed` (`Unexpected
            AttributeError: 'tuple' object has no attribute 'get'`) while its current durable transfer `t-cd8d884f...` says
            installed, and `ui._runner_job` took `resume-c742affc3c04`, a `paused` row of that SAME settled transfer, so the
            card drew `Paused -- resume when ready: ...server ignored the range request...` with Resume/Retry presses and a
            0 B bar over 5,519,090,195 B of verified artifacts. The contradiction class is therefore TWO-fold: superseded
            identities (T-048k) AND the current identity whose transaction has since settled.
            RULE (one authority, two layers): bridge `_current_transfer_ids` returns `(current, settled)` and caches
            `BridgeClient._transfers_settled` (newest non-superseded record whose `_reconciled_state` or `state` is in
            `_SETTLED_TRANSFER_STATES = {"installed", DISCARDED_STATE}`); `_models_from_jobs(jobs, transfers, current_ids,
            settled)` lets that settled record answer the row in place of any TERMINAL job row of that same identity
            (`_SETTLED_ROW_STATUS`: installed -> installed, discarded -> cancelled), while a row whose own status still moves
            (`retrying`/`verifying`) answers for itself. UI: `ui._runner_job` gates candidates through `_answers()` (runtime
            action + current identity + a `paused` row only while `_runner_transaction_open()` says the transfer can still
            advance); the saved-job-id route keeps its deliberate exception -- the terminal row the reader is looking at now
            (what `tests/test_ui_installed_truth.py` pins for a failed runner) unless that transfer has settled.
            NEAR MISS (recorded per the debugging law): first shape FAILed `'Resume' unexpectedly found in ['Resume','Retry']`.
            Cause: `_runner_job` returned `job or {}` where `job` was the `find_job` result, so a saved row that had failed
            the ACTIVE test leaked. Removing that leak outright broke the honest post-failure route, so the route is now
            explicit and gated on settlement; the accidental leak is gone.
            LIVE AFTER: `job_taken: null`, rows `hunyuan installed/Installed` + `runner installed/Runner artifacts verified
            against their pins`, `contradictions: {}` over five settled transfers, card `Installed` · `Runner version
            runner-1-2026-11` · `2 of 2 workers healthy` · Repair/Update/Uninstall on 7 units.
            TESTS: new `ModelRowTruth` case (settled transfer silences a terminal row of the SAME identity, not a `retrying`
            one) + new `test_ui_installed_truth` case (paused row of a settled transfer: no Pause/Resume, headline not
            `Paused`, 7 units). `test_download_architecture_recovery` `Ran 20 tests in 0.474s` OK; suite `Ran 325 tests in
            25.454s` `OK` exit 0, zero failures/skips. Files: sculptr/bridge.py, sculptr/ui.py + those two test modules.
      - [x] T-048n Per-runner-artifact description surfaced in the card without growing it -- CLOSED 2026-11-23 03:05:
            BRIEF ITEM: a human-readable description per runner artifact (what, why required, which environment, size, status).
            Before, the card showed the artifact BEING MOVED only (`_runner_artifact` label+purpose) plus the worker health
            line, so an installed runner stated nothing about its artifacts; the full pinned sentence lives in
            `runtime_manifest`/diagnostics, and a row per artifact would grow the card with the plan (layout law forbids).
            FIX (slot, not row): `ui._runner_inventory_text()` -- one bounded summary from the pinned plan and the durable
            record the model really has (`_runner_current_record`, now shared with `_runner_artifact`): `N pinned artifacts
            verified` when every plan entry is credited `installed` in the record's `files`, else `n of N artifacts verified`,
            joined with the record's pinned `total_bytes` as `format_bytes`. A record that credits no files states NO counts
            (nothing invented), and no counts are claimed from a plan alone. Live card now: `Installed` / `Runner version
            runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB` / `2 of 2 workers healthy` / Repair+Update+Uninstall,
            units unchanged `('box','row','row','row','row','progress','actions')`.
            TEST: `test_the_installed_card_states_the_inventory_the_record_can_prove` (bytes quoted when pinned; NO count from
            a record crediting no files; count appears once every plan entry is credited; 7 units unchanged). Module 8 OK
            `Ran 8 tests in 0.047s`; suite `Ran 326 tests in 25.468s` `OK` exit 0 zero failures/skips; real Blender 5.2 batch
            `classes: 31 panels_in_ui: 8 failures: 0`. Files: sculptr/ui.py, tests/test_ui_installed_truth.py.
            BOUNDARY: the full per-artifact sentence stays pinned in the manifest + diagnostics; the card states what the
            durable record can prove (count, verification state, bytes).
      - [x] T-048o Cleanup answer slot quoted a stale session's job as the current plan -- CLOSED 2026-11-23 03:15:
            LIVE: `probe_live_storage_rows.py` (real bridge merge of the user's archive + stubbed Recorder draw) showed the
            answer slot reading `Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed` -- a preview job of an
            EARLIER session (`live-preview-1`, epoch 1795390253.8), unlabelled, undated, raw bytes. Two lies at once:
            unreadable numbers AND a history row masquading as the plan measured now (the live plan row under it reads blank
            until the sampler measures).
            FIX (same row): `ui._cleanup_report()` builds from the row's own numbers instead of quoting the engine text --
            phase `preview` -> `12.7 GB reclaimable` (from `total_bytes`); phase `applied` -> `X freed` when
            `completed_bytes >= total_bytes`, else `X of Y freed` (a partial cleanup is never stated as a whole one); a
            failure before any plan (`manual_cleanup_unconfirmed`) states the engine's own reason. Labelled `Last cleanup:`
            and dated by `_cleanup_stamp` (epoch float -> `%Y-%m-%d %H:%M`, else the row's own text clipped). Running request
            still leaves the slot empty; idle store states nothing. Live now: `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB
            reclaimable`.
            TEST (strengthened, not weakened): the geometry case keeps units-equal for idle/completed/applied/running + stated-
            once + none-while-running/idle, and gains `12.7 GB` readable (format_bytes prints one decimal, verified before
            asserting), `6.40 GB of 12.7 GB freed` for a partial apply, NO raw `13659954982` quoted, and `Last cleanup:`
            present. Module 7 OK `Ran 7 tests in 0.030s`; suite `Ran 326 tests in 26.661s` `OK` exit 0 zero failures/skips.
            Files: sculptr/ui.py, tests/test_ui_card_geometry.py. BOUNDARY: the engine's verbatim message stays in the job
            state + engine.log (diagnostics), so the card sentence and the machine record cannot disagree; the card measures
            nothing itself.
      - [x] T-048p Storage line said "Calculating" while nothing calculated -- CLOSED 2026-11-23 03:20:
            LIVE (`probe_live_storage_label.py`, real `BridgeClient._empty_snapshot()` over the user's store): with no engine
            session the line read `Calculating SculptR storage...` -- words implying work the panel never does, and the user's
            real question (what is this volume holding?) unanswered in EVERY idle session. Live volume facts are free from the
            OS: total 1022607298560, free 195711557632.
            FIX (facts on the bridge, words on the label): `bridge._volume_bytes(root)` answers the capacity half with
            `shutil.disk_usage` (microseconds, no tree walk) and is merged AFTER the None defaults in BOTH fallbacks --
            `snapshot()`'s no-resources dict and `_empty_snapshot()`'s all-none dict -- so a known total/free overrides only
            the missing key and an unknown volume keeps None. `ui_helpers.storage_label` branches: owned unknown + capacity
            known -> `Volume 952.4 GB · 182.3 GB free · SculptR storage not measured yet`; owned + capacity -> `SculptR
            storage 52.6 GB · volume 952.4 GB · 182.3 GB free` (live measured 56,454,730,904); pre-split engine -> `SculptR
            folder ...`; nothing known -> `SculptR storage not measured yet`. The word `Calculating` no longer exists in the
            package's storage path.
            TEST AREA THAT HAD NO TEST: the disk split. `tests/test_ui_storage_words.py` (5 cases): ownership first and
            capacity separate; a folder-only number never wears the owned label; an unmeasured store still states the OS
            capacity and says the owned half is not measured (no `Calculating`); the no-session snapshot carries volume facts
            EQUAL to `shutil.disk_usage` of that very directory while `sculptr_bytes` stays None (invention of ownership is
            the trap); fully-unknown states exactly the honest sentence. Fixtures verified through `format_bytes` first (one
            decimal -> `177.0 GB`).
            Suite: module 5 OK `Ran 5 tests in 0.003s`; whole `Ran 331 tests in 25.833s` `OK` exit 0 zero failures/skips
            (326 -> 331). Files: sculptr/bridge.py, sculptr/ui_helpers.py, tests/test_ui_storage_words.py (new).
            BOUNDARY: the bridge answers only the OS capacity; owned bytes still come only from an engine measurement, and no
            tree scan runs on the UI's hot path.
      - [x] T-048q Manual cleanup tier was a silent no-op -- CLOSED 2026-11-23 03:28 (ROOT CAUSE + real fix):
            ROOT CAUSE: `storage.apply_cleanup` skipped every candidate whose `tier != "automatic"`, while `Clean up now` asks
            for the manual tier. The live manual plan measured 38,768 files / 13.66 GB, so the button removed NOTHING while
            the card promised those bytes and answered `Cleanup removed 0 file(s)`. Two symptoms, one cause: the reader could
            not act on a preview at all.
            FIX at the tier boundary (not the downloader): `apply_cleanup(plan, log, *, confirm=True, tiers=("automatic",))`
            -- the tier the caller may act on is the CALLER's decision, and the default stays automatic, so the startup pass
            and every existing apply case keep their exact behaviour. `daemon._storage_cleanup` passes
            `tiers=("automatic","manual")` only for a manual request, which the protocol already refuses without
            `user_confirmed is True` -> the manual kinds can only go after the user clicked and the card showed the bytes.
            TESTS (new coverage, nothing weakened): `test_the_manual_tier_reclaims_a_duplicate_never_the_installed_final` --
            pinned installed final `hunyuan3d-dit-v2-1/model.fp16.ckpt` (old mtime) + its `.staged` duplicate of the same
            size: the manual plan names ONLY the duplicate; an apply that does not grant the manual tier removes 0 and leaves
            it; the granted apply removes exactly 1 file / 4096 bytes and the installed final survives (the age-only rule
            would have deleted a verified artifact). New `ManualCleanupAct` drives the REAL engine 3 ways: manual preview
            -> one `storage_cleanup_preview` event >= 4096 bytes, both files intact; manual apply with `user_confirmed`
            -> `storage_cleanup_applied` files=1 bytes=4096, duplicate gone, final intact; the same request TWICE -> exactly
            one applied event (idempotence, the brief's claim). Fixture spelling came from CATALOG rules, which is why the
            first attempt FAILED (an unpinned final classifies `foreign`, and a foreign file can never be a duplicate).
            Suite: module 24 OK `Ran 24 tests in 0.676s`; whole `Ran 335 tests in 25.880s` `OK` exit 0 zero failures/skips
            (331 -> 335). Files: sculptr/engine/storage.py, sculptr/engine/daemon.py, tests/test_download_architecture_recovery.py.
            BOUNDARY: startup stays automatic-tier-only; the manual kinds need the confirmation three times over (protocol
            refusal + card confirmation + engine `confirm`). LIVE proof left to the user: pressing Clean up now on their
            store (13.66 GB manual plan) -- not mine to run, it deletes the user's rebuildable files.
      - [x] T-048r A retired transfer identity held the Folder gate busy forever -- CLOSED 2026-11-23 03:40:
            LIVE (`probe_live_busy_gate.py`, real 200 archived job states + 9 durable records merged, asks
            `ui_helpers.has_active_jobs`): gate said BUSY with ZERO jobs in progress. The only driver was
            `transfer_busy` on `t-21256f87f92b...` -- a `retrying` record of an identity the pins had replaced
            (not among the 5 current ids). Panel: `Download running. Pause or cancel it before changing the
            folder.` with nothing running, Change Folder greyed, and NO card that could pause or cancel it
            (the cards already refuse a retired identity) -> no way out. Two layers disagreed: cards used the
            identity authority, the gate did not.
            FIX (one authority, stamped where records are read): `BridgeClient.transfer_records()` stamps every
            record copy with `superseded` (transfer_id not in the current ids its own `_current_transfer_ids`
            computed) -- the record stays in `transfers` for diagnostics, it only says which identity it is.
            `transfer_busy` returns False for a stamped-retired record and keeps the OLD reading when the key
            is absent (no knowledge = conservative). Asymmetric rule preserved: a CURRENT `retrying` record
            still holds the gate.
            TESTS in the module that owns the boolean (`tests/test_ui_folder_busy_gate.py` 5 -> 8): the live
            shape (terminal job rows + stamped-retired `retrying`) frees the gate; a current-identity `retrying`
            still holds it; a record without identity knowledge keeps the busy reading. Existing set-pinning
            cases untouched.
            Suite: module 8 OK `Ran 8 tests in 0.000s`; whole `Ran 338 tests in 25.826s` `OK` exit 0 zero
            failures/skips (335 -> 338). Files: sculptr/bridge.py, sculptr/ui_helpers.py, tests/test_ui_folder_busy_gate.py.
            BOUNDARY: retired records still live in the snapshot for diagnostics; the flag names them, nothing
            filters them. Live re-read after the fix: `gate_says_busy: false`, `in_progress_jobs: []`,
            `busy_transfers: []`.
      - [x] T-048s Panel poll cost on a grown job archive -- CLOSED 2026-11-23 03:50 (measured, no defect):
            LIVE (`probe_poll_cost.py`, real store, no session): a poll costs 0.1 ms warm (the bridge returns
            `_empty_snapshot()` while `_session is None`, so the 200 archived states are not read at all).
            SYNTHETIC (`probe_poll_cost_session.py`: session + 200 archived states, no user files): first poll
            926.6 ms cold (import/json warm-up), warm median 7.1 ms, worst 7.4 ms against a 500 ms poll budget
            = 1.4% of the budget at 200 states. Decision: leave `_read_archive()` unbounded -- history stays for
            diagnostics, the read is linear and cheap at the sizes the store really grows to, and bounding it
            would risk the settled-record rule that reads archived rows. Nothing changed.
      - [x] T-048t Card header printed the state word twice on the live store -- CLOSED 2026-11-23 03:57:
            LIVE (`probe_live_tab_boxes.py` draws the real `SCULPTR_PT_models` over the real bridge snapshot with
            the harness layout recorder): 5 boxes -- 4 catalog models + exactly 1 Runner card, 71 vertical units,
            no Downloads collection; words printed `Installed: Installed` for all four installed models. The
            stutter came from `ui_helpers.status_label` joining the engine's own message onto the state word.
            FIX (one helper, presentation only): compare the detail against the BARE state word, not the decorated
            label, so `Installed: Installed` -> `Installed` while `Downloading (50%)` keeps its suffix and a
            detail that adds information (`Paused by the user ...`) still joins.
            TESTS (new module `tests/test_ui_state_words.py` 3 cases): repeated state stated once incl.
            punctuation/case; a differing detail still joined; the progress suffix survives a collapsed phase.
            Suite: module 3 OK `Ran 3 tests in 0.000s`; whole `Ran 341 tests in 25.921s` `OK` exit 0 zero
            failures/skips (338 -> 341). Files: sculptr/ui_helpers.py, tests/test_ui_state_words.py.
            BOUNDARY: presentation only -- no state, job or transfer reading touched; live re-read after the fix
            keeps 5 boxes / 71 units and `contradictions: {}`.

      - [x] T-048u Controls proven off the real journals (no defect) -- CLOSED 2026-11-23 04:07:
            THE PATH A RESTART TAKES, not a fixture: journals written through the journal API in a synthetic store ->
            `BridgeClient._empty_snapshot()` -> the real `SCULPTR_PT_models` drawer with the harness layout recorder
            (`probe_paused_journal_live.py`, three states in one store, one frame). Answers: paused card offers
            `sculptr.resume_transfer` + Check + Discard and NO Pause (a Pause on stopped work does nothing); failed
            card offers Retry (a model action) + Check + Discard with no engine running; a record left `active` by a
            dead engine keeps Cancel + Pause + Check + Discard and the folder gate stays BUSY (the user still wants
            those bytes); not-downloaded offers Download + Check. Headline word for the paused card:
            `Paused — resume when ready: Paused by the probe` (joined once). Geometry constant in every frame:
            5 boxes / 5 actions rows / 5 progress rows = four catalog models + exactly one Runner card. No defect found
            on that path, so no source change -- recorded as evidence.
            PINNED (new module `tests/test_ui_controls_from_journals.py` 3 cases): Resume-and-never-Pause for paused
            (gate free, 5/5/5); Cancel-and-Pause and folder held for an active record of a dead engine; Retry and
            folder free for failed (5/5/5). Module `Ran 3 tests in 0.097s` OK; suite `Ran 344 tests in 26.343s` OK exit 0
            zero failures/skips (341 -> 344). Files: tests/test_ui_controls_from_journals.py only.
            BOUNDARY: the probe store is synthetic (`tempfile`), the user's journals untouched; the claim is about the
            DURABLE record, which is all a restarted session has.

      - [x] T-048v The Runner card ignored a durable paused runner transfer and offered a fresh install -- CLOSED 2026-11-23 04:20:
            LIVE PATH (`probe_runner_journal_live.py`: synthetic store, runner channel journals through the journal API, state
            `paused`, no engine, no job row): record is CURRENT (`current_ids.runner = t-cd8d884f...`) and `transfer_states.runner
            = "paused"`, yet the card read `Not Downloaded` with ONE `sculptr.runtime_action` -- the fresh `Download & Install
            Runner`. ROOT CAUSE: `_runner_view` derived the transaction only from job rows (`_runner_job` scans `iter_jobs`); a
            dead session plus a scene reload leaves none, and unlike the model cards the Runner card never read the durable
            transfer record. That is "a resumed or repaired job must not restart from zero" failing purely disk -> card.
            FIX (state before presentation): `_runner_record_job()` reads the CURRENT runner record and, only while its state is
            still active/resumable, derives the card's transaction -- status, the engine's own message/phase/error_code, the
            transfer identity, and the bytes its file OFFSETS credit (`completed_bytes = sum(offsets)`, `total_bytes = sum(sizes)`);
            `_runner_view` does `job = _runner_job(settings) or _runner_record_job()`. Settled (`installed`/`discarded`) and failed
            records return {} so the installed/disk branches still answer. Key-name lesson: `transfer_progress` reads
            `completed_bytes`/`total_bytes`, NOT `bytes_done`/`bytes_total` -- the first draft left the bar empty.
            PROOF: paused journal draws `Paused — resume when ready: Paused mid-artifact by the probe` with TWO presses (Resume +
            Retry), geometry 5 boxes / 5 actions / 5 progress; live installed store UNCHANGED (`Installed · Runner version runner-1-2026-11
            · 12 pinned artifacts verified · 5.14 GB · 2 of 2 workers healthy`, bar 1.0, units box,row,row,row,row,progress,actions),
            model rows installed/installed `contradictions: {}`, gate false / [] / [].
            TESTS: 2 new cases `DurableRecordTruth` in `tests/test_ui_installed_truth.py` (module 10 OK `Ran 10 tests in 0.048s`;
            suite `Ran 346 tests in 25.843s` OK exit 0 zero failures/skips, 344 -> 346). Honest-pin lesson: Retry legitimately
            reopens the same intent with action `install`, so the claim pins the press TEXT (`Download & Install Runner` absent),
            not the action word. Files: sculptr/ui.py, tests/test_ui_installed_truth.py.
            BOUNDARY: the record-derived transaction exists only while the transfer can still advance; a settled record never
            offers resume/cancel and the card falls back to what the disk proves.

      - [x] T-048w A dead engine's `retrying` runner record offered a Cancel that could name no job -- CLOSED 2026-11-23 04:35:
            PROBE (`probe_runner_retrying_card.py`: synthetic store, runner journals through the journal API, record
            `retrying` + `resume_stalled`, no engine, no job row): presses were `Cancel` with an EMPTY job_id + `Details`
            -- a Cancel names a job, so the reader had a control that cannot act and no way back. Cause: T-048v's
            `_runner_record_job()` now supplies a `retrying` status, which sits in `IN_PROGRESS_STATUSES`, so the card
            took the in-flight branch.
            FIX (one flag in `_runner_view`): `job = _runner_job(settings)`; `record_only = not job`; `job = job or
            _runner_record_job()`; the in-flight branch applies the interrupted press set when
            `status not in IN_PROGRESS_STATUSES or record_only` -> `Resume` + `Retry`, both `sculptr.runtime_action`,
            both reopening the same intent journal. Same dead-engine rule the bridge uses when it clears `_pending`.
            PROOF: presses now `Resume` + `Retry`, no Cancel; headline, artifact (`Artifact 1 of 12 · uv package manager
            0.13.9`), detail, reason and the 0 B / 5.14 GB bar unchanged. Live installed store untouched: `Installed ·
            Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB · 2 of 2 workers healthy`, bar 1.0,
            presses `Repair, Update, Uninstall`, units `box,row,row,row,row,progress,actions`; tab 5 boxes / 71 units;
            model rows installed/installed, `contradictions: {}`.
            TEST: 1 new `DurableRecordTruth` case (press texts exactly Resume/Retry, no Cancel, bar 0.25 = only the
            record's 1.25 GB of 5 GB offset). Module 11 OK `Ran 11 tests in 0.048s`; suite `Ran 347 tests in 24.749s`
            OK exit 0 zero failures/skips (346 -> 347). Files: sculptr/ui.py, tests/test_ui_installed_truth.py.
            BOUNDARY: only the presses change for a record-derived transaction; the words and the bar keep whatever the
            record credits, and a live session job row still offers Cancel because it can name the job.

      - [x] T-048x Resumed runner install must keep its committed bytes -- CLOSED 2026-11-23 04:47 (test strengthened):
            STRENGTHENED `tests/test_engine_runner_resume.py` `Routing.test_a_second_engine_resumes_the_same_runner_transfer`
            (store whose interrupted install committed 1_000 + 2_000 across two artifacts; two sweeps by two engines):
            after the resume the durable record still credits the offsets (`sum(offsets) >= 3_000` -- the second engine does
            not restart the transaction from zero), and the resumed command's payload keys are exactly `{"profiles"}` --
            provisioning names the worker set, never a fresh byte payload. Existing pins kept: same `transfer_id`, action
            `runtime_install`, a different `job_id` from the first sweep. Assertions ADDED only; nothing weakened or deleted.
            HONEST CORRECTION: the first draft asserted `payload` absent and FAILED (`'payload' unexpectedly found in {...
            'payload': {'profiles': ['hunyuan','hi3d']}, 'resumed_from': 'paused'}`) -- not a defect, the runner channel
            legitimately names the workers it provisions (the model channel carries no payload). The honest pin is the
            payload's KEY SET. Claim fixed, code untouched.
            VERIFICATION: module 11 OK `Ran 11 tests in 1.076s`; suite `Ran 347 tests in 26.073s` OK exit 0 zero failures/skips
            (count unchanged, an existing case grew its assertions). Files: tests/test_engine_runner_resume.py.

      - [x] T-048y Ownership of bytes must not move with the engine's liveness -- CLOSED 2026-11-23 04:42:
            NEW CASE `tests/test_download_architecture_recovery.py` `StorageAccounting.test_the_ownership_line_does_not_move_with_the_engines_liveness`:
            one temp store, two CATALOG models (one `installed`, one `paused`) whose nested pinned files (`target_prefix` + `files[].path`
            spelling) really exist on disk; `scan` over `merged_records(engine_alive=True)` and over `engine_alive=False` must agree on
            `sculptr_bytes`, `foreign_bytes`, and every category's bytes. A state a dead engine reconciles differently cannot re-attribute
            bytes, so the panel's storage line cannot change because the engine went away.
            DISK AUDIT REFRESHED on the live store (`probe_disk_refresh.py`, pure read): total 56,568,386,632 / deduped 56,454,731,519 /
            SculptR-owned 56,454,731,519 / foreign 0 (identical under both liveness readings); shared 113,655,113 B over 276 paths; counts
            model_weights 56, runner_environments 41,011, runner_artifacts 12, package_cache 34,396, staged_payloads 7, extracted_staging
            5,022, abandoned+resumable 0, journals 216, logs 3, outputs 2, control_state 23; volume 1,022,607,298,560 total, 195,491,110,912
            free. Drift vs the post-cleanup measurement: tree +615 B (journal/log writes only, no artifact moved), volume free -220,446,720 B
            (other applications, not SculptR). Automatic plan 0 files => startup cleanup idempotent; manual plan 38,768 files / 13,659,954,982 B
            unchanged and NOT applied (the user's click).
            PROBE PITFALL RECORDED: the first draft passed NO records and printed `foreign 13,382,832,696` -- that is `scan`'s documented
            conservative mode (no journals => unnamed finals land in `foreign`, partials credited to `resumable_partials`), not a defect; probe
            fixed, code untouched.
            VERIFICATION: module 25 OK `Ran 25 tests in 0.739s` (24 -> 25); suite 347 -> 348 OK `Ran 348 tests in 25.904s` exit 0 zero
            failures/skips. Files: tests/test_download_architecture_recovery.py + unsloth-tmp probe; no add-on source changed.

      - [x] T-048z A status transition must not grow the frame -- CLOSED 2026-11-23 04:47 (measured over a full state walk):
            NEW CASE `tests/test_ui_controls_from_journals.py` `JournalDrivenControls.test_no_status_transition_adds_a_vertical_block_to_any_card`:
            baseline frame = a synthetic models root with NO journals at all (every model Not Downloaded + one Runner card); the model `hunyuan`
            is then driven through every state the engine can be in -- queued, active, retrying, waiting, verifying, paused, installed, failed,
            and discarded separately -- and each frame's VERTICAL signature (harness `_vertical`: box, row, actions row, progress bar) must equal
            the baseline's. Controls and `actions.column()` may change width inside one row; height may not change.
            PITFALL RECORDED: the first draft compared the WHOLE unit sequence and failed (`First differing element 14: 'column' != 'box'`) -- a
            state change legitimately adds a horizontal column for Pause in the same actions row. Not a reflow; the honest claim is the vertical
            signature, which is what the compactness acceptance item is about. Claim fixed before any code was touched.
            VERIFICATION: module 4 OK `Ran 4 tests in 0.312s`; suite 348 -> 349 OK `Ran 349 tests in 26.443s` exit 0 zero failures/skips.
            Files: tests/test_ui_controls_from_journals.py; no add-on source changed (live UI readings from prior rounds still hold).

      - [x] T-049a A cleanup that had nothing to free must not read as freeing bytes -- CLOSED 2026-11-23 04:52:
            DEFECT: an apply request whose plan held nothing printed `Last cleanup: applied, <date>, 0 B freed` -- it claims work that was
            never there to do and reads as a change to the disk (the reader pressed Clean up now on a store with nothing to reclaim).
            ENGINE VERIFIED HONEST FIRST: `daemon._storage_cleanup` apply writes phase `applied` with `completed_bytes =
            applied["removed_bytes"]` and `total_bytes = plan["reclaimable_bytes"]`, so both zeros are the truth; `daemon._startup_storage_cleanup`
            writes NO job row (log events only), which is why the live row still reads the user's preview. Presentation was the lying layer.
            FIX (`ui._cleanup_report`, applied chain): planned & removed>=planned => `X freed`; planned => `removed of planned freed`;
            removed => `X freed`; neither => `nothing to reclaim`.
            PITFALL: first draft added `elif phase == "applied" and removed == 0 and planned == 0` after the preview elif -- unreachable, the
            `if phase == "applied":` block already owns that phase; the case failed `False is not true : a cleanup with nothing to free stated
            bytes instead of its own fact`. Branch moved inside the applied chain, claim unchanged.
            TEST (`tests/test_ui_card_geometry.py` `_EngineBlock.test_a_cleanup_that_freed_everything_and_one_that_had_nothing_say_their_own_words`):
            whole apply (removed == planned == 13,659,954,982) states `12.7 GB freed` and is never stated as partial (`of ... freed` absent);
            empty apply states `nothing to reclaim`, never `0 B freed`; both frames keep the idle vertical signature and stay labelled
            `Last cleanup:`.
            LIVE AFTER THE SOURCE CHANGE: cleanup row unchanged `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB reclaimable`; tabs folder
            0/27, models 5 boxes / 71 units, license 0/5; Blender 5.2 batch `classes: 31 panels_in_ui: 8 failures: 0`.
            VERIFICATION: module 8 OK `Ran 8 tests in 0.031s`; suite 349 -> 350 OK `Ran 350 tests in 26.136s` exit 0 zero failures/skips.
            Files: sculptr/ui.py, tests/test_ui_card_geometry.py.

      - [x] T-049b The cleanup slot's "newest request" selection must be type-safe -- CLOSED 2026-11-23 04:58:
            EVIDENCE FIRST (no invented defect): `probe_updated_at_shapes.py` => all 200 live job rows carry `updated_at` as FLOAT epoch;
            `probe_cleanup_slot_order.py` => exactly ONE `storage_cleanup` row (`live-preview-1.json`, preview, total_bytes 13,659,954,982,
            updated_at 1795390253.8236492). Nothing mis-orders live today. The fragility is the selection itself: the loop compared
            `str(updated_at)` lexically, and `_cleanup_stamp` already carries a non-numeric fallback (`str(value)[:16]`), so the reader knows
            stamps can come back as text. Lexically `"9876543210"` sorts AFTER `"1795390400.5"` -- an older cleanup would answer for a newer
            one, and the slot's only claim is naming the newest.
            FIX (`ui._cleanup_report` selection): key = `(1, float(when), "")` when the stamp parses as a number, else `(0, 0.0, str(when))` --
            numbers order by VALUE, text orders after them and lexically among itself; the raw value stays in `stamp_value` for `_cleanup_stamp`.
            No behaviour change for the live all-float shape, so this is a correctness fix, not a cosmetic rewrite.
            TEST (`tests/test_ui_card_geometry.py` `_EngineBlock.test_the_slot_names_the_newest_cleanup_even_when_the_stamps_differ_in_type`):
            older preview float epoch 1_795_390_400.5 + NEWER apply whose epoch came back as TEXT "1795390500" => the slot must print
            `Last cleanup: applied` with `12.7 GB freed`, must NOT print `reclaimable`, and the section's vertical signature stays identical.
            LIVE AFTER THE CHANGE: cleanup row unchanged `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB reclaimable`; tabs folder 0/27,
            models 5 boxes / 71 units, license 0/5; Blender 5.2 batch `classes: 31 panels_in_ui: 8 failures: 0`.
            VERIFICATION: module 9 OK `Ran 9 tests in 0.034s`; suite 350 -> 351 OK `Ran 351 tests in 26.417s` exit 0 zero failures/skips.
            Files: sculptr/ui.py, tests/test_ui_card_geometry.py.

      - [x] T-049c Cleanup concurrency proven; `live_transfer_ids` honours both id spellings -- CLOSED 2026-11-23 05:03:
            GAP FOUND BY GREP: zero pins anywhere for `live_transfer_ids` / `provisioning_running` -- the guard rails that make cleanup
            concurrency-safe ("verify no live process owns a file") were untested.
            DEFECT FOUND WHILE PINNING: `plan_cleanup(live_transfer_ids=...)` is documented as transfer ids, but `_blocked_stores` addresses a
            store by the MODEL its payload belongs to (`RUNNER_MODEL_ID in live_transfer_ids`, `model_id in live_transfer_ids`). A caller that
            holds a job -- which knows the job's transfer id -- would leave its own store open for removal. Grep proved NO production caller
            passes the parameter today, so this is an API-honesty defect, not a live mis-removal; the honest fix honours both spellings rather
            than renaming a promise away.
            FIX (`sculptr/engine/storage.py` `plan_cleanup`): `live` extended with the model ids of records whose `transfer_id` is in `live` --
            mapping from the records themselves, never a guess; an id that matches nothing blocks nothing. Docstring states both spellings.
            TEST (`tests/test_download_architecture_recovery.py` `IdentityRules.test_an_install_in_flight_blocks_its_store_even_when_the_record_reads_finished`):
            runner store with an old abandoned part (2048 B) whose durable record already reads `failed` (inactive, normally reclaimable). No
            gate => 1 file / 2048 B; `provisioning_running=True` => 0 files and the part stays on disk; `live_transfer_ids={transfer_id(RUNNER_MODEL_ID, entries)}`
            => 0 files and the part stays on disk. The blocked reading beats the reclaimable one, and the same bytes stay reclaimable once nothing
            runs.
            LIVE AFTER THE STORAGE CHANGE (pure read): unchanged -- total 56,568,386,632, deduped 56,454,731,519, SculptR-owned 56,454,731,519,
            foreign 0, shared 113,655,113 B / 276 paths, automatic plan 0 files / 0 bytes (startup cleanup still idempotent), manual plan 38,768
            files / 13,659,954,982 B NOT applied, volume free 195,413,954,560. Blender batch `classes: 31 panels_in_ui: 8 failures: 0`.
            VERIFICATION: module 26 OK `Ran 26 tests in 0.775s`; suite 351 -> 352 OK `Ran 352 tests in 26.360s` exit 0 zero failures/skips.
            Files: sculptr/engine/storage.py, tests/test_download_architecture_recovery.py.

      - [x] T-050a GUI icon defect from the human's Blender session -- an icon name this build lacks aborted the Models tab -- CLOSED 2026-11-23 15:02:
            HUMAN EVIDENCE: `TypeError: UILayout.operator(): error with keyword argument "icon" - enum "WRENCH" not found in (...)` at `ui.py` line 853
            inside `_draw_runner_card`, reached from line 1250 in the Models panel's `draw`. Traceback line numbers match the repository's `ui.py`
            exactly, so the running copy is the repository build and the defect is real, not a stale copy.
            ROOT CAUSE: the installed-state Runner card's Repair press handed Blender `WRENCH`, a glyph this build's icon enum does not name (the
            enum printed 900 names, none a wrench). `operator()` raises inside `draw()`, and a raise anywhere in a panel's `draw` aborts that panel
            -- the Models tab stopped drawing after the Runner card with nothing on screen naming a cause. Presentation only: no state, job, or
            download was involved.
            FIX (`sculptr/ui.py`, installed-runner presses): Repair hands `TOOL_SETTINGS`, present in this build's enum; Update keeps `FILE_REFRESH`,
            Uninstall keeps `TRASH`. Whole-UI audit -- every `icon=` keyword constant in `ui.py`, `ui_helpers.py`, `properties.py`, the third slot
            of each press tuple that names an operator, and the `STATE_ICONS` table -- found `WRENCH` as the ONLY unaccepted name; the other 22
            glyphs draw.
            TEST (1 new case, `tests/test_ui_transfer_controls.py` `test_the_drawn_icons_are_names_this_blender_accepts`): AST-collects the icon slots
            the UI hands Blender and asserts none falls outside `ICON_NAMES_ACCEPTED`, the names each drawn without error in Blender 5.2.3 (hash
            e13b728c6880); also pins that no UI module asks for the rejected glyph again. Honest limitation recorded: the accepted set is the add-on's
            own glyphs verified against this build, not Blender's whole 900-name enum, so a future glyph needs the same re-check.
            FIRST-DRAFT FAILURE: my own code comment in `ui.py` spelled the rejected name, so the anti-pin matched its own comment; the comment was
            reworded and the membership check passed on the first run (no unexpected icons).
            VERIFICATION: module 5 OK `Ran 5 tests in 0.097s`; suite 352 -> 353 OK `Ran 353 tests in 26.875s` exit 0 zero failures/skips.
            Files: sculptr/ui.py, tests/test_ui_transfer_controls.py.
            INSTALL STATE FOR THE HUMAN: `...\5.2\extensions\user_default\sculptr` now matches the repository on 21 of 22 .py files, but `ui.py`
            still carries the pre-fix digest (installed `c0a464fe...`, repository `6841c097...`), so the copy step must run again before re-testing.
            No weights, runner environments, or download data are touched by that copy (models live under `...\5.2\datafiles\sculptr\models`).

- [x] T-047b ATOMIC journal migration -- CLOSED 16:58 (session 2026-11-20-b6nq): `transfers.scrub_persisted_authority`
      + the `daemon.run()` pass + `tests/test_journal_migration.py` 16 cases, committed `58a1062`; see the Done
      entry below for the exact scope and verification.
- [x] T-047c Reconcile the hunyuan backend against the verified upstream API -- CLOSED 17:57 (session
      2026-11-20-b6nq): committed `f9b0f6f` (3 files); full suite `Ran 200 tests in 23.676s` OK, exit 0;
      see the Done entry below for the fixture-vs-defect call, the verified upstream shapes and the pins.
- [x] T-047d Extension re-sync + daemon restart + live journal verification -- CLOSED 01:57 (session
      2026-11-21-wq4c): the installed tree was mirrored from the repo (22 files, hash-pairwise equal, both
      `__pycache__` trees cleared), the engine was restarted on the synced code (pid 17448, session
      `1b200a8435df148e0ac9959324d4b7b9`), and the live log proves the migration: `authority_scrubbed
      files=2 keys=6` (the two runner records, three deprecated keys each), no removed value anywhere in
      the log, and the four records that no longer carry the keys were not rewritten at all. The
      orphaned-transfer rule is settled by code, not by a decision note: `hub.download` now refuses to
      credit a complete staged copy unless its pinned digest matches, so an interrupted transfer's bytes
      cannot become a later transfer's credit (commit `97e1909`, `tests/test_hub_staged_identity.py`).
      See the Done entry below for the live numbers and the two faults this proved.
- [x] T-047e1 Provisioning integrity -- the two confirmed provisioning failures of T-047e -- CLOSED 07:25
      (session 2026-11-21-7fqk): commits `84c8649` (manifest pins), `23420a5` (engine/runtime_setup.py
      container integrity, credit honesty, repository-root member base), `00b8a59` (tests). Measured by
      streaming the three pinned codeload routes on 2026-11-21 (Hi3DGen twice, identical bytes/digest/etag
      both times): 41 828 375 / 154 420 177 / 80 170 129 bytes with sha256 5a5b8e87…e5b4111 / c26df801…8b5732b6
      / 52b7c964…9a697b2c; all six archive entries (three per platform) carry the measured length AND the
      measured digest, `verified=False` kept because upstream published neither value. `artifact_without_length`
      is gone for these artifacts. A container that cannot be read to its end, or whose payload disagrees with
      the pinned length, is refused BEFORE any tree is written, its credit is dropped
      (`installed=False verified=False staged=False`), the durable record goes `retrying` /
      `phase=artifact_corrupt` / `error_code=artifact_corrupt` with the reason, the payload bytes stay on disk,
      and provisioning refuses `artifact_corrupt` before building any environment. `verified` is credited only
      where a digest was pinned and checked. The repository-wrapper directory every real tarball carries
      (`<repo>-<revision>/`) is resolved by `_member_base`, so the pinned adapter code installs from real
      archives. VERIFIED with real bytes into a scratch root: all three fetched at the pinned lengths with
      matching digests, 599 and 227 files extracted, 63 files installed into a scratch site-packages, and the
      OLD short pin replayed on the real Hi3DGen bytes refused with no tree written. Full suite `Ran 267 tests
      in 24.8s` `OK`. Live store untouched by this session (read-only read-back), see the T-047e note below.
- [ ] T-047e Live runner installation + CUDA inference validation (needs network; this
      sandbox blocks DNS with `os error 11003` -- a detached engine child does have it, which is how the
      2026-11-21 run below got real bytes). Proven live, none of it may be papered over:
      1. CLOSED 07:25 by T-047e1 (pins + refusal rule): `codeload.github.com/<repo>/tar.gz/<rev>` publishes NO `Content-Length` (HEAD on all three
         archive routes returns 200 with `length: null`, `content_type: application/x-gzip`), so
         `announce_size` yields None for the two new `kind="source_archive"` artifacts and provisioning
         refuses with `artifact_without_length`; the hunyuan profile stays unavailable. Re-measure by
         streaming the pinned route and pin the measured length with `verified=False`, or drop the
         archive artifacts -- a git archive route can never carry a digest, so `size=None` +
         `verified=False` is not a placeholder, it is an artifact that cannot be transferred.
      2. CLOSED 07:25 by T-047e1 (re-pinned to 41 828 375 + container check + credit drop): `adapters/hi3dgen` is credited (`installed: true`, `offset: 20802027`, `verified: false`) against
         the pinned `size=20802027`, which is SHORT of the real archive: the transfer stopped at the
         pinned length, so `_extract_tar` raises `EOFError: Compressed file ended before the end-of-stream
         marker was reached` and every resume re-extracts the same truncated bytes (`job_crashed` again).
         Re-pin the measured length, and stop crediting an archive that no digest can verify.
      3. Identity cost of the moved manifest: the runner store now holds 5.35 GB across 3 949 files -- the
         old identity's 2.60 GB plus the new identity's re-fetched 2.60 GB. Nothing was deleted, and no
         bytes were reused across identities; the two records `t-bbcf089e…` (10 files, `state=retrying`,
         `phase=stalled`, `error_code=resume_stalled`, backoff 30/60/120 s) and `t-21256f87…` (12 files,
         `state=active`) both read 2 596 950 983 of 5 263 473 541 bytes because the file SETS are the same
         sizes, not because credit was shared. Expect a Discard of the orphan in the UI, or let the new
         transfer own the work; either way state which record the bytes belong to.
      4. 2026-11-21 07:20 VERIFIED (read-only read-back of the live store): the corrected manifest moved
         the runner identity a SECOND time -- `transfer_id = t-cd8d884f0db763d54b2187018255b390`, no record
         yet. Both old runner records keep their bytes and still credit `adapters/hi3dgen`
         installed=True verified=True at 20 802 027 bytes, which is NOT the new pin's 41 828 375
         (`matches_new_pin=False`); the two Hunyuan archive payloads are absent live; `adapters/hi3dgen.unpacked`
         exists but is EMPTY with no completion marker; `envs` and `runner/state.json` are absent, so the
         runner never claimed ready and no adapter marker exists anywhere live. The stale credit is
         unreachable from provisioning (it derives the id from the CURRENT manifest) and nothing was deleted.
      5. DONE 10:16 (session 2026-11-21-7fqk): provisioning ran LIVE on the current identity
         `t-cd8d884f0db763d54b2187018255b390` to the health phase. Fixes, each measured and committed:
         `685314b` the runner channel feeds the documented restart-from-zero rule (`resume_supported=False`
         recorded, `clean_restart` at `adapters/hunyuan3d-2.1` offset 62 914 560); `c59b8e5` promotion is pin-
         checked, so the 20 802 027-byte hi3dgen payload an older identity left at that path is replaced by the
         pin-proven 41 828 375-byte copy (`stale_payload_replaced`) and never credited; `9d9adc5` the child
         environment carries the OS's own location variables (system libraries + user home, under the OS's
         spelling; PATH/PYTHONPATH/VIRTUAL_ENV/PYTHONHOME stay out); `fe4857e` `daemon._runtime` reads the
         per-profile verdicts from `result["health"]` (it had read provision's run summary, and a tuple has no
         `.get`); `50e3466` the adapter code installs into the environment's OWN `Lib/site-packages` (`_site_of`
         -- `<env>/site-packages` is a directory no launcher reads) and the probes stop crashing
         (`PackageNotFoundError`, the xformers binding); `4bc1070` the xformers probe asks attention on the
         device the pinned ops support. Real bytes landed: all three archives at the measured lengths and
         digests with completion markers, uv 15 567 875 + CPython 3.10.21 39 567 674 reused from a proven stage,
         the pinned wheels installed, both environments built, the pinned geometry code copied into
         `Lib/site-packages`.
      6. CLOSED 22:36 (session 2026-11-21-7fqk); the 10:16 diagnosis was WRONG on the spconv half:
         (a) hi3d spconv -- the wheel carries its core. `spconv_cu124-2.3.7` RECORD (108 entries) owns
         `spconv/core_cc.cp310-win_amd64.pyd`; the 2.x public API is `spconv.pytorch` (`import spconv.pytorch
         as spconv` answers SparseConvTensor, SubMConv3d, SparseConv3d, SparseInverseConv3d) and 2.3.7
         renamed the feature buffer to `features`. The HEALTH PROBE was the lie, not the pin. It now runs
         real CUDA: subm_shape [16,16], conv_shape [16,16], inverse_shape [16,8], dense_shape [1,16,6,6,6];
         2.3.7 refuses pairing an inverse with a SubMConv3d output ("inverse conv can only be used with
         standard conv and pool ops"), so the probe pairs SparseConv3d -> SparseInverseConv3d. Verdict
         `spconv 2.3.7; torch 2.4.0+cu124`; no pin change, only runtime_setup.py (probe + child env).
         (b) hunyuan skimage -- real need, pinned only after verifying: uv installed `scikit-image==0.25.2`
         into the EXISTING hunyuan env (pulls imageio 2.38.0, lazy_loader 0.6, scipy 1.15.3, tifffile
         2025.5.10) and both adapter imports then answered hy3dshape.pipelines and hy3dgen.shapegen.__init__
         with resolved files. They first died inside `pymeshlab/__init__.py` line 9 (it rewrites
         os.environ['PATH'] -> KeyError 'PATH') under the strict probe child env; `_probe_environment()` adds
         PATH for probe children only (PYTHONHOME/PYTHONPATH/VIRTUAL_ENV stay out; install steps keep the
         stricter `_child_environment`, uv is absolute and proved without PATH).
         (c) `nvidia-ml-py==12.560.0` stays a wrong pin: the index offers no such version (uv: no solution
         found), 13.615.71 (current) resolved and installed in the cp310 hi3d env, and it stays optional.
      7. REAL health evidence on this machine, from the engine's own child probes: python 3.10.21, torch
         2.5.1+cu124 (hunyuan) / 2.4.0+cu124 (hi3d), CUDA 12.4 on `NVIDIA GeForce RTX 3080 Laptop GPU` with
         a real kernel (32 768 bytes allocated), pinned distributions present at their pinned versions (11
         hunyuan / 3 hi3d), xformers 0.0.27.post2 attention on CUDA (attention_shape [1,8,4,64]), both
         adapters importable. Probe children exit 0; `runner/state.json` per profile reads healthy=true with
         failed=[] (the driver's summary over those profiles is true; the file has no all-profiles key) and
         weights_downloaded=false, written by the health recheck path (runtime_setup.py:1747).
      8. CLOSED 15:44 (session 2026-11-22-w7p4): FIRST REAL Hunyuan 2.1 CUDA inference, shape only.
         Engine's own path end to end (bridge submit -> daemon._inference -> inference_runner launcher
         -> sculptr_hunyuan_backend.run_action -> hy3dshape pipeline at rev 82920d64), knobs seed 1234 /
         steps 24 / octree 256 / guidance 5.0 / num_chunks 8000 / device cuda / texture False, input a
         synthetic 384x384 RGBA silhouette this session drew (bbox (88,64,297,357), 24 665 opaque px).
         REAL measures: weights verified by hub.check_model installed=True over 8 022 078 964 B in 8.1 s
         (the 2 pinned digests re-hashed; the other 5 members have no pin, length only); download_model
         reconciled the CURRENT identity t-e2c6328e... to installed 8022078964/8022078964, zero bytes
         fetched (t-284ef2be... is a superseded identity for the same model_id -- never hand-edited);
         runtime_repair reused the existing environment and installed the new pin (new runner record
         t-4cd38612... installed 7/7 at 2 810 739 262; t-cd8d884f... stays installed 12/12, bytes kept);
         runtime_health "Runner health checks passed"; generate job b7ad5a0b... job_start ->
         inference_start -> inference_completed 146.2 s, no warning for it, GLB 5 106 072 B at
         models/.sculptr/outputs/t047h8888.../b7ad5a0b11cd4e8dbb0e66c4e1781885.glb; trimesh (pinned, in
         the runner env) reads 1 geometry, 141 814 vertices, 283 624 faces, watertight True, winding
         consistent True, volume 0.4576, euler 2, extent 1.56x1.99x1.57 -> nonempty closed genus-0 mesh.
         CUDA: instrumented pass through the SAME launcher entry point gives peak allocated 7 809 MiB /
         peak reserved 8 112 MiB, wall 596.3 s; driver peak during the engine run 16 030 MiB of 16 384.
         The card is shared with a foreign CUDA context (Strata PID 11684, 14 204 MiB) -- the contention
         is why the instrumented wall is 4x the engine run's; nothing was killed. Release proven: memory.used
         back to 14 204 MiB, compute apps = Strata only, no python process left, engine_exit bridge_stop
         interrupted=[]. Worker warnings kept verbatim: `using moe` x6,
         `PointCrossAttentionEncoder INFO: pc_sharpedge_size is zero`, FutureWarning on
         torch.backends.cuda.sdp_kernel(). Three defects fixed to get here (launcher arguments.env;
         staging-shadow checkpoint discovery; the percent= kwarg that made every worker failure read
         engine_error) plus timm==1.0.31 pinned from a measured ModuleNotFoundError.
         The suite (274 tests) is hermetic with canned transports and proves none of the live evidence.
       9. CLOSED 10:34 (session 2026-11-22-k3vq), the runner transfer now reports complete. The defect
          was bookkeeping only: credit is the SUM OF PER-FILE OFFSETS (transfers.py:606/665/685/692), and
          every reuse path proved bytes without moving any, so it left that file's offset at zero. Fixed
          where each proof happens, digest-gated, idempotent by construction (an offset, never a tally):
          `_credit_proven_file` (hub.py, called from the `stage_reuse` return, the `file_reuse` branch and
          the staged-digest branch of `download_model`, and from the wholly-installed `check_model` path)
          plus `RunnerInstaller._credit` at both promotion sites (runtime_setup.py:822 idempotent start and
          after the transport/`_promote` pair), each writing only the pinned length and only when it RAISES
          a lagging offset. `ReconciledClaim` proves the reconciliation the live record needed: the five
          files installed but counted zero are credited after `_promote` re-checks them against the pin, with
          nothing re-fetched, and a final file whose bytes disagree with the pin is refused
          (`artifact_not_staged`) and never counted. Provisioning then closes the record from the journal
          (`_close_transfer`, runtime_setup.py) once every entry is verified AND at its pinned length, so the
          transfer reaches `installed` and the sweep skips it. `daemon._runtime` closes the job as `completed`
          with the journal's counts. Measured live on this machine, twice: pass one (session f93cae55, job
          3ecd34ac) closed the record at state=installed error_code=None completed_bytes=5519090195=total
          with all 12 offsets at their pinned sizes and no artifact re-fetched, job `completed phase=installed
          bytes=5519090195/5519090195` after 105 s; pass two (session a5af6130, job 20398f5d, 75 s) shows
          `transfer_closed` again, ZERO `resume_stalled` lines for this record, `environment_reused` twice,
          one `adapter_unpack_only`, and `engine_exit reason=bridge_stop interrupted=[]`. Commits 816cd94
          (accounting + close, + tests) and dbe837c (job close). Suite `Ran 284 tests in 25.0s OK` (+10 new
          cases in tests/test_transfer_completion_accounting.py; tests/test_hub_staged_identity.py's zero-arg
          checkpoint placeholder had to take the writer's real three arguments). The six interrupted jobs
          named here (2fe6b7de, 2e6fe9de, 16ce9377, 5c524259/5c5242595fe74677b4bbebcae3259b5f,
          83be4e36/83be4e36b43a4397971728ea35c76c35, 96466f3c/96466f3c208f4536820c830f4a7c2151) are NOT
          this defect: every one reads status=paused phase=interrupted error_code=engine_interrupted with
          the message `Engine stopped (bridge_stop); saved bytes are resumable`, i.e. the driver's client
          lifetime ended mid-transaction -- engine lifecycle, and now a healthy transaction closes on its
          own instead of waiting for that (see item 11 for what this increment does NOT touch).
     10. Reuse answer for item 3, read from the code: a PyPI pin change does NOT move the runner identity
         at all -- journal_entries (runtime.py:271) carries artifact fields only, so t-cd8d884f0db763d54b2187018255b390
         is unchanged by scikit-image / nvidia-ml-py. Reuse across an identity that DOES move already exists
         and is exact SHA-256: hub.py:495 re-hashes a complete staged copy (stage_reuse only on a match,
         staged_identity_unproven otherwise) and _final_matches/file_reuse (hub.py:1251, file_digest at 1262)
         re-hash a final file; with no digest pinned nothing is credited and the file is transferred again.
         No partial or unverified byte is ever reused, so nothing new is needed.
      11. REPORTED, deliberately NOT touched this increment (each measured, none fixed):
          a. The orphan runner record `t-21256f87f92b594a0c89e54fe33a40c5` still sits short of its total and
             keeps logging `resume_stalled` (stalls=26, backoff 900 s) at every engine start; it belongs to a
             superseded manifest identity, so no provisioning pass will ever close it. The UI's Discard is the
             repair; nothing here deletes it.
          b. `daemon._record_pause` still writes the pause onto the wrong record for runner jobs, and the
             interrupted/paused job records carry `completed_bytes 0 / total_bytes 0`: the runner's transfer
             record lives inside `RunnerInstaller.provision`, which `_run_job` cannot see. Reporting gap, not
             credit loss -- the durable transfer record keeps its offsets.
          c. The reuse and health phases report `job_progress ... completed_bytes=0 total_bytes=0`
             (measured in both live passes above); the counts travel only in the closing write.
          d. bridge `resume_transfer` still submits `download_model model_id="runner"` and dies with
             `ValueError: Unknown model: runner` (catalog.py:226).
- [x] T-047f Adapter identity, found while reconciling T-047c -- CLOSED 23:58 (session 2026-11-20-h4jx):
      BOTH geometry implementations now live in one worker, selected by the catalog identity the generate
      command carries (`hunyuan` -> 2.1 `hy3dshape.pipelines`, `hunyuan_mv` -> 2.0 `hy3dgen.shapegen`);
      both code trees are provisioned into the ONE environment through the existing unified runner installer
      and installed into its own `site-packages`, so no second stack and no `sys.path` insert. The
      latent gate bug this exposed (`CKPT_EXTENSION` demanded `.safetensors` while the catalog pins
      `hunyuan3d-dit-v2-1/model.fp16.ckpt`) is fixed by an identity-driven weights name + `use_safetensors`.
      transformers re-pinned `4.46.0 -> 4.48.0` against the pinned revisions (recorded, see the Done entry);
      committed with this handoff; full suite `Ran 223 tests in 23.864s` `OK`. Queued after: T-047g, T-047d, T-047e.
- [ ] T-047g Health honesty for the pins, extended by T-047f (queued 23:58):
      1. `_SUPPORT_CODE` in `engine/runtime_setup.py` checks a hardcoded numpy/PIL/trimesh/hub list, so
         the pins `PROFILES["hunyuan"]` declares are installed but never proven present; make the probe
         verify the profile's OWN pinned set (the hi3d profile already demands `huggingface_hub` for a
         stack that never pinned it -- that half is a false claim, not a gap).
      2. The transformers decision must be PROVEN at import time, not assumed: at the pinned revisions
         2.0's `setup.py` declares the floor `transformers>=4.48.0` while 2.1's `requirements.txt` ships
         the tested pin `transformers==4.46.0`; the stack keeps the floor (one env cannot carry two
         builds, and a floor is a requirement while an exact pin is only what upstream was released
         against), so the health pass must import `hy3dshape.pipelines` (2.1's real module graph,
         conditioner included) at 4.48 and refuse if it fails. Same rule for 2.0's `hy3dgen.shapegen`.
      3. Neither pinned revision declares Pillow at all (2.0's `requirements.txt` has no Pillow line,
         2.1's geometry-only `hy3dshape/hy3dshape/requirements.txt` is unpinned), yet `pipelines.py` in
         both does `from PIL import Image` -- Pillow stays pinned from the verified import graph, and
         that is what the probe must prove. Neither repo has a `requirements_gpu.txt`.
      4. `rembg`/`onnxruntime` stay deliberately unpinned (they are upstream's background-removal route,
         not this worker's dependency); if the alpha refusal should become an auto-fix, that pin is a
         separate decision, not a side effect.

- [ ] T-019 Docs + final handoff -- refresh after the cleanup finishes
- [ ] T-026 Live-Blender check left open by T-025 -- the two notice panels (Add-on Preferences box,
      Models tab box) cannot be rendered here, so their final text and width are unverified; and the
      removed `hunyuan_license_confirmed` property can leave that key in an existing
      `preferences.prop`, whose warn-and-ignore behaviour needs one live enable/disable cycle to
      confirm. Needs the user to load the add-on in Blender 5.2 and report the two boxes.
      - 09:05 partial progress from T-028: the MODELS-tab SECTION STRUCTURE is now proven in live
        Blender 5.2 batch (Folder / License / Models as three child panels, real scene poll), so what
        is still unverified is only the rendered label text and wrapping inside the License section.
- [x] T-021 Repo cleanup -- closed 20:31. Deleted the 8 orphan scratch files (diag.txt, eng-run.txt,
      hub-run.txt, proc-run.txt, test-run.txt, tr-run.txt, scratch_diag.py, scratch_lock.py); emptied
      unsloth-tmp (280 to 0 children) and kept the directory because it is the harness temp redirect;
      added graphify-out/, unsloth-tmp/, scratch_*.py, *-run.txt, diag.txt to .gitignore, git
      check-ignore confirms every pattern matches; graphify-out dropped out of git status.
      - Deliberately NOT done: commit (the chosen scope excluded it) and the addCleanup rmtree fix in
        the 5 test setUps -- both left as proposals.

## Done

- [x] T-047g Health/capability honesty -- closed 01:35 (session 2026-11-21-wq4c), committed `2b26838`
      (5 files: `sculptr/runtime_manifest.py`, `sculptr/engine/runtime_setup.py`,
      `sculptr/engine/inference_runner.py`, `sculptr/engine/sculptr_hunyuan_backend.py`,
      + new `tests/test_health_probe_honesty.py`, 27 cases).
      Dependency probe: `_DEPENDENCY_CODE` runs `importlib.metadata` in the health CHILD and is
      generated per profile from THAT profile's own `pypi_pins`/`optional_pypi_pins`
      (`_pinned_distributions` refuses a pin without `==`, `_dependency_probe_code`,
      `_dependency_shortfall`), so nothing asks about a module the profile never promised
      (PyYAML→`yaml`, opencv-python→`cv2` come from the pins, not a guessed import list), a drifted
      pin names both versions, an absent pin names the pin, and an optional miss is a note only.
      Adapter proof: for every `ADAPTERS[code]["import_package"]` the installer runs an
      `importlib.import_module` probe in the same child (`adapter:<code>` check) -- the 2.1-at-4.48
      floor question is answered at import time, not assumed; a profile whose adapter contract is
      empty (hi3dgen) is skipped rather than given an invented contract. Unknown health-check names
      now refuse (`health check <name> has no probe`) instead of reusing another probe, and hi3d's
      `hub` over-claim is dropped from its `health_checks`.
      Capability honesty: `BACKEND_MODULES = {"generate": "sculptr_hunyuan_backend"}` only;
      `BackendCapabilityUnsupported` refuses an action with no implementing backend BEFORE any
      environment work, and the geometry backend declares `CAPABILITIES = frozenset({"generate"})`
      as the second guard, so `repaint_texture` cannot resolve to code that only reads images and
      writes meshes. Failure states: `phase="capability"`, `error_code="backend_capability_refused"`,
      exit code 2. `protocol.py`/UI still offer the Repaint/Enhance buttons (unchanged -- advertising
      them is UI work, deferred), and only the worker refuses.
      Stability: `RunnerInstaller.health()` passes the recorded environment directory to the recheck
      and `_health` reads it with `.get("directory")`, so a persisted record that names an
      interpreter without a directory fails honestly instead of raising a KeyError inside the daemon.
      Suite: `Ran 250 tests in 24.9s` OK (223 baseline + 25 + 2 after the hub module landed; the
      hub module's 4 cases are the entry below).
- [x] T-047d Extension re-sync + daemon restart + live journal verification -- closed 01:57 (session
      2026-11-21-wq4c), committed `97e1909` (2 files: `sculptr/engine/hub.py`, new
      `tests/test_hub_staged_identity.py`, 4 cases).
      Orphan rule, in code: `hub.download` credited a complete staged copy on a SIZE match alone,
      which is safe only while one pinned set owns that path; a manifest move (new `source_archive`
      artifacts) can name the same path with the same size and mean other bytes, so an interrupted
      transfer's staged bytes became a later transfer's credit and an un-fetched wheel counted as
      installed. Reuse now requires `self._digest_matches(staged, remote)` -- the same rule
      `_final_matches` uses for a final file -- and logs `staged_identity_unproven` (warning, counts
      only) when it cannot be proven, then transfers again; where no digest is pinned (a git source
      archive) nothing is ever credited. No existing download data is deleted by the refusal.
      Verification (all live, all read back): `sync_live_copy.py` mirrored the repo add-on tree onto
      `%APPDATA%\...\Blender\5.2\extensions\user_default\sculptr` -- 22 files hash-pairwise equal,
      `extra`/`missing` both empty, both `__pycache__` trees cleared. Engine restarted exactly as the
      bridge spawns it (`python -I -s -u -c <bootstrap> <user_default> --session <new> --models
      <models root> --nonce <session>`, pid 17448): `engine_start`, then
      `authority_scrubbed files=2 keys=6` -- the two runner records only, the four that no longer
      carry the keys were not rewritten; a grep of both logs finds ZERO lines that carry a removed
      key as a field, so no removed value reached the log. The engine stayed alive across a failing
      job (`job_crashed` is contained), and the sweep backoff works: `resume_stalled` x3 with
      `backoff_seconds=30/60/120` instead of an attempt every 30 s forever.
      What the run proved about the manifest (see the T-047e entry above for the same three points as
      next steps): the archive route publishes no length, `hi3dgen`'s pinned size truncates its gzip
      stream, and the runner store now holds 5.35 GB because the new identity re-fetched what the
      orphan already had. Inference was never attempted and nothing here shows a successful run --
      the environment was never healthy (no venv, no weights, no GPU pass).
      environment -- closed 23:58 (session 2026-11-20-h4jx), committed `e002f1f`
      (9 files: `sculptr/engine/sculptr_hunyuan_backend.py`, `sculptr/runtime_manifest.py`,
      `sculptr/engine/runtime_setup.py`, `sculptr/catalog.py`, `sculptr/operators.py`, `sculptr/ui.py`,
      `tests/test_hunyuan_geometry_backend.py`, `tests/test_runtime_shared_environment.py`, + new
      `tests/test_runner_adapter_provisioning.py`).
      Identity table: `GEOMETRY_BY_MODEL` in the backend maps the catalog `model_id` to
      `{adapter, package, dit, vae, weights, use_safetensors, repository, revision}` --
      `hunyuan` -> `hunyuan3d-2.1` / `hy3dshape.pipelines` / `hunyuan3d-dit-v2-1` + `hunyuan3d-vae-v2-1`
      / `model.fp16.ckpt` / `use_safetensors=False`; `hunyuan_mv` -> `hunyuan3d-2` /
      `hy3dgen.shapegen` / `hunyuan3d-dit-v2-mv` + `hunyuan3d-vae-v2-0` /
      `model.fp16.safetensors` / `True`. The identity is READ, never inferred: a request with no
      `model_id` or an unknown one refuses by name, and a complete pin pair for the other generation
      on disk does not decide anything (the two resolve weight files differently, so guessing silently
      runs the wrong loader).
      Defect this exposed and fixed: the gate demanded one extension (`CKPT_EXTENSION =
      "model.fp16.safetensors"`) while the catalog pins `hunyuan3d-dit-v2-1/model.fp16.ckpt`
      (sha256 `6b519fc7...`) -- the 2.1 route therefore refused a COMPLETE v2-1 checkpoint. Weights
      names and `use_safetensors` now travel per identity; `_require_checkpoint_files` still names
      EVERY missing member.
      Shared, deliberately: `_prepare_images` (views resolved before Pillow, alpha refusal, handle
      closed), `_clamp_settings`, progress phases `locating 2 / loading 20 / denoise 85 / export 95`,
      worker lifecycle and `mesh.export(str(output))` are one path for both generations; the sampling
      kwargs are the intersection of both verified `__call__` signatures, so one call shape drives
      both (2.1 additionally accepts `mask`, which stays unused). `mc_algo` stays unused: 2.1
      deprecated it and its recommendation is an attribute poke into the VAE, which is not a validated
      need here.
      Provisioning: `PROFILES["hunyuan"]["adapters"] = ("hunyuan3d-2.1", "hunyuan3d-2")` (the key went
      plural, `hi3d` now carries `("hi3dgen",)` too, and the shared-environment fixture followed);
      two `kind="source_archive"` artifacts per platform with `depends_on` the pinned CPython, and
      `ADAPTERS` gained the install contract (`install`: archive-relative -> `site-packages`
      destination; `members`: what upstream's own `__init__.py` relative-imports at that revision).
      2.1 copies the INNER `hy3dshape/hy3dshape` tree to `site-packages/hy3dshape` -- the outer
      repository directory has no `__init__.py` at the pinned revision, so it is a namespace
      directory, not a package, and installing the inner one under the plain name is what makes
      `import hy3dshape.pipelines` resolve without upstream's `sys.path.insert`. 2.0 copies
      `hy3dgen/__init__.py` + `hy3dgen/shapegen` and deliberately NOT `hy3dgen/texgen`,
      `hy3dgen/rembg.py` or `hy3dgen/text2image.py` (upstream's `hy3dgen/__init__.py` is license text
      only, so texture code and the onnxruntime route cannot load implicitly and are not carried).
      `_install_adapters` runs after the pinned pins in `_build_environments`, verifies the member
      contract first (`adapter_tree_incomplete`, naming every missing member), refuses code that was
      never transferred (`adapter_not_provisioned`, naming the Repair button), an adapter with no
      pinned repository (`adapter_unknown`), a failed copy (`adapter_install_failed`), logs
      `adapter_code_installed` / `adapter_unpack_only`, and is idempotent through a
      `<site-packages>/.sculptr-adapter-<code>` marker so a Repair pass never rewrites the
      environment. hi3dgen has no verified import contract, so its archive stays unpack-only --
      no invented import path.
      Add-on side: `catalog.geometry_model_id(multiview)` is the single rule (extra views ->
      `hunyuan_mv`, else `hunyuan`), `SCULPTR_OT_generate` now carries `"model_id"` in the payload
      (the daemon already tracks it), and `ui.py` reads readiness from the catalog identity instead of
      `_model_id_containing("Hunyuan More Views" ...)`, drawing `Geometry model: <name>` as an INFO
      label plus a refusal hint that names the pin to install. The new UI text is UNVERIFIED live
      (still T-026's duty).
      Dependency reconciliation at the pinned revisions, not against a moving main branch: 2.0's
      `setup.py` at `f8db6309` declares `transformers>=4.48.0`; 2.1's root `requirements.txt` at
      `82920d6` ships `transformers==4.46.0` (plus the demo's server stack -- gradio/fastapi/uvicorn/
      rembg/onnxruntime -- and heavy extras: pytorch-lightning/cupy/bpy/open3d/deepspeed/basicsr/
      realesrgan, which are NOT provisioned); 2.0's root `requirements.txt` declares no version for
      transformers and no Pillow line at all. The stack keeps ONE build: `transformers==4.48.0`, the
      declared floor, because a floor is a requirement while an exact pin is only what upstream was
      released against, and one environment cannot hold two builds; `environment_name` is unchanged by
      the re-pin, so still one environment. Residual risk recorded, not assumed away: whether 2.1 runs
      clean at 4.48 is for T-047g's import-time probe.
      Not claimed: no real inference support. No GPU run, no download (sandbox DNS blocked, `os error
      11003`), so the adapter install and the 2.1-at-4.48 import stay unverified.
      Verification (verbatim): `python -m unittest discover -s tests -t .` -> `Ran 223 tests in 23.864s`
      `OK` (was 200, zero failures before and after); new module alone `Ran 12 tests in 0.067s` OK;
      backend guards alone 22 cases OK; `python -m py_compile` over the nine touched files exit 0;
      `graphify update .` rebuilt 1500 nodes / 4120 edges / 71 communities (was 1448 / 3978 / 61).

- [x] T-047c hunyuan backend reconciled against the verified upstream API -- closed 17:57
      (session 2026-11-20-b6nq), committed `f9b0f6f` (3 files: `sculptr/engine/sculptr_hunyuan_backend.py`,
      `tests/test_hunyuan_geometry_backend.py`, `sculptr/runtime_manifest.py`).
      Fixture-vs-defect call: ALL SIX reds were implementation defects; no fixture was weakened.
      1. The missing-view refusal ran AFTER `from PIL import Image`, so with Pillow absent the case died
         `ModuleNotFoundError: No module named 'PIL'` instead of refusing; views are now resolved on disk
         first and Pillow is imported only once a view is known to exist.
      2. `_clamp_settings` used `settings.get(name, default)`, so a key the panel carried as `None` raised
         inside `type(default)(None)`, hit the `continue`, and silently DROPPED `guidance_scale` -- the
         pipeline then sampled on a default the panel never offered. A carried `None` now means
         "use upstream's default".
      3. The half-installed checkpoint gate blamed only the FIRST absent member, so an empty checkpoint
         directory said "config.yaml missing" while the weights were the file that never landed; the gate
         now names EVERY missing member (`config.yaml; model.fp16.safetensors missing`), the two files
         `smart_load_model` reads.
      4. The four `_FakePIL` TypeErrors were the backend's `with Image.open(path) as opened:`: upstream's own
         example (`examples/shape_gen.py`) uses `Image.open(path).convert("RGBA")` with no context protocol,
         so the backend opens/converts and closes the handle explicitly; the fixture gained `close()`
         (documented Pillow API `Image.close`), making the stand-in MORE faithful, not weaker.
      Verified upstream shapes (fetched 2026-11-20): `hy3dgen/shapegen/pipelines.py` `__call__` takes
      image / num_inference_steps / guidance_scale / octree_resolution / num_chunks / generator / enable_pbar
      / output_type and returns a list whose `[0]` is a trimesh mesh exported by `mesh.export(path)`;
      `hy3dgen/shapegen/utils.py` `smart_load_model(model_path, subfolder, use_safetensors, variant)` joins
      `[HY3DGEN_MODELS | '~/.cache/hy3dgen', model_path, subfolder]` (an absolute root wins the join) and
      reads `config.yaml` + `model.<variant>.safetensors`; `hy3dgen/shapegen/__init__.py` imports
      pipelines, postprocessors and preprocessors EAGERLY; `models/conditioner.py` imports
      `from torchvision import transforms` and `from transformers import CLIP*/Dinov2*` at module top and
      carries `DinoImageEncoderMV` (`view_num=4`), the multi-view conditioning the `hunyuan3d-dit-v2-mv` pin
      uses; `postprocessors.py` imports pymeshlab at module top.
      Pins: required `pypi_pins` gained diffusers==0.30.0, safetensors==0.4.4, pyyaml==6.0.2, tqdm==4.66.5,
      transformers==4.46.0, pymeshlab==2022.2.post3; `optional_pypi_pins` gained einops==0.8.0,
      opencv-python==4.10.0.84, omegaconf==2.3.0, pygltflib==1.16.3 (named by upstream's requirements list
      but not by the verified eager import path; an optional miss only logs
      `optional_dependency_skipped` -- see T-047g for the health-probe gap).
      Deliberately NOT changed: the RGB-without-alpha refusal stays (upstream's auto-fix is `hy3dgen.rembg`,
      onnxruntime, a dependency this backend does not carry), the adapter identity stays (T-047f), the pinned
      model weights stay, and no test was deleted or loosened.
      Verification (verbatim): `python -m compileall -q sculptr tests` exit 0;
      `python -m unittest tests.test_hunyuan_geometry_backend -v` -> `Ran 11 tests in 0.040s` OK; full suite
      `Ran 200 tests in 23.676s` `OK`, exit 0 -- zero failing tests, the six reds gone.

- [x] T-047a corrective amendment (Windows code classification) + T-047b physical journal migration --
      closed 16:58 (session 2026-11-20-b6nq). Amendment: the retried swap set was wrong and is now
      `{5, 32, 33}` = `ERROR_ACCESS_DENIED` "Access is denied." (retried on this repo's live journal
      evidence, not because it names a lock), `ERROR_SHARING_VIOLATION` "...another process is already
      using the same portion of the file specified in Pathname for I/O, or a service cannot maintain
      sharing while renaming the file", `ERROR_LOCK_VIOLATION` "The file specified in Pathname is being
      modified by another process executing a write or truncate operation", verified against
      learn.microsoft.com system-error-code pages 0--499 / 1000--1299 / 1300--1699. Dropped from the
      retry set with their verified meanings: 112 `ERROR_DISK_FULL` "There is not enough space on the
      disk" + 39 `ERROR_HANDLE_DISK_FULL` "The disk is full" -> `reason="disk_full"` -> the existing
      `disk_full` row; 1314 `ERROR_PRIVILEGE_NOT_HELD` "A required privilege is not held by the client"
      + 65 + 19 -> `reason="permission"` -> the existing `disk_write` row; 17 is `ERROR_NOT_SAME_DEVICE`
      "The system cannot move the file to a different disk drive" (never a read-only attribute / ACL),
      183 `ERROR_ALREADY_EXISTS`, 1168 `ERROR_NOT_FOUND`, 1169 `ERROR_NO_MATCH`, 26 `ERROR_NOT_DOS_DISK`,
      any unlisted code -> `reason="other"` -> new `swap_refused` row (75 chars); 181 is not a documented
      code. Named constants, `_SWAP_ADVICE` per reason, `ReplaceRefused.reason`; the "stuck codes" test
      case was replaced by a disk-space case and a privilege case (plus a `PermissionError` with no
      Windows code and an impossible name). Budget, backoff and atomicity untouched.
      T-047b: `transfers.scrub_persisted_authority(models_root, engine_lock=, log=)` removes
      `DEPRECATED_AUTHORITY_KEYS` from every persisted application-owned record under
      `<models root>/.sculptr` -- intent + state journals, job archives and their session copies, queued
      command payloads, install records, diagnostics `*.log` -- under the caller's held `EngineLock`
      (it refuses an unacquired one), via mkstemp + fsync + `replace_atomic`; counts only, never a value;
      idempotent; skips non-documents (lock, `.pid` sidecar, `.{name}.{random}` temp, binary, unparseable
      JSON); offsets, checkpoints, digests, pinned manifest, notices and the model-level
      `license_required`/`license_authorized` survive; artifacts outside the tree untouched. `daemon.run()`
      runs it once per start after `engine_start`; a fault logs `authority_scrub_skipped`; read-time
      `_authority()` pruning stays as the second layer. Verification: `compileall` exit 0; `tests/test_process.py`
      `Ran 23 tests in 0.422s` OK; `tests/test_journal_migration.py` `Ran 16 tests in 0.826s` OK; full suite
      `Ran 200 tests in 22.677s`, `FAILED (failures=1, errors=5)` = the same six pre-existing hunyuan reds,
      zero new. Committed `58a1062` (6 files) plus this turn's handoff docs; `graphify update .` rebuilt
      1445 nodes / 3975 edges / 61 communities (was 1388 / 3815 / 67).
      Next exact step: T-047c hunyuan reconciliation against the verified upstream API
      (the six reds must be reconciled, not deleted), then T-047d extension re-sync, T-047e live install (network).
- [x] T-047a Bounded atomic-swap retries -- closed 15:49 (session 2026-11-20-b6nq). `process.replace_atomic`
      retried EVERY PermissionError for 10 tries of linear sleep (1.1 s burned) and let any unknown OSError
      through unclassified, so a read-only attribute or an ACL denial looked like an endless stall and no
      caller could tell an exhausted transient lock from a permanent denial. Fix keeps ONE `os.replace`
      (no copy fallback, destination never removed) and classifies by `winerror`: retriable = the codes that
      name another process waiting (as written that afternoon `{5, 26, 112, 1168, 1169, 1314}` -- CORRECTED
      the same evening to `{5, 32, 33}` with the verified meanings, see the entry above), and this repo's
      own live evidence is WinError 5 on a journal rename while a reader held the destination, because
      Python opens without `FILE_SHARE_DELETE`; everything else -- a space shortage, a missing privilege,
      a name that cannot carry the swap, a typed path error, any unlisted code -- raises on the FIRST
      refusal. The wait
      doubles to `_REPLACE_MAX_WAIT` (0.25 s) and is bounded on BOTH axes: `_REPLACE_TRIES` (12) and a wall
      `_REPLACE_BUDGET` (2.0 s), env-overridable via `SCULPTR_REPLACE_TRIES|BASE_WAIT|MAX_WAIT|BUDGET`. The
      raise is `ReplaceRefused(OSError)` carrying `cause`/`tries`/`waited_seconds`/`permanent`/`winerror` and a
      message that embeds the original `[WinError N] ...` text, so the errno still reaches the failure card.
      daemon `_failure_code`: permanent -> `disk_write` (existing row), transient-exhausted -> new `record_locked`
      row ("A reader held the record while it was replaced. Bytes kept. Press Retry."); `_failure_phase` ->
      `storage` (corrected the same evening: the map follows `ReplaceRefused.reason`, and `swap_refused`
      gained a row). `EngineLock._record_holder` (informational pid sidecar) asks `tries=2, budget=0.05` so a hostile
      filesystem cannot stall the lock path. Tests: `tests/test_process.py` +9 behavioural cases (transient lock
      resolves after exactly the planned doubling waits; an always-refusing swap stops at the bound and the
      PREVIOUS record on disk survives intact; stuck codes cost zero waits; `NotADirectoryError` never retried;
      only the listed codes retried; journal record still parses after a refused swap and recovery stays idempotent;
      pid write bounded; a real wait actually happens). Targeted 22 green in test_process, 63 green across the
      UI/journal/recovery guards; full suite 183 tests in 21.833 s, FAILED (failures=1, errors=5) = the six
      pre-existing hunyuan reds only, zero new. Committed `7a59da8` (4 files; the unstaged hunyuan increment left
      untouched as required). Next exact step: T-047b physical journal migration.
- [x] T-047 Runner recovery -- closed 15:12 (session 2026-11-20-b6nq). The daemon's transfer-resume
      sweep no longer re-enqueues the runner provisioning transfer as `download_model`
      (`catalog.get_model("runner")` -> `Unknown model: runner` -> `engine_error`, twelve archives
      30 s apart in the live root); it emits `runtime_install` with the swept transfer's own worker
      profiles, the same transaction the card's Resume sends. A resume that leaves the journal where
      it was is counted in the transfer's durable `retry` record and, past `RESUME_STALL_ATTEMPTS`,
      opens that same durable backoff instead of an endless automatic retry; `begin()` preserves the
      stall run, so a restart escalates rather than resets. Partial downloads, cached packages and
      transfer progress are preserved by provisioning's existing contract (`states.load(identifier)
      or begin(...)`, `durable_offset`, artifacts credited not re-fetched) and by the sweep, which
      never rewrites bytes. Recovery requests are idempotent (one logical `transfer_id`).
      Model download recovery verified intact. Tests: `tests/test_engine_runner_resume.py` (11 cases)
      green; full suite 174 tests, only the six pre-existing hunyuan reds. Committed `7243daf`.
- [x] T-036 Alert still on after T-035 (user's second screenshot, 15:08) -- fixed at `sculptr/ui_helpers.py:378`.
      The transfer merge was right; the JOB clause of the same gate was lying. `has_active_jobs` tested job
      statuses against `ACTIVE_STATUSES`, which contains `paused`, and the live models root holds 7 job
      archives `status=paused` ("Paused by user; committed bytes kept -- resume when ready") plus 32 completed,
      18 failed, 13 not_downloaded, 5 installed, 1 cancelled. A download the user stopped writes nothing, so
      the drawer kept drawing "Download running" and greying Change Folder with no way out -- Pause was already
      pressed, Cancel changed only the transfer, never the archive. `bridge.py:90 ACTIVE_STATUSES` had never
      contained `paused` ("terminal for a job, the transfer behind it stays resumable"), so the engine and the
      operator already disagreed with the panel. Fix: the job clause reads `IN_PROGRESS_STATUSES`; the comment
      over `ACTIVE_STATUSES` now says why `paused` stays there (rows, Resume, committed bytes) and why the folder
      gate does not.
      Second root cause found while reproducing: the live models root is the unpersisted DATAFILES default
      `C:\Users\r00st\AppData\Roaming\Blender Foundation\Blender\5.2\datafiles\sculptr\models`, NOT the
      hand-configured `Documents\Projects\Local AI\SculptR_Models` -- earlier scans skipped `%APPDATA%`, so
      every journal read in T-035 came from a root last touched 2026-11-17 23:47. Proved in live Blender 5.2
      `-b` through the add-on's own accessor (`unsloth-tmp/blender_gate_check.py`).
      Proof of the flip: `unsloth-tmp/gate_replay.py` replays the live root's 76 archives + 5 merged transfers
      -- True before the sync (the `%APPDATA%` copy was stale), False after, for `engine_alive` both True and
      False; the Blender check prints `has_active_jobs: False`. The stale installed copy also invalidated the
      "hash-equal" claim in T-035: re-synced all 11 files with `unsloth-tmp/sync_installed.py` (ui_helpers
      17654 B sha256 cab0298728a9, the other ten unchanged, e.g. ui 262a06a2dba8, bridge 6a85faa1de2b).
      Tests +5, new `tests/test_ui_folder_busy_gate.py` (pins `paused` inside `ACTIVE_STATUSES` and outside
      `IN_PROGRESS_STATUSES`, so the fix cannot pass by moving the state out of the unfinished set; paused job
      frees, queued/downloading/retrying/waiting/verifying/checking hold, running transfer holds with no job,
      installed/paused/discarded/failed records free). Suite Ran **90, 0 failed** (85 before); `compileall`
      exit 0 for repo and installed trees; `graphify update .` 1034 nodes / 2749 edges / 48 communities.
      Left open, both new product-level findings, untouched: `models_directory` is not persisted in
      `preferences.prop`, so every Blender restart silently retargets the DATAFILES default and loses the
      folder the user chose; and `t-e2c6328e69b722f4fcf8810480561ce2` reports `installed` with
      `completed_bytes=0` of 8022078964, which renders as "Saved 0 B of 7.47 GB" for a model that is fully
      installed. Details: `.handoff/log/2026-11-18-j4vt.md` 15:49.

- [x] T-035 Folder alert always on + Change always grey -- fixed at `sculptr/transfers.py`, label at
      `sculptr/ui.py`. One gate caused both: `busy = has_active_jobs(_SNAPSHOT)` (`ui.py:513`) disables
      the button and draws the red hint. `transfer_busy` and `bridge.has_busy_work` read only the STATE
      journal, whose only writer is the engine, so a session that died mid-chunk left `queued`/`active`/
      `verifying` forever -- Pause and Cancel write the INTENT journal only, so the panel reported a
      download no process owns and blocked the folder with no way out. Proof: `unsloth-tmp/busy_gate_probe.py`
      on journal shapes copied from the real root -> `transfer_busy` True, `has_active_jobs` True.
      Fix: `_reconciled_state` + `merged_records(models_root, *, engine_alive=True)` -- with no engine, a
      state nothing can advance is reported through the user's intent (PAUSED -> paused, DISCARDED ->
      discarded, phase/message cleared); `bridge.transfer_records`/`has_busy_work` pass
      `engine_alive=self._is_running()` and liveness became part of the 1s record-cache key
      (`_transfers_alive`). Button relabelled `Change` -> `Change Folder` (`bl_label` already
      "Change Models Folder"); README-2.md:106 renamed. Tests +7: `tests/test_transfers.py` (3, incl. the
      live-engine case that must stay `active`), new `tests/test_bridge_busy_gate.py` (3 -- button and
      operator agree), `tests/test_ui_transfer_controls.py` (1 AST case pinning the label, the reason text,
      `has_active_jobs`, and `not busy`). Suite Ran 85, 0 failed (78 before); `compileall` exit 0;
      `graphify update .` 1024 nodes / 2732 edges / 46 communities; installed `%APPDATA%` copy hash-equal
      (ui 262A06A2DBA8, ui_helpers 878F9E7683F3, transfers 784CB428360B, bridge 6A85FAA1DE2B); Blender
      5.2.3 `-b` starts clean (no sculptr error, no crash). NOT verified: the rendered drawer on the user's
      live journals -- the only record on disk now is `t-284ef2be...` state `discarded` (busy False), so the
      stuck record came from a rotated session. Details: `.handoff/log/2026-11-18-b8qm.md` 14:33.

- [x] T-034 Downloads that reach ~100% then restart at 0 forever -- fixed at `sculptr/engine/hub.py`.
      Cause: `_remote_file` set `git_sha1 = sibling["blobId"]` for every file and ignored
      `sibling["lfs"]`, but for an LFS/XET file `blobId` is the SHA-1 of the ~135-byte POINTER text
      (`3dd05dc4...` = sha1 of `blob 135\0` + pointer) while `file_digest` hashes
      `blob 7366389768\0` + served bytes, so verification of the checkpoint failed always:
      quarantine -> `_IntegrityRestart` -> `download_model` re-download from byte 0 ->
      `IntegrityError`. Engine.log evidence: `partial_quarantined ... bytes=7366389768
      moved_to=model.fp16.ckpt.part.unverified-1794950708`, then `download_progress offset=33554432`
      from zero. Fix: new `_lfs_content_digest` (`lfs.sha256` or the tree-API `lfs.oid`, 64-hex
      checked, else no digest); `_remote_file` uses it as `sha256`, refuses a pointer size that
      disagrees with the manifest size, refuses a catalog pin the pinned revision contradicts
      BEFORE requesting a byte, and carries `blobId` as `git_sha1` only for a file with no pointer
      and no content digest. Proven by hashing the served bytes: both checkpoints' content SHA-256
      equals their `lfs.sha256` (dit `6b519fc7...`, 7,366,389,768 bytes; vae `5cbe97f2...`,
      655,648,152 bytes), so those values are now pinned in `HUNYUAN_FILES`. Docs: README-2.md
      safeguards section and the `hub.py` docstring now state the digest rules. New
      `tests/test_hub_manifest.py` (5 cases) + `ServerBehaviour.stored_as_pointer` in the fake CDN.
      Suite Ran 80, 0 failed (baseline 75); `compileall` exit 0; Blender 5.2.3 batch imports the
      INSTALLED copy and prints `resolved git_sha1: None`, clean quit, crash mtime still 08:32:29;
      installed `%APPDATA%` copy re-synced (`hub.py` 492041DAD72B..., `catalog.py` 23BA4D407E7A...
      both trees); `graphify update .` 1007 nodes / 2685 edges / 49 communities. NOT verified: a
      live 7.37 GB install through the engine (needs Blender + bandwidth). Details:
      `.handoff/log/2026-11-18-kv8x.md` 12:48.

- [x] T-033 Stall/failure notices no longer move the card -- the "connection ended at ..."
      row flickered in and out and slid the progress bar and buttons one line. Cause:
      the reason was drawn by `if error_code: card.label(...)` (model card, `ui.py:579`) and
      `if reason: card.label(...)` (`_draw_transfer_rows`, `ui.py:260`) -- a row that only
      exists when a message exists, drawn below `card.progress(...)`. Fix, same shape in both
      drawers: `reason_row = card.row()` made outside any condition, message label in the `if`,
      `NOTICE_SLOT` label in the `else` (`NOTICE_SLOT = " "`, `ui.py:42`, whitespace so the line
      is claimed but no words show), whole block moved above `card.progress(...)` so the reason
      reads under the status line and above the bar. No `alert` set, so the look (warning-triangle
      icon, untinted row) stays as before. Guard `tests/test_ui_reason_slots.py` (3 AST cases:
      row made once, never inside a condition, labelled twice; labels precede the `progress` call
      and no `card.label(` left on the box; the slot is whitespace, not empty) — sensitivity
      proved with `unsloth-tmp/guard_slot_proof.py`, which re-ran the guard on three broken
      variants and got one failure each ("builds the row inside a condition", "596 not less than
      588 ... below the progress bar", "'' == '' : an empty label claims no height"). Suite Ran
      75 tests, 0 failed (was 72); `compileall` exit 0; Blender 5.2 batch probe loads the new
      ui.py (`scene properties: True`, exit 0); installed copy re-synced at
      `%APPDATA%\Roaming\Blender Foundation\Blender\5.2\extensions\user_default\sculptr`
      (path is `Blender\5.2`, not `Blender 5.2`) — `ui.py` 704B99A2ABD890A1... equal both trees.
      `graphify update .` = 986 nodes / 2614 edges / 52 communities. NOT verified: the rendered
      height -- the guard pins the draw shape, not pixels; a live GUI look at a message-free card
      is still open (T-026). Details: `.handoff/log/2026-11-18-n6rq.md` 11:26 section.
- [x] T-032 Download controls only on the model card -- the transfer row under the Folder
      tab and the model card under Models both offered controls for one transfer
      (`Resume | Pause | Discard` on the Downloads (n) card vs `Cancel | Pause | Check` on
      the card). Fix in `sculptr/ui.py`: `_draw_transfer_rows` lost its whole `actions` block
      and its unused `transfer_id` local, keeping only the report rows
      (`Downloads (n)`, name + size, status, progress bar, reason, `Saved x of y` +
      `Attempt n`) because that is engine state the card lacks; `SCULPTR_PT_models.draw`
      gained the delete control on its `actions` row -- `Discard`, or `Confirm Discard |
      Keep` while `discard_armed(transfer_id)`, gated `transfer_id and status not in
      {"installed", "discarded"}` so a finished transfer shows no dead button. The two-step
      discard (arm/confirm, `ui.py:58-75` + `operators.py:509`) preserved. `transfer_resumable`
      deleted from the ui.py imports and from `ui_helpers.py` (repo-wide grep: nothing else
      called it). Guard `tests/test_ui_transfer_controls.py` (4 AST cases: download rows press
      no controls; the three lifecycle operators belong to exactly one unit, the card, and
      nowhere else; the card keeps the two-step pair and reads `discard_armed`; the dead helper
      is gone) — sensitivity proved with `unsloth-tmp/guard_proof.py`. Suite Ran 72 tests, 0
      failed; `compileall` exit 0; installed `%APPDATA%` copy re-synced after a diff proved the
      copies differed only by this change (`ui.py` 61DF0EC7710B..., `ui_helpers.py`
      71E604097ACA... both trees); Blender 5.2.3 batch loads the new ui.py clean (exit 0,
      `Blender quit`, no crash file). README-2.md section 2 documents the card controls.
      `graphify update .` = 974 nodes / 2598 edges / 46 communities. NOT verified: the rendered
      rows, including the armed five-column card row width. Details:
      `.handoff/log/2026-11-18-n6rq.md`.
- [x] T-031 Blender clipped the one-row message with "..." -- after T-030 the hint read as
      "A download is still running. Pause ...before changing the models folder.": one row, one
      icon, but the ellipsis is Blender's own mid-elision, so it still looked split. A panel
      label never widens its drawer; the row keeps the width the button rows asked for, and an
      overflowing label loses its middle (90 chars needed ~576 px, the row had ~470 px at
      ~6.3 px/glyph -> capacity ~70-75 glyphs; capacity is per panel, the Models tab is wider
      because of its name+size row). Fix: hint shortened to 64 chars
      "Download running. Pause or cancel it before changing the folder." (`sculptr/ui.py:540`)
      with a comment stating the width rule. Guard extended: `MAX_LABEL_CHARS = 70` plus the
      text must still be present. Suite Ran 68 tests, 0 failed; `compileall` exit 0; installed
      `%APPDATA%` ui.py sha256 49A1C41DE002... both trees; `graphify update .` refreshed.
      Web search for Blender elision reports returned only appliance results -- findings
      unusable, so the fix rests on the screenshot measurement. NOT touched: engine notices in
      the same drawer can exceed 70 glyphs (`operators.py:500` ~103, `:557` ~72). Details:
      `.handoff/log/2026-11-18-t4kx.md`.

- [x] T-030 One message = one label -- the red Folder-panel hint still read as two stacked
      rows, each with its own icon ("A download is still running. Pause or cancel" /
      "it before changing the models folder."); one row per fragment was not enough. Fix in
      `sculptr/ui.py`: all five message sites draw ONE label so the row stretches to the text,
      matching the Hunyuan `Paused -- resume when ready: ...` row -- engine notice, the busy
      hint, `_draw_engine_failure` first line, the transfer-card reason (now `if reason:` so
      an empty reason still prints nothing), the Models-tab card error. `_wrap_text` deleted:
      nothing feeds it, and a dead splitter is debt. Guard rewritten: no `for` loop may draw
      its own loop variable through `.label(...)`, the splitter name must not survive, and the
      hint text must stay. Suite Ran 68 tests, 0 failed; `compileall` exit 0; installed
      `%APPDATA%` ui.py sha256 7ECE43D829AD... both trees; `graphify update .` = 964 nodes /
      2588 edges / 45 communities. Rendered rows not verified. Details:
      `.handoff/log/2026-11-18-t4kx.md`.

- [x] T-029 Split notification messages -- a hand-wrapped notice was drawn as several clipped
      columns on ONE row, each with its own icon (screenshots: engine notice under "Engine
      running", and the red "A download is still running..." line under Change / Open in
      Explorer). Cause: `row.label()` called per wrapped line puts every label side by side in
      that row; `ui.py:202` `notice_row = layout.row()` and `ui.py:554` `hint = layout.row()`
      sat OUTSIDE the `for line in _wrap_text(...)` loop. Fix: `.row()` + its `alert` moved
      inside both loops, one row per line; `icon="INFO"` and alert state unchanged. The three
      `box.label()` loops (failure message, transfer-card reason, model-card error) already
      mint a row per call, so they were left alone. Guard `tests/test_ui_notice_rows.py`;
      suite Ran 68 tests, 0 failed; `compileall` exit 0; installed `%APPDATA%` ui.py re-synced
      (both sha256 EA464B03AB47...); `graphify update .` = 971 nodes / 2603 edges / 47
      communities. Rendered pixels not verified (no live panel here). Details:
      `.handoff/log/2026-11-18-t4kx.md`.

- [x] T-028 License as its own section -- the Models-tab license notice moved out of the
      Models card list into a sibling child panel `SCULPTR_PT_license` (`ui.py`): `bl_parent_id`
      `SCULPTR_PT_root`, `bl_label` "License", `bl_order` 1, so MODELS sections now render
      Folder (0) / License (1) / Models (2) and each is collapsible. `SCULPTR_PT_models` now
      `bl_order` 2 and draws only model cards; `CLASSES` gained the new class; label text unchanged.
      Verified in Blender 5.2.3 batch (`blender -b --python unsloth-tmp/panel_sections.py`, real
      `bpy.context.scene.sculptr`): `sections for MODELS : ['Folder (order 0)', 'License (order 1)',
      'Models (order 2)']`, GENERATE unchanged, clean quit, crash-file mtime still 08:32:29.
      Installed `%APPDATA%` copy re-synced (both sha256 28103b042d78...). New guard test
      `tests/test_ui_panel_sections.py`; suite Ran 67 tests, 0 failed; `compileall` exit 0.
      `graphify update .` refused (958 vs 965 nodes) and left graph.json untouched, so the graph
      is now stale for the new class (grep `SCULPTR_PT_license` in `graphify-out/graph.json` = no
      matches). Details: `.handoff/log/2026-11-18-p9mc.md`.
- [x] T-027 Crash on Blender quit -- closed 08:52. Blender stopped working on exit and wrote
      `%TEMP%\blender.crash.txt`. Cause `sculptr/bridge.py` `__del__` -> `stop("__del__")` ->
      `_log_event` -> `event` -> `diagnostics.py:111` `datetime.now()`: Blender clears its modules at
      quit, which drops the last reference to the module singleton `_CLIENT`, so `__del__` runs while
      CPython 3.13 is finalizing and its C state is already partly gone. `atexit.register(stop)` had
      already retired the session, so `__del__` was re-running the full shutdown a second time.
      Fix: `BridgeClient` gained `_shutdown_done` + `shutdown_once(reason)`; `__exit__`, `__del__` and
      the module-level `stop()` (the exit hook and `unregister()`) route through it, and `configure()`
      clears the flag when it opens a new session. `stop()` itself still does full work for explicit
      calls and marks the flag before any of it. Reproduced and disproved under Blender 5.2 batch:
      `blender -b --python unsloth-tmp/blender_repro.py` before the fix printed
      `Writing: C:\Users\r00st\AppData\Local\Temp\blender.crash.txt` with
      `Error : EXCEPTION_ACCESS_VIOLATION / Address 0x00007FFCBBD89A76 / Module : python313.dll`,
      backtrace `bridge.py:189 in __del__` -> `bridge.py:577 in stop` -> `bridge.py:981 in _log_event`
      -> `diagnostics.py:104 in event` -> `diagnostics.py:111 in _emit`; after the fix the same script
      exits clean (`Blender quit`) and the crash file keeps its old mtime 08:32:29. Added
      `tests/test_bridge_shutdown.py` (5 cases: once-only shutdown, the destructor still retires a
      session nothing else retired, a re-opened session retires again); suite Ran 66 tests, 0 failed.
      `graphify update .` = 965 nodes / 2584 edges / 47 communities. Installed copy in sync (both
      sha256 A9024AA2A42B...). Details: `.handoff/log/2026-11-18-w7fk.md`.
- [x] T-025 License acceptance removed everywhere — Models-tab checkbox (`ui.py` license box `prop(preferences,
      "hunyuan_license_confirmed")` at 599) and the whole acceptance rule are gone. Deleted the
      `hunyuan_license_confirmed` BoolProperty (`sculptr/properties.py:22`) and both boxes now print only the
      statement "This extension is only a hub for you to download and launch the models. License for their
      use can only be granted by Tencent" plus the two license URLs imported from `catalog.py`; both boxes
      use `icon="INFO"`, no `alert`, since nothing is pending. Gates removed: `ui.py` resume-enabled
      conjunct + `Accept the license below to resume` label + Retry/Download enable flags + `_model_requires_license`
      + the now-dead `_draw_transfer_rows` `preferences` parameter; `operators.py` download refusal, the
      `configure` license argument, the `license_confirmed` submit payload key, `_requires_hunyuan_license`,
      and Resume's re-authorization (now `client.authorize_transfer(self.transfer_id, True)`
      unconditionally for an intent still carrying `license_required` without `license_authorized`);
      `bridge.py` `_license_authorized = True`, both `configure(..., license_authorized = True)` defaults,
      and `settings_from_context` returning `(root, True, keep_awake)` in place of the
      `license_authorized` → `hunyuan_license_authorized` → `hunyuan_license_confirmed` chain;
      `catalog.py` `HUNYUAN_LICENSE_NOTICE` and `ui_helpers.py` 401/403/451/`license_authorization_required`
      copy reworded; `README-2.md` 42/47 corrected. Engine keeps `license_required` /
      `license_authorized` and its refusal paths (`daemon.py:582`, `daemon.py:1120`, `protocol.py:122`)
      as inert protocol invariants — nothing reachable from the UI can be refused. All six files
      copied over the Blender 5.2-loaded copy under `%APPDATA%` after a diff proved the copies were in
      sync beforehand. Verified: `compileall` exit 0, `unittest discover` Ran 61 tests 0 failed, repo-wide
      grep for `hunyuan_license_confirmed` / `_model_requires_license` / `_requires_hunyuan_license` /
      `license_confirmed` = no matches, `Accept |accept the|I accept` across py + md = no matches.
      Details: `.handoff/log/2026-11-18-j2vq.md`.
- [x] T-024 Add-on box license notice — removed the `hunyuan_license_confirmed` checkbox from
      `sculptr/properties.py:35` (`SculptRPreferences.draw`), replaced it with the statement
      "This extension is only a hub for you to download and launch the models. License for their
      use can only be granted by Tencent" (two labels, Blender labels do not wrap) plus both
      license URLs imported from `catalog.py`; mirrored into the Blender 5.2-loaded copy;
      `README-2.md` lines 47/110/440 corrected to match. Suite still 61/0.
      Details: `.handoff/log/2026-11-17-z9kx.md`.
- [x] T-023 Flicker fix — UI banner `I/O operation on closed file.` was `bridge.py:963`
      `_write_heartbeat` writing `"\n"` AFTER the `with` closed the handle (ValueError, not caught
      by `except OSError`), escaping `snapshot()` into `_poll_runtime` (ui.py:118) → `_RUNTIME_ERROR`
      row (ui.py:379). Rate-limited by `BRIDGE_HEARTBEAT_INTERVAL`, hence the flicker. Write moved
      inside the `with`; handler now `(OSError, ValueError)` (telemetry-only, logged); same patch in
      the Blender 5.2-loaded copy under `%APPDATA%`; added `tests/test_bridge_heartbeat.py`; suite 61/0.
      Details: `.handoff/log/2026-11-17-q4zn.md`.
- [x] T-022 Add-on enable fix -- `sculptr/ui.py:3` was `from typing import Mapping` while
      `ui.py:94` annotates `_age_label(epoch: Any)`; annotations run at module import, so
      enabling the extension died with Blender's one-line report `name 'Any' is not defined`.
      Import now `from typing import Any, Mapping`; same patch applied to the installed copy
      Blender 5.2 loads (`%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\sculptr`);
      added `tests/test_extension_imports.py` (stubbed bpy, imports all 16 modules) and proved it
      fails on the reverted line; suite 59 tests, 0 failed.
- [x] T-001..T-007, T-010 -- prior sessions, unchanged
- [x] T-011 process.py -- ALIVE/EXITED/UNKNOWN, typed c_void_p handle, WaitForSingleObject,
      ES_SYSTEM_REQUIRED, EngineLock pid byte at seek(0)
- [x] T-012 transfers.py -- journals, identity-bound partials, monotonic durable offsets
- [x] T-013 hub.py -- strict 206 Content-Range, strong-ETag If-Range, 200-after-Range never appends,
      416 never unlinks, one RetryController + no-progress window, free-space gate, fsync-before-offset,
      verify before promote, install marker last
- [x] T-014 daemon.py -- INSTALLED stale-snapshot finish fixed; paused-then-discarded close fixed;
      _pause_active reload; interrupted ids recorded before drain; lock released after workers joined
- [x] T-015 bridge.py -- snapshot observes only; configure/recover with backoff; UNKNOWN process defers;
      intent written before the command file; heartbeat is rate-limited telemetry only
- [x] T-016 ui/operators/ui_helpers -- queued/downloading/retrying/waiting/paused-resume/verifying/
      installed/discarded labels, Pause, Resume, two-step confirmed Discard
- [x] T-017 tests/ -- support.py fake CDN + 4 modules; 3 new acceptance cases added (journal
      monotonic x2, refused flush/fsync surfaced x1); 58 cases total
- [x] T-018 Verification -- compileall exit 0; final suite 19:51 = Ran 58 tests, 0 failed, 0 skipped
- [x] T-020 monotonic durable journal offsets -- transfers.py `_advance_from_durable` + daemon
      `_pause_active` reload
- [~] T-008 / T-009 -- replaced by T-017 / T-018 + T-019

## Research

Log required by the AGENTS.md debugging rule (research before retrying a failed fix). Tried first,
and rejected, for T-027: wrapping `diagnostics.py:111` `datetime.now()` in try/except plus a
`sys.stdout is None` guard -- the crash stayed, because the fault is not a Python exception to catch.

- https://blender.stackexchange.com/questions/23126/ -- "Add-on cleanup when Blender quits": an add-on
  gets no handler for Blender closing; `unregister()` is not called on quit, and `__del__` might be
  called as Blender terminates. Matches our shape exactly: the destructor is the only cleanup that
  fires, and it fires during teardown.
- https://developer.blender.org/T125376 (issue 125376, "Standalone `bpy` module crashes Python on
  exit"): Blender frees `bpy` after the interpreter has begun shutting down and calls back into
  Python; the reported fault is inside `python3xx.dll`, not in the add-on's own `.pyd`. Our crash has
  `Module : python313.dll`, `Parameters[0] (action) : 0x0` (a read at `0x40`), and no `_datetime*.pyd`
  in the loaded-module list -- same interpreter-level fault, reached from a Python frame.
- Local probe on this machine (`blender -b --python`, CPython 3.13.13150 / python313.dll): at
  `__main__`-module dealloc and inside an `atexit` callback, `sys.modules` is already emptied,
  `sys.argv`/`sys.path` are `None`, and C-extension module attributes are cleared --
  `datetime.now()` raises `AttributeError: module 'datetime' has no attribute 'now'`,
  `open` is gone. So shutdown work that calls the stdlib is unreliable at that point, and no
  exception handler can keep the interpreter alive.
- `bpy` exposes no exit hook here: `dir(bpy)` has no `*exit*` name, `hasattr(bpy, "atexit")` is False,
  `bpy.app.timers` only has `register`/`unregister`. BlenderMCP's own log line during a batch quit
  shows `BlenderMCP server stopped` then `BlenderMCP addon unregistered`, i.e. an add-on's registered
  exit path does run at quit.
- [x] T-040 runner provisioning: manifest+pins, runtime.py plan/gate/journal_entries, engine/runtime_setup.py RunnerInstaller, protocol runner actions, bridge identity/intent, daemon _runtime dispatch+installer lock, inference_runner --env, tests/test_runtime_manifest.py (RUNNING: fixing typing import fallout) — 2026-11-19
- [ ] T-041 daemon must pass --env <venv dir> to inference_runner workers; UI/operators/properties pending subagent merge; second progress/state test file TODO; graphify update TODO; validation report TODO
EMERGENCY 2026-11-19 15:07 context limit: runtime.py now maps declared countries to governed territories (romania->european-union, uk, south korea; unknown stay unknown; not-declared -> ''). tests/test_runtime_manifest.py still failing 5: eligible_profiles returns dict keyed by profile with nested gate (fix test), estimate['artifacts'] is int count (fix test), plan('nt-arm64',...) returns () not ValueError (fix test or runtime), hi3d gate returned allowed False for european-union/ack=False (recheck PROFILES hi3d license_rule). Next: rerun that test, then write tests/test_runtime_progress.py + test_runtime_state.py, wire daemon --env into inference worker argv, merge UI subagent output, docs, graphify update ., validation report.
- T-041 [x] runner progress+state+gate tests green (tests/test_runtime_progress.py 5/5, test_runtime_state.py 5/5, test_runtime_license_gate.py 6/6, test_runtime_manifest.py 11/11); full suite 117/117 OK 15:57
- T-042 [x] objective 1 -- runner territorial policy removed: `TERRITORY_MEMBERSHIP` + `territory_of`
  deleted, `license_gate(rule_key, acknowledged)` one boolean, `eligible_profiles`/`estimate`/`status`
  without the territory argument, `runner_territory` EnumProperty deleted, payload/plumbing/intent
  authorization/protocol validation/UI row/docs/tests all updated, upstream notices + the model-level
  restricted authorization kept. Suite Ran 116, 0 failed (one real leftover caught: `test_runtime_progress.py:74`
  still passed a place argument to `estimate`); repo-wide grep for `territor` and for the old geography
  strings = no matches. Details: `.handoff/log/2026-11-20-v8wk.md`.
- [x] T-043 objective 2 -- worker interpreter selection and isolation DONE: `daemon._inference` resolves
  the interpreter through the new `runtime.environment_interpreter` (refuses a recorded path that is not
  `<env>/Scripts/python.exe` on nt / `<env>/bin/python` on posix -> `RuntimeSetupError("environment_refused")`),
  worker argv lost `-I -s` and `--env` and now starts the launcher with `-u` plus a required
  `--environment <env>`; `inference_runner.py` dropped `_environment_paths`/`sys.path[:0]` and gained
  `WorkerEnvironmentMismatch` + `_environment_check` (must be the environment launcher, no foreign
  `site-packages` in `sys.path`), failing as `worker_environment_refused` BEFORE any import; `runtime_setup._health`
  runs `_ISOLATION_CODE` per profile through `environment_isolation`, so an environment whose launcher is
  not its own is never reported ready. Suite Ran 126, 0 failed (116 before; +10 in
  `tests/test_runner_worker_environment.py`, incl. source guards that keep `-I`/`-s`/`--env`/`sys.path[:0]`
  removed). `compileall` exit 0. Not verified: no uv run, no torch installed, no CUDA, no inference, no mesh.
  Details: `.handoff/log/2026-11-20-q7mt.md`.
- [x] T-043a CORRECTION by measurement (same session, 10:36): the recorded `-I -s` assumption was
  false. Measured against a real temporary venv + a package installed only inside it + a module only
  next to the worker script: `-u`, `-E -u`, `-I -s -u` all import the env-only package (lowercase
  `-s` = user-level trees only), `-S` is what blinds site initialization (`prefix` then equals
  `base_prefix`), and `-I` drops the SCRIPT DIRECTORY (the real wound: backends sit beside the worker
  script). `environment_isolation` now decides on launcher + `prefix` + `base_prefix` + foreign-tree
  scan; `inference_runner._environment_check` mirrors it; `_ISOLATION_CODE` reports all four facts.
  Source-string guards replaced by 8 behavioural subprocess cases in
  `tests/test_runner_worker_environment.py` (own launcher, `-S`, `-I`, host interpreter, sibling
  environment, injected `PYTHONPATH` tree). Suite Ran 124, 0 failed (20.8 s). Details:
  `.handoff/log/2026-11-20-q7mt.md` (second block).
- [x] T-044 objective 3 -- environments consolidated by pinned stack, committed `1d49b7c` at 11:20
        (session 2026-11-20-t4r2). `runtime_manifest.PROFILES` no longer hand-names an environment:
        `runtime.environment_name(profile)` derives `stack-<python>-<cuda>-torch-<build>` from the three
        pins, `environment_groups` groups profiles by it (canonical PROFILES order), and
        `_build_environments` builds ONE `uv venv` per group with ONE `uv pip install` over the
        deduplicated union of that group's wheels + PyPI pins, so a shared stack's interpreter, packages
        and uv cache are created, installed and credited once; every worker of a group reads back the
        same env/directory/python record, which keeps `daemon._inference` verification free. Today's pins
        keep the two workers apart ON EVIDENCE (torch 2.5.1+cu124 vs 2.4.0+cu124 with `spconv_cu124` 2.3.7
        and xformers built for that ABI, cross-checked by `_probe`), and nothing is merged across a
        conflict: `pinned_build_conflicts` reports two builds of one distribution BEFORE uv runs
        (`environment_dependency_conflict`), and a test proves the cross-stack union reports exactly
        `torch:` + `torchvision:` while each stack alone is clean. Measured uv rule implemented while
        there: `uv venv` over an existing environment exits 2, so a finished environment is REUSED
        (health still verifies it) and a marked one whose launcher is gone is CLEARED and recreated.
        `uninstall` follows the directory, so a shared environment is removed once, named for every
        worker on it; weights and caches stay. `README-2.md` rewritten: derived names in the tree, the
        "never re-used across workers" sentence replaced by the real rule, the stale second tree pointed
        at `runner/envs/<stack>`, and the false limitation "runtime environment creation ... not
        implemented" replaced by the true one. Suite Ran 132, 0 failed (+8 in
        `tests/test_runtime_shared_environment.py`, real-dir uninstall cases); `compileall` exit 0;
        graph rebuilt. Hardware evidence: a REAL uv-built venv (uv 0.12.1, `pyvenv.cfg` with
        `include-system-site-packages = false`) created under the derived name passes
        `environment_isolation` (`ok=True`, launcher + prefix pair + no foreign trees) -- the q7mt
        uv/`pyvenv.cfg` boundary for the identity rule is now closed. Still NOT verified: the pinned
        uv 0.13.9 binary and CPython 3.10.21 build never ran here, the cu124 torch wheels were never
        transferred or installed, the PyPI pins could not be fetched because this sandbox blocks DNS
        (uv: "Failed to fetch https://pypi.org/simple/...", os error 11003), the install pass is proven
        only up to uv's own wheel validation for a LOCAL wheel spec, and no torch import / CUDA query /
        checkpoint fetch / mesh export has happened (GPU present: RTX 3080 Laptop, 16384 MiB).
- [x] T-045 objective 4 increment 1 -- standalone Hunyuan3D 2.0 geometry backend (session 2026-11-20-k3f7,
        12:20-12:32): `sculptr/engine/sculptr_hunyuan_backend.py` landed as the module the launcher
        names -- the launcher's `BACKEND_MODULES` import root is the worker script's own directory
        (`sculptr/engine`), so the file resolves and "Backend unavailable" no longer explains a clean
        runner. ComfyUI-native Hunyuan 2.0 kept as a reference table (docs + repackaged id + the
        same checkpoints), never imported; checkpoint pairing derived from the catalog pins, cross
        pair refused; settings bounded; adapter `hunyuan3d_dit` looked up lazily, absence -> plain
        refusal `adapter_unavailable`. Guard `tests/test_hunyuan_geometry_backend.py` 11 cases green,
        suite Ran 143, 0 failed, 21.9 s; `compileall` exit 0; graphify updated. NOT verified: the
        real adapter API (from_pretrained kwargs, sampling keywords, export_mesh), torch, CUDA,
        checkpoint fetch, mesh export. Next increment (exact): provision the adapter's import path
        -- add `hunyuan3d-2` source-archive artifacts to both hunyuan platforms and record ONE
        decision (site-packages unpack vs `adapters/<name>` + backend resolution) in memory.md.
- [x] T-046 territory / region / accept-terms removal, then separate runtime diagnosis (session
        2026-11-20-w9zt, 13:55-14:20): runner-level policy deleted across the live path -- the drawn
        "Accept terms" row and the settings flag in `properties.py`/`ui.py`, the operator declaration
        in `operators.py` (`_runner_declaration()` now takes no settings), the bridge payload
        narrowing, `protocol._validate_runner` (no `acknowledged` type check), `engine/runtime_setup.py`
        provisioning (no `denied`, no `RuntimeGateError`, notices recorded as information only),
        `engine/daemon.py` (gate branch gone), `runtime.py` (`license_gate(rule, ack)` ->
        `license_notice(rule)`, keys subset of `{license, license_url, code_url, note}`, no
        `allowed`/`reason`/`message`; `estimate`/`eligible_profiles`/`status` carry no verdict).
        Model-level hub invariant (`license_required`/`license_authorized`, `LicenseAuthorizationError`,
        `http_451`) kept inert and untouched -- out of scope. Migration: `transfers.DEPRECATED_AUTHORITY_KEYS
        = ("territory","region","country","acknowledged","declared_by")` + `_authority()` applied at
        `IntentJournal.load`, `TransferStateJournal.load`, `begin()`, `request_pinned()`, so journals an
        older build wrote (`"territory":"united-states"`) read back pruned and no control revives.
        Guard swapped: `tests/test_runtime_license_gate.py` deleted (subject gone), `tests/test_runner_no_gating.py`
        (13 cases) landed, `tests/test_ui_runner_failure_text.py` (14 cases) pins the live failure rows against
        both archived messages (`ui_helpers._CAUSE_WHOLE_MAX_CHARS` = 70 keeps a short self-named refusal whole)
        -- the no-gating guard covers a live-module name scan, AST no `toggle=True` in `_draw_runner_card`, view arity,
        verdict-free notice, legacy payload accepted-and-ignored, journal keys pruned while
        `license_authorized` survives, adapter code never a downloaded artifact. Failure text made
        technical: `ui_helpers.failure_cause`/`failure_stage` + three explicit rows (cause / stage /
        hint) + Diagnostics button to the folder with `engine.log`, `bridge.log`, job archives.
        Verified: `compileall` exit 0; suite `Ran 163 tests in 21.903s`, `FAILED (failures=1, errors=5)`
        -- the six reds are ALL pre-existing in the uncommitted hunyuan increment
        (`tests/test_hunyuan_geometry_backend.py`: 5 ERROR + 1 FAIL `test_half_installed_checkpoint_refused`),
        reported not fixed; this increment's own guards green. Live cause of the stale UI: the installed
        extension was already byte-equal to the repo and contained no `territor`, so the Territory dropdown
        was a stale in-memory registration in the un-reloaded session (module still in `sys.modules`,
        `__pycache__` under both copies); "Accept terms" and the License section were real registered
        code. Installed tree re-synced from the repo (22 files hash-equal) with both `__pycache__` trees
        cleared. Live Blender 5.2 lifecycle proven (`blender -b --python unsloth-tmp/live_gating_probe.py`,
        plus `legacy_blend_writer.py` -> `legacy_build.blend` loaded back): 19 settings properties, none
        of the removed controls, no revived value from a legacy `.blend`, same 19 after a
        unregister/register cycle, Models tab draws Folder / Models / License (License passive), 19
        operators registered with `runtime_action` + `initialize_engine` + `recover_engine` +
        `open_diagnostics` and the install/cancel/resume/repair/update/uninstall/status/health enum intact.
        Runtime failure diagnosed, NOT fixed: (1) live loop -- twelve `resume-*.json` archives 30 s apart,
        `model_id=runner` `action=download_model` `phase=error` `error_code=engine_error`
        `Unknown model: runner`, engine.log pairs `transfer_resume transfer=t-bcf089e... model_id=runner
        from_state=active completed_bytes=2596950983 total_bytes=5263473541` with
        `job_failed ... ValueError: Unknown model: runner`; the daemon's transfer-resume sweep
        (`engine/daemon.py` ~line 605) re-enqueues the runner provisioning transfer as `download_model`,
        which `catalog.get_model` cannot resolve. (2) older 2026-11-15 archive `63bb0458...json`:
        `Download failed for hunyuan3d-dit-v2-1/model.fp16.ckpt after 6 attempts: [WinError 5] Access is
        denied` on the `...states\*.json` rename -- `transfers._write` via `process.replace_atomic`.
        Both pre-existing, neither caused by this increment. Exact next step: route a transfer whose
        `model_id` is `RUNNER_MODEL_ID` to the runner channel (`_runtime`, `runtime_repair`/`runtime_install`)
        in that sweep, then raise the `replace_atomic` retry budget or share the handle. Docs synced:
        README-2.md notices paragraph rewritten from "Until you accept, the workers stay blocked" to the
        passive-notice wording that matches the live card.

## T-065 thumbnails - API facts, debug findings, and what stays human (2026-11-26)

- DONE: installed extension re-synced and hash-proved 28/28 (SHA-256, `__pycache__` excluded): `stages.py`,
  `workflow.py` installed; 0 missing / 0 extra / 0 differing; Blender closed first; no weight, environment,
  journal or output touched; no model deleted, no storage cleanup run.
- DONE: thumbnails. Blender 5.2 HAS `bpy.utils.previews` - the earlier "missing" report was a HEADLESS artifact
  (`icon_id` 0 in `-b`, 1102/1103 windowed). `ui.py` feeds the tile rows Blender's own preview through
  `label(icon_value=...)`; pool opened lazily, keyed `sculptr/<slot>/<path>` (same file = one load = one id),
  `del collection[key]` evicts a replaced file, `previews.remove(collection)` in `release_preview_cache()` runs at
  unregister. `tests/test_input_preview_cache.py` (5 cases) + corrected tile-test docstring.
- DEBUG RECORD (researched before retrying, per law): upstream projects.blender.org blender#159758 / #159759
  ("5.2 `previews.load(...,'IMAGE')` silently fails to show the preview; works in 5.1") and #159398
  ("`bl_icon_value` broken for panels"). Local windowed run contradicts the API half (ids are real, buffers real),
  so the reports stand as evidence about RENDERING only.
- DEAD END, recorded not retried: proving icon pixels reach the screen programmatically. A freshly registered
  VIEW_3D/UI panel is never entered in the draw pass of an idle windowed run (`draw_calls` 0 across two
  `area.tag_redraw()` calls - the same call the add-on uses to make its sidebar live; no redraw entry point in the
  5.2 window manager, `bpy.context.request_redraw` absent). Also Blender 5.2 caches `--python` scripts under
  `unsloth-tmp\__pycache__`, so edited probes ran stale bytecode three times; `--python-expr exec(open(...))` avoids
  that. Neither dead end blocks the landed code, which the probes and the suite both exercise.
- HUMAN, unresolved by law (§12): whether a source thumbnail is visible in the Generate tiles in Blender 5.2, and the
  Generate -> Cancel -> GLB -> cleanup walkthrough. Report the checklist; do not declare it from unit tests.
- STOP conditions still honored: no downloads, no deletions, no commits or pushes, no inference rewrite.

- [x] P5 registry `sculptr/locations.py` + readiness external answers (`external_location_stale`) — 688 suite OK
- [x] P5 inference propagation: daemon request root + `artifact_paths`, backend loader assertion, storage junction guard
- [x] P5 UI: snapshot `artifact_locations`, Models-tab source row + per-pin action buttons, operator `sculptr.location_action`
- [x] P5 regression tests: `tests/test_external_artifact_locations.py` (19 fixtures, temporary only)
- [ ] P6/P7 carryover owed to the human: manual GUI checks (Results rows, Retry Import isolation, settings round-trip, per-job stage rows, geometry-rule refusal, Tasks head-line) + new Models-tab source row / location buttons
- [ ] Next: P6 gate review by the user; P7 only after that review
