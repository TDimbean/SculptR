# Project Handoff
## Current session summary -- 2026-12-06-t074b (T-074 ADDENDUM CLOSED -- operator return contract complete against Blender 5.2's REAL enum; refusals now answer CANCELLED+WARNING; Locate/Relocate verified end-to-end in real Blender 49/49; deploy synced; human GUI acceptance owed; T-075 NOT started)

The addendum's observed failure (`SCULPTR_OT_location_action.execute: incompatible return value:
'WINDOW_UPDATE'`) was fixed in the previous session; this session closed the four gaps the addendum's
requirements exposed against the real API. Details: `.handoff/log/2026-12-06-t074.md` "Addendum session 2".

**The real enum, read from the build itself.** Blender 5.2.3's validation names FIVE valid operator
results: `('RUNNING_MODAL', 'CANCELLED', 'FINISHED', 'PASS_THROUGH', 'INTERFACE')` -- captured from a
dummy operator's own error in `unsloth-tmp/t074_addendum_enum_probe.py`, with `{'INTERFACE'}` accepted
as positive control. The unit test's hardcoded set was missing INTERFACE; it now carries the real five
with provenance. Dispatch semantics settled empirically + by the 5.2 API docs: scripted `bpy.ops` calls
run `execute()` directly and SKIP `invoke()` (even `'INVOKE_DEFAULT'` degrades in background); buttons
follow `UILayout.operator_context` (invoke in most cases) and the file selector "calls
Operator.execute when the user confirms" -- so the picker design is reachable from the GUI and the
headless dispatches exercise the picker's confirmed-selection frame. Opening the picker in a visible
window stays human-owed. Also: 5.2 refuses direct operator-class instantiation -- probes dispatch via
`bpy.ops` only.

**Per-kind outcome contract (operators.py).** `_LOCATION_SUCCESS_MARKERS` maps each action to its
answer's success key (located/relocated/applied/unregistered/removed); execute() now answers
`{"FINISHED"}` only when the action completed and `{"CANCELLED"}` when the locations state machine
refused it, reporting the refusal reason as WARNING (INFO stays for successes). The old line answered
FINISHED for EVERY dict, refusals included. Safe by construction -- every refusal changes nothing
(verify-before-write; refused selections keep the previous answer), which is CANCELLED's documented
meaning. **Requirement 5 answered:** the historical errored call HAD already updated the registry --
the return-value check ran after execute()'s body -- so that error was cosmetic (work done, reporting
failed); `register()`'s already-registered branch plus verify-before-write prevent duplication and
overwrite on retry, now pinned twice (unit + real dispatch).

**Audit (requirement 6).** `SCULPTR_OT_change_models_folder` inspected by hand: clean (RUNNING_MODAL
picker, CANCELLED/FINISHED, `bpy.ops.wm.path_open` delegation is a supported mechanism). The probe now
scans every SCULPTR_OT execute/invoke/modal return literal in the INSTALLED package against the real
enum on every run.

**Verification.** tests/test_location_action_props.py 9 -> 18 (real-enum set; unverified-file tightened
to CANCELLED+WARNING; managed refusal/acceptance; unconfirmed-removal deletes nothing; confirmed
removal; unregistered unregister; four invoke() tests: picker RUNNING_MODAL x2, confirm arm,
fall-through). Probe 35 -> 49 checks (three real-enum checks + eleven real `bpy.ops` dispatches:
registration, repeat-no-duplicate, invalid-file/missing-target/unknown-action refusals, relocate
happy+refused, verify, managed, unregister x2). First probe run 47/49 -- both failures were probe
assertion bugs (identically-named fixture zoo directories), not operator defects; second run **49/49
PASS** on the installed copy. Suite `8 failed, 743 passed` -- the 8 are the recorded environmental
baseline, 743 = 742 + 9 new tests. A pre-existing order-dependent stub collision (test_ui_stage_cards
+ test_auto_import_verification in reverse CLI order) was found, proven pre-existing by reverting the
session's edit, and left as-is (alphabetical/full-suite order unaffected). graphify updated; deploy
synced with Blender closed (repo=30 copied=1 mismatch=0 extra=0).

**Owed (human, visible Blender window only):** `.handoff/manual-gui-checks-t074.md` sections 1-3 as
rewritten -- stage cards; Target Vertices on a real generation; Locate/Relocate with the picker OPENING
(headless can never prove that step), browser-cancel changes nothing, wrong-file WARNING refusal,
relocate row follows, confirm-dialog cancel, Verify Checksums row. **T-075 input unchanged (B/C,
recorded not debugged): T-075 -- Cleanup Review and Generation Failure Diagnostics. Do not start it.**

## Previous session summary -- 2026-12-06-t074 (T-074 VERIFICATION CLOSED -- suite green modulo baseline, both location-operator exceptions fixed, 1,000-vertex target implemented accurately, deploy synced, real-Blender probe 35/35; human GUI acceptance owed; T-075 NOT started)

Verification chain from the 2026-12-05 emergency save closed in one session (details:
`.handoff/log/2026-12-06-t074.md`). Suite `Ran 742 tests` (703 + 39 new) with ONLY the eight
recorded environmental failures -- names AND causes identical to the 2026-12-04 baseline (four
lock/stop identity probes seeing live foreign locks, two NVML/VRAM sampling tests, two runner
child-env probes polluted by the Unsloth Studio interpreter); the previous session's unverified
stage-slice fix is now verified green; nothing weakened. Graphify updated (3882 nodes / 10866
edges / 141 communities).

**Second location-operator exception FIXED.** `SCULPTR_OT_location_action.execute` returned
`{"WINDOW_UPDATE"}` at two exits -- not a Blender 5.2 operator identifier (valid set: RUNNING_MODAL
/ CANCELLED / FINISHED / PASS_THROUGH) -- which is exactly the GUI-reported
`SCULPTR_OT_location_action.execute: incompatible return value: 'WINDOW_UPDATE'`. Both exits now
return FINISHED; every operator exit in the package was audited (these were the only invalid ones);
regression-pinned three ways: AST scan of every operator return in `operators.py`, behaviour tests
of execute's exits, and a real-Blender probe check. Locate/Relocate stay functional, and a repeated
or errored-then-retried Locate registers a place exactly once (behaviour tests through the real
locations state machine; `register()`'s already-registered branch is the guarantee, now pinned).

**1,000-vertex target implemented accurately -- not a relabel.** The pinned adapter sources on disk
were read: both generations sample marching cubes at a fixed octree resolution and export through
`export_to_trimesh` with NO face reduction applied (FaceReducer/reduce_face exist in hy3dshape but
the trimesh path never calls them), so the old `faces` control was a recorded budget the engine
never consumed and "2,000 faces ~ 1,000 vertices" assumed a vertex:face ratio that does not exist.
Now: scene property `vertex_target` (0 = as sampled -- current high-quality behaviour preserved;
positive = decimate toward N); the engine decimates the sampled mesh with pymeshlab quadric edge
collapse (ALREADY a pinned hy3dshape dependency inside the runner environment -- no new backend, no
download), +-10% tolerance where exact topology is impossible, and a decimation failure keeps the
sampled mesh AND SAYS SO in the progress row instead of exporting a wrong size silently; the export
progress sentence always reports the ACTUAL vertex and face counts reached. Protocol types the key
(0 or 1000..1,000,000; absent = legacy command), the payload carries it, persistence defaults it to
0, and the Generate panel row is now `Target Vertices`. `faces` stays end-to-end as the legacy
recorded budget (property/protocol/record untouched -- no scope expansion), its description no
longer claims a 2:1 ratio. Quality/fast-high-ultra options untouched.

**New regression coverage (39 tests).** `tests/test_location_action_props.py` (9): Bug A AST
discipline (ui.py sets only declared props on location_action handles, function-scoped), every
operator exit valid + no invalid identifier anywhere in the package, execute return-value behaviour
including verify/locate/refusal paths, and locate-once semantics. `tests/test_vertex_target.py`
(18): protocol typing at the floor/ceiling, backend parsing/counting/reduction/reporting with
injected fake pymeshlab/trimesh (call shape pinned: `targetvertexnum`, PLY round trip), payload +
persistence + property contract, settings panel draws the new row and no face row.
`tests/test_ui_stage_cards.py` (12): four stages in order, one card per stage with real checkbox
properties (mesh = derived union, not a stored flag), variant selector mutual exclusion, disclosure
toggle + unknown-stage refusal, single-image mode hides L/R/B destination controls while four-view
keeps four independent ones, unavailable location actions carry their reason in their own text.

**Deployment.** Blender closed (0 processes); `unsloth-tmp/t070_sync_deploy.py`: repo=30
copied=7 mismatch=0 extra=0. Real-Blender headless probe on the INSTALLED copy (5.2.3 LTS):
**35/35 PASS** -- registration, all operators, location_action RNA props (filepath FILE_PATH, NO
model_id), picker contract, stage operators through bpy.ops returning FINISHED and refusing
invalid input, enum identifiers (variant/quality/image_mode/progress styles), panels, vertex_target
property + RNA bounds + protocol floor in the installed copy, backend actual-count reporting +
pinned pymeshlab, installed tree compiles 30/30 (`unsloth-tmp/t074_gui_acceptance.py` / `.json`).

**Owed (human, visible Blender window only):** `.handoff/manual-gui-checks-t074.md` -- stage-card
layout/order/overlap and console cleanliness; Target Vertices on a REAL generation (actual counts in
the task queue, tolerance honest); Locate/Relocate picker + retry-does-not-duplicate + Verify
Checksums row (carried from T-073). Headless tests prove registration and plumbing, NOT visual
layout or a real decimation result.

**T-075 input (captured, NOT debugged):** Bug B "Review cleanup fails 54 tasks" (user-reported;
paths storage.py plan_cleanup(582)/apply_cleanup(675), daemon storage_cleanup dispatch (2054));
Bug C "Background preparation exited with code 103" (daemon.py:3421 raises when the segmenter
child exits without writing `views-state.json`; spawn ~3393). Next task after this:
**T-075 -- Cleanup Review and Generation Failure Diagnostics**. Do not start it.

## Previous session summary -- 2026-12-05-t074 (P7/P8 LANDED IN REPO, UNCOMMITTED, VERIFICATION INCOMPLETE -- emergency save at context limit)

P7: the Models tab now draws four workflow STAGES (`workflow.STAGES`: Background Removal, Mesh Generation,
Enhance Detail, Texture Painting) instead of five component cards; each stage card carries a real checkbox
(the mesh stage's is the derived `mesh_stage_enabled` union over its two geometry identities), a model
selector (`sculptr.stage_variant`; mesh only -- other stages state that no alternative is supported), a
readiness headline/reason, and an expandable dependency/file list plus diagnostics (`sculptr.stage_expand`).
The shared component body (operation row, bar, VRAM note, actions, location rows) is one drawer used by every
stage. P8: single-image mode hides the Left/Right/Back drop-destination controls and clamps drops to Front;
the historical `Images prepared` row no longer draws over empty inputs; input tiles no longer declare fixed
heights; the geometry control reads "Target Faces" with a 2,000-face floor (~1,000 vertices) and states that
the pinned backends sample at fixed octree resolution so the mesh size stays approximate. Bug A (models-panel
draw exception: ui.py set `operator.model_id` on `sculptr.location_action`, which declares no such property)
is fixed minimally by deleting the spurious assignment; its regression test is still owed. Bugs B
("Review cleanup fails 54 tasks") and C ("Background preparation exited with code 103", daemon.py:3421) are
recorded as T-075 input, not fixed. NOT DONE at save time: full-suite green (one stage-slice assertion in
test_ui_installed_truth was rewritten after the last run), new focused tests, graphify update, real-Blender
probe, deploy sync + sha256, Bug B/C evidence capture, GUI acceptance checklist. Next task after this:
**T-075 -- Cleanup Review and Generation Failure Diagnostics**. Do not start it.



## Previous session summary -- 2026-12-05-t073 closeout part 2 (T-073 P5 integration FINAL CLOSEOUT -- deploy synced, real-Blender registration proven, external-inference E2E staged for human re-run; P7/P8 NOT started)

All five closeout items done; details in `.handoff/log/2026-12-04-t073.md` "Closeout part 2". Deploy: Blender closed, installed extension sha256-identical to repo (30 files, 0 mismatch, 0 extra). Headless probe on the INSTALLED copy in real Blender 5.2.3: 28/28 PASS -- and it caught a REAL bug the earlier passes missed: `SCULPTR_OT_location_action.path` used `subtype="path"`, which Blender 5.2 RNA rejects (only FILE_PATH/DIR_PATH/FILE_NAME/BYTE_STRING/PASSWORD/NONE), so the operator's properties failed to register in real Blender; fixed to `FILE_PATH`, redeployed, green. Cancellation review: `verify_full` already checks cancellation every 2 MiB block with truthful byte progress; a cancelled pass writes nothing (prior verified records stand; half-hashed files never move state). External-inference evidence recorded (zoo hardlink places, resolved loader root `unsloth-tmp\t073_external_zoo`, digest/verify_full/preprocessing all passed, backend consumed the zoo paths per `inference_artifact_roots`; failure is 0xC0000005 in the fp32 DiT `linear.__init__` under commit exhaustion -- identical for managed store and pure upstream, NOT a SculptR defect). NO inference success claimed. Standalone repeatable E2E `unsloth-tmp/t073_e2e_standalone.py` + `run_t073_e2e.bat`: gates on >=10 GB commit free, refuses without touching anything, cleans up its registrations even when refused, reports source paths / loader root / commit before-after / final status / GLB magic+length validity to `t073_e2e_report.json`; dry-run proved gate+cleanup (refused at 8.4 GB; llama-server 19.6 GB untouched). Regression: `8 failed, 694 passed` -- the same eight environmental names as the recorded clean baseline (engine lock/stop identity probes vs live foreign locks, NVML/VRAM sampling, two runner child-env probes polluted by the Unsloth Studio interpreter), 0 new. graphify updated (3749 nodes). OWED (human, visible Blender window only): picker opens for Locate/Relocate and a good selection updates the row; Verify Checksums shows an `X of Y bytes` task-queue row with final verdict; cancel mid-verify stops truthfully. Then the human runs the E2E after freeing commit memory; only a valid GLB may be called success. Do NOT start P7/P8; no model pin, readiness or scheduler change was made.

## Previous session summary -- 2026-11-29-t072 (T-072 Phase A + Phase B + review adjustments + P4 registry + P6 shared snapshot/registry integration + install-lock identity DONE -- STOP FOR REVIEW before P5/P7/P8/P3)

Architecture audit, Phase A (isolation + persistence), the seven review decisions, Phase B (per-generation stage selection) with its four review adjustments, P4 (generic model registry on ONE readiness evaluator), and P6 (shared snapshot-scoped artifact truths through `stage_registry`/`component_state`/`aggregate`, superseded per-component readiness paths removed in the bridge, historical `Unknown` separated from current `Unavailable`, install-lock recovery now liveness + process identity with a PID-reuse guard that reclaims a recycled/corpse holder and names it in the Tasks head-line). Still no inference rewrite, no downloads, no model pin change, no destructive live-store cleanup, no commit/push. Suite `Ran 669 tests in 53.070s OK` (648 + 20 new + 1 idle-panel pin, 0 failed, nothing weakened); `graphify update .` -> 3405 nodes / 8512 edges / 135 communities; deployed copy re-synced with Blender closed (0 blender processes), **29/29 sha256-identical** (`repo=29 copied=7 mismatch=0 extra=0`), installed tree byte-compiles 29/29. Details: `.handoff/log/2026-11-29-t072.md`.


* **Confirmed cause of the cross-project import** (live-store probe `unsloth-tmp/t072_store_audit.py` -> `t072_store_audit.json`): `operators._auto_import_poll` runs per Blender process; in a fresh project `settings.generation_job_id` is always empty (the pointer props are `SKIP_SAVE`), so it called `_recoverable_result(jobs)`, which returned the NEWEST completed `generate` row whose GLB still exists in the GLOBAL transport tree. The archived rows carry no document identity at all (keys: `action, completed_bytes, images_*, job_id, message, model_id, output, percent, phase, schema, stage_started_at, status, total_bytes, updated_at, views_prepared`) — 19 generate rows, 4 transport directories still holding a GLB, which is exactly what a new window auto-imports today.
* **Reused, not duplicated**: `JobStateWriter`/`StateJournal` stays the single durable job record (now also carries `destination` + `import_state`); `protocol.atomic_write_json`/`read_json` are the settings primitives; `bpy.app.handlers` + `bpy.app.timers` stay the only main-thread hooks; `ui_helpers.find_job/iter_jobs/result_path`, `SCULPTR_PT_progress`/`stage_view`, and `workflow.COMPONENTS`+`readiness` remain the single authorities.
* **New Blender-side modules**: `sculptr/ownership.py` (document token + `scene.session_uid` + pid + `bpy.data.filepath`; `load_pre`/`load_post`/`blend_import_post`/`save_post` owned once idempotently; `authorized()` = token match else saved-path+scene, and a row naming no token is never auto-imported; `invalidate_scene_state()` clears only `SCENE_OWNED_PROPERTIES` and cancels no job) and `sculptr/persistence.py` (`CONFIG/sculptr/settings.json`, `schema 1`, `global` vs `last_used`, atomic + debounced 1.0 s + fingerprint-gated, `exit_pre` flush; add-on preferences rejected because they would force-save the user's preferences).
* **Contract extended, same writers**: generate/enhance submits carry `"destination": describe()`; `protocol._validate_destination` types it; `_validate_transport` accepts `import_state`/`detail`; `bridge._TRANSPORT_PAYLOAD_KEYS` gained them; `daemon._transport_finalize` inherits the archived `destination` so a clean-up cannot anonymise a record and writes the Blender-side import verdict.
* **UI**: new `SCULPTR_PT_results` (Generate tab, bl_order 5) lists up to three on-disk results labelled `this project` / `another project` / `older build` with per-row `sculptr.import_result` + `sculptr.save_glb`; `_poll_runtime` notes settings on the existing 0.5 s main-thread timer. Suite icon audit caught `FILE_SAVE` (absent from this build's 1033 icon names) -> `FILE_FOLDER`.
* **Real-build facts**: headless probes `unsloth-tmp/t072_register_probe.py` (register/unregister handler counts 1→2→1 / 2→3→2 / 0→1→0 / 0→1→0, double `start()` idempotent, `authorized(self)` True vs foreign False, settings document written with `schema 1` and `last_used` distinct from `global`, debounce + `exit_pre` flush verified, only `settings.json` left in the directory) and `t072_lifecycle_probe.py` (Blender 5.2 `bpy.data` has ONLY `filepath`/`is_saved` — no `file_write`/`file_load`/`file_save`/`file_open`; `bpy.app.handlers` has no `run_function` — so a headless project-open cannot be simulated; wiring proven by registration).
* **PHASE B -- per-generation stage selection**: the job's durable record now names the stages it was queued with (`JobStateWriter._state` writes `workflow` + `geometry_component`; continuation commands inherit them, `_transport_finalize` passes them into all six writes; `protocol` bounds the list), `stages.stage_view` answers the five rows from the JOB's record (the panel's own view only for a legacy row that names none) so a checkbox moved mid-run cannot move a stage that already ran or was skipped, and the geometry row names the mode the request actually fed. `workflow.stage_selection(enabled)` is the one stage rule for one job, kept apart from `plan`/`plan_is_valid` (provisioning may hold both geometry checkpoints); checking both geometry modes is refused with the same sentence at the Generate button (nothing queued, no scene state opened) and in `EngineDaemon._inference` before any preprocessing. The payload's stage set now carries the geometry mode the request's images selected, so `workflow`, `geometry_component` and `model_id` agree (`_workflow_enabled`, the raw checkbox read, is unchanged).
* **P4 -- generic model registry by workflow stage**: `readiness.stage_readiness(models_root, requirements)` is now the ONLY place a stage's installed/verified/environments/ready is decided (it decides from the requirements it is handed and reads nothing of its own); `workflow.component_requirements(component_id)` states the ask from `COMPONENTS` + derived profiles, and `workflow.component_state` delegates, so the registry imports no artifact evaluator at all and cannot hold a second readiness opinion. `workflow.stage_registry(models_root, platform)` is the generic stage-oriented surface (one row per stage in registry order, each keyed by model identity) that the Models page redesign, the bridge snapshot and the task queue will read instead of walking the store or deciding readiness again. Provisioning and the registry still hold BOTH geometry checkpoints side by side with distinct model identities while one job refuses them.
* **P6 -- one reading per snapshot, one lock authority**: `readiness.stage_readiness(models_root, requirements, *, truths=None)` is still the only stage decision and now accepts the artifact truths the snapshot already evaluated; `workflow.component_state`/`stage_registry`/`aggregate` pass that shared evidence (`stage_registry` evaluates `model_artifacts` once per reading); `bridge.workflow_view` reads `stage_registry(root, key, truths=self._readiness()[0])` so the store is walked once per snapshot and the superseded per-component loop plus the bridge's `WORKFLOW_COMPONENTS` import are gone; `bridge._install_lock` and `EngineDaemon._install_lock_holder` share the single rule `process.lock_identity`. Historical vs current: `stage_view` answers `Unknown` (with the capability gap as a secondary `detail_secondary`) only for a job record that names no stages; `Skipped` stays record-backed, `Unavailable` stays the capability gap for a named stage and for the idle panel. Install-lock recovery: `process_creation_time` (Windows `GetProcessTimes` creation ticks on an `OpenProcess` handle, WOW64 epoch 1601-01-01 = 11,644,473,600 s from 1970, empirically confirmed; `/proc` on Linux; a future answer refuses) makes the PID-reuse guard real -- `_runtime_lock` reclaims only a corpse or a recycled number and logs `holder_identity`, and the Tasks head-line says "no live process (left by 13920)" for a corpse vs "left by an ended process (pid 13920 recycled)" for a tenant.
* **Owed**: review gate before P5–P8 and P3 (artifact management + external verified checkpoints shareable with tools like ComfyUI while SculptR's Python/PyTorch environments stay isolated, Models redesign reading `stage_registry` + stale install-lock recovery `left by 13920`, mutually-exclusive geometry selection in the Generate panel without mutating properties during drawing + disabled-control explanations, image layout/input-mode clarity, automatic input inspection); human GUI pass for the Results rows, the geometry-mode refusal row, the per-job stage rows, and the settings round-trip.

## Previous session -- 2026-11-29-t071 (T-071 Models-tab progress-style enum -- DONE; GUI sentence confirmation human)

Targeted presentation repair: the Models tab read `Presentation: this Blender build does not accept the type 'Bar'.`. No model provisioning, no downloads, no inference, no task-scheduler change, no commit/push, no destructive cleanup. Suite `Ran 601 tests in 51.982s OK` (590 baseline + 11 new, 0 failed, nothing weakened); `graphify update .` -> 3118 nodes / 8024 edges / 124 communities; deployed copy re-synced with Blender closed (0 blender processes), **27/27 sha256-identical** (`ui.py`, `ui_helpers.py` copied, mismatch 0, extra 0).

* **Cause, from Blender 5.2's own metadata** (headless `-b -X --python`, probe `unsloth-tmp/t071_rna_progress_params.py`): `UILayout.bl_rna.functions` → `progress` → parameter `type` enum items are `identifier='BAR' name='Bar'`, `identifier='RING' name='Ring'`, default `'BAR'`. RNA takes the IDENTIFIER; `progress(type="Bar")` raises TypeError inside `draw()`.
* **Audit**: five `UILayout.progress` call sites in `sculptr/ui.py` (556 / 670 / 673 / 1668 / 2115 / 2323) — only `_row_progress` carries `type=`; the other four take Blender's default. One dynamic producer: `_card_activity` (six returns: queued, paused, files-measured, bytes-measured, counter-less, idle). `sculptr/engine/hub.py:959 hooks.progress(...)` is a byte callback, unrelated.
* **Fix**: `ui_helpers` owns the vocabulary `PROGRESS_BAR/PROGRESS_RING/PROGRESS_STYLES/PROGRESS_STYLE_DEFAULT` + `progress_style()` (None off-enum) + `PROGRESS_STYLE_NAMES` (bl_rna names, only to recognize an obsolete request); `_card_activity` returns the identifiers; `_row_progress` checks the style BEFORE the enum call, keeps the slot with Blender's default so the button row never reflows, still recovers a genuine TypeError, and `_resolve_progress_style` retracts a recorded sentence once the panel draws an identifier — so the resolved `'Bar'` claim stops alerting while a still-true icon gap (`icon 'WRENCH'`) is never silenced.
* **Tests**: new `tests/test_ui_progress_style_identifiers.py` (11) — RNA vocabulary vs the build, names answer None, per-state style choice (RING only counter-less), an `RNAEnumLayout` that raises RNA's own TypeError outside BAR/RING draws both styles with one slot and surviving presses, a producer handing `"Bar"` never reaches the enum, resolution of a stale sentence, and an AST scan over `sculptr/ui.py` + `sculptr/ui_helpers.py` blocking a non-identifier `type=`, a display name returned as a style, and any computed style that skips `progress_style`. Stale pins restated with CHANGED WITH T-071 comments in `test_ui_task_queue.py` (stub default + `row[3]` assertions), `test_ui_card_geometry.py`, `test_ui_installed_truth.py`, `test_ui_error_rows.py`, `test_ui_icon_presentation_guard.py`, `test_operation_card_words.py`.
* **Real-Build proof after sync**: installed copy reports enum `('BAR','RING')` default `'BAR'`, `PROGRESS_STYLES` matches, `progress_style('Bar') is None`, `_card_activity` source returns no display name, `sculptr.register()` ok, `SCULPTR_PT_models` present in `bpy.types`. No UILayout instance is reachable in `-b` or in a windowed `--python` run (`bpy.context.ui`/`ui_list` None at a 3 s timer), so the drawn row still belongs to the human GUI pass.
* **Owed**: the human opens Blender and confirms the Models tab shows no `Presentation: ... type ...` sentence over a live job.

## Previous session summaries (newest first)

### 2026-11-29-t070 (T-070 trustworthy generation state, Blender import, cache operations -- DONE in code; GUI click-through human)

Targeted integration repair after a real generation left a GLB that never imported; no Hunyuan inference rewrite, no FeyNoBg rewrite, no dependency-planner rewrite, no downloads, no model pin change, no commit/push, no destructive live cleanup. Suite `Ran 590 tests in 52.790s OK` (0 failed, 0 skipped, nothing weakened); `graphify update .` -> 3057 nodes / 7924 edges / 116 communities; deployed copy re-synced with Blender closed (0 blender processes), **27/27 sha256-identical** -- and the build the user had tested was proven to be the pre-T-070 one (2026-11-28 21:27: 21 identical / 6 drift = exactly the six modules T-070 changed).

* **P0 real failing boundary**: `inference_completed` -> archive -> snapshot -> poll never reached `bpy.ops.import_scene.gltf`. Cause: `sculptr/engine/segmenter_runner.py` ends its half with `state.write("completed","preprocess",images_completed=...)`, `_forward_preprocess_state` forwarded that literal `completed`, and `JobStateWriter.update` sealed the record there -- the live job `c145d7da8fad4ed5b3dd6fcbda4e7c9d` archived `status="completed", phase="preprocess", message="Backgrounds prepared: 1 removed, 0 preserved"` with **no `output` key**, so `_auto_import_poll` read `recovering`, `_transport_finalize` refused with `transport_unfinished`, and the UI said `Import failed · Recovery available` while the GLB (5,527,960 B) sat in `.sculptr/transport/9304eab41b144722af2634512233387f/`. Fix: `JobStateWriter._job_status(status, phase)` maps a mid-job `completed` for an inference action (`generate`/`repaint_texture`/`enhance_detail`) back to that action's progress status unless `stage_of(...) == FINAL_STAGE`, so only `finalize` closes the record. Import then hardened for Blender 5.2.3 facts and run on the MAIN thread (`bpy.app.timers` 2 s + the retry/import operators): the importer's `{'FINISHED'}` return is required, added mesh datablocks must be non-empty, must be present in a view layer this scene owns, must be visible and genuinely selectable (`select_set` then read `select_get`); `scene.render.textures.pack()` **does not exist in 5.2** (`RenderSettings.textures` removed) so the keep/clean rule became image-node evidence -- `_transport_images_still_needed(scene, transport)` lists images still resolving inside the job's folder and the request carries `decision="keep"|"clean"`.
* **P1 one authority**: the five rows already read ONE job (`find_job(_SNAPSHOT, settings.generation_job_id)` + one `stage_view`); they disagreed because the ENGINE record was stale/mid-stage, not because of different jobs. Lifecycle now persists `queued -> preprocessing -> inference -> postprocessing -> import_pending -> importing -> imported` plus failure/cancellation with state, start/update stamps, worker identity, counters, current activity, failure reason; a completed stage is never reset to `Waiting`; `Mesh Generation — Completed` requires a real inference success; overall `Completed` requires a successful import; geometry + import failure reads `Geometry completed · Blender import failed · Recovery available` with the recorded cause (`import_detail`, hidden SKIP_SAVE scene property).
* **P2/P4**: `_poll_runtime` (0.2 s first, 0.5 s persistent) is the single main-thread timer carrying the bridge read and the repaint; it tags a View3D redraw only when the snapshot changed or `blocking_work` is non-empty (idle store paints nothing). `system.clear_cache(models_root, progress, cancelled, protected)` replaced the blind `shutil.rmtree`: counted enumeration, `Clearing cache · N / M files` and `· N seconds elapsed` through the daemon's own `progress` closure, protected live job workspaces (`_protected_cache_paths` spares `.sculptr/cache/jobs/<id>` whose session state is non-terminal -- the blind wipe used to be able to delete a running generation's cut-out views), bottom-up pruning of only emptied directories, cancellation honoured between files, and a facts dict (files/bytes/removed/skipped/walk/remove seconds) written into the terminal message and the `cache_cleared` / `clear_cache_waiting` log events.
* **Live read-only evidence (no destructive run)**: `.sculptr/cache` = 4 files / 3,074 B (walk 0.000 s) so today's Clear Cache has nothing slow to delete; the 16.1 GB is `.sculptr/runner/cache` (`UV_CACHE_DIR`, 57,166 files / 4,938 dirs, 0.413 s) and Clear Cache never reaches it -- no uv regeneration; `.sculptr/runner` = 137,480 files / 52.2 GB is what the storage walk costs (0.995 s warm, 5.71 s cold); `.sculptr/envs` is empty because environments live under `.sculptr/runner/envs`.
* **P5 proof, headless Blender 5.2.3 with the GUI closed** (`unsloth-tmp/t070_p5_e2e.py`, log `t070_p5_e2e.log`): known GLB imported first through the add-on's own `_import_glb` (`1 mesh(es) with 153525 vertices`, `world` EMPTY + `geometry_0` MESH in the view layer, selectable); truncated copy refuses honestly (`RuntimeError: Error: Bad GLB: file size doesn't match`) and `Retry Import` recovers on isolated fixture copies with the live transport untouched; real generation job `40b963a314364104a6e64792a571cdf7` -- engine log `job_start` 12:57:36 -> `preprocessing_completed removed=0 preserved=1` -> `inference_start` (runtime `stack-cpython-3.10-cu124-torch-2.5.1`) -> `inference_completed` 13:01:29, snapshot rows `queued` -> `running/loading` (pin `Tencent-Hunyuan/Hunyuan3D-2.1@82920d64`, VAE pin present, `images_completed 1/1`, `stage_started_at`) -> `running/sampling · Sampling the geometry with 50 diffusion steps` -> `completed/complete · percent 100 · output=....glb`; the import poll then set `import_state="completed"` with `1 mesh(es) with 700563 vertices` and the scene gained `world.002` + `geometry_0.002` (700,563 verts, in layer, selected). `transport_finalize` submitted with `decision="clean"` without raising; the engine retires queued commands when a headless run quits, so the GLB stayed on disk -- nothing was deleted by hand.
* **Tests**: 579 -> 590 green. New `tests/test_clear_cache_reporting.py` (4, isolated temp fixtures) found and fixed a real bug (leaf directories were never pruned, empty shells stayed under the cache); `tests/test_auto_import_verification.py` rebuilt on the real 5.2 shapes (scene owns `objects` AND `view_layers`, `select_set/select_get`, no `render.textures`) with keep/clean/unknown-attribute finalize decisions; `tests/test_engine_runtime_state_forwarding.py` pins the sealing defect.
* **Human step ONLY** (`.handoff/manual-gui-checks-t070.md`): the four checks a headless run cannot settle -- Models tab showing all five cards (the code has no card filter; a raise inside `SCULPTR_PT_models.draw`, whose first statement is `_draw_task_queue(layout)`, is the only mechanism that hides everything, and the RNA calls there now go through `_row_label`/`_row_progress`; the only GUI-only risk left is `progress(type=)` fallback), the `Geometry completed · Blender import failed · Recovery available` rows with `Retry Import`/`Open Output Folder`/`Save GLB`, Clear Cache's counted row and its `did not start · another operation still holds the store` wording, and progress persistence through the poll. STOP -- no commit/push, no downloads, no destructive cleanup, stop after this repair.

## Previous session summary -- 2026-11-28-t069 (T-069 component checkboxes, activity indicators, central task queue -- DONE in code; GUI click-through human)

Focused repair after the T-068 panel still drew squares instead of controls and hid the engine's live work; no inference/download/model redesign, no downloads, no asset removal, no destructive cleanup, no commit/push. Suite `Ran 579 tests in 52.927s OK` (559 preserved + 20 new, nothing skipped); `graphify update .` -> 3013 nodes / 7832 edges / 121 communities; deployed copy re-synced while Blender closed, 27/27 sha256-identical.

* **Real checkboxes (A)**: `ui.CARD_PROPERTY` binds the five components to the `workflow_*` `BoolProperty` group on `bpy.context.scene.sculptr` (properties.py already carried `description`s that say a toggle re-plans only); the card header now draws `UILayout.prop(settings, property, text=label)` -- `bl_rna` confirms `UILayout.prop(data, property, text, …, invert_checkbox)` exists -- so Blender owns the state and its tooltip. Live Blender 5.2.3 (e13b728c6880) probe `unsloth-tmp/t069_live_panel_probe.py`: five BOOL props with declared defaults, each write reads back flipped.
* **Activity indicators (B)**: `_card_activity` draws queued = clock word + readiness Bar (no animation), running-with-counters = `progress(type="Bar")` at the engine's own fraction with `3 of 7 files` / bytes words, running-without-counters = `progress(type="Ring")` whose factor is `(time.monotonic() % 1.6)/1.6` computed in the draw path (pure arithmetic, never a background loop touching `bpy`), and redraw is requested only while `blocking_work` is non-empty in the existing 0.5 s timer poll (an idle panel stops asking). Completed/failed = CHECKMARK/ERROR icon + last reading. `ui_helpers.status_label(status, progress=None, detail, retry)` -- the old `progress=0.0` default printed a fabricated `Checking (0%)`; a percentage now prints only when the engine reported a fraction.
* **Central queue (C-F)**: one authority chain -- the engine lock file records `pid epoch job_id action subject` (`_runtime_lock(self, command)` writes it, `_install_lock_holder()` reads it with `process_alive`), `BridgeClient._blocking_work(lock)` is the live-operation registry (jobs + transfer records, enriched with phase/counters/`waiting_for`/`cancel_effect`), `snapshot()` reads the lock once and publishes `blocking_work` + `install_lock`; the Models tab's `Tasks` section (drawn first, above the cards, `TASK_SLOTS = 3` rows + collapsed `History —` row, NO extra `box()` so the pinned card geometry budget stays <= 12 units/card) consumes that same snapshot, as do the cards, the Engine card, the Folder gate and the Generate gate. Header names the lock holder for the whole section (`install lock held by process <pid> since <HH:MM> (job <id>)`) so every "waiting for" row can point at something identifiable; a stale lock says `install lock names no live process (left by <pid>)`. Cancel calls `bridge.cancel(job_id)` (atomic signal file, pending drop, `cancel_requested` log): queued rows cancel immediately (engine removes the request before any worker, terminal Cancelled, files/resumable data intact), running rows cancel cooperatively, `unpacking/installing/uninstalling` rows show `Cancel acts when this step ends`, transfer records show `no Cancel: no worker owns it` with NO button drawn. T-068's `OPERATION_SLOTS` section removed (superseded).
* **Real-object lifecycle proof (`tests/test_task_queue_lifecycle.py`, 4)** on the live `EngineDaemon` + real pids + real lock file: queued cancel spawns nothing, leaves only the job's own record in the store, writes terminal Cancelled + `queued_cancel`, and consumes its own signal; a live holder is named by pid/job/action/subject and a challenger cannot steal or rewrite the lock; a dead holder reads `stale` (holder_alive False) and is reclaimed with `runtime_lock_reclaimed`, never by age (`runtime_lock_stuck` absent); a request the engine ran leaves no queue row.
* **Tests restated, never weakened** (`CHANGED WITH T-069` labels): five stub Recorders now accept Blender's real `progress(..., factor, text, type)` enum (`Bar|Ring`), the card-keyed Recorder gained `prop()` so journal-driven card keys stay anchored on their label cells, the architecture-recovery reclaim test now pins the lock-file identity tokens, and `test_integration_blender_pipeline.py` got a deterministic wait for the RAM/CPU sampler (assertions unchanged, race gone).
* **Human step ONLY**: GUI click-through in Blender 5.2 -- Tasks rows while two installs queue behind one lock (holder named with pid+job+moment), a queued Cancel clicked, `Cancel acts when this step ends` mid-install, a Ring spinner with no percentage for a counter-less verify, checkbox click re-plans only (installed/verified stay shown), Generate + Folder gates agree with the Tasks rows. Batch `blender -b` has no `bpy.context.ui`, so row rendering cannot be exercised headlessly. STOP -- no commit/push, no downloads, no destructive cleanup.

## Previous session summary -- 2026-11-28-x7d2 (T-068 UI explains the actual system -- DONE in code; GUI click-through human)

Focused repair after a failed real Blender 5.2 manual acceptance test of T-067; no inference rewrite, no downloads, no asset removal, no destructive cleanup, no commit/push. Suite `Ran 559 tests in ~52s OK`; `graphify update .` -> 2928 nodes / 7605 edges / 107 communities; deployed copy 27/27 sha256-identical to repo.

* **P0 crash root cause**: `ui.py:_draw_storage_cleanup` called `actions.operator("sculptr.cleanup_storage", ..., decision="preview", tier="manual")`. Blender 5.2 RNA accepts only `operator,text,text_ctxt,translate,icon,emboss,depress,icon_value,search_weight,properties` on `UILayout.operator`, so the draw raised `TypeError: UILayout.operator() was called with invalid keyword argument(s) (decision)` and aborted the Folder panel. Fix = create-then-assign; all 34 `.operator(` sites audited (only the cleanup pair passed custom kwargs).
* **P3/P4 root causes proven on the live store** (`unsloth-tmp/t068_live_ops.txt`, store `%APPDATA%\...\5.2\datafiles\sculptr\models`): (1) `bridge._models_from_jobs` dropped fresh `check_model` rows because those jobs carry an EMPTY `transfer_id` while the model had a current transfer id, so an older `paused`/interrupted row with a matching id shadowed the new verdict ("Check runs, then reads `Engine stopped before this job finished`"); (2) `_other_work_notice` scanned archive rows where `normalize_status("paused")` is an ACTIVE word -> 16 phantom ops -> "Runner install… (+15 more)" while `BridgeClient._blocking_work()` returned 0; (3) all 7 runner transfer records are `superseded=True` (current pins now cu126/torch-2.8.0 + cu124/torch-2.5.1), so `current_transfer_ids` has no `runner` key and the stale `retrying` row `t-21256f87f9` re-animated as current work. Engine session `76e2aa21…` pid 15192 exited 17:21:08 with `interrupted=[]`, so the "Engine stopped" text was archive history, not a live interruption.
* **Fixes**: `_models_from_jobs` now treats rows of a `superseded` transfer id as history, and the transfer-overlay loop skips `superseded is True` records even when the model has no current id at all; `_other_work_notice` reads the bridge's `blocking_work` authority (with the documented fallback for a snapshot that carries none); new Models-tab Operations section draws the same list the gate reads (`Operations — 2 active, 1 queued` / `none running`, fixed 2 slots, per-op action/state/wait reason/queue position/counters/last activity + Details/Cancel, Retry pointed at the owning card); `image_mode` prop + `sculptr.select_image_mode` operator + per-slot controls (P1); `stages.py` five rows with configured backends and `Unavailable` vs `Skipped` (P2); `Review Cleanup` / `Clean Up Files` verbs on one operator shared with the Engine card press + preview row naming scope/candidate files/bytes/measured-at (P5); Models-tab summary rows separating Store / Workflow / Runtime / Operations / Generation with `_generation_gate` (P6).
* **Real evidence, not a mock**: sequential verification proof (`unsloth-tmp/probe_two_checks.py` -> `two_checks.json`) on the live store, real engine session `6d6e8de4…` pid 15200: job `5b2b7a24…` feynobg queued -> `installed` `4/4` files, job `d057fd6f…` hunyuan_mv queued -> `not_downloaded · Verification failed · LICENSE`; after both, the live merged model rows are the newest Check for each and there is NO runner row and `_blocking_work()` = 0. Headless Blender 5.2.3 (e13b728c6880) proof `unsloth-tmp/t068_blender_proof.py` on the deployed copy: package registers, `image_mode` default `single`, property assignment works, `sculptr.select_image_mode(mode="single")` -> FINISHED.
* **Tests restated, never weakened**: `test_generation_stage_rows.py` (five rows, backend names, paint `Unavailable` when enabled + `Skipped`/`disabled` when not), `test_generate_tab_tiles_and_gate.py` (fixtures carry `image_mode="four"` for four-view shapes; `_other_work_notice` fallback keeps the grey-button blame test).
* **Deployed hashes (sha256[:12], repo == installed)**: ui.py f9cbebeb18a7, bridge.py 60a73f8a2859, operators.py c579920afddc, properties.py d35284c0e765, stages.py 26b7de915b43 (unchanged: ui_helpers.py c4f3f0fc667f, workflow.py e305525b8e9d).
* **Human step ONLY**: GUI click-through in Blender 5.2 -- Models tab Operations + summary rows, Generate mode selector (Four Views grey with its reason), Progress five stage rows during a real run, `Review Cleanup` preview wording, fresh Four-View Check after an older interrupted install. No headless draw path exists (`bpy.context.ui` false in `blender -b`), so the two cleanup buttons' property assignment is GUI-verified. STOP -- no commit/push, no downloads, no destructive cleanup.

## Previous session summary -- 2026-11-28-7kqm (T-067 GUI operator crash, cleanup truth, layout repair -- DONE; GUI click-through human)

Targeted correction pass after a failed real Blender 5.2 manual test of T-066; no second feature cycle. Suite `Ran 558 tests in 52.4s OK` (542 preserved + 16 new, nothing skipped, 10 stale pins restated with `CHANGED WITH THE ... (T-067)` labels). `graphify update .` -> 2904 nodes / 7542 edges / 117 communities.

* **P0 operator crash, root cause**: `sculptr/operators.py` imported `IMAGE_VIEWS` but never `IMAGE_SLOTS`, so `SCULPTR_OT_set_drop_view.execute` read `self.slot if self.slot in IMAGE_SLOTS else "main"` -> `NameError` at operators.py:447/449 (the crash behind the four view buttons). One import line fixed it; no contradictory mapping invented. Same-class latent crash found the same way: `transfer_busy` missing from `sculptr/ui.py`'s ui_helpers import. AST scan of the whole `sculptr` package now reports zero undefined names. New `tests/test_image_slot_operators.py` (10) calls `execute()` directly -- four destination buttons land on their own view, picker/clear/drop touch exactly one tile, replaced file named, missing file refused naming the reason, invented slot (`centre`) returns FINISHED at the canonical view without raising; one vocabulary now binds all operator properties (`properties.last_image_slot` items DERIVED from `ui_helpers.IMAGE_VIEWS`).
* **P1 cleanup amount unchanged, CONFIRMED reason**: `Clean up now` drew `actions.operator("sculptr.cleanup_storage", ...)` with no `decision` kw, so both buttons submitted `decision="preview"` (Blender draw kwargs set the property defaults). Live read-only proof: all 16 `storage_cleanup` job rows in the live store are `phase=preview` / `completed_bytes=0` (newest `total_bytes=17,580,708,478` B / 61,919 files) and the engine log recorded `storage_cleanup_preview` with zero `storage_cleanup_applied` -- nothing was ever removed, so the sampler was never invalidated and the panel kept quoting the cached `cleanup.manual_bytes`. Fix = `decision="apply"` kw on the apply button; plus daemon `invalidate_storage()` for ANY apply pass (was only when `removed_files`), so a zero-removal apply still re-measures. Eligibility rules untouched; no destructive live run. New `tests/test_cleanup_apply_accounting.py` (6) drives the real `EngineDaemon._storage_cleanup`: preview names bytes and touches nothing; unconfirmed apply refuses `manual_cleanup_unconfirmed`; confirmed apply removes exactly the quoted bytes and keeps installed artifacts; second apply says `removed 0 file(s)`; vanished candidate -> `storage_cleanup_race_lost` with no false claim; two apply passes -> exactly 2 refreshes and a re-plan of 0 B / 0 files.
* **P2 cleanup feedback**: `_cleanup_report()` states queued / `Cleaning` / `Cleanup completed · X GB reclaimed` / `Partial · X reclaimed · Y left` / `Nothing removed · <one of three plain reasons>` / failed rows carry ` · failed` / `Last cleanup: preview, <date>`; `_reclaimable_bytes()` returns `(bytes, scanned_at)` and the row prints `, measured <YYYY-MM-DD HH:MM>` -- a cached scan is identified, never passed off as current.
* **P3 gate/card words**: one operation identity `ui_helpers.OPERATION_WORDS` + `operation_words()` shared by `blocking_label` (Folder gate, grey Generate gate) and `ui._queue_position_and_waiter` (component card). Card no longer said `waiting for Running` -> names the operation (`waiting for Transfer FeyNoBg Background Removal`); gate names the waiter (`Model check FeyNoBg Background Removal behind Storage clean-up: queued`, verb `Checking` for a running check, catalog display names). Recommended-controls sentence split: `pause, resume or discard it` only when a transfer (which owns controls) blocks, else `wait for it to finish`. `blocking_label` fits WHOLE labels to the row budget and counts the rest (`(+n more)`), never an ellipsis inside an operation name.
* **P4 image-tile layout**: tile owns its view name (`label(word, IMAGE_DATA)`), large `template_icon(icon_value=icon, scale=2..5)`, one concise state row (`Empty`/`Original`/`Prepared`/`Invalid · reason` -- no duplicated name, no `No image yet` filler), Choose/Replace + slot-owned Clear inside the same box, `ui_units_y = 3 + icon_units` reserves content height (no fixed-height hack), 2x2 grid or stacked via `image_arrangement`; the two drag-and-drop paragraphs moved into `SCULPTR_OT_set_drop_view.bl_description` (tooltip); mode label `Four-view inputs` / `Single-image input`; `Selected destination:` kept.
* **Verification**: real Blender 5.2.3 (hash e13b728c6880) probe on the INSTALLED copy (`unsloth-tmp/t067_blender_probe.py`) -- four `set_drop_view` -> FINISHED with correct slot word (crash gone), `choose_image` FINISHED writes only its tile, `clear_image` FINISHED, invented slot refused by the RNA enum. `cleanup_storage` in a batch probe raises `bpy_prop_collection key "sculptr" not found` because the package is imported but not *enabled* there (preferences artifact of the probe, not the product path). Installed extension re-synced with Blender CLOSED (`Get-Process` empty): before 23 same / 5 drift (`operators.py`, `properties.py`, `ui.py`, `ui_helpers.py`, `engine\daemon.py`), after 28/28 sha256 identical, 0 missing, 0 extras.
* Remaining human step ONLY: GUI click-through in real Blender 5.2 -- image tiles (narrow and wide sidebar, single-view and four-view), four view buttons, Preview vs `Clean up now` (watch `Cleanup queued` -> `Cleaning` -> `Cleanup completed · X GB reclaimed` and the `, measured <date time>` line), grey Generate gate reason row. Do-nots still binding: no commit/push, no downloads, no destructive cleanup on the live models root, no cleanup-eligibility change to move the number. STOP after T-067.

## Previous session summary -- 2026-11-26-9fxr (T-065 modular workflow manager + generation UX, Phases A-F DONE in code; GUI step human)

SculptR now states what it can do from the pinned manifests and the real runtime, and the generation UX answers four questions instead of one message. Suite `Ran 500 tests in 52.094s OK` (449 baseline preserved; 2 progress-sequence assertions restated for the added `sampling` report; UI tests restated to name `_draw_engine_card`/`_draw_component_card`; nothing skipped or weakened). `graphify update .` -> 2682 nodes / 7080 edges / 98 communities.

* Capability truth (Phase A, evidence not guess): Texture Painting and Enhance Detail are NOT implemented -- `engine/inference_runner.py` `BACKEND_MODULES = {"generate": "sculptr_hunyuan_backend"}` refuses `repaint_texture`/`enhance_detail` by name and no paint profile/adapter exists in `PROFILES`, so those cards read `not_implemented`/`Disabled` and never `Ready`, even though PaintPBR (22 paths / 6,887,626,197 B, glob-only manifest -> `Cannot verify offline`) and Hi3DGen (`PROFILES["hi3d"].models == ()`, binding via `extra_profiles`) bytes sit in the store. PaintPBR reference recommends 21 GB VRAM against "RTX 3080 Laptop has 16 GB" -> `hardware_words` says untested, treated as unsupported.
* Declarative registry `sculptr/workflow.py` + `plan(enabled, platform)`: required = union over enabled components; shared artifacts downloaded once (single+multiview = SAME 7 artifacts / 2,810,739,262 B / ONE env; +background -> 2 envs, 9 artifacts, 5,732,429,310 B); `plan_is_valid(['texture_paint'])` -> `(False, 'a geometry mode (Single-Image or Four-View) must be enabled to generate new geometry')`. New actions `component_remove` (removes only the disabled component's pinned paths not in the re-derived keep set; shared attribution files stay; install marker follows the paths it attests) and `transport_finalize` (empties one job's transport dir only when the completed archive record names its `output` there) typed in `engine/protocol.py` and implemented in `engine/daemon.py`.
* UI: Models tab = five component cards + ONE `Runtime/Engine` card (`All enabled components ready` / `N components require(s) installation · X pinned|announced` / `Unused assets available · X` + `Download Missing`, `Review Cleanup`); `_draw_runner_card` deleted; Generate tab draws labelled/sized tiles (Blender 5.2 probed headless: no `bpy.utils.previews`, no `UILayout.image`/`image_from_index`, no `bpy.path.get_thumbnail` -> no pixels faked) with pickers UNDER and honest two-line drop wording (a drop fills the next empty slot, not per-tile); new `SCULPTR_PT_progress` draws the four always-present rows (`Input Clean-up` / `Mesh Generation` / `Texture Painting` / `DONE`) from `sculptr/stages.py` `stage_view`, with engine milestone percent only where a counter exists, `elapsed Ns` from `stage_started_at` when sampling, and DONE advancing only on the verified Blender import; `Generate Model` <-> `Cancel` share one button slot; busy gate names the operation + the job's own message.
* Auto-import: `bpy.app.timers` `_auto_import` -> `operators._auto_import_poll` -> `_import_glb` (scene-object diff, >=1 MESH, not all vertex-empty, `bpy.context.scene.render.textures.pack()` before the transport may be emptied; pack refusal keeps the result and says "textures NOT packed") and `_finalize_transport`; recovery walks the job archive when the scene pointer died; transport per job under `.sculptr/transport/<uuid>` so the outputs folder cannot accumulate.
* Proof added where the spec demanded real subprocesses: `tests/test_worker_cancellation.py` cancels a REAL child (spawned by `_run_inference_worker` with the test-only `_worker_script` seam) and asserts `CancelledError`, the child's `finished` marker never written, and wait < 4 s. Cancellation already reached real subprocesses at `daemon.py:2492-2494` (`cancelled()` -> `_terminate(process)`), segmenter same at ~2750.
* Remaining human step ONLY: the interactive GUI click-through in Blender 5.2 -- 5.2 cannot redraw a popup headlessly, so §12 "do not declare success from unit tests alone" is stated as unresolved, not as done. Do-nots still binding: no inference rewrite, no redownload of verified assets, no destructive cleanup execution, no Blender APIs off the main thread, no commit/push without authorization.

## Previous session summary -- 2026-11-26-7fqd (T-063 readiness + T-064 multiview inference / storage reconciliation, DONE)

Multiview generation now runs end to end; the storage figures reconcile at one timestamp; every proposed deletion is proven safe path-by-path and nothing was removed.

* Multiview root cause (proven at the installed adapter, pinned revision f8db6309..., not guessed): 2.0 multiview `hunyuan3d-dit-v2-mv/config.yaml` names `hy3dgen.shapegen.preprocessors.MVImageProcessorV2`, whose `__call__(image_dict)` iterates `image_dict.items()` with `view2idx = {front:0,left:1,back:2,right:3}`; `prepare_image` wraps non-lists as `[image]`, so the backend handed `list[PIL.Image]` -> `'Image' object has no attribute 'items'` (reproduced with the production worker: `returncode 1`, `error_code=backend_failed`, 95.7 s; jobs 3df5fc1e / e2c533f1).
* Fix is the data contract in `engine/sculptr_hunyuan_backend.py`: `image_contract` per identity (`CONTRACT_SINGLE_IMAGE` for 2.1 `hy3dshape.preprocessors.ImageProcessorV2`, `CONTRACT_VIEW_MAPPING` for 2.0 multiview) + `_prepare_images(inputs, contract)` -> `{front,left,right,back: PIL.Image}` with tags and ORIGINAL pixel sizes preserved (no resize/crop/mirror), image-or-list for single-view, missing view refused by name, RGBA-without-alpha refused (rembg is not a carried dep); `run_action` passes `image=images`.
* Real local inference proof: `returncode 0` in 334.2 s, `t064-mv-verify.glb` 8,994,136 B = 1 mesh / 249,815 vertices / 499,628 triangles, POSITION spans [1.7329, 1.9533, 1.9873], index max 249,814 < 249,815, BIN 8,993,316 B, 0 images/materials -- inspectable mesh, not a valid header.
* Storage reconciliation at ONE timestamp: engine `storage.scan` == independent `os.stat` inode walk -- naive 71,833,968,108 B / 137,771 paths, deduped + `sculptr_bytes` 71,719,962,847 B, shared 114,005,261 B over 281 paths (276 groups / 557 paths / 137,490 distinct inodes). The engine's 77,035,424,768 B reading is an older SNAPSHOT (2026-11-25T19:17:49 vs 2026-11-26T07:08), NOT a double count: 36,791 new files / 12,351,264,144 B appeared after it (uv `archive-v0` rebuilt 20:03-20:16 for the segment cu126 provisioning 20,935 files / 9,821,271,848 B, `wheels/hi3d` staged wheels 2,509,165,682 B at 21:1x, job outputs) and 17,666,726,065 B of older paths vanished; every `storage_cleanup_startup` line shows `removed=0 reclaimed=0`, the only engine removals are `job_workspace_cleaned removed=4/4/1` -> uv pruned its own cache.
* Transfer identity (corrected): `runner.partial` is `models\.sculptr\runner\runner.partial` (9 `.staged` files, 5,319,904,944 B), and all 9 sit at CURRENT pin paths at the pinned length with the final file installed -> leftovers of completed installs. All 7 runner transfer records are superseded against the current 14-path / 8,440,780,243 B manifest (`adapters/hi3dgen` 20,802,027 vs 41,828,375 B); `t-21256f87...` (retrying) and `t-bbcf089e...` (paused) are superseded, no live process owns the bytes (engine/Blender/python not running) -> held-unknown, never active-and-resumable. `hi3d.partial\trellis-normal-v0-1` 181,905,881 B / 5 files (10.82 d) belongs to a superseded trellis/yoso manifest: `installs/hi3d.json` attests 25 paths but only the 4 dinov2 pins exist (21 absent, 5,277,700,667 B attested), so the engine's "staging copy whose pinned original is still on disk" reason is false there -> held as unknown.
* Cleanup proposal verified (read-only, nothing executed): 14/14 pinned runner artifacts present with pinned length AND sha256 (8,440,780,243 B), so reconstruction is proven. uv `archive-v0` 10,221,830,466 B / 34,090 files -> 34,090/34,090 proven unreferenced (single inode owner, no inode shared with any path under `runner\envs`). Extracted `.unpacked` trees 639,333,993 B / 5,026 proposed -> 5,021/5,026 proven, each traced to its pinned sibling archive. Verified-safe total 10,679,258,578 B / 39,111 files (store would go 71,719,962,847 -> 61,040,704,269 B counted-once); 181,905,881 B HELD; automatic tier 0 B.
* Readiness (unchanged by T-064): single authority `sculptr/readiness.py` (verified / missing_artifact / unattested_artifact / corrupted_artifact / superseded_manifest / unknown_manifest / runner_unhealthy / runner_environment_missing), consumed by bridge `snapshot()`, `ui._generation_prerequisite`, the daemon `_inference` gate (before preprocessing, `model_artifacts_missing`), and `_segment_checkpoint_present`; live answers hunyuan / hunyuan_mv / hi3d / feynobg verified, texture `unknown_manifest`.
* Suite: `Ran 449 tests in 51.074s OK` (422 baseline + 21 readiness + 6 `tests/test_hunyuan_image_contract.py`); `tests/test_background_removal.py` assertions adapted honestly (one view arrives as the image itself, so mode/identity assertions replace `len(images) == 1`). Installed Blender extension re-synced after the backend edit: 26 repo files vs 26 installed, 0 missing / 0 extra / 0 hash-differing.
* Remaining human steps ONLY: the GUI click-through (Blender 5.2 cannot redraw a popup headlessly) and authorization if the verified cleanup should ever run. Do-nots still binding: never mutate user originals, never delete installed weights/environments, never act on the cleanup plan without authorization, never alter the downloader, no commit/push, STOP -- no unrelated refactor, no performance work.
* One authority: new `sculptr/readiness.py` -- `artifact_truth` (pin path + sha/size verified against disk, marker after verification), `runner_health` (reads `runtime.read_state`, never recomputes), `generation_readiness` (artifacts AND runner), `readiness_for_store`. Stage names instead of "Install X": `missing_artifact` / `unattested_artifact` / `corrupted_artifact` / `superseded_manifest` / `unknown_manifest` / `runner_unhealthy` / `runner_environment_missing`. Shared store-root documents never block (the same root path carries different bytes per identity); glob-only manifests answer `None`.
* Readiness authority (carried from T-063, unchanged by T-064): bridge publishes `model_truth` + `generation_readiness` in `snapshot()` and `_empty_snapshot()`; `ui._generation_prerequisite` replaced `_model_installed` and names the exact missing component; daemon `_inference` gate sits BEFORE preprocessing and raises `ModelArtifactsMissing` -> `error_code="model_artifacts_missing"`; `_segment_checkpoint_present` reuses the same truth (no second calculation for the segmentation pipeline).

## Previous session summary -- 2026-11-25-b4k7 (T-062 background removal, DONE through measured proof)

FeyNoBg is a fully provisioned, functional part of SculptR's generation workflow, proven by real inference and a real asset.

* Provisioning: `models/feynobg` via the existing catalog/manifest download system (`feyninc/FeyNobg` @`c1fd67fb…`, `model.safetensors` pinned to the published LFS sha256 `7ee18138…`, non-LFS files by `blobId`), `verified=true`, verified files never re-fetched (`already installed -- no bytes fetched`). Deps = runner profile `segment` on its own stack `stack-cpython-3.10-cu126-torch-2.8.0` (torch `2.8.0+cu126` cp310, 2,915,462,477 B, sha `3b43acaa…`; torchvision `0.23.0+cu126`, 6,227,571 B, sha `089d3fbe…`; transformers 5.20.2, hub 1.31.0, tokenizers 0.23.2, safetensors 0.8.0, `requests` required by loadimg). The old torch 2.4 stack was measured INCOMPATIBLE (930-tensor modern-Swin checkpoint vs 405-key model -> fully transparent matte).
* Real inference: `engine/segmenter_runner.py` subprocess in that venv over 4 real JPEGs -- RGBA at native dims, meaningful transparency, orientation preserved, `device=NVIDIA GeForce RTX 3080 Laptop GPU`, `peak_memory_bytes=3,365,163,008`, `inference_seconds=21.1-27.9`.
* Generation: `_run_job` `generate` -> preprocessing substitutes the RGBA paths into the request the hunyuan worker consumes -> `inference_completed` -> `outputs\gate-e-gen\gate-e-gen.glb` 27,573,536 B (`glTF`); segment worker exited 2 ms before `inference_start` (GPU not shared); `job_workspace_cleaned removed=4 failures=0` on BOTH success and the `backend_failed` path; originals byte-identical; weights + both runner envs retained.
* Suite: `Ran 422 tests OK` (417 baseline + 5 new `tests/test_segment_stack_choice.py`); three fixtures that hardcoded the old two-profile runner set / five cards re-derived from manifest+catalog, nothing weakened. Installed Blender extension 25 repo files hash-equal; Blender 5.2 probe `import: ok classes: 8` + register ok; graphify updated (2352 nodes / 6179 edges / 94 communities).
* Remaining human step ONLY: the interactive GUI acceptance click-through (Blender 5.2 cannot redraw a popup headlessly; forcing it faults `EXCEPTION_ACCESS_VIOLATION`).
* Do-nots still binding: never mutate user originals, never delete installed weights/environments, no broad live-store cleanup, never alter the downloader, no commit/push without authorization. STOP after T-062 -- no new refactor cycle.

> **Agent protocol -- read this if you have no handoff skill installed.**
> This repo uses `.handoff/` for session continuity between AI agents.
> 1. `todos.md` is your working task list. Read it and work from it. For
>    any `[>]` in-progress item, also read the log file it references.
> 2. Create your session log: `log/<YYYY-MM-DD>-<4 random a-z0-9 chars>.md`
>    (random chars, not a word -- prevents collisions) with frontmatter
>    `session`, `agent`, `goal` (see existing logs).
> 3. Every time a todo changes state (started/done/blocked/dropped), update
>    `todos.md` AND append one line to your session log:
>    `HH:MM <kind> <T-id if any> -- <short note>`.
> 4. Record durable decisions (with the why), gotchas, and dead ends in
>    `memory.md`, dated.
> 5. Before stopping: append a `## Handoff summary` (done / in flight / next /
>    open questions) to your session log and update the Status section below.
> 6. NEVER write secrets, tokens, or credentials into these files.

## Status

- **Last updated:** 2026-11-25 14:10 -- session 2026-11-25-b4k7 (T-062: Blender empty-icon crash FIXED +
  automatic background removal Gates B/C/D implemented). Suite `Ran 417 tests OK` (baseline 393 + 8 root-icon
  + 16 background-removal). Gate A: `SCULPTR_PT_root.draw` handed `icon=""` (the `else` branch), which Blender 5.2
  rejects as an icon enum -> TypeError inside draw() aborted the whole sidebar; fixed by omitting the icon keyword
  in the clean state and never passing a falsy icon through `_row_label`/`_row_operator`; real-5.2 enum probe confirms
  `""` rejected, `ERROR` accepted. Gates B/C/D: segmentation.py decision table + isolated segmenter_runner worker
  + daemon path substitution + job-owned preprocessed/ cleanup on success/backend-fail/cancel. UNVERIFIED (labelled):
  real nobg install/inference/VRAM (sandbox blocks DNS, runner not provisioned), real-GUI draw (no headless redraw).
  NOT started: FeyNobg checkpoint catalog/manifest download entry + one-time UI action, real-GUI acceptance checklist.
  Full detail: `log/2026-11-25-b4k7.md`.
- **Previous:** 2026-11-25 12:12 -- session 2026-11-25-t061 (T-061 round-3 manual acceptance: telemetry / engine lifecycle / storage cleanup DONE; suite `Ran 393 tests OK`; no commits).
- **Previous:** 2026-11-23 21:40 -- session 2026-11-23-e7k2 (T-060 targeted regression repair: Phase 1 + the three
  Phase-2 defects DONE, suite `Ran 382 tests in 39.093s OK`; no commits yet this session).
  Phase 2 landed: shutdown freeze root-caused by EQUAL deadlines (engine drain 10 s == bridge
  `process.wait(timeout=10.0)` on Blender's main thread from `unregister()`) replaced by a typed grace handshake
  (4.0 request / 1.5 disable / 6.0 wait, 10.0 ceiling) + new `sculptr.stop_engine`; duplicate `Engine running (pid 3428)`
  deduped at the draw site; clipped card text replaced by bounded `card_line`/`job_detail_line` summaries with `Details`
  in the same row. MEASURED: engine shutdown 1.53 s against a handed 1.5 s budget (was 10.03 s); `unregister()` 0.0001 s.
  Phase 3 (automatic background removal) NOT started -- awaiting the user's authorization. See `log/2026-11-23-e7k2.md`.
- **Previous:** 2026-11-22 23:45 -- session 2026-11-22-m5tz (T-048 download-manager architecture,
  storage accounting, recovery, UI overhaul; no commits yet -- this session has not committed).
  MEASURED LIVE on the real store (`%APPDATA%\Blender Foundation\Blender\5.2\datafiles\sculptr\models`):
  before startup cleanup `total_bytes` 101 153 948 785 (94.19 GiB, naive tree sum) with 0 foreign bytes,
  7 abandoned partials of 44 585 562 768 B removed in the automatic pass (six quarantined
  `model.fp16.ckpt.part.unverified-1794993120…1794996637` of 7 366 389 768 each under
  `hunyuan.partial/hunyuan3d-dit-v2-1`, plus the 387 224 160 B `slat_flow_normal_dit_L_64l8p2_fp16.safetensors.part.unverified-1794999999`
  under `hi3d.partial/ckpts`), 0 errors, 40 log events; after: `total_bytes` 56 568 386 017,
  `sculptr_bytes` = `deduped_bytes` 56 454 730 904 (52.67 GiB), volume 952.4 GB, free 196 231 962 624.
  Category split after cleanup: model_weights 26 761 552 895 / runner_environments 10 479 398 027 /
  runner_artifacts 5 519 090 195 / package_cache 10 230 510 643 / staged_payloads 2 810 739 262 /
  extracted_staging 639 210 423 / journals 144 550 / logs 3 857 222 / outputs 10 212 144 /
  control_state 15 543 / abandoned_partials 0 / foreign 0. Hardlink dedup: `shared_bytes` 113 655 113
  over 276 paths (uv cache -> worker envs); `st_ino` from `DirEntry.stat()` is 0 on this root, so identity
  uses `os.stat()`. Automatic plan is now 0 files (idempotent); manual plan 38 768 files / 13 659 954 982 B
  (uv cache 33 739 / 10 210 005 297 + `.staged` duplicates 7 / 2 810 739 262 + unpacked staging 5 022 / 639 210 423).
  Root causes CONFIRMED: (1) three different runner byte totals were three transfer identities -- current
  `t-cd8d884f…` installed 5 519 090 195/5 519 090 195, `t-4cd38612…` (timm re-pin) installed 2 810 739 262,
  `t-21256f87…` retrying 2 596 950 983/5 263 473 541 with `resume_stalled` (the screenshot's 2.42/4.90 GB),
  `t-bbcf089e…` paused, same totals -- and `superseded()` now reads TRUE for the three stale records,
  FALSE for the current one, FALSE for all four model records; (2) the installer lock
  `runner_root/.installer-lock` was created O_EXCL and never reclaimed, so a dead holder blocked every
  install (now: `process_alive` check, reclaim, log `runtime_lock_reclaimed`, and a busy install requeues
  with `RUNNER_LOCK_DEFER_SECONDS` instead of the suppressed refusal string); (3) `bridge.resume_transfer`
  submitted `download_model` with `model_id="runner"` -> `Unknown model: runner` (now routes to
  `runtime_install` with the pinned profiles). OBSERVED, NOT PROVEN: the texture record's `Notice.txt` at
  offset 0 and a bare `slat_dec_mesh_swin8_B_64l8m256c_fp16.safetensors` (181 903 412) inside
  `hi3d.partial` -- carried as an observation, no cause claimed.
  Verification: `python -m unittest discover -s tests` -> `Ran 353 tests in 26.9s` `OK` exit 0 (289 before
  the new 13-case module `tests/test_download_architecture_recovery.py`, zero weakened/deleted; two panel
  tests restated to the stronger one-card rule). The engine's OWN startup pass was driven over the live root
  (`unsloth-tmp/probe_engine_startup_cleanup.py`): `storage_cleanup_startup considered=0 bytes=0 removed=0
  reclaimed=0 sculptr_bytes=56454730904 foreign_bytes=0 shared_bytes=113655113 errors=0` -- idempotent, 9 merged
  records, automatic plan 0 files. Real Blender 5.2 batch registered all 31 add-on classes,
  8 UI panels, `failures: 0` (`unsloth-tmp/blender_register_probe.py`). Stubbed-Blender draw of the Runner
  card (`unsloth-tmp/runner_card_probe.json`) records the SAME 11 draw operations in all three cases
  (downloading / environment build / verifying) -- same slot order, headlines
  "Retrying: downloading uv package manager 0.13.9 -- 2.42 GB / 4.90 GB", "In Progress: Building the
  hunyuan environment", "Verifying: 4.90 GB / 4.90 GB", artifact row "Artifact 1 of 12 · <label>", progress
  row, one action row; the words come from the job's own `phase` via
  `ui_helpers.PROVISIONING_PHASE_WORDS`. `tests/test_ui_card_geometry.py` compares the vertical layout units
  (box / row / actions row / progress) of the model card over six states and of the Runner card over seven, and
  it found and fixed a real defect: the Runner card drew its progress row only while a bar existed, so an idle or
  installed card sat one row higher and its buttons moved; every `_runner_view` branch now states a bar (0.0
  not-downloaded / 1.0 installed) and the bar is drawn unconditionally. Counts pinned: one box per catalog model
  plus exactly one Runner box, one progress and one actions row per card, Runner card bounded to 10 vertical units.
  The Folder section had the same defect twice: `_draw_engine_failure` drew a whole extra box (labels plus its own
  Recover/Diagnostics row) only while a recorded death existed, and `_draw_engine_status` drew heartbeat and notice
  rows only when those existed. Both folded into fixed slots -- heartbeat joins the status row
  (`Engine running (pid 4242) · Heartbeat 3s`), the recorded death joins the notice slot (ONE reading of the engine
  state, stated exactly once now), notice drawn every frame, recovery still reachable through the lifecycle row
  (Start/Recover enabled when stopped); `_draw_engine_failure` deleted, no reference left.
  Storage line renders
  "SculptR storage 52.7 GB / volume 952.4 GB / 182.8 GB free". `graphify update .` run after the edits
  (1 850 nodes / 5 088 edges / 88 communities). `apply_cleanup` also got the concurrency hole fixed: a candidate
  another owner already removed logs `storage_cleanup_race_lost` and claims neither bytes nor an error, while any
  other OSError still records the failure; `unlink()` stays strict so a vanished file is never counted reclaimed
  twice. Proven by `test_a_file_another_owner_already_took_is_not_counted_or_reported_as_failure` (15 cases in
  `tests/test_download_architecture_recovery.py`). `EngineDaemon._reconcile_installed_payloads()` now runs before
  the startup cleanup and makes a persisted record honest: an `installed` journal whose credited payload is absent or
  the wrong size at `<models>/<local_path>` flips to `failed` with `error_code="payload_missing"` and a message that
  names Retry, logging `installed_payload_missing`; the runner channel and superseded records are skipped, and nothing
  is re-fetched. Live pass over the real models root flagged nothing (`events: []`), so no healthy record was touched,
  and `tests/test_ui_installed_truth.py` (3 cases) proves the reconciliation reaches the card: a reconciled record
  offers Retry and never the disabled "Installed" control while printing the engine's own reason, a healthy installed
  record keeps that control, states `... on disk` on a full bar, and is never offered Retry. That module now also pins
  the model/runner truth separation (5 cases): a failed runner transaction is the Runner card's own only through the
  settings' saved `runner_job_id` (`_runner_job` scans ACTIVE jobs, so the terminal job is history to the scan and
  still the card's current state), it states cause + stage + "Saved bytes stay" + Retry wired to `action == install`,
  and per-card slices (`_card_slices` split at each `box`, one per model plus ONE Runner) prove no model card wires the
  runner's action or job id while every model card keeps its disabled "Installed", its `on disk` bar and an empty reason
  slot. `graphify update .`: 1 892 nodes / 5 171 edges / 79 communities. NOT verified (needs a human in a Blender GUI): the live panel's
  drawn rows, pause/resume/retry behaviour on a live transfer, cleanup preview + confirm in the UI. This is now a
  PROVEN limit, not a gap in effort: a windowed (non-batch) Blender 5.2 run detached from the repo (`unsloth-tmp/ui_draw_recorder.py`,
  wrapping the model card's `draw` -- which must be assigned as a plain function, `register_class` rejects a bound
  method -- and `ui._draw_runner_card`, with `active_tab = "MODELS"`) records ZERO draw frames in 12-15 s of idle
  start: Blender 5.2 exposes no headless redraw request (`bpy.context.request_redraw` absent; none of the window
  manager's 119 attributes is a redraw/request/dirty entry point; `scene.frame_set` does not dirty the side bar).
  Accurate enable step for the checklist: the add-on's own `register()` = property/operator/UI classes +
  `register_properties()` + `start_runtime_poll()` + the deferred engine-bootstrap timer, i.e. enable the add-on
  in Blender, or call `sculptr.register()`.
  T-048h (2026-11-23 01:41) closed two more gaps. The cleanup answer now reaches the panel: `ui._cleanup_report()` takes
  the newest TERMINAL `storage_cleanup` job message (clipped to 70 chars, empty while a request still runs) and
  `_draw_storage_cleanup` draws it in a THIRD always-present slot, so a press shows the engine's own
  `Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed` above the buttons rather than only in the
  log (limitation: it repeats the last answer until a new request supersedes it). A whole-list geometry claim
  (`assertEqual(busy_units, idle_units)`, replacing a compare that stopped at the first actions row) then exposed a
  hidden conditional row: `SCULPTR_PT_folder.draw` ended with `if busy: hint = layout.row()`, a vertical block that
  existed only while a job ran. The hint row is now drawn every frame (sentence when busy, NOTICE_SLOT otherwise,
  `alert = busy`) and the pre-existing pins stay green unchanged (`test_ui_notice_rows.py` needs that exact 65-char
  sentence in `ui.py` within `MAX_LABEL_CHARS` 70; `test_ui_transfer_controls.py` needs it as a string constant in the
  change-button drawer with `has_active_jobs` gating). Suite `Ran 317 tests in 26.018s` `OK`; touched `sculptr/ui.py`,
  `tests/test_ui_card_geometry.py`.
  T-048i (01:50): the layout law was audited, not only tested on the states a test happened to pick -- `unsloth-tmp/audit_layout_branch.py`
  reports every `layout.row()/box()/column()` created ONLY inside an `if` in `sculptr/ui.py`, per function. The one
  in-scope defect: `SCULPTR_PT_root.draw` drew `if _RUNTIME_ERROR: error = layout.box()`, and the Root panel sits above
  every child section, so that box moved the whole sidebar under it; the box and its label row are now drawn every frame
  (`alert = bool(_RUNTIME_ERROR)`, text `_RUNTIME_ERROR or NOTICE_SLOT`, `icon="ERROR"` only with an error) and
  `test_the_root_panel_does_not_grow_when_the_engine_import_fails` pins units equal clean-vs-broken. Deliberately NOT
  touched, recorded as scope boundaries: `_draw_job_card` (Cache/Generation/Enhancement utility job cards for one-shot
  actions) and `SCULPTR_PT_image.draw` (the GENERATE tab) are outside the ten areas; the model card's `actions.column()`
  calls inside one aligned actions row are allowed (only vertical units are pinned). Suite `Ran 318 tests in 24.672s`
  `OK`; Blender batch `classes: 31 panels_in_ui: 8 failures: 0`; graph 1 902 / 5 184 / 86.
  T-048k (02:12): three live state-to-presentation defects found by DRIVING the real bridge over the user's store
  (`probe_live_card_truth.py`, `probe_live_runner_card.py`: `_model_root` set directly, only the pure read `_empty_snapshot()`,
  card drawn through the stubbed Recorder). Before: the live Runner card read `Not Downloaded` and pressed `Download &
  Install Runner` over 5,519,090,195 B of installed artifacts, and the runner row was keyed on the identity `t-21256f87`
  (`retrying`, "No progress since the last resume") that the user no longer has; after: `Installed` · `Runner version
  runner-1-2026-11` · `2 of 2 workers healthy` · Repair/Update/Uninstall on 7 vertical units, row keyed on the installed
  current transfer `t-cd8d884f…`. Root cause 1: `runtime.status()` read `state["installed_at"]`/`state["ready"]` while a
  repo-wide grep proves `installed_at` was read-only (1 hit = the reader) and `ready` never written -- `RunnerInstaller._persist`
  now stamps `installed_at` (keeps the first stamp, uninstall sets it None) and the reader admits an older state only when
  the state names a version whose interpreter is on disk, deriving `ready_profiles` from `profiles[*]["healthy"]`. Root
  cause 2: the archive holds 200 job states (141 `model_id == "runner"`: resume-bug leftovers plus my earlier probes),
  the newest `failed` with `transfer_id t-4cd38612` stamped LATER than the durable record. Identity rule with the engine's
  `superseded` as one authority (`from .engine.storage import superseded as _transfer_superseded`): `transfer_records()`
  caches `_transfers_current` on the cache refresh, the snapshot carries `current_transfer_ids`, `_models_from_jobs(jobs,
  transfers, current_ids)` skips non-current transfer records and TERMINAL jobs of a gone identity, `_transfers_by_model()`
  replaces both `{model_id: record}` comprehensions, and `ui_helpers.find_model_state` applies the same rule in its job-scan
  fallback. Tests added: `ModelRowTruth` (2), `InstalledClaim` (2), 1 installed-runner card case -- nothing weakened. Limitation:
  the ~180 junk job states stay on disk as diagnostic history; nothing on a card can be decided by them.
  T-048m (02:55): the "no card decided by archived job rows" criterion proved live and closed at the state layer.
  `probe_live_model_rows.py`/`probe_runner_job_source.py` rebuild the rows the bridge merges from the user's `.sculptr/jobs`
  archive: before, the `runner` MODEL ROW read `failed` ("Unexpected AttributeError: 'tuple' object has no attribute 'get'")
  while its current durable transfer `t-cd8d884f...` says installed, and `ui._runner_job` took `resume-c742affc3c04`, a
  `paused` row of that SAME settled transfer, drawing `Paused -- resume when ready: ...server ignored the range request...`
  with Resume/Retry over 5.5 GB of verified artifacts. So the contradiction class is TWO-fold: superseded identities (T-048k)
  AND the current identity whose transaction has since settled. Rule: `_current_transfer_ids` returns `(current, settled)`
  and caches `_transfers_settled` (newest non-superseded record whose `_reconciled_state` or `state` is in
  `_SETTLED_TRANSFER_STATES = {"installed", DISCARDED_STATE}`); `_models_from_jobs(..., settled)` lets that record answer the
  row in place of any TERMINAL job row of that identity (`_SETTLED_ROW_STATUS`: installed->installed, discarded->cancelled),
  while a `retrying`/`verifying` row answers for itself (the engine is doing that work). UI: `ui._runner_job` gates
  candidates through `_answers()` (runtime action + current identity + a `paused` row only while `_runner_transaction_open()`);
  the saved-job-id exception (the terminal row the reader is looking at now, pinned by `tests/test_ui_installed_truth.py` for
  a failed runner) is now explicit and gated on settlement. NEAR MISS: the first shape FAILed `'Resume' unexpectedly found
  in ['Resume','Retry']` because `_runner_job` returned `job or {}` with `job` the find_job result -- a pre-existing leak of
  a saved row that had failed the ACTIVE test; deleting the leak outright broke the honest post-failure route, so it was made
  explicit instead. Live after: `job_taken: null`, `contradictions: {}`, card `Installed` · `Runner version runner-1-2026-11`
  · `2 of 2 workers healthy` · Repair/Update/Uninstall on 7 units. Tests: settled-row case in `ModelRowTruth`, paused-row case
  in `test_ui_installed_truth`. Files: `sculptr/bridge.py`, `sculptr/ui.py`, `tests/test_download_architecture_recovery.py`,
  `tests/test_ui_installed_truth.py`.
  T-048n (03:05): the per-runner-artifact description item surfaced without growing the card. The brief asks for a human-readable
  description of each runner artifact (what, why required, which environment, size, status); until now the card showed only the
  artifact BEING moved (label + purpose from the pinned plan) plus the worker health line, so an installed runner stated nothing
  about the artifacts it owns. A row per artifact would grow the card with the plan, which the layout law forbids, so the answer
  joined an existing text slot: `ui._runner_inventory_text()` derives `N pinned artifacts verified` (or `n of N`) from the pinned
  plan plus the durable record the model really has (`_runner_current_record`, shared with `_runner_artifact`), joined with the
  record's pinned `total_bytes` as `format_bytes`; a record that credits no `files` states no counts, so nothing is invented.
  Live card: `Installed` · `Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB` · `2 of 2 workers healthy`
  · Repair/Update/Uninstall on the same 7 vertical units. Test `test_the_installed_card_states_the_inventory_the_record_can_prove`
  pins bytes-when-pinned, no count from a record crediting no files, count once every plan entry is credited, units unchanged.
  Boundary kept: the full per-artifact sentence (what/why/environment) lives in `runtime_manifest` and diagnostics, not repeated
  on the card. Files: `sculptr/ui.py`, `tests/test_ui_installed_truth.py`.
  T-048o (03:15): the cleanup answer slot was quoting a stale session's job as if it were the current plan. Live drive of the
  real merge (`probe_live_storage_rows.py`) showed the slot reading `Cleanup would free 38768 file(s) (13659954982 bytes);
  nothing removed` from an earlier session's preview job (`live-preview-1`, epoch 1795390253.8): raw bytes, no label, no date,
  while the live plan row under it reads blank until the sampler measures. `ui._cleanup_report()` now builds from the row's own
  numbers -- `preview` -> `12.7 GB reclaimable` from `total_bytes`; `applied` -> `X freed` when `completed_bytes >= total_bytes`
  else `X of Y freed` (a partial cleanup is never stated as a whole one); a failure before any plan (`manual_cleanup_unconfirmed`)
  states the engine's own reason. The sentence is labelled `Last cleanup:` and dated by `_cleanup_stamp` (epoch float ->
  `%Y-%m-%d %H:%M`, otherwise the row's own text), so history can never masquerade as the plan measured now. Running requests
  still leave the slot empty; an idle store states nothing. Live now: `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB
  reclaimable`. The geometry case was strengthened (units equal across idle/completed/applied/running, stated once, none while
  running or idle, `12.7 GB` readable -- `format_bytes` prints one decimal, verified before asserting -- `6.40 GB of 12.7 GB
  freed` for a partial apply, no raw `13659954982` quoted, `Last cleanup:` present). Files: `sculptr/ui.py`,
  `tests/test_ui_card_geometry.py`. Boundary: the engine's verbatim message stays in the job state and `engine.log`, so the
  readable card sentence and the machine-readable record cannot disagree.
  T-048p (03:20): the storage line said `Calculating SculptR storage...` in every session where nothing calculates -- the live
  no-session read path (`BridgeClient._empty_snapshot()` over the user's store) proved it, and the volume question stayed
  unanswered there. `bridge._volume_bytes(root)` now answers the capacity half with `shutil.disk_usage` (microseconds, no tree
  walk) and is merged after the None defaults in both fallback dicts, so a known total/free replaces only the missing key and
  an unreadable volume stays None. `storage_label` keeps the two questions apart in all four states: measured -> `SculptR
  storage 52.6 GB · volume 952.4 GB · 182.3 GB free`; unmeasured store -> `Volume 952.4 GB · 182.3 GB free · SculptR storage
  not measured yet`; pre-split engine -> `SculptR folder ... · volume ...`; nothing known -> `SculptR storage not measured
  yet`. The word `Calculating` is gone. New coverage where the suite had none: `tests/test_ui_storage_words.py` (5 cases) --
  ownership first, capacity separate, a folder-only number never wearing the owned label, the no-session snapshot carrying
  volume facts equal to `shutil.disk_usage` of that directory while `sculptr_bytes` stays None, and the honest unknown
  sentence; fixtures verified through `format_bytes` (one decimal) before asserting. Files: `sculptr/bridge.py`,
  `sculptr/ui_helpers.py`, `tests/test_ui_storage_words.py` (new). Boundary: only the OS capacity comes from the bridge; owned
  bytes still come only from an engine measurement, and no tree scan runs on the UI's hot path.
  T-048q (03:28): the manual cleanup tier was a SILENT NO-OP. `storage.apply_cleanup` skipped every candidate whose `tier !=
  "automatic"`, while `Clean up now` asks for the manual tier -- the live manual plan measured 38,768 files / 13.66 GB, so the
  button removed nothing while the card promised those bytes and then answered `Cleanup removed 0 file(s)`. One cause, two
  symptoms: the reader could not act on a preview at all. Fix at the tier boundary, not the downloader: `apply_cleanup(plan,
  log, *, confirm=True, tiers=("automatic",))` -- which tier the caller may act on is the caller's decision, and the default
  keeps every existing caller (startup pass, existing apply tests) exactly as before. `daemon._storage_cleanup` grants
  `("automatic", "manual")` only for a manual request, which `protocol._validate_storage` already refuses without
  `user_confirmed is True`. New coverage at both layers, nothing weakened: `test_the_manual_tier_reclaims_a_duplicate_never_the_installed_final`
  (a pinned installed final with an old mtime plus its `.staged` duplicate of the same size -- the manual plan names only the
  duplicate; an apply that does not grant the manual tier removes 0 and leaves it; the granted apply removes exactly 1 file
  / 4096 bytes and the installed final survives: the age-only rule would have deleted a verified artifact) and `ManualCleanupAct`
  driving the REAL engine (manual preview -> one `storage_cleanup_preview` event with >= 4096 bytes and both files intact;
  manual apply with `user_confirmed` -> `storage_cleanup_applied` files=1 bytes=4096, duplicate gone, final intact; the same
  request twice -> exactly one applied event, the idempotence the brief asks for). The fixture's pinned spelling came from
  `CATALOG` rules (`hunyuan3d-dit-v2-1/model.fp16.ckpt`), which is why the first attempt failed -- an unpinned final
  classifies as `foreign` and can never be a duplicate of an installed artifact. Files: `sculptr/engine/storage.py`,
  `sculptr/engine/daemon.py`, `tests/test_download_architecture_recovery.py`. Boundary: startup stays automatic-tier-only and
  the manual kinds need confirmation three times over (protocol refusal, card confirmation, engine `confirm`). The live
  13.66 GB manual plan is NOT applied by me: it removes the user's rebuildable files and needs their own click.
  T-048r (03:40): a RETIRED transfer identity held the Folder gate busy with no way out. Live drive over the user's store
  (200 archived job states + 9 durable records merged through `probe_live_busy_gate.py`) showed `has_active_jobs` True with
  ZERO jobs in progress -- the only driver was `transfer_busy` on `t-21256f87f92b...`, a `retrying` record of an identity
  the pins had already replaced. Panel consequence: the "Download running..." hint forever, Change Folder greyed, and no
  card that could pause or cancel it, because the cards already refuse a retired identity -- a control that can only be
  cleared by a control the cards refuse to draw is unsolvable. Root pattern: every layer must read ONE identity authority;
  the cards read `storage.superseded`, the gate did not. Fix stamps instead of filters: `BridgeClient.transfer_records()`
  adds `superseded` to each record COPY (id not among the current ids its own `_current_transfer_ids` computed), so the
  record still stays in `transfers` for diagnostics and only names its identity; `transfer_busy` returns False for a
  stamped-retired record and keeps the old conservative reading when the key is absent, which is what kept every other
  caller and every hand-built snapshot unchanged. The asymmetric rule is preserved and now pinned: a CURRENT `retrying`
  record still holds the gate; only a retired identity is history. `tests/test_ui_folder_busy_gate.py` 5 -> 8 cases (the
  live shape frees the gate; current identity still holds it; no-knowledge record stays busy) in the module that owns the
  boolean. Files: `sculptr/bridge.py`, `sculptr/ui_helpers.py`, `tests/test_ui_folder_busy_gate.py`. Live re-read after
  the fix: `gate_says_busy: false`, `in_progress_jobs: []`, `busy_transfers: []`.
  T-048s (03:50): POLL COST MEASURED, NOTHING CHANGED. `unsloth-tmp/probe_poll_cost.py` (real store, no engine session):
   a panel poll costs 0.1 ms warm because `_snapshot()` returns `_empty_snapshot()` while `_session is None`, so the
   200 archived job states are not read at all. `unsloth-tmp/probe_poll_cost_session.py` (synthetic session + 200 archived
   states, no user files) answers the merged case: cold 926.6 ms, warm median 7.1 ms / worst 7.4 ms against the 500 ms
   poll budget = 1.4% at 200 states. Decision: `_read_archive()` stays unbounded -- the read is linear and cheap at the
   sizes the store grows to, the archive is diagnostic history, and bounding it would endanger the settled-record rule
   that reads archived rows of the CURRENT identity.
  T-048t (03:57): ONE-CARD GEOMETRY COUNTED ON THE REAL STORE + a header stutter fixed. `unsloth-tmp/probe_live_tab_boxes.py`
   draws the real `SCULPTR_PT_models` (harness layout recorder) over the real bridge snapshot: folder 0 boxes/27 units,
   models 5 boxes/71 vertical units, license 0/5 -- the 5 boxes are the four catalog models (Hunyuan 8.03 GB, Hunyuan
   More Views 5.36 GB, Hi3D for Enhance Detail 6.50 GB, Enhance Texture 6.89 GB) plus exactly ONE Runner card
   (`Installed`, `Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB`, `2 of 2 workers healthy`),
   operators 8x `sculptr.model_action` + 3x `sculptr.runtime_action`; no Downloads collection, no per-job box. That live
   read exposed a wording defect: every installed model card printed `Installed: Installed`. Root cause
   `ui_helpers.status_label` joined the engine's own message onto the state word. Fix compares the detail against the
   BARE state word, not the decorated label: `Installed: Installed` -> `Installed`, `Downloading (50%): downloading` ->
   `Downloading (50%)`, while a detail that adds information still joins (`Paused — resume when ready: Paused by the user at the
   download`). New module `tests/test_ui_state_words.py` (3 cases). Files: `sculptr/ui_helpers.py`,
   `tests/test_ui_state_words.py`. Live re-read after the fix keeps 5 boxes / 71 units and `contradictions: {}`.
  T-048u (04:07): CONTROLS PROVEN OFF THE REAL JOURNALS, NOT A FIXTURE. `unsloth-tmp/probe_paused_journal_live.py` writes
   journals through the journal API in a synthetic store, reads them through `BridgeClient._empty_snapshot()`, and draws
   the real `SCULPTR_PT_models` with the harness recorder -- the path a restart takes, where only the files on disk say
   what the user wanted. Per state in one frame: paused card = `sculptr.resume_transfer` + Check + Discard and NO Pause
   (a Pause button on stopped work does nothing); failed card = Retry (a model action) + Check + Discard with no engine
   running; a record left `active` by a dead engine keeps Cancel + Pause + Check + Discard and the folder gate stays
   BUSY (the user still wants those bytes); not-downloaded = Download + Check; paused headline word `Paused — resume
   when ready: Paused by the probe` joined once. Geometry constant in every frame: 5 boxes / 5 actions rows / 5 progress
   rows = four catalog models + exactly one Runner card. No defect on that path, so no source change. Pinned by a new
   module `tests/test_ui_controls_from_journals.py` (3 cases: Resume-and-never-Pause for paused, Cancel-and-Pause and
   folder held for a dead engine's active record, Retry and folder free for failed, each with the 5/5/5 geometry).
   Files: `tests/test_ui_controls_from_journals.py`.
  T-048v (04:20): DEFECT FOUND AND FIXED -- THE RUNNER CARD IGNORED THE DURABLE PAUSED TRANSFER AND OFFERED A FRESH INSTALL.
   `unsloth-tmp/probe_runner_journal_live.py` (synthetic store, runner channel journals through the journal API, state `paused`,
   no engine, no job row): the record is CURRENT (`current_ids.runner = t-cd8d884f...`) and `transfer_states.runner = "paused"`,
   yet the card read `Not Downloaded` with one `sculptr.runtime_action` = fresh `Download & Install Runner`. Root cause:
   `_runner_view` derived the transaction only from job rows, and a dead session plus a scene reload leaves none -- unlike the
   model cards, the Runner card never read the durable transfer record. That is "a resumed or repaired job must not restart
   from zero" failing purely disk -> card. Fix: `_runner_record_job()` reads the CURRENT runner record and, only while its
   state is still active/resumable, derives the card's transaction (status, the engine's own message/phase/error_code, the
   transfer identity, and the bytes its file OFFSETS credit -- `completed_bytes = sum(offsets)`, `total_bytes = sum(sizes)`);
   `_runner_view` then does `job = _runner_job(settings) or _runner_record_job()`. Settled (`installed`/`discarded`) and failed
   records return {} so the installed/disk branches still answer. Key-name lesson: `transfer_progress` reads
   `completed_bytes`/`total_bytes`, not `bytes_done`/`bytes_total`. PROOF: the paused journal now draws
   `Paused — resume when ready: Paused mid-artifact by the probe` with TWO presses (Resume + Retry), geometry still 5/5/5;
   the live installed store is UNCHANGED (`Installed · Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB
   · 2 of 2 workers healthy`, bar 1.0, units `box,row,row,row,row,progress,actions`), model rows installed/installed with
   `contradictions: {}`, gate false / [] / []. TESTS: 2 new `DurableRecordTruth` cases in
   `tests/test_ui_installed_truth.py` (module 10 OK; suite 344 -> 346 OK). Honest-pin correction recorded: Retry reopens the
   same intent with action `install`, so the claim pins the press TEXT (`Download & Install Runner` absent), not the action word.
   Files: `sculptr/ui.py`, `tests/test_ui_installed_truth.py`.
  T-048w (04:35): DEFECT FIXED -- A DEAD ENGINE'S `retrying` RUNNER RECORD OFFERED A CANCEL THAT COULD NAME NO JOB.
   `unsloth-tmp/probe_runner_retrying_card.py` (synthetic store, runner journals, record `retrying` + `resume_stalled`, no
   engine, no job row) showed presses `Cancel` with an EMPTY job_id + `Details`: a Cancel names a job, so the reader had a
   control that cannot act and no way back. Cause: T-048v's `_runner_record_job()` supplies a `retrying` status, which sits
   in `IN_PROGRESS_STATUSES`, so the card took the in-flight branch. Fix is one flag in `_runner_view`:
   `job = _runner_job(settings)`; `record_only = not job`; `job = job or _runner_record_job()`, and the interrupted press
   set applies when `status not in IN_PROGRESS_STATUSES or record_only` -> `Resume` + `Retry` (both `sculptr.runtime_action`,
   both reopening the same intent journal, committed bytes stay). Same dead-engine rule the bridge uses when it clears
   `_pending`. Proof: the same journals now press `Resume` + `Retry` with no Cancel; headline, artifact
   (`Artifact 1 of 12 · uv package manager 0.13.9`), detail, reason and the 0 B / 5.14 GB bar unchanged. The live installed
   store is untouched: `Installed · Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB · 2 of 2
   workers healthy`, bar 1.0, presses `Repair, Update, Uninstall`, units `box,row,row,row,row,progress,actions`; tab 5
   boxes / 71 units; model rows installed/installed, `contradictions: {}`. Pinned by 1 new `DurableRecordTruth` case (press
   texts exactly Resume/Retry, no Cancel, bar 0.25 = only the record's 1.25 GB of 5 GB offset); module 11 OK; suite 346 ->
   347 OK. Files: `sculptr/ui.py`, `tests/test_ui_installed_truth.py`.
  T-048x (04:47): EXISTING ENGINE CASE STRENGTHENED -- A RESUMED RUNNER INSTALL KEEPS ITS COMMITTED BYTES.
   `tests/test_engine_runner_resume.py` `Routing.test_a_second_engine_resumes_the_same_runner_transfer` now also asserts, after
   two sweeps over a store whose interrupted install committed 1_000 + 2_000 across two artifacts, that the durable record
   still credits those offsets (`sum(offsets) >= 3_000`, so the second engine does not restart the transaction from zero) and
   that the resumed command's payload keys are exactly `{"profiles"}` -- provisioning names the worker set, never a fresh
   byte payload. Existing pins kept (same `transfer_id`, `runtime_install`, a different `job_id`). Assertions were ADDED only;
   nothing weakened or deleted. Honest correction recorded: the first draft asserted `payload` absent and failed -- the
   runner channel legitimately carries `{'profiles': [...]}` (the model channel carries no payload at all), so the pin is the
   payload's KEY SET. Module 11 OK `Ran 11 tests in 1.076s`; suite stays 347 OK (an existing case grew its assertions).
   Files: `tests/test_engine_runner_resume.py`.
  T-048y (04:42): DISK AUDIT REFRESHED (pure read) + OWNERSHIP PROVEN INVARIANT UNDER ENGINE LIVENESS.
   `unsloth-tmp/probe_disk_refresh.py` runs `storage.scan` + `transfers.merged_records` + `bridge._volume_bytes` over the live root, nothing
   removed, the manual tier only previewed. Live numbers, identical under `engine_alive=True` and `engine_alive=False`: total 56,568,386,632,
   deduped 56,454,731,519, SculptR-owned 56,454,731,519, foreign 0, shared 113,655,113 B over 276 paths; counts model_weights 56,
   runner_environments 41,011, runner_artifacts 12, package_cache 34,396, staged_payloads 7, extracted_staging 5,022, abandoned+resumable 0,
   journals 216, logs 3, outputs 2, control_state 23; volume 1,022,607,298,560 total, 195,491,110,912 free. Drift since the post-cleanup
   measurement: tree +615 B (journal/log writes only -- no artifact moved), volume free -220,446,720 B (other applications, not SculptR).
   Automatic plan 0 files => the startup cleanup is idempotent; manual plan still 38,768 files / 13,659,954,982 B, NOT applied by the agent.
   Probe pitfall recorded honestly: the first draft passed NO records and printed `foreign 13,382,832,696` -- that is `scan`'s documented
   conservative mode, not a defect; the probe was fixed, the code untouched. Pinned by 1 new case
   `StorageAccounting.test_the_ownership_line_does_not_move_with_the_engines_liveness` (two CATALOG models, installed + paused, real nested
   pinned files; both liveness readings must agree on `sculptr_bytes`, `foreign_bytes` and every category). Module 25 OK `Ran 25 tests in
   0.739s`; suite 347 -> 348 OK. Files: `tests/test_download_architecture_recovery.py`; no add-on source changed.
  T-048z (04:47): COMPACTNESS MEASURED OVER A FULL STATE WALK (1 new case, no source change).
   `tests/test_ui_controls_from_journals.py` `JournalDrivenControls.test_no_status_transition_adds_a_vertical_block_to_any_card`: baseline frame =
   a synthetic models root with NO journals (every model Not Downloaded + the one Runner card); `hunyuan` is then driven through every state the
   engine can be in -- queued, active, retrying, waiting, verifying, paused, installed, failed, and discarded separately -- and each frame's
   VERTICAL signature (harness `_vertical`: box, row, actions row, progress bar) must equal the baseline's. A status transition may swap controls
   and widen one actions row; it may not grow the panel. Honest pitfall recorded: the first draft compared the WHOLE unit sequence and failed
   (`First differing element 14: 'column' != 'box'`) because a state change legitimately adds a horizontal `actions.column()` for Pause in the
   same row -- not a reflow; the honest claim is the vertical signature, fixed before touching code. Module 4 OK `Ran 4 tests in 0.312s`; suite
   348 -> 349 OK. Files: `tests/test_ui_controls_from_journals.py`; no add-on source changed, so the live UI readings from earlier rounds hold.
  T-049a (04:52): DEFECT FIXED -- A CLEANUP THAT HAD NOTHING TO FREE READ "0 B freed".
   An apply request whose plan held nothing printed `Last cleanup: applied, <date>, 0 B freed`: it claims work that was never there to do and
   reads as a change to the disk. Engine verified honest first -- `daemon._storage_cleanup` apply writes phase `applied` with
   `completed_bytes = applied["removed_bytes"]` and `total_bytes = plan["reclaimable_bytes"]` (both zeros are the truth), and
   `daemon._startup_storage_cleanup` writes NO job row (log events only), which is why the live row still reads the user's preview. The
   presentation layer was the lying one: `ui._cleanup_report` applied chain now says `X freed` (removed >= planned), `removed of planned freed`,
   `X freed` (removed only), and `nothing to reclaim` when the plan and the removal are both zero.
   Pitfall recorded: the first draft added `elif phase == "applied" and ...` after the preview elif -- unreachable, the `if phase == "applied":`
   block owns that phase -- the case failed `False is not true : a cleanup with nothing to free stated bytes instead of its own fact`; the branch
   was moved inside the applied chain, claim unchanged. Pinned by 1 new case
   `tests/test_ui_card_geometry.py` `_EngineBlock.test_a_cleanup_that_freed_everything_and_one_that_had_nothing_say_their_own_words` (whole apply
   states `12.7 GB freed`, never `of ... freed`; empty apply states `nothing to reclaim`, never `0 B freed`; both frames keep the idle vertical
   signature and stay labelled `Last cleanup:`). Live after the source change: cleanup row unchanged `Last cleanup: preview, 2026-11-23 01:30,
   12.7 GB reclaimable`; tabs folder 0/27, models 5 boxes / 71 units, license 0/5; Blender batch `classes: 31 panels_in_ui: 8 failures: 0`.
   Module 8 OK `Ran 8 tests in 0.031s`; suite 349 -> 350 OK. Files: `sculptr/ui.py`, `tests/test_ui_card_geometry.py`.
  T-049b (04:58): THE CLEANUP SLOT'S "NEWEST REQUEST" SELECTION MADE TYPE-SAFE.
   Evidence first: `probe_updated_at_shapes.py` measured the live archive -- all 200 job rows carry `updated_at` as a FLOAT epoch, and
   `probe_cleanup_slot_order.py` found exactly ONE `storage_cleanup` row (`live-preview-1.json`, preview, total_bytes 13,659,954,982,
   updated_at 1795390253.8236492). Nothing mis-orders live today, so this is a correctness fix in the selection, not a cosmetic rewrite: the
   loop compared `str(updated_at)` lexically, and `_cleanup_stamp` already carries a non-numeric fallback, which is the reader's own sign that
   stamps can come back as text. Lexically `"9876543210"` sorts AFTER `"1795390400.5"`, so an older cleanup answers for a newer one -- and the
   slot's only claim is naming the newest. Fix: the selection key is `(1, float(when), "")` when the stamp parses as a number, else
   `(0, 0.0, str(when))` (numbers order by value, text after them and lexically among itself), with the raw value kept in `stamp_value` for
   `_cleanup_stamp`. Pinned by 1 new case `tests/test_ui_card_geometry.py` `_EngineBlock.test_the_slot_names_the_newest_cleanup_even_when_the_stamps_differ_in_type`
   (older preview float + newer apply epoch as TEXT "1795390500" => must print `Last cleanup: applied` with `12.7 GB freed`, never
   `reclaimable`, vertical signature unchanged). Live after the change: `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB reclaimable` unchanged;
   tabs folder 0/27, models 5 boxes / 71 units, license 0/5; Blender batch `classes: 31 panels_in_ui: 8 failures: 0`. Module 9 OK `Ran 9 tests in
   0.034s`; suite 350 -> 351 OK. Files: `sculptr/ui.py`, `tests/test_ui_card_geometry.py`.
  T-049c (05:03): CLEANUP CONCURRENCY GATE PROVEN; `live_transfer_ids` HONOURS BOTH ID SPELLINGS.
   Gap found by grep: zero pins anywhere for `live_transfer_ids` / `provisioning_running` -- the guard rails that make cleanup concurrency-safe
   (the objective's "verify no live process owns a file") were untested. Defect found while pinning: `plan_cleanup(live_transfer_ids=...)` is
   documented as transfer ids, but `_blocked_stores` addresses a store by the MODEL its payload belongs to (`RUNNER_MODEL_ID in live_transfer_ids`,
   `model_id in live_transfer_ids`), so a caller that holds a job -- which knows the job's transfer id -- would leave its own store open for removal.
   Grep proved NO production caller passes the parameter today, so this is an API-honesty defect, not a live mis-removal; the honest fix honours
   both spellings instead of renaming the promise away. Fix: `live` is extended with the model ids of records whose `transfer_id` is in `live`
   (mapping from the records themselves, no guessing; an id that matches nothing blocks nothing), and the docstring states both spellings.
   Pinned by 1 new case `tests/test_download_architecture_recovery.py` `IdentityRules.test_an_install_in_flight_blocks_its_store_even_when_the_record_reads_finished`:
   a runner store with an old abandoned part (2048 B) whose record already reads `failed` (inactive, normally reclaimable) -- no gate => 1 file /
   2048 B, `provisioning_running=True` => 0 files with the part still on disk, `live_transfer_ids={transfer_id(RUNNER_MODEL_ID, entries)}` => 0
   files with the part still on disk. Live audit after the storage change is unchanged: total 56,568,386,632, deduped 56,454,731,519, SculptR-owned
   56,454,731,519, foreign 0, shared 113,655,113 B / 276 paths, automatic plan 0 files / 0 bytes (startup cleanup still idempotent), manual plan
   38,768 files / 13,659,954,982 B NOT applied, volume free 195,413,954,560. Blender batch `classes: 31 panels_in_ui: 8 failures: 0`. Module 26 OK
   `Ran 26 tests in 0.775s`; suite 351 -> 352 OK. Files: `sculptr/engine/storage.py`, `tests/test_download_architecture_recovery.py`.
  T-050a (15:02): GUI DEFECT FROM THE HUMAN'S BLENDER SESSION FIXED -- AN ICON NAME THIS BUILD DOES NOT NAME.
   Human evidence: `TypeError: UILayout.operator(): error with keyword argument "icon" - enum "WRENCH" not found in (...)` at `ui.py` line 853 inside
   `_draw_runner_card`, reached from line 1250 in the Models panel's `draw`. Those line numbers match the repository's `ui.py` exactly, so the running
   copy is the repository build and the defect is real. Root cause: the installed-state Runner card's Repair press handed Blender `WRENCH`, a glyph
   this build's icon enum does not name (its printed enum has 900 names, none a wrench); `operator()` raises inside `draw()`, and a raise anywhere in
   a panel's `draw` aborts that panel, so the Models tab stopped drawing after the Runner card with nothing on screen naming a cause. Presentation
   only -- no state, job, or download was involved. Fix in `sculptr/ui.py`: Repair now hands `TOOL_SETTINGS`, present in this build's enum; Update
   keeps `FILE_REFRESH`, Uninstall keeps `TRASH`. Whole-UI audit -- every `icon=` keyword constant across `ui.py`, `ui_helpers.py`, `properties.py`,
   the third slot of each press tuple naming an operator, and the `STATE_ICONS` table -- found `WRENCH` as the ONLY unaccepted name; the other 22
   glyphs draw. Pinned by 1 new case `tests/test_ui_transfer_controls.py` `test_the_drawn_icons_are_names_this_blender_accepts` (AST over the UI
   modules, asserts no collected icon falls outside `ICON_NAMES_ACCEPTED`, the names verified to draw in Blender 5.2.3 hash e13b728c6880, and that
   no UI module asks for the rejected glyph again); the accepted set is the add-on's own glyphs, not Blender's whole 900-name enum, so a future
   glyph needs the same re-check. First draft of the case failed because my own comment in `ui.py` spelled the rejected name; comment reworded, and
   the membership check passed on the first run. Install state for the human: `...\5.2\extensions\user_default\sculptr` now matches the repository
   on 21 of 22 .py files, but `ui.py` still carries the pre-fix digest (installed `c0a464fe...`, repository `6841c097...`), so the copy step must
   run again before re-testing; that copy touches no weights, runner environments, or download data (models live under `...\5.2\datafiles\sculptr\models`).
   Module 5 OK `Ran 5 tests in 0.097s`; suite 352 -> 353 OK. Files: `sculptr/ui.py`, `tests/test_ui_transfer_controls.py`.
  Completion report written 2026-11-23 01:22 under `.handoff/log/2026-11-22-m5tz.md` "T-048f -- COMPLETION REPORT" (root
  causes confirmed vs observed-not-proven, measured disk before/after, files changed, download state + recovery, card
  architecture, verbatim test results, limitations, six manual Blender steps). Re-measured live after everything: models
  root total 56,568,386,369 B, SculptR-owned 56,454,731,256 B (52.6 GiB), foreign 0, shared 113,655,113 B over 276
  hardlinked paths, 9 journals; volume total 1,022,607,298,560 B / free 195,987,300,352 B; automatic cleanup plan 0 files,
  manual plan 38,768 files / 13,659,954,982 B (uv cache 33,739 + verified `.staged` 7 + unpacked 5,022). The manual tier
  is proven end to end on the live store (T-048g, `unsloth-tmp/live_manual_cleanup_probe.py`): a real
  `storage_cleanup` command through `validate_command` + `EngineDaemon._run_job` -- preview answered
  `Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed` (12.22 s plan scan, cached by
  `ResourceSampler._storage()` so no frame re-plans), an unconfirmed apply was refused on the wire
  (`CommandError: The manual tier needs the user's confirmation, not a job's`) with zero state updates, and the live
  scan came out identical in every category with the plan unchanged.
  Next session: T-048f is CLOSED; the only open acceptance item is the panel rendered by a human in a Blender GUI
  (checklist in that log); commit only when asked.
- **Earlier status (superseded on the storage line by the entry above):** 2026-11-22 15:55 -- session 2026-11-22-w7p4 (T-047h first real Hunyuan 2.1 CUDA
  inference; commits `b937114` launcher arg, `367e243` staging discovery + 2 tests, `4faf38f` state
  forwarding, `2911c1d` timm pin; suite `Ran 289 tests in 25.1s OK` exit 0; `graphify update .` run
  afterwards). MILESTONE 1 DONE, MEASURED LIVE: one shape-only generation through the engine's own path
  (seed 1234, steps 24, octree 256, cuda) completed in 146.2 s and wrote
  `models/.sculptr/outputs/t047h8888.../b7ad5a0b11cd4e8dbb0e66c4e1781885.glb`, 5 106 072 bytes, which the
  pinned trimesh reads as 141 814 vertices / 283 624 faces, watertight, winding consistent, volume 0.4576,
  euler 2. Weights verified, not downloaded: hub.check_model installed=True over 8 022 078 964 B (the two
  pinned digests re-hashed in 8.1 s; 5 members carry no pin), and the CURRENT identity `t-e2c6328e...` was
  reconciled to installed 8022078964/8022078964 with zero bytes fetched. CUDA accounting: peak allocated
  7 809 MiB / reserved 8 112 MiB (instrumented run of the same launcher entry point), driver peak 16 030
  MiB of 16 384 during the engine run; after completion the card is back to 14 204 MiB held only by Strata
  (PID 11684) and no python process survives. Three unambiguous defects fixed on the way (launcher `arguments.env`,
  staging-shadow checkpoint discovery, `percent=` kwarg that hid worker failures as engine_error) and one
  missing dependency pinned from evidence: `timm==1.0.31` -- upstream's hy3dshape requirements name no
  timm at all, and `moe_layers.py:19` needs it only when the DiT denoiser is CONSTRUCTED. Adding that pin
  moved the runner transfer identity, so provisioning re-transferred that profile's artifacts
  (2 810 739 262 B) instead of crediting the installed ones: reported, not patched; the old record and its
  bytes stay intact and the venv itself was reused. NOT started: Hi3D enhance_detail, texture generation,
  Blender panel-driven generation (the successful generate came from a driver, not from the add-on panel).
  **Earlier status (2026-11-22 10:40; superseded on the inference line by the entry above):** session

**Earlier status (2026-11-22 10:40; superseded on the inference line by the entry above):** session 2026-11-22-k3vq (T-047e transfer-completion bookkeeping;
  commits `816cd94` credit where proved + `dbe837c` job close; suite `Ran 284 tests in 25.0s` `OK`, exit 0;
  `graphify update .` run after the code commits). The completed-byte shortfall was bookkeeping only: credit
  is the sum of per-file offsets and every reuse path (stage_reuse, file_reuse, wholly-installed manifest,
  provisioning's idempotent start) proved bytes without moving any, so it left its file at offset zero. Both
  channels now write the pinned length at the proof itself, digest-gated and idempotent, and provisioning
  closes the record from the journal once every entry is verified AND at its pinned length.
  MEASURED LIVE, twice, on the real store and the real environments: pass one (session f93cae55, job 3ecd34ac)
  left `downloads/state/t-cd8d884f0db763d54b2187018255b390.json` at state=installed phase=installed
  error_code=None completed_bytes=5519090195 = total_bytes with all 12 offsets at their pinned sizes and
  nothing re-fetched, job `completed phase=installed bytes=5519090195/5519090195` in 105 s; pass two
  (session a5af6130, job 20398f5d) re-closed the same record in 75 s with ZERO `resume_stalled` lines for it,
  `environment_reused` twice, one `adapter_unpack_only`, and `engine_exit reason=bridge_stop interrupted=[]`.
  Both profiles still read healthy with `failed: []` and `weights_downloaded: false`. NOT STARTED and NOT
  claimed: CUDA inference, model weights. Still open, deliberately unpatched: the orphan record
  `t-21256f87...`, `_record_pause`'s record choice, zero-count progress reports, bridge `resume_transfer`.
  **Earlier status (2026-11-21 22:57; its spconv reading is corrected by the entry above):** session
  2026-11-21-7fqk (T-047e runtime-health remediation;
  commits `ea817e7` probe/env honesty + `10c4e16` pin corrections; suite `Ran 274 tests in 24.9s` `OK`,
  exit 0; graph `graphify update .` run after the code commits).
  BOTH profiles now read healthy live: `runner/state.json` carries, per profile, `healthy: true` with an
  empty `failed` list (the summary the driver computes over those profiles is true; the file itself has no
  all-profiles key), and `weights_downloaded: false`. The 10:16 entry below claimed hi3d spconv was blocked by the wheel;
  that reading was WRONG and this increment proved it -- `spconv_cu124-2.3.7` RECORD (108 entries) owns
  `spconv/core_cc.cp310-win_amd64.pyd`, the compiled core (the old filter looked for lines ending in
  `.pyd`, but RECORD lines end `,<hash>,<mode>`). The probe was the lie: it asked `import spconv` and read
  `.feats`, while 2.3.7's public API is `import spconv.pytorch as spconv` and the buffer is `features`.
  REAL CUDA now measured in the built hi3d env: SubMConv3d forward `[16,16]`, SparseConv3d `[16,16]`,
  SparseInverseConv3d `[16,8]`, `out.dense()` `[1,16,6,6,6]` (2.3.7 refuses an inverse paired with a
  SubMConv3d output: `inverse conv can only be used with standard conv and pool ops.`). Probe children all
  exit 0 in ~22 s total: dependency 0.2-0.3 s, adapters 5.7 / 6.5 s (`hy3dshape.pipelines`,
  `hy3dgen.shapegen.__init__` resolved), spconv 5.9 s, xformers 3.3 s (`attention_shape [1,8,4,64]`).
  The adapter imports first died inside `pymeshlab/__init__.py` line 9 (`os.environ['PATH']` rewrite ->
  `KeyError: 'PATH'`), reached eagerly from `hy3dshape/__init__.py:16` -> `postprocessors.py:20`;
  `_probe_environment()` carries PATH for probe children only (PYTHONHOME/PYTHONPATH/VIRTUAL_ENV still out,
  install steps keep `_child_environment`). scikit-image==0.25.2 was pinned for hunyuan only AFTER uv
  installed it into the existing env (exit 0, transitives imageio 2.38.0 / lazy_loader 0.6 / scipy 1.15.3
  / tifffile 2025.5.10) and both adapters then imported; nvidia-ml-py re-pinned 12.560.0 -> 13.615.71
  (the index offers no 12.560.0; uv said so) and stays optional. Neither pin moves any identity:
  `journal_entries` carries artifact fields only, so the runner transfer id stays
  `t-cd8d884f0db763d54b2187018255b390`, and digest-gated reuse of complete artifacts already exists
  (`stage_reuse` / `file_reuse` re-hash against the pinned SHA-256; nothing is credited without a digest).
  NEW BLOCKER (todos item 9, not patched then; CLOSED 10:34 on 2026-11-22 by the entry above -- the
  shortfall was bookkeeping, the reuse paths left proven files at offset zero, and the interrupted jobs
  below are engine lifecycle, not this defect): the transfer record credits `2 942 941 239` of `5 519 090 195`
  while all 12 artifacts read `verified: true`, so it sits `retrying/stalled/resume_stalled` and today's
  provisioning jobs never reach `completed` -- they end `paused interrupted engine_interrupted`. NO weights
  loaded, NO inference run; the 274-test suite is hermetic and proves none of the live evidence.

- **Earlier status (10:16; its spconv reading is corrected by the entry above):** 2026-11-21 10:16 -- session 2026-11-21-7fqk (T-047e live provisioning: fixes `685314b`
  `c59b8e5` `9d9adc5` `fe4857e` `50e3466` `4bc1070`; full suite `Ran 272 tests in 24.8s` `OK`, exit 0;
  graph `1614 nodes / 4438 edges`).
  The live run on the CURRENT identity `t-cd8d884f0db763d54b2187018255b390` (12 artifacts, 5 519 090 195 bytes)
  now runs to the health phase: all three archives fetched at the measured lengths and digests, extracted with
  completion markers, uv 15 567 875 + CPython 3.10.21 39 567 674 staged-reused, the pinned wheels installed,
  both environments built (`envs/stack-cpython-3.10-cu124-torch-2.5.1`, `…torch-2.4.0`), and the pinned adapter
  code copied into each environment's OWN `Lib/site-packages` (the old code wrote to `<env>/site-packages`, a
  directory no launcher reads -- `_site_of` resolves the layout the environment names). REAL health, from child
  processes on this machine (not mocked): python 3.10.21, torch 2.5.1+cu124 / 2.4.0+cu124, CUDA 12.4 on
  `NVIDIA GeForce RTX 3080 Laptop GPU` with a real kernel (32 768 bytes allocated), environment isolation and
  the pinned distributions verified in place (10 for hunyuan, 3 for hi3d), xformers 0.0.27.post2 running
  attention on CUDA. TWO profiles still refuse, each with one exact cause: hunyuan -- both adapter imports die
  on `ModuleNotFoundError: No module named 'skimage'`, because `from skimage import measure` sits in the pinned
  code (`hy3dshape/hy3dshape/models/autoencoders/surface_extractors.py:19`, `hy3dgen/shapegen/models/autoencoders/surface_extractors.py:19`)
  and scikit-image is not pinned; hi3d -- `spconv.SparseConvTensor` missing, the installed wheel `spconv_cu124
  2.3.7` exposes only `ConvAlgo` and `spconv.core.TensorOp` and has no compiled `spconv._core`, while the pinned
  Hi3DGen code needs `SparseConvTensor`/`SubMConv3d`/`SparseInverseConv3d`/`spconv.pytorch`. Also stale: the
  optional pin `nvidia-ml-py==12.560.0` is not offered by the index (uv: `No solution found … because there is no
  version of nvidia-ml-py==12.560.0`; PyPI offers 12.570.86, 12.575.51, 13.580.x … current 13.615.71), so
  `optional_dependency_skipped` is honest but the pin needs re-pinning. NO inference was run and the runner is
  NOT Ready: `runner/state.json` says `all_profiles_healthy=false`. Re-pinning scikit-image (or NVML) moves the
  transfer identity and re-fetches the ~5.26 GB, so that decision is left to the user, not taken silently.
  Findings not patched: bridge `resume_transfer` submits `download_model` with `model_id="runner"` ->
  `Unknown model: runner`; the sweep's `_note_resume_stall` refuses a user-requested resume when no byte moved
  and re-arms 900 s backoff; `stage_reuse` credits without advancing `completed_bytes`, so the progress
  percentage under-reports.

- **Earlier status:** 2026-11-21 07:25 -- session 2026-11-21-7fqk (T-047e1 provisioning integrity CLOSED 07:25
  `84c8649` + `23420a5` + `00b8a59`; full suite `Ran 267 tests in 24.8s` `OK`, exit 0; graphify `1604 nodes /
  4383 edges / 66 communities`).
  T-047e1 (the two confirmed provisioning failures of T-047e, both measured against the real routes, not
  guessed): the three pinned codeload archive routes publish neither a byte length nor a digest -- HEAD
  returns `Content-Length: null`, `Transfer-Encoding: chunked`, and the etag is not the body digest -- so
  the manifest now carries, on all six archive entries (three per platform), the length and the digest
  measured by streaming those routes on 2026-11-21 (Hi3DGen fetched twice, identical bytes, digest and
  etag both times: 41 828 375 / 154 420 177 / 80 170 129 bytes), with `verified=False` kept because those
  values are our observation and not an upstream publication -- a mismatch means the route changed and the
  pin needs re-measuring, not that one download damaged a file. `artifact_without_length` no longer fires
  for them. Container integrity: `_assert_archive_readable` compares the payload with the pinned length AND
  reads the compressed stream to its end before a single byte is written, so the first half of a truncated
  gzip can no longer expand, leave a partial tree that reads as an installed adapter, and crash the daemon
  on `EOFError`; `_unpack_or_retry` then drops the credit (`installed=False verified=False staged=False`),
  marks the durable record `retrying` / `phase=artifact_corrupt` / `error_code=artifact_corrupt` with the
  reason, logs `artifact_corrupt`, and keeps the payload bytes for recovery; provisioning refuses
  `artifact_corrupt` before any environment is built. Credit honesty: `mark_file` credits `verified=bool(remote.sha256)`,
  so an artifact is complete-without-verification at most. Adapter trees: a codeload tarball wraps the
  repository in one directory named `<repo>-<revision>/` (measured on all three routes), a level the pinned
  member contract does not name and cannot, so `_member_base` resolves the members at whichever level holds
  them all -- the real archives used to refuse with `adapter_tree_incomplete`. VERIFIED with real artifacts in
  a scratch root, live store untouched: all three fetched at their pinned lengths with the sha256 of the
  payload on disk equal to the pinned digest, 599 and 227 files extracted with completion markers, 63 files
  installed into a scratch `site-packages` (`hy3dshape/pipelines.py`, `hy3dgen/shapegen/pipelines.py`, no
  nesting), and the OLD 20 802 027-byte pin replayed on the real Hi3DGen bytes refused as
  `archive_corrupt: … the container cannot be read to its end …; no tree was written`. SIMULATED: 12 new
  hermetic cases drive real `provision()` with a canned transport. Live read-back (read-only): the corrected
  manifest moved the runner identity again -- `t-cd8d884f0db763d54b2187018255b390` has no record yet; both
  old runner records keep their bytes and still credit `adapters/hi3dgen` installed/verified at 20 802 027
  bytes against the new 41 828 375 pin (`matches_new_pin=False`), the two Hunyuan archive payloads are absent,
  `adapters/hi3dgen.unpacked` is empty with no completion marker, and `envs` plus `runner/state.json` are
  absent -- nothing is installed, verified or healthy live, and the stale credit is unreachable because
  provisioning derives its id from the current manifest. STILL OPEN: the live provisioning run on the new
  identity (a third ~5.26 GB copy, 186 GB free), then uv + the pinned CPython + the pinned wheels landing,
  then the health checks, then CUDA inference -- no import, no model load and no inference has ever run here.
  `protocol.py` and the UI still offer Repaint Texture / Enhance Detail; only the worker refuses (UI work,
  out of scope).
  **Earlier status:** 2026-11-21 01:57 -- session 2026-11-21-wq4c (T-047g CLOSED 01:35 `2b26838`, T-047d
  CLOSED 01:57 `97e1909`; full suite `Ran 250 tests in 24.9s` `OK`, exit 0; graphify `1569 nodes / 4276
  edges / 66 communities`).
  T-047g (health honesty + capability honesty): the dependency probe is generated PER PROFILE from THAT
  profile's own `pypi_pins`/`optional_pypi_pins` (`_pinned_distributions` refuses a pin without `==`,
  `_dependency_probe_code`, `_dependency_shortfall` → deficits `"<name> pinned <v>, absent from this
  environment"` / `"<name> pinned <v>, this environment carries <found>"`, optional miss is a note), so
  hi3d no longer demands a `huggingface_hub` it never pinned and no profile is called ready on pins that
  never landed; adapter importability is probed from `ADAPTERS[code]["import_package"]` (`adapter:<code>`
  check, `importlib.import_module` in the same child) so the 2.1-at-`transformers==4.48.0` floor is
  answered at import time and not assumed; an unknown health-check name refuses
  (`health check <name> has no probe`) instead of reusing another probe; hi3d's `health_checks` lost the
  `hub` over-claim. Capability layer: `BACKEND_MODULES = {"generate": ...}` ONLY, `BackendCapabilityUnsupported`
  refuses an unmapped action BEFORE environment work, the geometry backend declares
  `CAPABILITIES = frozenset({"generate"})`, and the failure state carries `phase="capability"`,
  `error_code="backend_capability_refused"`, exit 2 -- `repaint_texture` can no longer resolve to code
  that only reads images and writes meshes. `protocol.py` + UI still SHOW the Repaint/Enhance buttons
  (unchanged; that is UI work, deferred) -- only the worker refuses. Stability: `health()` passes the
  recorded `directory` and `_health` reads `environments[profile].get("directory")`, so a persisted record
  naming an interpreter without a directory reports an honest environment failure instead of raising
  inside the daemon at startup.
  T-047d (live, verified by reading it back): installed extension mirrored from the repo -- 22 files
  hash-pairwise equal, `extra`/`missing` empty, both `__pycache__` trees cleared (`sync_live_copy.py`).
  Engine restarted exactly as the bridge spawns it (pid 17448, new session `1b200a8435df…`):
  `authority_scrubbed files=2 keys=6` -- only the two runner records held deprecated authority keys, the
  other four were not rewritten (idempotent), and ZERO log lines carry a removed key as a field, so no
  removed value was ever logged. Orphaned-transfer rule settled in code, not by a note: `hub.download`
  refused to credit a complete staged copy on a size match alone (that credited an interrupted transfer's
  bytes to a later transfer whose manifest had moved) -- reuse now requires `_digest_matches`, the same
  rule `_final_matches` uses, and logs `staged_identity_unproven` before transferring again; with no pinned
  digest (a git source archive publishes none) nothing is ever credited, and no existing bytes are deleted.
  Live cost + faults the run exposed (carried into T-047e, see its entry in `todos.md`): codeload archive
  routes publish NO `Content-Length` → the two new `source_archive` artifacts fail `announce_size` →
  `artifact_without_length` refusal, hunyuan profile unavailable; `hi3dgen`'s pinned `size=20802027` is
  SHORT of its real archive → `_extract_tar` `EOFError` (truncated gzip) on every resume, job `failed`
  with `error_code="engine_error"`; the runner store now holds 5.35 GB across 3 949 files (orphan's
  2.60 GB + the new identity's re-fetched 2.60 GB, nothing deleted, no cross-identity credit); engine
  stayed alive through the failing job and the sweep backoff escalated `resume_stalled` 30/60/120 s.
  NOT verified, and must not be claimed: any successful inference, any CUDA pass, any runtime
  compatibility -- the environment was never healthy (no venv, no weights, no GPU run) and the daemon
  was killed by the observation script, so the live root now has no engine process.
  NEXT: T-047e live runner install (archive lengths + `hi3dgen` size re-pin first) and a Blender manual
  smoke test by hand -- the checklist lives in `.handoff/log/2026-11-21-wq4c.md` (gitignored, read it
  before deleting anything under `%APPDATA%`).
- **Earlier status:** 2026-11-21 00:10 -- session 2026-11-20-h4jx (T-047f CLOSED at 23:58: one
  geometry worker carries BOTH upstream implementations, selected by the catalog model identity
  the generate command carries; full suite `Ran 223 tests in 23.864s` `OK`, exit 0).
  Identity table `GEOMETRY_BY_MODEL` in `sculptr/engine/sculptr_hunyuan_backend.py`:
  `hunyuan` -> `hunyuan3d-2.1` / `hy3dshape.pipelines` / `hunyuan3d-dit-v2-1` + `hunyuan3d-vae-v2-1`
  / `model.fp16.ckpt` / `use_safetensors=False`; `hunyuan_mv` -> `hunyuan3d-2` / `hy3dgen.shapegen`
  / `hunyuan3d-dit-v2-mv` + `hunyuan3d-vae-v2-0` / `model.fp16.safetensors` / `True`. The identity
  is READ, never inferred (unknown/missing identity refuses by name; a complete pair for the other
  generation on disk decides nothing), and per-identity weights name + loader flag replaced the
  latent `CKPT_EXTENSION = "model.fp16.safetensors"`, which contradicted the catalog pin
  `hunyuan3d-dit-v2-1/model.fp16.ckpt` and made the 2.1 route refuse a COMPLETE checkpoint.
  Shared on one path for both generations: view resolution before Pillow, the alpha refusal
  (upstream's auto-fix is `rembg`/onnxruntime, not a carried dependency), `_clamp_settings`,
  progress `locating 2 / loading 20 / denoise 85 / export 95`, worker lifecycle,
  `mesh.export(str(output))`; sampling kwargs are the intersection of both verified `__call__`
  signatures, so one call shape drives both (2.1's extra `mask` unused; `mc_algo` unused -- 2.1
  deprecated it). Provisioning through the SAME unified runner installer: `PROFILES["hunyuan"]
  ["adapters"] = ("hunyuan3d-2.1", "hunyuan3d-2")` (key went plural; `hi3d` carries `("hi3dgen",)`),
  two `kind="source_archive"` artifacts per platform (`sha256=None, size=None, verified=False` -- a
  git archive publishes neither digest nor length, so the length must come from `announce_size`),
  and `ADAPTERS[code]` gained `import_package` / `install` / `members` (what upstream's own
  `__init__.py` relative-imports at that revision). `_install_adapters` in `engine/runtime_setup.py`
  installs the pinned code into the environment's OWN `site-packages` -- after checking the member
  contract (`adapter_tree_incomplete`, naming every missing member), refusing never-transferred code
  (`adapter_not_provisioned`), an adapter with no pinned repository (`adapter_unknown`), a failed
  copy (`adapter_install_failed`), marking `.sculptr-adapter-<code>` so a Repair pass never rewrites
  the environment, and logging `adapter_code_installed` / `adapter_unpack_only`. 2.1's package is the
  INNER `hy3dshape/hy3dshape` tree (the outer directory has no `__init__.py` at revision
  `82920d6...`, so it is a namespace directory, not a package) installed under the plain name, which
  is what removes upstream's `sys.path.insert` need; 2.0 copies `hy3dgen/__init__.py` + `hy3dgen/shapegen`
  and NOT `texgen`, `rembg.py` or `text2image.py`, so texture code and the onnxruntime route stay out.
  One environment, no second stack. Add-on side made explicit: `catalog.geometry_model_id(multiview)`
  is the single rule, `SCULPTR_OT_generate` now carries `"model_id"`, and `ui.py` reads readiness from
  that identity instead of `_model_id_containing("Hunyuan More Views" ...)` and draws
  `Geometry model: <name>` -- that new label text is UNVERIFIED live (T-026's duty).
  Dependency finding at the PINNED revisions, not main: 2.0's `setup.py` at `f8db6309...` declares
  `transformers>=4.48.0`, 2.1's root `requirements.txt` at `82920d6...` ships the tested
  `transformers==4.46.0` (plus demo server stack + heavy extras, unprovisioned), 2.0's
  `requirements.txt` declares no version for transformers and no Pillow line at all; neither repo has
  a `requirements_gpu.txt`. The stack keeps ONE build at the floor, `transformers==4.48.0` (was
  4.46.0): a floor is a requirement, an exact pin is only what upstream was released against, and
  one venv cannot hold two builds. `environment_name` is unchanged by the re-pin. Whether 2.1 runs
  clean at 4.48 is T-047g's import-time probe, not assumed.
  Not claimed: no real inference, no download (sandbox blocks DNS, `os error 11003`), so adapter
  importability and the 2.1-at-4.48 import stay unverified.
  Queued: T-047g health honesty (`_SUPPORT_CODE` proves only a hardcoded numpy/PIL/trimesh/hub list;
  hi3d already over-claims `huggingface_hub`) + the 2.1-at-4.48 import proof; T-047d extension
  re-sync + daemon restart + live journal verification, which must also settle the MOVED runner
  transfer identity -- the new artifacts create a new durable job, the interrupted 2.59 GB of 5.26 GB
  attempt keeps its bytes but belongs to the old identity, and provisioning re-credits from zero
  because reuse is per state record (`runtime_setup.py:535`) plus an exact-size `.staged` file
  (`hub.py:485`), not a promoted final file; T-047e live install + CUDA validation (network).
  Verification (verbatim): `python -m unittest discover -s tests -t .` -> `Ran 223 tests in 23.864s`
  `OK` exit 0; new guard module alone `Ran 12 tests in 0.067s` `OK`; `python -m py_compile` over the
  nine touched files exit 0; `graphify update .` -> 1500 nodes / 4120 edges / 71 communities
  (was 1448 / 3978 / 61). Committed `e002f1f` (9 files).
- **Earlier status:** 2026-11-20 17:57 -- session 2026-11-20-b6nq (T-047c CLOSED: the hunyuan geometry backend
  reconciled against the verified upstream API, all six reds resolved, the full suite green).
  Fixture-vs-defect call: every one of the six reds was an IMPLEMENTATION defect, no fixture was weakened; the only
  fixture change added `close()` to the `_FakePIL` stand-in (documented Pillow API `Image.close`), which makes it
  more faithful, not weaker. Fixes in `sculptr/engine/sculptr_hunyuan_backend.py`: named view files are resolved on
  disk BEFORE `from PIL import Image`, so a missing view refuses with "not a file on disk" even where Pillow is not
  importable; a settings key the panel carried as `None` now falls back to upstream's default instead of being dropped
  (`guidance_scale: None` -> 5.0 rather than the kwarg silently disappearing); the half-installed checkpoint gate names
  EVERY missing member (`config.yaml; model.fp16.safetensors missing`) instead of blaming the first absent one; PIL
  handles follow upstream's own shape (`Image.open(path).convert("RGBA")` with an explicit `close()`), no context
  protocol. Verified upstream on 2026-11-20 (`Tencent-Hunyuan/Hunyuan3D-2` main): `examples/shape_gen.py` opens
  `Image.open(path).convert("RGBA")` and exports with `mesh.export(path)`; `hy3dgen/shapegen/pipelines.py` `__call__`
  takes image / num_inference_steps / guidance_scale / octree_resolution / num_chunks / generator / enable_pbar / output_type
  and returns a list whose `[0]` is the trimesh mesh; `hy3dgen/shapegen/utils.py` `smart_load_model(model_path, subfolder,
  use_safetensors, variant)` joins `[HY3DGEN_MODELS | '~/.cache/hy3dgen', model_path, subfolder]` (an absolute root wins
  the join, so no env var and no `sys.path` insert) and reads `config.yaml` + `model.<variant>.safetensors`;
  `hy3dgen/shapegen/__init__.py` imports pipelines, postprocessors and preprocessors EAGERLY, so `import hy3dgen.shapegen`
  alone needs pyyaml, tqdm, diffusers and pymeshlab; `hy3dgen/shapegen/models/conditioner.py` imports
  `from torchvision import transforms` and `from transformers import CLIP*/Dinov2*` at module top and carries
  `DinoImageEncoderMV` (`view_num=4`), the multi-view conditioning the `hunyuan3d-dit-v2-mv` pin uses.
  Runner pins (`runtime_manifest.py PROFILES["hunyuan"]`): required `pypi_pins` gained diffusers==0.30.0,
  safetensors==0.4.4, pyyaml==6.0.2, tqdm==4.66.5, transformers==4.46.0, pymeshlab==2022.2.post3; `optional_pypi_pins`
  gained einops==0.8.0, opencv-python==4.10.0.84, omegaconf==2.3.0, pygltflib==1.16.3 (named by upstream's requirements
  list but not by the verified eager import path, and an optional miss only logs `optional_dependency_skipped`).
  Queued from this work: T-047f adapter identity -- `PROFILES["hunyuan"]["adapter"]` provisions `hunyuan3d-2.1`, whose
  shape code is the `hy3dshape` package, while this worker imports `hy3dgen.shapegen` (the 2.0 shapegen); one profile
  carries one adapter code, so a real generation run needs that decision first. T-047g health honesty -- `_SUPPORT_CODE`
  in `engine/runtime_setup.py` proves only numpy/PIL/trimesh/hub present, so the six new pins install but are never
  verified. Deliberately unchanged: the RGB-without-alpha refusal (upstream's auto-fix is `hy3dgen.rembg`, onnxruntime,
  not a carried dependency), the pinned model weights, and no test deleted or loosened.
  Verification (verbatim): `python -m compileall -q sculptr tests` exit 0; `tests/test_hunyuan_geometry_backend.py`
  `Ran 11 tests in 0.040s` OK; full suite `Ran 200 tests in 23.676s` `OK`, exit 0 -- zero failing tests.
  Committed `f9b0f6f` (3 files); `graphify update .` rebuilt 1448 nodes / 3978 edges / 61 communities (was 1445 / 3975 / 61).
  NEXT OBJECTIVE (queued): T-047d -- synchronize the installed Blender extension at
  `%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\sculptr` with the repo, restart the engine daemon,
  verify the live journal migration actually rewrote the durable records WITHOUT ever logging a removed value, and
  prepare -- not run -- real runner recovery + installation; then T-047e.
- **Earlier status 16:58 (b6nq):** T-047a corrective amendment + T-047b durable-record migration.
  Amendment: the Windows swap classification was wrong and is now verified against Microsoft's own tables
  (learn.microsoft.com system-error-code pages for 0--499, 1000--1299 and 1300--1699). The only retried refusals are
  `{5 ERROR_ACCESS_DENIED "Access is denied.", 32 ERROR_SHARING_VIOLATION "another process is already using the same
  portion of the file ... or a service cannot maintain sharing while renaming the file", 33 ERROR_LOCK_VIOLATION
  "The file specified in Pathname is being modified by another process executing a write or truncate operation"}`;
  5 is retried because this repo's live evidence (`63bb0458bb754ae6a13296e46252b700.json`, `[WinError 5] Access is
  denied` on a journal rename while a reader held the destination) is a real transient conflict, not because Access
  denied is necessarily a file lock. Everything else raises on the first refusal with advice that names its own cause:
  112 `ERROR_DISK_FULL` "There is not enough space on the disk" + 39 `ERROR_HANDLE_DISK_FULL` "The disk is full" ->
  `reason="disk_full"` -> the existing `disk_full` row; 1314 `ERROR_PRIVILEGE_NOT_HELD` "A required privilege is not
  held by the client" + 65 `ERROR_NETWORK_ACCESS_DENIED` + 19 `ERROR_WRITE_PROTECT` (plus a `PermissionError` with no
  Windows code) -> `reason="permission"` -> the existing `disk_write` row; 17 `ERROR_NOT_SAME_DEVICE` "The system
  cannot move the file to a different disk drive" (it was never a read-only attribute or ACL), 183 `ERROR_ALREADY_EXISTS`,
  1168 `ERROR_NOT_FOUND` "Element not found.", 1169 `ERROR_NO_MATCH`, 26 `ERROR_NOT_DOS_DISK`, any unlisted code ->
  `reason="other"` -> new row `swap_refused` (75 chars); 181 is not a documented code at all. Every code is a named
  constant, `_SWAP_ADVICE` carries one actionable sentence per reason, and `_failure_code` maps the reason rather than
  permanence. The retry budget, the doubling backoff and the atomicity (one `os.replace`, destination never removed)
  are unchanged. T-047b: `transfers.scrub_persisted_authority(models_root, engine_lock=, log=)` removes
  `DEPRECATED_AUTHORITY_KEYS` from every persisted application-owned record under `<models root>/.sculptr` -- intent
  and state journals, job archives and their session copies, queued command payloads, install records, and the
  diagnostics `*.log` (one JSON object a line) -- under the engine lock the caller already holds (it refuses an
  unacquired lock, because a second engine cannot hold that byte lock), rewriting via mkstemp + fsync +
  `replace_atomic`; it reports only counts (`authority_scrubbed files=N keys=M`, never a value), is idempotent (a
  record that carries nothing is not rewritten, so bytes and stamps stay), skips non-documents (the engine lock, its
  `.pid` sidecar, an interrupted writer's `.{name}.{random}` temp, a binary, unparseable JSON), leaves artifacts and
  payload stores outside the tree alone, and keeps offsets, checkpoints, digests, the pinned manifest, notices and the
  model-level `license_required`/`license_authorized` access controls. It runs once per engine start in `daemon.run()`
  after the `engine_start` event, and a fault there is logged `authority_scrub_skipped` rather than ending the engine
  (read-time `_authority()` pruning stays as the second layer). Verification: `compileall` exit 0; `tests/test_process.py`
  `Ran 23 tests in 0.422s` OK; new `tests/test_journal_migration.py` `Ran 16 tests in 0.826s` OK; full suite `Ran 200
  tests in 22.677s`, `FAILED (failures=1, errors=5)` = the same six pre-existing hunyuan reds, zero newly introduced;
  committed `58a1062` (6 files) plus this handoff; the unstaged hunyuan increment left untouched.
  Next exact step: `graphify update .` already re-run after these edits (graph now 1445 nodes / 3975 edges / 61
  communities, was 1388 / 3815 / 67), then
  T-047c hunyuan reconciliation against the verified upstream API (its tests must stay), T-047d re-sync the installed
  Blender extension, T-047e live runner install + CUDA (blocked until the network works); this turn's handoff docs
  committed with the code)
- **Earlier status 15:49 (b6nq):** T-047a atomic-swap retries: `process.replace_atomic`
  now retries only the Windows codes that name another process holding the name (the set was corrected the same
  evening to `{5, 32, 33}`, see the status above) with
  doubling wait capped at 0.25 s, bounded on BOTH a try count (12) and a wall (2.0 s), env knobs
  `SCULPTR_REPLACE_TRIES|BASE_WAIT|MAX_WAIT|BUDGET`; a refusal that names the file itself (a space shortage, a
  missing privilege, a name that cannot carry the swap, any unlisted code) raises on the FIRST refusal -- nothing
  permanent is swallowed;
  still exactly one `os.replace`, no copy fallback, the destination is never removed so the record on disk survives;
  new `ReplaceRefused(OSError)` carries `cause`/`tries`/`waited_seconds`/`permanent` and embeds the original
  `[WinError N]` text; daemon maps permanent -> `disk_write`, transient-exhausted -> new `record_locked` UI row,
  phase `storage`; `EngineLock._record_holder` asks `tries=2, budget=0.05`; +9 behavioural cases in
  `tests/test_process.py` -- 22 green in that module, 63 green across the UI/journal/recovery guards;
  `compileall` exit 0; suite `Ran 183 tests in 21.833s`, `FAILED (failures=1, errors=5)` = the same six pre-existing
  hunyuan reds, zero newly introduced; graphify rebuilt 1388 nodes / 3815 edges / 67 communities; committed `7a59da8`
  (4 files) plus this handoff; the unstaged hunyuan increment left untouched as required.
  Next exact step: T-047b -- physically remove the deprecated authority keys from the
  on-disk journals (`DEPRECATED_AUTHORITY_KEYS` at `transfers.py:64`), load-time `_authority()` pruning alone is not
  enough, unrelated state and downloaded artifacts must survive)
- **Earlier status 15:12 (b6nq):** T-047 runner recovery -- the daemon resume sweep now routes `RUNNER_MODEL_ID` to
  provisioning (`runtime_install`, the request the Runner card's Resume sends, workers from the swept transfer's own
  manifest, pinned-set fallback), a stalled resume opens the transfer's own durable backoff instead of a new attempt
  every sweep, `begin()` preserves that stall run, one UI row for `resume_stalled`;
  `tests/test_engine_runner_resume.py` 11 behavioural cases green; suite
  `Ran 174 tests in 22.702s` and re-verified `Ran 174 tests in 22.960s`,
  `FAILED (failures=1, errors=5)` -- the six reds are the
  pre-existing unstaged hunyuan increment, none newly introduced; `compileall` exit 0;
  committed `7243daf` with this handoff; live re-install still blocked by sandbox DNS)
- **Earlier status 14:32 (w9zt):** T-046 territory / region / accept-terms / notice-gate removed
  across the live path + journal migration + live Blender 5.2 lifecycle proven + both runtime
  causes diagnosed; suite `Ran 163 tests in 21.903s`, `FAILED (failures=1, errors=5)` -- the six
  reds are the pre-existing uncommitted hunyuan increment, not that one; `compileall` exit 0;
  committed with this handoff
- **Earlier status 12:32 (k3f7):** T-045 objective 4 increment 1: standalone Hunyuan3D 2.0 geometry backend + 11-case guard landed; suite Ran 143, 0 failed,
  21.9 s; `compileall` exit 0; graphify updated; committed with this handoff
- **Earlier status 11:20 (t4r2):** T-044 done: compatible stacks share ONE environment, committed
  `1d49b7c`; suite Ran 132, 0 failed, 22.0 s; `compileall` exit 0; `graphify update .` rebuilt 1252 nodes
- **T-047a code-classification amendment + T-047b durable-record migration (b6nq, 16:24-16:58):** the amendment first.
  The retry set the previous bullet wrote was checked against Microsoft's system-error-code tables
  (learn.microsoft.com, the 0--499, 1000--1299 and 1300--1699 pages) and is wrong; verified wording: 32
  `ERROR_SHARING_VIOLATION` "another process is already using the same portion of the file specified in Pathname for
  I/O, or a service cannot maintain sharing while renaming the file"; 33 `ERROR_LOCK_VIOLATION` "The file specified in
  Pathname is being modified by another process executing a write or truncate operation"; 5 `ERROR_ACCESS_DENIED`
  "Access is denied."; 17 `ERROR_NOT_SAME_DEVICE` "The system cannot move the file to a different disk drive" (it never
  named a read-only attribute or an ACL); 112 `ERROR_DISK_FULL` "There is not enough space on the disk"; 39
  `ERROR_HANDLE_DISK_FULL` "The disk is full"; 1314 `ERROR_PRIVILEGE_NOT_HELD` "A required privilege is not held by the
  client"; 1168 `ERROR_NOT_FOUND` "Element not found."; 1169 `ERROR_NO_MATCH`; 26 `ERROR_NOT_DOS_DISK` "The specified
  disk or diskette cannot be accessed"; 183 `ERROR_ALREADY_EXISTS`; 181 has no entry at all. The conservative retried
  set is therefore `{5, 32, 33}` -- 5 because the repo's own live journal failure is a real transient conflict, not
  because Access denied names a lock -- and a shortage of space or a missing privilege now raises on the first attempt
  with advice that names its own cause, so it is an actionable storage or permissions error rather than a file-lock
  diagnostic. Every code is a named constant, `_SWAP_ADVICE` carries the per-reason sentence, `ReplaceRefused` gained
  `reason`, and `_failure_code` maps the reason; the tests for the old "stuck codes" case were replaced by a disk-space
  case and a privilege case, plus a `PermissionError` with no Windows code and an impossible name. The retry budget, the
  doubling backoff, the single `os.replace` and the never-removed destination are untouched.
  T-047b then landed the physical pass: `transfers.scrub_persisted_authority(models_root, engine_lock=, log=)` walks
  `<models root>/.sculptr`, rewrites any `*.json` record and any `*.log` JSONL line that carries a
  `DEPRECATED_AUTHORITY_KEYS` key through mkstemp + fsync + `replace_atomic`, refuses to run without an acquired
  `EngineLock`, and reports only counts; `daemon.run()` runs it once per engine start after the `engine_start` event, and
  a fault there logs `authority_scrub_skipped`. Verified: `compileall` exit 0; `tests/test_process.py` `Ran 23 tests in
  0.422s` OK; `tests/test_journal_migration.py` `Ran 16 tests in 0.826s` OK; full suite `Ran 200 tests in 22.677s`,
  `FAILED (failures=1, errors=5)` = the same six pre-existing hunyuan reds, zero newly introduced. Committed `58a1062`
  (6 files) plus this handoff; the hunyuan increment stayed unstaged.
- **T-047a atomic-swap retries (b6nq, 15:26-15:49):** the journal layer got its own bound. `process.replace_atomic`
  before: `except PermissionError` retried ALL of them 10 times with linear `0.02 * (n+1)` sleep (1.1 s burned) and
  a non-permission `OSError` escaped unclassified -- a read-only attribute or ACL denial therefore looked like an
  unbounded stall, and no caller could separate "a reader held it, and waiting might work" from "this file refuses
  writes, and no button fixes that". After: `_replace_retryable` reads `winerror` and retries only
  `{5, 32, 33}` (the set as written that afternoon -- `{5, 26, 112, 1168, 1169, 1314}` -- was corrected hours
  later the same day, see the amendment bullet below; 26 is `ERROR_NOT_DOS_DISK`, 112 `ERROR_DISK_FULL`,
  1168 `ERROR_NOT_FOUND`, 1169 `ERROR_NO_MATCH`, 1314 `ERROR_PRIVILEGE_NOT_HELD`, and none of them names
  waiting) -- the codes that name another process holding the name (32 "another process is already using the same
  portion of the file ... or a service cannot maintain sharing while renaming the file", 33 "The file specified in
  Pathname is being modified by another process executing a write or truncate operation"), and 5 because this repo's
  own archive evidence is
  `[WinError 5] Access is denied` on a journal rename while a reader held the destination; Python opens without
  `FILE_SHARE_DELETE`, which is what makes a read-only open block a rename at all) -- waits double to a 0.25 s cap
  and stop at 12 tries OR a 2.0 s wall, whichever comes first, all four knobs env-overridable
  (`SCULPTR_REPLACE_TRIES|BASE_WAIT|MAX_WAIT|BUDGET`, read at call time so a test or an operator can retune without
  a rebuild). A refusal that names the file itself, the volume or a privilege (as corrected: a space shortage, a
  missing privilege, a typed path error such as `NotADirectoryError`, any unlisted code) breaks on the first attempt:
  `tries == 1`, zero sleeps, `permanent is True`. The raise is
  `ReplaceRefused(OSError)` -- an `OSError`, so every existing `except OSError` in `transfers._write`,
  `protocol.atomic_write_json` and `EngineLock._record_holder` still works -- carrying `cause`, `tries`,
  `waited_seconds`, `permanent`, `winerror`, `reason` (added with the correction), `__cause__` set, and a message that
  embeds the untouched `[WinError N] ...` text so `ui_helpers.failure_cause` still draws the errno on the card. Atomicity
  and existing data: still exactly one `os.replace` (never a copy fallback), the destination is never removed on failure,
  and the caller's `finally: temporary_path.unlink()` stays the only deletion. Reporting: `daemon._failure_code` now
  follows `ReplaceRefused.reason` -- `disk_full` -> the existing `disk_full` row, `permission` -> the existing
  `disk_write` row (it already said "The models folder could not be written. Check it is writable and press Resume."),
  `lock` -> `record_locked` ("A reader held the record while it was replaced. Bytes kept. Press Retry."), anything else
  -> the new `swap_refused` row ("The record could not be put in place. Its previous copy stays; press Retry.", 75
  chars); `_failure_phase` -> `storage` for all of them. `CheckpointError(TransferPaused)` in
  `hub._commit` already unwinds a journal-write failure like a pause with committed bytes kept, so nothing new was
  needed on the download side. `EngineLock._record_holder` (the informational pid sidecar, deliberately swallowed) now
  asks `tries=2, budget=0.05` so a hostile filesystem cannot cost the lock path the full swap budget. Nine behavioural
  cases in `tests/test_process.py` drive a stubbed `os.replace` (real Windows handle locks cannot be produced in a
  sandbox): transient lock resolves after exactly the planned doubling waits, an always-refusing swap stops at the
  bound with the PREVIOUS record still on disk, stuck codes cost zero waits, `NotADirectoryError` is never retried,
  only the listed codes are retried, the journal record still parses after a refused swap and recovery stays
  idempotent, the pid write stays bounded, and one test really sleeps to prove the wait is not a rename hammering.
  Verified: `compileall` exit 0, `tests/test_process.py` 22 green, the UI/journal/recovery guards 63 green, full suite
  `Ran 183 tests in 21.833s` `FAILED (failures=1, errors=5)` = the same six pre-existing hunyuan reds, zero new.
  Committed `7a59da8`.
- **T-047 runner recovery (b6nq, 14:41-15:12):** the live loop is closed at the wire. `engine/daemon.py::_resume_transfers`
  had re-enqueued the runner provisioning transfer as `download_model`; `catalog.get_model("runner")`
  raises `Unknown model: runner`, `_failure_code` answered `engine_error`/`error`, and the sweep
  re-sent that attempt every `RESUME_SWEEP_INTERVAL` (30 s) -- twelve `resume-*.json` archives in the
  live root, 2.59 GB of 5.26 GB of the runner transfer already on disk. Fix, in one dispatcher
  branch: `model_id == RUNNER_MODEL_ID` emits `action="runtime_install"` with
  `payload={"profiles": [...]}` -- the same transaction `operators.py:464` sends for the card's Resume,
  so one unified runner download box, no new model family and no new abstraction. Profiles come from
  the swept record's own `manifest` entries (`entry["profiles"]`), falling back to the pinned
  `runtime_manifest.PROFILES`; `_validate_runner` refuses an empty worker list for install/repair/update,
  which is why the fallback exists. Provisioning itself needed nothing new: `RunnerInstaller.provision`
  already re-opens through `states.load(identifier) or states.begin(...)`, resumes each file from
  `durable_offset = state_of_file["offset"]`, and credits installed/verified artifacts without
  re-fetching -- partial bytes, cached packages and transfer progress stay intact by construction.
  Second cause of the same loop: a resume that leaves the journal where it was is replayed without
  limit. `_resume_progress_signature` (`completed_bytes` + each file's committed offset and flags,
  deliberately NOT `state` -- the guard writes a state, so including it would hand the budget back
  every sweep) feeds `_note_resume_stall`, which counts in the transfer's own `retry` record and,
  at `RESUME_STALL_ATTEMPTS` (3, env `SCULPTR_RESUME_STALL_ATTEMPTS`), opens the pre-existing durable
  backoff: `retry.next_attempt_at = now + min(30 s * 2**(stalls-3), RESUME_STALL_MAX_BACKOFF=900 s)`,
  `consecutive_failures`, `last_error_code="resume_stalled"`, state `retrying`, message naming the
  button to press. The sweep already honours `retry.next_attempt_at`, so the stop rides an engine
  restart; `TransferStateJournal.begin()` now also preserves `retry.resume_progress` /
  `retry.resume_stalls`, so neither a restart nor a provisioning pass that re-opens the record
  gets a fresh attempt budget. The guard runs before `_claim_model` (declining to start must not
  leave the transfer claimed) and never parks through `WAITING` (it is in `RESUMABLE_STATES`) or
  flips the user's intent request. `ui_helpers.FAILURE_MESSAGES["resume_stalled"]` added so the
  wait is answerable on the card. Tests: `tests/test_engine_runner_resume.py` (11 cases) drives a
  real `EngineDaemon` over a scratch models root with `_spawn` captured and every captured request
  put through `protocol.validate_command`; covers interrupted install, engine restart, resumption,
  idempotent repeated recovery, bounded retries (8 unchanged sweeps -> 3 attempts then a wait),
  growing wait across a restart, budget reset by progress, and the model channel still intact
  (`download_model`, `license_authorized` travels). Verification: `compileall` exit 0, module
  11/11 green, full suite 174 tests with only the six pre-existing hunyuan reds. NOT attempted:
  a live re-install (sandbox DNS blocked, `os error 11003`). Next exact step: `replace_atomic`
  WinError 5 retry budget. Committed `7243daf` (7 files; the unstaged hunyuan increment
  preserved as-is).
- **T-046 policy removal + runtime diagnosis (w9zt, 13:55-14:20):** removed the runner-level
  territory/region/country + accept-terms + notice-gate layer across the whole live path -- `ui.py`
  (no drawn switch, three technical failure rows), `properties.py` (no scene flag), `operators.py`
  (`_runner_declaration()` takes no settings), `bridge.py` (payload carries profiles only),
  `engine/protocol.py` (no `acknowledged` check, legacy keys typed-and-ignored), `engine/runtime_setup.py`
  (no `denied`, no `RuntimeGateError`; notices recorded as information), `engine/daemon.py` (gate branch
  gone), `runtime.py` (`license_gate(rule, ack)` -> `license_notice(rule)`, keys subset of
  `{license, license_url, code_url, note}`). Kept inert and untouched, out of scope: model-level
  `license_required`/`license_authorized`, `LicenseAuthorizationError`, `http_451` wording. Migration:
  `transfers.DEPRECATED_AUTHORITY_KEYS` + `_authority()` prunes a place/acceptance/declarer at
  `IntentJournal.load`, `TransferStateJournal.load`, `begin()`, `request_pinned()` -- nothing rewrites
  durable journals on disk. Guard swapped: `tests/test_runtime_license_gate.py` deleted,
  `tests/test_runner_no_gating.py` (13 cases) landed, `tests/test_ui_runner_failure_text.py` (14 cases)
  pins the live failure rows against both archived messages (`ui_helpers._CAUSE_WHOLE_MAX_CHARS` keeps
  a short self-named refusal whole); `test_runtime_manifest.py` /
  `test_runtime_progress.py` moved to the new arity and empty authorization.
  Stale-UI cause proven, not guessed: the installed extension was already byte-equal to the repo and
  contained no removed identifier, so the Territory dropdown the live panel drew was a stale in-memory
  registration in an un-reloaded session (classes re-registered from the module in `sys.modules`,
  `__pycache__` under both copies); "Accept terms" and the License section were real registered code.
  Installed tree re-synced (22 files hash-equal) and both `__pycache__` trees cleared. Live lifecycle
  proven in Blender 5.2 batch: 19 settings properties, none of the removed controls; a `.blend` written
  with the old flag + territory enum loads back with 19 properties and no revived value; same 19 after
  an unregister/register cycle; Models tab draws Folder / Models / License (License passive); 19
  operators registered, runner enum install/cancel/resume/repair/update/uninstall/status/health intact.
  Runtime failure diagnosed separately and NOT fixed (out of this increment): (1) the live loop --
  the daemon's transfer-resume sweep (`engine/daemon.py` ~605) re-enqueues the runner provisioning
  transfer as `download_model`, `catalog.get_model("runner")` raises `Unknown model: runner`, and
  `_failure_code` maps it to `engine_error`/`error` (twelve `resume-*.json` archives 30 s apart,
  2.59 GB of 5.26 GB done); (2) 2026-11-15 `WinError 5 Access is denied` on a `...states\*.json`
  rename from `transfers._write` via `process.replace_atomic`. Next exact step: route
  `model_id == RUNNER_MODEL_ID` to `_runtime` in that sweep, then the `replace_atomic` retry budget.
  Docs: README-2.md notices paragraph rewritten from the blocked-until-accept wording.
- **T-045 objective 4 increment 1 (k3f7, 12:20-12:32):** resumed from the clean tree at
  `d3659e7` -- the interrupted session left no log, no diff, no partial work (reality checked:
  `git status` clean, all four 11-20 logs carry summaries). Landed `sculptr/engine/sculptr_hunyuan_backend.py`,
  the module the launcher's `BACKEND_MODULES` names and that never existed before, so "Backend
  unavailable" no longer explains a clean runner. Standalone contract: stdlib imports only;
  geometry runs on the pinned adapter `hunyuan3d_dit`, looked up lazily at call time, absence
  -> plain refusal `adapter_unavailable`; checkpoint pairing derived from the catalog pins (dit
  v2-1 <-> vae v2-1, dit v2-mv <-> vae v2-0, both `config.yaml` required on disk, cross pair
  refused by name); settings bounded (steps<=100, guidance 0.1..20, octree 24..512), unknown
  keys dropped; progress locating 2 / loading 20 / denoise 85 then the launcher's GLB +
  containment check. ComfyUI native Hunyuan 2.0 is a reference table (docs URL + repackaged id
  + checkpoint identity), never imported -- the guard fails on any import root starting with
  "comfy". Guard `tests/test_hunyuan_geometry_backend.py` 11 cases (stub adapter records the
  kwargs the backend sends). NOT verified: the real adapter API pin (from_pretrained kwargs,
  sampling keywords, export_mesh) is deliberately unverified until objective 5 unpacks the
  adapter; no torch, no CUDA, no fetch, no mesh (DNS still blocked, os error 11003). Details:
  `log/2026-11-20-k3f7.md` (gitignored, local buffer) + todos T-045 + memory 2026-11-20 k3f7.
- **T-044 consolidated by pinned stack (t4r2, 10:43-11:20):** environments are now named BY THE STACK, not
  by the worker. `runtime_manifest.PROFILES` lost the hand-written `"env"` keys; `runtime.environment_name`
  derives `stack-<python>-<cuda>-torch-<build>` from the three pins, `environment_groups` collapses
  profiles that agree in canonical PROFILES order, and `_build_environments` iterates GROUPS: one `uv venv`
  per environment and ONE `uv pip install` over the deduplicated union of that group's local wheels and
  PyPI pins, so a shared stack's interpreter, packages and uv cache are created, installed and credited
  once instead of per worker. Each worker of a group keeps its own health record but reads back the same
  env/directory/python, so `daemon._inference` still verifies it through `runtime.environment_interpreter`
  for free. Nothing was merged across an incompatible pin: `runtime.pinned_build_conflicts` reads the
  wheel file name (`torch-2.5.1+cu124-cp310-...` -> `torch`, `spconv_cu124-2.3.7-...` -> `spconv_cu124`)
  and `_build_environments` raises `RuntimeSetupError("environment_dependency_conflict")` BEFORE uv runs,
  so a manifest that asks one environment for two builds of a distribution cannot leave a venv holding
  one of them. Today's pins keep the two workers apart on evidence -- Hi3DGen torch 2.4.0+cu124 with
  `spconv_cu124` 2.3.7 / xformers built against that ABI versus Hunyuan 2.5.1+cu124 -- and the test pins
  that the forbidden cross-stack union reports exactly `torch:` and `torchvision:` while each stack alone
  reports nothing. Measured uv rule implemented in the same session: `uv venv` over an existing
  environment exits 2 ("A virtual environment already exists at ...", hint `--clear`), so a finished
  environment is REUSED (health still decides its identity) and a marked one whose launcher is gone is
  CLEARED and recreated, never trusted. `uninstall` is now driven by the DIRECTORY, so a shared
  environment is removed once, its notice names every worker it carries, and a directory outside `envs/`
  is never touched. README-2.md: derived names in the tree, the "never re-used across workers" sentence
  replaced by the real rule, the stale `runtime/hunyuan` tree pointed at `runner/envs/<stack>`, and the
  false limitation "runtime environment creation ... not implemented" replaced with the true one.
  Evidence: 8 new cases in `tests/test_runtime_shared_environment.py` (pure name/group/refusal cases plus
  real-directory uninstall cases) and a real uv-built venv (uv 0.12.1, `pyvenv.cfg` with
  `include-system-site-packages = false`) that passes `environment_isolation` -- the q7mt boundary about
  uv's `pyvenv.cfg` is now closed for the identity rule.
  STILL NOT VERIFIED (do not assume otherwise): the pinned uv 0.13.9 binary and CPython 3.10.21 build
  never ran here; the cu124 torch wheels were never transferred or installed; this sandbox blocks DNS
  (os error 11003) so uv cannot reach PyPI, and the install pass is proven only up to uv's own wheel
  validation for a LOCAL wheel spec (uv rejected the hand-made fixture wheel: missing
  `<dist>-<ver>-<tag>.dist-info/WHEEL` with a parseable `Wheel: 1.0`); no torch import, no CUDA query,
  no checkpoint fetch, no mesh export. The GPU is present (nvidia-smi: RTX 3080 Laptop, 16384 MiB) but
  nothing has imported torch -- objective 5 needs a machine where the pinned downloads are allowed.
- **T-043 assumption corrected by measurement (q7mt, same session):** the T-043 note claimed `-I -s`
  was the wound (a venv launcher blinded to its own `site-packages`). Measured, that is false. A real
  temporary venv built with stdlib `venv` (no pip, no PyTorch, no CUDA), owning a package installed
  only inside it plus a module only next to the worker script, shows: `-u`, `-E -u` AND `-I -s -u` all
  import the env-only package (so `sys.path` patching was never needed for that half -- lowercase
  `-s` only disables a user-level tree); `-S` is what disables site initialization -- the env-only
  import then fails and the reported `prefix` collapses onto `base_prefix`; `-I` instead drops the
  SCRIPT DIRECTORY, so the module beside the worker script stops importing, and the runner's backend
  modules live next to that script, which is the real reason a script-based worker cannot run isolated.
  Isolation is now decided from observed identity, not flag lore: `environment_isolation` (and the
  mirror in `inference_runner._environment_check`) demand launcher + `prefix == environment` +
  `prefix != base_prefix` + no foreign `site-packages` in `sys.path`; `_ISOLATION_CODE` reports
  `executable`/`prefix`/`base_prefix`/`path`. The sibling-environment case proves why import success
  alone proves nothing (a sibling resolves its own package; only the identity refuses it), and a
  `PYTHONPATH` pointing at a foreign `site-packages` is refused. `tests/test_runner_worker_environment.py`
  is now behavioural (8 real subprocess cases over a real venv) instead of source-string guards, per
  the user's correction; the previous string-shape guards were removed, not just softened. Suite
  124 OK (126 before: -10 string/pure cases, +8 behavioural). Diff: 4 code files (`runtime.py`
  isolation rules, `runtime_setup.py` probe payload + comment, `daemon.py` worker comment,
  `inference_runner.py` check + docstring) plus the test module. Still not verified: uv never ran,
  no torch wheel installed, no CUDA queried, no inference run, no mesh exported -- the venv used is
  stdlib, not uv; the uv `pyvenv.cfg` path still needs hardware (objective 5).
- **Objective 2, worker interpreter selection (q7mt, T-043):** the real defect was the FLAGS, not argv[0].
  `daemon._inference` already started the persisted interpreter as argv[0], but with `-I -s` the
  worker's launcher was blinded to its OWN environment (no `site`, no `pyvenv.cfg`), so the venv's
  `site-packages` were absent from the search order -- which is why the code passed `--env` and did
  `sys.path[:0] = [<env>/site-packages]`. The probes never had that wound (`_probe` runs
  `interpreter -E -u -c code`), so worker and probe disagreed with each other. Fix, in one rule now
  shared by engine and tests (`sculptr/runtime.py`, pure): `environment_launcher` /
  `environment_interpreter` / `environment_isolation`. `daemon._inference` resolves the recorded
  interpreter through it -- anything that is not `<env>/Scripts/python.exe` (nt) or `<env>/bin/python`
  (posix) raises `ValueError` and becomes `RuntimeSetupError("environment_refused", artifact=profile)`
  pointing at Repair, so Blender's own interpreter, a system python, a sibling environment, a
  python-build-standalone seeding shim (`Lib/venv/scripts/nt/python.exe`) or a relative path can never
  be started. Worker argv is now `<launcher> -u inference_runner.py --request ... --state ...
  --environment <env>`: no `-I`, no `-s`, no `--env`; the child environment is an explicit allowlist
  with no `PYTHONPATH`/`PYTHONHOME` and `PYTHONNOUSERSITE=1`, so nothing is injectable and the venv
  resolves itself. `inference_runner.py` lost `_environment_paths` and gained
  `WorkerEnvironmentMismatch` + `_environment_check`, run BEFORE importing any backend: the process must
  be that launcher (a symlinked or copied launcher is not treated as foreign, because uv installs it
  that way) and no `site-packages` outside the environment may sit in `sys.path`; refusal writes
  `phase="environment"`, `error_code="worker_environment_refused"`, exit 2, and the first progress line
  names the interpreter that ran. `runtime_setup._health` runs a new `_ISOLATION_CODE` probe per profile
  through `environment_isolation` as the `environment` health check, so a pinned-but-unreachable stack
  never reports ready and Repair re-runs the same check. One botched edit swallowed the `_SPCONV_CODE`
  opener; `compileall` caught it and it was repaired before the suite ran. New
  `tests/test_runner_worker_environment.py` (10 cases) pins launcher shape per platform, five recorded-path
  refusals, a posix-launcher-on-nt refusal, the isolation verdicts (pass, foreign interpreter, foreign
  package tree, empty report) and two source guards that keep `-I`/`-s`/`--env`/`sys.path[:0]` gone.
  Diff: 4 files, 203 insertions / 21 deletions. NOT verified, honestly: uv never ran, no torch wheel
  installed, no CUDA queried, no checkpoint fetched, no inference run, no mesh exported, no panel
  rendered -- a real uv venv still has to be observed on hardware for the launcher/`pyvenv.cfg` path.
  Details: `.handoff/log/2026-11-20-q7mt.md`.
- **Objective 1, territorial policy removed (v8wk):** the runner no longer holds any geographic or
  policy machinery. Deleted from `sculptr/runtime.py`: `TERRITORY_MEMBERSHIP` (90-entry country table
  with a mis-keyed `e-swatinis` entry), `territory_of`, and the `territory` argument of
  `license_gate` / `eligible_profiles` / `estimate` / `status` (now `license_gate(rule_key, acknowledged)`,
  one boolean). `runtime_manifest.py` LICENSES lost both `territories_excluded` keys and the territory
  sentences. `properties.py` lost the `runner_territory` EnumProperty (5 items); `ui.py` lost
  `_runner_declared_territory` and the "Territory" row, and the card now says blocked profiles are
  "blocked until you accept the license terms"; `bridge.py` payload + `_record_runner_intent`
  authorization carry only `{"acknowledged": ...}` (the `"declared_by": "user"` marker existed only so
  a territory could not be guessed); `protocol.py` `_validate_runner` no longer demands a
  `payload.territory`; `runtime_setup.py provision()` and `RuntimeGateError` speak of the acceptance,
  and the intent's recorded acceptance is refilled only when absent (a recorded acceptance survives a
  resume, the same rule as model transfers); `daemon.py` + `transfers.py` comments reworded;
  `README-2.md:161` paragraph rewritten (gated / authenticated / removed upstreams now documented as
  ordinary actionable download errors, decided where the bytes are fetched).
  **Kept, deliberately:** the single user acceptance flag `runner_terms_acknowledged` (payload `acknowledged`)
  so the upstream notice and its link still travel with every refusal, and the model-level
  authorization for restricted catalog entries (`catalog.py` `restricted` / `license_url`, the
  `download_model` `license_authorized` gate) -- both are the user's own statements, not a policy about
  a place. Tests rewritten, not weakened: `test_runtime_license_gate.py` (NoticeGate 4 + EngineRefusal 2,
  drives only the unaccepted request so no test can start fetching bytes), `test_runtime_manifest.py`
  (Territory class -> NoticeGate), `test_runtime_progress.py` authorization + `estimate` arity. The run
  itself caught one genuine leftover (`test_runtime_progress.py:74` still passed a place to `estimate`).
  Proof of removal: grep for `territor` (any case) and for `united-states|european|romania|south-korea`
  across *.py and *.md = no matches. Validation honesty: unit tests only -- no torch installed, no
  checkpoint fetched, no GPU inference, no mesh export, no Blender panel render.
  Details: `.handoff/log/2026-11-20-v8wk.md`.
- **Runner layer audit + checkpoint (rz4c, simplified-runtime spec batch 1):** the unified runner
  existed only as uncommitted files -- `sculptr/runtime.py` (plan/status, 384 lines),
  `sculptr/runtime_manifest.py` (pinned artifacts: uv binary, python-build-standalone CPython,
  torch cu124 wheels, PyPI wheels; 485 lines), `sculptr/engine/runtime_setup.py` (install/repair/
  uninstall, aggregate progress, resume, health probes; 1084 lines), plumbing through
  daemon/protocol/hub/transfers/bridge/operators/properties/ui, and `tests/test_runtime_*.py`.
  Audit of the spec's open items: the daemon worker seam is ALREADY done -- `daemon.py:1494` passes
  `--env <environment>` and `inference_runner.py:108` consumes it, so a backend cannot import an
  unpinned torch; the runtime progress and state tests exist and pass (117 tests, 0 failed, 20.3 s).
  Left open, deliberately untouched that batch: the territory-membership gate
  (`runtime.py:53-219`) still in the runner (now removed, see v8wk), one venv per profile instead of one
  shared environment, `catalog.py` hi3d still pinning `Stable-X/trellis-normal-v0-1` (kept per the user:
  it is Hi3DGen's fine-tuned geometry checkpoint), and no Hunyuan geometry module yet (`BACKEND_MODULES`
  names only `sculptr_hunyuan_backend` / `sculptr_hi3d_backend`). Nothing validated on hardware: no torch
  installed, no checkpoint fetched, no GPU inference run.
- **Folder alert still on (j4vt, T-036):** T-035 fixed the transfer half; the second screenshot (15:08)
  proved a second source in the same boolean. `ui_helpers.has_active_jobs` job clause tested against
  `ACTIVE_STATUSES`, which contains `paused`, and the live root holds 76 job archives of which 7 are
  `status=paused` ("Paused by user; committed bytes kept -- resume when ready"): a download the user
  stopped writes nothing, so the red hint and the grey Change stayed on forever, with Pause already
  pressed and Cancel unable to touch the archive. `bridge.py:90 ACTIVE_STATUSES` never contained
  `paused`, so bridge + operator + `transfer_busy` already agreed -- the panel was the last layer
  disagreeing. Fix: job clause -> `IN_PROGRESS_STATUSES` (`ui_helpers.py:378`) and the comment over
  `ACTIVE_STATUSES` made truthful (paused is unfinished work for rows/Resume, not a writer for the
  folder gate). Second discovery: the live models root is the DATAFILES default
  `...\Blender Foundation\Blender\5.2\datafiles\sculptr\models`, NOT `Documents\Projects\Local AI\SculptR_Models`;
  `%APPDATA%` had never been scanned, so every journal read in T-035 came from a root last touched
  2026-11-17 23:47. Proof: `unsloth-tmp/gate_replay.py` over the live root's 76 archives + 5 merged
  transfers -- True on the stale installed copy, **False** after the re-sync for `engine_alive` both
  True/False; live Blender 5.2.3 `-b` (`unsloth-tmp/blender_gate_check.py`) reads the add-on's own
  `models_directory` (that root) and prints `has_active_jobs: False`, exit 0. The `%APPDATA%` copy was
  stale for this edit, so all 11 files were re-synced and hash-pairwise-proven
  (`unsloth-tmp/sync_installed.py`; ui_helpers 17654 B `cab0298728a9`, others unchanged). Tests +5 in
  new `tests/test_ui_folder_busy_gate.py` (pins `paused` in `ACTIVE_STATUSES` and out of
  `IN_PROGRESS_STATUSES`); suite Ran **90, 0 failed**; `compileall` exit 0 both trees;
  `graphify update .` 1034 nodes / 2749 edges / 48 communities. Untouched findings left open:
  `models_directory` is not persisted in prefs, so every restart retargets the DATAFILES default and
  silently loses the folder the user chose; `t-e2c6328e...` reports `installed` with
  `completed_bytes=0` of 8022078964, which renders as the screenshot's "Saved 0 B of 7.47 GB".
  Details: `.handoff/log/2026-11-18-j4vt.md` 15:49.
- **Busy gate + button label (b8qm, T-035):** both reported symptoms came from one line -- `ui.py:512-528`
- **Busy gate + button label (b8qm, T-035):** both reported symptoms came from one line -- `ui.py:512-528`
  sets `busy = has_active_jobs(_SNAPSHOT)`, which greys the Change button and draws the red hint. `transfer_busy`
  and `bridge.has_busy_work` read only the STATE journal, whose only writer is the engine, so a session that died
  mid-chunk left `queued`/`active`/`verifying` forever: Pause and Cancel write the INTENT journal only, so the panel
  kept reporting a download no process owns and blocked the folder with no way out (reproduced:
  `unsloth-tmp/busy_gate_probe.py` -> `has_active_jobs` True for a paused/discarded intent over a resumable state).
  Fix at the merge layer: `_reconciled_state` + `merged_records(models_root, *, engine_alive=True)` report a state
  nothing can advance through the user's intent; `bridge.transfer_records`/`has_busy_work` pass
  `engine_alive=self._is_running()` and liveness joined the 1s record-cache key (`_transfers_alive`). Button
  relabelled `Change` -> `Change Folder`; README-2.md:106 renamed. Tests +7 (3 in `test_transfers.py`, 3 in new
  `test_bridge_busy_gate.py`, 1 AST case in `test_ui_transfer_controls.py`); suite Ran **85, 0 failed** (78 before);
  `compileall` exit 0; `graphify update .` = 1024 nodes / 2732 edges / 46 communities; installed `%APPDATA%` copy
  hash-equal (ui 262A06A2DBA8, ui_helpers 878F9E7683F3, transfers 784CB428360B, bridge 6A85FAA1DE2B); `blender -b`
  starts clean. NOT verified: the drawer rendered against the user's live journals -- the only record on disk now is
  `t-284ef2be...` state `discarded` (busy False). Details: `.handoff/log/2026-11-18-b8qm.md` 14:33.
- **Downloads, digest kind (kv8x, T-034):** an LFS/XET-stored file has no content blob -- its git blob is the ~135-byte
  pointer text, so `blobId` describes metadata and can never match the payload. `_remote_file` used to carry it
  as `git_sha1` for EVERY file, so the 7,366,389,768-byte Hunyuan checkpoint failed verification always:
  quarantine, `_IntegrityRestart`, `download_model` re-download from byte 0 -- the user-visible "reaches ~100%
  then starts again at 0, never completes". Fix is at the manifest layer (`sculptr/engine/hub.py`): new
  `_lfs_content_digest` (`lfs.sha256`, tree-API spelling `lfs.oid`, 64-hex checked) becomes the content pin,
  `blobId` is kept only for a file with no pointer and no content digest, a pointer/manifest size disagreement
  and a pin the revision contradicts are refused BEFORE any byte is requested, and `resolve_model` logs
  `manifest_without_digest` when a file ends with no digest. Both checkpoints' content SHA-256s were measured
  by streaming the served bytes and are now pinned in `HUNYUAN_FILES`. Docs accurate: README-2.md safeguards
  + `hub.py` docstring. Suite Ran **80, 0 failed** (baseline 75; `tests/test_hub_manifest.py` +
  `ServerBehaviour.stored_as_pointer` in the fake CDN); `compileall` exit 0; Blender 5.2.3 batch imports the
  installed copy and prints `resolved git_sha1: None`, clean quit (crash mtime still 08:32:29); installed
  `%APPDATA%` copy hash-equal (`hub.py` 492041DAD72B..., `catalog.py` 23BA4D407E7A...); `graphify update .`
  = 1007 nodes / 2685 edges / 49 communities. NOT verified: a live 7.37 GB install through the engine. Details:
  `.handoff/log/2026-11-18-kv8x.md` 12:48.
- **Notice rows, reserved (n6rq, T-033):** the transfer reason is one row that exists every frame --
  `reason_row = card.row()` outside any condition, message in the `if`, `NOTICE_SLOT` (`ui.py:42`, `" "`) in
  the `else`, drawn under the status line and above `card.progress(...)` in both the model card and the
  Downloads rows. `tests/test_ui_reason_slots.py` (3 AST cases) pins that shape; proof of sensitivity:
  `unsloth-tmp/guard_slot_proof.py` re-ran it on three broken variants, one failure each. Suite Ran 75,
  0 failed; Blender 5.2 batch loads the new ui.py; installed `%APPDATA%\...\Blender\5.2\extensions\user_default\sculptr`
  re-synced (`ui.py` 704B99A2ABD890A1...). NOT verified: rendered height -- see T-026. Details:
  `.handoff/log/2026-11-18-n6rq.md` 11:26.
- **Transfer controls, one owner (n6rq, T-032):** a transfer's actions are pressed from its model card and
  nowhere else. `_draw_transfer_rows` (`sculptr/ui.py:225`) is observation-only now -- no `actions` row, no
  `transfer_id` local -- keeping `Downloads (n)`, name + size, status, progress bar, reason, `Saved x of y`
  + `Attempt n`. `SCULPTR_PT_models.draw` carries `Discard` next to `Check` (`Confirm Discard | Keep` while
  `discard_armed`, gated out for `installed` / `discarded`), so the two-step delete invariant survived the move.
  `transfer_resumable` deleted from `ui.py` imports and `ui_helpers.py` (nothing else called it). Guard
  `tests/test_ui_transfer_controls.py` (4 AST cases) + sensitivity proof `unsloth-tmp/guard_proof.py`;
  suite Ran 72 tests, 0 failed; `compileall` exit 0; repo and installed `%APPDATA%` copies hash equal
  (`ui.py` 61DF0EC7710B..., `ui_helpers.py` 71E604097ACA...); Blender 5.2.3 batch imports the new ui.py
  (exit 0, `Blender quit`, no crash file). NOT verified: the rendered rows -- worst case is the armed
  five-column card row, and it moved from the narrower Folder drawer to the wider Models drawer. Details:
  `.handoff/log/2026-11-18-n6rq.md`, todo T-032.
- **Earlier state (t4kx, 10:02):** Folder hint fits its row; Blender no longer elides it
- **Panel notices, current state (t4kx, T-031):** a one-label message must ALSO fit the drawer,
  or Blender replaces its middle with "..." and it reads as split text again. The Folder-panel
  row is only ~470 px wide (set by the "Change" / "Open in Explorer" buttons, ~6.3 px/glyph,
  so ~70-75 glyphs). The 90-char hint was shortened to 64 chars:
  `Download running. Pause or cancel it before changing the folder.` (`sculptr/ui.py:540`), with a
  comment stating the rule. Guard `tests/test_ui_notice_rows.py` now pins that text AND `MAX_LABEL_CHARS = 70`.
  Suite Ran 68 tests, 0 failed; `compileall` exit 0; repo and installed
  `%APPDATA%\...\sculptr\ui.py` both sha256 49A1C41DE002...; `graphify update .` refreshed.
  NOT verified: the rendered row -- no live Blender panel render here.
  Open same-class risk (untouched, wording change needs approval): engine notices drawn in that
  same drawer -- `sculptr/operators.py:500` resume notice ~103 glyphs, `:557` discard notice ~72.
  Earlier state (T-029 + T-030) and its sha256 7ECE43D829AD... are history in
  `.handoff/log/2026-11-18-t4kx.md`.
- **Panel notices, final state (t4kx, T-029 + T-030):** a notification message in the sidebar
  must be ONE label on ONE row with ONE icon, like the Hunyuan
  `Paused -- resume when ready: Paused by user; committed bytes kept` row. Both reported symptoms
  came from `sculptr/ui.py` splitting text before drawing it: `row.label()` per wrapped fragment
  put the fragments side by side in one row (each clipped, each with an `INFO` icon), and one-row-
  per-fragment left N stacked rows with N icons. Fix: the five message sites -- engine notice, the
  Folder-panel busy hint ("A download is still running. Pause or cancel it before changing the
  models folder."), `_draw_engine_failure` first line, the transfer-card reason (guarded `if
  reason:` so an empty reason still prints nothing), and the Models-tab card error -- each draw a
  single label and a Blender row stretches to it. The `_wrap_text` helper is deleted (nothing feeds
  it; keeping a dead splitter is debt). Guard `tests/test_ui_notice_rows.py`: fails if any `for`
  loop draws its own loop variable through `.label(...)`, if the splitter name survives, or if the
  hint text is missing. Suite Ran 68 tests, 0 failed; `compileall` exit 0; installed
  `%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\sculptr\ui.py` sha256
  7ECE43D829AD... both trees; `graphify update .` = 964 nodes / 2588 edges / 45 communities.
  NOT verified: the rendered rows -- no live Blender panel render here. Details:
  `.handoff/log/2026-11-18-t4kx.md`, todos T-029 and T-030.
- **Side fix this hour (t4kx):** a notification message that `_wrap_text` splits was drawn as
  several clipped columns on ONE row, each with its own icon (engine notice under "Engine
  running", plus the red "A download is still running. Pause or cancel it before changing the
  models folder." under Change / Open in Explorer). Cause `sculptr/ui.py`: `notice_row =
  layout.row()` (202) and `hint = layout.row()` (554) sat OUTSIDE the `for line in _wrap_text(...)`
  loop, and Blender lays every `row.label()` side by side. Fix: the `.row()` plus its `alert`
  moved inside both loops, so each wrapped line is its own row; `icon="INFO"`, alert state, and
  the message text unchanged. The three `box.label()` loops already mint a row per call, untouched.
  Guard `tests/test_ui_notice_rows.py` (AST scan per function scope; the deliberate model-card
  `title.label` name+size pair stays legal). Suite Ran 68 tests, 0 failed; `compileall` exit 0;
  installed `%APPDATA%` ui.py re-synced (both sha256 EA464B03AB47...) after a diff proved the
  copies differed only by this fix; `graphify update .` rebuilt 971 nodes / 2603 edges / 47
  communities (p9mc's refusal recovered). NOT verified: the rendered sidebar pixels -- no live
  panel here. Details: `.handoff/log/2026-11-18-t4kx.md`, todo T-029.
- **Side fix this hour (p9mc):** the Models-tab license notice is now its own collapsible
  sidebar section instead of loose rows above the model cards. `sculptr/ui.py`: new child panel
  `SCULPTR_PT_license` (`bl_parent_id = "SCULPTR_PT_root"`, `bl_label` "License", `bl_order` 1,
  poll `active_tab == "MODELS"`, the five label lines drawn on `self.layout` with text unchanged);
  `SCULPTR_PT_models` renumbered to `bl_order` 2 and its `license_box = layout.box()` rows deleted,
  so the notice lives in exactly one section; `CLASSES` extended. README-2.md line 42 reworded to
  name the License section. Verified in Blender 5.2.3 batch (`blender -b --python unsloth-tmp/panel_sections.py`):
  `sections for MODELS : ['Folder (order 0)', 'License (order 1)', 'Models (order 2)']` against the
  real `bpy.context.scene.sculptr`, GENERATE tab unchanged, clean quit and the crash file keeps
  mtime 08:32:29. Installed `%APPDATA%` copy re-synced (ui.py sha256 `28103b042d78...` both trees).
  Guard test `tests/test_ui_panel_sections.py`; suite Ran 67 tests, 0 failed; `compileall` exit 0.
  NOT refreshed: `graphify update .` refused ("new graph has 958 nodes but existing graph.json has
  965 ... missing chunk files"), nothing written, so `graphify-out/graph.json` no longer knows
  `SCULPTR_PT_license`; `--force` is documented for code-deleting refactors, not this. Details:
  `.handoff/log/2026-11-18-p9mc.md`, todo T-028.
- **Earlier this hour (w7fk):** Blender stopped working on exit and wrote
  `%TEMP%\blender.crash.txt`. Cause: at quit Blender clears its modules, which drops the last reference
  to the bridge singleton `_CLIENT`, so `sculptr/bridge.py` `__del__` ran `stop("__del__")` ->
  `_log_event` -> `event` -> `diagnostics.py:111` `datetime.now()` inside a finalizing CPython 3.13
  whose C-extension state is already cleared; the fault is in `python313.dll` (read at `0x40`), not
  catchable from Python. The `atexit` hook had already retired the session, so `__del__` was repeating
  the whole shutdown. Fix: `BridgeClient._shutdown_done` + `shutdown_once(reason)`; `__exit__`, `__del__`
  and the module-level `stop()` route through it, `configure()` clears the flag with the new session,
  and `stop()` marks the flag before it does any work. Reproduced and disproved under Blender 5.2
  batch with `blender -b --python unsloth-tmp/blender_repro.py`: unfixed -> `Writing: ...\blender.crash.txt`
  + `EXCEPTION_ACCESS_VIOLATION` + backtrace `bridge.py:189 in __del__` -> `577 in stop` -> `981 in _log_event`
  -> `diagnostics.py:104 in event` -> `111 in _emit`; fixed -> clean `Blender quit`, crash mtime still
  08:32:29. Added `tests/test_bridge_shutdown.py` (5 cases); suite Ran 66 tests, 0 failed; `graphify update .`
  = 965 nodes / 2584 edges / 47 communities; installed copy in sync (sha256 A9024AA2A42B both trees).
  Details: `.handoff/log/2026-11-18-w7fk.md`, todos T-027.
- **Earlier this day (j2vq):** the Models-tab license checkbox (`ui.py` `prop(preferences,
  "hunyuan_license_confirmed")` at 599) and the whole acceptance rule are gone. Deleted the
  `hunyuan_license_confirmed` BoolProperty (`properties.py:22`) and both boxes now print only the
  statement "This extension is only a hub for you to download and launch the models." /
  "License for their use can only be granted by Tencent" plus the two license URLs as label text
  (`ui.py` needed the `catalog` URL import; boxes use `icon="INFO"`, no `alert`, since nothing is
  pending). Gates removed: `ui.py` Resume-enabled conjunct, the `Accept the license below to resume`
  card label, Retry/Download enable flags and `_model_requires_license`; `operators.py` download
  refusal, `configure` license arg, `license_confirmed` payload key, `_requires_hunyuan_license`,
  and Resume's `if get_preferences(...)` guard (now always `authorize_transfer(transfer_id, True)`
  for a stale intent — that is what lets the screenshot's `hunyuan` transfer resume instead of
  re-pausing at `daemon.py:582`); `bridge.py` always authorizes (`_license_authorized = True`, both
  `configure` defaults, `settings_from_context` returns `True`). Engine keeps the
  `license_required`/`license_authorized` fields and its refusals as inert invariants -- deleting
  them touches 11 test call sites, so it stays a proposal. Six files mirrored into the Blender 5.2
  copy (diff showed the copies were in sync first). Suite still Ran 61 tests, 0 failed; grep proves
  no read of the deleted property survives. Unverified by design: the live panel text (no Blender
  here) and Blender's handling of the now-unregistered `hunyuan_license_confirmed` key in an old
  prefs file -- T-026. Details: `.handoff/log/2026-11-18-j2vq.md`, todos T-025.
- **Side fix this hour (z9kx) [superseded by j2vq for the Models tab]:** the Add-on Preferences box dropped its `I accept the Hunyuan
  license for this US deployment` checkbox (`sculptr/properties.py:35` `warning.prop`) and now prints
  "This extension is only a hub for you to download and launch the models." + "License for their use
  can only be granted by Tencent" plus both license URLs (imported from `catalog.py`). Blender labels
  do not wrap and have no hyperlinks, hence the two-label split and the URL-as-text. Models-tab
  acceptance (`ui.py:594-601`) untouched then, so every license gate still worked at that hour.
  Mirrored into the Blender 5.2-loaded copy; `README-2.md` 47/110/440 corrected. Suite still 61/0.
  Details: `.handoff/log/2026-11-17-z9kx.md`, todos T-024.
- **Objective:** background downloads + crash-safe resume per
  `SculptR_Background_Download_Fix_Updated.md`. **Status: complete.** No open defect from that
  objective. Open follow-ups now: T-019 (docs + handoff refresh) and T-026 (live-Blender panel
  verification). T-027, the quit crash, is closed 08:52.
- **Side fix this hour (q4zn):** the flickering UI banner `I/O operation on closed file.` was
  `sculptr/bridge.py` `_write_heartbeat`: `stream.write("\n")` sat OUTSIDE the `with path.open("w")`
  on a closed handle, raised `ValueError`, and slipped past `except OSError` out of `snapshot()`
  into the UI poll (`ui.py` `_poll_runtime` -> `_RUNTIME_ERROR` row). Rate-limited by
  `BRIDGE_HEARTBEAT_INTERVAL`, hence the flicker. Write moved inside the `with`, handler widened to
  `(OSError, ValueError)`; same patch in the copy Blender 5.2 loads under `%APPDATA%`; guard added
  as `tests/test_bridge_heartbeat.py`. Suite now Ran 61 tests, 0 failed. Details:
  `.handoff/log/2026-11-17-q4zn.md`, todos T-023.
- **Prior side fix (v7dq):** enabling the extension failed with Blender's report
  `name 'Any' is not defined`; cause `sculptr/ui.py` annotated `_age_label(epoch: Any)` while
  importing only `Mapping`. Fixed in the repo and in the copy Blender 5.2 loads
  (`%APPDATA%\...\extensions\user_default\sculptr`); guard added as `tests/test_extension_imports.py`.
  Suite then Ran 59 tests, 0 failed. Details: `.handoff/log/2026-11-17-v7dq.md`, todos T-022.

### Verified with evidence (all mandatory requirements satisfied)

- UI independence: `bridge.py` `snapshot()` (519) only observes; lifecycle is `configure()` (256)
  / `recover()` (337) with own backoff; recovery deferred while the old process is UNKNOWN (353);
  no Blender heartbeat thread -- `_write_heartbeat` (940, interval 83) is telemetry, engine decides
  from the client pid. Engine owns the work: external `sculptr/engine daemon.py` subprocess.
- Process liveness: `process.py` ALIVE/EXITED/UNKNOWN, typed `c_void_p` handle, `WaitForSingleObject`
  (no ambiguous 259), `EngineLock` pid byte at absolute offset 0 (`seek(0)`, 385-490),
  `set_idle_inhibition` ES_SYSTEM_REQUIRED. Lock contention proven by
  `test_a_second_engine_on_the_same_models_root_is_refused`.
- Durable intent + checkpoints: `<models root>/.sculptr/downloads/{intent,state}/<transfer_id>.json`,
  atomic fsync'd replace, identity-bound payload `<model_id>.partial/<local>.part` -> `.staged`
  -> `os.replace` -> install marker last. Monotonic durable offsets via
  `TransferStateJournal._advance_from_durable` (state writes cannot rewind a worker's committed
  bytes; checkpoints stay authoritative).
- HTTP state machine (`hub.py`): Range only for offset>0, `If-Range` strong-ETag re-offer only,
  206 Content-Range validated vs requested offset + manifest size (else `range_mismatch` keeps
  prefix), 200-after-Range never appends (`ResumeUnsupported`, offset reported), 416 never
  unlinks (663), one `RetryController` (backoff, Retry-After, `NO_PROGRESS_WINDOW=900`),
  retryable/permanent status split, free-space gate `remaining + SPACE_SLACK` (954-960),
  write+flush+fsync before the durable offset (`_commit` 896-906), integrity verified before
  promote, install marker written last.
- Recovery/resume: `daemon._resume_transfers` reopens RESUMABLE_STATES with no new command; a pause
  resumes only on a REQUESTED intent; backoff `next_attempt_at` survives restart; quit parks the
  transfer with bytes intact (interrupted ids recorded before drain; engine lock released only after
  all workers join, else `engine_lock_held` warning).
- Telemetry/IPC isolation: daemon "best-effort telemetry write" (151) and "failure is telemetry,
  never fatal" (464) wrap every log/state write; bridge wraps heartbeat (965) and intent (625)
  failures -- none can abort a download.
- UI: `ui_helpers.py` 47-57 queued/downloading/retrying/waiting for network/paused-resume/
  verifying/installed/discarded; `operators.py` Pause, Resume, two-step confirmed Discard;
  `ui.py` routes through operators only.
- Test coverage of the ten task areas, by named case (built by `unsloth-tmp/coverage_map.py`):
  1. actual SculptR storage vs volume: `test_measured_storage_keeps_ownership_and_capacity_apart`,
     `test_bytes_that_are_only_a_folder_size_never_claim_ownership`, `test_an_unmeasured_store_states_the_capacity_it_can_still_prove`,
     `test_the_bridge_answers_the_volume_even_without_an_engine` (`tests/test_ui_storage_words.py`);
     `test_shared_bytes_are_credited_once_and_foreign_bytes_stay_apart`, `test_a_file_another_owner_already_took_is_not_counted_or_reported_as_failure`.
  2. safe idempotent cleanup: `test_saved_prefixes_are_never_cleanup_candidates`, `test_abandoned_bytes_of_a_finished_transfer_are_reclaimed_once`,
     `test_preview_leaves_every_file_in_place`, `test_manual_apply_needs_the_user_confirmation`,
     `test_the_manual_tier_reclaims_a_duplicate_never_the_installed_final`, `test_a_preview_named_the_bytes_and_left_every_file`,
     `test_a_confirmed_manual_request_freed_what_the_preview_promised`, `test_the_same_request_a_second_time_removes_nothing`.
  3. stable artifact identity: `test_a_re_pinned_manifest_retires_its_transfer`, `test_an_older_spelling_of_the_same_manifest_stays_resumable`,
     `test_the_same_pinned_profile_set_maps_to_one_job_and_a_different_one_does_not`, `test_a_terminal_job_newer_than_the_transfer_never_answers_the_card`.
  4. per-artifact reader description: `test_artifacts_carry_reader_text_outside_their_identity`,
     `test_the_installed_card_states_the_inventory_the_record_can_prove`.
  5. pause/resume/retry that really works: `test_an_interrupted_runner_install_resumes_through_provisioning`,
     `test_a_second_engine_resumes_the_same_runner_transfer`, `test_user_pause_keeps_committed_bytes_and_says_why`,
     `test_truncated_connection_resumes_from_the_committed_offset`, `test_bytes_that_are_gone_offer_retry_and_never_claim_installed`.
  6. HTTP partial semantics: `test_a_range_the_server_did_not_serve_is_rejected`, `test_server_that_ignores_ranges_forces_an_explained_clean_restart`,
     `test_416_never_deletes_saved_bytes`, `test_a_prefix_with_no_journal_and_no_digest_is_quarantined`, `test_a_complete_verifiable_payload_is_adopted_without_redownloading`.
  7. bounded retries, stall detection, actionable error: `test_the_recovered_record_keeps_the_backoff_a_previous_attempt_opened`,
     `test_progress_clears_the_stall_budget`, `test_retry_after_is_honoured_and_not_shortened_by_our_backoff`,
     `test_a_refused_flush_surfaces_before_the_bytes_are_claimed`.
  8. duplicates coalesced, distinct artifacts kept distinct, compatible concurrency: `test_compatible_pins_collapse_into_one_environment`,
     `test_one_shared_environment_is_removed_once_for_two_workers`, `test_a_manifest_that_asks_for_two_builds_of_one_package_is_reported`,
     `test_every_installed_file_is_credited_and_nothing_is_fetched`, `test_second_holder_is_rejected_and_named`.
  9. restart reconciliation against real files: `test_a_replacement_engine_resumes_from_saved_bytes_and_installs`,
     `test_installed_bytes_that_are_not_on_disk_stop_claiming_installed`, `test_installed_bytes_that_are_on_disk_keep_their_record`,
     `test_an_environment_that_is_not_on_disk_stops_claiming_installed`.
  10. "Another runner install is already running" resolved: `test_an_installer_whose_holder_the_machine_cannot_find_is_reclaimed`,
     `test_a_request_that_loses_the_lock_stays_queued_and_the_next_sweep_runs_it` (the sentence itself is gone from the tree).
  UI contract: `test_the_panel_draws_one_runner_card_and_no_transfer_rows` + `tests/test_ui_card_geometry.py` (vertical units pinned
  per state) + `tests/test_ui_panel_sections.py`, `tests/test_ui_notice_rows.py`, `tests/test_ui_transfer_controls.py`,
  `tests/test_ui_reason_slots.py`; state vs presentation: `tests/test_ui_installed_truth.py`, `tests/test_runtime_state.py`,
  ModelRowTruth/InstalledTruth in `tests/test_download_architecture_recovery.py`, `tests/test_health_probe_honesty.py`.

### Changes made this session

1. `engine/daemon.py` `_download`: INSTALLED finish now uses `self._records.get(job_id) or record`
   (was the `begin()` snapshot, which rewrote `completed_bytes` and file offsets).
2. `engine/daemon.py` `_resume_transfers`: DISCARDED intent branch moved before the PAUSED gate, so
   a paused-then-discarded transfer is closed and its payload store removed.
3. `sculptr/transfers.py`: `TransferStateJournal.update()` merges the newest durable offsets/flags
   for state-only writes (`_advance_from_durable`); `_pause_active` (daemon) reloads the durable
   record and re-applies the skip set.
4. `tests/`: +3 acceptance cases -- journal state write cannot rewind committed bytes; a
   checkpoint may still lower an offset (clean restart); a refused flush/fsync raises
   `CheckpointError` and claims no unflushed byte, keeps the payload, promotes nothing.
5. `graphify update .` run (graphify-out/ was missing; `python -m graphify query` had errored).

### Test results (actual counts)

- Baseline 19:29: `compileall -q sculptr tests` exit 0; suite Ran 55 tests, 2 failed, 0 skipped.
- 19:36 after fixes 1-2: Ran 55, 1 failed, 0 skipped.
- **Final 19:51: Ran 58 tests, 0 failed, 0 skipped.** Module re-runs for flakiness:
  `test_engine_recovery` 6/6 x3, unit modules 40/40 x2.
- Not verifiable here (documented, not claimed): live Blender/Windows process behaviour, real
  multi-GB CDN Range/416/Retry-After responses, real sleep-inhibition effect. Covered instead by
  deterministic local fixtures in `tests/support.py` (no network, no bpy).

### Outstanding / optional

- Leftovers from earlier sessions in the repo root, untracked and deliberately untouched:
  `diag.txt`, `eng-run.txt`, `hub-run.txt`, `proc-run.txt`, `test-run.txt`, `tr-run.txt`,
  `scratch_diag.py`, `scratch_lock.py`, `unsloth-tmp/`. Nothing in the brief asks to remove them;
  a later cleanup commit may.
- Working hypotheses: all three failures seen this session were production defects, not test bugs;
  no assertion was weakened. Do not chase the shutdown race by reordering worker joins or killing
  workers -- see `.handoff/memory.md` 2026-11-17 dead-end entry.

### Next actionable step

Objective 4 increment 1 (T-045) is DONE (session 2026-11-20-k3f7; backend module + 11-case guard
committed; see the Status bullet and `log/2026-11-20-k3f7.md` for what was landed and what is
still unproven). The unified Runner install box stayed ONE box: no UI file was touched, no new
model family, no new abstraction layer -- two pure helpers plus the module the launcher already
names.

Next, one bounded turn: objective 4 increment 2 -- provision the adapter's import path. Add
pinned `hunyuan3d-2` source-archive artifacts to both hunyuan profile platforms (depends_on the
CPython build, target `adapters/hunyuan3d-2`), then record ONE decision before coding it: unpack
the adapter into `<env>/site-packages` (importable for free, uv-managed) versus keeping the
`adapters/<name>` target and having the backend resolve it with an identity check (the route the
hi3dgen artifact implies but never completes). Re-run the runtime suite + the new guards
afterwards. Then objective 5 (real CUDA inference + mesh export) with its blockers known
exactly: pinned uv 0.13.9 / CPython 3.10.21 / cu124 wheels need a network-allowed machine (this
sandbox blocks DNS, os error 11003), and the backend's upstream API pin must be rechecked there
against the unpacked adapter BEFORE believing it can generate. Objective 6 (hi3d backend,
Hi3DGen bridge) stays last.

### Handoff summary 2026-11-23 e7k2 (targeted regression repair, Phase 1 STOP point)

Phase 1 is complete and the suite is green: `Ran 371 tests in 36.263s OK` (baseline 353 + 18 new guards; nothing
removed, weakened or skipped). See `log/2026-11-23-e7k2.md` and the T-060 block in `todos.md` for the per-defect record.

Landed: Blender RNA-enum icon validation (`tests/test_ui_icons_blender_enum.py`) + presentation guard in `ui.py`
(`_row_label`/`_row_operator`/`_PRESENTATION_GAPS`); one busy-gate authority in `bridge.py` (`_blocking_work`,
`blocking_work`, `snapshot()["blocking_work"]`, superseded + reconciled state); `folder_hint`/`blocking_label`/
`BLANK_SLOT` in `ui_helpers.py`; storage sampler fix in `engine/system.py` (bare-name NameError was the root cause of
BOTH the unmeasured store and all-N/A telemetry) with `status`/`reason`/`measured_seconds` + adaptive cache +
`invalidate_storage()`; `engine/daemon.py` broad sampler catch + `resources_stale` + invalidate hooks; `operators.py`
names the actual blocker.

Evidence to carry: live gate proof (`blocking_work() == []`, `has_busy_work() == False`, one resumable record and it is
superseded) and live walk cost 18.02 s -> 144 s interval. Real GUI drawing is not automatable, so visual layout stays
MANUALLY UNVERIFIED; the icon crash class is closed by validation instead.

Next actionable step (Phase 2, three defects, in this order): (1) shutdown freeze -- instrument unregister/shutdown
durations, bounded responsive teardown, dedicated Stop Engine action that exposes status BEFORE teardown, then assert
no orphaned workers, no corrupted journals, no orphaned installer lock (evidence: `shutdown_grace_exceeded reason=bridge_stop
grace=10.000` at 15:29:31.345 and dead lock `lock_pid: 3428`); (2) remove the duplicated engine-status row --
`operators.py:162 set_engine_notice(f"Engine running (pid ...)")` duplicates `ui._draw_engine_status`; (3) bounded error
presentation in `_draw_job_card` (raw unbounded `detail`) + review blank/placeholder-icon rows. Then Phase 3 background
removal (choose a model only after verifying library AND weights licenses; exclude BRIA RMBG-2.0), then Phase 4 full
validation. Do not run the manual cleanup tier, do not delete or redownload installed weights, do not touch the original
input images, do not commit or push without authorization.

### Handoff summary 2026-11-26 t065b (deployment sync + image thumbnails, two focused tasks only)

Deployment is hash-identical: the installed extension mirrors the repo at 28/28 SHA-256-equal files (probe in
`unsloth-tmp\probe_installed_sync.py`; sync via `unsloth-tmp\sync_installed_full.py`), with `stages.py` and
`workflow.py` now present, Blender closed before syncing, and weights / environments / journals / outputs untouched.

Thumbnails: Blender 5.2 DOES have the preview cache (the old "no `bpy.utils.previews`" reading was a headless
artifact - `icon_id` is 0 there, 1102/1103 windowed). `sculptr/ui.py` now feeds each input-tile row Blender's own
preview through `label(icon_value=...)`, with a lazily opened pool, keys that carry slot + path (so one file is one
load and one id), eviction on a re-pick (`del collection[key]`) and `previews.remove(collection)` at unregister
through `release_preview_cache()`, called from `__init__.unregister()`. Labels still name every view because upstream
5.2 reports (blender#159758, #159759, #159398) say a loaded `icon_value` can render as nothing, and no panel of a
freshly registered tab enters the draw pass of an idle windowed run, so pixel visibility is a human check.

Suite green: `Ran 533 tests in 50.957s OK` (528 + the 5 new preview-cache cases); real-Blender probes clean
(preview cache 0 failures with the pool holding exactly one live key; class register 37 classes / 9 panels / 0
failures); `graphify update .` -> 2797 nodes / 7301 edges / 109 communities.

Still human-only and unresolved: the Generate -> Cancel -> GLB -> cleanup walkthrough in Blender 5.2, and whether the
source thumbnails actually appear on screen. No downloads, no destructive cleanup, no model deletion, no commit/push.

## P5 complete — External artifact locations and reversible model sharing

State: P5 implemented, suite green at 688 tests (`python -m unittest discover -s tests`), graph 3513
nodes / 8999 edges / 123 communities, deploy tree in sync (`repo=30 copied=0 mismatch=0 extra=0`, 30
installed .py files byte-compiled, 0 blender processes). No commit/push.

What now holds true:
- An artifact can answer from a place the user registered outside the store. The registry is
  `sculptr/locations.py` (document `<models_root>/.sculptr/artifact_locations.json`), keyed by the
  existing manifest pin identity — no second dependency registry.
- Registration verifies before recording (digest + length + companion directory + name; junctions
  reported as stale with the canonical path). A wrong revision is refused with a message naming both
  digests and never becomes installed.
- Readiness is still one authority: `artifact_truth(models_root, model_id, locations=)` answers the
  selected place first, with `source: external`, `place`, and stale states `changed_external` /
  `absent_external` plus stage `external_location_stale` that names the component and the offers.
- Inference uses that answer: the daemon's request carries `model_directory` = the selected root and
  `artifact_paths` = the registered places; the backend loader asserts the directories it resolved
  against those places (`artifact_mismatch`); the segmenter request carries its selected checkpoint
  directory; transfers stop failing on externally selected pins; storage never walks or removes a
  registered external place.
- Switching is transactional: the working place stays until the replacement verifies; a failure keeps
  the old selection and says why; jobs already resolved keep the request they were written with.
- Sharing: one registered place serves several consumers; removing one model's reference leaves the
  others installed; unregister never deletes or repairs the external file; managed-copy removal is
  confirmed and refuses while another consumer needs the shared bytes.
- Models tab: `Checkpoint source — <path> (state)` row + only-sensible action buttons (Locate External,
  Relocate, Use Managed Copy, Verify, Unregister, Remove Managed) with disabled buttons carrying their
  reason; the facts come from the snapshot, so nothing verifies or hashes in the drawing path.

Owed after P5 (unchanged): P3 automatic input inspection; P7 mutually-exclusive geometry selection and
disabled-control explanations; P8 image layout/input-mode clarity; Models-card LAYOUT regrouping by
stage; human GUI checks (Results rows, Retry Import isolation sentence, settings round-trip, per-job
stage rows incl. Unknown legacy row, Generate geometry-rule refusal, Tasks head-line recycle wording,
plus the new Models-tab source row and location buttons). P6 gate review is the user's; P7 starts only
after it.
