# Project Memory

<!-- Session-borne knowledge only; stable conventions belong in
     CLAUDE.md/AGENTS.md. One dated bullet per entry. Decisions need a WHY.
     Graduated entries get suffix "(graduated → <file>, <date>)". -->

## Decisions

- 2026-12-06 Mesh size is a VERTEX target (`vertex_target`: 0 = as sampled, else decimate toward
  N), never a face budget. WHY: the pinned Hunyuan pipelines sample marching cubes at a fixed
  octree resolution and export through `export_to_trimesh` with no face reduction applied (read in
  the pinned adapter sources on disk), so the old `faces` control was a recorded budget the engine
  never consumed, and a face count is not a vertex count -- no fixed 2:1 ratio exists. Decimation
  uses pymeshlab quadric edge collapse, already a pinned hy3dshape dependency inside the runner
  environment (no new backend); +-10% tolerance where exact topology is impossible; a decimation
  failure keeps the sampled mesh and reports that instead of exporting a wrong size silently; the
  export sentence always reports the ACTUAL vertex and face counts. `faces` stays as the legacy
  recorded budget (property/protocol/record unchanged).
- 2026-12-06 Blender 5.2 operator exits return only RUNNING_MODAL / CANCELLED / FINISHED /
  PASS_THROUGH; `SCULPTR_OT_location_action.execute` used to return an invalid identifier at two
  exits (GUI: `incompatible return value`). WHY: invalid identifiers raise AFTER the operator's
  side effects ran, so an error path could look like a half-failed action to the user even though
  the state change landed. Pinned by AST scan + behaviour tests + a real-Blender probe check.
- 2026-11-15 Engine keeps running while Blender's main thread stalls, by checking
  the recorded client PID for liveness instead of trusting heartbeat freshness alone.
  WHY: Blender `bpy.app.timers` only fire when the main thread is free, so a long
  mesh/import/undo operation makes `client-heartbeat.json` stale and the daemon used
  to self-terminate mid-download. PID check is stdlib ctypes, no new dependency
  (Constitution Article X).
- 2026-11-15 Logs and terminal job state move to `models_root/.sculptr/logs` and
  `.sculptr/jobs`, not the per-session directory. WHY: `BridgeClient.stop()` rmtree's
  the session dir, which destroyed the only `engine.log` and every job state — the
  "no useful diagnostic information" symptom.
- 2026-11-15 Interrupted downloads are recorded as `status="failed"` +
  `error_code="engine_interrupted"` rather than a new status. WHY: `ui_helpers`
  already renders `failed` with a Retry button, so no UI redesign is needed.
- 2026-11-15 Tests use stdlib `unittest` under `tests/` at repo root, importing the
  package through an explicit `importlib` alias because the package directory is
  `SculptR` while code refers to `sculptr` (works on case-insensitive Windows only).
- 2026-11-18 One card owns one transfer's controls: Resume, Pause, Discard live on the
  model card in the Models section; the `Downloads (n)` rows under the Folder tab only
  report (status, progress bar, reason, `Saved x of y`, `Attempt n`). WHY: the same
  action offered from two cards means two controls that can disagree about one transfer,
  and the reader has to find which card matches what they are looking at; the
  report-only half keeps the fields the model card does not carry (attempt count, the
  transfer-side reason). `tests/test_ui_transfer_controls.py` pins the single owner.
- 2026-11-18 A card's notice row is reserved and drawn above the progress bar, always,
  with a whitespace label (`NOTICE_SLOT = " "`) when there is no message. WHY: a row that
  exists only when a message exists slides the bar and the buttons one line on every
  redraw, which reads as flicker; an empty label claims no height, so the placeholder has
  to be whitespace rather than `""`. Position follows reading: the reason explains the
  status, so it sits under the status line, not under the bar.
  `tests/test_ui_reason_slots.py` pins the shape in both card drawers.

- 2026-11-20 The geometry implementation is chosen by the CATALOG IDENTITY carried in the
  generate command (`model_id`), never by which pin pair happens to be installed. WHY: the two
  Hunyuan generations resolve their weight files differently (safetensors against ckpt) and
  import different packages, so inferring from disk silently runs one generation's loader against
  the other's weights, and a DiT against a mismatched VAE corrupts the mesh silently -- nothing
  downstream would notice. `catalog.geometry_model_id(multiview)` is the one rule (extra views
  -> `hunyuan_mv` / 2.0 pair, otherwise `hunyuan` / 2.1 pair); the backend refuses an unknown or
  missing identity by name.
- 2026-11-20 Pinned adapter code is INSTALLED into the environment's own `site-packages`, never
  pushed onto a search path. WHY: `inference_runner.py` forbids foreign `site-packages` in the
  search order and forbids `PYTHONPATH`/`sys.path` inserts, and the isolation health check
  refuses a search path that reaches any tree outside the environment -- an unpacked archive is
  a payload, not importable Python. `runtime_setup._install_adapters` copies the `ADAPTERS[code]
  ["install"]` pairs there, after checking `["members"]` (what upstream's own `__init__.py`
  relative-imports at that revision).
- 2026-11-20 2.1's geometry package is the INNER `hy3dshape/hy3dshape` directory; the outer
  repository directory has no `__init__.py` at revision `82920d6`, so it is a namespace
  directory, not an importable package. WHY it matters: installing the inner tree under the
  plain name `hy3dshape` is what makes `import hy3dshape.pipelines` resolve without upstream's
  own `sys.path.insert` dance; installing the outer one would put a non-package on the path.
- 2026-11-20 ONE environment carries BOTH geometry code trees
  (`PROFILES["hunyuan"]["adapters"] = ("hunyuan3d-2.1", "hunyuan3d-2")`). WHY not two stacks:
  one venv cannot hold two builds of one distribution, but two code trees are not builds -- the
  conflict rule that forces separate environments is about pinned package builds (torch ABI,
  spconv/xformers wheels), and nothing here pins two builds. `hi3dgen` carries the plural key
  too and has no verified import contract, so its archive stays unpack-only.
- 2026-11-20 `transformers==4.48.0` is pinned for the hunyuan stack against the PINNED
  revisions, not main: 2.0's `setup.py` at `f8db6309` declares the floor `>=4.48.0`, 2.1's
  root `requirements.txt` at `82920d6` ships the tested `==4.46.0`, 2.0's `requirements.txt`
  declares no version at all. WHY the floor: a floor is a requirement one revision states, an
  exact pin is only what upstream was released against, and one environment cannot carry two
  builds -- so the only satisfiable reading keeps the floor. Whether 2.1 runs clean at 4.48 is
  proven by the health probe (T-047g), NOT assumed. The re-pin does not rename the environment:
  `environment_name` derives from CPython/CUDA/torch only.
- 2026-11-20 Neither pinned revision declares Pillow, yet both `pipelines.py` files do
  `from PIL import Image`; 2.0's root `requirements.txt` has no Pillow line. WHY it stays
  pinned: the verified eager import graph, not that file. Neither repo has a
  `requirements_gpu.txt`.

- 2026-11-21 Health checks that ask a FIXED module question per profile lie about two
  things at once: they demand a dependency the profile never pinned (hi3d's `hub`), and
  they never verify the pins the profile DID declare. Fixed by generating the probe from
  `PROFILES[profile]["pypi_pins"]`/`optional_pypi_pins` (`_dependency_probe_code`), with
  `_dependency_shortfall` naming both versions on a drift and the pin alone on an absence.
  WHY: a check whose question comes from somewhere other than the declaration cannot fail
  usefully -- no repair answers "install huggingface_hub" for a stack that pins none, and
  "ready" would otherwise claim ten wheels landed without one of them being looked at.
  PyYAML imports as `yaml`, opencv-python as `cv2`, so the pin name is the only safe key:
  the probe asks `importlib.metadata` about the distribution NAME, never a guessed module.
- 2026-11-21 `BACKEND_MODULES` used to map `repaint_texture` onto the geometry module and
  `enhance_detail` onto a module that does not exist. Both were false advertisements: the
  worker resolved the action, built an environment, and only then hit an import mystery or
  a mesh writer. Now `BACKEND_MODULES` holds only `generate`, `BackendCapabilityUnsupported`
  refuses before any environment work, and the geometry backend declares
  `CAPABILITIES = frozenset({"generate"})`. WHY: an action that resolves to a module is
  indistinguishable, in the log and in the card, from an action that was ever supported;
  the refusal names the actions this build implements. NOTE: `engine/protocol.py` and the
  UI (operators.py:724/725 "Repaint Texture"/"Enhance Detail", ui.py enhance panel) still
  OFFER those buttons -- only the worker refuses. Stopping the UI from advertising them is
  feature work and was left deliberately undone.
- 2026-11-21 `RunnerInstaller.health()` used to hand the recheck only `{"python": ...}`,
  while `_health` read `environments[profile]["directory"]` for the isolation check: a
  KeyError inside the daemon at startup, not an honest failure. Both sides now carry the
  directory with `.get(...) or ""` and the isolation report says
  `the record names an interpreter but no environment directory`. WHY it mattered here:
  the runner was never healthy so the path had never run live; a persisted healthy record
  with a half-written environment would have crashed the engine instead of showing Repair.
- 2026-11-21 Staged-byte reuse keyed on SIZE ALONE (`hub.download`, `stage_reuse`) can credit
  an interrupted transfer's bytes to a later transfer whose manifest moved: same
  `local_path`, same pinned size, different artifact. Fixed with `_digest_matches`
  (the rule `_final_matches` already used) and `staged_identity_unproven` logged as a
  warning before the payload is transferred again. WHY: with no digest pinned (a git
  source archive publishes none) a complete staged copy of the announced length proves
  NOTHING about which revision it is, and crediting it turns an un-fetched wheel into
  `installed`. Nothing is deleted by the refusal -- existing download data stays.
- 2026-11-21 A detached engine child HAS network even though this sandbox blocks DNS
  (`os error 11003`) for in-sandbox probes: the 2026-11-21 engine restart downloaded 2.60 GB
  of real bytes. Evidence for HEAD-ing the archive routes came from a python probe that
  writes its report to a file (nothing captured through a shell pipe, per the sandbox's
  EPERM boundary on piped stdio).

- 2026-11-21 A git archive route's OWN publication is empty, so its identity is OUR measurement:
  the three pinned codeload routes publish no `Content-Length` and no digest, so `runtime_manifest.py`
  now pins the length and sha256 measured by streaming them on 2026-11-21 (Hi3DGen twice, agreeing:
  41 828 375 / 154 420 177 / 80 170 129 bytes) while `verified` stays `False` and the notes say the
  values are our observation. WHY it is the right trade: a digest is the strongest identity available
  and without a length the transfer cannot be resumed, measured or shown as a percentage at all -- the
  old behaviour was a refusal (`artifact_without_length`) that left the hunyuan profile unavailable;
  a measured pin turns that into an enforced check whose mismatch means the ROUTE changed (re-measure
  the pin, deliberately) rather than a silent acceptance of an unknown blob. The etag is NOT a content
  digest (measured: etag != body sha256 on all three routes), so it is never used as identity.
- 2026-11-21 Extraction is destructive and one-sided, so a container must be READ before it is
  extracted: `_assert_archive_readable` (pinned length vs payload size + reading the compressed stream
  to its end) runs in `_unpack` before any byte is written, and `_extract_zip` adds `testzip()`. A
  truncated gzip expands its whole first half and only fails at the last member, which had left a
  partial tree that reads as an installed adapter plus an `EOFError` that reached the daemon as an
  unexpected crash (`job_crashed`, `error_code="engine_error"`). WHY the credit is dropped, not kept:
  an artifact credited `installed` is never fetched again, so keeping the credit would let every resume
  re-extract the same truncated payload forever; the payload FILE is kept because refusing must not
  destroy bytes the user can still recover. The durable record carries `phase`/`error_code`
  = `artifact_corrupt` and the reason, so a re-run says what was found.
- 2026-11-21 `verified` means "checked against a pinned digest", never "the transfer finished":
  `mark_file(..., verified=bool(remote.sha256))`. WHY: the journal word is read back as evidence of
  integrity by the health path and by a human, and an archive route that publishes no digest can only
  be complete, not verified.
- 2026-11-21 A codeload tarball wraps the whole repository in ONE directory named `<repo>-<revision>/`
  (measured: `Hi3DGen-2b12d057...`, `Hunyuan3D-2.1-82920d64...`, `Hunyuan3D-2-f8db6309...`), a level the
  pinned `ADAPTERS` member contract does not and cannot name, since the name carries the revision.
  `_member_base` resolves the members at whichever level holds them all (unpacked root first, then that
  one directory), so both the hermetic trees and the real ones install. WHY measured before fixed: the
  real archives would otherwise have refused every adapter install with `adapter_tree_incomplete`,
  which the earlier hermetic tests could not see -- they build trees without the wrapper.
- 2026-11-21 Fixing the manifest moves the runner transfer identity AGAIN (`artifact_identity` feeds
  the digest): the live store now has `t-bbcf089e...` (retrying/stalled), `t-21256f87...` (active) and
  `t-cd8d884f0db763d54b2187018255b390` (no record yet) -- three identities for the same artifact SETS,
  each owning its own ~2.60 GB. WHY no reuse was added: reusing a payload across a moved manifest is
  exactly what `hub.download` now refuses without a digest, and the live archive payload that IS at that
  path is truncated (20 802 027 bytes against a 41 828 375 pin), so the honest move is to pay the extra
  transfer and keep every record's bytes; a rule that promoted an already-final payload whose digest
  matches is defensible but is new work, recorded as an open question.
- 2026-11-21 NOTHING live is installed, verified or healthy: read back 07:20 -- `envs` absent,
  `runner/state.json` absent, `adapters/hi3dgen.unpacked` empty with no completion marker, both Hunyuan
  archive payloads absent, and both stale runner records credit `adapters/hi3dgen` installed/verified at
  20 802 027 bytes, which no longer matches any pin. The stale credit is unreachable because provisioning
  derives its transfer id from the CURRENT manifest. WHY this is recorded as a fact and not as progress:
  the live provisioning run with the corrected manifest was NOT performed this session, so no import,
  model load, health pass or inference claim may be made about this machine.
- 2026-11-21 An environment's importable code lives where its OWN layout says, not at
  `<env>/site-packages`. Measured live: the copied geometry code went to `<env>\site-packages` while the uv
  venv resolves imports from `<env>\Lib\site-packages` (the earlier wheels landed there), so both adapter
  import checks refused a stack whose code had in fact been copied. `_site_of` resolves `Lib/site-packages`
  (Windows) or `lib/pythonX.Y/site-packages` (globbed, never guessed) and refuses an environment that names
  none; the hermetic trees were built at the plain name too, so they now build the platform layout. WHY the
  import check stays the proof: layout knowledge alone cannot show the search order the launcher builds.
- 2026-11-21 A health probe must ask a question the pinned build can answer, or it reports about the
  REQUEST. Measured: `importlib.metadata` exports `PackageNotFoundError`, and the probe's except clause
  spelled `PackageNotFound`, so an honest optional miss became a crash inside the stdlib
  (`PackageNotFoundError: No package metadata was found for nvidia-ml-py` then `AttributeError … has no
  attribute 'PackageNotFound'`); the xformers probe imported `xformers.ops` but read the `xformers` name
  (NameError), then asked for float32 CPU attention with a head width of 4 and xformers answered
  `NotImplementedError: No operator found … device=cpu (supported: {cuda})`. The probe now runs attention on
  CUDA in half precision with a head width of 64 and answers `xformers 0.0.27.post2; torch 2.4.0+cu124`.
  WHY this is separate from the pins: a refusal of the request told us nothing about the stack.
- 2026-11-21 The child environment must carry the OS's own location variables -- system libraries AND the
  user's home (`SystemRoot`/`WINDIR`, `USERPROFILE`/`HOME`) -- under the OS's spelling. Both needs measured:
  without the libraries the pinned CPython dies at `_Py_HashRandomization_Init: failed to get random
  numbers` before its first byte (uv then calls the interpreter it installed uninspectable), and without the
  home `ccimport`, inside the spconv chain, raises `RuntimeError: Could not determine home directory` at
  `Path.home()`. WHY the isolation intent survives: PATH, PYTHONPATH, VIRTUAL_ENV and PYTHONHOME stay out,
  so a child still cannot resolve a torch build that is not the pinned one; a location name is not a
  package path.
- 2026-11-21 POINTER, corrects the entry below it: the spconv refusal was the HEALTH PROBE lying, not a
   wheel gap. `spconv_cu124-2.3.7` RECORD owns `spconv/core_cc.cp310-win_amd64.pyd`; `import spconv.pytorch
   as spconv` answers SparseConvTensor/SubMConv3d/SparseConv3d/SparseInverseConv3d and 2.3.7 names the
   feature buffer `features`. Nothing was re-pinned for spconv; scikit-image==0.25.2 and nvidia-ml-py==13.615.71
   were pinned only after measuring compatibility, and a PyPI pin moves no identity (journal_entries carries
   artifact fields only), so no re-fetch of 5+ GB was implied by that change either.

- 2026-11-21 TWO manifest blockers stand between this machine and a healthy runner, each stated with its
  evidence and NOT taken silently: hunyuan -- the pinned code itself needs scikit-image
  (`from skimage import measure` at `…/hy3dshape/hy3dshape/models/autoencoders/surface_extractors.py:19` and
  `…/hy3dgen/shapegen/models/autoencoders/surface_extractors.py:19`), so both adapter import checks answer
  `No module named 'skimage'`; hi3d -- the installed `spconv_cu124 2.3.7` wheel exposes only `ConvAlgo`
  and `spconv.core.TensorOp`, has no compiled `spconv._core`, and the pinned Hi3DGen code needs
  `SparseConvTensor`/`SubMConv3d`/`SparseInverseConv3d`/`import spconv.pytorch`. Pinning scikit-image, or
  re-pinning spconv to a build that carries its core, moves `artifact_identity` and so the runner transfer
  identity, i.e. re-fetches ~5.26 GB, which is why the decision is the user's. Also stale: the optional pin
  `nvidia-ml-py==12.560.0` is not offered by the index (uv: `No solution found … there is no version of
  nvidia-ml-py==12.560.0`; PyPI offers 12.570.86, 12.575.51, 13.580.x …, current 13.615.71).
- 2026-11-21 NO inference has been run: provisioning reached the health phase and both profiles refused, so
  `runner/state.json` keeps `all_profiles_healthy=false` and no weight was loaded. WHAT IS REAL (children on
  this machine): uv built both venvs, the wheels installed, python 3.10.21, torch 2.5.1+cu124 / 2.4.0+cu124,
  CUDA 12.4 on `NVIDIA GeForce RTX 3080 Laptop GPU` with a real kernel sum, isolation, 10/3 pinned
  distributions present, xformers attention on CUDA. WHAT IS SIMULATED: the 272-test suite (canned transports,
  scratch roots) -- it proves the rules, never this machine's stack.

- 2026-11-21 The pinned CPython 3.10.21 could not start under the child-environment allowlist. Measured
  with uv and the engine's own `_child_environment()`: the interpreter died before writing one byte --
  `Fatal Python error: _Py_HashRandomization_Init: failed to get random numbers to initialize Python` --
  and uv reported the interpreter this pass had just installed as uninspectable, so provisioning stopped
  at the environment build (`runtime_environment_failed`). Fix (`9d9adc5`): the policy now carries the
  two variables Windows uses to name where its system libraries live (`SystemRoot`, `Windir`), copied
  under whatever spelling the OS itself uses. WHY those two and no others: the interpreter's startup
  entropy comes from a provider DLL resolved through them, and an empty environment fails the same way,
  so the absence -- not any PYTHON* value -- was the cause; PATH, PYTHONPATH, VIRTUAL_ENV and PYTHONHOME
  stay out because an inherited one of those would let a child resolve a torch build that is not the
  pinned one, which is the failure the brief forbids.
- 2026-11-21 `daemon._runtime` read `provision()`'s return as if its values were profile verdicts, so
  live provisioning crashed at 09:34:40 with `AttributeError: 'tuple' object has no attribute 'get'`
  (the value under `profiles` is a tuple). `provision` answers with a summary of the RUN --
  `profiles`, `environments`, `health`, `artifacts`, `credited_bytes`, `total_bytes` -- and the per-profile
  verdicts sit under `health`. Fix (`fe4857e`): the provisioning branch now reads `result["health"]`,
  the same shape the `runtime_health` branch beside it already read from `installer.health()`. WHY the
  hermetic suite never saw it: no test drives daemon dispatch through `runtime_install` with a provision
  summary, so this shape contract is guarded only by the live run; adding that harness is left as a
  coverage note, not a silent patch.
- 2026-11-21 Promotion is pin-checked before it is credited (`c59b8e5`): `_promote` compares whatever
  already sits at the final path against the pinned length and digest, and only a copy that matches is
  accepted; a payload left by an older manifest identity is replaced by the pin-proven copy and the
  retirement is logged (`stale_payload_replaced`, with both byte counts). WHY a trade is stated here: one
  path can hold one file, so honoring "never reuse unverified bytes" means the stale copy at that path
  must be overwritten, and the log is what keeps that decision recoverable; the old records and their
  payloads were never deleted and their credit was never read.
- 2026-11-21 The runner channel never fed the documented restart-from-byte-zero rule (`685314b`):
  provisioning hardcoded `resume_supported=True`, so `hub.download`'s `clean_restart` and the
  `ResumeUnsupported` refusal could not fire, and every sweep re-stalled the same file
  (`resume_stalled`, backoff 30/60/120/240/480/900 s). The fix records `resume_supported=False` on the
  record provisioning owns and reads it back next pass. WHY only that: the rule already exists in
  `hub.download` and in the `ResumeUnsupported` docstring; the daemon's `_record_pause` marks a job
  record that runner jobs do not have, so it was left untouched. Findings NOT patched, reported instead:
  the bridge's `resume_transfer` submits `download_model` with `model_id="runner"`, which the catalog
  refuses with `Unknown model: runner`; the sweep's loop guard declines a user-requested resume when
  no byte moved and re-arms the 900 s backoff; `stage_reuse` credits without advancing `completed_bytes`,
  so the progress percentage under-reports.
- 2026-11-21 GOTCHA, and it burned a whole repro: pass the interpreter path to uv as ONE argv element
  with its own quotes (`"C:\...\Blender Foundation\...\python.exe"`). PowerShell word-split an unquoted
  path at the space inside `Blender Foundation` and uv answered `error: unexpected argument
  'Foundation\Blender\5.2\...' found` -- a malformed repro, not a uv failure, and reading it as the real
  cause cost a cycle. Also measured: codeload answers `Content-Length: null`, chunked, and answers a
  plain 200 to a Range request, which is what makes the byte-range resume refusal real.
- 2026-11-21 REAL health evidence, live, for the record: the built hunyuan environment
  (`envs/stack-cpython-3.10-cu124-torch-2.5.1`) answers the engine's own torch probe child with
  `python 3.10.21`, `torch 2.5.1+cu124`, `cuda_available true`, CUDA `12.4`, device
  `NVIDIA GeForce RTX 3080 Laptop GPU`, and a real CUDA kernel sum `16773120.0`. That is a child-process
  observation on this machine, not a mocked result; nothing about model inference has been claimed yet.

## Gotchas

- 2026-11-21 `journal_entries(platform, profiles)` emits a REDUCED entry shape
  (`artifact_id, kind, license, local_path, profiles, revision, sha256, size, url`): `verified`, `note`,
  `verified_on`, `target`, `depends_on`, `source` and `optional` never reach the installer. So the notes
  added to the archive pins in `runtime_manifest.py` are documentation for the reader of the manifest, not
  something provisioning can log or enforce; reading `entry["verified"]` off a journal entry raises
  `KeyError`. Use `entry.get(...)` for any key the builder may have dropped.
- 2026-11-21 A live `state` journal can credit an artifact `installed: true, verified: true` whose bytes
  on disk do NOT match the current pin (`adapters/hi3dgen`: credited at 20 802 027 against a 41 828 375
  pin, under both `t-bbcf089e...` and `t-21256f87...`). Do not read that as "installed": compare
  `bytes_on_disk` with the pin. The record stays reachable through `states.load(id)` for any id, but
  provisioning only uses the id it derives from the CURRENT manifest, so a stale record is inert -- and
  deleting it is a decision, not a side effect.
- 2026-11-21 `tarfile` exception NAMES differ across interpreters: 3.13 has no `BadFormatTarFileError`
  (its family is `TarError`, `HeaderError`, `InvalidHeaderError`, `TruncatedHeaderError`, ...), and a
  truncated gzip raises a bare `EOFError` from `gzip.read`. Catch `(OSError, EOFError, tarfile.TarError)`
  -- `BadGzipFile` is an `OSError`, and the interpreter that RUNS the daemon is not the pinned 3.10 child.
- 2026-11-21 The real archive trees of 2026-11-21 root at `<repo>-<revision>/`, one directory above the
  level the `ADAPTERS` member contract states -- that is why `_member_base` exists; a hermetic test that
  builds members at the unpacked root covers only the other shape.

- 2026-11-20 The catalog pins weight files by EXTENSION PER GENERATION:
  `hunyuan3d-dit-v2-1/model.fp16.ckpt` (sha256 `6b519fc7...`) and
  `hunyuan3d-vae-v2-1/model.fp16.ckpt` (`5cbe97f2...`) for 2.1,
  `hunyuan3d-dit-v2-mv/model.fp16.safetensors` (`d36f5881...`) and
  `hunyuan3d-vae-v2-0/model.fp16.safetensors` (`abbad221...`) for 2.0. A gate that assumes one
  extension per generation (the old `CKPT_EXTENSION`) refuses a COMPLETE checkpoint -- the
  2.1 route was dead before the identity table landed. `smart_load_model` on both revisions
  builds the name as `model<variant>.<extension>` with `extension` from `use_safetensors`, so
  the loader flag and the file name are one decision.
- 2026-11-20 Changing the manifest changes the runner's TRANSFER IDENTITY: new durable job, the
  old interrupted job's bytes stay on disk but its records belong to the old identity, and
  provisioning re-credits from zero -- reuse is per state record (`runtime_setup.py:535` reads
  `installed`/`verified` for that transfer id) plus an exact-size `.staged` file
  (`hub.py:485 stage_reuse`); `_final_matches` reuse exists only on the model channel
  (`hub.py:1143`), not in provisioning. Expect an orphaned old runner transfer beside a new one
  in a live root; nothing gets deleted, wheels may be fetched twice.
- 2026-11-20 A GitHub source archive publishes NO digest and NO byte length, so a pinned
  `kind="source_archive"` artifact carries `sha256=None, size=None, verified=False` and its
  length must come from `announce_size` on the release CDN (both
  `release-assets.githubusercontent.com` and `objects.githubusercontent.com` are already in
  `_TRUSTED_RELEASE_CDNS`). If the announcement fails, provisioning refuses with
  `artifact_without_length` and the profile stays unavailable -- never paper a missing length
  with a guessed one.

- 2026-11-17 Blender swallows an extension import failure into one reported line
  (`name 'Any' is not defined`), so a whole extension dies silently. The trigger class:
  parameter annotations are evaluated when the module body runs, and `sculptr/ui.py` had
  `def _age_label(epoch: Any)` without importing `Any`. WHY it bit twice: the repo copy and
  the copy Blender loads (`%APPDATA%\Blender Foundation\Blender\<ver>\extensions\user_default\sculptr`)
  are separate trees; fixing one does not fix the other. `tests/test_extension_imports.py`
  guards this class of bug Blender-free.
- 2026-11-15 `protocol.atomic_write_json()` fsyncs every call. It is used for the
  engine heartbeat every 0.1 s and for job state on every 1 MiB chunk — that is
  ~10 and ~500 fsyncs per file-download respectively.
- 2026-11-15 `hub.download()` decides append from HTTP status 206 alone; it never
  validates `Content-Range`, and `BridgeClient._remove_session()` deletes logs.

## Dead ends

## Pointers

- 2026-11-15 Spec for this task: `SculptR_Download_Reliability.md` (repo root, untracked).
- 2026-11-15 Binding law: `Constitution/CONSTITUTION.md`, `Constitution/AI_AGENT_LAW.md`.
- 2026-11-15 Engine entry: `SculptR/engine/__main__.py` → `EngineDaemon.run()`.
## 2026-11-17 (session 2026-11-17-imja)

- Decision: a state-only write to the transfer state journal must never lower a recorded file
  offset. Why: shutdown/pause writes are made from an in-memory copy of the record while a worker
  is still checkpointing, and the journal replace is atomic, so the copy can be older than disk.
  Checkpoint writes stay authoritative because they are the only writer that knows a payload was
  legitimately restarted from zero. Regression coverage: tests/test_transfers.py
  `test_a_state_write_never_rewinds_bytes_another_writer_committed`.
- Dead end (do not retry): fixing the shutdown race by reordering worker joins, shortening the
  shutdown grace, or killing workers. The bytes were already fsynced; the journal write is what
  was wrong.
- Gotcha: `_download` must finish from `self._records[job_id]`, never from the `begin()` snapshot,
  or an installed transfer reports the resumed prefix as its size.
- Gotcha: in `_resume_transfers` the DISCARDED intent branch must be evaluated before the
  PAUSED-state gate, otherwise a paused-then-discarded transfer is never closed and its payload
  bytes are never removed.
- Environment limit: no Blender, no real CDN here. Fake CDN fixtures (`tests/support.py`) stand in
  for 206/200/416/Retry-After/abort-mid-body; live Windows sleep inhibition and live Blender
  process lifetime remain unverified by design.

## 2026-11-17 (session 2026-11-17-z9kx)

- Decision: the Add-on Preferences box shows the license notice and the two license URLs as text,
  no acceptance checkbox. Why: acceptance already lives on the Models tab (`sculptr/ui.py:594-601`
  draws the same `hunyuan_license_confirmed` property), so the add-on toggle duplicated state without
  unlocking anything; every gate still reads the one property. Reuse of `catalog.py`
  `HUNYUAN_LICENSE_URL` / `HUNYUAN_V2_LICENSE_URL` avoids a second copy of the URLs (Constitution
  Article X — no new dependency).
- Gotcha: Blender `label()` text is single-line and clips at the panel width, so the 124-character
  hub statement is split into two labels; a 62-character URL fits.
- Gotcha: Blender panels have no clickable hyperlinks, so "link to the license" means the URL printed
  as label text; a browser-open from the add-on page would need a new operator and was not asked for.

## 2026-11-18 (session 2026-11-18-j2vq)

- Decision: the license acceptance switch is gone from BOTH places and no download depends on it. The
  client always asserts authorization (`bridge.py` `_license_authorized = True`, both `configure`
  defaults True, `settings_from_context` returns `True`), so the engine's `license_required` /
  `license_authorized` pair and its refusal paths (`engine/daemon.py:582` pause,
  `engine/daemon.py:1120` `LicenseAuthorizationError`, `engine/protocol.py:122` boolean check) are
  kept as inert protocol invariants. Why: stripping the fields from `transfers.py`, `daemon.py` and
  `protocol.py` breaks 11 call sites in `tests/test_transfers.py` and `tests/test_engine_recovery.py`
  plus the protocol validation — a public-contract change that the law requires asking about before
  making. Nothing in the UI can reach those paths any more.
- Decision: Resume re-authorizes unconditionally (`operators.py` calls
  `client.authorize_transfer(transfer_id, True)` when the intent says `license_required` and not
  `license_authorized`). Why: a journal written by an older build carries `license_authorized: false`
  and would otherwise re-pause at `daemon.py:582` on every Resume, so the saved bytes never move.
  This is the durable-intent hole that the user's screenshot showed (`hunyuan`, Discarded, Attempt 1).
- Gotcha: deleting a property from `AddonPreferences` means every remaining read of it raises
  `AttributeError` at draw time; the reads lived in `ui.py` (4), `properties.py` (1), `operators.py`
  (4) and the `bridge.py` `settings_from_context` getattr chain, and a missed one would surface as a
  redraw error, not an import error. Verified by repo-wide grep after the edits: zero matches for
  `hunyuan_license_confirmed`, `_model_requires_license`, `_requires_hunyuan_license`, `license_confirmed`.
- Gotcha: `get_preferences(context)` in `SCULPTR_PT_models.draw` and the `preferences` parameter of
  `_draw_transfer_rows` became dead with the gates; leaving them would keep an unused lookup on the
  draw path, so both were removed (signature `_draw_transfer_rows(layout)` and its one call site).
- Gotcha: `ui.py` needed `HUNYUAN_LICENSE_URL` / `HUNYUAN_V2_LICENSE_URL` imported for the Models-tab
  notice; `test_extension_imports.py` (stubbed bpy) proves the relative import still registers.
- Style: `FAILURE_MESSAGES` values stay one-per-logical-line; the reworded 401/403/
  `license_authorization_required` strings are parenthesized implicit concatenations to keep the lines
  inside the file's width.
- Kept: `catalog.py` `restricted=True` and `license_notice` still mark the three Hunyuan entries.
  `restricted` now feeds only the journal's `authorization` block (`bridge.py:620`
  `license_required=bool(getattr(spec, "restricted", False))`) and nothing else reads it as a gate.
- Open: the removed property can leave `hunyuan_license_confirmed` in an existing
  `preferences.prop`; Blender is expected to warn and ignore an unregistered key, untested here
  (no Blender). See T-026.

## 2026-11-18 (session 2026-11-18-w7fk)

- Decision: shutdown work runs at most once per session, and a destructor never repeats it. `BridgeClient`
  carries `_shutdown_done`; `__exit__`, `__del__` and the module-level `stop()` call `shutdown_once(reason)`;
  `configure()` clears the flag when it opens a session (that is where `_model_root` and `_session` come
  back). Why: Blender clears its modules at quit, so the last reference to the singleton `_CLIENT` goes
  away and `__del__` executes inside a finalizing interpreter; CPython 3.13 has already cleared C-extension
  module state there, so `datetime.now()` (and `open`) fault inside `python313.dll` -- `EXCEPTION_ACCESS_VIOLATION`,
  read at `0x40`, uncatchable from Python. The explicit calls (`unregister()` at quit, `stop()` from an
  operator, the `atexit` hook) do the real work first and mark the flag, so the net fires zero further
  times. See T-027 and `.handoff/log/2026-11-18-w7fk.md`.
- Dead end (do not retry): guarding `diagnostics.py:111` `datetime.now()` with try/except and a
  `sys.stdout is None` check. Tested, the crash stayed: the fault is a memory fault in the interpreter,
  not an exception, so no handler can keep it alive. The fix has to remove the WORK from the teardown
  path, not absorb its symptoms.
- Gotcha: two trees again -- the repo `sculptr/` and the copy Blender 5.2 loads under
  `%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\sculptr`. Verified by sha256 after
  the copy: both A9024AA2A42B.
- Probe fact (proven locally, not assumed): in `blender -b --python` and plain CPython, at a `__main__`
  dealloc and inside an `atexit` callback, `sys.modules` is emptied, `sys.argv`/`sys.path` are `None`,
  `sys.stdout`/`sys.stderr` are still live `TextIOWrapper`s, and C-extension module attributes are
  already cleared. `bpy` has no exit hook at all: no `*exit*` name in `dir(bpy)`, `hasattr(bpy, "atexit")`
  False, `bpy.app.timers` = `register`/`unregister` only.
- Verification this session: `blender -b --python unsloth-tmp/blender_repro.py` crashes on the unfixed
  copy (crash file written, mtime 08:32:29) and exits clean on the fixed one; suite Ran 66 tests, 0 failed;
  `graphify update .` = 965 nodes / 2584 edges / 47 communities.

## 2026-11-18 (session 2026-11-18-p9mc)

- Decision: a collapsible sidebar section IS a child panel -- a class with
  `bl_parent_id = "SCULPTR_PT_root"` and a `bl_order`. Blender 5.2 collects the registered
  subclasses of the parent panel and draws each child behind its own disclosure row (the
  "v Models" row in the screenshot), so putting the license notice in a `layout.box()` inside
  the Models child panel would only nest it and keep it inside that section. See T-028.
- Decision: distinct `bl_order` within one tab (MODELS: Folder 0, License 1, Models 2) rather
  than reusing the neighbour's number. Why: a tie leaves the section order up to Blender's sort,
  and the repo relies on the drawn order being the declared one.
- Gotcha: Blender 5.2 offers no panel-tree helper for a batch probe -- `bpy.types.Panel`
  exposes only `bl_rna_get_subclass` / `bl_rna_get_subclass_py` (`subclasses_all` is gone),
  `bpy` has no `bpy.panel` module, and `bpy.utils.registered_classes()` does not exist. What
  works: the extension is auto-enabled from the saved preferences in `blender -b`, so import
  the installed package, read `sculptr.ui.CLASSES`, and let `bpy.context.scene.sculptr` supply
  the real `poll()` context.
- Gotcha: `graphify update .` refuses to shrink the graph ("new graph has 958 nodes but existing
  graph.json has 965. Refusing to overwrite -- you may be missing chunk files from a previous
  session.") and writes nothing. `--force` is documented for refactors that delete code, so a
  code-adding change gets the stale graph reported, not a forced rebuild.

## 2026-11-18 (session 2026-11-18-t4kx)

- Gotcha: `row.label()` called N times draws N items SIDE BY SIDE inside that one row, each
  clipped to its own column and each carrying its own `icon`; that is what made a hand-wrapped
  notice (`_wrap_text`, width 46) read as three truncated bubbles on one line. `box.label()` and
  `column.label()` are different -- those mint a fresh row per call, so a wrapped loop over a box
  already gives one row per line, but N rows each with its own icon still reads as N messages.
  WHY the binding rule is stronger than either fix: one message must be ONE label, because a
  Blender row stretches to its label (the long `Paused -- resume when ready: ...` status row
  proves it) and an icon belongs to a message, not to a line. Final rule for this repo: no panel
  message is split before it is drawn, and `_wrap_text` is deleted rather than kept for re-use.
  Regression coverage: `tests/test_ui_notice_rows.py` scans `sculptr/ui.py` for a `for` loop that
  draws its own loop variable through `.label(...)` (T-029, then T-030 for the split itself).
- Gotcha: `title.label(name); title.label(size)` on one model-card row is deliberate, so a
  "no shared row may carry two labels" rule would be wrong; the binding shape is a message
  split into several labels.
- Gotcha: an empty transfer-card reason must print nothing; the old `for line in _wrap_text(reason)`
  loop gave that for free (empty tuple), so the single-label form needs `if reason:`.
- Gotcha: a panel label never widens its drawer, and Blender replaces the middle of a label
  that overflows the row with "...", which reads as a split message even when it is one label.
  WHY it matters for T-030's "one message = one label" rule: the row width comes from the other
  rows (here the "Change" / "Open in Explorer" button pair, ~470 px in the Folder panel,
  ~6.3 px/glyph, so ~70-75 glyphs), and capacity is per panel -- the Models tab fits 86-char
  status text because its name+size row is wider. Final rule: one message = one label AND the
  label text fits the drawer. The Folder hint was shortened to 64 chars accordingly. Coverage:
  `MAX_LABEL_CHARS = 70` in `tests/test_ui_notice_rows.py` (T-031).
- Update superseding p9mc's note: `graphify update .` no longer refuses on this tree -- it rebuilt
  to 971 nodes / 2603 edges / 47 communities after the first ui.py edit, then 964 / 2588 / 45 once
  `_wrap_text` was deleted.

## 2026-11-18 (session 2026-11-18-kv8x)

- Decision: a pointer-stored file (LFS or XET) is verified with `lfs.sha256`, the SHA-256 of the
  served content, and its `blobId` is never carried as a digest. WHY: `blobId` is the SHA-1 of the
  git blob, and for such a file the blob is the ~135-byte pointer text -- the checkpoint's
  `blobId` `3dd05dc4116bcbb36a6d82d6431abca613c035dc` is sha1 of `blob 135\0` + pointer, while
  `file_digest` hashes `blob 7366389768\0` + served bytes, so the comparison can never hold. An
  always-failing check is not benign: `_finish_payload` quarantines a COMPLETE payload, raises
  `_IntegrityRestart`, `download_model` re-downloads from byte zero, and the user sees the progress
  reach ~100% then restart, forever. `lfs.sha256` was proven to be the content hash for both storage
  backends on this pinned revision (XET file streamed in full: 334,707,217 bytes ->
  `1b4889b6...` == `lfs.sha256`; and both checkpoints hashed end to end, dit `6b519fc7...` over
  7,366,389,768 bytes, vae `5cbe97f2...` over 655,648,152). A plain file still uses the git blob
  hash, which does describe its content (`LICENSE`: blob sha1 `d875bf81...` == its `blobId`).
- Decision: those two measured SHA-256s are pinned in `HUNYUAN_FILES` (catalog.py) in ADDITION to
  the resolver fix, and `_remote_file` refuses a catalog pin the pinned revision contradicts
  before requesting a byte. WHY: fail-fast before 8 GB is moved matches the existing `hunyuan_mv`
  precedent, and turns a bad digest into one instant `HubError` instead of a written-and-quarantined
  payload plus a full second pass.
- Gotcha: the pinned-revision API (`/api/models/{repo}/revision/{rev}?blobs=true`) names the content
  hash `lfs.sha256`; the tree form (`/api/models/{repo}/tree/main/...`) names the same value
  `lfs.oid`. Also `blobId`, not `oid`, is the sibling field in the revision form.
- Dead end (do not repeat): do not "fix" this by weakening `integrity_retry` /
  `_IntegrityRestart` / `retry_allowed`, or by skipping verification. The one-retry-then-`IntegrityError`
  shape is the invariant; the loop disappeared because the digest became the right one.
- Pointers: probes that proved all of the above live in `unsloth-tmp/` (gitignored):
  `lfs_probe.py` (pointer reconstruction), `xet_probe.py` (single XET file streamed),
  `hunyuan_digest_probe.py` (both checkpoints hashed), `hub_copy_probe.py` (the fix exercised inside
  the INSTALLED copy Blender loads). Test-side: `ServerBehaviour(stored_as_pointer=True)` in
  `tests/support.py` makes the fake CDN report a pointer sibling exactly as the real API does.

## 2026-11-18 (session 2026-11-18-b8qm)

- Decision: the busy gate is expressed against the user's intent, not only the engine's state journal --
  `merged_records(models_root, *, engine_alive=True)` reports a state nothing can advance through the
  intent (`_reconciled_state`: PAUSED intent over a resumable state -> `paused`, DISCARDED -> `discarded`,
  and the engine's phase/message cleared because they describe a process that is gone). WHY: the state
  journal has exactly ONE writer (the engine, transfers.py docstring:13-14), so a session that died mid-chunk
  leaves `queued`/`active`/`verifying` forever and no Pause or Cancel can change what the panel reads --
  the reported symptom was exactly that: a red "Download running" alert, a grey Change button, and the
  advice to pause a download that cannot run. The job side of the same rule already existed
  (`_has_active_job` clears a dead engine's pending claims, bridge.py:677-681); this is the transfer side.
- Decision: liveness is part of the transfer-record cache key in `BridgeClient.transfer_records`
  (`_transfers_alive`, bridge.py:176 init / :354 configure reset / :527 check). WHY: the merged records now
  depend on whether an engine is running, and the 1s cache would otherwise serve a pre-start/post-exit merge.
- Decision: a transfer the user never stopped keeps the folder locked even with no engine (intent `requested`
  + state `queued`/`active` stays busy). WHY: those bytes belong to that models folder and the next engine
  resumes them from the journal -- the design intent recorded in `ui_helpers.has_active_jobs`.
- Gotcha: `sculptr/ui.py` Folder drawer draws ONE gate for two symptoms -- `ui.py:512-528`
  `busy = has_active_jobs(_SNAPSHOT)` sets `change.enabled` and the red hint together, so a wrong gate
  explains "button always grey" and "alert always on" at once. Fix the predicate, not the two call sites.
- Gotcha: Blender 5.2.3 rejects `--vanilla` and `--python-at-exit` ("unknown argument, loading as file"),
  and `addon_utils.enable("sculptr", always_load=True)` raises `TypeError` there. The add-on registration
  proof that works: `tests/test_extension_imports.py` (stubbed bpy) plus a clean `blender -b` start --
  grep its output for `sculptr|Traceback|Error|Access violation`, empty means clean.
- Gotcha: the models root's only transfer record on disk today is `t-284ef2be...` state `discarded`
  (busy False), so a user screenshot showing `6.41 GB / 6.41 GB` and a full gauge cannot be reproduced
  from the live journals -- the stuck record belongs to a session whose journals were rotated. Reproduce
  against synthetic journals instead: `unsloth-tmp/busy_gate_probe.py` writes intent+state shapes copied
  from the real files (both need `"schema": 1` or `iter()` skips them) and reads the merge back.
- Dead end (do not repeat): do not fix this by making `ui_helpers.transfer_busy` ignore paused/stopped
  transfers on its own, or by clearing the state journal from the bridge. The state journal has one writer
  by design; the merge layer is the single reader every gate goes through, so the reconciliation lives there
  and both the panel (`has_active_jobs`) and the operator (`has_busy_work`) agree by construction.
- Pointers: gate layers -- `ui.py:512-528` (Folder drawer), `ui_helpers.has_active_jobs`/`transfer_busy`
  (:358-:375), `bridge.has_busy_work`/`transfer_records`, `transfers.merged_records` + `_reconciled_state`;
  new guard `tests/test_bridge_busy_gate.py` pins button-vs-operator agreement.

## 2026-11-18 (session 2026-11-18-j4vt)

- Decision: the Folder gate's JOB clause reads `IN_PROGRESS_STATUSES`, not `ACTIVE_STATUSES`
  (`ui_helpers.py:378`). WHY: `ACTIVE_STATUSES` contains `paused` on purpose -- a paused download is
  unfinished work, its row still shows progress and Resume is offered, and the engine keeps the
  committed bytes -- but it does not claim a WRITER, and the gate asks "is anything writing the
  models folder". The live root carries 7 job archives `status=paused` plus 32 completed / 18 failed /
  13 not_downloaded / 5 installed / 1 cancelled, so the old clause kept the red hint and the grey
  Change button on permanently after the user paused once; Pause was already pressed and Cancel never
  rewrites the job archive. `bridge.py:90 ACTIVE_STATUSES` never contained `paused` ("terminal for a
  job, the transfer behind it stays resumable"), so bridge + operator + `transfer_busy` already agreed.
- Decision (guard shape): `tests/test_ui_folder_busy_gate.py` pins `paused` INSIDE `ACTIVE_STATUSES`
  and OUT of `IN_PROGRESS_STATUSES`. WHY: a test that only asserted "paused does not block" would pass
  if someone deleted `paused` from the unfinished set, which would silently break the progress row and
  the Resume button; pinning both sets keeps the two vocabularities distinct and load-bearing.
- Gotcha: there are TWO models roots and the running add-on uses the other one. `properties.py:16`
  defaults `models_directory` to `bpy.utils.user_resource("DATAFILES", path="sculptr/models")` =
  `C:\Users\r00st\AppData\Roaming\Blender Foundation\Blender\5.2\datafiles\sculptr\models`, and that
  value is NOT persisted (`userpref.blend` 189292 B contains no path string, `preferences.prop` absent),
  so every restart retargets the DATAFILES default. The hand-configured
  `C:\Users\r00st\Documents\Projects\Local AI\SculptR_Models` stopped being written 2026-11-17 23:47.
  Any journal read done from `%USERPROFILE%\Documents` alone describes a dead root.
  Proof through the add-on's own accessor: live Blender 5.2.3 `-b --python unsloth-tmp/blender_gate_check.py`
  prints `models_directory` = the DATAFILES root.
- Gotcha: an earlier filesystem scan of `%APPDATA%` was never run, and a
  `glob **/downloads/state/*.json` under `C:\Users\r00st` times out (30 s); walk the Blender subtree
  explicitly with `os.scandir` instead (`appdata_root_probe.py`, `gate_replay.py`).
- Gotcha: the installed extension copy `%APPDATA%\Blender Foundation\Blender\5.2\extensions\user_default\sculptr`
  can lag the repo, and a probe that does `sys.path.insert(0, ...extensions\user_default)` then
  `import sculptr.X` exercises the STALE copy, not the repo edit -- that is what made the first
  replay print `has_active_jobs=True` after the fix landed. After every code edit run
  `unsloth-tmp/sync_installed.py` (copies all 11 files repo -> extension and hashes both sides)
  before any live-blender or installed-import probe.
- Dead end (do not repeat): the second screenshot's alert is NOT explained by the transfer merge.
  Root B's 5 merged transfers were all `installed` and busy False for `engine_alive` True and False
  (labels `Saved 7.47 GB of 7.47 GB`, ..., `Saved 0 B of 7.47 GB`); the truth came from the job clause
  of `has_active_jobs`. Reading only transfers again wastes a pass.
- Pointers: job-status side of the gate -- `ui_helpers.py` sets at :24-:41 and the clauses at
  :373-:378, `bridge.py:90` (its own ACTIVE/TERMINAL sets), `bridge._has_active_job` :674-:686
  (dead engine clears `_pending`), `bridge._active_download_job` :688-:696 (KEEPS `paused` in scope:
  that is the job the user acts on); job archives live at `<root>/.sculptr/jobs/*.json` and their
  `status` vocabulary is `{paused, installed, failed, cancelled, completed, not_downloaded}`.

## 2026-11-20 (session 2026-11-20-v8wk)

- Decision: the runner keeps exactly ONE authorization fact -- `runner_terms_acknowledged`
  (payload key `acknowledged`) -- and loses everything territorial: the 90-entry
  `TERRITORY_MEMBERSHIP` table, `territory_of`, the `territory` argument threaded through
  `license_gate` / `eligible_profiles` / `estimate` / `status` / `provision` / `_validate_runner` /
  the bridge payload / the UI row / the `runner_territory` enum, and the `territories_excluded`
  fields plus the territory sentences in `runtime_manifest.py` LICENSES. WHY: the spec names
  custom regional eligibility checks, geographic detection and model-specific policy
  infrastructure as the removable layer; the acceptance of an upstream notice is the user's own
  statement, not a policy about a place, and deleting it would make provisioning unconditional and
  stop the card from recording that the notice was read. Kept: the notice (name + link + note)
  travels with every refusal, and the model-level authorization for restricted catalog entries
  (`catalog.py` `restricted` / `license_url`, `download_model` `license_authorized`) is untouched.
  Regression coverage: `tests/test_runtime_license_gate.py` (NoticeGate 4 + EngineRefusal 2),
  `tests/test_runtime_manifest.py` NoticeGate, `tests/test_runtime_progress.py`.
- Decision: an intent's recorded acceptance is refilled only when absent (`if "acknowledged" not in
  authorization`). WHY: a resume must not downgrade an acceptance the user already stated -- the same
  rule the model transfers use; the command's own boolean still decides the gate for THIS action.
  The old `if not authorization.get("territory")` test conflated "absent" with "falsy", which would
  have rewritten an explicit `False` on every retry.
- Decision: `"declared_by": "user"` in the runner intent authorization is dropped. WHY: that marker
  existed only to prove a territory had not been guessed; with no place left to declare, the boolean
  carries the whole fact.
- Gotcha: `estimate()` / `eligible_profiles()` arity is load-bearing in three test files, and a
  leftover place argument surfaces only when the suite runs (`test_runtime_progress.py:74`), not
  from grepping the word "territory". Grep the geography VALUES too after such a removal.
- Pointers: the runner's one decision layer is `runtime.py license_gate`; upstream access controls
  (a gated repo, an authentication wall, a removed source) stay as ordinary `HubError` / download
  errors in `hub.py`, and no HF access token is sent -- documented in README-2.md.

## 2026-11-20 (session 2026-11-20-q7mt, T-043)

- CORRECTED BY MEASUREMENT (2026-11-20-q7mt, 10:24): the claim below was FALSE. Measured against a
  real temporary venv (stdlib `venv`, a package installed only inside it, a module only beside the
  worker script): `-I -s -u`, `-E -u` and `-u` all import the environment's own package -- lowercase
  `-s` only disables a USER-level tree, and a venv's own `site-packages` stay reachable either way, so
  the `sys.path[:0]` patch was belt-and-braces, not the cure. Uppercase `-S` is what disables site
  initialization: the env-only import then fails and the reported `prefix` collapses onto
  `base_prefix`. What `-I` removes instead is the SCRIPT DIRECTORY -- and the runner's backend modules
  sit beside the worker script, which is the real reason a script-based worker cannot run isolated.
  What survives as the rule is identity, not flag lore: launcher + `prefix == environment` +
  `prefix != base_prefix` + no foreign `site-packages` in the search order. DO NOT RE-ADD `-I`,
  `-S`, `--env` or a `sys.path` patch, and do not re-argue the flag myth from documentation --
  `tests/test_runner_worker_environment.py` measures all of it in a real subprocess.
- Decision: the environment the worker claims is VERIFIED, never injected: hard rule is that the
  child started as `<env>/Scripts/python.exe` (nt) / `<env>/bin/python` (posix); a launcher that is
  a symlink or a copy of the base build passes (uv installs it that way), so `sys.executable`
  resolving back to the base interpreter is NOT treated as a foreign interpreter. The foreign half
  is a `site-packages` entry in `sys.path` outside the environment. WHY split it this way: the
  pinned stack is only meaningful if the launcher is the environment's; anything else imports
  whatever that interpreter carries.
- Decision: a recorded interpreter path that is not the environment's launcher raises
  `ValueError` -> `RuntimeSetupError("environment_refused", artifact=profile)` (Repair is the way out).
  Refused rather than followed, because Blender's bundled python, a system python, a sibling
  environment or a python-build-standalone seeding shim (`Lib/venv/scripts/nt/python.exe`) would
  each import an unpinned torch. Same rule now also feeds `runtime_setup._health` through an
  `_ISOLATION_CODE` probe, so a pinned-but-unreachable stack never reports ready.
- Gotcha: an edit that ends on a triple-quoted block opener can swallow the NEXT constant's opener
  line (`_SPCONV_CODE = """` was eaten while inserting `_ISOLATION_CODE`); `python -m compileall -q
  sculptr` caught it in one second. Run compileall before the suite after any multi-line string edit.
- Honest boundary recorded for the next session: no uv run, no torch wheel installed, no CUDA
  queried, no inference, no mesh exported -- the isolation verdicts are unit-proven against
  synthetic child reports plus source-shape guards; the real uv `pyvenv.cfg` behaviour still needs
  observation on hardware (objective 5).

## 2026-11-20 (session 2026-11-20-q7mt, correction turn 10:23-10:36)

- Observation, not documentation, is now the source of truth for launcher behaviour. Recorded facts
  from a real temporary venv (host CPython 3.13): venv `prefix` = env root, `base_prefix` = base
  build; `path` tail = `<env>` then `<env>/Lib/site-packages`; under `-S` both collapse (prefix ==
  base_prefix, env packages gone). WHY this shape and not flags: the prefix pair is CPython's own
  virtual-environment identifier, so it also refuses a sibling environment and the base interpreter,
  which neither the launcher path nor an import attempt can catch (a sibling resolves its own
  packages and imports perfectly).
- Decision: behavioural tests replace source-string guards for this rule (user instruction). The
  string guards that asserted `-I`/`-s`/`--env`/`sys.path[:0]` were absent from source were DELETED,
  not kept as a weaker belt: absence-in-source proves nothing about resolution, and a real venv
  subprocess proves the resolution, the import verdict, and the refusal of four foreign identities.
- Decision: T-044 (shared environment) was NOT started this turn -- the correction consumed the
  budget. Recorded plainly so the next session does not assume consolidation happened.
- Boundary repeated: only a stdlib venv was measured. A uv-built environment (`pyvenv.cfg` written by
  uv, wheels installed by uv) shares CPython's launcher semantics but is unverified end to end here.

## 2026-11-20 (session 2026-11-20-t4r2, T-044 consolidation 10:43-11:20)

- Decision: an environment is NAMED BY THE STACK IT CARRIES, never by the worker.
  `runtime.environment_name(profile)` derives `stack-<python>-<cuda>-torch-<build>` from the three
  PROFILES pins; `environment_groups` collapses profiles that agree. WHY derived and not hand-written:
  a hand-written name can point two workers at one venv that cannot hold both stacks, and it cannot
  express what the venv contains; the derived name makes a compatible pair collapse by construction and
  a re-pin land on a fresh environment instead of mutating one a live worker is using. The old
  `"env": "hunyuan-v1"` / `"hi3d-v1"` keys were deleted, not renamed.
- Decision: isolation is kept on EVIDENCE, and the refusal is the guard. Today's pins keep the workers
  apart because Hi3DGen pins torch 2.4.0+cu124 with `spconv_cu124` 2.3.7 / xformers compiled against
  that ABI while Hunyuan pins 2.5.1+cu124, and one venv cannot hold two builds of torch -- `uv` would
  otherwise pick one build for a worker that needs the other. `runtime.pinned_build_conflicts` reads the
  wheel NAME (`<distribution>-<version>-<tags>.whl`, so `spconv_cu124-2.3.7-...` groups under
  `spconv_cu124`) and `_build_environments` raises `environment_dependency_conflict` BEFORE uv is asked,
  so no environment is left holding one of two builds. A test pins that the cross-stack union reports
  exactly `torch:` and `torchvision:` while each pinned stack alone is clean.
- Decision: `uninstall` is driven by the DIRECTORY, not by the profile record. WHY: compatible workers
  now share one directory, so the old per-record loop would delete the same directory twice and name the
  notice for only one of the workers it serves.
- Measured, then implemented: `uv venv` over an existing environment exits 2 ("A virtual environment
  already exists at ...", hint `--clear`), and a marked environment whose launcher was deleted exits 2
  the same way. So a finished environment is REUSED (a Resume/Repair must not delete a working stack;
  `_health` still decides its identity) and a marked-but-launcher-less one is CLEARED and recreated,
  never trusted. WHY this matters: without the rule, a second provisioning pass could not build at all.
- Decision: the consolidation stayed inside the two existing profiles -- no new model family, no
  abstraction layer beyond the three pure helpers in `runtime.py` (user constraint). The
  compatible-collapse behaviour is proven with a FIXTURE profile inside
  `tests/test_runtime_shared_environment.py` (patched into PROFILES, restored in a `finally`), which is
  evidence about the rule, not a new production worker.
- Observation: a real uv-built venv (uv 0.12.1, `pyvenv.cfg` with `home = ...`, `uv = 0.12.1`,
  `include-system-site-packages = false`) created through the installer's own `_spawn` /
  `_child_environment` and checked by `runtime.environment_isolation` reports `ok=True`: launcher,
  `prefix` = env root, no foreign package trees. This closes the q7mt boundary for the identity rule --
  a uv-written `pyvenv.cfg` behaves like the stdlib venv did.
- Probe gotchas (fixture quality, NOT product bugs): uv refuses to inspect a COPY of the OS-signed host
  interpreter (exit status `0xc0000135`, "Failed to inspect Python interpreter from provided path") --
  an extracted pinned build is a real file so production is unaffected, but probe fixtures must use an
  unsigned copy such as a uv-created venv launcher with its `pyvenv.cfg` beside it. uv also refuses a
  hand-made wheel that lacks the `.dist-info` layout: `METADATA`, `WHEEL` (with a parseable
  `Wheel: 1.0`) and `RECORD` must live under `<dist>-<version>-<tag>.dist-info/`.
- Hard environment boundary: this sandbox blocks DNS (os error 11003), so uv cannot reach PyPI
  ("Failed to fetch https://pypi.org/simple/..."). The pinned cu124 wheels, the PyPI pins, the pinned
  uv 0.13.9 binary and the pinned CPython 3.10.21 build were NEVER run here; the install pass is proven
  only up to uv's wheel validation for a LOCAL wheel spec. No torch import, no CUDA query, no
  checkpoint fetch, no mesh export. The GPU exists (nvidia-smi: RTX 3080 Laptop, 16384 MiB) but nothing
  has imported torch. Objective 5 must run where network is allowed.
- Dead end: naming environments per worker (`envs/hunyuan-v1`) and iterating uninstall per profile
  record -- both dropped for the reasons above; do not re-introduce them while consolidating.
- Pointers: the real-uv evidence lives in the gitignored probes `unsloth-tmp/uv_venv_probe.py`,
  `unsloth-tmp/uv_env_rules_probe.py`, `unsloth-tmp/uv_build_repro2.py`.
## 2026-11-20 (session 2026-11-20-k3f7, T-045 objective 4 increment 1)

- Decision: ComfyUI's native Hunyuan3D 2.0 path stays a REFERENCE table in the backend
  (docs.comfy.org URL, Comfy-Org/hunyuan3D_2.0_repackaged, checkpoint identity dit-v2-mv +
  vae-v2-0) and is never imported. WHY: importing any comfy root would import whatever torch
  the host carries instead of the pinned cu124 wheel, and the launcher's whole contract is the
  pinned environment. The guard fails on any import root starting with "comfy" -- do not "wire"
  ComfyUI in later; keep the identity note.
- Decision: geometry checkpoint pairing is derived from the catalog pins -- dit `hunyuan3d-dit-v2-1`
  <-> vae `hunyuan3d-vae-v2-1`, dit `hunyuan3d-dit-v2-mv` <-> vae `hunyuan3d-vae-v2-0` -- both
  `config.yaml` files must exist on disk, and a DiT without ITS pinned VAE is refused by name,
  never paired across models. WHY: DiT-against-the-wrong-VAE silently corrupts the mesh; the
  catalog's "matching VAE" role wording is the invariant.
- Decision: the adapter is looked up lazily by name (`importlib.import_module("hunyuan3d_dit")`
  at call time) and absence is a plain refusal `adapter_unavailable`. The upstream call shape
  (`from_pretrained(base_model=, vae=)`, sampling keywords steps/guidance_scale/octree_resolution/seed/low_vram_grad,
  `export_mesh`) is a DOCUMENTED PIN for objective 5 -- deliberately unverified until the real
  adapter is unpacked; do not believe the module can generate until objective 5 checks it.
- Gotcha: the backend import root is the worker script's own directory (`daemon` runs
  `inference_runner.py` from `sculptr/engine`, so sys.path[0] = `sculptr/engine`); the module
  must be a sibling there, not inside a package. Launcher contract: file + `.glb` suffix +
  containment under `output_directory`, verified by the launcher after `run_action` returns.
- Dead end: the interrupted session before this one left NOTHING -- clean tree at d3659e7, no
  log without a summary, no diff, no partial hunyuan backend. Do not hunt for lost hunyuan code.
- Pointers: new module `sculptr/engine/sculptr_hunyuan_backend.py`; guard `tests/test_hunyuan_geometry_backend.py`
  (stub adapter records the kwargs the backend sends; 11 cases); hub installs include paths
  verbatim under the model root (`hub._RemoteFile.local_path` mirrors the manifest), which is
  why pairing scans directories by NAME (depth 3) instead of a layout guess.

## 2026-11-20 (session 2026-11-20-w9zt, T-046 policy removal + runtime diagnosis)

- Decision: two authorization layers exist and only one is removable. Removed everywhere on the
  live path: the runner-level policy (a place/territory, an acceptance, a notice verdict, `blocked_profiles`,
  `RuntimeGateError`, the drawn accept switch, the scene flag). Kept inert and untouched: the model-level
  hub invariant (`license_required`/`license_authorized`, `LicenseAuthorizationError`,
  `hub._RemoteFile.license_required`, `http_451` -> "The file is unavailable for legal reasons. Review
  the model's license."). WHY: the hub invariant is what the download engine needs to answer an upstream
  that withholds bytes; the runner verdict decided nothing the upstream does not already decide.
- Decision: a license notice is information, never a verdict. `license_notice(rule)` returns keys that
  are a subset of `{license, license_url, code_url, note}` and no `allowed`/`reason`/`message`; the
  renamed function is the guard, since a name that can answer "allowed" is one call from being a gate.
- Decision: deprecated authority keys are pruned where a record is READ
  (`transfers.DEPRECATED_AUTHORITY_KEYS` + `_authority()` in `IntentJournal.load`,
  `TransferStateJournal.load`, `begin()`, `request_pinned()`), never rewritten on disk. WHY: an old
  `.blend`, a prefs file, and an old journal must all be unable to recreate a control, and rewriting
  durable journals to erase UI is a worse lie than ignoring a key that no code reads.
- Cause (stale live UI): the installed extension was already byte-identical to the repo and held no
  removed identifier, yet the live panel still drew a Territory dropdown -- the un-reloaded session
  re-registers classes from the module already in `sys.modules` (and `__pycache__` sat under both
  copies), not from disk. "Accept terms" and the License section were real registered code. WHY: a
  stale in-memory registration, not a stale copy, is what a panel that "should be gone" shows; fix is
  a reload (or restart), and the removal itself must be provable in a fresh session -- which it is.
- Cause (live runtime failure, pre-existing, unfixed): the daemon's automatic transfer-resume sweep
  (`engine/daemon.py` ~line 605) re-enqueues every open transfer as `action="download_model"`, and
  runner provisioning transfers are keyed by the pseudo-model id `RUNNER_MODEL_ID = "runner"`, which
  `catalog.get_model` refuses -> `ValueError("Unknown model: runner")` -> `_failure_code` = `engine_error`,
  `_failure_phase` = `error`. Evidence: twelve `resume-*.json` archives 30 s apart at
  `completed_bytes=2596950983 / total_bytes=5263473541`, and engine.log pairs `transfer_resume`
  (`transfer=t-bcf089e07f609ef60296b88a80ca8f9 model_id=runner from_state=active`) with
  `job_failed`. Exact next step: route `model_id == RUNNER_MODEL_ID` to the runner channel (`_runtime`)
  in that sweep.
- Cause (second live failure, 2026-11-15 archive `63bb0458...json`): `Download failed for hunyuan3d-dit-v2-1/model.fp16.ckpt
  after 6 attempts: [WinError 5] Access is denied: '...states\.63bb...json.y8ah8op6' -> '...states\63bb...json'`
  -- an atomic rename over a handle another process holds open, i.e. `transfers._write` via
  `process.replace_atomic` (10 tries / 0.02 s backoff). Exact next step after the routing fix: raise
  the retry budget or share the handle.
- Gotcha: Blender elides the MIDDLE of a label, so one long row hides the errno that matters. The live
  failure block draws three short rows (cause / stage / hint), each under the 70-char pin, plus the
  Diagnostics button, which opens the folder holding `engine.log`, `bridge.log`, and the job archives.
- Gotcha: Blender 5.2 dropped `bpy.context.info` and `bpy.context.registry`; a batch probe that wants
  them must fall back (operators via `dir(bpy.ops.<pkg>)`) or the probe dies before it proves anything.
- Pointers: guard `tests/test_runner_no_gating.py` (13 cases, replaced `tests/test_runtime_license_gate.py`);
  live probes `unsloth-tmp/live_gating_probe.py`, `unsloth-tmp/legacy_blend_writer.py` (writes
  `legacy_build.blend` carrying the removed controls), `unsloth-tmp/sync_live_copy.py` (mirrors the repo
  tree onto the installed extension and clears bytecode); migration constants in `sculptr/transfers.py`;
  failure-text helpers in `sculptr/ui_helpers.py` (`failure_cause`, `failure_stage`).

## 2026-11-20 (session 2026-11-20-b6nq, T-047 runner recovery)

- Decision: an interrupted runner installation resumes through `runtime_install`, not
  `runtime_repair`. WHY: `sculptr/operators.py:464` already maps the card's Resume to
  `runtime_install`, and `RunnerInstaller.provision` credits artifacts the journal marks installed
  or verified instead of re-fetching them, so install is the idempotent superset -- a repair-only
  resume would decide a cheaper subset that nothing in the UI asks for. The sweep and the UI now
  send the same transaction, which is what "one unified runner download box" means.
- Decision: the stalled-resume counter lives in the transfer's own durable `retry` record
  (`retry.resume_progress`, `retry.resume_stalls`) and `TransferStateJournal.begin()` preserves
  those two keys. WHY: `next_attempt_at` alone only gates the window; without the counter a
  restarted engine or a provisioning pass that re-opens the record gets a fresh attempt budget and
  the wait never grows past one interval. Escalation to `RESUME_STALL_MAX_BACKOFF` (900 s default,
  `SCULPTR_RESUME_STALL_MAX_BACKOFF`) is what makes an unfixable transfer stop producing work.
- Decision: the progress signature is `completed_bytes` plus each file's committed offset and its
  verified/installed flags -- deliberately NOT `state`. WHY: `_note_resume_stall` writes a state
  (`retrying`) when it stalls a resume, so a signature that moved with that write handed the same
  transfer a fresh budget on every sweep; the first attempt at this failed exactly that way.
- Decision: the stall guard runs BEFORE `_claim_model`, and never parks a transfer through
  `WAITING` or flips the intent's `request`. WHY: claiming and then declining to spawn would leave
  the transfer claimed by an engine that never started it, so later sweeps skip it forever;
  `WAITING` is inside `RESUMABLE_STATES`, so parking there is not a stop; rewriting the user's
  intent request would put words in the user's mouth that they never typed.
- Decision: provisioning needed no new machinery for resumption. WHY: it already re-opens via
  `states.load(identifier) or states.begin(...)`, passes `durable_offset = state_of_file["offset"]`
  plus the `etag`, and re-credits installed/verified artifacts -- so partial downloads, cached
  packages and transfer progress survive by construction, and adding a second resume path would
  be an abstraction the contract already covers.
- Gotcha: `TransferStateJournal.checkpoint()` returns a NEW record; callers must chain it. Passing
  the record from `begin()` to two consecutive checkpoints silently loses the first file's offset
  (`completed_bytes` came out 2000 instead of 3000 in the new test's first draft).
- Gotcha: `_write` in `transfers.py` creates parent directories, so an `EngineDaemon` can be built
  over a scratch root and `_resume_transfers()` driven bare -- stub `_spawn` (capture, then run
  `protocol.validate_command` on the captured request) and `_online_available`, and clear
  `_active_models` between sweeps the way a finished job releases a claim. That is the whole
  harness for sweep behaviour; no download, no engine lock, no `uv`.
- Pointers: new guard `tests/test_engine_runner_resume.py` (11 cases, sweep-level); sweep routing
  + `_note_resume_stall` + `_resume_progress_signature` + `_runner_resume_command` in
  `engine/daemon.py`; stall keys preserved in `transfers.TransferStateJournal.begin()`; UI row
  `FAILURE_MESSAGES["resume_stalled"]` in `ui_helpers.py`; `_failure_code`/`_failure_phase`
  untouched (they answer attempts, not sweeps).
- Live state left intact: `t-bcf089e07f609ef60296b88a80ca8f9` still holds 2 596 950 983 of
  5 263 473 541 bytes on disk and its per-file offsets; nothing this turn rewrote a live journal.
  The live re-install is still unrun (sandbox DNS blocked) and is objective T-047e.

## 2026-11-20 (session 2026-11-20-b6nq, T-047a atomic-swap retries)

- Decision (AMENDED the same evening, see the section below): the retriable set of `os.replace` refusals
  is `{5, 32, 33}` -- `ERROR_ACCESS_DENIED`, `ERROR_SHARING_VIOLATION`, `ERROR_LOCK_VIOLATION` -- and
  everything else, including an unlisted Windows code, raises on the first refusal. WHY: the earlier
  set `{5, 26, 112, 1168, 1169, 1314}` was wrong against Microsoft's own tables
  (https://learn.microsoft.com/en-us/windows/win32/os-errors/system-error-codes-from-0--499 and the
  1000--1299 and 1300--1699 pages). 112 is `ERROR_DISK_FULL` "There is not enough space on the disk"
  -- not a volume momentarily unavailable -- and 39 is `ERROR_HANDLE_DISK_FULL` "The disk is full";
  1314 is `ERROR_PRIVILEGE_NOT_HELD` "A required privilege is not held by the client" -- a missing
  privilege, never a file lock; 26 is `ERROR_NOT_DOS_DISK` "The specified disk or diskette cannot be
  accessed"; 1168/1169 are `ERROR_NOT_FOUND`/`ERROR_NO_MATCH`, which name no waiting at all; 17 is
  `ERROR_NOT_SAME_DEVICE` "The system cannot move the file to a different disk drive", not a read-only
  attribute or an ACL; 181 is not a documented code (183 is `ERROR_ALREADY_EXISTS` "A file or
  Directory with the name specified by Pathname already exists"). Waiting over a space shortage or a
  privilege denial turns an actionable storage or permissions error into a file-lock stall no Retry
  button can fix, so those codes raise on the first attempt with advice that names their own cause.
  5 stays in the retried set because this repo's live evidence (`[WinError 5] Access is denied` on a
  journal rename while a reader held the destination) is a real transient conflict, not because
  Access is denied is necessarily a file lock.
- Decision: the retry loop is bounded on two axes -- a try count AND a wall clock -- with doubling wait
  capped at `_REPLACE_MAX_WAIT`. WHY: a count alone lets a hostile filesystem cost every journal write
  the full budget in real seconds, and a linear `0.02 * (n+1)` sleep (what the code had) spends its
  whole budget at the smallest waits, which is where a transient conflict would have been resolved
  instead. Constants read at call time (`_REPLACE_TRIES`, `_REPLACE_BASE_WAIT`, `_REPLACE_MAX_WAIT`,
  `_REPLACE_BUDGET`) so a test or an operator can retune without touching the code.
- Decision: the failure is a typed `ReplaceRefused(OSError)` carrying `cause`, `tries`, `waited_seconds`,
  `permanent`, `winerror`, and -- added with the amendment -- `reason`. WHY: the callers only ever caught
  `OSError` (transfers `_write`, `protocol.atomic_write_json`, `EngineLock._record_holder`), so an OSError
  subclass keeps every one of them working, while the `permanent` flag is the one thing a human has to
  decide -- "wait and Retry" versus "this folder is not writable". The message embeds the untouched
  `[WinError N] ...` text plus the advice for the `reason` so `ui_helpers.failure_cause` can still draw
  the errno, and `raise ... from cause` keeps the chain.
- Decision: atomicity was NOT changed -- one `os.replace`, no copy fallback, destination never removed.
  WHY: a copy fallback would let a half-written record become the journal, and the whole point of the
  bound is that a failed swap leaves the previous record where it was; the caller's
  `finally: temporary_path.unlink()` stays the only deletion in the path.
- Decision (amended): the engine maps the swap by `ReplaceRefused.reason`, not by permanence --
  `disk_full` -> `disk_full` (the row already reads "Not enough free disk space. Free space and press
  Resume; saved bytes stay."), `permission` -> `disk_write` (the row already reads "The models folder
  could not be written. Check it is writable and press Resume."), `lock` -> `record_locked`, anything
  else -> `swap_refused`; phase `storage` for all of them. WHY: permanence conflates a space shortage
  with a privilege denial with a held handle, and those need different actions -- free space, a
  writable folder, or wait and Retry.
- Decision: `EngineLock._record_holder` asks for `tries=2, budget=0.05` instead of the module defaults.
  WHY: that write is informational (the byte lock is the authority) and its `except OSError: pass` is
  deliberately swallowing, so a 2 s wall there would stall the lock-acquisition path of every engine
  start for a file nothing depends on.
- Decision: `hub.py:1010`'s promotion rename stays a raw `os.replace`. WHY: it is not a journal record,
  its failure is already a `DiskError` that maps to `disk_write`, and routing it through the swap guard
  would give `sculptr/engine/hub.py` a new dependency on the process layer while the objective is the
  journal's record-keeping; noted as a candidate, not a decision.
- Gotcha: real Windows handle conflicts cannot be produced in this sandbox (no second long-lived
  handle on demand, and DNS-blocked network noise is irrelevant), so the behavioural tests stub
  `os.replace` with `unittest.mock.patch` on `sculptr.process.os.replace` and set `winerror` on the
  raised `PermissionError` to mimic what CPython produces. Patching the shared `os` module attribute is
  restored by the patch context; single-threaded tests only.
- Gotcha: patching `sculptr.process.time.sleep` with `waits.append` makes the deadline check never trip
  (no monotonic time is consumed), so the loop runs out of tries instead of out of wall -- fine for
  asserting the try bound and the planned-wait sum, but one separate test must NOT patch sleep to prove
  the wait is real. That is the only test in the module that really sleeps (~7 ms with retuned knobs).
- Gotcha: `git status --porcelain` output can lose the leading space that separates staged from
  unstaged when the terminal reflows it; confirm with `git diff --stat --cached` before assuming a
  file is staged -- this turn's hunyuan increment must stay unstaged and `--cached` proved it was.
- Pointers: `process.py` `_REPLACE_TRIES`/`_REPLACE_BASE_WAIT`/`_REPLACE_MAX_WAIT`/`_REPLACE_BUDGET`,
  `ReplaceRefused`, `_replace_retryable`, `replace_atomic(tries=, budget=)`; the named codes and the
  three reason sets are listed in the amendment section below, which also corrects the sets and wording
  this section states; `daemon._failure_code`/`_failure_phase` branches added before the generic `OSError`
  arm; `ui_helpers.FAILURE_MESSAGES["record_locked"]`; 9 new cases in `tests/test_process.py` (`SwapTests`)
  with the `_refusal(code, times, real)` stub factory. Suite went 174 -> 183 tests, same six hunyuan reds.
- Untouched invariants: license authorisation keys, `LicenseAuthorizationError`, the `http_451` row,
  no geographic gating; the live models root and its journals were not written by anything this turn
  (all new tests run under `tempfile.TemporaryDirectory`).

## 2026-11-20 (session 2026-11-20-b6nq, T-047a code-classification amendment + T-047b durable-record migration)

- Decision: the retried `os.replace` set is exactly `{_ERROR_ACCESS_DENIED = 5, _ERROR_SHARING_VIOLATION = 32,
  _ERROR_LOCK_VIOLATION = 33}`. WHY: checked against Microsoft's tables, and those three are the only
  documented refusals that name another process waiting -- 32 "testlib...another process is already using
  the same portion of the file specified in Pathname for I/O, or a service cannot maintain sharing while
  renaming the file"; 33 "The file specified in Pathname is being modified by another process executing
  a write or truncate operation"; 5 "Access is denied." stays because this repo's own live journal failure
  is `[WinError 5] Access is denied` while a reader held the destination, and a bounded retry costs a
  reader that one extra rename attempt -- it is not claimed to be a file lock.
- Decision: nothing else is retried, and the reason decides the advice. `disk_full` = {112
  `ERROR_DISK_FULL` "There is not enough space on the disk", 39 `ERROR_HANDLE_DISK_FULL` "The disk is
  full"}; `permission` = {1314 `ERROR_PRIVILEGE_NOT_HELD` "A required privilege is not held by the
  client", 65 `ERROR_NETWORK_ACCESS_DENIED`, 19 `ERROR_WRITE_PROTECT`} plus any `PermissionError` that
  carries no Windows code; `other` = 17 `ERROR_NOT_SAME_DEVICE` "The system cannot move the file to a
  different disk drive", 183 `ERROR_ALREADY_EXISTS`, a typed path error, any unlisted code. WHY: a space
  shortage and a privilege denial are actionable -- free space, or a writable folder -- and waiting over
  them would blame them on a file lock that never existed, which is a diagnostic a reader then acts on
  wrongly. 1168 `ERROR_NOT_FOUND` "Element not found.", 1169 `ERROR_NO_MATCH`, 26 `ERROR_NOT_DOS_DISK`
  and 181 (not a documented code at all; 183 is the real one) were never in any set. Candidates seen and
  deliberately NOT included without concrete evidence: 1295 `ERROR_DISK_QUOTA_EXCEEDED`, 1296
  `ERROR_CONTENT_BLOCKED`, 1175/1176/1177 `ERROR_UNABLE_TO_REMOVE_REPLACED` family, 1244
  `ERROR_NOT_AUTHENTICATED`, 1260 `ERROR_ACCESS_DISABLED_BY_POLICY`, 311/314 disk-resource exhaustion,
  1632 `ERROR_INSTALL_TEMP_UNWRITABLE`. Sources: learn.microsoft.com system-error-code pages for
  0--499, 1000--1299 and 1300--1699.
- Decision: numeric literals are gone -- every code is a named constant next to the set it belongs to,
  and `_SWAP_ADVICE` carries one sentence per reason that the UI can draw.
- Decision: T-047b scrubs the whole `<models root>/.sculptr` record tree, and the file NAME decides
  whether a file is a record: `*.json` is one document, `*.log` is one JSON object a line, anything
  else is skipped. WHY: every record kind an older build owned -- intent and state journals, job
  archives and their session copies, queued command payloads, install records, diagnostics logs --
  lives under that tree, while payload stores (`<models>/<id>.partial`), installed artifacts, the
  engine lock and a sidecar do not, and an interrupted writer's temp is named `.{name}.{random}`, so
  it is not a document either. The whole-tree walk is also what makes the pass independent of which
  writer owns which file.
- Decision: the scrub takes the `EngineLock` the caller already holds and refuses an unacquired one.
  WHY: a second engine cannot hold the same byte lock, so holding it is the proof that no other
  process is mid-write on these records; re-acquiring it here would open a second handle whose release
  would be the only thing keeping the engine's own lock honest.
- Decision: the report is counts only -- `authority_scrubbed files=<n> keys=<m>`, and the return value
  is `{"files": n, "keys": m}`. WHY: a migration that named a removed value would put a place, an
  acceptance or a declaration back on disk in a new record and in the diagnostics; counts are enough
  to tell an operator that the pass did anything.
- Decision: read-time `_authority()` pruning stays a second layer rather than being replaced. WHY: the
  migration runs where an engine can hold the lock; a record that no engine has migrated yet (a fresh
  install, or a pass that skipped a file) must still read pruned, and a layer that only exists on
  writes would leave such a record able to name an authority again.
- Decision: the pass runs once per engine start, in `daemon.run()` after the `engine_start` event, and
  a fault there is logged as `authority_scrub_skipped` rather than ending the engine. WHY: the engine
  is the only writer that can hold the engine lock, the walk is a dozen small files, and a record this
  pass cannot rewrite still reads pruned, so a journal fault here must not end an engine that could
  otherwise resume the transfers it owns.
- Gotcha: `EngineLock.acquire()` rewrites `engine.lock` and writes `engine.lock.pid`, so any test that
  compares file snapshots must exclude names ending `.lock`/`.pid` or it will see the lock itself as a
  record change.
- Verification: `python -m compileall -q sculptr tests` exit 0; `tests/test_process.py` `Ran 23 tests in
  0.422s` OK after the amendment; full suite `Ran 184 tests in 23.239s` `FAILED (failures=1, errors=5)`
  (the same six hunyuan reds, zero new) for the amendment alone; after T-047b, `tests/test_journal_migration.py`
  `Ran 16 tests in 0.826s` OK and the full suite `Ran 200 tests in 22.677s` `FAILED (failures=1, errors=5)`.
  Code commit `58a1062` covers both; this turn's handoff docs are committed with it. `graphify update .` after the edits
  rebuilt 1445 nodes / 3975 edges / 61 communities (the previous run was 1388 / 3815 / 67).
- Pointers: `transfers.scrub_persisted_authority(models_root, engine_lock=, log=)`, `_scrub_record`,
  `_rewrite_text` (mkstemp + fsync + `replace_atomic`), `_scrub_json_document`, `_scrub_log_document`;
  the call in `daemon.run()`; `tests/test_journal_migration.py` with 16 cases driving a seeded
  `.sculptr` tree. `process.py` now names `_ERROR_ACCESS_DENIED`, `_ERROR_SHARING_VIOLATION`,
  `_ERROR_LOCK_VIOLATION`, `_ERROR_DISK_FULL`, `_ERROR_HANDLE_DISK_FULL`, `_ERROR_PRIVILEGE_NOT_HELD`,
  `_ERROR_NETWORK_ACCESS_DENIED`, `_ERROR_WRITE_PROTECT`, `_ERROR_NOT_SAME_DEVICE`, `_ERROR_ALREADY_EXISTS`,
  `_SWAP_LOCK_CONFLICT_WINERRORS`, `_SWAP_DISK_FULL_WINERRORS`, `_SWAP_PERMISSION_WINERRORS`, `_SWAP_ADVICE`,
  `_swap_reason`; `ui_helpers` gained `swap_refused` (75 chars) next to `record_locked`.
- Untouched invariants: model-level `license_required`/`license_authorized`, `LicenseAuthorizationError`,
  `hub._RemoteFile.license_required`, the `license_authorized` command field, `FailureNoticeTests` and the
  `http_451` row all survive a migration (pinned by name in the new module); no geographic or policy
  gating was reintroduced; notices stay passive; the ~+319/-188 hunyuan increment stayed unstaged
  (`sculptr/engine/sculptr_hunyuan_backend.py`, `tests/test_hunyuan_geometry_backend.py`).
- Open question, not acted on: should the UI layer (bridge snapshot) also run the pass when no engine
  is alive, or does the engine-start pass plus read-time pruning cover every case a user can reach?


## 2026-11-20 (session 2026-11-20-b6nq, T-047c hunyuan geometry reconciliation + runner pins)

### Decisions
- All six hunyuan reds were implementation defects, not stale fixtures, so the fixes went into the backend
  and only one fixture line changed (`_FakePIL.close`, the documented Pillow API `Image.close`). Why: weakening
  a fixture to green is a lie about the contract; the four `_FakePIL` TypeErrors came from a `with Image.open(...)`
  the upstream example never writes, so the backend was asking Pillow for a protocol it does not need.
- View paths are resolved on disk before `from PIL import Image`. Why: a missing input is the user's mistake, and
  answering it with `ModuleNotFoundError: No module named 'PIL'` hid the actionable cause in an import failure.
- A settings key carried as `None` means "use upstream's default", so it is replaced by the default rather than
  dropped. Why: dropping `guidance_scale` left the sampler on a value the panel never offered, so the UI and the
  worker disagreed about what was running.
- The half-installed gate names EVERY missing member. Why: `smart_load_model` reads `config.yaml` and
  `model.<variant>.safetensors` in one pass, so blaming the first absent member pointed the user at the wrong file
  when the weights never landed; the message must name what has to be re-downloaded.
- PIL usage follows upstream's own shape (`Image.open(path)` then `.convert("RGBA")`, handle closed explicitly)
  instead of a `with` block. Why: the verified example does not use the context protocol, and a worker can be
  long-lived, so the handle is closed rather than left to the refcount.
- The RGB-without-alpha refusal stays. Why: upstream's auto-fix is `hy3dgen.rembg`, which drags onnxruntime in as a
  provisioned dependency; carrying it silently would change what the unified runner installs. Staying refused keeps
  the refusal honest and the dependency set explicit.
- Required `pypi_pins` for the hunyuan stack were extended from the upstream IMPORT GRAPH, not from a requirements
  file: diffusers==0.30.0, safetensors==0.4.4, pyyaml==6.0.2, tqdm==4.66.5, transformers==4.46.0 (models/conditioner.py
  imports the CLIP/DINOv2 encoders at module top), pymeshlab==2022.2.post3 (postprocessors.py, imported eagerly by
  shapegen/__init__.py). einops, opencv-python, omegaconf and pygltflib went to `optional_pypi_pins`. Why optional:
  they are named by upstream's requirements list but no verified eager import names them, and `optional_pypi_pins`
  failures only log `optional_dependency_skipped` (runtime_setup.py:892-907), so a package the shape route never
  reaches cannot stall provisioning.
- Versions come from upstream 2.1's `requirements.txt` because those pins are cut against the same torch 2.5.1+cu124
  build this profile uses. Why: it keeps a pinned resolution failure (fatal, `wheel_install_failed` at runtime_setup.py:882)
  from being a version guess.

### Findings (research, before any alternative fix)
- `Hunyuan3D-2.1` README: its shape code is the `hy3dshape` package (`from hy3dshape.pipelines import
  Hunyuan3DDiTFlowMatchingPipeline`, upstream usage needs `sys.path.insert(0, './hy3dshape')`) and its model zoo is
  `hunyuan3d-dit-v2-1` + `hunyuan3d-paintpbr-v2-1`. `Hunyuan3D-2` (2.0) is the `hy3dgen.shapegen` package this
  backend imports. `PROFILES["hunyuan"]["adapter"]` says `hunyuan3d-2.1`, so the provisioned adapter code and the
  worker's imports disagree -- queued as T-047f rather than decided here: catalog `hunyuan` = v2.1 weights
  (`tencent/Hunyuan3D-2.1`, `hunyuan3d-dit-v2-1`) and `hunyuan_mv` = v2.0 mv (`tencent/Hunyuan3D-2mv`,
  `hunyuan3d-dit-v2-mv`), so one profile carrying one adapter code cannot serve both identities, and splitting the
  stack is an install-path decision that needs the network to validate.
- `smart_load_model` downloads from the hub (`huggingface_hub.snapshot_download`) when the checkpoint directory is
  absent, so the gate that refuses an incomplete pin also prevents a covert hub download from inside a worker.
- `hy3dgen/shapegen/models/conditioner.py` carries `DinoImageEncoderMV` with `view_num=4`, which is the conditioning
  the `hunyuan3d-dit-v2-mv` pin exists for; the backend passes a list when more than one view is carried.

### Verification
- `python -m compileall -q sculptr tests` exit 0; `python -m unittest tests.test_hunyuan_geometry_backend -v` ->
  `Ran 11 tests in 0.040s` OK; full suite `python -m unittest discover -s tests -t tests -p "test_*.py"` ->
  `Ran 200 tests in 23.676s` `OK`, exit 0 (zero failing tests; the six hunyuan reds are gone). Commit `f9b0f6f`
  (3 files). `graphify update .` rebuilt 1448 nodes / 3978 edges / 61 communities (previous 1445 / 3975 / 61).

### Open questions
- T-047f adapter identity (above) blocks the first real generation run; decide before T-047e.
- T-047g: make the health probe verify the profile's own pinned set. Today `_SUPPORT_CODE` hardcodes numpy/PIL/trimesh/hub,
  so the six new pins install but are never proven present -- and the same probe already demands `huggingface_hub`
  for the hi3d stack, which never pinned it.
- Whether the pinned 2.0 DiT files carry the `vae.`-prefixed keys the default loading needs (carried from T-047c's
  forerunner); a missing `vae` section fails upstream the same way it fails here, so no fallback was added.

## 2026-11-21 (session 2026-11-21-7fqk, T-047e runtime-health remediation 21:55-22:57)

### Decisions

- 2026-11-21 The spconv health probe was corrected, not the pin (`ea817e7`). WHY: the evidence says the
  wheel is whole -- `spconv_cu124-2.3.7.dist-info/RECORD` (108 entries) owns `spconv/core_cc.cp310-win_amd64.pyd`,
  the compiled core. The earlier "no compiled core" reading came from a RECORD filter that tested
  `l.endswith(('.pyd','.dll','.so'))`, which matches nothing because RECORD lines end with
  `,<hash>,<mode>`. The probe asked `import spconv` (2.x exposes ConvAlgo/AlgoHint/core_cc/pytorch there)
  and read `.feats`; 2.3.7 renamed the buffer to `features` and exports the API under `spconv.pytorch`.
- 2026-11-21 The probe now runs REAL CUDA sparse convolutions: SubMConv3d forward (16,16), SparseConv3d
  (16,16) paired with SparseInverseConv3d (16,8), and `out.dense()` ([1,16,6,6,6]). WHY the pairing: 2.3.7
  raises `AssertionError: inverse conv can only be used with standard conv and pool ops.` at
  spconv/pytorch/conv.py:350 when an inverse consumes a SubMConv3d output, so SubMConv3d stays forward-only.
- 2026-11-21 `_probe_environment()` adds PATH for probe children only (`ea817e7`). WHY: `pymeshlab/__init__.py`
  line 9 does `os.environ['PATH'] = this_path + os.pathsep + os.environ['PATH']`, so under the strict child
  environment it raised `KeyError: 'PATH'` at import -- reached eagerly from `hy3dshape/__init__.py:16` ->
  `postprocessors.py:20` (same in `hy3dgen/shapegen`) -- which killed both adapter import checks before any
  of our code ran. PATH is the only variable that import needs; PYTHONHOME/PYTHONPATH/VIRTUAL_ENV stay out
  because an inherited one would let a child resolve a torch build that is not the pinned one. Install steps
  keep the stricter `_child_environment` (uv is invoked by absolute path and was proved without PATH).
- 2026-11-21 scikit-image==0.25.2 pinned for hunyuan only, AFTER verification (`10c4e16`). Measured order:
  uv installed it into the EXISTING hunyuan env (exit 0; transitives imageio 2.38.0, lazy_loader 0.6,
  scipy 1.15.3, tifffile 2025.5.10; `scikit_image-0.25.2.dist-info`, `skimage`, scipy cp310 win_amd64 wheel
  present) and only then did `hy3dshape.pipelines` and `hy3dgen.shapegen.__init__` import with resolved
  files. hi3d gets no scikit-image pin: its archive is unpack-only and declares no import contract, so
  nothing here proves it needs one, even though `hi3dgen/representations/mesh/cube2mesh.py:39` has
  `from skimage import measure`.
- 2026-11-21 nvidia-ml-py re-pinned to 13.615.71 (current), optional in both profiles. WHY: the index offers
  no 12.560.0 at all -- uv says `No solution found when resolving dependencies … there is no version of
  nvidia-ml-py==12.560.0`; 13.615.71 resolved and installed into the cp310 hi3d env (exit 0, pynvml.py
  present). A missing monitor binding is reported as a note, never a readiness blocker.
- 2026-11-21 Artifact reuse across a moved identity needs NO new work: `journal_entries` (runtime.py:271)
  carries artifact fields only, so a PyPI pin change leaves `t-cd8d884f0db763d54b2187018255b390` unchanged;
  and where an identity does move, `hub.download` already re-hashes a complete staged copy against the
  pinned digest (`stage_reuse` at hub.py:495 only on a match, `staged_identity_unproven` otherwise) and
  `_final_matches`/`file_reuse` (hub.py:1251, `file_digest` at 1262, `has_trustworthy_digest` at
  transfers.py:852) re-hash a final file. With no digest pinned nothing is credited. No partial byte reused.

### Gotchas

- 2026-11-21 `SparseConvTensor` has no `is_subm` attribute and `SubMConv3d` output cannot feed
  `SparseInverseConv3d`; the probe's inspection readouts that guessed those crashed and were dropped.
- 2026-11-21 `runner/state.json` healthy verdicts came from `installer.health()` (the recheck path writes
  STATE_FILE at runtime_setup.py:1747); that file stores per-profile healthy/failed and weights_downloaded,
  so an "all profiles healthy" reading is computed by the reader, not a key inside it. A driver whose
  client lifetime is short never sees a provisioning job reach `completed`; those jobs end
  `paused interrupted engine_interrupted`.
- 2026-11-21 Transfer completion is not derivable from the job: the record keeps
  `completed_bytes 2 942 941 239 / total_bytes 5 519 090 195` while all 12 files read `verified: true` --
  reused files never advance the counter (see todos item 9).
- 2026-11-21 The xformers probe still prints `ModuleNotFoundError: No module named 'triton'` on stderr
  (Windows fallback path) yet answers attention on CUDA and exits 0; noise, not a refusal.

### Next

1. Close item 9 with the smallest sound change (advance `completed_bytes` on `stage_reuse`/`file_reuse`
   in `engine/hub.py`, or derive completion from the verified file set), then expect a provisioning job to
   reach `completed` without fetching bytes.
2. Only then CUDA inference (not started; no weights loaded).

## 2026-11-22 (session 2026-11-22-k3vq, T-047e transfer-completion bookkeeping 10:07-10:38)

### Decisions

- 2026-11-22 Credit is the sum of per-file offsets, so a completed file must carry its pinned OFFSET;
  the fix writes that offset at the site that proved the bytes, never at a counting site, and never a
  tally. WHY: offsets are the only quantity `completed_bytes` is built from (transfers.py:606/665/685/692),
  an offset for a path can be written twice without double counting, and a reuse path that moves no byte
  has nothing else to report. Digest gate kept exactly as it was: `_credit_proven_file` returns when the
  pin carries neither sha256 nor git_sha1, and `RunnerInstaller._credit` returns when `sha256` is None,
  so a copy of an announced length still earns no credit and is transferred again.
- 2026-11-22 Completion is read from the JOURNAL, not from the disk and not from a byte comparison alone:
  `_close_transfer` requires, per entry, `verified` AND `offset >= size` AND a pinned sha256, otherwise it
  leaves the record exactly as it was. WHY: `verified` is the only claim a digest made, size alone proves
  completeness, and a record closed on a length match would retire bytes whose identity was never proven.
- 2026-11-22 The transfer's terminal state is `installed` (transfers.py INSTALLED); the per-profile
  health verdicts stay in the health report and in `runner/state.json`. WHY: complete bytes and a working
  environment are two separate claims; conflating them advertises support the probes refused.
- 2026-11-22 `daemon._runtime` now closes a healthy provisioning job as `completed` with the journal's
  counts. WHY: with no closing write the job kept the phase of the last progress report, so a stopped
  engine read a finished transaction as an interrupted one, and the runner card had nothing to read back.

### Gotchas

- 2026-11-22 `mark_file` is the writer that may RAISE an offset (it applies whatever the caller claims);
  `checkpoint` is the only writer allowed to LOWER one, so credit goes through `mark_file` guarded by
  `existing offset >= size`. Reaching for `checkpoint` would have silently refused the whole reconciliation.
- 2026-11-22 The runner channel never reaches hub.py's `file_reuse` branch: its analogue is
  `provision`'s idempotent start (runtime_setup.py:822) plus `_promote`, so the credit needs a site on
  each channel. Two sites, one rule.
- 2026-11-22 The interrupted runner jobs of 2026-11-21 are engine lifecycle, not bookkeeping: all six read
  `paused/interrupted/engine_interrupted` with `Engine stopped (bridge_stop)`; a short-lived driver client
  ends the transaction, and the new job-closing write is what lets a healthy run reach `completed` before
  the client stops.
- 2026-11-22 Suite: 284 tests OK (was 274). The new cases are hermetic canned transports and prove NONE
  of the live evidence; the live passes are stated separately, with sessions and job ids.

### Next

1. CUDA inference remains NOT STARTED: no weights loaded, no generation claimed.
2. The four findings of todos item 11 stay reported, not patched (orphan record, `_record_pause` record
   choice, zero-count progress reports, bridge `resume_transfer` Unknown model: runner).

## 2026-11-22 (session 2026-11-22-w7p4, T-047h first real 2.1 CUDA inference 15:00-15:56)

### Decisions

- 2026-11-22 The worker launcher takes the argument it DECLARES (`--environment`), not the one it reads
  (`arguments.env`). WHY: the engine passes `--environment` (daemon.py:1691) and the parser declares it
  (inference_runner.py:218); the mismatch crashed every worker with AttributeError before a state file
  existed, so the engine could only record `backend_failed` with nothing to show.
- 2026-11-22 Checkpoint discovery ignores candidates under a `*.partial` staging tree and prefers a
  candidate whose members are all present; a half-installed pin still refuses naming every absent member.
  WHY: the models root legitimately holds `<model_id>.partial` trees whose members carry FINAL names and
  truncated bytes, and `dict(_scan_names(...))` kept the LAST hit -- a staging tree outranked the installed
  pair and demanded members that never existed there. Name-only completeness is the same gate hub.check_model
  applies before digesting; nothing about a pin's identity got weaker.
- 2026-11-22 `_forward_runtime_state` stops passing a percent the writer cannot carry. WHY: `JobStateWriter.update`
  has no percent parameter and `make_state` derives percent from byte counts, so the call raised TypeError and
  the engine recorded `engine_error` OVER the worker's real state -- the failure that was supposed to be reported
  got hidden. There is no test coverage of `JobStateWriter` anywhere, which is why this was live-only.
- 2026-11-22 `timm==1.0.31` is pinned for the hunyuan profile. WHY: the first live 2.1 shape run died
  `ModuleNotFoundError: No module named 'timm'` at `hy3dshape/models/denoisers/moe_layers.py:19`
  (`from timm.models.vision_transformer import PatchEmbed, Attention, Mlp`), reached only when the DiT
  denoiser is CONSTRUCTED -- the 2026-11-21 pin pass walked the import graph and never built one, so a
  clean-importing pin set still could not run. Upstream's hy3dshape/requirements.txt at 82920d6 names no
  timm line at all, so there is no upstream version to copy: PyPI's newest (1.0.31, requires_python >=3.10)
  is pinned for cp310. No other pin touched.
- 2026-11-22 Timings and CUDA peaks come from the SAME launcher entry point run in-process
  (`inference_runner.run` inside the provisioned env), labelled instrumented. WHY: an inference implementation
  of my own would not be the shipped path; the launcher's own `run()` is the shipped path, and only observation
  (peak stats, phase timeline) was added around it.

### Gotchas

- 2026-11-22 `_scan_names` walks the models root with no exclusion for transfer staging trees; today's
  leftovers (`hunyuan.partial/`, `hunyuan_mv.partial/`, `hi3d.partial/`, `texture.partial/`) are legitimate
  store contents, so discovery must tolerate them rather than treat them as evidence.
- 2026-11-22 A pin change moves the RUNNER transfer identity: `journal_entries` entries feed `transfer_id`,
  so provisioning opened a new record (`t-4cd38612...`, 7 entries, 2 810 739 262 B) that transferred that
  profile's artifacts from zero while the previous identity (`t-cd8d884f...`, 12/12 credited, 5 519 090 195 B)
  stayed installed and untouched on disk. The venv itself was reused, not rebuilt
  ("Reusing the Hunyuan3D geometry worker environment"). Reported, not patched: the new record could have
  credited the bytes already installed and proved.
- 2026-11-22 This card is not free: a foreign CUDA context (Strata, PID 11684) holds 14 204 of 16 384 MiB.
  The engine run still completed (driver peak 16 030 MiB) because the two contexts coexisted; the instrumented
  pass paid the contention -- 596.3 s wall against the engine run's 146.2 s. Nothing was killed; freeing the
  card is a human decision.
- 2026-11-22 Two GLBs of 5 106 072 bytes sit in the run's output directory (the engine's `<job_id>.glb` and
  the instrumented run's `t047h-metrics.glb`); identical size at the same seed is a determinism signal, not
  a claim that the bytes match.

### Next

1. Blender integration: drive the same generate action from the add-on's generate panel payload
   (operators.py:677) instead of a driver, then import the GLB in Blender and check axis/unit handoff.
2. Still NOT started: Hi3D `enhance_detail`, texture stages (`hunyuan3d-paintpbr-v2-1`, `trellis-normal-v0-1`,
   `yoso-normal-v1-8-1` on disk but unused).
3. Reported, deliberately unpatched: bridge `resume_transfer` -> `Unknown model: runner` (catalog.py:226);
   orphan `t-21256f87...` resume_stalled; `_record_pause`'s record choice; zero-count progress reports;
   and now provisioning re-fetching instead of crediting for a changed pin identity.
4. Hermetic suite (289) proves NONE of the live evidence above; live passes are stated with sessions and job ids.

## 2026-11-22 23:45 -- T-048 decisions, gotchas, dead ends (session m5tz)

Decisions (with the why):
1. Storage answer is TWO questions, not one: "how much does SculptR own" (categories derived from ownership
   rules, one inode credited once) and "how full is the volume" (shutil capacity). The 94.2 GB figure was the
   naive tree sum of the models root, which is neither; `sculptr/engine/storage.py` is the module that states
   both, and `system.py` only reports it.
2. Cleanup ownership is DERIVED, never a filename list: a file is SculptR-owned only if its path lands in a
   category whose rule names this add-on's manifest/staging/journal layout, and disposable only if its
   transfer is conclusively inactive, unreferenced by any non-superseded record, and past the write window.
   Automatic tier = that evidence only; everything weaker (size-equal `.staged`, uv cache, unpacked staging)
   is manual and needs preview + the user's confirmation, enforced at the protocol wire
   (`user_confirmed is True`, else `manual_cleanup_unconfirmed`).
3. Hardlink identity MUST use `os.stat(path)`, not `DirEntry.stat()`: on this NTFS root the DirEntry form
   returns `st_ino = 0`/`st_dev = 0` for every entry (proved live), which invents 80 754 "shared pairs".
   `st_nlink` histogram on the live root: {1: 3955, 2: 46}.
4. Transfer staleness compares IDENTITY PER PAYLOAD, not a transfer-id digest and not a manifest-version
   equality: the record's own manifest spelling (intent `pinned` first, then state `manifest`, then committed
   payload paths) against the current pins by path + digest + length, with the pinned aggregate total as the
   second spelling for when the intent that named the digests is gone. A manifest that only omits projection
   keys stays resumable; a strict id-equality rule broke
   `test_a_manifest_without_profile_names_still_provisions_the_pinned_workers` (IndexError on `swept.commands[0]`)
   and that rule was abandoned.
5. Artifact `label`/`purpose` live on `_artifact`, deliberately OUTSIDE `journal_entries`, because that
   projection is the transfer identity; adding text there would move every transfer id and re-fetch 5.26 GB.
   `runtime.artifact_plan` is the install-order projection and is NOT used for identity.
6. The UI is a projection, never a state: `_runner_view(context)` builds one dict of slots,
   `_draw_runner_card` draws fixed slots only. Card geometry must not change across status transitions.
   A terminal job is never the card's current state (`_runner_job` refuses it; history belongs to Diagnostics).
7. The runner install lock is reclaimed, not respected forever: `process_alive(holder)` decides; a dead holder
   is unlinked (log `runtime_lock_reclaimed`), a live holder makes the request wait (`runner_command_deferred`,
   `RUNNER_LOCK_DEFER_SECONDS` = 15 s env-tunable) rather than being refused with a suppressed message. The
   string "Another runner install is already running" no longer exists in the repo.

Gotchas:
- `merged_records` carries `pinned` (the intent manifest) + `files` (the state payloads) and NO `manifest` key;
  reading only `manifest` silently disables staleness detection (probe showed `manifest_entries: 0` for all 9
  live records).
- `transfer_inactive` must decide by the record's STATE (or `intent_request == "discarded"`); keying on
  `intent_request == "requested"` returned False for installed transfers and produced zero cleanup candidates.
- `total_bytes` in the scan is the naive tree sum, kept only for audit comparison; `deduped_bytes` is the real
  figure and is what `system.py` reports as `used`. Category sums equal `deduped_bytes`, not `total_bytes`.
- Sandbox: piped stdio spawns fail EPERM; probe scripts need `sys.path.insert(0, ".")` and must print with
  `Write-Host`; scratch lives in gitignored `unsloth-tmp/`.
- Two panel tests named the removed drawer (`_draw_transfer_rows`); restating them to the one-card rule kept
  them stronger, and `test_ui_panel_sections.py` needed no change.

Dead ends (do not retry):
- Whole-store "usage by walking the folder" cannot separate SculptR's bytes from a user's files in the same root.
- Comparing transfer ids to decide staleness (breaks projection-key evolution).
- Reusing completed jobs as the runner's current state (contradicts a fresh install).
- Deleting `.staged`/uv-cache automatically (no digest proof that the bytes are duplicate -> lies about savings).


## 2026-11-23 00:31 -- T-048 layout-slot decisions (session m5tz, continued)

Decisions (why):
- A conditional row is a bug when it marks a STATUS transition: fold the information
  into a fixed slot instead. Heartbeat joins the engine status row
  (`Engine running (pid 4242) · Heartbeat 3s`); the recorded death joins the notice
  slot; the notice row is drawn every frame with `NOTICE_SLOT` when empty. WHY: the
  old `_draw_engine_failure` box appeared only while a death was recorded, so the
  whole Folder section grew and slid the Change Folder / Open in Explorer buttons down
  -- and it restated the engine's state a second time, which can disagree with the
  status row. One state, one place, no reflow.
- `_runner_view` states a bar in EVERY branch (0.0 not-downloaded / platform with no
  pinned manifest, 1.0 installed) and `_draw_runner_card` draws it unconditionally.
  WHY: a progress row that exists only while bytes are in flight moved the button row
  between redraws -- found by `tests/test_ui_card_geometry.py`, not by hand.
- The geometry a test may assert is the VERTICAL units (box / row / actions row /
  progress). Buttons inside one actions row may swap labels and re-widen: column count
  changes widths, never rows. WHY: the requirement forbids new vertical blocks and
  demands controls swap in existing positions; forcing a constant button count would
  add dead slots with no stated reason, which the UI-truth rule and existing tests
  forbid. Stated as a limitation instead of papered over.
- The engine's Recover/Start stays reachable when stopped (`enabled = not alive`), so
  deleting the failure box's duplicate Recover/Diagnostics buttons lost no capability.

Gotchas:
- `ui.set_engine_notice` calls `_tag_view3d_redraw()`, which reads `bpy.context`; a
  test stub must set `bpy.context = SimpleNamespace(window_manager=None)` or a notice
  call raises AttributeError.
- A recording layout must let `alert`/`enabled` be plain settable attributes, not
  properties, and must return a fresh object from `operator()` whose attributes the
  drawer assigns.
- `Recorder.label` must record the TEXT (not just the kind) to assert "this fact is
  stated exactly once".

Test evidence: `tests/test_ui_card_geometry.py` (5 cases) drives the real drawers
through a recording layout; batch Blender 5.2 registration after the surgery reads
`classes: 31 panels_in_ui: 8 failures: 0`.


## 2026-11-23 00:37 -- T-048 cleanup race + test coverage map (session m5tz)

- Decision: cleanup distinguishes "already gone" from "could not remove". A candidate that vanished between the
  plan and the apply (second engine, or a manual click during a startup pass) logs `storage_cleanup_race_lost`,
  claims no bytes and no error; only a real OSError records a failure and leaves the file. `unlink()` stays strict,
  never `missing_ok=True`. WHY: two owners may plan the same abandoned file; whoever loses must not count those
  bytes a second time and must not print a failure the user cannot act on. Proven by
  `test_a_file_another_owner_already_took_is_not_counted_or_reported_as_failure`.
- Gotcha: the live startup probe writes its own log line into `engine.log`, so `sculptr_bytes` read back after a
  pass is 176 B larger than the previous run (56 454 731 080 vs 56 454 730 904). Not drift: the log is inside the
  scanned tree (`logs` category).
- Coverage map for the objective's ten behaviours (where the proof lives, so a later session does not re-hunt):
  1 pause/resume/retry works -> `tests/test_ui_transfer_controls.py` (controls on the card),
  `tests/test_engine_runner_resume.py` (offsets carried, resume routes by channel), Blender GUI = manual.
  2 HTTP partial semantics (range served/ignored, If-Range validator, 416) -> `tests/test_hub_transfer.py`
  (`test_a_range_the_server_did_not_serve_is_rejected`, `test_server_that_ignores_ranges_forces_an_explained_clean_restart`,
  `test_416_never_deletes_saved_bytes`), `tests/test_engine_recovery.py` (validator re-offered).
  3 never appending a full response to a partial + quarantine of unverifiable prefixes ->
  `tests/test_hub_transfer.py`, `tests/test_hub_manifest.py`, `tests/test_hub_staged_identity.py`.
  4 bounded retries / stall with an actionable error -> `tests/test_engine_runner_resume.py`
  (`RESUME_STALL_ATTEMPTS`, `resume_stalled`, wait window, progress clears the budget).
  5 restart reconciliation of persisted jobs with real files -> `tests/test_engine_recovery.py`,
  `tests/test_engine_runner_resume.py`, `tests/test_journal_migration.py`.
  6 coalescing duplicates, distinct artifacts distinct, concurrency-safe installs ->
  `tests/test_download_architecture_recovery.py` (lock reclaim/defer, profile identity) + T-048c5 race case.
  7 stable artifact identity + human-readable text -> `tests/test_runtime_manifest.py`, `runtime.py::artifact_plan`.
  8 storage accounting + safe idempotent cleanup -> `tests/test_download_architecture_recovery.py`,
  live pass over the real root (log line quoted in the session log).
  9 one card per model + exactly one Runner card + bounded rows -> `tests/test_ui_card_geometry.py` (5 cases),
  `tests/test_ui_transfer_controls.py`, `tests/test_ui_reason_slots.py`, `tests/test_ui_panel_sections.py`.
  10 persistent state vs presentation -> `tests/test_runtime_progress.py` (persisted runtime state stays honest),
  `tests/test_health_probe_honesty.py`, `tests/test_download_architecture_recovery.py` (identity rules).
  Still manual only (Blender GUI): drawn rows, pause/resume/retry presses on a live transfer, cleanup preview +
  confirm in the panel.


## 2026-11-23 00:52 -- T-048c6 persisted state vs real files (session m5tz)

Decision: the engine reconciles `installed` journals against the disk at startup (`_reconcile_installed_payloads`,
before the cleanup plan). An `installed` record whose credited payload is absent or the wrong size becomes `failed`
with `error_code="payload_missing"` and a message naming Retry; the runner channel and superseded records are skipped;
nothing is re-fetched. WHY: a journal that claims installed bytes that are gone is the one state that lets the card
say "Installed" with nothing behind it and offer nothing to press; state must agree with the disk before
presentation, and before cleanup decides what a store's state is. Proven both directions: missing bytes flip the
record, healthy bytes produce NO event and stay `installed`.

Gotchas:
- `TransferStateJournal.mark_file(record, path, **changes)` RETURNS the updated record. Call it unassigned and then
  `finish(record, ...)` and the journal is rewritten from a STALE in-memory record, losing the flags you just set.
  Same shape for `update`. Assign the return value every time.
- `pinned_from_catalog(CATALOG[model_id])` spells model rules as `{path, sha256}` nested under repository entries;
  hermetic fixtures must write their payload files AT the rule path (`root / rule["path"]`) or `superseded()` calls
  the record history and the reconciliation quietly skips it.

Live fact: the live models root has zero installed-but-missing payloads (`probe_reconcile_live.py` prints `events: []`),
so the reconciliation never rewrote a healthy record there. The texture record's `Notice.txt` at offset 0 and the bare
`slat_dec_mesh_swin8_B_64l8m256c_fp16.safetensors` inside `hi3d.partial` stay OBSERVED, not proven.


## 2026-11-23 00:57 -- T-048c7 card follows the reconciled truth (session m5tz)

- Decision: the card's buttons are a projection of the RECORD, so a reconciled record must change them. Proven by
  `tests/test_ui_installed_truth.py`: `failed` + `payload_missing` offers Retry (never the disabled "Installed"),
  prints the engine's own message; `installed` keeps the disabled "Installed", states `on disk` on a full bar, and
  is never offered Retry. WHY: the whole objective separates persistent state from presentation, and "no
  contradictory states" only holds if the controls follow the reconciliation, not the old claim.
- Gotcha: a recorder that must capture the drawer's `operator.action = "retry"` needs an object overriding
  `__setattr__`. A class cannot also keep its recorder handle: the constructor's `self.rows = rows` is itself
  intercepted by that `__setattr__`. Build the object inside a closure that already holds the rows list
  (`def _press(rows): class Press: def __setattr__(...): rows.append(...)`).
- Test reading: `Recorder.operator` must return a FRESH handle per call, since one Blender row configures several
  operators; the last one's sets are not the first one's action.


## 2026-11-23 01:00 -- T-048c8 headless Blender cannot be made to draw the panel (session m5tz)

- Dead end, recorded to stop re-hunting: a WINDOWED Blender 5.2 launched detached (`--python`, no `-b`) registers the
  panels and reports no failures, but calls ZERO panel `draw` functions while the app idles waiting for input. Blender
  5.2 has no headless redraw request: `bpy.context.request_redraw` absent; of the window manager's 119 attributes none
  is a redraw/request/dirty entry point (`preview*`, `invoke_*`, `event_timer_*`, `draw_cursor_*` are the near misses);
  `scene.frame_set` does not dirty the side bar. So drawn rows / live button presses / cleanup confirm stay HUMAN steps.
- Gotcha: to wrap a Panel's `draw` for such a probe, assign a PLAIN function to the class attribute. `types.MethodType`
  fails at `register_class` with `expected Panel ... class "draw" attribute to be a function, not a method`.
- Accurate enable step for any manual checklist: enabling the add-on runs `sculptr.register()` = property/operator/UI
  classes + `register_properties()` + `start_runtime_poll()` + deferred engine-bootstrap timer (`bpy.app.timers`,
  first_interval 1.0 s). A probe that only registers classes skips the poll + bootstrap, so it never refreshes
  `_SNAPSHOT` and the storage line reads "Calculating".


## 2026-11-23 01:16 -- T-048c9 model truth vs runner truth (session m5tz)

- Behaviour fact (real, not invented): `_runner_job` returns ACTIVE jobs from the scan, then falls through to
  `find_job(_SNAPSHOT, settings.runner_job_id)` result -- so a TERMINAL (failed) runner job is the Runner card's own
  ONLY through the saved `runner_job_id` route. A test that leaves `runner_job_id` empty sees the not-installed view,
  not the failure. Set it on the stub settings to exercise the failed branch.
- Test technique: the model card's `draw()` renders the Runner card in the SAME frame, after the per-model loop. Any
  whole-frame claim ("no install action recorded") is false by construction. Split the recorded rows at each `box`
  (`_card_slices`) and pin one slice per catalog model plus ONE Runner slice; scope wiring claims to the model slices.
- Wiring claims use the recorded `set` rows (`action`, `model_id`, `job_id`, `transfer_id`), not the operator name:
  the same operator id (`sculptr.runtime_action`) serves Cancel/Resume/Retry/Repair/Update/Uninstall, so the action
  value is what distinguishes them.
- Suite: `Ran 316 tests in 25.8s` `OK`; graph 1 892 nodes / 5 171 edges / 79 communities.


## 2026-11-23 01:22 -- T-048f completion report + test-restatement discipline (session m5tz)

- Discipline for restating a pre-existing test when a requirement legitimately changes its claim: show the diff and say
  why the new rule is stronger. `tests/test_ui_transfer_controls.py`: `test_downloads_section_offers_no_controls`
  required a read-only `Downloads (N)` report to exist (`assertIn('text=f"Downloads ({len(records)})"', source)`); this
  task removes that collection, so the case became `test_no_transfer_row_collection_survives` -- `rows == []` AND
  `assertNotIn("Downloads (", source)` -- which subsumes the old "no controls" pin and kills any renamed revival. The
  module's other three cases untouched. NEVER keep an old pin that contradicts the new requirement, and never weaken one
  to get green.
- Report practice: write the completion report into the session log (not only the chat) with MEASURED numbers, and re-measure
  before writing (drift note: engine.log grows while the engine runs, so a later `scan()` reads ~137 B more than the
  post-cleanup figure -- explain drift instead of pretending the numbers match).
- Facts to reuse without re-measuring: models root now total 56,568,386,369 B / owned 56,454,731,256 B / shared 113,655,113 B over 276 paths /
  foreign 0 / 9 journals; volume total 1,022,607,298,560 B / free 195,987,300,352 B; automatic plan 0 files, manual
  plan 38,768 files / 13,659,954,982 B. Before cleanup: 101,153,948,785 B (94.19 GiB) -> removed 7 files / 44,585,562,768 B.
- Deliverable location: `.handoff/log/2026-11-22-m5tz.md` -> "2026-11-23 01:22 T-048f -- COMPLETION REPORT" plus the
  "MANUAL BLENDER CHECKLIST (hand steps, exact)" six steps.


## 2026-11-23 01:31 -- T-048g live manual cleanup tier through the engine dispatcher (session m5tz)

- Technique that made the live manual tier observable: patch `daemon_module.JobStateWriter` with a FACTORY function
  (not a subclass) that keeps the real instance, wraps its `update` with a closure that appends `[args, kwargs]` to a
  tracker and then calls the ORIGINAL bound method -- no recursion, and `_run_job` picks the patched name up at line
  1488 because it is a module-level reference. Capture is the same answer the card would display.
- Live facts to reuse without re-measuring: manual preview over the live store answers
  `Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed` with `completed_bytes=0`; the diagnostics log
  gains `storage_cleanup_preview tier=manual files=38768 bytes=13659954982`; an unconfirmed manual apply is refused
  before the job runs (`CommandError: The manual tier needs the user's confirmation, not a job's`, 0.0 s, zero updates);
  the live scan is unchanged in every category count and in the plan (38,768 files) with only ~+100 B drift from the
  user's live engine appending `engine.log`.
- Cost fact for the UI: a manual plan scan of 38,768 files takes ~12 s -- far too slow per frame. The card pays none of
  it because `ResourceSampler._storage()` caches its report for 10 s and the card reads
  `storage["cleanup"]["manual_bytes"]`. Any future cleanup UI work must keep that boundary: preview happens on a press,
  never per draw.
- Scratch probes for live engine paths belong in `unsloth-tmp/` (gitignored), must `sys.path.insert(0, ".")`, must not
  pipe stdio, and must write their own session journal under the probe dir so the LIVE journals stay untouched.


## 2026-11-23 01:41 -- T-048h cleanup answer in the panel; hidden conditional row (session m5tz)

- Finding: a geometry claim that compares only a PREFIX of the vertical units ("up to the first actions row") hides
  growth AFTER the controls. `SCULPTR_PT_folder.draw` ended with `if busy: hint = layout.row()` -- a real new vertical
  block on every busy transition that no earlier test could see. Compare the WHOLE unit list idle-vs-busy
  (`assertEqual(busy_units, idle_units)`) when claiming a section does not move; restating my own claim this way is
  strictly stronger, and the pre-existing pins stayed green untouched.
- Pin-preservation rule when moving UI text: `tests/test_ui_notice_rows.py` requires the exact 65-char sentence to
  survive in `ui.py` and to be <= `MAX_LABEL_CHARS` (70); `tests/test_ui_transfer_controls.py` requires it as a string
  constant inside the change-button drawer with `has_active_jobs` gating. So the fix kept the sentence verbatim and
  changed WHERE it is drawn (always-present slot, `NOTICE_SLOT` when idle), never the sentence.
- New slot pattern: `_cleanup_report()` = newest TERMINAL `storage_cleanup` job message, whitespace-normalized,
  clipped to 70, empty while running; `_draw_storage_cleanup` = three always-present rows (answer / plan / action).
  The engine's sentence is the reader's echo of their press: `Cleanup would free 38768 file(s) (13659954982 bytes);
  nothing removed`. Limitation: it repeats the last answer until a new request supersedes it.
- Cost boundary again: a manual plan scan is ~12 s over 38,768 files -- it must never happen in a draw; the sampler
  caches 10 s and cleanup happens only on a press.
- Suite: `Ran 317 tests in 26.018s` `OK`.


## 2026-11-23 01:50 -- T-048i layout audit by AST (session m5tz)

- Technique that found a defect no state-pair test had: `unsloth-tmp/audit_layout_branch.py` parses `sculptr/ui.py` and
  lists every `layout.row()/box()/column()` created ONLY inside an `if`, per function. Testing two states proves
  equality for those two states; the AST audit names every site that CAN appear or disappear. Keep the script, re-run
  after any layout edit, and read the finding list instead of re-deriving it.
- Findings that were left ALONE on principle (scope discipline, recorded so nobody "fixes" them by reflex):
  `_draw_job_card` (the Cache / Generation / Enhancement utility job cards -- a saved job id for a one-shot user action,
  not a model download and not the runner transaction) and `SCULPTR_PT_image.draw` (the GENERATE tab's own panel).
  Both are outside the ten areas of this task. The model card's `actions.column()` calls inside ONE aligned actions row
  are allowed: the decision pins VERTICAL units, and buttons may swap/re-widen inside one actions row.
- Root panel pattern now: the error box and its label row are drawn every frame (`alert = bool(_RUNTIME_ERROR)`,
  `_RUNTIME_ERROR or NOTICE_SLOT`, `icon="ERROR"` only with an error). The Root panel is above every child panel, so
  growth there moves the whole sidebar.
- Suite `Ran 318 tests in 24.672s` `OK`; Blender batch `classes: 31 panels_in_ui: 8 failures: 0`; graph
  1 902 nodes / 5 184 edges / 86 communities.


## 2026-11-23 02:12 -- T-048k live card truth driven through the real bridge (session m5tz)

- Technique that found three live lies at once: drive the REAL read path over the user's store -- set
  `BridgeClient._model_root` directly, call only the pure read `_empty_snapshot()` (no engine start), then draw the
  Runner card with the stubbed-Blender Recorder reused from `tests/test_ui_card_geometry.py`
  (`importlib.import_module("tests.test_ui_card_geometry")` exports `ui`, `Recorder`, `_context`, `_words`, `_vertical`).
  Words/units printed this way are what Blender would receive. Scripts: `probe_live_card_truth.py`, `probe_live_runner_card.py`.
- Root-cause detector that cost one grep: a key the reader asks for that the writer never produces. `installed_at` had
  exactly 1 hit repo-wide (the reader `runtime.status`), `ready` had 0 producers -- so an installed runner could never
  read installed and the card pressed "Download & Install Runner" over 5.5 GB. Fix belongs at the WRITER
  (`RunnerInstaller._persist`, which runs only after every pinned artifact closed, `_close_transfer`, environments built,
  health checked): stamp `installed_at`, keep the first stamp, uninstall sets None. Reader stays honest: installed when
  the stamp exists OR the named interpreter is on disk.
- Identity rule (state before presentation, one authority): `bridge.py` imports
  `from .engine.storage import superseded as _transfer_superseded` and caches `_transfers_current` on the transfer-cache
  refresh (never per frame); the snapshot carries `current_transfer_ids`; `_models_from_jobs(jobs, transfers, current_ids)`
  skips (a) non-current transfer records and (b) TERMINAL jobs of a gone identity; `_transfers_by_model()` replaces the
  `{model_id: record}` comprehensions so `transfer_for_model` never lands on the last record; `ui_helpers.find_model_state`
  applies the same rule in its job-scan fallback. Live: 200 archived job states (141 `model_id == "runner"`, newest
  `failed` with `t-4cd38612` stamped LATER than the durable record) decided nothing on any card afterwards.
- Honest boundary: the ~180 junk job states (resume-bug leftovers + my earlier probes) stay in
  `<models>/.sculptr/jobs` as diagnostic history; cleanup must not delete journals. Probe side effect recorded: earlier
  probes ran with `models_directory = LIVE`, so their archive writes went into the user's store -- their SESSION journal
  was probe-scoped, the archive directory is shared. A live probe that touches the engine must expect archive writes.
- Suite `Ran 323 tests in 25.462s` `OK`; new test classes: `ModelRowTruth` (test_download_architecture_recovery),
  `InstalledClaim` (test_runtime_state), installed-runner case (test_ui_installed_truth).


## 2026-11-23 02:55 -- T-048m settled-transfer rule; live rows driven through the real merge (session m5tz)

- Probe shape that finds card lies without Blender: rebuild the rows the bridge merges TODAY -- `jobs_directory(LIVE).glob
  ("*.json")` + `BridgeClient._normalize_job` fed into `_models_from_jobs` / `ui._runner_job` -- and print what answers what
  (`probe_live_model_rows.py`, `probe_runner_job_source.py`). The live store said `runner: failed` on its model row and drew
  `Paused -- resume when ready` with Resume/Retry over 5,519,090,195 B of verified artifacts, while its durable transfer
  `t-cd8d884f...` said installed. Two contradiction classes, not one: superseded identities AND the CURRENT identity whose
  transaction has since settled.
- The rule that keeps state above presentation: the durable record wins when it says the transaction settled
  (`_SETTLED_TRANSFER_STATES = {"installed", DISCARDED_STATE}`, judged on `_reconciled_state` first because the engine's
  own reconciliation outranks a raw journal word). Bridge returns `(current, settled)` from one cache pass and caches
  `_transfers_settled`; `_models_from_jobs` replaces a TERMINAL row of that identity with the settled words
  (`_SETTLED_ROW_STATUS`: installed->installed, discarded->cancelled = the row vocabulary already used elsewhere). A row that
  is still MOVING (`retrying`/`verifying`) answers for itself -- silencing it would hide work the engine is doing now, and
  that asymmetry is exactly what the pinned test `test_work_that_can_still_advance_still_answers_the_card` protects.
- UI mirror: `_runner_job` gates every candidate through one `_answers()` predicate (runtime action + current identity +
  `paused` accepted only while `_runner_transaction_open()`), and the post-failure saved-job-id route became EXPLICIT
  (`if saved and _job_of_current_identity(saved) and _runner_transaction_open(): return saved`) instead of falling out of
  `return job or {}`.
- Leak lesson (why the first shape failed, `'Resume' unexpectedly found in ['Resume','Retry']`): `job = find_job(...)` then
  `return job or {}` returns a row that already failed the ACTIVE test -- an accidental route, invisible in review. Deleting
  it outright broke an honest pinned behaviour (after a failure the panel's Retry presses come from the saved row), so the
  fix made the route explicit and gated, and the log records the near-miss per the debugging law.
- Suite `Ran 325 tests in 25.454s` `OK`; `graphify update .` rerun after these bridge/ui edits.


## 2026-11-23 03:05 -- T-048n runner-artifact inventory in a text slot (session m5tz)

- Layout-law answer to "describe every runner artifact": the card already has four fixed text slots, so the inventory joined a
  slot instead of adding rows. `ui._runner_inventory_text()` = count of the pinned plan entries credited `installed` in the
  durable record's `files`, joined with the record's pinned `total_bytes`. Live: `Runner version runner-1-2026-11 · 12 pinned
  artifacts verified · 5.14 GB`, units still 7 (`box,row,row,row,row,progress,actions`). A row per artifact would grow with the
  plan and is the shape the audit forbids.
- Honesty rule worth reusing: derive the claim from what the record credits, never from the plan alone. A record with no `files`
  states bytes only -- no "n of N"; a record crediting every plan entry states `N pinned artifacts verified`. The full
  per-artifact sentence (what it is / why provisioning needs it / which environment it serves) is pinned in `runtime_manifest`
  and reachable in diagnostics; repeating it four times on the card is noise the brief's compactness criterion rejects.
- Shared accessor: `_runner_current_record()` (the current durable runner record from `transfers_by_model`) now feeds both
  `_runner_artifact` and `_runner_inventory_text`, so the card reads one record and cannot disagree with itself. Consequence
  worth remembering: tests that drive the card must set `transfers_by_model`, which is what the bridge produces -- a snapshot
  without it means "no record knowledge", not "no runner".
- Suite `Ran 326 tests in 25.468s` `OK` exit 0 (module `test_ui_installed_truth` 8 OK / 0.047 s); real Blender 5.2 batch
  `classes: 31 panels_in_ui: 8 failures: 0`. Files: `sculptr/ui.py`, `tests/test_ui_installed_truth.py`.


## 2026-11-23 03:15 -- T-048o cleanup answer slot made honest (label + date + readable numbers)

- Live drive of the real merge found the storage area lying like the Runner card had: the answer slot quoted an earlier
  session's preview job verbatim (`Cleanup would free 38768 file(s) (13659954982 bytes); nothing removed`) with no label and
  no date, while the live plan row beneath it was blank until the sampler measured. Pattern to reuse: a UI slot that shows a
  HISTORY row must say it is history -- label the sentence with what it answers and stamp when the engine wrote it.
- Numbers come from the job row's own fields (`completed_bytes`, `total_bytes` + `phase` written by `daemon._storage_cleanup`),
  never from parsing the engine's sentence: `preview` -> reclaimable from `total_bytes`; `applied` -> `X freed` when the
  removed bytes reach the plan, otherwise `X of Y freed`. A partial cleanup stated as a whole one is the lie this rule kills.
  `format_bytes` prints one decimal (`12.7 GB`, not `12.72 GB`) -- verified before writing the assertion, which is how the
  first FAIL (`'12.72 GB' not found`) turned into a correct test instead of a guess.
- `tests/test_ui_card_geometry.py` was strengthened, not weakened: units equal across idle/completed/applied/running, answer
  stated exactly once, nothing stated while running or idle, `Last cleanup:` present, no raw `13659954982` anywhere. Module
  7 OK / 0.030 s; suite `Ran 326 tests in 26.661s` `OK` exit 0.
- Boundary that keeps the two layers consistent: the engine writes the verbatim machine sentence into the job state and
  `engine.log`; the card renders the human version of the same numbers. Neither re-measures the other.


## 2026-11-23 03:20 -- T-048p storage line: capacity answered without an engine, ownership never invented

- Live drive of `BridgeClient._empty_snapshot()` over the user's store exposed a whole class of lie: `Calculating SculptR
  storage...` printed in every idle session. Pattern: a placeholder that implies ongoing work must only print while work
  runs; else state the truth (`not measured yet`) and answer whatever half IS knowable.
- Fact layering that keeps the two questions standing in every state: the volume capacity is an OS fact (`shutil.disk_usage`,
  microseconds) so the bridge answers it always; the owned bytes are a tree measurement only an engine session performs, so
  they stay `None` until measured. Merge rule that made this safe: spread `_volume_bytes(root)` AFTER the None defaults in
  both fallback dicts, so a known key overrides only its own missing slot and an unreadable volume keeps `None` (no zeros).
- `storage_label` four states: owned+capacity measured -> `SculptR storage 52.6 GB · volume 952.4 GB · 182.3 GB free`;
  unmeasured store -> `Volume 952.4 GB · 182.3 GB free · SculptR storage not measured yet`; pre-split engine ->
  `SculptR folder ... · volume ...`; nothing known -> `SculptR storage not measured yet`. The word `Calculating` was
  removed, not softened.
- Test area with NO prior coverage: the disk split. `tests/test_ui_storage_words.py` (5 cases) pins ownership first,
  capacity separate, a folder-only number never wearing the owned label, the no-session snapshot equal to
  `shutil.disk_usage` of that very directory with `sculptr_bytes is None` (inventing ownership is the trap this kills), and
  the honest unknown sentence. Fixture sizes checked through `format_bytes` first (one decimal -> `177.0 GB`).
- Suite: 5 OK / 0.003 s module; whole `Ran 331 tests in 25.833s` `OK` exit 0, zero failures/skips (326 -> 331).
  Files: `sculptr/bridge.py`, `sculptr/ui_helpers.py`, new `tests/test_ui_storage_words.py`.
- Boundary kept: the bridge answers ONLY the OS capacity; no tree scan ever runs on the UI's hot path, and the engine's
  sampler stays the only source of owned bytes.


## 2026-11-23 03:28 -- T-048q the manual cleanup tier planned bytes and never removed them (silent no-op root-caused)

- THE LIE: `apply_cleanup` filtered `tier != "automatic"` while `Clean up now` requests the manual tier. Live manual plan
  38,768 files / 13.66 GB -> the button removed nothing, the card had promised those bytes, and its answer said
  `Cleanup removed 0 file(s)`. Pattern to keep: a PLAN layer and an APPLY layer must share the same tier vocabulary, and a
  skipped tier is a silent no-op that both the promise and the report disagree with.
- FIX SHAPE: `apply_cleanup(..., tiers=("automatic",))` -- the tier the caller may act on is the caller's decision, not a
  guess inside the shared helper; the default preserved every existing caller (startup pass, existing apply tests) untouched,
  which is why the change stayed scoped instead of rewriting the cleanup engine.
- Confirmation chain that keeps the manual tier safe three times over: `protocol._validate_storage` refuses a manual apply
  without `user_confirmed is True`; the card asks the user before sending; the engine still needs `confirm`.
- New coverage: (a) installed pinned final with an OLD mtime + same-size `.staged` duplicate -> the manual plan names only
  the duplicate, an ungranted apply removes 0 and leaves it, the granted apply removes exactly 1/4096 B and the final
  survives (kills any age-keyed rule); (b) `ManualCleanupAct` drives the real `EngineDaemon._storage_cleanup` -- preview
  event with bytes and both files intact, applied event files=1 bytes=4096 with the duplicate gone and the final intact,
  and the same request twice -> exactly one applied event (idempotence).
- Fixture trap that produced the first FAIL: an unpinned final path classifies `foreign`, and `foreign` can never be a
  duplicate of an installed artifact. Pinned spellings must come from `CATALOG` rule paths
  (`hunyuan3d-dit-v2-1/model.fp16.ckpt`), not from invented ones.
- Suite: module 24 OK / 0.676 s; whole `Ran 335 tests in 25.880s` `OK` exit 0, zero failures/skips (331 -> 335).
  Files: `sculptr/engine/storage.py`, `sculptr/engine/daemon.py`, `tests/test_download_architecture_recovery.py`.
- Not run on the user's store: applying the live 13.66 GB manual plan would delete their rebuildable files and needs their
  own click; left as the in-app manual step.


## 2026-11-23 03:40 -- T-048r a retired transfer identity held the Folder gate busy with no way out

- LIVE SHAPE (`probe_live_busy_gate.py`, user's store: 200 archived job states + 9 durable records): `has_active_jobs`
  returned True with zero jobs in progress. Sole driver: `transfer_busy` on a `retrying` record whose transfer_id was
  not among the 5 current ids -- an identity the pins had replaced. Consequence on the panel: "Download running..." hint
  forever, Change Folder greyed, and NO card able to pause or cancel that identity -> dead end for the user.
- ROOT PATTERN: layers must share ONE identity authority. The cards used `storage.superseded`, the gate did not; a
  gate that can only be cleared by a control the cards refuse to draw is unsolvable by construction.
- FIX SHAPE THAT KEEPS DIAGNOSTICS: stamp rather than filter. `transfer_records()` adds `superseded` to each record
  COPY (id not among the current ids `_current_transfer_ids` already computed); the record still lives in `transfers`
  for diagnostics. `transfer_busy` treats the stamp as fact and keeps the old conservative reading when the key is
  absent -- so hand-built snapshots and every other caller keep their behaviour, and the change stays one predicate.
- The asymmetric rule survived the change and is now pinned by tests: a CURRENT `retrying` record still holds the
  gate (silencing work the engine is doing now would hide progress), only a retired identity is history.
- Tests in the module that owns the boolean (`tests/test_ui_folder_busy_gate.py` 5 -> 8 cases): live shape frees the
  gate; current identity still holds it; no-knowledge record keeps the busy reading. Suite 338 OK `Ran 338 tests
  in 25.826s` exit 0 zero failures/skips (335 -> 338). Files: `sculptr/bridge.py`, `sculptr/ui_helpers.py`,
  `tests/test_ui_folder_busy_gate.py`. Live re-read after: `gate_says_busy: false`, `in_progress_jobs: []`,
  `busy_transfers: []` -> Change Folder usable, hint slot empty.


## 2026-11-23 03:45 -- T-048s ten-area coverage map written into HANDOFF; live regression check of the identity stamp

- REGRESSION EVIDENCE FOR T-048r (no new defect, recorded as proof): with the stamped `superseded` records the live store
  still reads -- model rows hunyuan `installed`/"Installed", runner `installed`/"Runner artifacts verified against their
  pins", `contradictions: {}`; Runner card `Installed` + `Runner version runner-1-2026-11 · 12 pinned artifacts verified ·
  5.14 GB` + `2 of 2 workers healthy` + bar 1.0 + Repair/Update/Uninstall, units `['box','row','row','row','row','progress','actions']`,
  reading the CURRENT runner id `t-cd8d884f0db763d54b2187018255b390`. The stamp names retired records; it changes no card.
- COVERAGE MAP (the report item "meaningful tests for the ten listed areas") now lives in HANDOFF under Verified with
  evidence: ten numbered groups of NAMED cases + the UI one-card/geometry group + the state-vs-presentation group,
  generated by `unsloth-tmp/coverage_map.py` (AST walk of the cited modules). Rule learned: a coverage claim must cite
  case NAMES, because per-group counts overlap modules and can double-count -- counts alone were not enough to be honest.
  Every cited name was grep-checked against the modules; the one invented-looking name
  (`test_a_second_holder_is_rejected_and_named`) was corrected to the real `test_second_holder_is_rejected_and_named`.
- Suite unchanged this round (docs-only): `Ran 338 tests in 25.826s` `OK` exit 0, zero failures/skips. Files: `.handoff/HANDOFF.md`.


## 2026-11-23 03:57 -- T-048s poll cost measured (no defect); T-048t live one-card count + header stutter fixed

- POLL COST (measured, no change): with no engine session the bridge answers `_empty_snapshot()` and the 200 archived
  job states are never read per poll (warm median 0.1 ms). With a session and a 200-state archive (synthetic store):
  cold 926.6 ms, warm median 7.1 ms / worst 7.4 ms vs the 500 ms poll budget = 1.4%. Rule learned: do NOT bound
  `_read_archive()` on a cost reason -- the read is linear-cheap at real sizes and the settled-record rule reads archived
  rows of the CURRENT identity; bounding history would endanger that rule. Probes: `probe_poll_cost.py`, `probe_poll_cost_session.py`.
- ONE-CARD GEOMETRY PROVEN ON THE REAL STORE (`probe_live_tab_boxes.py`, real drawers + harness recorder + real bridge
  snapshot): folder 0 boxes/27 units, models **5 boxes**/71 units, license 0/5. 5 = four catalog models (Hunyuan 8.03 GB,
  Hunyuan More Views 5.36 GB, Hi3D for Enhance Detail 6.50 GB, Enhance Texture 6.89 GB) + exactly one Runner card
  (`Installed`, `Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB`, `2 of 2 workers healthy`);
  operators 8x `sculptr.model_action` + 3x `sculptr.runtime_action`. No Downloads collection, no per-job box.
- DEFECT + FIX (presentation only): installed model cards printed `Installed: Installed`. Root cause
  `ui_helpers.status_label` joined the engine's own message onto the state word. Fix compares the detail against the BARE
  state word, not the decorated label: `Installed: Installed` -> `Installed`; `Downloading (50%): downloading` ->
  `Downloading (50%)`; a detail that adds information still joins (`Paused — resume when ready: Paused by the user at the download`).
  New module `tests/test_ui_state_words.py` (3 cases). Suite `Ran 341 tests in 25.921s` `OK` exit 0 (338 -> 341), zero failures/skips.
  Files: sculptr/ui_helpers.py, tests/test_ui_state_words.py.


## 2026-11-23 04:07 -- T-048u controls read off real journals (no defect found; new pinned module)

- REAL PATH PROVEN, not fixture: journals (journal API, synthetic store) -> `BridgeClient._empty_snapshot()` -> real `SCULPTR_PT_models`
  drawer (harness recorder). Per state: paused card = Resume + Check + Discard, NO Pause offered; failed card = Retry (model action) + Check +
  Discard; active record of a DEAD engine = Cancel + Pause + Check + Discard and the folder gate stays BUSY; not-downloaded = Download + Check.
  Headline word for paused: `Paused — resume when ready: Paused by the probe` (joined once). Geometry constant in every frame: **5 boxes / 5 actions rows / 5 progress rows**
  (four catalog models + exactly one Runner card). Probes: `probe_paused_journal_live.py` (+ `paused_journal_live.json`).
- NEW MODULE `tests/test_ui_controls_from_journals.py` (3 cases) pins that contract at the journal level: Resume-and-never-Pause for paused,
  Cancel-and-Pause-and-folder-held for an active record of a dead engine, Retry-and-folder-free for failed, each with the 5/5/5 geometry.
  Suite `Ran 344 tests in 26.343s` `OK` exit 0 zero failures/skips (341 -> 344). No source file changed -- the probes found no defect on that path.
  Rule kept: pause/resume/retry is proven from the DURABLE record, which is what a restart actually has.


## 2026-11-23 04:20 -- T-048v Runner card ignored the durable paused transfer and offered a fresh install (fixed)

- DEFECT + ROOT CAUSE (`probe_runner_journal_live.py`, synthetic store, runner channel journals, state `paused`, no engine, no job row): record
  CURRENT (`current_ids.runner = t-cd8d884f...`) and `transfer_states.runner = "paused"`, but the card read `Not Downloaded` + one
  `sculptr.runtime_action` = fresh `Download & Install Runner`. `_runner_view` derived the transaction ONLY from job rows; a dead session
  plus a scene reload leaves none. The model cards read the durable transfer record; the Runner card did not. Fails "a resumed/repaired job
  must not restart from zero" purely on disk -> card.
- FIX (state before presentation): new `_runner_record_job()` in ui.py reads the CURRENT runner record and, only while the state is still
  active/resumable, derives the card's transaction -- status, engine message/phase/error_code, transfer identity, and bytes from the record's
  file OFFSETS (`completed_bytes = sum(offsets)`, `total_bytes = sum(sizes)`). `_runner_view`: `job = _runner_job(settings) or _runner_record_job()`.
  Settled/failed records return {} so installed/disk branches still answer. Key-name lesson: `transfer_progress` reads
  `completed_bytes`/`total_bytes`, NOT `bytes_done`/`bytes_total` -- first draft left the bar empty.
- PROOF: paused journal now draws `Paused — resume when ready: Paused mid-artifact by the probe` + TWO presses (Resume + Retry), geometry 5/5/5.
  Live installed store unchanged: `Installed · Runner version runner-1-2026-11 · 12 pinned artifacts verified · 5.14 GB · 2 of 2 workers healthy`,
  bar 1.0, units `box,row,row,row,row,progress,actions`; model rows installed/installed `contradictions: {}`; gate false / [] / [].
- TESTS: 2 new cases `DurableRecordTruth` in `tests/test_ui_installed_truth.py` (module 10 OK `Ran 10 tests in 0.048s`; suite 346 OK exit 0, 344 -> 346).
  Honest-pin lesson recorded: Retry legitimately reopens the same intent with action `install`, so the absence claim must be about the press TEXT
  (`Download & Install Runner`), not the action word. Files: sculptr/ui.py, tests/test_ui_installed_truth.py.


## 2026-11-23 04:35 -- T-048w a dead engine's `retrying` runner record offered a Cancel that could name no job (fixed)

- DEFECT + CAUSE (`probe_runner_retrying_card.py`, synthetic store, runner journals, record `retrying` + `resume_stalled`, no engine, no job row):
  presses were `Cancel` with an EMPTY job_id + `Details`. A Cancel names a job; with no job row nothing can be named, so the reader had a
  control that cannot act and no way back. The card reached the in-flight branch because T-048v's `_runner_record_job()` now supplies a
  `retrying` status, which sits in `IN_PROGRESS_STATUSES`.
- FIX (one flag): `_runner_view` splits the source of truth -- `job = _runner_job(settings)`; `record_only = not job`; `job = job or _runner_record_job()`;
  the in-flight branch applies the interrupted press set when `status not in IN_PROGRESS_STATUSES or record_only` -> presses `Resume` + `Retry`
  (both reopen the same intent journal, committed bytes stay). Same dead-engine rule the bridge uses when it clears `_pending`.
- PROOF: same journals now press `Resume` + `Retry`, no Cancel; headline/artifact (`Artifact 1 of 12 · uv package manager 0.13.9`)/detail/reason
  and the 0 B / 5.14 GB bar unchanged. Live installed store untouched: `Installed · Runner version runner-1-2026-11 · 12 pinned artifacts verified ·
  5.14 GB · 2 of 2 workers healthy`, bar 1.0, presses `Repair, Update, Uninstall`, units `box,row,row,row,row,progress,actions`; tab 5 boxes / 71
  units; model rows installed/installed, `contradictions: {}`.
- TEST: 1 new `DurableRecordTruth` case (press texts exactly Resume/Retry, no Cancel, bar 0.25 = only the record's 1.25 GB of 5 GB offset).
  Module 11 OK `Ran 11 tests in 0.048s`; suite `Ran 347 tests in 24.749s` OK exit 0 zero failures/skips (346 -> 347). Files: sculptr/ui.py,
  tests/test_ui_installed_truth.py.


## 2026-11-23 04:47 -- T-048x resumed runner install keeps its offsets; existing engine case strengthened

- PINNED IN `Routing.test_a_second_engine_resumes_the_same_runner_transfer` (after two sweeps, interrupted install had committed 1_000 + 2_000):
  the durable record still credits the offsets (`sum(offsets) >= 3_000` -- the second engine does not restart the transaction from zero),
  and the resumed command's payload keys are exactly `{"profiles"}` -- provisioning asks for the worker set, never a fresh byte payload.
  Existing pins kept (same transfer_id, `runtime_install`, different job_id). Assertions only ADDED; nothing weakened or deleted.
- HONEST CORRECTION: first draft asserted `payload` absent and failed -- `'payload' unexpectedly found in {... 'payload':
  {'profiles': ['hunyuan','hi3d']}, 'resumed_from': 'paused'}`. Not a defect: the runner channel legitimately names the workers it
  provisions (the model channel carries no payload at all). The honest pin is the payload's KEY SET (`{"profiles"}` only). Claim fixed, not code.
- VERIFICATION: module 11 OK `Ran 11 tests in 1.076s`; suite `Ran 347 tests in 26.073s` OK exit 0 zero failures/skips (count unchanged --
  an existing case grew its assertions). Files: tests/test_engine_runner_resume.py + handoff. No source file changed this round.


## 2026-11-23 04:42 -- T-048y disk audit refreshed on the live store; ownership proven invariant under engine liveness

- PROBE `unsloth-tmp/probe_disk_refresh.py` (`scan` + `merged_records` + `bridge._volume_bytes`, pure read, nothing removed). First draft passed NO
  records and printed `foreign 13,382,832,696` -- the DOCUMENTED conservative mode (no journals => unnamed finals land in `foreign`), not a defect;
  probe fixed (records passed), code untouched.
- LIVE (same under `engine_alive=True`/`False`): total 56,568,386,632; deduped 56,454,731,519; SculptR-owned 56,454,731,519; foreign 0; shared
  113,655,113 B / 276 paths; counts model_weights 56, runner_environments 41,011, runner_artifacts 12, package_cache 34,396, staged_payloads 7,
  extracted_staging 5,022, abandoned/resumable 0, journals 216, logs 3, outputs 2, control_state 23; volume total 1,022,607,298,560, free
  195,491,110,912. Drift vs last report: tree +615 B (journals/logs only), volume free -220,446,720 B (other apps, not SculptR). Automatic plan
  0 files (startup cleanup idempotent); manual plan 38,768 files / 13,659,954,982 B unchanged, NOT applied (user's click).
- NEW TEST `StorageAccounting.test_the_ownership_line_does_not_move_with_the_engines_liveness`: temp store, two CATALOG models (installed + paused)
  with real nested pinned files (`target_prefix` / `files[].path` spelling); `scan` over `merged_records(engine_alive=True)` and `False` must agree
  on `sculptr_bytes`, `foreign_bytes`, and every category's bytes -- a state a dead engine reconciles differently cannot re-attribute bytes, so the
  panel's storage line cannot change because the engine went away.
- VERIFICATION: module 25 OK `Ran 25 tests in 0.739s`; suite 347 -> 348 OK `Ran 348 tests in 25.904s` exit 0. Files: tests/test_download_architecture_recovery.py,
  unsloth-tmp/probe_disk_refresh.py + handoff. No add-on source changed this round.


## 2026-11-23 04:47 -- T-048z compactness proven over a full state walk (vertical signature invariant)

- NEW CASE `tests/test_ui_controls_from_journals.py` `JournalDrivenControls.test_no_status_transition_adds_a_vertical_block_to_any_card`:
  baseline frame = a synthetic models root with NO journals (every model Not Downloaded + one Runner card); then `hunyuan` driven through
  queued, active, retrying, waiting, verifying, paused, installed, failed (+ discarded checked by counts and vertical signature). Each frame's
  VERTICAL signature (harness `_vertical`: box, row, actions row, progress bar) must equal the baseline's. Controls/columns may change width
  inside one row; height may not change.
- PITFALL RECORDED: first draft compared the WHOLE unit sequence and failed (`First differing element 14: 'column' != 'box'`) -- a state change
  legitimately adds a horizontal `actions.column()` for Pause in the same actions row. Not a reflow. Honest claim = the vertical signature;
  claim fixed before touching any code.
- VERIFICATION: module 4 OK `Ran 4 tests in 0.312s`; suite 348 -> 349 OK `Ran 349 tests in 26.443s` exit 0 zero failures/skips. Files:
  tests/test_ui_controls_from_journals.py + handoff. No add-on source changed, so live UI readings from prior rounds still hold.


## 2026-11-23 04:52 -- T-049a a cleanup that had nothing to free read "0 B freed" (fixed) + whole/empty tenses pinned

- DEFECT: empty apply printed `Last cleanup: applied, <date>, 0 B freed` -- claims work that never existed and reads as a disk change. Engine side
  verified honest first: `daemon._storage_cleanup` apply writes phase `applied`, `completed_bytes = removed`, `total_bytes = planned`;
  `daemon._startup_storage_cleanup` writes NO job row (log only), so the live row stays the user's preview.
- FIX (`ui._cleanup_report`, applied chain): planned & removed>=planned => `X freed`; planned => `removed of planned freed`; removed => `X freed`;
  neither => `nothing to reclaim`.
- PITFALL: first draft put `elif phase == "applied" and ...` AFTER the preview elif -- unreachable, because the `if phase == "applied":` block
  already owns that phase; the case failed `False is not true : a cleanup with nothing to free stated bytes instead of its own fact`. Branch moved
  inside the applied chain; claim unchanged.
- TEST (`tests/test_ui_card_geometry.py` `_EngineBlock.test_a_cleanup_that_freed_everything_and_one_that_had_nothing_say_their_own_words`): whole
  apply (removed == planned == 13,659,954,982) => `12.7 GB freed`, never `of ... freed`; empty apply => `nothing to reclaim`, never `0 B freed`;
  both frames keep the idle vertical signature and stay labelled `Last cleanup:`.
- LIVE AFTER CHANGE: cleanup row unchanged `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB reclaimable`; tabs folder 0/27, models 5 boxes/71
  units, license 0/5; Blender batch `classes: 31 panels_in_ui: 8 failures: 0`.
- VERIFICATION: module 8 OK `Ran 8 tests in 0.031s`; suite 349 -> 350 OK `Ran 350 tests in 26.136s` exit 0. Files: sculptr/ui.py, tests/test_ui_card_geometry.py.


## 2026-11-23 04:58 -- T-049b cleanup-slot selection made type-safe (numbers order by value, text after)

- EVIDENCE FIRST: `probe_updated_at_shapes.py` => all 200 live job rows carry `updated_at` as FLOAT epoch; `probe_cleanup_slot_order.py` => exactly ONE
  `storage_cleanup` row (`live-preview-1.json`, preview, total_bytes 13,659,954,982, updated_at 1795390253.8236492). No live row mis-orders today.
  Fragility is in the selection itself: loop compared `str(updated_at)` lexically; `_cleanup_stamp` already has a non-numeric fallback, so the
  reader knows stamps can come back as text. Lexically `"9876543210"` sorts AFTER `"1795390400.5"` => an older cleanup answers for a newer one.
- FIX (`ui._cleanup_report` selection): key = `(1, float(when), "")` when numeric, else `(0, 0.0, str(when))`; numbers order by VALUE, text after and
  lexically among itself; raw value kept in `stamp_value` for `_cleanup_stamp`. No behaviour change for the live all-float shape (re-probed).
- TEST (`tests/test_ui_card_geometry.py` `_EngineBlock.test_the_slot_names_the_newest_cleanup_even_when_the_stamps_differ_in_type`): older preview float
  1_795_390_400.5 + NEWER apply epoch as TEXT "1795390500" => must print `Last cleanup: applied` with `12.7 GB freed`, never `reclaimable`, vertical
  signature unchanged. Lexical compare would have picked the older preview.
- LIVE AFTER CHANGE: cleanup row unchanged `Last cleanup: preview, 2026-11-23 01:30, 12.7 GB reclaimable`; tabs folder 0/27, models 5/71, license 0/5;
  Blender batch `classes: 31 panels_in_ui: 8 failures: 0`.
- VERIFICATION: module 9 OK `Ran 9 tests in 0.034s`; suite 350 -> 351 OK `Ran 351 tests in 26.417s` exit 0. Files: sculptr/ui.py,
  tests/test_ui_card_geometry.py.


## 2026-11-23 05:03 -- T-049c cleanup concurrency gate proven; live_transfer_ids honours both id spellings

- GAP FOUND BY GREP (zero pins for `live_transfer_ids` / `provisioning_running` anywhere) -- the concurrency guard rails the objective demands
  ("verify no live process owns a file") were untested.
- DEFECT WHILE PINNING: `plan_cleanup(live_transfer_ids=...)` is documented as transfer ids, but `_blocked_stores` addresses stores by MODEL id
  (`RUNNER_MODEL_ID in live_transfer_ids`, `model_id in live_transfer_ids`). A caller holding a job -- which knows the transfer id -- would leave
  its own store open for removal. Grep proved no production caller passes it today => API-honesty defect, not a live mis-removal.
- FIX (`sculptr/engine/storage.py` `plan_cleanup`): `live` extended with the model ids of records whose `transfer_id` is in `live` (mapping from the
  records themselves, no guessing; an id matching nothing blocks nothing). Docstring states both spellings accepted.
- TEST (`tests/test_download_architecture_recovery.py` `IdentityRules.test_an_install_in_flight_blocks_its_store_even_when_the_record_reads_finished`):
  runner store, old abandoned part 2048 B, record already reads `failed` (inactive => normally reclaimable). No gate: 1 file / 2048 B.
  `provisioning_running=True`: 0 files, part still on disk. `live_transfer_ids={transfer_id(RUNNER_MODEL_ID, entries)}`: 0 files, part still on disk.
- LIVE AFTER STORAGE CHANGE (pure read): total 56,568,386,632; deduped 56,454,731,519; sculptr 56,454,731,519; foreign 0; shared 113,655,113 B / 276
  paths; automatic plan 0 files (idempotent); manual 38,768 files / 13,659,954,982 B NOT applied; volume free 195,413,954,560. Blender `classes: 31
  panels_in_ui: 8 failures: 0`.
- VERIFICATION: module 26 OK `Ran 26 tests in 0.775s`; suite 351 -> 352 OK `Ran 352 tests in 26.360s` exit 0. Files: sculptr/engine/storage.py,
  tests/test_download_architecture_recovery.py.


## 2026-11-23 15:02 -- T-050a Runner-card icon aborted the Models tab in the human's Blender session; fixed + pinned

- HUMAN EVIDENCE (authoritative): `TypeError: UILayout.operator(): error with keyword argument "icon" - enum "WRENCH" not found in (...)` at ui.py:853
  inside `_draw_runner_card`, from ui.py:1250 in the Models panel `draw`. Traceback line numbers match the repository's ui.py exactly => the running
  copy is the repository build; the defect is real, not a stale copy.
- ROOT CAUSE: Repair's press handed Blender `WRENCH`, a glyph this build's icon enum does not name (the printed enum has 900 names, none a wrench).
  `operator()` raises inside `draw()`; a raise anywhere in a panel's draw aborts that panel => Models tab stopped drawing after the Runner card,
  nothing on screen. Presentation concern only: no state, job, or download involved.
- FIX (`sculptr/ui.py` installed-runner presses): Repair -> `TOOL_SETTINGS` (in this build's enum); Update keeps `FILE_REFRESH`, Uninstall keeps
  `TRASH`. Whole-UI audit (every `icon=` keyword constant in ui.py/ui_helpers.py/properties.py + press-tuple 3rd slot + `STATE_ICONS` values) found
  WRENCH as the ONLY unaccepted name; other 22 glyphs draw.
- TEST (1 new, `tests/test_ui_transfer_controls.py` `test_the_drawn_icons_are_names_this_blender_accepts`): AST-collects every icon slot the UI hands
  Blender and asserts none outside `ICON_NAMES_ACCEPTED` (the glyphs verified accepted in Blender 5.2.3 hash e13b728c6880); pins no UI module asks
  for the rejected glyph again. Honest limitation: accepted set = the add-on's own glyphs, not Blender's whole 900-name enum.
- FIRST-DRAFT FAILURE: my own comment in ui.py spelled the rejected name, so the anti-pin matched; comment reworded, the membership check passed on
  the first run.
- VERIFICATION: module 5 OK `Ran 5 tests in 0.097s`; suite 352 -> 353 OK `Ran 353 tests in 26.875s` exit 0 zero failures/skips. Files: sculptr/ui.py,
  tests/test_ui_transfer_controls.py.
- INSTALL STATE: `...\5.2\extensions\user_default\sculptr` now equals the repository on 21 of 22 .py files; `ui.py` still holds the pre-fix digest
  (installed `c0a464fe...`, repository `6841c097...`) => they must copy the repository over the extension folder before re-testing, or the GUI keeps
  crashing. Sync touches no weights/runner envs/download data (models live under `...\5.2\datafiles\sculptr\models`).

## 2026-11-23 e7k2 (targeted regression repair, Phase 1)

- DECISION: the accepted icon set comes from Blender's OWN parse error, never an assumed list: `icon="ZZ_NOT_AN_ICON_ZZ"` on any UILayout op
  raises a TypeError that prints the whole RNA enum (1033 names) before any lookup. WHY: the previous pinned set was the add-on's own glyphs
  (900-name enum unknown), so the guard could not name what Blender rejects. `WRENCH` is NOT in that enum; it is already absent from the repo,
  so the crashed GUI session held a pre-fix module in memory (deployed copy 22/22 hash-equal, mtimes 11/23 15:29:40).
- NEVER DO: probe with an ACCEPTED icon in `blender -b` (`popup_menu`/piemenu) -> Blender crashes (`lib.icons | ERROR no icon for icon ID: 62`,
  `EXCEPTION_ACCESS_VIOLATION`, `%TEMP%\blender.crash.txt`). Only ever probe with an invalid name.
- DECISION: busy gate has ONE authority -- `BridgeClient._blocking_work()` -- honoring `superseded` and `_reconciled_state` plus engine liveness.
  WHY: two authorities disagreed (`ui_helpers.has_active_jobs` honest vs `bridge.has_busy_work` testing only "state string resumable"), and the live
  store's only resumable record was a RETIRED runner identity (`retrying`, superseded, `is_current_identity: false`), so Change Folder was held by
  history while nothing was running. A genuinely active operation still holds the gate and now says who it is.
- DECISION: `ui.py` presentation guard (`_row_label`/`_row_operator` + `_PRESENTATION_GAPS`): a rejected attribute retries the same row WITHOUT the
  attribute, records one sentence per (kind, value) once, and the Root panel's always-drawn error row shows the first gap. WHY: one invalid
  presentation attribute made the whole Runner card unusable (exception out of the draw function) and hid the reason.
- DECISION (root cause of TWO reported defects at once): `sculptr/engine/system.py:49` called bare `_merged_transfer_records`, a NameError swallowed
  by `except (OSError, ValueError)` and propagated out of `sample()`, which ended the sampler thread silently -> every reading `N/A` AND the store
  "not measured yet". WHY proven: old sessions hold real `resources.json` values (cpu 6.4/10.0/14.9, vram 14751367168/17179869184) pre-refactor, and
  the probe reproduced `NameError: name '_merged_transfer_records' is not defined`.
- DECISION: storage interval is adaptive `max(30, min(600, walk_seconds * 8))` with `invalidate_storage()` after cleanup apply / model install /
  transfer finish / startup cleanup. WHY measured: the live store walk costs 18.02 s (56,454,749,256 B, ~124k files, `sculptr_bytes == deduped_bytes`,
  `foreign_bytes 0`, `shared_bytes 113655113` / 276 shared paths) => interval 144 s; a per-draw walk would freeze the panel.
- REAL GUI LIMIT: windowed Blender draw is not observable automatically -- wrapped panel `draw` after `register_class` records nothing (Blender keeps
  the reference from registration), pre-registration wrapping + `area.tag_redraw()` + `bpy.app.timers` audit still 0 units, and `popup_menu` blocks
  waiting for a click. Therefore visual layout is MANUALLY UNVERIFIED; the icon crash class is closed by enum validation instead.
- `bpy.ops` attribute lookup returns a lazy stub for ANY name: "does this operator exist" probes are meaningless.
- VERIFICATION: suite `Ran 371 tests in 36.263s OK` (baseline 353; +3 enum, +3 presentation guard, +9 sampler truth, +4 gate identity, +1 hint length).
  No assertion removed or weakened; two tests re-pinned from a removed literal to the new generated wording.
- GRAPHIFY: `graphify update .` -> 2106 nodes / 5655 edges / 95 communities (was ~1902 / 5184 / 86).



## 2026-11-23 (session 2026-11-23-e7k2, Phase 2 -- shutdown freeze + UI presentation)

- SHUTDOWN FREEZE CAUSE (measured, not guessed): `sculptr/__init__.unregister()` calls `bridge.stop()` on Blender's MAIN
  thread -> `_retire` -> `_request_shutdown` `process.wait(timeout=SHUTDOWN_GRACE_SECONDS)` = 10 s; the engine's own drain
  budget (`EngineDaemon.shutdown_grace`, same env) is ALSO 10 s, so the client always times out before the engine finishes.
  Live proof: `15:29:31.345 shutdown_grace_exceeded reason=bridge_stop grace=10.000` + `engine_unkillable` escalation
  (terminate + wait 2 + kill + wait 2) => up to ~14 s of frozen UI beside an engine the panel still called alive.
  WHY the fix is a handshake, not a warning: the shutdown request states the budget it can pay (`grace` in the command,
  typed by `protocol.validate_command` as 0 < grace <= 30), the engine settles inside the SMALLER of the two, the client
  waits `grace + 2.0`. Constants now: SHUTDOWN_REQUEST_GRACE_SECONDS=4.0, DISABLE_SHUTDOWN_GRACE_SECONDS=1.5,
  BRIDGE_SHUTDOWN_WAIT_SECONDS=6.0, SHUTDOWN_GRACE_SECONDS stays the 10 s ceiling.
- MEASURED: temp-session engine with a worker that refuses to settle returned in **1.53 s** against a handed 1.5 s budget
  (10.03 s at the old equal budget); `workers_abandoned ... grace=1.500` named it, `engine-exit.json` written, `engine_lock_held`
  warning logged. Probe: `unsloth-tmp/probe_shutdown.py`, output `unsloth-tmp/shutdown.txt`.
- STOP ENGINE action: `SCULPTR_OT_stop_engine` (`sculptr.stop_engine`) exists so shutdown is a user-visible choice, states
  status BEFORE the bounded teardown, and re-checks `engine_alive` to report the outcome truthfully; panel button icon `QUIT`
  (validated against Blender 5.2's RNA enum -- `STOP` does NOT exist there, `EVENT_MEDIASTOP` does).
- PRESENTATION: duplicate `Engine running (pid 3428)` came from `operators.py:162 set_engine_notice`, deduped at the draw
  site (`_restated_notice`) so the source keeps its meaning. Blender elides an overflowing label in the MIDDLE, so `card_line`
  cuts at 70 chars with `...` and `job_detail_line` keeps whole parts most-actionable-first (cause before stage) -- a naive
  tail cut destroyed the instruction (`Sta...`), which is why the parts are kept intact. Failed job rows add `Details`
  (`sculptr.open_diagnostics`, `FILE_FOLDER`) IN THE SAME ROW: geometry preserved, full diagnostics reachable.
  Blank rows (`NOTICE_SLOT`/`BLANK_SLOT`) stay deliberate fixed slots -- an empty slot is not a clipped message.
- REAL BLENDER 5.2 AUDIT: `blender -b -P unsloth-tmp/probe_phase2_blender.py` -> all classes (properties/operators/panels incl.
  stop_engine) register with no exception; `sculptr.unregister()` = 0.0001 s with no engine attached. `bpy.classnames` lists only
  RNA classes (empty for add-on panels -- no claim). `popup_menu` blocks on a click and a wrapped panel `draw` records 0 units,
  so row geometry stays MANUALLY UNVERIFIED; closed instead by the RNA-enum icon test + bounded-string tests.
- `ICON_NAMES_ACCEPTED` in `tests/test_ui_transfer_controls.py` gained `QUIT` (Stop Engine glyph); the authoritative accepted
  set is harvested from Blender's own parse-error enum (1033 names) in `tests/test_ui_icons_blender_enum.py`.
- VERIFICATION: suite `Ran 382 tests in 39.093s OK` (353 baseline + 20 Phase 1 + 5 error-row + 4 shutdown-handshake).
  No assertion removed or weakened; the pinned-icon list only gained a name.

- BRIDGE ESCALATION GUARD (real defect, found while measuring): `process.kill()` in `_request_shutdown` was unguarded, so the
  OSError it raises for a child `terminate` already stopped escaped `_retire` and skipped `_remove_session` -- leaving the
  session directory and its dead installer lock plus unarchived job states (the live residue `lock_pid: 3428 / lock_probe: exited`).
  Guarded now: `engine_already_gone` / `escalation_failed` logged, teardown always finishes. Pinned by case 5 of `tests/test_shutdown_bounded.py`.
- PROBE ARTIFACT: the real-Blender unregister probe reported the session still present because `start_runtime_poll()` was registered
  and re-created the session dirs; the Python trace probe shows `_remove_session` called and the session gone. Do not read the Blender
  probe's `session_removed: false` as a defect.

- 2026-11-25 T-061: the installed extension was running an OLDER build than the repo (5 files differ:
  bridge.py, engine/daemon.py, engine/storage.py, engine/system.py, ui_helpers.py). WHY: earlier "fixed"
  claims were measured against repo code while Blender loaded the deployed copy; a live probe of the
  deployed copy showed the old bridge sent `storage_cleanup` values flat (tier/decision silently
  defaulted to automatic/preview) and had no `resources_age`/`resources_reason`, no shutdown-ack return
  value, no control-directory prune guard. DECISION: re-sync repo -> installed (23 files hash-equal,
  `__pycache__` cleared) before every live measurement, and never treat "tests pass" as evidence for a
  GUI claim.
- 2026-11-25 T-061: telemetry split into two documents - `session/resources.json` (four metrics, about
  once a second) and `session/storage.json` (store measurement, written only when `(scanned_at, status)`
  changes), sampler threads started BEFORE the engine's startup work. WHY: live store showed the first
  `resources.json` 36-40 s after `engine_started` because `sample()` embedded the ~124k-file walk
  (18-38 s) and `_start_sampler()` sat behind `_startup_storage_cleanup()`. Verified live after the fix:
  first reading 0-5 s after start, ages 0.0-1.1 s.
- 2026-11-25 T-061: storage cleanup may never prune a `.sculptr` control directory while the runtime
  owns it. WHY: live log recorded `storage_cleanup_directory_removed ... .sculptr/session/<id>/states`
  three times (2026-11-23 14:55, 15:30, 21:52); each time the shutdown acknowledgement raised, `Stop
  Engine` timed out at the equal 10 s deadline and the child was terminated with no exit record and no
  paused journals - one event explains both the cleanup errors and the inconsistent Stop behaviour.
  Emptiness is not authority to remove a directory the runtime writes into.

## 2026-11-25 (session 2026-11-25-b4k7)

- Decision: default automatic background-removal model = feyninc/FeyNobg (BiRefNet arch). Verified on paper via HF API: pinned commit sha c1fd67fbefe3efeb78fe2a003270fb5350a0bb1c, safetensors, 262,809,058 F32 params, usedStorage 1,051,353,168 B (~1.05 GB), files config.json+model.safetensors+preprocessor_config.json. License apache-2.0 for BOTH model and nobg library (nobg 0.3.2, wheel 78.2 kB, SPDX Apache-2.0). Deps: Python>=3.10, torch>=2.0, torchvision>=0.15 (deliberately NOT bundled by nobg -- pick the hardware wheel), plus loadimg + huggingface_hub. Official flow model.process(path)->PIL RGBA at ORIGINAL resolution (post_process_alpha_matting target_sizes=dims), return_type='alpha' for raw matte, batch_size default 1 keeps peak memory flat. WHY this over BEN2/BiRefNet-raw: general-purpose matting incl. fine edges, Apache-2.0 code+weights, documented local alpha workflow. BEN2 only if FeyNoBg proven incompatible -- NOT proven here (see next entry), so no silent substitution. BRIA RMBG-2.0 NOT used (commercial license).
- Environment limit (GATE B runtime UNVERIFIED): this sandbox blocks DNS/network for in-sandbox probes and the runner is NOT provisioned/healthy (memory: scikit-image + spconv blockers). So FeyNoBg install + CUDA inference + VRAM/latency measurement could NOT be run here. Reported as a concrete failure, NOT a reason to switch to BEN2 (incompatibility unproven). The GPU inference/one-time download is a real-GUI/provisioned-runner acceptance step.

## 2026-11-25 (session 2026-11-25-b4k7) -- background removal architecture

- Decision: background removal is a SEPARATE isolated worker (engine/segmenter_runner.py) launched by EngineDaemon._preprocess_views in the SAME provisioned runner environment, NOT in Blender's Python and NOT in the geometry worker. WHY: the pinned nobg+torchvision+loadimg+huggingface_hub deps must not clash with the geometry env, and the segmenter process EXITS so torch/nobg GPU memory is reclaimed BEFORE the Hunyuan/Hi3D worker starts (the two models never sit on the 16 GB RTX 3080 Laptop card together). Serial, one view at a time (nobg batch_size 1 keeps peak flat).
- Decision: segmentation.py (orchestration) vs segmenter_runner.py (pure inference adapter) are separate halves. prepare_views(inputs, workspace, segmenter, auto_remove, force_reprocess, progress) implements the decision table with an INJECTED segmenter(path)->PIL RGBA, so the pure adapter is swappable (FeyNoBg default; BEN2/BiRefNet later) without touching orchestration. The lazy closure in segmenter_runner loads the checkpoint on FIRST removal call only, so a job whose views are all already-transparent never loads the model.
- Decision: ALPHA_TRANSPARENT_THRESHOLD=128, ALPHA_OPAQUE_MAX_FRACTION=1e-4, MASK_MIN_KEEP_FRACTION=0.01, MASK_MAX_KEEP_FRACTION=0.99 documented as tunable policy constants in segmentation.py. A channel with all alpha>=threshold is 'opaque' (remove); a channel with transparent_fraction<=1e-4 is 'opaque' (remove); else 'meaningful' (bypass). Empty/near-total mask refused via SegmentResultUnusable BEFORE the backend runs.
- Decision: job-owned ephemeral cut-outs live under models_dir/.sculptr/cache/jobs/<job_id>/preprocessed/ ONLY; _remove_job_workspace (real method, os.walk topdown=False + os.remove/os.rmdir) deletes only resolved descendants inside that exact root, unlinks escaping dir/file LINKS without following them, logs a failure never raising. _inference wraps substitution+backend in try/finally so the finally fires on success/backend-fail/Cancel. originals + final 3D output + installed weights are OUTSIDE that root so never reached.
- UNVERIFIED (reported, NOT claimed): real nobg install, CUDA inference, VRAM/latency, and a real image->matte->generation smoke. Sandbox blocks DNS + the runner is not provisioned/healthy (memory: scikit-image + spconv blockers), so the checkpoint download and the GPU worker were NOT run here. The preprocessing/cleanup/substitution/decision logic IS tested hermetically at the production boundary (real prepare_views + real backend._prepare_images + real _inference finally + real _remove_job_workspace; only PIL + checkpoint + subprocess canned).
- REMAINING: the FeyNobg checkpoint is not yet a catalog/manifest download entry and there is no UI 'Install background model' action; the not-installed message now says 'provision it once with the runner' (no fabricated button) so no non-existent control is promised. Wiring the checkpoint into the existing download manager + a one-time download row is the follow-on slice.

## 2026-11-26 (session 2026-11-26-7fqd, T-063 readiness reconciliation)

- Decision: one readiness authority, `sculptr/readiness.py` at package level (not engine/, not bridge/). WHY: the generation operator (daemon `_inference`), the Blender UI (`ui._generation_prerequisite` off `bridge.snapshot()`), the engine/segmentation path (`_segment_checkpoint_present`) and the runtime all need the SAME answer; a second calculation re-invents the pin-vs-disk rule, and the segmentation pipeline now reuses the authority instead of adding its own.
- Decision: five concepts kept explicit and separate -- files present != verified installation != healthy runner != generation readiness != historical job/transfer state; job archives and transfer records are HISTORY ONLY and never decide installation. WHY (proven): `bridge._models_from_jobs` let a `generate`/`enhance` job (empty `transfer_id`, statuses from `_TRANSFER_MODEL_STATUS`, which has no `installed` key) overwrite a MODEL row, so a finished generation made installed weights read `completed`/`failed` -> "Install Hunyuan More Views" over verified artifacts.
- Decision: installation truth = current catalog pin (path + optional sha256 + attested size) verified against disk, marker written after verification. Store-root SHARED documents (LICENSE, README.md, Notice.txt) are `present_shared`/`absent_shared` and never blocking -- the live store proves one root path carrying different bytes per identity (hunyuan LICENSE 17915 vs hunyuan_mv attested 17828, README 3998 vs 4402), so a per-model claim on a shared path is unprovable. `NOTICE` is pinned only by hunyuan_mv -> non-shared -> required.
- Decision: glob-only catalog includes (`texture` -> `hunyuan3d-paintpbr-v2-1/*`) answer `installed=None` / `stage=unknown_manifest` offline; only then may the UI fall back to the settled record. WHY: claiming "installed because the directory exists" was exactly the forbidden claim; undetermined stays honest and narrows the fallback.
- Decision: `ModelArtifactsMissing` is a plain `RuntimeError` -- deliberately NOT a `RuntimeSetupError` subclass -- with its own `error_code="model_artifacts_missing"` / `phase="artifacts"` handler placed BEFORE the `RuntimeSetupError` handler. WHY: a missing pinned weight and a missing runner environment are different failures; subclassing would render a missing artifact as a runner problem.
- Decision: the readiness gate runs BEFORE preprocessing (before `runner_read_state`, before the job directory is made) and before the runner gate. WHY: preprocessing burns GPU and writes job workspaces for a job that can never run, and an unready model must not be blamed on the runner.
- Gotcha: `DiagnosticsLog.event(kind, *, level, **fields)` reserves the parameter name `kind`, so `self.log.event("segment_autoprovision", job=..., kind="environment")` (engine/daemon.py:2478/2491) raised TypeError and fell into the generic crash handler (`engine_error`) on EVERY segment auto-provision. Field renamed to `what=`.
- Gotcha: `tests/test_background_removal.py` replaced module-level `daemon.runner_read_state` / `daemon.environment_interpreter` and never restored them, so later tests inherited a store-wide healthy runner and reached real preprocessing (hub calls, hang). Module-level test patches need a `finally` restore.
- Gotcha: `storage.propose` labels `extracted_staging` at a payload store "staging copy whose pinned original is still on disk" without checking that the original exists. On `hi3d.partial\trellis-normal-v0-1\*` the pinned originals are ABSENT (21 of the 25 files `installs/hi3d.json` attests are gone; the current hi3d pin is only `dinov2-with-registers-large`), so those 181,905,881 B are held as unknown-ownership, not proposed.
- Measured: store counted-once 71,719,962,847 B vs engine-reported 77,035,424,768 B (uv hardlink cache double count, 276 inode groups / 557 paths / 114,005,261 B); three runner envs all referenced by `runner/state.json` (no obsolete runtime); `runner.partial` 5,319,904,944 B actively resumable; VAE `hunyuan3d-vae-v2-1` is pinned only by `hunyuan` (single-view 2.1, adapter hunyuan3d-2.1) and `hunyuan3d-vae-v2-0` only by `hunyuan_mv` (multiview, adapter hunyuan3d-2) -- both required, neither redundant.

## 2026-11-26 (session 2026-11-26-7fqd, T-064 multiview inference + storage reconciliation)

- Decision: the multiview `image` argument is a per-identity DATA CONTRACT (`image_contract` + `_prepare_images` in engine/sculptr_hunyuan_backend.py), not an exception path. WHY (proven at the pinned adapter f8db6309): 2.0 multiview config.yaml names MVImageProcessorV2, whose __call__(image_dict) iterates image_dict.items() with view2idx {front:0,left:1,back:2,right:3}, while 2.1 single-view names hy3dshape.preprocessors.ImageProcessorV2 which wants the image itself; handing list[PIL] to the former is exactly the recorded 'Image' object has no attribute 'items'. Contract decided by each identity's OWN config.yaml -- never by another Hunyuan version's signature.
- Decision: _prepare_images returns {tag: PIL.Image} for CONTRACT_VIEW_MAPPING and image-or-list for CONTRACT_SINGLE_IMAGE, with tag identity and ORIGINAL pixel sizes (no resize, crop, mirror) -- the pinned MV processor does the tiling/normalizing itself (size 512) and sorts by view2idx, so any subset of the four tags is legal (conditioner asserts num_views == len(view_idx)).
- Decision: refuse RGB-without-alpha in _prepare_images instead of silently running rembg. WHY: onnxruntime/rembg is not a carried dependency of the geometry profile, so an implicit background removal there would be an undeclared requirement.
- Correction (measured): the store gap 77,035,424,768 -> 71,719,962,847 B is ELAPSED TIME, not a hardlink double count. At one timestamp the engine's scan equals an independent os.stat inode walk exactly: naive 71,833,968,108 B / 137,771 paths, deduped + sculptr_bytes 71,719,962,847 B, shared 114,005,261 B / 281 paths (276 groups, 137,490 distinct inodes). Duplication of 114 MB cannot hide 5.32 GB. Churn: 36,791 files / 12,351,264,144 B created after 2026-11-25T19:17:49 (uv archive-v0 rebuilt 20:03-20:16 for the segment cu126/torch-2.8.0 provisioning, 2 hi3d staged wheels 2,509,165,682 B at 21:1x, job outputs) and 17,666,726,065 B of older paths gone; SculptR logged removed=0 reclaimed=0 in every startup scan -> uv pruned its own cache.
- Correction (measured): the staging tree is models\.sculptr\runner\runner.partial (models-root runner.partial does not exist); its 9 .staged files (5,319,904,944 B) sit at CURRENT pin paths at the pinned length with the final installed -> leftovers of completed installs, NOT active resumable work. All 7 runner transfer records are superseded vs the current 14-path / 8,440,780,243 B manifest (adapters/hi3dgen 20,802,027 vs 41,828,375 B), so t-21256f87 (retrying) and t-bbcf089e (paused) are superseded and unresumable-for-current; no live process owns them (engine/Blender/python not running). Classify as held-unknown.
- Verified: 14/14 pinned runner artifacts present with pinned length AND sha256 (8,440,780,243 B). 34,090 uv archive-v0 files (10,221,830,466 B) and 5,021 extracted .unpacked files (457,428,112 B) proven removable-safe: single inode owner, no inode shared with any path under runner\envs, each tree traced to its pinned sibling archive. Verified-safe proposal 10,679,258,578 B / 39,111 files; 181,905,881 B (hi3d.partial trellis staging, 10.82 d) HELD because no pinned archive can rebuild it and the current hi3d pin is only dinov2-with-registers-large. Nothing executed.
- Dead end: hashing to compare the three runner envs' same-name-same-size CUDA payloads is pointless for cleanup -- different torch/CUDA builds, unknown ownership, never proposed.

## 2026-11-26 (session 2026-11-26-k3wq, T-066 real GUI acceptance repair)

- Decision: input thumbnails draw with `UILayout.template_icon(icon_value=pool_entry, scale=2..5)` inside a per-slot `layout.box()`. WHY (probed in real Blender 5.2.3 e13b728c6880): `label(icon_value=)` draws ~16 px and refuses nothing, so the earlier tiles read as tiny marks in empty frames; `bpy.utils.previews.load(..., "IMAGE")` returns 32x32 ONLY; ICON_16..ICON_512 / FILE / POSTER enums REFUSED; a custom non-square `icon_size` is accepted on a FRESH pool entry but needs a decode and PIL is absent in both Blender and system Python. So the visible thumbnail is Blender's own loader thumbnail scaled up -- soft, never invented. NO pixels faked.
- Decision: one canonical view identity order -- `IMAGE_VIEWS = ((main,front,Front),(left,left,Left),(right,right,Right),(back,back,Back))` in ui_helpers, feeding properties order, tile order, headers, `IMAGE_SLOT_ITEMS`, and the drop destination. WHY: the panel previously said `Front, Left, Back, Right` while the engine consumes front,left,right,back.
- Decision: drag-and-drop keeps an EXPLICIT destination (`Selected destination: <view>` + one button per view). WHY (probed): `FileHandler.poll_drop(cls, context)` receives no drop coordinates and 5.2 has no `bpy.actions` drag API, so per-tile targeting is impossible; faking it would mislead. A reliable file picker beats misleading drag.
- Verified: two sequential Check actions on different components keep SEPARATE job identities -- A dffaed35... queued -> checking/verifying files 2/4 -> installed 4/4 with updated_at; B e60de691... queued -> not_downloaded, message `Verification failed · LICENSE`; distinct ids, neither erased the other. The engine never interrupted them (per-model claim + duplicate coalescing); the reported interference was the UI losing ownership.
- Dead end: the sidebar dock cannot be opened from code on this machine. `ctypes.windll.winpapi` -> AttributeError inside Blender AND in system Python; `ctypes.CDLL('win32'|'win32.dll'|'winpapi')` -> Could not find module. All 12 gdigrab shots measured identical to the pre-repair frame (colourful=124168, largest block 1192x42 at x=606 y=1038, tallest flat left run 1014 px of (24,24,24)). `bpy.ui_layers`/`bpy.ui_extensions` are absent in 5.2, so no rect introspection either. The visual pass belongs to the human running Blender.
- Verified: 5.2 refuses `--no-addons` and `--foreground` (loaded as file args) and rejects an empty string as an icon enum inside draw(); every label/row must either omit the icon keyword or pass a real name.
- Suite: `Ran 542 tests in 51.979s OK` = 533 baseline preserved + `tests/test_operation_card_words.py` (9, new Phase-C contract). No test weakened; 10 stale layout pins restated with a CHANGED-WITH-THE-LAYOUT-REPAIR comment each.
- 2026-11-29 Decision: a `completed` reported by a worker's OWN half must not close the engine job record; only `finalize` does. WHY (live cause): the segmenter runner ends its half with `state.write("completed","preprocess",...)`, `_forward_preprocess_state` forwarded that literal status, and `JobStateWriter.update` sealed the record on it, so every later write — including the one carrying `output` and the inference phases — was dropped. The job archived `status="completed", phase="preprocess"` with NO `output`, the auto-import poll read `recovering`, and `bpy.ops.import_scene.gltf` never ran. Fix is `JobStateWriter._job_status` (a mid-job `completed` for an inference action maps to that action's progress status). Regression: `tests/test_engine_runtime_state_forwarding.py`.
- 2026-11-29 Verified (Blender 5.2.3 LTS e13b728c6880, headless `-b --python`, GUI closed): the shipped glTF importer is healthy on the GLB a failed import left behind — `bpy.ops.import_scene.gltf` returned `{'FINISHED'}`, logged `glTF import finished in 0.16s`, added EMPTY `world` + MESH `geometry_0` (153,525 vertices, parent `world`), both present in `scene.objects` and in the active `view_layer.objects`, `select_get()` True, hide flags False. 5.2 API facts that bound the import code: no `bpy.version`, no `bpy.blender_version`, no `Scene.nodes`, and NO `scene.render.textures` (`RenderSettings.textures` removed) — whole-scene packing is impossible, so the keep/clean decision reads image nodes still resolving inside the job's transport folder. A truncated GLB fails as `RuntimeError: Error: Bad GLB: file size doesn't match`, which is the sentence the `Import failed` row shows.
- 2026-11-29 Verified: Clear Cache had nothing slow to delete on this store — `.sculptr/cache` = 4 files / 3,074 bytes (walk 0.000 s). The 16.1 GB is `.sculptr/runner/cache` (`UV_CACHE_DIR`, 57,166 files / 4,938 dirs, walk 0.413 s) and Clear Cache never reaches it, so clearing never forces uv regeneration; `.sculptr/runner` (137,480 files / 52.2 GB) is what the storage walk costs (0.995 s warm, 5.71 s cold). Defect found: a job's workspace lives at `.sculptr/cache/jobs/<id>` INSIDE the cache, so the old blind `shutil.rmtree` could delete a running generation's cut-out views; `system.clear_cache` now spares `protected` subtrees whose session state is non-terminal.
- 2026-11-29 Verified (headless `-b`): the add-on's classes register programmatically (`bpy.types.Scene.sculptr`, `bpy.ops.sculptr.generate`), but `bpy.context.preferences.addons` has no `sculptr` key in this config, so `properties.get_preferences` KeyErrors in `-b`; only `models_directory` is read, so a harness stand-in is enough. `bpy.addons` is not importable in 5.2 and `preferences.addons.new("sculptr")` refuses (`takes at most 0 arguments`). Also `SculptRSettings.texture_size` is a STRING enum — assigning an int raises `expected a string enum`.
- 2026-11-29 Verified (Blender 5.2.3): `bpy` has NO `images` collection and no `bpy.util`, so a test cannot build an ImageSaver datablock to write a PNG; hand-written PNG chunks are refused downstream (`cannot identify image file` — the worker's PIL decode). For a generation test input, copy a real encoder-made PNG (the runtime tree holds plenty) — read-only source, write a copy. Also: in `-b` the add-on's `bpy.app.timers` callbacks never fire while a `--python` script runs (main thread stays inside it), so a headless test must call the poll function itself.
- 2026-11-29 Suite: 579 → `Ran 586 tests in 64.7s OK`. New `tests/test_clear_cache_reporting.py` (4 isolated-fixture tests) found and fixed a real bug in `clear_cache` (leaf directories were never pruned, empty shells stayed under the cache). `tests/test_auto_import_verification.py` rebuilt on the real 5.2 scene shapes (view_layers, select_get, no `render.textures`).

## 2026-11-29 (session 2026-11-29-t071, T-071 progress-style enum)

- Verified (real Blender 5.2.3 LTS e13b728c6880, headless `-b -X --python`): `UILayout.bl_rna.functions` → `progress` has parameters `text '' / text_ctxt '' / translate True / factor 0.0 / type 'BAR'`, and the `type` enum items are `identifier='BAR' name='Bar'` and `identifier='RING' name='Ring'`. RNA enums take the IDENTIFIER; the `name` is display-only, so `progress(type="Bar")` raises TypeError inside `draw()`. The Models tab sentence `Presentation: this Blender build does not accept the type 'Bar'.` was exactly that, produced by the `_row_progress` fallback feeding `_presentation_gap`.
- Decision: the progress-style vocabulary lives in `ui_helpers` (`PROGRESS_BAR`/`PROGRESS_RING`/`PROGRESS_STYLES`/`PROGRESS_STYLE_DEFAULT` + `progress_style()` answering None off-enum) and `_card_activity` in `ui.py` returns the identifiers. WHY: one authority for the draw, the card's own style choice, and the AST scan; a literal in `ui.py` can drift back unchecked. `PROGRESS_STYLE_NAMES = ("Bar","Ring")` exists ONLY to recognize an obsolete request when retracting a gap sentence — it is never handed to the enum.
- Decision: `_row_progress` checks the style against the RNA identifiers BEFORE the call. WHY: an invalid style is a known-bad request, not something to discover by raising; the slot still draws with Blender's default so the card's buttons never reflow, and a genuine TypeError (an identifier this build lacks) is still recovered.
- Decision: `_resolve_progress_style(style)` retracts, on a successful draw, the gap sentence for that style and the sentences that blamed the display names. WHY: the gap sentence is a claim about what this build accepts; once the panel draws an identifier the claim is false and the Root panel would keep alerting all session about a resolved presentation error. A gap that never reached a successful draw (e.g. the `icon 'WRENCH'` sentence) is never silenced.
- Dead end (measured): no program can call `UILayout.progress` in this build. `bpy.types.UILayout` exposes no class-level `progress` (only RNA/collection members), `bpy.context.ui` is None in `-b`, and even in a WINDOWED run (`-X --no-console --python` + a `bpy.app.timers` callback at 3 s) `bpy.context.ui` and `bpy.context.ui_list` are both None — a UILayout instance exists only inside a panel `draw()`, which 5.2 never repaints without the human's redraw. The build's RNA metadata is therefore the strongest authority reachable; the drawn row belongs to the human GUI pass.
- Restated (never weakened): `tests/test_ui_task_queue.py` stub default `type="BAR"` plus `row[3] == "BAR"` / `"RING"` assertions; `progress` stub defaults in `test_ui_card_geometry.py`, `test_ui_installed_truth.py`, `test_ui_error_rows.py`, `test_ui_icon_presentation_guard.py`, `test_operation_card_words.py` — CHANGED WITH T-071 comments.
- Suite: 590 → `Ran 601 tests in 51.982s OK`. New `tests/test_ui_progress_style_identifiers.py` (11): enum vocabulary, `progress_style` rejects the names, `_card_activity` returns identifiers in every state (RING only counter-less), an `RNAEnumLayout` that raises RNA's TypeError outside BAR/RING draws both styles with one slot and surviving presses, a producer handing `"Bar"` never reaches the enum, a resolved style error stops being reported while a true icon gap survives, and an AST scan over `sculptr/ui.py` + `sculptr/ui_helpers.py` blocks a non-identifier `type=` literal, a display name returned as a style, and any computed style that skips `progress_style`.

## 2026-11-30 (session 2026-11-29-t072, T-072 review adjustments to Phase B)

- Decision: a stage row never reads the panel's checkboxes again — `stages.stage_view` dropped its `enabled`/`geometry` parameters and answers only from the job's own record. A record that cannot attribute a stage answers `Unknown` (new `stages.STATUSES` member, neutral INFO icon), which is kept apart from the `Skipped` a record that named its stages and left that stage out can prove, and from the `Unavailable` a capability gap states with its reason. WHY: the review forbade historical job rows deriving their stage configuration from the current panel — an archived job re-drawn after the user unchecked a toggle used to claim the opposite of what it ran, and no older record can be repaired by inventing a stage set.
- Decision: one job's geometry mode is one claim, so `workflow.stage_selection` also takes the request's `geometry_component` and the `model_id` it resolved to and refuses a trio that contradicts itself, and `EngineDaemon._inference` passes all three from the command before any preprocessing. The refusal raises `workflow.StageCombinationRefused` (a `ValueError`, so the existing `_run_job` handler records it) which `_failure_code` maps to the structured `stages_impossible` and `_failure_phase` to `stages`. WHY: the job record then cannot name one mode in `workflow`, another in `geometry_component` and a third behind `model_id`; and the existing structured-error mechanism (typed exception → `error_code` in the job record) is the only channel — adding a second error path was refused.
- Kept deliberate: provisioning (`workflow.plan`/`plan_is_valid`) still accepts BOTH geometry checkpoints — downloading both is one transaction and nothing about the store objects to it — while one job refuses them. Pinned by `test_provisioning_still_carries_both_geometry_checkpoints`.
- Suite: 635 → `Ran 639 tests in 51.802s OK` (+4 pins in `tests/test_per_job_stage_selection.py`; `tests/test_generation_stage_rows.py` fixtures restated to name their stages in the job's record, and the idle panel's geometry backend restated to `no geometry mode selected`). Deploy: `unsloth-tmp/t070_sync_deploy.py` with 0 blender processes — repo=29 copied=5 mismatch=0 extra=0, installed tree byte-compiles 29/29.
- Decision (P4): readiness for a WORKFLOW STAGE is decided in exactly one place — `readiness.stage_readiness(models_root, requirements)` — which decides from the requirements it is handed (model identities, worker profiles, the build's capability word, announced sizes) and reads no registry of its own; `workflow.component_requirements(component_id)` states the ask from `workflow.COMPONENTS` plus the profiles the runtime manifest derives, and `workflow.component_state` only delegates (`workflow.py` no longer imports `artifact_truth`). WHY: the review requires exactly one authoritative readiness evaluator, and the card used to compose installed/verified/environment/ready where it was drawn, which is how a card could claim a stage runs because a directory exists while the engine refused the same stage. Proven by `tests/test_stage_registry_readiness.py` (9): swapping `workflow.stage_readiness` changes what `component_state` answers, so no second decision path survives.
- Decision (P4): the generic stage surface is `workflow.stage_registry(models_root, platform)` — one row per stage in registry order, each keyed by model identity — so a page organized by stage, the bridge snapshot and the task queue all read one answer instead of walking the store or deciding readiness again. Provisioning and the registry keep holding BOTH geometry checkpoints side by side (distinct model identities) while one job refuses them; the two rules stay provably separate.
- Suite after P4: `Ran 648 tests in 53.328s OK`; graph 3344 nodes / 8512 edges / 127 communities; deploy repo=29 copied=2 mismatch=0 extra=0 with 0 blender processes.
- Decision (P6): a stage's readiness may consume SHARED evidence — `stage_readiness(models_root, requirements, *, truths=None)`, and the same `truths=` pass-through on `component_state`/`stage_registry`/`aggregate`; `stage_registry` evaluates `model_artifacts(models_root)` once per reading, and `bridge.workflow_view` hands it the snapshot's own `self._readiness()[0]` truths, so one rendering walks the store once and a model card cannot contradict the stage card beside it. Kept snapshot-scoped on purpose: no new persistent cache, no new invalidation infra (the bridge's existing 1 s readiness window is pre-existing). WHY: the review demanded snapshot consistency and no redundant reads, and a per-component re-walk is exactly the pair of readings that used to disagree. Pinned by `tests/test_snapshot_readiness_agreement.py`: same truths -> identical rows in every consumer; a row follows handed evidence rather than re-reading; a fresh reading sees bytes written between readings; no second decision symbol (`artifact_truth`/`generation_readiness`/`readiness_for_store`) survives in the registry module.
- Decision (P6): historical execution status and current capability status stay distinct. A job record that names no stages answers `Unknown` for the stages whose answer depends on selection (clean/enhance/paint), with the capability gap moved to a secondary `detail_secondary` note that `ui.py` draws after ` · `; `Skipped` requires the record to name its stages and exclude that stage; `Unavailable` remains for a stage the record DID name and for the idle panel (no job at all), which answers for this build. No schema redesign -- one extra key on two rows.
- Decision (P6): the install lock's holder is proven by liveness PLUS process identity, never by age. `process.process_creation_time(pid)` reads Windows `GetProcessTimes` creation ticks (100 ns, epoch 1601-01-01 = 11,644,473,600 s from 1970 -- confirmed empirically against a spawned process; a creation time placed in the future refuses rather than guessing), `/proc` on Linux; `process.lock_identity(pid, acquired_at) -> (stale, started, identity)` is the ONE rule shared by the bridge and the engine (`assertIs` pinned). `_runtime_lock` reclaims only when `state != "held"` -- corpse OR `identity == "reused"` (a process that began after the lock cannot have written it) -- and logs `holder_pid`/`holder_identity`; ambiguous probes stay `held` (wait, do not reclaim).
- Fixture restated honestly (P6): `tests/test_task_queue_lifecycle.py` had recorded a holder acquisition 45 s before the test process began, which describes a recycled pid, not a holder; the acquisition moved to the reading's own moment with a comment stating a lock cannot predate its holder's beginning.
- Suite after P6: `Ran 669 tests in 53.070s OK` (648 + 20 new + 1 idle-panel pin); graph 3405 nodes / 8653 edges / 135 communities; deploy repo=29 copied=7 mismatch=0 extra=0 with 0 blender processes, installed tree byte-compiles 29/29.
- Deploy: `unsloth-tmp/t070_sync_deploy.py` with Blender closed (0 blender processes) — repo=27 copied=2 (`ui.py`, `ui_helpers.py`) mismatch=0 extra=0, then 27/27 sha256-identical. Real-Blender check of the INSTALLED copy: enum `('BAR','RING')` default `'BAR'`, installed vocabulary matches it, `progress_style('Bar') is None`, `_card_activity` source returns no display name, `sculptr.register()` ok, `SCULPTR_PT_models` in `bpy.types`.

## 2026-11-30 (session 2026-11-29-t072, T-072 project isolation + durable settings + per-job stage selection)

- Decision: AUTOMATIC import requires ownership of the LIVE Blender runtime — this module's document token AND `scene.session_uid` AND `os.getpid()` still answering the same numbers. A saved `project_path` + scene name is NOT authority; it moved to `recovery_matches`/`belonging` (labels + explicit import only). WHY: reopening a file, a Save As, a second window or a second Blender process is a new document, and the confirmed T-072 cause was `operators._auto_import_poll` claiming the NEWEST completed `generate` row from the GLOBAL transport tree — the archived rows carried no identity at all, so the 4 GLBs still on disk are what every new window imports today. A record whose runtime numbers no longer match is refused even when its token reads alike: that is the PID-reuse guard on this side.
- Decision: import idempotency comes from the object custom property `sculptr_job` written on every object an import added, read back by scanning `scene.objects` (`_imported_objects(scene, job_id)`). WHY: a missed acknowledgement or an interrupted recovery must not add a second copy; the scene answers for itself with no journal, pointer or session to believe, so recovery is idempotent rather than best-effort. Two rejected alternatives: a session-scoped set (dies with the session) and `obj.meta_data` — Blender 5.2 `bpy.types.Object` has NO `meta_data` (AttributeError), while `obj["sculptr_job"] = "gen-abc"` writes and reads back as `str` (probe `unsloth-tmp/t072_marker_probe.py`).
- Decision: the engine's job journal stays the single persistent authority for `import_state`; Blender reports the verdict after verifying real scene objects and the engine persists it. Legacy destination-less rows stay recoverable but are never auto-imported and are NEVER backfilled with project ownership; they can be imported explicitly into the open scene. WHY: inventing ownership for an older build's row would authorize an import into a document that never produced it.
- Decision: settings live in Blender's own user configuration directory `bpy.utils.user_resource("CONFIG", path="sculptr")/settings.json` (schema 1, `global` + `last_used`, atomic via `protocol.atomic_write_json`, debounced 1.0 s, flushed from an `exit_pre` handler). Add-on preferences were rejected. WHY: preferences force Blender to save the user's preferences (and a `.blend` save) as a side effect of a SculptR edit; nothing here writes a `.blend`. Reuse, not duplication: `protocol.atomic_write_json`/`read_json` are the same primitives the job journal uses.
- Decision: the stage set belongs to the JOB, not to the panel. `JobStateWriter._state` writes `workflow` + `geometry_component` into the durable row, continuation commands inherit them, and `stages.stage_view` reads the job's record before the caller's view. WHY: five rows that read the scene's checkboxes moved a stage the moment the user unchecked a toggle mid-run, and the payload said `shape_single` beside a `shape_mv` route (`geometry_component` is chosen by the request's images) — three claims that could disagree. `_workflow_enabled` (the raw checkbox read) stays unchanged; `ui.py` and the Models cards still use it for what they own.
- Decision: `workflow.stage_selection(enabled)` is the stage-selection rule for ONE job, kept apart from `plan`/`plan_is_valid`. WHY: provisioning may legitimately hold both geometry checkpoints (one download transaction), but one request carries one view set and one geometry worker, so a job carrying both modes runs neither and says so with the same sentence at both ends (Generate button, `EngineDaemon._inference`). The registry stays the only requirements source; no second readiness evaluator was added.
- Verified (Blender 5.2.3 LTS e13b728c6880, headless): `bpy.app.handlers` collections `load_pre`/`load_post`/`load_post_fail`/`blend_import_pre/post`/`save_pre/save_post`/`undo_pre/post`/`depsgraph_update_post` exist; there is NO `bpy.app.data_py_*` and NO `bpy.app.handlers.run_function` in 5.2; `bpy.data` exposes ONLY `filepath` ("" when unsaved) and `is_saved` — no `file_write`/`file_load`/`file_save`/`file_open`, so a headless project-open simulation is impossible and handler wiring is proven by registration counts only. `bpy.context.scene.session_uid` is an int (probe 34). `bpy.app.timers` remain the only legal main-thread scene-edit hook.
- Suite: 590 → 601 (T-071) → 616 (Phase A, +13 `tests/test_project_ownership.py`) → 624 (review decisions, +8 `tests/test_import_ownership.py`) → `Ran 635 tests in 53.025s OK` (Phase B, +11 `tests/test_per_job_stage_selection.py`). Restated, never weakened: the path-match authorization test became `test_a_reopened_saved_project_is_labelled_but_never_authorized`; `test_result_keeping_and_recovery.py`'s `_import_glb` fake gained the `job_id` argument. Cross-module stub collision required re-pinning `ownership.bpy`/`persistence.bpy` at TEST time — `unittest discover` imports every module before running any test, so a module-level pin loses.
- P5 (T-072): external artifact locations are references, verified before registration (digest+length+companions), answered by the single readiness authority with `source/place`, propagated into inference through `model_directory` + `artifact_paths`, asserted by the backend loader, protected from cleanup, and switchable transactionally; suite 688 OK.
