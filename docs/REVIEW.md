# Review — Platform Runtime & Services

Deep review of `platform-core` at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`
(extracted `2026-11-25T00:48:11+0800`, 37 provenance files, 686,252 bytes).
Environment: Windows, CPython 3.13.5, `numpy` 2.1.3 installed, no network used.

## Verdict

**Sound as a runtime/model package, mis-described in places, and under-tested at the level
where its defects actually live.**

- The contract layer is genuinely single-source: `weave_spec.json` is JSON-equal to the
  exporter output, `verify_spec()` holds, and both machine models (`fabric`, `energy`)
  import the spec rather than duplicating constants.
- All 26 modules import (26/26), 24 of them with the standard library only, and 23 of 26
  standalone demos exit 0. That is a strong baseline for flat modules of this size
  (12,332 lines).
- `verify.py` passes — but it only hashes, compiles and checks links, so three real defects
  (`weave_proto` crash, codec binary asymmetry, unenforced workflow timeout) sail through
  it. CI has been extended with an import matrix and smoke demos to close that.
- Several docstrings advertise behaviour that is not implemented (async event dispatch,
  queue file persistence, config hot-reload, plugin sandboxing, stream backpressure,
  session windows, workflow timeouts). The code is fine; the claims are not.
- `weave_stack` defines 19 layers but reports success for all of them even when 8 loaders
  return `None`, so its `19/19 OK` banner is not evidence of anything.

Nothing in this review modified a kernel: all `weave_*.py` bytes are frozen by
`PROVENANCE.json`. Only `README.md`, `docs/*.md`, `Makefile` and
`.github/workflows/ci.yml` were touched.

## Method

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Self-check baseline | `python verify.py` | `ok provenance / ok python-compile / ok readme-links / PASS`, exit 0 |
| 2 | Prescribed import subset | `python -c "import weave_cache, weave_config, weave_event, weave_queue, weave_spec"` | `IMPORT-SUBSET-OK`, exit 0 |
| 3 | Import every module | loop over `weave_*.py` via `importlib` with cwd on `sys.path` | 26/26 OK |
| 4 | Dependency-free import | same loop with `sys.modules['numpy'] = None` in a child process | 24/26 OK; fails: `weave_detect`, `weave_chip_adapter` |
| 5 | Standalone demos | `python <module>.py` for 21 offline-safe modules | 20 × exit 0, 1 × exit 1 (`weave_proto`) |
| 6 | Fabric model | `python weave_fabric.py` | exit 0: 256 PCUs, 8 tasks allocated, 4 cross-domain borrows, 30-hop route = 240 ns |
| 7 | Stack orchestration | `python weave_stack.py` | exit 0: 19/19 layers "OK", integration detect 93/107 checks, 23/37 layers |
| 8 | Detection harness | `python weave_detect.py --level smoke` | exit 0: 92/106 checks (86.8%), 23/37 layers healthy, 14 failures all missing monorepo siblings |
| 9 | Spec export sync | `weave_spec.export_json(tmp)` vs `weave_spec.json` | `identical: True` (12 top-level keys) |
| 10 | Examples / tools | `python examples/*.py`, `python tools/*.py` | 4 × exit 1 (missing monorepo modules), `perf_monitor.py` exit 0 |
| 11 | Behaviour probes | codec binary round-trip, workflow timeout, window type | see F2, F3, F8 |
| 12 | Artefact mutation | `weave_energy.py` in a throw-away copy, then `verify.py` | energy exit 0, raw SHA-256 changed, `verify.py` still `ok provenance` |
| 13 | Python floor | `ast.parse(..., feature_version=…)` over all 35 `.py` files | all parse at 3.8 |

Not executed: `python weave_net.py` (opens real UDP/TCP/HTTP connections — out of scope for
an offline review), `python weave_energy.py` in place (mutates a tracked artefact),
`python tools/weave_display.py` and `python tools/weave_energy_plot.py` (write PNG files,
need matplotlib).

## Positive findings

- **P1 · Contract is real, not decorative.** `weave_fabric` imports 32 symbols from
  `weave_spec`; `weave_energy` imports the spec too; no duplicated opcode or domain tables
  were found in the model modules. `verify_spec()` runs 9 structural checks (the die-area
  check is advisory) and the module has an import-time `assert len(INSTRUCTIONS) == 29`.
- **P2 · Generated artefact is in sync.** `export_json()` output equals the committed
  `weave_spec.json` as parsed JSON (12 top-level keys; the only byte difference is LF on disk
  vs CRLF when regenerated on Windows), so the JSON can safely be treated as derived.
- **P3 · Import graph is almost a forest.** Only four sibling edges exist
  (`fabric→spec`, `energy→spec`, `stack→detect`, `detect→siblings`), and the last two are
  function-local. This is why 24/26 modules are importable with no third-party packages.
- **P4 · Degradation is designed, not accidental.** `weave_detect` and `weave_stack` both
  survive a partial checkout; the detection report names each missing sibling explicitly
  instead of raising.
- **P5 · The fabric model is internally consistent.** Demo allocates 8 tasks across 4
  distinct domains (COMPUTE, RENDER, QUANTUM, SYSTEM) with 4 cross-domain borrows, produces
  per-allocation latency/energy, runs 5 evolution generations, and releases all cranes.
  Numbers are stable across runs except the evolution step, which uses `random` and asserts
  nothing.

## Defects and gaps

Severity: **H** = wrong result or broken entry point, **M** = advertised behaviour missing,
**L** = hygiene/doc drift.

<a id="f1"></a>
### F1 · `weave_proto.py` crashes in its own demo — **H** (demo), L (library)

```text
$ python weave_proto.py
[X86] 4 QIS ops
[DXBC] 7 QIS ops
Traceback (most recent call last):
  File "...\weave_proto.py", line 117, in <module>
    out3 = p.parse_ip(ip)
  File "...\weave_proto.py", line 90, in parse_ip
    flags = data[47]
IndexError: index out of range
exit=1
```

`parse_ip` guards TCP parsing with `if len(data) >= 40:` and then reads `data[47]`; the
demo packet is 40 bytes. Guard should be `>= 48`. The library-level parser is unaffected
for shorter/non-TCP packets, which is why the module still imports and compiles.
**Recommendation:** fix the guard in the monorepo and re-export; until then CI must not run
this demo (it is excluded from `make smoke`).

<a id="f2"></a>
### F2 · `WeaveCodec` binary format does not round-trip — **H**

```text
PROBE codec.binary  encoded=19 decoded={'raw_size': 19}
```

`encode(..., CodecFormat.BINARY)` emits a length-prefixed tag/value stream, but
`_decode_binary` only attempts `json.loads` and falls back to `{'raw_size': n}` — the
encoder's format is never parsed. `CodecFormat.MSGPACK` is also an alias for JSON (no
msgpack encoder), although the docstring lists "MsgPack / Protobuf-like".
**Recommendation:** either implement the decoder to mirror the tag bytes
(`\x01` float64, `\x02` utf-8 string, `\x03` JSON) or reject `BINARY` in `encode`. Add a
round-trip test — this defect is invisible to both `verify.py` and the module demo, which
uses the JSON path only.

<a id="f3"></a>
### F3 · `Step.timeout` is declared but never enforced — **M**

```text
PROBE workflow.timeout configured=0.01s elapsed=0.30s state=success
```

`Workflow.run()` wraps handlers in `try/except` and honours `retry_count`, `retry_delay`,
`condition` and `on_failure`, but never measures step duration against `timeout`. The
docstring promises "重试 / 超时 / 错误恢复" (retry / timeout / error recovery).
**Recommendation:** either enforce with a deadline check (cooperative) or drop the field
from `Step` so the API stops implying behaviour it does not have.

<a id="f4"></a>
### F4 · Queue has no persistence, and `dequeue(timeout)` ignores its argument — **M**

Docstring: "持久化队列: 内存 + 可选文件持久化" (persistent queue: memory + optional file
persistence). Reality: all state is `defaultdict(list)` + `_in_flight` + `_dead_letter`;
`json`, `OrderedDict` are imported and unused; there is no `snapshot`/`load`/`append` path.
`dequeue(topic, timeout=0)` accepts a timeout and returns immediately when the queue is
empty. Priority ordering, delayed delivery, ACK/NACK retry and dead-lettering *are*
implemented and work.
**Recommendation:** correct the docstring; delete the unused `timeout` parameter or honour it
with a short poll loop.

<a id="f5"></a>
### F5 · Config "hot reload" is a key watcher, not a file watcher — **M**

`WeaveConfig.watch(key, cb)` fires only from `set()`. `load_json()` reads the file once and
never records an mtime; nothing polls or watches the path, so editing the JSON in place
changes nothing until `load_json()` is called again. The docstring claims "热加载: watch
配置文件变化自动重载".
**Recommendation:** reword to "change notification for runtime `set()`"; if file watching is
wanted, add an explicit `reload()` and document it as manual.

<a id="f6"></a>
### F6 · Event bus advertises async dispatch; delivery is strictly synchronous — **M**

`publish()` runs every handler inline, in the calling thread, and returns the `Event`.
`threading` is imported but never used; there is no queue, worker or `publish_async`. Two
smaller ordering notes: `once()` subscriptions are appended without re-sorting against
`priority` (so a `once` handler with default NORMAL priority can run after a CRITICAL
`subscribe` handler only because of insertion order), and wildcard `*` subscribers are
concatenated after topic subscribers, so priority is not global.
**Recommendation:** say "synchronous" in the docstring; if async is needed, add a worker
thread plus an explicit `publish_async` and document ordering guarantees.

<a id="f7"></a>
### F7 · Cache: no lock despite `threading` import; O(n) LFU; stale LRU order on overwrite — **L**

`WeaveCache`/`CachePartition` mutate `OrderedDict` state without synchronisation, while
`import threading` suggests otherwise. `EvictionPolicy.LFU` scans every entry on each
eviction; `TTL` eviction removes one expired entry, then falls back to FIFO; `set()` on an
existing key replaces the entry without `move_to_end()`, so recently rewritten keys can be
evicted as if cold.
**Recommendation:** remove the unused import (or add a lock); implement LFU with a counter
heap only if profiling demands it; call `move_to_end` in `set()`.

<a id="f8"></a>
### F8 · Stream "backpressure" is drop-on-full; window types are metadata — **M**

`Stream.source()` uses `put_nowait()` and increments `dropped` when the bounded buffer is
full — no producer is slowed. `Window(size, slide, window_type)` stores `slide` and
`window_type` and only ever flushes when `now - window_start >= size`; sliding and session
semantics are not computed anywhere.
**Recommendation:** call it what it is ("bounded buffer with drop accounting"), and either
implement sliding/session or remove the parameters.

<a id="f9"></a>
### F9 · Plugin manager has no sandbox — **M**

Docstring promises "沙箱: 插件隔离执行". Plugins run as plain in-process objects; there is no
subprocess, no import guard, no capability restriction. `importlib` is imported but unused.
`register_class()` swallows the constructor exception (`except Exception: return False`)
without recording it in `info.error`.
**Recommendation:** drop the sandbox claim; surface the error message in `PluginInfo.error`.

<a id="f10"></a>
### F10 · `examples/` and `tools/weave_hub.py` cannot run in this repository — **H** (for users)

```text
examples/flock_demo.py           exit=1  ModuleNotFoundError: No module named 'papercrane'
examples/weaving_e2e.py          exit=1  ModuleNotFoundError: No module named 'weave_bridge'
examples/weaving_8_subsystem.py  exit=1  ModuleNotFoundError: No module named 'weave_bridge'
tools/weave_hub.py               exit=1  ModuleNotFoundError: No module named 'word2wave'
tools/perf_monitor.py            exit=0
```

These files were extracted with the repository but depend on monorepo packages
(`weave_bridge`, `papercrane`, `weave_summer_os`, `word2wave`, `wave_train`,
`weave_unified`, `weave_render`). `verify.py` compiles them, which creates the impression
they are supported. `ws.cmd` is in the same category: a Windows launcher that resolves
`WEAVE_ROOT` to `..\weave_summer_os` (with a hard-coded fallback absolute path) and boots a
FastAPI server that does not exist here.
**Recommendation:** move `examples/` and `ws.cmd` back to the monorepo, or add a README note
(added) and an `examples/README.md` stating the dependency. CI must not run them.

<a id="f11"></a>
### F11 · Two modules hard-require `numpy` at import time — **M**

With `sys.modules['numpy'] = None`, 24/26 modules still import; `weave_detect.py:27` and
`weave_chip_adapter.py:56` raise `ModuleNotFoundError` because they import numpy at module
scope. Everything else — including `weave_memory`, whose numpy use is function-local — is
standard-library only. This matters for CI runners, which do not ship numpy in a bare
`setup-python` environment.
**Recommendation:** guard numpy imports inside the two modules (function scope or
`try/except ImportError` with a clear message), or declare numpy as a dependency and add it
to CI explicitly. The import matrix in CI treats those two as optional, gated on
`importlib.util.find_spec("numpy")`.

<a id="f12"></a>
### F12 · `weave_stack.init_all()` reports success for failed loaders — **H** (signal quality)

```text
init_all -> True
layers reporting INIT: 19 / 19
instances loaded: 11 ['Chip','Memory','Compiler','Compat','Security','Network',
                      'Database','FileSystem','Search','Observability','Scheduler']
instances None  : 8  ['Quantum','Compute','General','Render','Training','Inference',
                      'NLP','Desktop']
events ERROR    : 8
```

`_load_module()` catches every exception, records an `ERROR` event and returns `None`;
`WeaveLayer.init()` treats a `None` instance as success. The banner therefore prints
`Initialized: 19/19 layers` with `[OK]` for all 19 while 8 layers have nothing to run — and
`init_all()` returns `True`, so `quick_stack()` callers cannot detect a partial stack.
**Recommendation:** return `False` from `init()` when `loader` is set and `instance is None`,
print `[SKIP]`/`[FAIL]` accordingly, and let `init_all()` return a summary
(`loaded/total`) instead of a bool.

<a id="f13"></a>
### F13 · Layer-count drift across the stack — **L**

| Surface | Claim | Reality |
|---|---|---|
| `weave_stack.py` docstring | "18 层编排" | `STACK_DEFINITION` has 19 entries (Chip L19 … Desktop L1) |
| `weave_stack.init_all()` banner | "18 层" | prints 19 lines |
| `weave_stack.status()` / `health()` | "19 层" | correct |
| `weave_detect` report header | "38 层全栈功能检测报告" | summary line says "层级总数: 37" |
| `weave_detect` argparse help | "22-Layer Detection Engine" | 37 layers |

Numbers were edited in prose but not in every string. No functional impact; it makes
cross-referencing layers unreliable.
**Recommendation:** derive the header from `len(self.layers)` / `len(self.LAYERS)`.

<a id="f14"></a>
### F14 · `weave_energy.py` rewrites a tracked artefact — **M** (release hygiene)

In a throw-away copy of the repository:

```text
$ python weave_energy.py          # exit 0
HASH_BEFORE=77D3B9F33C6C1B14DE6F4608D6C5EE3F956FD9450A619E40C1DB2DFEA35411F6
HASH_AFTER =324807C890DBB4D0FBFB5324F54033E61993492030C7BFEAF48A230146FFF161
SAME_CONTENT=False  MTIME_CHANGED=True
$ python verify.py
ok   provenance
```

Raw bytes differ (the exporter writes CRLF on Windows) while `verify.py` hashes a
newline-normalised copy, so the self-check still passes. That coincidence is the only reason
this demo is safe; it also explains why `PROVENANCE.json` stores two different hashes for the
five text artefacts (`source_sha256` is the monorepo CRLF original, `sha256` the normalised
export).
**Recommendation:** keep it out of CI (done) and add `--dry-run`/`--out` flags in the
monorepo so the demo never writes into the checkout.

<a id="f15"></a>
### F15 · `verify.py` does not exercise imports — **H** (process)

The three checks are hashes, `py_compile` and README links. None of F1–F3 would be caught:
`weave_proto` compiles and its demo is not run; `weave_codec`'s binary path is never used;
`weave_workflow`'s timeout is never exercised. The old CI inherited exactly this blind spot.
**Recommendation:** the new CI adds an import matrix (24 dependency-free modules
unconditionally, the 2 numpy-backed modules gated on numpy being importable) plus a smoke
target. Behavioural assertions still belong in the monorepo, where kernels are not frozen.

<a id="f16"></a>
### F16 · Three schedulers with overlapping vocabularies — **L** (architecture)

| Module | Concept | Scope |
|---|---|---|
| `weave_fabric.WeaveScheduler` | hardware 5-level (L5…L1), `PoolTask`/`PoolAllocation`, cranes | PCU allocation |
| `weave_scheduler.Weave_scheduler` | cron expressions, priority queue, DAG groups, threads | OS-like task scheduling |
| `weave_workflow.WorkflowEngine` | DAG steps, conditions, retries, state machine | application orchestration |

They share names (`Task`, `Workflow`, `priority`) but no types, and a caller cannot hand a
`weave_workflow.Step` to `weave_scheduler.WorkflowDAG`. Cross-references appear in
`weave_stack` only as pipeline stages.
**Recommendation:** document the intended split (done in ARCHITECTURE §2), or unify on
`WorkflowDAG`/`Task` and make the fabric scheduler consume it.

<a id="f17"></a>
### F17 · Legacy compiler kept in the runtime package — **L**

`weave_compiler.py` (714 lines) states in its own docstring that it is "LEGACY v1: 已被
qsl_compiler_v2.py 完全替代" (fully replaced by `qsl_compiler_v2.py`, absent here). It is
imported only by `weave_detect`'s Compiler check and `weave_stack`'s L14 loader.
**Recommendation:** keep only if the detection layer still certifies it; otherwise drop the
module and the two references, saving ~714 lines and the "two compilers" ambiguity.

<a id="f18"></a>
### F18 · No packaging manifest, no declared Python floor — **L**

There is no `pyproject.toml`/`setup.cfg`; modules are imported from the checkout. All 35
Python files parse with `feature_version=(3, 8)`, but nothing enforces a floor and CI pins a
single interpreter (3.13). This was left unchanged deliberately: adding a build backend here
would produce an installable distribution whose provenance hashes no longer describe the
import path, and the flat-module layout is intentional (ARCHITECTURE §1).
**Recommendation:** if a floor is wanted, declare it in CI with a matrix (3.9 + 3.13) rather
than splitting the repository into a package.

<a id="f19"></a>
### F19 · Spec verification is advisory for two classes of error — **L**

`verify_spec()` returns `valid: True` with one warning (fabric die area 17.16 mm² outside the
expected 20–50 mm² band). Area and power are therefore not gated, and `export_json()` is not
compared against the committed JSON by any check — a stale artefact would go unnoticed.
**Recommendation:** add a `--check-artifact` mode to `verify.py` that re-exports to a temp file
and compares; that is a 10-line change and would make P2 permanent. (Not done here: it would
modify `verify.py`, which is outside this review's write scope.)

<a id="f20"></a>
### F20 · Documentation drift in the extracted README — **L** (fixed by this review)

The generated README claimed `(root) 33 files, 638 KiB`, `examples 4 files`, `37 files,
0.7 MiB`. The checkout has 46 files, 37 of them covered by provenance (686,252 bytes), 9
uncovered (`README.md`, `LICENSE`, `Makefile`, `verify.py`, `.gitattributes`, `.gitignore`,
`.github/workflows/ci.yml`, `docs/`). The rewrite replaces the inventory with a real service
catalogue and an explicit provenance section.

## What this review did not verify

- **Wire-level behaviour of `weave_net`** — TCP/UDP/HTTP paths were read, not run (no
  network by task rule).
- **Crypto correctness of `weave_security`** — the API was read and its demo ran, but AES-GCM
  and the TLS model were not validated against test vectors. It should be assumed
  educational, not safe.
- **Numerical accuracy of `weave_energy`** — the model runs, but its coefficients were not
  cross-checked against the hardware team's data; the report is an artefact of the spec, not
  an independent measurement.
- **Any module on Python 3.9–3.12** — only syntax compatibility was checked, not runtime.
- **Monorepo integration** — `weave_os.weave_ai`, `weave_unified`, `weave_render`,
  `word2wave`, `papercrane` are not present, so the 8 missing stack layers and 14 failing
  detection layers could not be exercised.

## Recommended follow-up order

1. Fix `parse_ip` guard (F1) and the codec binary decoder (F2) in the monorepo; add
   round-trip tests.
2. Make `init()` fail on `None` instances and let `init_all()` return a loaded/total summary
   (F12) — it currently hides real failures.
3. Correct the six docstrings that promise unimplemented behaviour (F4–F9) or implement the
   missing paths.
4. Guard numpy imports (F11) so CI can import all 26 modules, then widen the matrix.
5. Prune or relocate `examples/`, `tools/weave_hub.py` and `ws.cmd` (F10).
6. Add artefact-sync checking to `verify.py` (F19) and unify layer counts (F13).
