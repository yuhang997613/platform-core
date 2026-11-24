# Architecture — Platform Runtime & Services

This document describes how the 26 modules compose: the layers, the data that crosses each
boundary, who owns mutable state, what concurrency exists, and where the system can be
extended without touching frozen sources. Module inventory and file-level layout live in
[LAYOUT](LAYOUT.md); defects and claim/code gaps live in [REVIEW](REVIEW.md).

All statements below were checked against the checkout at commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41` and the commands recorded in REVIEW.

## 1. Design axioms

Four constraints explain almost every structural decision in the repository:

1. **One source of truth.** `weave_spec.py` owns every constant of the target machine —
   instruction opcodes/latencies/energies, 7 runtime domains with their PCU partitions,
   5 physical domains with the 12-step `FSM_5D`, eMRAM timing, NoC flit layout, MoE gate
   dimensions, the 7 weave scales, 8 expert profiles, scheduling enums, the 48-bit address
   map and the MMIO register file. Nothing else is allowed to re-derive those numbers.
2. **Flat import surface.** Modules are imported by bare name from the repository root
   (`import weave_fabric`). There is no package namespace, so dependency edges are visible
   in one glance and `PROVENANCE.json` hashes line up with importable units.
3. **A module must stand alone.** Service kernels import nothing from their siblings, and
   their `__main__` demos run without fixtures. The only sibling edges are
   `fabric → spec`, `energy → spec`, `stack → detect` (lazily) and `detect → siblings`
   (lazily, tolerant of absence).
4. **Failure must be local.** A missing sibling in `weave_detect` becomes a failed check; a
   missing sibling in `weave_stack` becomes an `ERROR` event. Neither aborts a run. The
   price of this axiom is a signal-quality problem documented in REVIEW F12.

## 2. Layered runtime

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ L5  Verification & analysis                                                 │
│     verify.py            hash + compile + link self-check                   │
│     weave_detect.py      37-layer probe harness (smoke → full)              │
│     weave_energy.py      multi-scale energy model → report artefact          │
├─────────────────────────────────────────────────────────────────────────────┤
│ L4  Orchestration                                                           │
│     weave_stack.py       19 layers, topological init, process() pipeline,   │
│                          status / health / metrics, detect() delegation     │
├─────────────────────────────────────────────────────────────────────────────┤
│ L3  Machine model                                                           │
│     weave_fabric.py      WeaveFabric, WeavePCU, WeavePacket,                │
│                          WeaveScheduler (L5→L1), CraneInstance              │
│     weave_chip_adapter.py hardware-module map, die/power accounting         │
├─────────────────────────────────────────────────────────────────────────────┤
│ L2  Service kernels (20 modules, mutually independent)                      │
│     data plane   cache · queue · db · fs · memory · stream                  │
│     control      config · event · plugin · scheduler · workflow             │
│     edges        net · proto · compat · codec · i18n · security             │
│     insight      observability · search · compiler (legacy v1)              │
├─────────────────────────────────────────────────────────────────────────────┤
│ L1  Contract                                                                │
│     weave_spec.py        frozen dataclasses + enums + verify_spec()         │
│                          export_json() ⇄ weave_spec.json (byte-identical)   │
└─────────────────────────────────────────────────────────────────────────────┘
```

Layers only point downward. The single upward edge is `weave_detect`, which probes every
layer above and below it and therefore imports siblings from inside its check bodies.

### L1 — Contract (`weave_spec.py`, 908 lines, 34 top-level classes)

Two exports matter most:

- **Data**: `INSTRUCTIONS` (29 entries, `InstDef` with latency, 5-domain weights, energy),
  `DOMAIN_CONFIGS` (7 domains, base PCUs summing to 256 with per-domain maxima for
  borrowing), `WEAVE_SCALES` (4 → 65,536 PCUs), `EXPERT_PROFILES` (8 experts, each pinned to
  a preferred domain and instruction set), `MEM`, `NOC`, `MOE_ROUTER`, `ADDRESS_MAP_FABRIC_16X16`,
  `MMIORegister`, `WeaveMsgType`.
- **Invariants**: `verify_spec()` asserts 29 instructions, unique opcodes, 7 domains,
  base allocation == 256, 8 experts, 12 FSM steps, square scale meshes, and a NoC flit that
  sums to 16 bits. It returns `valid` plus `warnings` (currently one: die area 17.16 mm² is
  outside the expected 20–50 mm² band, which is a warning, not an error).

The module is import-time self-checking: a module-level `assert len(INSTRUCTIONS) == 29`
means a corrupted table cannot be imported at all.

`weave_spec.json` is not hand-maintained. `export_json(path)` regenerates it; the committed
file is JSON-identical to the exporter output (verified during this review — 12 keys, same
values, LF vs CRLF only), so the JSON is a build artefact and any future edit to the spec
must be followed by re-export.

### L2 — Service kernels

Twenty modules with no inter-service imports. They share conventions rather than code:

| Convention | Where it shows up |
|---|---|
| Constructor takes tuning knobs with defaults | `WeaveCache(default_max_size=1000, default_policy=LRU)`, `WeaveQueue(max_size=10000)`, `Weave_scheduler(max_concurrent=16)` |
| `stats()` / `status()` returns a plain dict | all kernels |
| Enums for closed vocabularies | `EvictionPolicy`, `CodecFormat`, `MessagePriority`, `StepState`, `StreamState`, `PluginState` |
| Exceptions swallowed into counters | event bus (`errors`), plugin (`errors`), stream (`errors`), DB (`stats`) |
| `__main__` demo, no assertions | all 26 modules |

They are *models*: in-memory structures with realistic API shape. Only `weave_net` performs
real I/O (sockets), and only `weave_security` uses real crypto primitives (`hashlib`,
`hmac`) — its TLS/PKI path is simulated.

### L3 — Machine model

`WeaveFabric` materialises a mesh of `WeavePCU` objects at any `WEAVE_SCALES` entry. Each
PCU owns: a current `DomainID`, pipeline counters (`PCUCounters`), an 8×32 8-bit MoE gate
matrix, per-port/per-VC credits (`NOC.num_ports × NOC.num_vc`), an L0 cache dict, thermal
and power state, and an optional bound `crane_id`. Construction derives each PCU's initial
domain from its linear position using the spec's partition ratios; every PCU except SYSTEM
starts power-gated.

`WeaveScheduler` walks five levels per task:

```text
submit(task)
 ├─ L5 _l5_global_check      power < 2 × scale.typical_power_mw ?
 ├─ L4 _l4_moe_route         MRT gate dot-product on a SYSTEM-domain PCU → (expert, weight)
 │                           then MSP partition, MQX precision, MCL split/merge action
 ├─ L3 _l3_domain_alloc      first-fit in preferred domain, else borrow from largest slack
 ├─ L2 _l2_cluster_alloc     first-fit over PCU ids; wakes gated PCUs; computes latency/energy
 ├─ L1 _l1_tunnel_setup      barrier channel placeholder (no-op in the model)
 └─ _spawn_crane             CraneInstance hatch → fly, appended to the evolution population
```

`release(task_id)` lands + recycles the crane, unbinds and power-gates the PCUs, and
decrements domain allocation. `evolve_step()` performs select → crossover → mutate over the
crane population (bounded at 100 members).

### L4 — Orchestration

`WeaveStack.STACK_DEFINITION` is the canonical layer table: 19 entries, each
`(name, level, domain, loader_key, deps)`. `_topo_sort()` orders them by `deps`;
`init_all()` calls each layer's loader and prints per-layer timing; `start_all()` flips
`INIT → RUNNING`; `process(text)` runs the pipeline; `stop_all()` unwinds in reverse.

Layer status vocabulary: `uninitialized → initialized → running → stopped | error`.
Health and metrics aggregate layer state plus subsystem-specific counters (memory hit rate,
security sessions, observability metrics).

The orchestration is deliberately non-strict: loaders return `None` on failure, `init()`
does not treat `None` as an error, and `init_all()` therefore returns `True` even when
8 of 19 instances are missing. Callers who need truth must inspect `layer.instance`
(REVIEW F12).

### L5 — Verification & analysis

`verify.py` is the only universally runnable gate: hash every file in `PROVENANCE.json`
(text files newline-normalised before hashing), `py_compile` every `.py` except itself, and
resolve every relative link in `README.md`. It never imports the modules, which is exactly
why REVIEW F1–F3 survived CI.

`weave_detect` is the behavioural harness: 37 layers, each a list of `CheckResult`s.
Available levels are smoke, integration, performance and full; results aggregate into a
`LayerReport` per layer with a `✓/✕` status line and a summary. Missing sibling modules are
expected input, not crashes.

`weave_energy` consumes `weave_spec` and produces a report dict plus a text rendering. Its
`__main__` writes `weave_energy_report.json`, so it is excluded from every automated gate.

## 3. Event and data flow

### 3.1 Event bus (in-process pub/sub)

```text
publish(topic, data)
   │  Event(id, topic, data, source, priority, ts)
   ├─ before middleware  (may replace the event; exceptions → errors counter)
   ├─ subscribers = subscribers[topic] ++ subscribers["*"]
   │     each handler(event); exceptions → errors counter; once → unsubscribe
   ├─ after middleware
   └─ history.append(event) ; trim to max_history (default 1000)
```

Delivery is synchronous, priority-ordered per topic (`EventPriority` descending, sorted at
subscription time), and `replay()` re-delivers history to current subscribers. There is no
async queue despite the module docstring (REVIEW F6).

### 3.2 Queue (topic work queues)

```text
enqueue(topic, body, priority, delay)     heapq per topic, lock-guarded
dequeue(topic)                            skips messages with deliver_at > now
                                           (in-flight map keyed by message id)
ack(id) / nack(id)                        nack → retry_count++ → requeue or dead-letter
consume(topic, max)                       handler per message; ack on success, nack on raise
```

Ordering is `(priority desc, created_at asc)` via `Message.__lt__`; the heap is per topic so
priority is not comparable across topics.

### 3.3 Stream pipeline

```text
source(data) → bounded queue.Queue → process(): transforms → optional Window → sinks
```

`process()` drains at most `max_records` per call (no background thread). `source()` uses
`put_nowait`, so a full buffer increments `dropped` rather than blocking — the documented
"backpressure" is drop-on-full, and window `slide`/`window_type` are recorded but not acted
on (REVIEW F8).

### 3.4 Workflow DAG

```text
run(context)
  loop:
    ready = steps whose deps are SUCCESS and whose condition(context) is truthy
    for each ready step: execute with retry_count retries, per-step StepResult
    if no step is ready and none pending → done
  state = SUCCESS iff every step is SUCCESS or SKIPPED
```

Execution is serial and deterministic; `condition` is evaluated against the shared context,
and each step's output is written back as `{step}_output`. `Step.timeout` is declared but
never enforced (REVIEW F3).

### 3.5 Stack pipeline

`WeaveStack.process(text)` visits layers in a fixed order, skipping any layer with no
instance, and appends `{'layer': ..., ...}` records plus per-stage timings:

```text
Observability span start → Chip map/cycle → Security auth → NLP embedding (psi)
 → Search → Inference → Scheduler cron → Compute allocation → Memory alloc/write (psi)
 → General QIS plan → Compiler → Render → Database insert → FileSystem object put
 → Observability metrics → TOTAL
```

Every stage is wrapped in `try/except`; a stage failure becomes a `{'layer', 'error'}`
entry, so the pipeline always completes and always returns a dict.

### 3.6 Fabric packet path

`WeavePacket.route()` implements deterministic XY DOR (east/west first, then south/north,
`0` = local delivery). `WeaveFabric.route_packet()` walks the path hop by hop, charging 1 ns
per hop, serialisation per body/tail flit, and 50 ns per inter-cluster hop from
`NOC.inter_cluster_delay_ns`. `latency_estimate_ns()` on the packet offers the same model
without mutating fabric counters.

### 3.7 Detection flow

```text
WeaveDetect().detect(level)
  for layer in LAYERS:                        # 37 entries, highest level first
     for check in layer.checks:
        run(check)  → CheckResult(status, detail, duration_us)
                     lazy import of the sibling module happens here
  → summary {checks_total, checks_passed, layers_total, layers_healthy}
```

## 4. State owners

Every mutable structure is process-local; nothing is shared between processes and nothing
is persisted except the two generated artefacts.

| Owner | State | Lifetime | Guarded by |
|---|---|---|---|
| `WeaveCache` | `{partition: CachePartition}` with `OrderedDict` entries, per-partition stats | object | none |
| `WeaveConfig` | 4 layered dicts (defaults/file/env/runtime), schemas, watchers, change log | object | none |
| `EventBus` | subscriber map, middleware lists, bounded event history, counters | object | none |
| `WeaveQueue` | `{topic: heap}`, in-flight map, dead letters, consumer map | object | `threading.Lock` |
| `WorkflowEngine` | workflow registry, run history, counters | object | none |
| `StreamEngine` / `Stream` | per-stream `queue.Queue` buffer, transforms, sinks, window | object | `queue.Queue` internals |
| `Weave_scheduler` | priority queue, DAGs, cron jobs, running tasks | object | two `threading.Lock`s + one thread per task |
| `WaveMemory` | eMRAM blocks + metadata, L2 arrays, TLB, NUMA map, counters | object | none |
| `Weave_db` | tables, B+Tree indexes, WAL LSN, transactions | object | `threading.RLock` |
| `Weave_fs` | inode tree, block map, page cache, snapshots, object store | object | none |
| `Weave_security` | keys, users, JWT secret + revocations, sessions, audit log | object | none |
| `Weave_observability` | metric registry, tracer spans, logger buffer, alert rules, health checks | object | none |
| `Weave_search` | inverted index, vector index, semantic map, trie | object | none |
| `WeaveFabric` | PCU grid, link counters, packet count, attached memory | object | none |
| `WeaveScheduler` | domain allocation counters, cranes, allocations, evolution population | object | none |
| `WeaveStack` | `OrderedDict` of layers, event ring (max 100), config dict | object | none |
| `WeaveDetect` | per-run reports only (stateless between runs) | call | none |

## 5. Concurrency

- **Threads exist in exactly one place.** `Weave_scheduler` spawns a `threading.Thread` per
  scheduled task and uses locks around its queue and DAG structures. `WeaveQueue` and
  `Weave_db` guard their mutations with `Lock`/`RLock`.
- **Everything else is single-threaded by contract.** `weave_event`, `weave_cache`,
  `weave_memory`, `weave_fs`, `weave_security`, `weave_observability` and `weave_stream`
  import `threading` but never acquire a lock; concurrent mutation from multiple threads is
  undefined behaviour rather than an error.
- **No async runtime.** Nothing uses `asyncio`; `weave_stream` and `weave_scheduler` are
  poll/thread based, and `EventBus.publish()` returns only after every handler ran.
- **No shared mutable global besides id counters.** `EventBus._next_event_id`,
  `EventBus._next_sub_id` and `WeaveQueue._next_msg_id` are class-level counters — the only
  cross-instance state in the repository, and the only places where two instances in one
  process influence each other.
- **Time is real wall-clock.** TTL expiry, delayed delivery and window boundaries all read
  `time.time()`; tests that depend on them need tolerance, not exact values.

## 6. Extension points

| Goal | Mechanism | Constraint |
|---|---|---|
| Add a fabric scale | Append to `WEAVE_SCALES` in `weave_spec` | `mesh_x × mesh_y` must equal `total_pcus` or `verify_spec()` errors |
| Add an instruction | `_inst(...)` call in Section 2 | The module-level assert fixes the count at 29; extend it deliberately |
| Change domain partitioning | `DOMAIN_CONFIGS[…].default_pcus_in_256` + `DOMAIN_PCU_BASE_RANGES` | Base counts must still sum to 256 |
| Add a scheduler strategy | `ScheduleStrategy` enum + branch in `WeaveScheduler.submit` | `submit` is one method; L3/L2 helpers are private |
| Add a service | New `weave_<name>.py` with `stats()` and a `__main__` demo | Must not import siblings; add a row to CI import matrix |
| Add a stack layer | Append to `WeaveStack.STACK_DEFINITION` + a loader in `_loader_for` | `deps` must name existing layer names for topological order |
| Add a detection layer | New `LayerReport` + checks in `weave_detect.LAYERS` | Import the module under test inside the check, never at module top |
| Plugin behaviour | `Plugin` subclass + `PluginManager.register/add_hook/call_hook` | No isolation: plugins run in-process |
| Bus hooking | `EventBus.add_middleware('before'|'after', fn)`, wildcard `*` subscriptions | Middleware can replace the event; return value is taken as the new event |
| Config-driven behaviour | `ConfigSchema` + `watch(key, cb)` + `set()` | Watchers fire on `set()`, not on file changes (REVIEW F5) |
| New codec format | `CodecFormat` enum + branch in `encode`/`decode` | Binary path currently does not round-trip (REVIEW F2) |
| New stream stage | `Stream.transform/sink/window` chaining | No parallelism; window types are metadata |
| New workflow pattern | `Step(condition=…, retry_count=…, on_failure=…)` | Retries sleep `min(retry_delay, 0.01)`; timeout ignored |

## 7. Invariants and failure modes

**Invariants that hold today** (checked by `verify_spec()` or by construction):

- 29 unique opcodes; 7 domains whose base PCU counts sum to 256.
- NoC flit fields sum to 16 bits; scale meshes are square and consistent.
- 8 expert profiles, 12 `FSM_5D` steps, 6 memory regions, 48-bit L2 address space.
- Import graph is acyclic: `spec ← fabric/energy`, `stack → detect → siblings`.
- `weave_spec.json` equals `export_json()` output.

**Failure modes, by blast radius:**

| Failure | Symptom | Blast radius |
|---|---|---|
| A kernel demo crashes | non-zero exit, traceback (`weave_proto`) | its own `__main__` only; import unaffected |
| Missing monorepo sibling | `✕` check in detect, `ERROR` event in stack, `None` instance | that layer only |
| Missing numpy | import error for `weave_detect`, `weave_chip_adapter` | those two plus `weave_stack.detect()` |
| Tampered kernel | `verify.py` FAIL `provenance`, CI red | whole repository gate |
| Over-budget task | `WeaveScheduler.submit` returns `None` | the submitted task |
| Workflow cycle | steps never become ready; run exits with `FAILED` and pending steps `SKIPPED` | that workflow |

**Not represented here.** Anything that needs the rest of the monorepo: AI inference
(`weave_os.weave_ai`), render pipeline (`weave_render*`), training (`wave_train`,
`crane_v3`), NLP embedding (`word2wave`), web server (`weave_web`), QIS simulator
(`qis_sim`), PCU mega-array (`pcu_mega_v2`), and the `weave_bridge`/`papercrane` packages
that `examples/` expects. The stack models their *position* in the layer graph without
their behaviour.
