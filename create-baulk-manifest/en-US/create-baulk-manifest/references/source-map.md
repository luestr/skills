# Source Evidence and Maintenance Index

This skill is based on the `master` branch of `D:\DevData\baulk`. Verification was performed with a clean worktree at:

```text
master 7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6 (VERSION 6.1.0)
```

## Where each conclusion comes from

| Conclusion | Source location (relative to baulk repository) |
|---|---|
| Native top-level fields, default `extension=auto`, `venv` parsing | `tools/baulk/metadata.cc` `PackageMetaNative` |
| Only `64bit`/`32bit`/`arm64` architecture keys; each block reads only `url`/`hash`; x64 and ARM64 fallback order | `tools/baulk/metadata.cc` `resolveNativeURL` |
| Native manifests have no top-level `url`/`url64` handling | Whole `tools/baulk/metadata.cc` (compare `PackageMetaScoop`, which reads top-level `url`/`hash`) |
| Scoop variant field subset, `bin` mapped to `launchers`, fixed `auto` extension | `tools/baulk/metadata.cc` `PackageMetaScoop` |
| `Package`, `PackageEnv`, `LinkMeta` structures | `tools/baulk/baulk.hpp` |
| Hash prefix table, unprefixed default SHA256, suffix comparison | `lib/misc/hash.cc` `hnmaps`, `HashEqual` |
| `path@alias` parsing and default alias for `links`/`launchers` | `tools/baulk/baulk.hpp` `LinkMeta` |
| Symlink/launcher creation, `baulk.linkmeta.json`, MSVC compile and `baulk-lnk` proxy fallback | `tools/baulk/launcher.cc` |
| `BAULK_FORCE_ENABLE_PROXY_LAUNCHER` switch | `tools/baulk/compiler.cc` `Executor::Initialize` |
| Extension-to-extractor mapping, 7z lookup order, flattening | `tools/baulk/extractor.cc`, `tools/baulk/extractor.hpp`, `lib/misc/fs.cc`; `lookup_sevenzip()` has an inverted existence check |
| Supported ZIP compression methods | `lib/archive/zip/decompress.cc` |
| Install flow, cache verification, 4 download retries, single-EXE fallback, `force_delete`/`venv.mkdir` | `tools/baulk/pkg.cc` |
| venv expansion, INCLUDE/LIB/PATH, dependency-first loading, depth limit 31, local config overrides | `include/baulk/venv.hpp` |
| Default profile content, bucket fields, freeze checks | `tools/baulk/context.cc` |
| Version/weight selection and upgrade comparison | `tools/baulk/bucket.cc` `PackageMetaEx`, `PackageUpdatableMeta` |
| Bucket GitHub/Git update mechanisms and `buckets.lock.json` | `tools/baulk/bucket.cc`, `tools/baulk/commands.update.cc` |
| Bucket CRUD options and lock-file pruning | `tools/baulk/commands.bucket.cc` |
| Command list, aliases, and global options | `tools/baulk/baulk.cc`, `tools/baulk/commands.help.cc` |
| Per-command implementations | `tools/baulk/commands.*.cc` |
| VFS modes and directory layout | `lib/vfs/table.cc`, `lib/vfs/vfs.cc`, `include/baulk/vfs.hpp`, `docs/zh-CN/baulk-4.0.md` |
| Companion tool and downloader options (including inert `wind` options and `baulk-exec --vs-instance`/`--vc-preview`) | `docs/help.md`, `tools/wind/wind.cc`, `tools/baulk-exec/baulk-exec.cc`, `tools/baulk-update/baulk-update.cc` |

## Differences from older docs or intuition

1. **Native manifests must put URLs/hashes under `architecture.<arch>`.** Top-level `url`/`url64`/`url.hash` from old `docs/zh-CN/Concept.md` are not read by `PackageMetaNative` in current master; they are only read by `PackageMetaScoop` for Scoop-variant buckets.
2. **Unprefixed hashes compare as SHA-256**, not BLAKE3. BLAKE3 requires the `BLAKE3:` prefix.
3. **`uhash` is not read.** A few historical official bucket manifests (such as aria2 and openjdk8) use `uhash`, but baulk master leaves `hash` empty and skips verification; do not copy that pattern.
4. **`links`/`launchers`/`venv` are read only from the top level.** Placing them under `architecture.<arch>` has no effect.
5. **`extension: "exe"` is single-file copy mode**, not an installer-exe extraction mode. It also does **not** rename the file to `<package-name>.exe` or create a link automatically; it moves the downloaded file into the package root under its downloaded name, and the manifest's top-level `links`/`launchers` control exposed entries. Only `auto` runs `expand_fallback_exe` for a single PE with no embedded archive (installs as `<package-name>.exe` and automatically links that name).
6. **The 7z lookup order has a source defect**: the intent is registry (7-Zip / 7-Zip-Zstandard) → `local/bin/7z.exe` → `PATH`, but `lookup_sevenzip()` is written as “return that path when it does not exist; continue searching PATH when it does exist,” so the actual behavior differs from the intent. The skill docs describe the actual behavior.
7. **Flattening** strips a single outermost directory, but stops if the only directory is named `bin`; empty directories also count in the directory tree (affecting `MakeFlattened` decisions). Payload paths must match the actual installed relative paths.
8. **`wind`'s `-W/-R/-K/-O` have no effect**: `tools/wind/wind.cc` registers `W/R/K/O` but its dispatch cases are lowercase `w/f/k/o`; `-W/--cwd`, `-R/--replace`, `-K/--insecure`, and `-O/--output` are ignored, so files save to the current directory. `-A/--user-agent`, `--https-proxy`, `--no-cache`, `-V`, `-h`, and `-v` work.
9. **`baulk-update` registers `-P/--profile` without handling it**: it is not in `--help`, and `ParseArgv` registers the value while the `switch` has no matching case, so it has no effect.
10. **`baulk-lnk`/`baulk-winlnk` naming**: the CMake target is `baulk-winlnk`, while `docs/help.md` also writes `baulk-wlnk`; the actual binaries are `baulk-lnk.exe` (console) and `baulk-winlnk.exe` (GUI).
11. **Global `--force-delete` crashes**: option `1002` in `tools/baulk/baulk.cc` sets `IsForceDelete = true` without `break`, falling through to `1003` and calling `SetGhProxy(oa)` where `oa` is `nullptr` because the option takes no argument. Verified on installed `6.1.0`: `baulk --force-delete version` exits with `-1073741819` (`0xC0000005`). Unpatched builds therefore cannot trigger manifest `force_delete` paths via this option; patching requires adding `break;` in `case 1002` (or making `SetGhProxy` ignore null).
12. **Shell extensions**: `extension/baulk-extension` exposes the Explorer command `Open Baulk Termianl Here` (title spelling is from source) and launches `baulk-terminal.exe --vs -W <folder>`; `extension/unscrew-extension` exposes `Extract Here` and launches `unscrew.exe --flat <files>`, but its `Invoke` loop always calls `GetItemAt(0, ...)`, so only the first item is passed when multiple files are selected. They are managed by the installer/register scripts and are not CLI commands.

## Maintenance checklist

After updating Baulk, first rerun test samples with `scripts/baulk_manifest.py validate`, then check whether these areas changed:

1. `metadata.cc`: top-level field set, architecture keys, placement of hash/URL, default extension.
2. `hash.cc`: prefix table and unprefixed default algorithm.
3. `extractor.hpp` / `extractor.cc`: extension enum, format detection, 7z lookup, flattening.
4. `pkg.cc` / `launcher.cc` / `venv.hpp`: install paths, `force_delete`, launchers, venv variables.
5. `commands.*.cc` / `baulk.cc`: new commands, aliases, global options, profile fields, companion tools.
6. Keep the Chinese and English `references/` and `scripts/baulk_manifest.py` constants in sync, then rerun both language evaluation suites.
