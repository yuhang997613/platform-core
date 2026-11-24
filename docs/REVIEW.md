# Deep Review — weave-core

**Reviewed:** 2026-11-24 · commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`
(export of 2026-11-24T16:51:27+0800)
**Reviewer:** automated deep-review pass (replaces the failed earlier attempt
that produced no artefacts)
**Verdict:** **library subset runs; integration needs siblings.**
`verify.py` is green because it is a hash/syntax gate; 26 of 28 modules execute
their own demo successfully, the fabric/energy model runs end to end, and the
only behavioural test suite that covers this slice (12 tests, in `weave-os`)
passes 12/12 — but the composition entry points (`weave_hub`, `weave_stack`)
are not in this repository, two module demos crash, and no test runs in CI.

## 1. Method

1. Read the export metadata first (`PROVENANCE.json`, `verify.py`, `Makefile`,
   CI, `DEPENDENCIES.md`) to learn what "verified" means here.
2. Enumerated the tree and reconciled it against `PROVENANCE.json`: 34 entries =
   28 root modules + `weave_spec.json` + `weave_energy_report.json` +
   3 example scripts + `examples/__init__.py`. (`verify.py` itself, the docs and
   the tooling files are not provenance entries.)
3. Read the first 40 lines of all 29 root `*.py` files (28 modules + `verify.py`)
   and read `weave_spec.py` and `weave_fabric.py` in full. Cross-read
   `weave_security`, `weave_chip_adapter`, `weave_detect`, `weave_plugin`,
   `weave_event`, `weave_workflow` at the points where claims were made.
4. Because `weave_hub.py` / `weave_stack.py` are absent, read them **read-only**
   in `weave-os` to recover composition order and the class-name contract
   (§4 of the architecture document). Nothing outside `weave-core` was modified.
5. Ran the static check, the import matrix, every module demo, the example
   scripts, the external test suite, and the API computations quoted below.
   Every command in §3 was executed in this session; exit codes are the real
   ones. Logs were kept under `%TEMP%` (`wc-*.log`).
6. Rewrote `README.md`, `docs/ARCHITECTURE.md`, this file, and added
   `Makefile` targets (`imports`, `smoke`, a real `test`), `pyproject.toml`
   (metadata, optional extras, flat-module list, pytest rootdir) and a CI import
   step. No module was modified: `python verify.py` still reports
   `provenance ok`, i.e. all 34 exported files still hash to their recorded
   SHA-256.

**Out of scope:** fixing the two broken demos, adding real TLS, reconciling the
two hardware specifications, porting `weave_hub` into this repository. This pass
documents and gates; it does not re-engineer.

## 2. Files read

| Group | Files |
|---|---|
| Metadata | `PROVENANCE.json` (248 lines), `verify.py` (full), `Makefile`, `.gitignore`, `.gitattributes`, `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `DEPENDENCIES.md`, `.github/workflows/ci.yml`, `docs/ARCHITECTURE.md` (stub, 39 lines), `README.md` (stub, 80 lines) |
| Modules, first 40 lines | all 29 root `*.py` |
| Modules, full | `weave_spec.py` (908), `weave_fabric.py` (1045) |
| Modules, targeted | `weave_security.py:45-89`, `weave_chip_adapter.py:30-159, 560-609`, `weave_detect.py:180-219`, `weave_plugin.py:40-109`, `weave_event.py:86-170`, `weave_workflow.py:96-175`, `weave_proto.py:88-119` |
| Examples | `weaving_e2e.py:1-60` (import block), `flock_demo.py:1-20`, `weaving_8_subsystem.py` (import block via AST) |
| Sibling, read-only | `weave-os/weave_hub.py` (imports, class list), `weave-os/weave_stack.py:95-209` (`STACK_DEFINITION`, `_loader_for`, `_load_module`), `weave-os/tests/test_weave_proto.py` (full), `weave-tooling/scripts/weave_bench.py:1-25` |

Not read in full: the remaining 26 modules (only their docstrings, imports,
class/function inventory and demo output). Statements about their internals are
marked where they rely on those surfaces only.

## 3. Command log

Run from `dist/github-repos/weave-core` unless noted.

| # | Command | Exit | Output (trimmed) |
|---|---|---:|---|
| 1 | `python verify.py` | 0 | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` |
| 2 | `python -c "import weave_cache, weave_config, weave_event, weave_queue, weave_spec; print('core ok')"` | 0 | `core ok` |
| 3 | `python -c "import weave_hub"` | 1 | `ModuleNotFoundError: No module named 'weave_hub'` |
| 4 | `python -c "import weave_stack"` | 1 | `ModuleNotFoundError: No module named 'weave_stack'` |
| 5 | `cd ../weave-os; python -c "import weave_hub"` | 1 | `File ".../weave-os/weave_hub.py", line 12` → `from word2wave import Word2Wave` → `ModuleNotFoundError: No module named 'word2wave'` |
| 6 | `cd ../weave-os; python -c "import weave_stack; print('stack ok', weave_stack.WeaveStack)"` | 0 | `stack ok <class 'weave_stack.WeaveStack'>` |
| 7 | per-module `python -c "import <m>; print('OK')"` × 28 | 0 ×28 | all `OK` |
| 8 | per-module `python -X utf8 <m>.py` × 28 | 0 ×26, 1 ×2 | 26 × exit 0 (most end with `[PASS] <module>: … ready`); `weave_proto` → `IndexError: index out of range`; `weave_display` → `NameError: name 'WeaveDisplay' is not defined` |
| 9 | `python -m pytest examples -q` *(before `pyproject.toml` existed)* | 2 | `ERROR ..\..\.. - FileNotFoundError: [WinError 2] … 'C:\...\WeaveSummer\.dsh_tmp'` / `Interrupted: 1 error during collection` |
| 10 | `python -m pytest examples -q --rootdir=. -p no:cacheprovider` *(also before)* | 2 | same collection error — `--rootdir` did not help |
| 10b | `python -m pytest examples -q -p no:cacheprovider` *(after `pyproject.toml`)* | 5 | `no tests ran in 0.01s` (same for plain `python -m pytest -q`) |
| 11 | `python examples/weaving_e2e.py` | 1 | `ModuleNotFoundError: No module named 'weave_bridge'` |
| 12 | `python weave_fabric.py` | 0 | `Spec valid: True` … `Fabric: 16×16 = 256 PCUs` … `After release: active cranes = 0` |
| 13 | `python weave_detect.py` | 0 | 66 lines ending `✕ [L3 Inference] setup: No module named 'weave_os'`, `✕ [L2 NLP] … 'word2wave'`, `✕ [L1 Desktop] … 'weave_web'` |
| 14 | `cd ../weave-os; $env:PYTHONPATH=…\weave-core; python tests\test_weave_proto.py` | 0 | `12/12 passed` |
| 15 | `python -c "from weave_chip_adapter import ChipSpec; print(ChipSpec().theoretical_tops)"` | 0 | `152698.9` (docstring says `152.7 TOPS`, headline `100K TOPS`) |
| 16 | `cd %TEMP%; $env:PYTHONPATH=…\weave-core; python -c "import weave_energy; print(weave_energy.generate_report()['scales'])"` | 0 | `energy module ok`, `scales: 5` (run outside the repo so the report JSON was not rewritten) |
| 17 | `python verify.py` (re-run after all documentation changes) | 0 | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` — all 34 exported files still match their recorded SHA-256 |

Notes on what these commands do **not** prove:

- #1 does not import or execute anything beyond `py_compile`; a module can be
  syntactically perfect and still crash (see F2).
- #9/#10 fail before collection because the workspace root contains a `.dsh_tmp`
  junction (`Target: D:\AgentCache\WeaveSummer_dsh_tmp`) whose target does not
  exist; pytest aborts inside `genericpath.samefile`. This is an environment
  artefact, not a repository defect, and pinning the rootdir in `pyproject.toml`
  removes it (#10b). Either way the repo has **zero** `def test_` functions in
  `examples/`.
- `make` is not installed in the review environment, so `make imports`,
  `make smoke` and `make test` were validated by executing their command lines
  by hand (#7, #8, #14). `make smoke` is expected to print `26/28 modules ran
  their demo` and exit non-zero until F2 is fixed.
- #14 passes because `weave-core` is the only repository that contains
  `weave_proto.py` (hash `ab85760a…`, matching provenance), so the import
  resolves to this slice.

## 4. Findings

Severity is about consequence for a consumer of this repository, not about
style.

### F1 — Critical — The composition entry points are not in the repository

`weave_hub.py` (1 241 LOC, `class Weave_hub`) and `weave_stack.py` (748 LOC,
`class WeaveStack`) live in `weave-os`. From this tree:

```
$ python -c "import weave_hub"
ModuleNotFoundError: No module named 'weave_hub'          (exit 1)
$ python -c "import weave_stack"
ModuleNotFoundError: No module named 'weave_stack'        (exit 1)
```

The README inherited from the export advertised "unified hub/stack/fabric
specs" as if the hub were here. Evidence for where composition order comes from
instead: `weave_hub.py:12` starts with `from word2wave import Word2Wave`, so in
a partial checkout the hub fails on the *sibling*, 9 imports before it reaches
this slice.

*Fix:* state the boundary in the README (done), or vendor `weave_hub`/`weave_stack`
into the slice if this repository is meant to be the integration unit.

### F2 — Critical — `verify.py` is green while 2 of 28 modules crash at runtime

`verify.py` checks three things: provenance SHA-256, `py_compile`, and README
link resolution. It never imports or runs a module. Two demos fail today:

```
$ python weave_proto.py
  File "weave_proto.py", line 90, in parse_ip
    flags = data[47]
IndexError: index out of range                                  (exit 1)

$ python weave_display.py
NameError: name 'WeaveDisplay' is not defined.
Did you mean: 'Weave_display'?                                  (exit 1)
```

Both are one-line defects:

- `weave_proto.parse_ip` guards the TCP path with `len(data) >= 28` but reads
  `data[47]`; the demo packet is 44 bytes. The external suite passes because its
  fixture pads to ≥48 bytes — a textbook case of a test that encodes the bug.
- `weave_display`'s `__main__` instantiates `WeaveDisplay`; the class is
  `Weave_display`.

*Fix:* `len(data) >= 48` in the TCP branch, rename the demo instantiation, and
add an execution step to CI (`make smoke`).

### F3 — High — No behavioural tests in the tree; CI executes nothing

- `examples/` contains 0 `def test_` functions; there is no `tests/`, no
  `conftest.py`, no pytest configuration.
- `Makefile:test` is an alias for `verify.py`.
- `.github/workflows/ci.yml` runs `python -m compileall -q .` and
  `python verify.py` — both static.
- The only behavioural suite covering the slice is
  `weave-os/tests/test_weave_proto.py` (12 tests, 240 lines). It passes 12/12
  against this repository when `PYTHONPATH` includes it (#14). It also
  demonstrates the value: it is the only reason `weave_proto`'s PE/DXBC/IP
  parsing is known to work at all.

*Fix:* import the suite (or move it) into the slice and add `make test`.

### F4 — High — Import failures degrade silently by design

Four independent mechanisms hide a missing sibling:

| Location | Mechanism | Consequence |
|---|---|---|
| `weave_detect.py:192` | `_import()` returns `None` on `ImportError` | detector reports "not available" and exits 0 (#13 shows three `✕` layers, exit 0) |
| `weave_detect.py` | 35 `except Exception` blocks that record a `FAIL` check | the process-wide exit status never reflects failures |
| `weave_chip_adapter.py:575` | `except ImportError: return None` in `bridge_to_global_toolchain` | caller cannot tell "no toolchain" from "bridge broke" |
| `weave_security.py:61,72` | `except ImportError: return None` in `aes_gcm_decrypt` / `chacha20_encrypt` | a decrypt failure is indistinguishable from a missing library |
| `weave-os/weave_stack.py:170` | `except Exception: … return None` in `_load_module` | the 19-layer stack "starts" with `None` layers |

This is defensible for a demonstrator (partial checkouts must not abort), but it
must be documented, and at minimum the exit code or a summary should reflect
degradation.

### F5 — Medium — No packaging; nine modules mutate `sys.path` at import

13 `sys.path.insert(0, …)` calls: `weave_memory`, `weave_fs`, `weave_db`,
`weave_search`, `weave_observability`, `weave_security`, `weave_compiler`,
`weave_scheduler`, `weave_detect`, plus 4 in `examples/`. Any importer gets the
repository root prepended to `sys.path` as a side effect. There is no
`pyproject.toml`, no `requirements.txt`, and therefore **no declaration** that
`weave_chip_adapter` and `weave_detect` need `numpy`, that `weave_energy_plot`
needs `matplotlib`, or that `weave_security` optionally uses `cryptography`.
That is why `pyproject.toml` was added by this review (metadata + optional
extras only; the modules remain flat and uninstalled).

### F6 — Medium — Domain-switch FSM never completes

`WeavePCU.request_domain_switch()` (`weave_fabric.py:174`) increments a counter
and sets `domain_switch_pending`. `complete_domain_switch()` (`:182`) is:

```python
if self.domain_switch_pending:
    self.current_domain = self.current_domain  # updated externally
    self.domain_switch_pending = False
```

The assignment is a no-op, so a PCU that is scheduled onto a different domain
keeps its old `current_domain` unless it happens to be taken by the borrow path
in `_l2_cluster_alloc`, which assigns `pcu.current_domain = domain` directly
(`:815`). `active_pcus_in_domain()` and the per-domain statistics therefore
under-report domain changes.

*Fix:* `self.current_domain = self._pending_domain` (store the target), or drop
the FSM and mutate directly.

### F7 — Medium — "5-level scheduler" implements 4 levels + 1 stub

`_l1_tunnel_setup` (`weave_fabric.py:849`) is `pass` with the comment "in
hardware this would program barrier_cnt registers; in model we just track
allocations", and the allocation it receives is already recorded. The L5 check
is only a 2× power-budget comparison (`:664`), not an optimiser. Describing the
scheduler as five-level without that caveat overstates what the model does.

### F8 — Medium — Duplicated or overlapping subsystem implementations

| Overlap | Evidence |
|---|---|
| DAG workflow ×2 | `weave_workflow.Workflow.run()` (level-by-level, retries, skip-on-failure) and `weave_scheduler.WorkflowDAG` with `add_task`/`topo_sort`/`run` (same problem, different state machine) |
| Cache ×3 | `weave_cache` (LRU/LFU/TTL) vs page cache in `weave_fs` ("页缓存 (LRU)") vs `weave_memory` (TLB/pool) |
| x86 → QIS translation ×2 | `weave_proto.parse_x86` and `weave_compat._jit_x86` both map `0x90→NOP`, `0xb8→MOV`, `0xeb→JMP`, with different output spellings (`QOP.QRN` vs `SYS.NOP`, `TMR` vs `TMR eax=…`) |
| Eventing ×2 | `weave_event` (pub/sub + history) vs `weave_queue` (topic queues + retry) — non-overlapping enough to keep both, but the boundary is undocumented |
| Ports/adapters ×2 | `weave_display` (PNG writer) vs `weave_energy_plot` (matplotlib PNG writer) |

*Fix:* declare one owner per concern in `docs/ARCHITECTURE.md` and mark the
others legacy (as `weave_compiler` already does).

### F9 — Medium — Two incompatible hardware narratives, and a 1 000× unit error

| Source | Process | PCUs | Clock | Power | Peak |
|---|---|---:|---|---:|---|
| `weave_spec.WEAVE_SCALES["FABRIC_16X16"]` + `PCU_CORE` | SMIC 22FDX | 256 | 1 GHz | 128 mW | 2.048 TOPS |
| `weave_chip_adapter.ChipSpec` | 4 nm GAA | 14 912 | 5 GHz | 217 W | computed 152 698.9 TOPS |

`weave_chip_adapter.py`'s own docstring says "理论峰值: 152.7 TOPS" and "100K
TOPS", while `ChipSpec().theoretical_tops` evaluates to **152 698.9** (152.7
KTOPS) — a 1 000× mismatch between prose and code (#15). Both the 256-PCU and
the 14 912-PCU chip are described as the target hardware, and `weave_spec`'s
`verify_spec()` checks neither the power model nor this cross-module
consistency.

### F10 — High — Security posture is demonstrative, and partly mislabelled

- `weave_security.TLSEngine` is a **handshake simulation** ("TLS 1.3 握手模拟",
  `:9`, `:206`): it produces a transcript dict, not a TLS session. Any consumer
  treating `Weave_security.tls_connect()` as transport security is misled.
- `weave_plugin` advertises "沙箱: 插件隔离执行" (`:8`) but `PluginManager` only
  holds instances and calls `importlib`; there is **no** isolation, subprocess,
  or permission model. Plugin code runs in-process with full privileges.
- AES-GCM/ChaCha return `None` when `cryptography` is missing (F4), so
  "encryption enabled" cannot be distinguished from "library absent".
- `weave_net` opens raw UDP/TCP sockets (`socket.socket`, `sendto`) with no
  authentication, no TLS wrapper and no destination allow-list.
- `JWTEngine` signs with a hard-coded `{'alg': 'HS256'}` header (`:98`) although
  the class advertises HS256 **and** RS256; the secret defaults to
  `os.urandom(32)` per instance (`:87`), so tokens do not survive a restart and
  cannot be verified by another process.

Positive: no `eval`, `exec`, `pickle`, `subprocess`, `os.system` or
`shell=True` anywhere in the slice (grep over all 28 modules, 0 matches), no
committed secrets, and `SECURITY.md` is honest that this is research code.

### F11 — Low — `weave_energy.py` rewrites a provenance-tracked artefact

`weave_energy.py:626` opens `weave_energy_report.json` for writing in its
`__main__` block. That file is a provenance entry with a recorded SHA-256, so
running the demo inside the repository makes `python verify.py` fail its hash
check — i.e. executing the code can break the build gate. Verified by reading
the source; the run in #16 was deliberately performed from `%TEMP%` for this
reason (and `verify.py` still hashes every provenance file, #17).

*Fix:* write to a temp path or behind `--out`.

### F12 — Low — Concurrency is unprotected except in two modules

`weave_queue` (Lock at `:75`) and `weave_scheduler` (Locks at `:143`, `:269`,
worker thread at `:317`) synchronise. `weave_event`, `weave_cache` and
`weave_stream` import `threading` but never use it: `EventBus._history`,
`_stats`, `_subscribers` and `WeaveCache._entries` are mutated with no lock.
`EventBus._next_event_id` / `_next_sub_id` are **class-level** counters, so all
bus instances share one id space (and one race). Publishing from two threads can
drop history entries or corrupt statistics.

### F13 — Informational — Reviewer's brief vs the actual export

The brief described "34-file / 34 `.py`" modules. The export contains
**28 root modules** plus `verify.py` (29 root `.py`), 2 JSON artefacts and 4
example files — 34 provenance entries in total. Module counts in this review use
28. `PROVENANCE.json` `file_count: 34` is correct for the export; the
discrepancy was in the brief.

### Environment note — pytest's rootdir used to abort collection

Before this review, `python -m pytest examples -q` exited 2 before collecting
anything: `FileNotFoundError … 'C:\...\WeaveSummer\.dsh_tmp'`, a junction with a
missing target at the workspace root (`--rootdir=.` did not help either). Adding
`[tool.pytest.ini_options]` to `pyproject.toml` pins the rootdir to this
repository, so pytest now completes and answers honestly: **exit 5,
`no tests ran`** — independent confirmation of F3. The junction is an artefact of
the review workspace, not a defect of `weave-core`; a clean checkout never had
the problem.

## 5. What is genuinely good

1. **The specification is executable and self-verifying.** `weave_spec.verify_spec()`
   cross-checks instruction count/uniqueness, 7 domains, 256-PCU partition sum,
   8 experts, 12 FSM steps, mesh dimensions and flit bit widths; `python
   weave_fabric.py` starts with `Spec valid: True` and then exercises 8 tasks
   across 7 domains, an XY route and 5 evolution steps (#12, exit 0).
2. **The class-name contract with the hub holds.** All 20 modules and every
   class name `weave_hub.py` imports exist here with the expected spelling —
   `Weave_security`, `Weave_db`, `WaveMemory`, `WeaveChipAdapter`, … (verified
   by symbol search; table in `docs/ARCHITECTURE.md` §4).
3. **26/28 demos pass** and most print a machine-checkable `[PASS] …` line; the
   failure modes are localized one-liners, not missing subsystems.
4. **Provenance is airtight.** Every one of the 34 files re-hashes (command #1),
   and the review itself left the tree byte-identical (#17).
5. **No shell/eval hazards** in 13 406 lines of code.
6. **Documentation density inside the modules is high** (module docstrings
   enumerate capabilities and cite the RTL files they model), which made this
   review tractable.

## 6. Verdict

> **Library subset runs; integration needs siblings.**

- The slice is a **library of independent modules**, not a runnable system:
  28/28 import, 26/28 demo-run, 0 tests, no entry point.
- The **model path** (`weave_spec` → `weave_fabric` → `weave_energy`) is real,
  self-contained and verified.
- **Composition** (`weave_hub`, `weave_stack`) exists only when `weave-os` and
  `weave-neuro`/`weave-gpu`/`weave-rtl` are checked out beside this repository;
  the hub's first hard dependency is `word2wave`.
- **`python verify.py` PASS is not a quality signal** — it is a
  provenance/syntax gate. Use `make imports` and `make smoke` for behaviour.

Release readiness for the *documentation* goal: met (three docs rewritten,
commands reproducible, no exported file modified). Release readiness for the
*code*: not assessed as shippable — F2, F6, F10 and F11 should be fixed before
anyone consumes these modules outside the portfolio.

## 7. Reproduction

```bash
cd dist/github-repos/weave-core
python verify.py                                             # PASS
make imports                                                 # 28/28 OK
make smoke                                                   # 26 pass / 2 fail
python -m pytest -q                                          # exit 5, no tests
python weave_fabric.py                                       # exit 0
python -c "import weave_hub"                                 # exit 1 (sibling)
cd ../weave-os && PYTHONPATH=../weave-core python tests/test_weave_proto.py
                                                             # 12/12 passed
```

Logs from this review are in `%TEMP%\wc-*.log` (`wc-fabric.log`,
`wc-weave_proto.log`, `wc-detect.log`, one per demo).
