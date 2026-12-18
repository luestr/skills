---
name: create-baulk-manifest
description: Create, repair, review, and validate native bucket manifests (file name package-name.json) for the Windows package manager Baulk (master branch), and invoke every Baulk command capability. Use when the user mentions Baulk manifests, bucket/package-name.json, adding Baulk metadata for ZIP/MSI/EXE/TAR releases, maintaining links/launchers/venv/force_delete, calculating hashes supported by Baulk, migrating Scoop manifests, or needs any Baulk capability such as install/remove/update/upgrade/search/info/list/freeze/unfreeze/bucket/extract/b3sum/sha256sum/cleancache/brand. Use this skill even if the user never says "skill" or "manifest" whenever the task is to add, repair, or verify package metadata for Baulk or drive the Baulk CLI.
metadata:
  language: en-US
  version: "1.0.0"
---

# Create Baulk manifests (master)

Use the `D:\DevData\baulk` `master` sources as the source of truth (at authoring time: `6.1.0`, commit `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`). Turn release artifacts into native Baulk bucket manifests, repair existing manifests when needed, and invoke every `baulk` CLI capability.

## Choose a path from the request

- **Create a manifest**: start with the main workflow below.
- **Repair or review an existing manifest**: read the manifest and corresponding release artifacts, run `scripts/baulk_manifest.py validate`, and fix field placement, hashes, extensions, payload paths, and `venv`. Do not change the version or description without reason.
- **Only validate or explain the format**: read `references/manifest-schema.md` and run the validator; do not rewrite the manifest unless asked.
- **Run any Baulk command**: invoke the real `baulk` executable on the user's machine (or point to it with `BAULK_BIN`). See `references/baulk-capabilities.md` for every command, option, bucket/profile structure, and companion tool.
- **Verify source assumptions or update the skill**: read `references/source-map.md`.

## Main workflow

### 1. Establish package identity and release facts

1. The package name comes from the file name: the target is `<bucket>/bucket/<package-name>.json`. Package names use lowercase letters with optional `.`, `_`, `+`, and `-` (for example `curl.json`, `kotlin-native.json`). If the user did not specify an output path, ask or use the convention `bucket/<package-name>.json`.
2. Collect from the release notes, release page, or user-supplied metadata:
   - `version`: the release version itself; do not invent a different format;
   - download URLs and local archives for each target architecture (such as 64bit/arm64/32bit);
   - `description`, `homepage`, `license`, `notes`, `suggest`.
3. Never fabricate URLs, hashes, licenses, or homepages. When a field is missing, obtain it from the user's materials or upstream release information. If it truly cannot be determined, say so and leave a warning or item to confirm instead of guessing.

### 2. Compute checksums for every architecture

Every command below uses `scripts/...` relative to this skill directory; invoke the script by its full path when working from another directory. Baulk's bundled `wind` can fetch a release archive into an empty temporary directory and print SHA256/BLAKE3 after saving it:

```bash
cd <empty-temp-dir>                     # master's -W/-O/-R do not take effect; files save to the current directory
wind <https-url>
python scripts/baulk_manifest.py hash <downloaded-file> --algorithm sha256
python scripts/baulk_manifest.py hash <downloaded-file> --algorithm blake3
baulk sha256sum <downloaded-file>
baulk b3sum <downloaded-file>
```

- Write a complete prefixed digest to `architecture.<arch>.hash`, for example `sha256:...` or `BLAKE3:...`. Compute each architecture separately; never reuse one architecture's hash for another.
- In baulk master, an unprefixed digest means SHA256; BLAKE3 requires the `BLAKE3:` prefix.
- Supported algorithms are SHA224, SHA256, SHA384, SHA512, SHA3-224, SHA3-256, SHA3-384, SHA3-512, and BLAKE3; see `references/manifest-schema.md`. Prefer `sha256:` unless upstream only publishes another algorithm or the user asks otherwise. Use only the prefixes listed there; do not write variants such as `SHA-256:` or `SHA-3:`.
- Download archives from trusted HTTPS sources into a temporary directory; never execute downloaded installers. If upstream publishes a checksum, verify it matches before writing the manifest.
- In current master, `wind`'s `-W/--cwd`, `-R/--replace`, `-K/--insecure`, and `-O/--output` are ignored because the registered option characters and dispatch cases differ (`W/R/K/O` versus `w/f/k/o`), even though `--help` lists them. To control the download directory, `cd` into an empty temporary directory first; see `references/baulk-capabilities.md`.

### 3. Inspect the archive payload

```bash
python scripts/baulk_manifest.py inspect <archive>
baulk extract <archive> <tmp-dir>      # when you need to inspect the full tree yourself
```

`inspect` applies baulk's flattening rules, lists final relative paths, suggests an `extension`, reports executable candidates with `kind_hint`, and prints sha256/blake3 hashes. Paths use Windows backslashes and can be copied directly into the manifest.

- If the archive has a single outermost directory whose name is not `bin`, baulk strips that directory. Manifest paths must be relative to the package root **after** stripping.
- List the programs that must be exposed in `local/bin`; do not blindly add every `.exe` in the package.
- Choose between `links` and `launchers`:
  - standalone programs with no private DLL dependencies in the same directory that start correctly through a symlink: `links`, for example `"bin\\cmake.exe"`;
  - programs that depend on bundled DLLs, resources, or are sensitive to symlink startup: `launchers`, for example `"bin\\ztool.exe"`;
  - when unsure, use `launchers`; a real launcher or proxy launcher has the widest compatibility;
  - to rename the exposed command, write `"relative\\path@alias"`, for example `"bin\\tool.exe@mytool"`;
  - configuration files can also be linked when needed, such as `curl`'s `bin\\curl-ca-bundle.crt`.
- If archive inspection fails (for example, an external 7z format when `7z.exe` is unavailable), explain the limitation and use a temporary directory or ask for an extracted payload. Never invent payload paths.

### 4. Choose `extension`

| Actual payload | Recommended value |
|---|---|
| Standard ZIP | `zip` |
| Real MSI | `msi` |
| tar / tar.gz / tar.xz / tar.bz2 / tar.zstd or a single compressed stream | `tar` |
| 7z, rar, cab, NSIS, dmg, wim, etc. (requires `7z.exe`) | `7z` |
| Single portable PE EXE (no embedded archive) | `auto` (recommended: installs as `<package-name>.exe` with an automatic same-name link) or `exe` (keeps the downloaded file name; write that file name in top-level `links`/`launchers`) |
| Self-extracting EXE, uncertain format, or let baulk detect automatically | `auto` (also the default when omitted) |

With `exe`, baulk does not unpack the file and does not rename it to `<package-name>.exe` or create a link automatically; put the downloaded file name reported by `inspect` in `links`/`launchers`. For a single PE, `auto` triggers the compatibility fallback (`<package-name>.exe` plus same-name link); for a self-extracting EXE with an embedded payload, do not use `exe` as if it extracted the payload—use `auto`, `7z`, or the matching archive format.

### 5. Configure `venv`, `suggest`, and `force_delete` only as needed

- **`venv`**: add only when the package needs PATH/INCLUDE/LIB, environment variables, or a dependency environment.
  - Use placeholders in paths: `${BAULK_PKGROOT}\bin` (install directory), `${BAULK_VFS}\data` (package-isolated persistent data), `${BAULK_ROOT}` (root directory).
  - `env` entries use `KEY=VALUE`; `dependencies` only controls virtual-environment load order and does not install dependency packages.
  - `mkdir` creates directories at install time; avoid a `venv` that contains only `mkdir`, and define it together with `path`/`env` or another field.
  - See `references/manifest-schema.md` for complete examples.
- **`suggest`**: optional related package names shown after installation; it is not a hard dependency.
- **`force_delete`**: add only when the user confirms package-specific data should be cleaned; use specific subpaths such as `${BAULK_VFS}\...` or `${BAULK_PKGROOT}\...`; never target `${BAULK_ROOT}`, `${USERPROFILE}`, or bare absolute paths. Omit by default. Note: in current master 6.1.0 the global `--force-delete` option crashes during argument parsing (`case 1002` lacks `break`; observed `0xC0000005`); keep the field per the schema, but do not run the option on unpatched builds—confirm baulk is patched before cleanup.

### 6. Write the manifest

Write pure UTF-8 JSON with 4-space indentation and no comments, following `references/manifest-schema.md`:

- allowed top-level fields are exactly `description`, `version`, `homepage`, `license`, `notes`, `architecture`, `extension`, `links`, `launchers`, `force_delete`, `suggest`, and `venv`;
- every download URL and hash lives under `architecture.<arch>`, never in top-level `url`/`url64`;
- field names, spelling, casing, and nesting must match the schema.

### 7. Validate and deliver

```bash
python scripts/baulk_manifest.py validate <manifest.json> --archive <matching-archive>
python scripts/baulk_manifest.py validate <bucket-directory>
```

- When each architecture has its own archive, run `--archive` for each archive against the same manifest. The validator verifies hashes, extension versus archive magic, flattened `links`/`launchers` paths, and `${BAULK_PKGROOT}` `venv` paths.
- Fix every `ERROR`; review every `WARN` (for example, add missing homepage/license when obtainable, or explain why not).
- Report the output path, per-architecture hashes, extension, the reason for `links` versus `launchers`, validation results, and any item still needing user confirmation.
- If a real install test is needed, obtain user consent first and use a disposable Windows environment or portable copy for `baulk info <pkg>`, `baulk install <pkg>`, `baulk list <pkg>`, and `baulk remove <pkg>`. Do not run `update`, `install`, `remove`, `bucket delete`, or `cleancache` against the user's real bucket or installed environment without permission.

## Invoke every Baulk capability

All capabilities call the real `baulk` executable; see `references/baulk-capabilities.md` for full syntax, fields, and cautions. Common entry points:

| Capability group | Commands/aliases | Purpose |
|---|---|---|
| Version and help | `version`, `help`/`h`, `help <command>`, `--version` | Show version, mode, and usage. |
| Query | `list`/`l`, `search`/`s`, `info` | List installed packages, search package names with globs, show package details. |
| Install management | `install`/`i`, `upgrade`, `u`, `remove`/`r`/`uninstall`, `update` | Install, upgrade, update+upgrade, uninstall, or refresh buckets. |
| Freeze | `freeze`, `unfreeze` | Edit the profile's freeze list to block or resume upgrades. |
| Hashing | `b3sum`, `sha256sum` | BLAKE3 and SHA-256 digests. |
| Extraction | `extract`/`e`, `unzip`, `untar` | Auto-detected, ZIP-only, or TAR-family extraction to a destination. |
| Cache and system | `cleancache`, `brand` | Clean the temp directory; show system/device information. |
| Bucket management | `bucket list/add/delete`, `-N -U -W -M -A -D -R -F` | Manage buckets, weights, GitHub/Git modes, and native/scoop variants in the profile. |
| Global options | `-h -v -V -Q -F -P -A -k -T --https-proxy --github-proxy --force-delete` | Help, version, debug, quiet, force, profile, networking, and uninstall cleanup. |
| Companion tools | `wind`, `baulk-exec`, `baulk-terminal`, `baulk-dock`, `unscrew`, `baulk-update`, `baulk-lnk`/`baulk-winlnk`, `baulk-extension`/`unscrew-extension` | Download with hashes, isolated execution/terminal/dock, GUI extraction, self-update, launcher proxies, and Explorer shell extensions. |

Explain the impact before running state-changing commands, especially `install`, `upgrade`, `remove`, `update`, `bucket add/delete`, `freeze`/`unfreeze`, `cleancache`, and `--force-delete`/`-F`.

## Source facts to remember

- **Native URLs and hashes live only under `architecture`**; top-level `url`, `url64`, `url.hash`, and `url64.hash` are not read by the native parser in current master.
- **The default hash is SHA256**; BLAKE3 requires the explicit `BLAKE3:` prefix. `uhash` is ignored; do not copy it from a few old manifests in the official bucket.
- **Architecture fallback**: x64 uses `64bit → 32bit`; ARM64 uses `arm64 → 64bit → 32bit`. Each architecture needs its own URL and hash.
- **`links`/`launchers` are top-level fields**, not architecture fields. Paths are relative to the package root after archive flattening; duplicate aliases collide and overwrite.
- **`extension` selects extraction behavior, not merely the file suffix**: `zip`/`msi`/`tar` have built-in paths; `7z` requires external `7z.exe` (lookup has a known source defect; see reference); explicit `exe` only moves the file, keeps its downloaded name, and creates no link; `auto` uses the `<package-name>.exe` fallback with an automatic same-name link only when it detects a single PE with no embedded archive, and otherwise detects the format.
- **`force_delete` only runs during `remove --force-delete`**; in current master 6.1.0 that global option crashes during parsing (see `source-map.md`), so unpatched builds cannot trigger cleanup. `venv.dependencies` only affects environment load order and does not install packages.
- **Buckets and frozen packages belong to the profile, not a package manifest**: `bucket`, `freeze`, `locale`, etc. live in `config/baulk.json` and are maintained by `bucket`/`freeze` commands. Do not put `bucket` or `weight` into a package manifest.
- **Scoop variant support is limited compatibility**: only `variant: 1` buckets read `bin` and top-level URL/hash. This skill produces native manifests; convert explicitly when migrating.

## Bundled script quick reference

```bash
python scripts/baulk_manifest.py hash <file> [--algorithm sha256|blake3|sha3-256|...]
python scripts/baulk_manifest.py inspect <archive>
python scripts/baulk_manifest.py validate <manifest.json|bucket-dir> [--archive <archive>]
```

The script requires only the Python standard library. BLAKE3 calls `baulk b3sum` (or `b3sum`); other archive inspection calls `baulk extract` into a temporary directory; set `BAULK_BIN` to point at a specific baulk executable. SHA256 prefers `baulk sha256sum` and falls back to `hashlib` for standard algorithms.

## Reference files

- `references/manifest-schema.md`: field tables, hash algorithms, extension behavior, links/launchers, venv, force_delete, Scoop differences, and validation rules.
- `references/baulk-capabilities.md`: every CLI command, global option, profile/bucket structure, VFS layout, companion tools, and safety boundaries.
- `references/source-map.md`: source evidence from master, differences from older docs, and a maintenance checklist for Baulk updates.
