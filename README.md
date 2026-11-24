# Weave Core — Integrated Runtime & Platform Services

[![CI](https://github.com/yuhang997613/weave-core/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/weave-core/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> Part of the **WeaveSummer** research portfolio — [all repositories](https://github.com/yuhang997613?tab=repositories).

![Python](https://img.shields.io/badge/python-3.9%2B-blue)

The **specification-and-services slice** of the WeaveSummer compute-fabric
project: one single-source-of-truth hardware specification (`weave_spec.py`),
the PCU-mesh/MoE runtime model built on it (`weave_fabric.py`,
`weave_energy.py`, `weave_energy_plot.py`), and 24 further modules — the L19
chip adapter, a cross-layer detector, 9 horizontal platform services (event,
config, plugin, cache, queue, workflow, codec, stream, i18n) and 13
infrastructure layers (memory, net, fs, db, security, search, observability,
scheduler, display, compiler, compat, proto, perf).

> **中文简介**：本仓库是 WeaveSummer 全栈计算架构拆分出的
> 「Integrated Runtime & Platform Services」子项目。它是**平铺的 28 个模块**，
> 不是可独立启动的系统：真正的组合入口 `weave_hub.py` / `weave_stack.py`
> 在兄弟仓库 `weave-os` 中。已验证「库子集」可导入、可单独运行；
> 端到端集成需要并排克隆兄弟仓库。

## What this layer actually is

| Claim | Reality in this repository |
|---|---|
| Spec / runtime model | ✅ `weave_spec.py` + `weave_fabric.py` — self-contained, runnable |
| Platform services | ✅ 9 services, import-clean, each with a self-checking `__main__` demo |
| Infra layers (L4–L16) | ✅ memory, net, fs, db, security, search, observability, scheduler, compiler, compat, proto |
| Deterministic runnable subset | ✅ 26 of 28 module demos exit 0 (see [Verified runnable subset](#verified-runnable-subset)) |
| Composition / entry points | ❌ `weave_hub`, `weave_stack` are **not** here — they live in `weave-os` |
| Integration test suite | ❌ none in this tree; one external suite exists in `weave-os/tests` |
| `verify.py` green ⇒ runnable | ❌ no — it checks hashes, syntax and links only; 2 demos still crash |

Everything in this README was executed on 2026-11-24 from the repository root.
Full command log, findings and verdict: [docs/REVIEW.md](docs/REVIEW.md).
Design and data flow: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Status (verified)

| Check | Command | Result |
|---|---|---|
| Provenance + syntax + links | `python verify.py` | `PASS`, exit 0 |
| Import every module | `python -c "import …"` (28 modules) | all 28 OK, exit 0 |
| Module self-demos | `python <module>.py` (28 modules) | 26 exit 0, **2 exit 1** |
| Core import contract | `python -c "import weave_cache, weave_config, weave_event, weave_queue, weave_spec"` | `core ok`, exit 0 |
| Composition entry point | `python -c "import weave_hub"` | `ModuleNotFoundError`, exit 1 |
| Composition entry point | `python -c "import weave_stack"` | `ModuleNotFoundError`, exit 1 |
| pytest suite | `python -m pytest examples -q` | exit 5 — `no tests ran` (there are none) |

## Layer diagram

L19–L1 is the 19-layer stack defined by `weave_stack.STACK_DEFINITION` in
`weave-os`. `■` = served by a module in **this** repository, `□` = sibling
repository, `·` = not represented in the stack (horizontal service or model).

```
        ┌──────────────────────────────────────────────────────────────┐
 L19    │ ■ weave_chip_adapter.py   SW→HW map, 14 912-PCU chip model  │
 L18    │ □ qis_sim                          (weave-os)               │
 L17    │ □ pcu_mega_v2   · weave_fabric.py · weave_spec.py (model)   │
 L16    │ ■ weave_memory.py          L1 regs → L3 eMRAM → L5 remote   │
 L15    │ □ weave_unified                    (weave-os)               │
 L14    │ ■ weave_compiler.py   legacy v1 lexer/parser/opt/codegen    │
 L13    │ ■ weave_compat.py  ■ weave_proto.py   x86/CUDA/DX → QIS      │
 L12    │ ■ weave_security.py    TLS-sim, JWT, RBAC, AES-GCM, audit    │
 L11    │ ■ weave_net.py         UDP/TCP sockets + packet log         │
 L10    │ ■ weave_db.py          SQL subset, B+Tree, WAL/MVCC, ACID   │
 L9     │ ■ weave_fs.py          VFS inode tree, POSIX, snapshots     │
 L8     │ ■ weave_display.py  □ weave_render (weave-gpu)             │
 L7     │ ■ weave_search.py      BM25 + vector + Trie autocomplete    │
 L6     │ ■ weave_observability.py  ■ perf_monitor.py                 │
 L5     │ □ crane_v3                         (weave-neuro)            │
 L4     │ ■ weave_scheduler.py  · weave_workflow.py (helper, not loaded) │
 L3     │ □ weave_os.weave_ai                (weave-os)               │
 L2     │ □ word2wave                        (weave-neuro)            │
 L1     │ □ weave_web                        (weave-os)               │
        ├──────────────────────────────────────────────────────────────┤
 horiz. │ · event · config · plugin · cache · queue · codec · stream   │
        │ · i18n · detect          (cross-cutting, not stack layers)   │
        └──────────────────────────────────────────────────────────────┘
```

14 of the 28 modules serve a named layer, 9 are horizontal services, and 5 are
model/diagnostic code (`spec`, `fabric`, `energy`, `energy_plot`, `detect`).
Exact ownership and state are tabulated in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Module table

28 modules, 12 481 lines total (13 406 counting the three example scripts). "main" = has a `if __name__ == "__main__"`
self-check; "3rd party" = imports outside the standard library.

| Module | LOC | Responsibility | Key symbols | main | 3rd party |
|---|---:|---|---|:--:|---|
| `weave_spec.py` | 908 | Single source of truth: QIS v3.0 29-inst ISA, 7 domains, 8 MoE experts, 7 scales (4→65 536 PCUs), 12-step 5-D FSM, 48-bit address map | `WEAVE_SCALES`, `INSTRUCTIONS`, `DOMAIN_CONFIGS`, `EXPERT_PROFILES`, `verify_spec()`, `export_json()` | ✅ | — |
| `weave_fabric.py` | 1045 | PCU mesh + XY-NoC + MoE router model + 5-level scheduler + crane lifecycle/evolution | `WeaveFabric`, `WeavePCU`, `WeavePacket`, `WeaveScheduler`, `CraneInstance`, `demo()` | ✅ | — |
| `weave_energy.py` | 628 | Multi-scale energy/TOPS-per-watt model vs industry chips | `generate_report()`, `WORKLOADS`, `COMPETITORS_LARGE` | ✅ | — |
| `weave_energy_plot.py` | 282 | Matplotlib figures for the energy report | `main()` | ✅ | numpy, matplotlib |
| `weave_chip_adapter.py` | 645 | 18-layer SW→HW resource map, chip power/thermal/area budget, optional `global_toolchain_adapter` bridge | `ChipSpec`, `WeaveChipAdapter`, `ChipPipeline`, `bridge_to_global_toolchain()` | ✅ | numpy |
| `weave_detect.py` | 2141 | 24-layer availability/correctness detector over 28 sibling modules | `WeaveDetect`, `DetectionLevel`, `quick_detect()` | ✅ | numpy |
| `weave_memory.py` | 574 | L1 regfile → L2 SRAM → L3 eMRAM → L4 persist → L5 remote; TLB, NUMA | `MemoryConfig`, `WaveMemory`, `TLBEntry` | ✅ | — |
| `weave_compiler.py` | 714 | Lexer → recursive-descent parser → AST → optimiser → codegen (marked LEGACY v1) | `Lexer`, `Parser`, `Optimizer`, `CodeGenerator`, `Weave_compiler` | ✅ | — |
| `weave_compat.py` | 112 | Dual-path (JIT + native) x86/CUDA/DX translation to QIS | `Weave_compat` | ✅ | — |
| `weave_proto.py` | 120 | PE/MZ, DXBC and IPv4/TCP/UDP header parsing → QIS ops | `Weave_proto` | ⚠️ | — |
| `weave_security.py` | 443 | TLS-1.3 *simulation*, X.509, JWT, RBAC/ABAC, AES-GCM, audit log | `CryptoProvider`, `JWTEngine`, `TLSEngine`, `Weave_security` | ✅ | optional `cryptography` |
| `weave_net.py` | 103 | Real UDP/TCP sockets, ICMP framing, packet log | `Weave_net` | ✅ | — |
| `weave_db.py` | 580 | SQL subset, B+Tree index, WAL+MVCC transactions, plan optimiser, pool | `BPlusTree`, `WALEntry`, `SQLParser`, `Weave_db` | ✅ | — |
| `weave_fs.py` | 592 | VFS inode tree, POSIX layer, page cache, permissions, snapshots | `Inode`, `VFS`, `Weave_fs` | ✅ | — |
| `weave_display.py` | 123 | RGB24 framebuffer → ANSI / PNG / ASCII | `Weave_display` | ⚠️ | — |
| `weave_search.py` | 363 | Inverted index, BM25, vector cosine, Trie autocomplete, facets | `Trie`, `InvertedIndex`, `VectorIndex`, `FacetAggregator`, `Weave_search` | ✅ | — |
| `weave_observability.py` | 492 | Counter/Gauge/Histogram/Summary, spans, JSON logs, health, alerts, Prometheus text | `Metric`, `Counter`, `Tracer`, `Weave_observability` | ✅ | — |
| `perf_monitor.py` | 492 | PMC simulation, hotspot/flame data, regression gate | `PerformanceMonitor`, `HotspotAnalyzer` | ✅ | — |
| `weave_scheduler.py` | 444 | Cron parser, DAG workflow, 4-level priority queue, retries/timeouts | `CronExpression`, `PriorityQueue`, `WorkflowDAG`, `Weave_scheduler` | ✅ | — |
| `weave_workflow.py` | 220 | DAG steps, conditional/parallel/sub-workflow, retry, state machine | `Step`, `Workflow`, `WorkflowEngine` | ✅ | — |
| `weave_event.py` | 193 | Event bus: subscribe/once/unsubscribe, priorities, middleware, replay | `Event`, `EventBus`, `EventPriority` | ✅ | — |
| `weave_config.py` | 165 | Layered config (defaults<file<env<runtime), schema validation, hot reload | `WeaveConfig`, `ConfigSchema`, `Environment` | ✅ | — |
| `weave_plugin.py` | 230 | Plugin registry, lifecycle hooks, dependency resolution (**no sandbox**) | `PluginManager`, `Plugin`, `PluginState` | ✅ | — |
| `weave_cache.py` | 184 | LRU/LFU/TTL eviction, partitioned cache, hit statistics | `WeaveCache`, `CacheEntry`, `EvictionPolicy` | ✅ | — |
| `weave_queue.py` | 185 | Priority + delayed-delivery queue, ACK/NACK, retries, dead-letter | `WeaveQueue`, `Message`, `MessagePriority` | ✅ | — |
| `weave_codec.py` | 146 | JSON/binary/raw codec, schema registry, zlib, versioning | `WeaveCodec`, `CodecSchema`, `CodecFormat` | ✅ | — |
| `weave_stream.py` | 202 | Source/transform/sink pipeline, tumbling/sliding/session windows, back-pressure | `StreamEngine`, `Stream`, `Window` | ✅ | — |
| `weave_i18n.py` | 155 | Translation tables, interpolation, plural rules, locale fallback | `I18n` | ✅ | — |

⚠️ = module imports fine, but its `__main__` demo exits non-zero (see below).

`examples/` (4 files, 925 LOC) are **demos, not tests**: `flock_demo.py`,
`weaving_8_subsystem.py`, `weaving_e2e.py` import `weave_bridge` and
`papercrane` from sibling repositories and therefore cannot run here:

```
$ python examples/weaving_e2e.py
ModuleNotFoundError: No module named 'weave_bridge'        (exit 1)
```

## Verified runnable subset

Tier 0 — standard library only, no sibling repositories needed (25 modules):

```
weave_spec  weave_fabric  weave_energy  weave_memory  weave_compiler
weave_compat  weave_proto*  weave_security  weave_net  weave_db  weave_fs
weave_display*  weave_search  weave_observability  perf_monitor
weave_scheduler  weave_workflow  weave_event  weave_config  weave_plugin
weave_cache  weave_queue  weave_codec  weave_stream  weave_i18n
```

Tier 1 — needs `numpy`: `weave_chip_adapter`, `weave_detect`.
Tier 2 — needs `matplotlib` (+ `numpy`): `weave_energy_plot`.
Tier 3 — composition only, not part of the 28: `weave_hub`, `weave_stack`
(weave-os), `examples/*` (weave-neuro), the integration layers that
`weave_detect` probes, and the `global_toolchain_adapter` bridge in
`weave_chip_adapter`.

Demo results (28 modules, 2026-11-24):

```
26 modules: exit 0  (most print a final "[PASS] <module>: … ready" line)
weave_proto.py     exit 1   IndexError: index out of range   (line 90, data[47])
weave_display.py   exit 1   NameError: name 'WeaveDisplay' is not defined
```

`weave_proto.parse_ip()` guards its TCP branch with `len(data) >= 28` but then
reads `data[47]`; `weave_display`'s demo instantiates `WeaveDisplay` while the
class is named `Weave_display`. Both are one-line fixes, both are invisible to
`verify.py` (see [docs/REVIEW.md](docs/REVIEW.md) finding F2).

The fabric/energy model is the one place where the slice composes on its own:

```
$ python weave_fabric.py
Spec valid: True
Fabric: 16×16 = 256 PCUs | Clusters: 4 × 64 PCUs | Power (idle): 11.5 mW
… 8 tasks scheduled, 61.0 ns makespan, 0.78 nJ total energy
After 5 evolve steps: generation=5, population=8
Power (after release): 10.5 mW                                    (exit 0)
```

## Composition instructions

`weave_hub` / `weave_stack` are **not** in this repository. To compose the full
runtime, check the sibling repositories out side by side (they are already laid
out this way in `dist/github-repos/`):

```
work/
├── weave-core/     ← this repository
├── weave-os/       weave_hub.py, weave_stack.py, weave_os/, weave_web
├── weave-neuro/    word2wave, papercrane, weave_bridge, crane_v3
├── weave-gpu/      weave_render, weave_rt_render, weave_visual_reason
├── weave-rtl/      pcu_mega_v2, qis_rtl
├── weave-silicon/  weave_4nm_*
└── weave-tooling/  scripts/weave_bench.py
```

Then put every sibling on the path and import bottom-up:

```bash
export PYTHONPATH="$PWD/work/weave-core:$PWD/work/weave-os:$PWD/work/weave-neuro:\
$PWD/work/weave-gpu:$PWD/work/weave-rtl"

python -c "import weave_spec; print(weave_spec.verify_spec()['valid'])"   # SSOT
python -c "import weave_fabric; weave_fabric.demo()"                       # model
python -c "import weave_stack"                                             # L19→L1
python -c "import weave_hub"                                               # full hub
```

Composition order is dictated by the imports, and it is observable: from
`weave-core` the hub cannot be imported at all, and from `weave-os` the first
missing module is the sibling on its very first line.

```
$ python -c "import weave_hub"                        # cwd = weave-core
ModuleNotFoundError: No module named 'weave_hub'                              (exit 1)

$ python -c "import weave_hub"                        # cwd = weave-os
  File ".../weave-os/weave_hub.py", line 12, in <module>
    from word2wave import Word2Wave
ModuleNotFoundError: No module named 'word2wave'                              (exit 1)

$ python -c "import weave_stack"                      # cwd = weave-os
stack ok <class 'weave_stack.WeaveStack'>                                     (exit 0)
```

`weave_hub.py` pulls 20 modules from this slice (`weave_proto`, `weave_memory`,
`weave_security`, `weave_db`, `weave_observability`, `weave_search`,
`weave_compiler`, `weave_scheduler`, `weave_fs`, `weave_chip_adapter`,
`weave_detect`, `weave_event`, `weave_config`, `weave_plugin`, `weave_cache`,
`weave_queue`, `weave_workflow`, `weave_codec`, `weave_stream`, `weave_i18n`),
and every class name it expects exists here — that contract is verified in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#composition-contract).

## Repository layout and tooling

```
weave-core/
├── weave_*.py, perf_monitor.py   flat modules (28) — no package, root on sys.path
├── examples/                     3 demos + __init__.py (need siblings)
├── docs/ARCHITECTURE.md          module map, L19→L1, data flow, seams
├── docs/REVIEW.md                deep-review method, evidence, findings
├── verify.py                     provenance + compile + README-link check
├── Makefile                      verify / test / smoke / imports
├── pyproject.toml                metadata, flat-module list, optional extras
├── PROVENANCE.json               34 files, SHA-256, source commit
└── .github/workflows/ci.yml      compileall + verify + import smoke
```

```bash
python verify.py        # provenance hashes + syntax + README links → PASS
make verify             # same
make imports            # import all 28 modules (exit 0 today)
make smoke              # run every module demo; currently reports 2 failures
```

GNU `make` was not installed in the review environment, so the three targets were
validated by running their command lines directly: `python verify.py` (PASS),
the 28-module import one-liner (`all 28 modules imported`), and the per-module
demo loop (26 pass, 2 fail).

The modules are deliberately flat: there is no package directory, and nine of
them still execute `sys.path.insert(0, Path(__file__).parent)` at import time so
that `python weave_fabric.py` works from anywhere. Keep the repository root on
`sys.path` (or `PYTHONPATH`) rather than installing it as a package.

## Known limitations

- **No test suite in this tree.** `verify.py` compiles files and checks hashes;
  it never imports or executes a module. Two demos are broken and CI is green.
  `pytest` now runs (see `pyproject.toml`) but collects nothing — exit 5,
  `no tests ran` — because `examples/` contains no `def test_`. The only
  behavioural suite that covers this slice lives in
  `weave-os/tests/test_weave_proto.py` (12 tests) and passes 12/12 when
  `PYTHONPATH` points at `weave-core`.
- **`pytest` used to abort in this workspace** before `pyproject.toml` pinned the
  rootdir: the workspace root contains a `.dsh_tmp` junction whose target is
  absent, so pytest died with `FileNotFoundError` (exit 2) before collection.
  With the config in place it reports the truth instead of crashing.
- **Integration needs siblings.** Import failures are the normal state for the
  composition modules, and several modules swallow them (`weave_detect`,
  `weave_chip_adapter`, `weave_security`, `weave_stack` in weave-os), so a
  missing dependency degrades silently instead of failing loudly.
- **`weave_energy.py` writes into the current directory.** Its `__main__`
  rewrites `weave_energy_report.json`, which is a provenance-tracked artefact —
  running the demo inside the repository makes `python verify.py` fail its hash
  check. Run it from another directory.
- **Hardware claims conflict.** `weave_spec.py` describes a 22FDX, 1 GHz,
  256-PCU `FABRIC_16X16` (2.048 TOPS, 128 mW); `weave_chip_adapter.py` describes
  a 4 nm, 5 GHz, 14 912-PCU, 217 W chip whose own `ChipSpec.theoretical_tops`
  evaluates to 152 698.9 TOPS while its docstring says "152.7 TOPS" and
  "100K TOPS". Both are presented as *the* chip.
- **`weave_compiler.py` is marked legacy** ("已被 qsl_compiler_v2.py 完全替代")
  but is still the module wired into the L14 layer.
- **Security is demonstrative**, not production: TLS-1.3 is a handshake
  simulation, the plugin "sandbox" is not implemented, and AES/ChaCha silently
  return `None` when `cryptography` is absent.

## Provenance

Extracted from the WeaveSummer monorepo at commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41` on 2026-11-24.
`PROVENANCE.json` records 34 entries (28 modules + 2 JSON data files + 4
example files) with SHA-256 hashes and original paths; `verify.py` re-checks all
of them. `README.md`, `docs/*` and the tooling files are review output, not
export artefacts, and are intentionally outside the provenance list.
See [DEPENDENCIES.md](DEPENDENCIES.md) for the cross-repository matrix.

## License

MIT — see [LICENSE](LICENSE).