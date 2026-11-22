# Todos

## Active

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
