# Project Handoff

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

- **Last updated:** 2026-11-22 15:55 -- session 2026-11-22-w7p4 (T-047h first real Hunyuan 2.1 CUDA
  inference; commits `b937114` launcher arg, `367e243` staging discovery + 2 tests, `4faf38f` state
  forwarding, `2911c1d` timm pin; suite `Ran 286 tests in 24.3s OK` exit 0; `graphify update .` run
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
