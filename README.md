# Platform Runtime & Services

Integrated runtime layer: unified hub/stack/fabric, specification, event bus, config, plugin, cache, queue, workflow, codec, memory, net, fs, db, security, search and observability.

> One repository, one subproject. Part of a fine-grained portfolio extracted
> from the WeaveSummer monorepo (source commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`).

## What is in here

| Component | Files | Size |
|---|---:|---:|
| `(root)` | 33 | 638 KiB |
| `examples` | 4 | 31 KiB |

37 files, 0.7 MiB.

## Quick start

```bash
git clone https://github.com/yuhang997613/platform-core.git
cd platform-core
python verify.py
```

## Verification

`python verify.py` checks every file hash in `PROVENANCE.json`, compiles the
Python sources and resolves README links. CI runs the same check.

## Provenance

Extracted from the WeaveSummer monorepo at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`. Every file's
source path, source hash and export hash is recorded in `PROVENANCE.json`.

## License

MIT.
