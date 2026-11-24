# Architecture — Weave Core (Integrated Runtime & Platform Services)

> Deep-review output, 2026-11-24. Every claim below is checkable against the
> files named, `PROVENANCE.json`, and the command log in
> [REVIEW.md](REVIEW.md). Line references are valid for the exported commit
> `a68ec4a0` and drift if the files are edited.

## 1. Shape of the slice

`weave-core` is **28 flat modules** at the repository root plus 4 example
scripts. There is no package directory, no `__init__.py` at the root, and no
installation step: the repository root itself goes on `sys.path`. Nine modules
also mutate `sys.path` at import time (`sys.path.insert(0, Path(__file__).parent)`
— 13 occurrences including the examples) so they can be executed directly.

Two consequences shape everything else in this document:

1. **Import is the only interface.** Module names are the API; nothing re-exports
   or versions them. `weave_hub.py` (in `weave-os`) imports 20 of these modules
   by bare name and expects specific class names, all of which exist (§4).
2. **The layer is assembled elsewhere.** `weave_hub.py` and `weave_stack.py` —
   the composition entry points named in the repository description — live in
   `weave-os`. In this tree `import weave_hub` and `import weave_stack` both fail
   with `ModuleNotFoundError`; from `weave-os` the hub's first missing dependency
   is `word2wave` (weave-neuro).

## 2. Module map

Clustered by the job the module does, not by file order. "Deps" = imports inside
this repository; third-party imports are named.

### 2.1 Specification and hardware model (4 modules, 2 863 LOC)

| Module | LOC | Responsibility | Deps |
|---|---:|---|---|
| `weave_spec.py` | 908 | SSOT: 29-instruction QIS v3.0 ISA (9 families), 7 functional domains, 8 MoE experts, 7 scales (4→65 536 PCUs), 12-step P/E/M/Q/Th FSM, 48-bit address map, MMIO map, SysML module areas; `verify_spec()` (`:776`) and `export_json()` (`:838`) | — |
| `weave_fabric.py` | 1045 | Executable model of the spec: `WeavePacket` (XY routing, `:56`), `WeavePCU` (`:122`), `WeaveFabric` (`:296`), `CraneInstance` (`:452`), `WeaveScheduler` (`:548`), `demo()` (`:942`) | `weave_spec` |
| `weave_energy.py` | 628 | Multi-scale energy model (10 power terms) and TOPS/W comparison; `generate_report()`; `__main__` rewrites `weave_energy_report.json` (`:626`) | `weave_spec` |
| `weave_energy_plot.py` | 282 | Four matplotlib figures from `weave_energy`; writes `*.png` into the cwd | `weave_energy`, numpy, matplotlib |

### 2.2 Platform services — horizontal (9 modules, 1 680 LOC)

| Module | LOC | Responsibility | State owner |
|---|---:|---|---|
| `weave_event.py` | 193 | Synchronous pub/sub: `subscribe/once/unsubscribe` (`:92`), priorities, before/after middleware, bounded history + `replay()` (`:156`) | `EventBus._subscribers`, `_history`, class-level `_next_event_id` |
| `weave_config.py` | 165 | Four-layer config (`_defaults` < `_file_config` < `_env_config` < `_runtime_config`), schema validation, file watchers | `WeaveConfig` |
| `weave_plugin.py` | 230 | Registry + lifecycle hooks + dependency resolution; **no isolation** | `PluginManager._plugins/_instances/_hooks` |
| `weave_cache.py` | 184 | LRU/LFU/TTL eviction, partitions, hit statistics | `WeaveCache._entries` (OrderedDict) |
| `weave_queue.py` | 185 | Priority + delayed delivery, ACK/NACK, retry, dead-letter; the only service with an explicit `threading.Lock` (`:75`) | `WeaveQueue._queues/_in_flight/_dead_letter` |
| `weave_workflow.py` | 220 | DAG of `Step`s, retry/backoff, skip-on-failure, sequential `run()` (`:101`) | `Workflow._steps/_results/_context` |
| `weave_codec.py` | 146 | JSON/binary/raw encode/decode, schema registry, zlib, versions | `WeaveCodec` |
| `weave_stream.py` | 202 | Source→transform→sink pipeline, tumbling/sliding/session windows, buffering | `StreamEngine._streams`, `Stream._buffer` |
| `weave_i18n.py` | 155 | Translation tables with built-in zh-CN/en, interpolation, plural, fallback chain | `I18n._translations` |

### 2.3 Layer-serving and diagnostic modules (15 modules, 7 938 LOC)

| Module | LOC | Responsibility |
|---|---:|---|
| `weave_chip_adapter.py` | 645 | L19: 18-layer SW→HW map, `ChipSpec` (4 nm, 14 912 PCU, 5 GHz, 217 W), `ChipPipeline`, optional `global_toolchain_adapter` bridge (`:563`) |
| `weave_scheduler.py` | 444 | L4: `CronExpression`, 4-level `PriorityQueue`, `WorkflowDAG` + `topo_sort`, retries/backoff, worker thread (`:317`) |
| `weave_detect.py` | 2141 | Cross-layer availability detector over 28 sibling modules; `_import()` (`:192`) swallows `ImportError` → "not available" |
| `weave_memory.py` | 574 | L1 regfile → L2 SRAM → L3 eMRAM → L4 persist → L5 remote; TLB, NUMA, wave-field encoding |
| `weave_compiler.py` | 714 | L14: lexer → recursive-descent parser → AST → optimiser → QIS/Python codegen (marked LEGACY v1) |
| `weave_compat.py` | 112 | L13: dual-channel (JIT cache + native) x86/CUDA/DX → QIS translation |
| `weave_proto.py` | 120 | L13: PE/MZ, DXBC, IPv4/TCP/UDP header parsing → QIS ops |
| `weave_security.py` | 443 | L12: TLS-1.3 *simulation*, X.509, JWT, RBAC/ABAC, AES-GCM/ChaCha (optional `cryptography`), audit log |
| `weave_net.py` | 103 | L11: real UDP/TCP sockets, ICMP framing, packet log |
| `weave_db.py` | 580 | L10: SQL subset, B+Tree, WAL+MVCC, ACID transaction, plan optimiser, connection pool |
| `weave_fs.py` | 592 | L9: VFS inode tree, POSIX layer, page cache, permissions, snapshots, object store |
| `weave_display.py` | 123 | L8: RGB24 framebuffer with ANSI/PNG/ASCII outputs |
| `weave_search.py` | 363 | L7: inverted index + BM25, vector cosine, Trie autocomplete, facets |
| `weave_observability.py` | 492 | L6: Counter/Gauge/Histogram/Summary, spans, JSON logs, health checks, alert rules, Prometheus text export |
| `perf_monitor.py` | 492 | L6: PMC simulation, hotspot/flame data, regression detection |

## 3. The L19 → L1 stack

`weave_stack.STACK_DEFINITION` (`weave-os/weave_stack.py:100`) is the authority
for the layer list and the dependency edges. 14 of this slice's modules serve a
layer; the other 9 are horizontal services and 5 are model/diagnostic code.

| Level | Layer | Module in this repo | Class loaded by the stack | Status |
|---:|---|---|---|---|
| 19 | Chip adapter | `weave_chip_adapter.py` | `WeaveChipAdapter` | ✅ in repo |
| 18 | Quantum annealing | — | `qis_sim.Qis_sim` | sibling (weave-os) |
| 17 | Compute scheduling | — (model: `weave_fabric.py`, `weave_spec.py`) | `pcu_mega_v2.Pcu_mega_v2` | sibling (weave-rtl) |
| 16 | Memory architecture | `weave_memory.py` | `WaveMemory` | ✅ in repo |
| 15 | General compute | — | `weave_unified.PaperCraneUnified` | sibling (weave-os) |
| 14 | Compiler toolchain | `weave_compiler.py` | `Weave_compiler` | ✅ legacy v1 |
| 13 | Protocol compat | `weave_compat.py`, `weave_proto.py` | `Weave_compat` | ✅ in repo |
| 12 | Security engine | `weave_security.py` | `Weave_security` | ✅ in repo |
| 11 | Network | `weave_net.py` | `Weave_net` | ✅ in repo |
| 10 | Database | `weave_db.py` | `Weave_db` | ✅ in repo |
| 9 | File system | `weave_fs.py` | `Weave_fs` | ✅ in repo |
| 8 | Render pipeline | `weave_display.py` (framebuffer) | `weave_render.Weave_render` | partial / sibling (weave-gpu) |
| 7 | Search | `weave_search.py` | `Weave_search` | ✅ in repo |
| 6 | Observability | `weave_observability.py`, `perf_monitor.py` | `Weave_observability` | ✅ in repo |
| 5 | Training engine | — | `crane_v3.CraneV3` | sibling (weave-neuro) |
| 4 | Scheduler | `weave_scheduler.py`, `weave_workflow.py` | `Weave_scheduler` | ✅ in repo |
| 3 | Inference | — | `weave_os.weave_ai.WeaveAI` | sibling (weave-os) |
| 2 | NLP | — | `word2wave.Word2Wave` | sibling (weave-neuro) |
| 1 | Web / desktop | — | `weave_web.WeaveWebServer` | sibling (weave-os) |

The stack loads layers lazily through `_loader_for()` (`:146`) and
`_load_module()` (`:170`). `_load_module` catches **every** exception, records an
`ERROR` event and returns `None`; the layer is then reported as failed while the
stack keeps starting. That is why a partial checkout boots "successfully".

## 4. Composition contract

`weave_hub.py` (1 241 LOC, `class Weave_hub`, in `weave-os`) imports 20 modules
from this slice. Every class name it asks for was checked in this tree:

| Hub import | Expected symbol | Present here |
|---|---|:--:|
| `weave_proto` | `Weave_proto` | ✅ |
| `weave_memory` | `WaveMemory` | ✅ |
| `weave_security` | `Weave_security` | ✅ |
| `weave_db` | `Weave_db` | ✅ |
| `weave_observability` | `Weave_observability` | ✅ |
| `weave_search` | `Weave_search` | ✅ |
| `weave_compiler` | `Weave_compiler` | ✅ |
| `weave_scheduler` | `Weave_scheduler` | ✅ |
| `weave_fs` | `Weave_fs` | ✅ |
| `weave_chip_adapter` | `WeaveChipAdapter`, `ChipPipeline`, `visualize_chip`, `visualize_layers_chip` | ✅ |
| `weave_detect` | `WeaveDetect`, `DetectionLevel`, `quick_detect` | ✅ |
| `weave_event` | `EventBus`, `Event`, `EventPriority` | ✅ |
| `weave_config` | `WeaveConfig`, `Environment`, `ConfigSchema` | ✅ |
| `weave_plugin` | `PluginManager`, `Plugin`, `PluginState` | ✅ |
| `weave_cache` | `WeaveCache`, `EvictionPolicy` | ✅ |
| `weave_queue` | `WeaveQueue`, `MessagePriority` | ✅ |
| `weave_workflow` | `WorkflowEngine`, `Workflow`, `Step` | ✅ |
| `weave_codec` | `WeaveCodec`, `CodecFormat` | ✅ |
| `weave_stream` | `StreamEngine`, `Stream` | ✅ |
| `weave_i18n` | `I18n` | ✅ |

Import order inside the hub is the composition order, and it is observable
because each import is a hard requirement:

```
word2wave, wave_train, wave_bridge, wave_distill     (weave-neuro)
weave_unified                                        (weave-os)
weave_render, weave_visual_reason, …                 (weave-gpu)
weave_proto, weave_memory, weave_stack               (this repo + weave-os)
pcu_mega_v2                                          (weave-rtl)
weave_security, weave_db, weave_observability, weave_search,
weave_compiler, weave_scheduler, weave_fs,
weave_chip_adapter, weave_detect                     (this repo)
weave_event, weave_config, weave_plugin, weave_cache,
weave_queue, weave_workflow, weave_codec, weave_stream, weave_i18n
                                                     (this repo, services last)
```

`weave_stack.py` (in `weave-os`) is import-clean on its own (stdlib only at the
top; it imports `weave_detect` lazily at `:666`), so it loads without the slice
but initialises layers to `None`.

## 5. Data and control flow

### 5.1 Spec → fabric → scheduler (the only intra-slice composition)

```
weave_spec (constants, verify_spec)
   │  INSTRUCTIONS, WEAVE_SCALES, DOMAIN_CONFIGS, EXPERT_PROFILES, NOC, MOE_ROUTER
   ▼
WeaveFabric(scale)                     weave_fabric.py:296
   │ builds mesh_y × mesh_x WeavePCU tiles; assigns 7 domains proportionally
   │ (QUANTUM 5 %, RENDER 9 %, COMPUTE rest, NETWORK 25 %, STORAGE 9 %,
   │  TRANSLATE 12.5 %, SYSTEM 9 %); power-gates everything except SYSTEM
   ▼
WeaveScheduler(fabric, MOE_ROUTED)     weave_fabric.py:548
   │ submit(PoolTask)                   weave_fabric.py:581
   ├─ L5 _l5_global_check   :664  fabric.total_power_mw() < 2 × scale.typical_power_mw
   ├─ L4 _l4_moe_route      :673  SYSTEM PCU .moe_mrt(psi_q) → (expert, weight);
   │                              moe_msp/mqx/mcl pick partition/quant/cluster action
   │                              from entropy thresholds 64/128/192
   ├─ L3 _l3_domain_alloc   :699  demand vs domain range; borrow from the domain
   │                              with the largest slack; shrink task on shortfall
   ├─ L2 _l2_cluster_alloc  :777  first-fit active idle PCUs, then wake gated ones
   ├─ L1 _l1_tunnel_setup   :849  no-op stub (`pass`) — barrier programming is
   │                              not modelled
   └─ _spawn_crane          :858  CraneInstance.hatch() → fly(), push to population
   ▼
fabric.pcus[y][x].{crane_id, current_domain, power_state}
scheduler.{allocations, cranes, domain_allocated, population}
```

Two behavioural gaps in that path (see REVIEW F6, F7):

- `WeavePCU.request_domain_switch()` only sets a pending flag;
  `complete_domain_switch()` (`:182`) assigns `self.current_domain = self.current_domain`,
  so a requested switch never lands. Domains change only through the borrow
  branch in `_l2_cluster_alloc`.
- `_l1_tunnel_setup` is a stub, so the advertised "5-level scheduler" implements
  four levels.

### 5.2 Service flows

```
EventBus.publish(topic,data) → before-middleware → per-topic + "*" handlers
   → once-subscribers removed → after-middleware → history ring (max 50 default)
   Errors in handlers are swallowed into stats['errors'].

Queue.put(msg) → topic queue (priority/delay ordered); get() → in-flight;
   ack()/nack() → retry (max_retries) → dead-letter; guarded by one Lock.

Workflow.run(ctx) → loop: ready steps (all deps SUCCESS/SKIPPED) → handler(ctx)
   → retries step.retry_count with sleep(min(retry_delay, 0.01)) → context[name_output];
   unreachable pending steps are marked SKIPPED, not reported as a cycle.

Cache.get/set → OrderedDict LRU order + TTL expiry + partition budget + stats.
```

There is **no** cross-import between these services: `weave_event`,
`weave_queue`, `weave_cache`, `weave_config`, `weave_workflow`, `weave_codec`,
`weave_stream`, `weave_i18n` and `weave_plugin` are mutually independent. The
word "integration" describes the surrounding hub, not this tree.

### 5.3 Detector fan-out

`WeaveDetect` is the only in-tree module that touches the whole portfolio: it
walks 24 layer groups, `_import()`s ~28 sibling modules, instantiates what it
can and records `PASS/WARN/FAIL` per check. Missing siblings produce "not
available" results and the process still exits 0 (`weave_detect.py` demo:
`exit 0` with three `✕` layers).

## 6. State owners

| State | Owner | Lifetime | Shared across |
|---|---|---|---|
| ISA/domain/scale constants | module scope, `weave_spec` | process | every importer (read-only, frozen dataclasses) |
| PCU tiles, crane bindings, power, packet counters | `WeaveFabric.pcus`, `link_utilization`, `total_packets` | fabric instance | scheduler |
| Domain allocation, borrow count, crane population | `WeaveScheduler.domain_allocated/_allocations/_cranes/_population` | scheduler instance | fabric via PCU mutation |
| Event subscriptions, history, ids | `EventBus` (ids are **class-level** `_next_event_id`) | instance, except ids = process | all buses share id counters |
| Messages in flight, dead letters | `WeaveQueue` | instance | consumers registered per topic |
| Cache entries + stats | `WeaveCache._entries`, `CachePartition` | instance | partitions per module name |
| Step results, workflow context | `Workflow._results/_context` | workflow instance | handlers via context dict |
| Layer instances, config, events | `WeaveStack` (weave-os): `layers`, `config`, `events` | stack instance | all layers |
| Detector reports/instances | `WeaveDetect.reports`, `instances` | detect instance | one run |
| Memory hierarchy / TLB | `WaveMemory` | instance | simulated only |

## 7. Concurrency model

Single-threaded by default. Explicit synchronisation exists in exactly two
places: `WeaveQueue` (`threading.Lock`, `:75`) and `Weave_scheduler`
(`threading.Lock` at `:143` and `:269`, plus a worker `threading.Thread` at
`:317`). `weave_event`, `weave_cache` and `weave_stream` import `threading` but
never use it — their dictionaries are mutated without locks, so a caller that
publishes from two threads races on `_history`/`_stats`. There is no async code
anywhere in the slice.

## 8. Test seams

| Seam | What it proves | Command |
|---|---|---|
| `python verify.py` | 34 provenance hashes, every `.py` compiles, README links resolve | `python verify.py` → `PASS` |
| Per-module `__main__` (28/28 modules have one) | the module's own happy path; 26 pass, 2 fail today | `make smoke` |
| `python -c "import <module>"` | import graph, third-party deps | `make imports` |
| External suite `weave-os/tests/test_weave_proto.py` | behaviour of `weave_proto` (12 tests) | `PYTHONPATH=weave-core python tests/test_weave_proto.py` → `12/12 passed` |
| `weave_detect.WeaveDetect` | cross-layer availability when siblings are present | `python weave_detect.py` |
| `weave-tooling/scripts/weave_bench.py` | `weave_spec` + `weave_fabric` at three scales | needs `PYTHONPATH` with this repo |

There is no pytest tree, no `conftest.py`, no fixtures and no CI step that
executes a module. That is the single largest structural gap in the slice: the
green check in `.github/workflows/ci.yml` is a syntax-and-hash gate, not a
behavioural one.

## 9. Export policy and provenance

Included: the 28 modules, two JSON data artefacts (`weave_spec.json`,
`weave_energy_report.json`), three example scripts plus an empty
`examples/__init__.py` — 34 entries in `PROVENANCE.json`, 594 814 bytes.
Excluded by rule at export time: build output, datasets/weights, waveform and
synthesis products, logs, screenshots, vendored toolchains, HSM material and
secrets. `verify.py` re-hashes every listed file, so touching a module or the
energy report makes the self-check fail.

The review artefacts (`README.md`, `docs/ARCHITECTURE.md`, `docs/REVIEW.md`,
`Makefile`, `pyproject.toml`, CI workflow) are written after export and are
deliberately **not** in `PROVENANCE.json`.

## 10. Structural gaps (summary)

1. Composition entry points are in another repository; this tree cannot be
   started as a system.
2. Nothing executes behaviour in CI; two demos are known-broken.
3. Nine modules mutate `sys.path` and rely on bare-name imports — no packaging,
   no version pinning, no dependency declaration (before this review).
4. Two incompatible hardware narratives coexist (`weave_spec` 22FDX/256 PCU vs
   `weave_chip_adapter` 4 nm/14 912 PCU), and the adapter's docstring is off by
   1 000× against its own `ChipSpec.theoretical_tops`.
5. Horizontal services duplicate or overlap (`weave_workflow` vs
   `Weave_scheduler.WorkflowDAG`; `weave_cache` vs page caches in `weave_fs` /
   `weave_memory`; `weave_proto` vs `weave_compat` both translating x86 bytes).
6. Security is demonstrative: simulated TLS, unimplemented plugin sandbox,
   silent `None` returns when `cryptography` is missing.

Details, evidence and severity: [REVIEW.md](REVIEW.md).
