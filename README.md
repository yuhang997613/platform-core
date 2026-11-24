# Platform Runtime & Services

[![CI](https://github.com/yuhang997613/platform-core/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/platform-core/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> One repository, one subproject — part of a [29-repository research portfolio](https://github.com/yuhang997613?tab=repositories).

The runtime half of WeaveSummer: one **single source of truth** (`weave_spec.py`), one
**simulated heterogeneous fabric** (`weave_fabric.py`), one **stack orchestrator**
(`weave_stack.py`), and twenty **service kernels** — cache, config, event bus, plugin,
queue, workflow, stream, codec, memory, net, fs, db, security, search, observability,
scheduler, i18n, proto, compat, compiler — that run on a stock CPython interpreter.

26 root modules · 12,332 lines · every module ships a `__main__` demo ·
24 of 26 import with the standard library only.

Deeper material: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[docs/REVIEW.md](docs/REVIEW.md) · [docs/LAYOUT.md](docs/LAYOUT.md).

## What

A flat, dependency-light Python runtime package. There is no package directory, no
`__init__.py`, no console entry point: each `weave_*.py` sits at the repository root and
is imported by module name (`import weave_cache`). That shape is deliberate — it matches
how the WeaveSummer monorepo loads services (path-injected flat modules) and it keeps the
export hashes in `PROVENANCE.json` meaningful.

Two kinds of code live here:

| Kind | Modules | Character |
|---|---|---|
| **Platform core** | `weave_spec`, `weave_fabric`, `weave_stack`, `weave_detect`, `weave_energy`, `weave_chip_adapter` | Frozen hardware/software contract, mesh + scheduler model, 19-layer orchestration, probe harness, energy model, chip resource mapping |
| **Service kernels** | the remaining 20 `weave_*.py` | Self-contained in-process implementations of the usual platform services (cache, config, bus, queue, workflow, stream, codec, memory, net, fs, db, security, search, observability, scheduler, i18n, proto, compat, compiler, plugin) |

## Why

The monorepo grew a service per concern, then a second implementation per layer, then a
detection harness that had to probe all of them. Three problems followed, and this
repository is the answer to all three:

1. **Contract drift.** `weave_spec.py` is the only place where instruction encodings,
   domain partitions, scale tables, memory timing and MoE parameters are written down.
   `weave_fabric.py` imports it instead of re-deriving constants; `weave_spec.json` is a
   JSON-identical export of it (verified: `export_json()` reproduces the committed document;
   bytes differ only in newline style, LF on disk vs CRLF when regenerated on Windows).
2. **Hidden coupling.** Service modules must be usable alone, so the sibling-import graph
   is kept almost empty: only `fabric → spec`, `energy → spec`, `stack → detect`, and
   `detect → (optional siblings, lazily)`. Everything else is independent.
3. **No behavioural gate.** `verify.py` proved the checkout was untampered and compilable,
   not that anything imported. CI now additionally runs an import matrix over every module
   that is dependency-free, plus offline smoke demos.

The kernels are *in-process service models*, not adapters to Redis/Kafka/Postgres. They
exist so the higher layers (`weave_stack`, `weave_detect`) can be exercised end-to-end
with zero external infrastructure. See [Limitations](#limitations) for where that line sits.

## Service catalogue

`Siblings` = modules from this repository that the module imports at import time.
`Demo` = exit code observed from `python <module>.py` in this checkout (Windows,
CPython 3.13.5); `n/a` means the demo was deliberately not executed and why.

### Platform core

| Module | Responsibility | Primary public API | Siblings | Demo |
|---|---|---|---|---|
| `weave_spec.py` | Single source of truth: QIS v3.0 ISA (29 instructions / 9 families), 7 runtime domains, 256-PCU partition, 5 physical domains + 12-step FSM_5D, eMRAM hierarchy, 7 weave scales (4 → 65,536 PCUs), 8 MoE experts, 5-level scheduling enums, MMIO map, message types | `INSTRUCTIONS`, `DOMAIN_CONFIGS`, `WEAVE_SCALES`, `EXPERT_PROFILES`, `MEM`, `NOC`, `MOE_ROUTER`, `DomainID`, `ExpertType`, `verify_spec()`, `export_json()` | — | **0** |
| `weave_fabric.py` | PCU mesh builder (any scale), PCU tile model (pipeline, 7-domain switch, MRT/MSP/MQX/MCL, credit NoC, L0 cache), 5-level scheduler (L5 energy → L1 tunnel), crane lifecycle, evolution step | `WeaveFabric`, `WeavePCU`, `WeavePacket`, `WeaveScheduler`, `CraneInstance`, `PoolTask`, `PoolAllocation`, `demo()` | `weave_spec` | **0** |
| `weave_stack.py` | 19-layer orchestrator: topological init, lifecycle (`init → start → stop`), layered `process()` pipeline, `status()`, `health()`, `metrics()`, `detect()` | `WeaveStack`, `WeaveLayer`, `LayerState`, `quick_stack()`, `visualize_stack()` | `weave_detect` (inside `detect()` only) | **0** |
| `weave_detect.py` | 37-layer functional detection harness; per-layer checks with PASS/WARN/FAIL/SKIP, smoke → full levels, optional JSON output | `WeaveDetect`, `DetectionLevel`, `CheckStatus`, `CheckResult`, `LayerReport`, `quick_detect()` | 20 in-repo kernels + 14 absent monorepo modules, all imported inside check bodies | **0** (smoke: 92/106 checks, 23/37 layers healthy) |
| `weave_energy.py` | Multi-scale energy model (per-instruction, per-scale, competitor comparison), report generator | `compute_scale_energy()`, `generate_report()`, `WorkloadProfile`, `ScaleEnergyResult`, `CompetitorChip` | `weave_spec` | **n/a** — its `__main__` rewrites the provenance-tracked `weave_energy_report.json` |
| `weave_chip_adapter.py` | Maps the software stack onto a 100K-TOPS chip budget: hardware module map, layer→HW mapping, die/power accounting, ASCII floorplan | `WeaveChipAdapter`, `ChipSpec`, `HWModule`, `LayerHWMapping`, `ChipPipeline`, `visualize_chip()` | — (needs `numpy` at import) | **0** |

### Service kernels

| Module | Responsibility | Primary public API | Siblings | Demo |
|---|---|---|---|---|
| `weave_cache.py` | Partitioned cache with LRU / LFU / TTL eviction, pattern invalidation, hit-rate stats | `WeaveCache`, `CachePartition`, `CacheEntry`, `EvictionPolicy` | — | **0** |
| `weave_config.py` | Layered config (`defaults < file < env < runtime`), schema validation, change watchers, change log | `WeaveConfig`, `Environment`, `ConfigSchema`, `ConfigValidationError` | — | **0** |
| `weave_event.py` | Publish/subscribe bus: priority-ordered subscribers, `once`, wildcard `*`, before/after middleware, bounded history, replay | `EventBus`, `Event`, `Subscription`, `EventPriority` | — | **0** |
| `weave_plugin.py` | Plugin registry with lifecycle hooks (`on_load/on_enable/on_disable/on_unload`), dependency resolution, named hook lists | `PluginManager`, `Plugin`, `PluginInfo`, `PluginState` | — | **0** |
| `weave_queue.py` | Topic queues: priority heap, delay delivery, ACK/NACK with retry, dead-letter queue, consumer fan-out | `WeaveQueue`, `Message`, `MessagePriority`, `QueueStats` | — | **0** |
| `weave_workflow.py` | DAG workflows: dependency gating, conditions, retries, per-step results, workflow state machine | `WorkflowEngine`, `Workflow`, `Step`, `StepResult`, `StepState`, `WorkflowState` | — | **0** |
| `weave_stream.py` | Stream pipelines: bounded source buffer, transform chain, window aggregation, sink fan-out, pause/resume/close | `StreamEngine`, `Stream`, `Window`, `StreamRecord`, `StreamState` | — | **0** |
| `weave_codec.py` | JSON / binary / raw encode-decode, optional zlib compression, schema registry, MD5 checksum, byte counters | `WeaveCodec`, `CodecFormat`, `CodecSchema` | — | **0** |
| `weave_memory.py` | L1 register / L2 SRAM / L3 eMRAM / L4 / L5 memory model: allocation, wave-field read/write, TLB, NUMA-aware alloc, prefetch, health | `WaveMemory`, `MemoryConfig`, `TLBEntry` | — (`numpy` only inside two methods) | **0** |
| `weave_net.py` | Thin socket layer: UDP send, TCP connect/send/recv/close, HTTP GET, status counters | `Weave_net` | — | **n/a** — demo talks to `8.8.8.8` and `httpbin.org`; review ran offline |
| `weave_fs.py` | In-memory VFS: inode tree, permissions, blocks, page cache, snapshots, POSIX-style `open` handles, object storage | `Weave_fs`, `VFS`, `Inode`, `DataBlock`, `PageCache`, `ObjectStorage`, `PathResolver` | — | **0** |
| `weave_db.py` | In-memory relational engine: tables, SQL subset parser, query optimizer/plan, B+Tree index, WAL, ACID transactions with rollback | `Weave_db`, `BPlusTree`, `Transaction`, `SQLParser`, `QueryOptimizer` | — | **0** |
| `weave_security.py` | HMAC/SHA-256/AES-GCM/ChaCha20/PBKDF2 helpers, JWT issue/verify/revoke, role + ABAC authorization with audit log, simulated TLS/PKI handshake, secure headers | `Weave_security`, `CryptoProvider`, `JWTEngine`, `TBACEngine`, `TLSEngine`, `SecureHeaders` | — | **0** |
| `weave_search.py` | Hybrid search: tokenizer, inverted index, BM25 ranking, vector index, wave-field semantic matcher, trie autocomplete, facet aggregation | `Weave_search`, `Trie`, `InvertedIndex`, `VectorIndex`, `SemanticMatcher`, `FacetAggregator` | — | **0** |
| `weave_observability.py` | In-process metrics (counter/gauge/histogram), spans + trace context, structured logger, alert rules, health checks, profiler | `Weave_observability`, `Counter`, `Gauge`, `Histogram`, `Tracer`, `Span`, `StructuredLogger`, `AlertRule`, `Profiler` | — | **0** |
| `weave_scheduler.py` | Cron parser/matcher, priority queue with concurrency limit, DAG workflow groups, thread-per-task execution, idempotency keys, retries | `Weave_scheduler`, `CronExpression`, `Task`, `PriorityQueue`, `WorkflowDAG` | — | **0** |
| `weave_i18n.py` | Translation tables (zh-CN/en/ja), `{placeholder}` interpolation, fallback chain, runtime locale switch | `I18n` | — | **0** |
| `weave_proto.py` | Minimal protocol decoder: x86 opcodes, DXBC chunk header, IPv4/TCP/UDP headers → QIS-like op list | `Weave_proto` | — | **1** — known defect, see [REVIEW](docs/REVIEW.md#f1) |
| `weave_compat.py` | Protocol/compat routing with JIT-translate vs native-passthrough channels (x86, CUDA, DX12, Vulkan, syscall, SATA/USB/PCIe) | `Weave_compat` | — | **0** |
| `weave_compiler.py` | Legacy v1 compiler: lexer, recursive-descent parser, AST, symbol table, optimizer, QIS/Python codegen | `Weave_compiler`, `Lexer`, `Parser`, `Optimizer`, `CodeGenerator`, `SymbolTable` | — | **0** |

## Runtime composition

The import graph is nearly a forest. What each module needs in order to run:

```text
weave_spec ──────────────┬──> weave_fabric ──> (mesh, PCUs, MoE scheduler, cranes)
  (no imports)           ├──> weave_energy ──> (energy report artifact)
                         └──> weave_chip_adapter ──> numpy (module import time)

weave_detect ──(lazy)──> 20 in-repo kernels + 14 monorepo siblings that are NOT in this repo
              └─────────> (missing ones are reported as failed layer checks, not crashes)

weave_stack ──(lazy)──> weave_detect   [only inside WeaveStack.detect()]
           └──(lazy)──> 19 layer loaders: this repo's kernels + monorepo-only modules

20 service kernels ──> standard library only (weave_memory: numpy inside 2 methods)
```

Practical consequences:

- **`weave_spec` is load-bearing.** `fabric` and `energy` fail at import without it, and
  `fabric` re-exports spec symbols (`DomainID`, `ExpertType`, …) so callers often only
  import `weave_fabric`.
- **`weave_stack` is the only integrator.** It tolerates a partial environment: each of
  its 19 layers loads independently and a failed loader records an `ERROR` event. In this
  repository only **11 of 19** loaders produce a real instance (`Chip`, `Memory`,
  `Compiler`, `Compat`, `Security`, `Network`, `Database`, `FileSystem`, `Search`,
  `Observability`, `Scheduler`); the other 8 need monorepo siblings (`qis_sim`,
  `pcu_mega_v2`, `weave_unified`, `weave_render`, `crane_v3`, `weave_os.weave_ai`,
  `word2wave`, `weave_web`). The orchestrator still exits **0** with a full status/metrics
  report — and note that `init_all()` prints `[OK]` and returns `True` for those 8 anyway,
  because a loader returning `None` is not an exception (see
  [REVIEW F12](docs/REVIEW.md#f12)).
- **`weave_detect` never hard-fails on a missing sibling.** Its imports live inside each
  layer's check body, so an absent module produces a `✕` check. Smoke level: 92/106
  checks pass, 23/37 layers healthy — the 14 failing layers are exactly the monorepo-only
  ones.
- **Only two modules need a third-party package at import time:** `weave_detect` and
  `weave_chip_adapter` (`numpy`). Verified by importing all 26 with `sys.modules['numpy']`
  poisoned: 24 succeed, those 2 raise `ModuleNotFoundError`.

## Quick start

Requirements: CPython 3.8+ (all 35 files parse with `ast.parse(feature_version=(3, 8))`;
CI runs 3.13). No installation, no virtualenv, no network. `numpy` is optional.

```bash
python verify.py                     # hash + compile + README-link self-check
python -c "import weave_spec, weave_fabric, weave_cache, weave_config, weave_event, weave_queue"
python weave_fabric.py               # 16×16 fabric, 8 MoE-routed tasks, route test, evolution
python weave_stack.py                # 19-layer orchestrator: init → start → 6 pipeline runs → stop
python -m weave_cache                # most kernels are runnable on their own
```

`make verify`, `make imports`, `make smoke` wrap the same checks (see [Tests](#tests)).
The Makefile assumes `python` on `PATH`; set `PYTHON=python3` to override.

## Applications

Where these modules are actually used, and what a consumer takes from them:

- **Hardware/software co-design.** `weave_spec` + `weave_fabric` give an executable model
  of the 256-PCU fabric: domain partitioning, cross-domain borrowing, MoE top-1 routing,
  power gating, XY routing latency, crane lifecycle. The energy model quantifies design
  points instead of arguing about them.
- **Layer certification.** `weave_detect` is the regression harness for a full stack: add
  a layer, add a check; run at smoke level for a fast gate or full level for a release.
- **Semantic/runtime scaffolding.** The kernels are the reference implementations the
  higher monorepo layers were developed against: config layering, event topics, queue
  semantics, workflow DAG, memory hierarchy and observability names are already fixed here.
- **Teaching / demo material.** Each module's `__main__` is a self-documenting,
  assertion-free walkthrough — 23 of 26 were verified to exit 0 on a clean checkout
  (excluded: `weave_proto` fails, `weave_net` needs connectivity, `weave_energy` writes an
  artefact).
- **Contract export.** `weave_spec.export_json()` regenerates `weave_spec.json` for
  non-Python consumers; the committed artefact is JSON-identical to the exporter output.
- **Chip planning.** `weave_chip_adapter` maps layers to hardware modules and produces an
  ASCII floorplan plus area/power totals (17.16 mm², 0.26 W for the 256-PCU reference).

## Tests

There is no pytest suite; verification is deliberately hermetic and artefact-based.

| Check | Command | What it proves |
|---|---|---|
| Self-check | `python verify.py` | Every file listed in `PROVENANCE.json` exists and matches its SHA-256 (newline-normalised for text); every `.py` compiles; every relative link in this README resolves |
| Import matrix | `make imports` | Each dependency-free module imports cleanly in a fresh interpreter (currently 24/26; `numpy` modules are attempted only when numpy is installed) |
| Smoke demos | `make smoke` | `weave_spec.py`, `weave_fabric.py` and eight kernel demos exit 0 |
| Full stack | `python weave_stack.py` | 19-layer init/start/process/stop with status, health and metrics |
| Detection | `python weave_detect.py --level smoke` | 37-layer report; missing optional layers are visible, not fatal |

CI (`.github/workflows/ci.yml`) runs the self-check, the import matrix and the smoke demos
on Python 3.13. `python weave_energy.py` and `python weave_net.py` are excluded from every
gate: the first rewrites a tracked artefact (it happens to survive `verify.py` because
newline-normalised hashing hides the LF/CRLF change — not a property worth relying on), the
second requires outbound network.

## Limitations

Honest boundaries, each reproducible from the code or from [REVIEW](docs/REVIEW.md):

- **Service models, not service adapters.** `weave_db`, `weave_fs`, `weave_cache`,
  `weave_queue` and `weave_observability` are in-process implementations. No Postgres, no
  on-disk VFS, no Redis, no Prometheus/OTLP exporter. API shapes are stable; storage is not.
- **Simulated crypto.** `weave_security` uses real `hashlib`/`hmac` primitives but its TLS
  handshake, certificate store and record encryption are a model, not a TLS stack. Do not
  put it on a socket.
- **One real network module.** `weave_net` opens real sockets; it is the only module that
  needs connectivity, and its demo is therefore not part of any automated gate.
- **Two demos are excluded from every gate.** `weave_proto.py` crashes in its own demo
  (`IndexError`: the guard checks `len(data) >= 40`, then reads byte 47).
  `weave_energy.py` rewrites the tracked `weave_energy_report.json` (LF → CRLF, so raw
  bytes change while the newline-normalised `verify.py` hash still matches). Both are
  documented, neither is fixed here — kernel sources are frozen by `PROVENANCE.json`.
- **Examples and the hub are monorepo residue.** Everything under `examples/` and
  `tools/weave_hub.py` imports modules that do not exist in this repository
  (`weave_bridge`, `papercrane`, `word2wave`, `wave_train`, …) and exits 1. `tools/` also
  contains the working `perf_monitor.py`. `ws.cmd` is a monorepo launcher, not a launcher
  for this repo.
- **No packaging manifest.** No `pyproject.toml`, no distribution name; modules are
  imported from the checkout directory. The Python floor is documented, not enforced.
- **Concurrency is partial.** Only `weave_db`, `weave_queue` and `weave_scheduler` take
  locks. The event bus, cache, memory model and observability registry are single-threaded
  by design; several modules import `threading` without using it.
- **Three schedulers.** `weave_scheduler` (cron/DAG), `weave_workflow` (DAG) and
  `weave_fabric.WeaveScheduler` (hardware 5-level) overlap in vocabulary and do not share
  types.

## Provenance

Extracted from the WeaveSummer monorepo at commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41`. Every file's source path, source hash and
export hash is recorded in `PROVENANCE.json` (37 files, 686,252 bytes). `verify.py`
re-hashes the checkout; a modified kernel fails the self-check, which is why this review
touches only `README.md`, `docs/*.md`, `Makefile` and the CI workflow.

`weave_spec.json` and `weave_energy_report.json` are generated artefacts. Both are
reproducible — `weave_spec.export_json()` for the former, `python weave_energy.py` for the
latter — and both match their committed copies as parsed JSON. The committed copies store
LF while a Windows regeneration writes CRLF, which is why `PROVENANCE.json` records two
hashes for five text artefacts (`source_sha256` = monorepo CRLF bytes, `sha256` =
newline-normalised export) and why `verify.py` normalises before hashing.

## License

MIT.
