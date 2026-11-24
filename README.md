# Weave Core — Integrated Runtime & Platform Services

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

The integration layer that binds the stack: unified hub/stack/fabric specs, event bus, config, plugin, cache, queue, workflow, codec, stream, i18n, memory, net, fs, db, security, search, observability and scheduler.

> **中文简介**：本仓库是 WeaveSummer 全栈计算架构拆分出的「Integrated Runtime & Platform Services」子项目，
> 保留原始目录布局与导入路径，以便与同系列其它仓库并排开发。

This repository is one slice of the **WeaveSummer** research portfolio — a
full-stack compute-fabric project spanning silicon, ISA, compiler, operating
system, renderer and wave-domain AI. The monorepo remains the integration
tree; this repository is the publication unit for one coherent subsystem.

## What is in here

| Component | Files | Size |
|---|---:|---:|
| `(root)` | 30 | 550 KiB |
| `examples` | 4 | 31 KiB |

- **Imported slice**: 34 files, 0.6 MiB.
- **Tests**: no dedicated test tree in this slice.
- **Primary language**: Python.

## Quick start

```bash
git clone <this-repo>
cd weave-core
python verify.py          # dependency-free self-check
make verify               # same, via make
```

Language-specific instructions live in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
and in the per-component README files carried over from the monorepo.

## Repository layout

The original monorepo directory names are preserved verbatim, so existing
imports (`import nostos`, `include "qis_pkg.vh"`, bare top-level module names)
keep working when the repository root is on `sys.path` / `-I`.

## Dependencies on sibling WeaveSummer repositories

This slice is complete for reading and for the checks in `verify.py`. Code
paths that integrate with other subsystems expect the sibling repositories to
be checked out **next to this one** (for example `../weave-core`). Detected
cross-repo imports:

- `global_toolchain_adapter` → weave-neuro
- `weave_visual_reason` → weave-gpu
- `weave_render_pipeline_v2` → weave-gpu
- `pcu_wavefield_accel` → weave-rtl
- `weave_fusion_render` → weave-gpu
- `weave_rt_render` → weave-gpu
- `pcu_mega_v2` → weave-rtl
- `weave_unified` → weave-os
- `weave_render` → weave-gpu
- `weave_os` → weave-os
- `word2wave` → weave-neuro
- `weave_web` → weave-os
- `papercrane` → weave-neuro
- `weave_bridge` → weave-neuro
- `weave_summer_os` → weave-os

See [DEPENDENCIES.md](DEPENDENCIES.md) for the full matrix and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map.

## Provenance

Extracted from the WeaveSummer monorepo at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`
on 2026-11-24. Every file's SHA-256 and original path are recorded in
[PROVENANCE.json](PROVENANCE.json). Build output, datasets, model weights,
vendored toolchains and secrets were excluded by rule; see
`docs/ARCHITECTURE.md` § Provenance policy.

## License

MIT — see [LICENSE](LICENSE).
