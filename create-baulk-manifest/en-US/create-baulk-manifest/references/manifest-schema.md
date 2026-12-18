# Baulk Native Manifest Schema (master)

This document describes the native bucket manifest format actually read by the `baulk` master branch (verified against version `6.1.0`, commit `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`). A native manifest lives at `bucket/<package-name>.json` in a bucket repository; the file name without `.json` is the package name used by install, query, and dependency references.

## Complete example

```json
{
    "description": "ZTool is a small diagnostic utility for Windows.",
    "version": "2.4.1",
    "homepage": "https://example.invalid/ztool",
    "license": "MIT",
    "notes": "Run ztool --new to create a configuration file in its VFS.",
    "architecture": {
        "64bit": {
            "url": "https://downloads.example.invalid/ztool/2.4.1/ztool-2.4.1-win64.zip",
            "hash": "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        },
        "arm64": {
            "url": "https://downloads.example.invalid/ztool/2.4.1/ztool-2.4.1-win-arm64.zip",
            "hash": "BLAKE3:fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"
        }
    },
    "extension": "zip",
    "launchers": [
        "bin\\ztool.exe"
    ],
    "links": [
        "bin\\ztool-helper.exe",
        "etc\\ztool.conf@ztool.conf"
    ],
    "suggest": [
        "git"
    ],
    "force_delete": [
        "${BAULK_VFS}\\.ztool"
    ],
    "venv": {
        "category": "ztool",
        "path": [
            "${BAULK_PKGROOT}\\bin",
            "${BAULK_VFS}\\bin"
        ],
        "include": [
            "${BAULK_PKGROOT}\\include"
        ],
        "lib": [
            "${BAULK_PKGROOT}\\lib"
        ],
        "mkdir": [
            "${BAULK_VFS}\\tmp"
        ],
        "env": [
            "ZTOOL_HOME=${BAULK_VFS}\\ztool",
            "ZTOOL_BUNDLE=${BAULK_PKGROOT}\\share"
        ],
        "dependencies": [
            "git"
        ]
    }
}
```

Manifests are standard UTF-8 JSON. Baulk's parser accepts comments, but this skill emits pure JSON for editors, review, and `baulk_manifest.py validate`.

## Top-level fields

| Field | Type | Runtime purpose and requirements |
|---|---|---|
| `description` | string | Required. Shown by `search`, `info`, and install messages. |
| `version` | string | Required. Version comparison uses `bela::version`; write the release version such as `2.4.1` or `v7.5.0`. |
| `homepage` | string | Recommended required. Project homepage shown by `info`. |
| `license` | string | Recommended required. SPDX identifier, multiple licenses, or license URL shown by `info`. |
| `notes` | string | Optional. Notes printed after installation. |
| `architecture` | object | Required. The only URL/hash source for native manifests; see below. |
| `extension` | string | Optional, default `auto`. Only `auto`, `exe`, `msi`, `zip`, `7z`, `tar`; lowercased at runtime. |
| `links` | string or array | Optional payload paths symlinked into `local/bin` after install. Arrays are recommended. |
| `launchers` | string or array | Optional payload paths wrapped with launchers in `local/bin` after install. Arrays are recommended. |
| `force_delete` | string or array | Optional paths recursively deleted by `baulk remove --force-delete`. Use an array. |
| `suggest` | string or array | Optional package names shown after install; they are not installed automatically. Use an array. |
| `venv` | object | Optional virtual environment: PATH, INCLUDE, LIB, environment variables, directory creation, and dependencies. |

Baulk master silently ignores unknown fields, while this skill's validator reports them as errors so fields copied from old docs or Scoop manifests do not slip in unnoticed.

## architecture: platform selection and hashes

```json
"architecture": {
    "64bit": {
        "url": "https://example.invalid/pkg-win64.zip",
        "hash": "sha256:..."
    },
    "32bit": {
        "url": "https://example.invalid/pkg-win32.zip",
        "hash": "sha256:..."
    },
    "arm64": {
        "url": "https://example.invalid/pkg-win-arm64.zip",
        "hash": "sha256:..."
    }
}
```

- Only `64bit`, `32bit`, and `arm64` are recognized.
- Each architecture block reads only `url` and `hash`; anything such as `links`, `launchers`, or `venv` placed inside it is ignored and must live at the top level.
- Selection order (`resolveNativeURL` in `tools/baulk/metadata.cc`):
  - x64 baulk: `64bit` → `32bit`;
  - ARM64 baulk: `arm64` → `64bit` → `32bit`.
- The current master native parser **does not read top-level `url`/`url64`/`url.hash`/`url64.hash`**. Those fields from older docs cannot be the sole download source for a native manifest; put all downloads under `architecture`.
- A few historical manifests in the official bucket use `uhash`; master does not read it. Do not copy that field; use `hash`.
- `url` should be a downloadable `http://` or `https://` address.

### Hash syntax

`HashEqual` in `lib/misc/hash.cc`:

- Without a prefix, the default algorithm is **SHA256** (old blog posts claiming BLAKE3 by default do not match current source).
- With a prefix, the format is `<algorithm>:<hex digest>` and the prefix is case-insensitive.
- Supported algorithms, prefixes, and complete digest lengths:

| Algorithm | Accepted prefix | Full length | Recommended calculation |
|---|---|---|---|
| SHA-224 | `SHA224:` | 56 | Python `hashlib` / `baulk_manifest.py hash --algorithm sha224` |
| SHA-256 | `SHA256:` or no prefix | 64 | `baulk sha256sum <file>` or script `hash` |
| SHA-384 | `SHA384:` | 96 | script `hash --algorithm sha384` |
| SHA-512 | `SHA512:` | 128 | script `hash --algorithm sha512` |
| SHA3-224 | `SHA3-224:` | 56 | script `hash --algorithm sha3-224` |
| SHA3-256 | `SHA3-256:` or `SHA3:` | 64 | script `hash --algorithm sha3-256` |
| SHA3-384 | `SHA3-384:` | 96 | script `hash --algorithm sha3-384` |
| SHA3-512 | `SHA3-512:` | 128 | script `hash --algorithm sha3-512` |
| BLAKE3 | `BLAKE3:` | 64 | `baulk b3sum <file>` or script `hash --algorithm blake3` |

The source compares by checking whether the computed value ends with the manifest value, so shorter digests can be accepted; this skill requires full-length digests to avoid ambiguity and weak verification. Prefer `sha256:` when generating manifests. For BLAKE3, write `BLAKE3:`, otherwise the value is interpreted as SHA256. The validator accepts only the prefixes listed above (case-insensitive); spellings such as `SHA-256:`, `SHA3_256:`, and `SHA-3:` are not recognized by master and are rejected.

## extension: extraction behavior

| Value | Behavior | When to use |
|---|---|---|
| `auto` (default when omitted) | Sniffs the magic bytes; ZIP, TAR/TAR-compressed streams, gz/xz/bz2/zstd, and MSI use built-in paths; 7z/rar/cab/deb/dmg/rpm/wim/nsis use `7z.exe`; a PE executable without an embedded archive falls back to single-file handling during install (see below). | Unknown formats, self-extracting EXEs for auto detection, or letting baulk choose the right path. |
| `zip` | Built-in ZIP extractor requiring an actual ZIP; supports store, deflate, deflate64, zstd, LZMA, XZ, bzip2, PPMd, and Brotli. | Standard ZIPs (including those compression methods) without external 7z. |
| `msi` | Unpacks contents through the Windows Installer API; does not execute the installer. | Real `.msi` packages. |
| `7z` | Runs external `7z.exe`; the intended lookup order is registry `SOFTWARE\7-Zip` / `SOFTWARE\7-Zip-Zstandard`, `local/bin/7z.exe` (usually from the `7z` package), then `PATH`, but master's `lookup_sevenzip()` has an inverted existence check (see `baulk-capabilities.md`). | `.7z`, rar, cab, NSIS, dmg, wim, and other archives handled by 7z, or installers confirmed to unpack with 7z. |
| `tar` | Built-in TAR/compressed-stream extractor: tar, tar.gz, tar.xz, tar.bz2, tar.zstd, and single compressed files; no 7z dependency. | `.tar.*` archives or single compressed streams. |
| `exe` | Does not extract an archive; moves the downloaded file into the package root under its original file name. It does **not** rename the file to `<package-name>.exe` or create a link automatically. Top-level `links`/`launchers` must name that downloaded file name. | A single PE executable when you want explicit control over the exposed entry name via `links`/`launchers`; not for ZIP/MSI archives. |

Single-file PE handling differs between the two modes: with `auto`, if the PE has no embedded archive, install runs `expand_fallback_exe`, installs it as `<package-name>.exe`, automatically links `<package-name>.exe` into `local/bin`, and marks compatibility mode in the local lock metadata. With explicit `exe`, only `extract_exe` moves the file; no link is created automatically. A self-extracting EXE with an embedded archive can use `auto` (extract the embedded archive), `7z`, or the matching archive format; if you only want to install the whole EXE as a single file, use `exe` and put that EXE's file name in the exposed entry lists.

All archive extraction paths call `MakeFlattened`: if the payload has a single outermost directory whose name is not `bin`, that directory is stripped. For example, a ZIP containing only `ztool-2.4.1/bin/ztool.exe` becomes `bin\ztool.exe` relative to the package root. If the outer level has multiple files/directories, or the only directory is named `bin`, no further stripping occurs. Write `links`, `launchers`, and `venv.path` using the post-stripping paths; `baulk_manifest.py inspect` reports paths with the same rules.

## links and launchers

Both fields use the same format: an array of strings (baulk also accepts a single string).

- `"bin\\tool.exe"`: creates a link or launcher named `tool.exe` in `local/bin`.
- `"bin\\tool.exe@mytool"`: splits path and alias at the first `@`, creating an entry named `mytool` in `local/bin`.
- Without `@`, the alias is the file name of the path.
- Paths are relative to the package root, not to `local/bin`, and must not be absolute or contain `..`.
- Duplicate aliases (case-insensitive) across `links` and `launchers` overwrite each other; the validator reports them as errors.

Choosing between them (based on `tools/baulk/launcher.cc` and project docs):

- `links`: creates a symbolic link in `local/bin`. Good for standalone command-line programs that do not depend on DLLs in their own directory; also useful for data files that should appear in `local/bin` next to the command, such as `curl-ca-bundle.crt`.
- `launchers`: creates a real Windows launcher. If a Visual Studio build environment is detected, baulk compiles a small launcher; otherwise it creates a proxy launcher pointing at `baulk-lnk.exe` (setting `BAULK_FORCE_ENABLE_PROXY_LAUNCHER=1` disables compilation and forces proxies). Use when the EXE depends on DLLs/resources beside it or does not behave well when started through a symlink.
- When unsure, prefer `launchers` for compatibility; use `links` for standalone small tools.

Launcher targets are recorded in `local/bin/baulk.linkmeta.json` and cleaned up per package on uninstall.

## venv and path variables

`venv` loads an isolated environment for the package through `baulk-exec -E <package>`, `baulk-terminal -E <package>`, `baulk-dock`, and similar entry points without modifying system environment variables.

| Field | Type | Purpose |
|---|---|---|
| `category` | string | Display category such as `java`, `golang`, `rust`; `search`/`list` show `[category]`. |
| `path` | string or array | Directories prepended to `PATH`. |
| `include` | string or array | Directories appended to `INCLUDE`. |
| `lib` | string or array | Directories appended to `LIB`. |
| `mkdir` | string or array | Directories created at install time. |
| `env` | string or array | Environment variables in `KEY=VALUE` form. |
| `dependencies` | string or array | Other `venv` package names that must be loaded first, for example `["zulu"]`. They are not installed automatically; this only controls load order. |

Runtime placeholders:

- `${BAULK_PKGROOT}` / `${BAULK_PACKAGE_FOLDER}`: package install directory, such as `.../packages/<pkg>`.
- `${BAULK_VFS}` / `${BAULK_PACKAGE_VFS}`: package-isolated persistent virtual directory, such as `.../vfs/<pkg>`; suitable for runtime caches and user configuration.
- `${BAULK_ROOT}`: Baulk root directory.
- `${BAULK_APPDATA}`: available only in the simulated environment used while applying `venv.mkdir` at install time; do not rely on it in other venv fields.
- `%VAR%` forms are also supported, but new manifests should use `${VAR}` consistently.

Recommended pattern:

```json
"venv": {
    "category": "golang",
    "mkdir": ["${BAULK_VFS}\\Temp"],
    "path": ["${BAULK_PKGROOT}\\bin", "${BAULK_VFS}\\go\\bin"],
    "env": [
        "GOPATH=${BAULK_VFS}\\go",
        "GOCACHE=${BAULK_VFS}\\Temp\\go-build"
    ]
}
```

A `venv` containing only `mkdir` and no other fields may be omitted from local lock metadata because of `PackageEnv::empty()`; combine `mkdir` with `path`/`env` or other fields. Dependency packages must be installed separately by the user.

## force_delete

`force_delete` takes effect only when the uninstall command includes `--force-delete` (`baulk remove --force-delete <pkg>`), which recursively deletes the listed directories. Use it to clean up data written outside the package directory and VFS at install or runtime, for example `${BAULK_VFS}\.cargo`.

> Important (verified): in current master `6.1.0`, parsing the global `--force-delete` crashes: `case 1002` in `baulk.cc` lacks `break`, falls through to `case 1003`, and calls `SetGhProxy` with a null pointer; running `baulk --force-delete version` exits with `0xC0000005`. Unpatched builds cannot trigger the `force_delete` cleanup path. Keep the manifest field per the schema, but confirm a fixed baulk build (or patch the source by adding `break`) before relying on cleanup.

- Use an array whose elements contain environment placeholders; do not use bare absolute paths (`C:\...`) or `..`.
- Target specific package-owned subdirectories only; avoid broad roots such as `${BAULK_ROOT}` or `${USERPROFILE}`.
- Paths are expanded against the environment at uninstall time; a wrong variable can delete unrelated directories, so review changes carefully.
- Do not add it casually when data or shortcuts should be retained; add it only when the user explicitly needs cleanup.

## Validation rules

Run:

```bash
python scripts/baulk_manifest.py validate <manifest.json>
python scripts/baulk_manifest.py validate <manifest.json> --archive <archive>
python scripts/baulk_manifest.py validate <bucket-directory>
```

The validator implements master's schema checks plus production quality rules for this skill:

- Rejects unknown top-level and architecture fields, especially `url64`, `uhash`, `url.hash`, and `links`/`launchers` inside architecture blocks.
- Requires `architecture` to contain at least one supported architecture block, each with an `http(s)` URL and a valid full-length `hash`.
- Requires `links`, `launchers`, and `venv` paths to be safe relative paths or paths with environment placeholders; `force_delete` may not target shared roots.
- With `--archive`, also checks file magic against `extension` (explicit `exe` requires a PE executable; a PE with an embedded archive gets only a warning because `exe` does not extract it), whether the actual archive matches any architecture hash, whether `links`/`launchers` paths exist in the flattened payload (explicit `exe` checks the downloaded file name; `auto` on a single PE checks the fallback `<manifest-file-stem>.exe`), and whether `${BAULK_PKGROOT}` `venv` paths exist (warning if missing).
- For multi-architecture manifests, download each architecture archive and run `--archive` for each one.

## Scoop bucket compatibility (supplement)

Baulk also supports a limited manifest subset for buckets configured with `variant: 1` (`scoop`), but it differs from native manifests:

- `extension` is always treated as `auto`;
- `bin` is read as top-level `launchers`;
- architecture reads `64bit`/`32bit` (ARM64 baulk reads `arm64` first, then `32bit`); when no architecture block matches, it falls back to top-level `url`/`hash`;
- advanced fields such as `venv`, `links`, `force_delete`, and `suggest` are not parsed.

When migrating a Scoop manifest to a native bucket for this skill: move platform URLs and hashes into `architecture.<arch>`, convert `bin` into top-level `launchers` (or `links` after checking dependencies), add the correct `extension`, and add `venv`, `force_delete`, etc. as needed.

## Source reference

Key implementation files:

- `tools/baulk/metadata.cc`: native field parsing, architecture selection, Scoop compatibility parsing.
- `tools/baulk/baulk.hpp`: `Package`, `PackageEnv`, `LinkMeta`.
- `lib/misc/hash.cc`: hash prefixes and digest comparison.
- `tools/baulk/extractor.hpp`, `tools/baulk/extractor.cc`: extension handling, format detection, 7z lookup, flattening.
- `tools/baulk/pkg.cc`: download hash verification, extraction/install, `force_delete`, `venv.mkdir`.
- `tools/baulk/launcher.cc`: `links` symlinks, compiled/proxy `launchers`, `baulk.linkmeta.json`.
- `include/baulk/venv.hpp`: venv loading, dependency order, local config overrides.
- `tools/baulk/baulk.cc`, `tools/baulk/commands.*.cc`: all CLI commands and options.
