# Baulk Full Capability Reference (master)

This file covers every callable CLI capability, configuration structure, and companion tool in the `D:\DevData\baulk` master branch (version `6.1.0`, commit `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`). For manifest creation or validation, start with `SKILL.md` and `manifest-schema.md`; to drive any Baulk capability, invoke the real `baulk` executable as documented here.

## Contents

1. Invocation
2. Global options
3. Command summary
4. Command details and examples
5. Virtual filesystem (VFS) layout
6. Companion tools
7. Safety and operational boundaries

## Invocation

```powershell
baulk [global-options] <command> [<args>...]
baulk help [command]
baulk --version
```

`baulk` is invoked from `PATH`; set the `BAULK_BIN` environment variable to point at a specific executable (supported by this skill's script).

## Global options

| Option | Purpose | Notes |
|---|---|---|
| `-h`, `--help` | Show overall help, or use `help <command>` | Exits after display. |
| `-v`, `--version` | Show version, mode, branch, commit, and build time | Initializes context first. |
| `-V`, `--verbose` | Debug output (debug mode) | Turns quiet off if combined with `-Q`. |
| `-Q`, `--quiet` | Suppress progress and informational output | Mostly used by extraction progress. |
| `-F`, `--force` | Force mode | Upgrades frozen packages, clears cache, removes packages with no local metadata, etc. |
| `-P`, `--profile` | Specify a profile path | Default `<root>/config/baulk.json`; changes profile only, not the VFS root layout. |
| `-A`, `--user-agent` | Set the HTTP User-Agent | Used for downloads and bucket requests. |
| `-k`, `--insecure` | Allow insecure TLS connections | Skips certificate checks; use only when explicitly needed. |
| `-T`, `--trace` | Trace execution details | For example, preserves launcher compiler temp directories. |
| `--https-proxy <url>` | Set an HTTPS proxy | Equivalent to the `HTTPS_PROXY` environment variable. |
| `--github-proxy <url>` | Set a GitHub asset proxy | Used when downloading GitHub release assets. |
| `--force-delete` | Run manifest `force_delete` paths during `remove` | Only takes effect in the uninstall flow; deletes recursively. **In current master 6.1.0 this option crashes during argument parsing (missing `break`, `0xC0000005`); do not use it on unpatched builds.** |

Note: `-V` is verbose/debug in baulk, not version display. Show version with `-v` or the `version` command.

## Command summary

| Command | Aliases | Purpose | Modifies local state |
|---|---|---|---|
| `version` | — | Show baulk version information | No (initializes context; may create default profile). |
| `help` | `h` | Show help; `baulk help <command>` shows subcommand usage | No. |
| `list` | `l` | List installed packages; with package names, show only those; mark upgrades and frozen packages | No. |
| `search` | `s` | Search package names in loaded bucket metadata with glob patterns and show descriptions | No. |
| `info` | — | Show description, homepage, license, version, installed version, links/launchers, suggest, notes, and URLs | No (reads buckets and lock files). |
| `install` | `i` | Install packages; upgrade if already installed by version/weights; refresh buckets once and retry if not found | Yes. |
| `remove` | `r`, `uninstall` | Uninstall packages; remove links, local lock metadata, and package directory; `--force-delete` also cleans manifest paths | Yes (destructive). |
| `update` | — | Refresh all bucket metadata and write `buckets.lock.json`, then scan and report upgradable packages | Yes (network + buckets). |
| `upgrade` | — | Upgrade all upgradable packages, respecting frozen/force rules | Yes (network + install). |
| `u` | — | `update` followed by `upgrade` | Yes (network + install). |
| `freeze` | — | Add packages to the profile `freeze` list to block future upgrades | Yes (rewrites profile). |
| `unfreeze` | — | Remove packages from the `freeze` list | Yes (rewrites profile). |
| `b3sum` | — | Compute a file's BLAKE3 digest and print `<hash> <filename>` | No. |
| `sha256sum` | — | Compute a file's SHA-256 digest and print `<hash> <filename>` | No. |
| `cleancache` | — | Clean the download temp directory: delete all directories and files older than 30 days; `-F` deletes all entries | Yes (deletes cache). |
| `bucket` | — | List, add, or delete buckets; updates the profile | Yes (rewrites profile; may delete bucket directory). |
| `untar` | — | Extract `[archive] [destination]` as TAR/compressed stream | No (writes only destination). |
| `unzip` | — | Extract `[archive] [destination]` as ZIP | No (writes only destination). |
| `extract` | `e` | Auto-detect format and extract `[archive] [destination]` | No (writes only destination). |
| `brand` | — | Detect and display Windows/device information | No (initializes COM). |

## Command details and examples

### Query and metadata

```powershell
baulk version
baulk list
baulk list curl
baulk l
baulk search "*jdk*"
baulk search curl
baulk s "rip*"
baulk info curl wget
```

- `search` converts arguments to lowercase glob patterns (supporting `*`, `?`, and shell-style matching) and uses `FnMatch` on package names; descriptions are display-only and are not matched.
- `info` prints to stderr with ANSI colors; scripts must not mistake stderr for failure.
- `list` determines upgradability from version numbers and bucket `weights` (a higher-weight bucket can trigger a replacement upgrade for the same version).

### Install, upgrade, and uninstall

```powershell
baulk install zulu
baulk i curl wget ripgrep
baulk -V install curl          # inspect download and extraction details
baulk -F install zulu          # upgrade zulu even if frozen
baulk upgrade
baulk -F upgrade
baulk u                        # update + upgrade
baulk remove wget
baulk r curl
baulk uninstall wget
baulk remove -F ghost          # try cleanup even without local lock metadata
# Note: master 6.1.0 crashes while parsing --force-delete (0xC0000005); do not run on unpatched builds
# baulk remove --force-delete bazel
```

Installing a package:

1. Look up `<pkg>.json` across loaded buckets; highest version wins, and equal versions compare bucket weights (higher weight wins). If not found, refresh buckets once and retry.
2. Use `architecture` to select the current process architecture's URL/hash. If a newer version is installed, or the same version comes from a higher-weight source, only rebuild links/launchers without downloading again.
3. Frozen packages skip upgrades unless `-F` is set.
4. Before download, check for a same-named cached file in `temp` and verify it against the manifest hash. Downloads retry up to 4 times and verify the hash each time. If no `hash` is supplied, baulk skips verification (manifests created by this skill require hashes).
5. Extract according to `extension` and flatten. If `extension` is `auto` and the archive is actually a single PE with no embedded archive, fall back to a `<package>.exe` compatibility install with an automatic same-name link (explicit `exe` only moves the file and does not apply this fallback).
6. Write `locks/<pkg>.json`, create directories from `venv.mkdir`, and create `links` and `launchers` (recorded in `local/bin/baulk.linkmeta.json`).
7. Print `suggest`, `notes`, and `venv.dependencies` hints after install; dependency packages are not installed automatically.

Uninstalling:

- By default removes `locks/<pkg>.json` and `packages/<pkg>`, and cleans links/launchers owned by that package in `local/bin`.
- Only `--force-delete` evaluates and deletes the manifest's `force_delete` paths. The package-specific VFS (`vfs/<pkg>`) and `venv` data are preserved unless explicitly listed in `force_delete`. **However, in current master 6.1.0 the `--force-delete` option crashes during argument parsing on a null pointer (`case 1002` lacks `break` and falls into `SetGhProxy(nullptr)`; reproduced with `baulk --force-delete version`), so unpatched builds cannot actually trigger cleanup.**
- `-F` allows removing a leftover package directory when no local lock file exists.

### Freeze and force

```powershell
baulk freeze curl
baulk unfreeze curl
```

`freeze`/`unfreeze` edit the profile's `freeze` array directly. Frozen packages are skipped by `install`/`upgrade` checks until unfrozen or forced with `-F`. These commands also write an `updated` timestamp to the profile.

### Hashing

```powershell
baulk sha256sum .\curl.zip
baulk b3sum .\curl.zip
```

Output format is `<hash> <filename>`. In manifests, prefer `sha256:<hash>` or `BLAKE3:<hash>`. Compute other algorithms with `scripts/baulk_manifest.py hash --algorithm ...`; prefixes are listed in `manifest-schema.md`.

### Extraction commands

```powershell
baulk extract .\curl.zip
baulk e .\curl.zip .\out-curl
baulk unzip .\curl.zip .\out-curl
baulk untar .\tool.tar.zst .\out-tool
```

- If the destination is omitted, baulk creates a sibling folder from the archive name without its extension, appending `-(1)`, `-(2)`, etc. if it already exists.
- Extraction also flattens a single top-level directory (see `manifest-schema.md`).
- `unzip` accepts only ZIP; `untar` uses the TAR/compressed-stream extractor; `extract` auto-detects ZIP, TAR families, gz/xz/bz2/zstd, MSI, self-extracting PE embedded archives, and formats delegated to `7z.exe`.
- `extract`/`unzip`/`untar` do not execute installers; they only unpack into the destination. Use a temporary directory to inspect manifest payloads safely.
- When `7z`/`auto` needs external `7z.exe`, the intended `lookup_sevenzip()` order is registry (7-Zip / 7-Zip-Zstandard) → `local/bin/7z.exe` → `PATH`, but the existence check is written as `if (...; !PathExists(s7z)) return s7z;`: when the registry misses and `local/bin/7z.exe` does not exist, it returns that nonexistent path directly; when it does exist, it proceeds to search `PATH`. If 7z extraction fails, check this defect first or install/configure 7z system-wide.

### Cache cleanup

```powershell
baulk cleancache
baulk cleancache -F
```

`cleancache` walks `temp`: directories are deleted recursively, and files are deleted only when their creation time is older than 30 days. With `-F`, every entry under `temp` is deleted. Never point `temp` at a directory containing user data.

### Bucket management

```powershell
baulk bucket
baulk bucket list
baulk bucket list baulk
baulk bucket add baulk https://github.com/baulk/bucket
baulk bucket add baulk-mirror https://gitee.com/baulk/bucket.git -MGit -W102
baulk bucket add scoop https://github.com/ScoopInstaller/Main.git -MGit -Ascoop
baulk bucket add baulk https://gitee.com/baulk/bucket.git -MGit -R
baulk bucket delete baulk-mirror
baulk bucket delete baulk-mirror -F
```

`baulk bucket` options:

| Option | Meaning |
|---|---|
| `-N`, `--name` | Bucket name (derived from the URL when omitted; for GitHub repositories this is usually the second-to-last segment). |
| `-U`, `--url` | Repository or archive source URL. |
| `-W`, `--weights` | Weight, default 99; official baulk bucket is 100. |
| `-M`, `--mode` | `github`/`github-zip` (0, Atom + archive zip) or `git` (1, git ls-remote/clone/pull); URLs starting with `git@` or `ssh://` automatically select git. |
| `-A`, `--variant` | `native` (0) or `scoop` (1). |
| `-D`, `--description` | Bucket description. |
| `-R`, `--replace` | Replace an existing same-named bucket with `add`. |
| `-F`, `--force` | With `delete`, also remove the local bucket directory and its record in `buckets.lock.json`. |

`bucket add` also accepts positional arguments in the compatibility order `[name] [url] [weights] [description]`; prefer the explicit options in scripts. Deleting a bucket only edits the profile and (with `-F`) local bucket data; it does not uninstall packages.

### Profile, bucket metadata, and update behavior

The default profile is `<root>/config/baulk.json`:

```json
{
    "bucket": [
        {
            "description": "Baulk official bucket",
            "name": "baulk",
            "url": "https://github.com/baulk/bucket",
            "weights": 100,
            "mode": 0,
            "variant": 0
        }
    ],
    "freeze": [],
    "locale": "zh-CN",
    "channel": "insider"
}
```

- `mode`: 0 = GitHub mode, reads the latest commit from `<url>/commits.atom`, downloads `<url>/archive/<id>.zip`, and extracts to `buckets/<name>`; 1 = Git mode, uses `git ls-remote <url> HEAD` and `git clone --depth=1` or `git pull --force`. Git mode requires `git` on the system.
- `variant`: 0 = native Baulk manifests, 1 = limited Scoop compatibility manifests.
- Bucket weights only matter when versions tie; switching an installed package's same version to a higher-weight bucket is also treated as upgradable.
- `locale` is used by `BestUrl` for `#locale` mirror suffixes and network timing selection. `channel` is currently stored in the source but does not branch any command behavior.
- After a successful update, `update` writes each bucket's latest id to `buckets.lock.json`. Writing back the profile from `freeze`/`unfreeze` and `bucket` also adds an `updated` timestamp.

### System information

```powershell
baulk brand
```

Uses Windows/COM device detection to display machine and OS information; no network and no package state changes.

## Virtual filesystem (VFS) layout

The operating mode is selected by `baulk.env` or the package identity:

- **Portable**: the portable directory (root containing `baulk.exe`, when no `baulk.env` exists).
- **User**: `%LOCALAPPDATA%\baulk` (`baulk.env` `mode` is `User`).
- **System**: `%SystemDrive%\baulk` (`mode` is `System`).
- **Packaged**: local state directory for the Windows Store/Appx package identity.
- **Legacy**: old directory layout (legacy compatibility): `packages`→`bin\pkgs`, `temp`→`bin\pkgs\.pkgtmp`, `locks`→`bin\locks`, `links`→`bin\links`, `etc`→`bin\etc`, `appdata`→`bin\appdata`, `vfs`→`bin\vfs`, while `buckets` remains `<root>\buckets`.

New layout (Portable/User/System/Packaged):

```text
<root>/
├── appdata/
├── baulk.env
├── buckets/
├── config/
├── etc/                # local venv override configs such as <pkg>.local.json
├── local/bin/          # links, launchers, baulk.linkmeta.json
├── locks/              # installed package metadata: <pkg>.json
├── packages/<pkg>/     # unpacked package install directory
├── temp/               # download cache and temp files
└── vfs/<pkg>/          # package-isolated persistent data
```

Runtime variables used by manifests and venvs:

| Variable | Meaning |
|---|---|
| `BAULK_ROOT` | Baulk root directory. |
| `BAULK_APPDATA` | New-layout `appdata`; mainly available in the `venv.mkdir` install stage. |
| `BAULK_PKGROOT` / `BAULK_PACKAGE_FOLDER` | `packages/<pkg>`. |
| `BAULK_VFS` / `BAULK_PACKAGE_VFS` | `vfs/<pkg>`. |

## Companion tools

| Tool | Purpose | Common usage |
|---|---|---|
| `wind` | Streamlined file downloader; supports multiple URLs, caching, and proxies; prints SHA256/BLAKE3 after download, useful for fetching release assets before creating manifests. Current master ignores `-W/-R/-K/-O` due to option-case mismatch, so switch to the target directory first (or pass multiple URLs) | `wind https://example.invalid/curl.zip`, `wind --no-cache https://example.invalid/a.zip https://example.invalid/b.zip` |
| `baulk-exec` | Initialize the isolated environment and start any command; supports architecture selection, venvs, Visual Studio environment, `KEY=VALUE` environment injection, resource timing, and built-in aliases `winsh`/`pwsh`/`pwsh-preview` | `baulk-exec -E zulu -E go -W C:\work pwsh`, `baulk-exec TUNNEL_DEBUG=1 pwsh`, `baulk-exec --time cmake --version`, `baulk-exec --vs-instance <instanceId> pwsh` |
| `baulk-terminal` | Start Windows Terminal/terminal with the baulk environment preloaded | `baulk-terminal -E zulu -S pwsh`, `baulk-terminal -S cmd -W C:\work` |
| `baulk-dock` | Graphical launcher for isolated environments (single venv only) | Run `baulk-dock.exe` directly. |
| `unscrew` | Graphical archive extractor with Windows 11 context-menu integration, destination, and flat mode | `unscrew -d C:\out -z archive.tar.zst` |
| `baulk-update` | Update baulk itself; supports force and a specific version | `baulk-update`, `baulk-update -F`, `baulk-update -S6.0.0` |
| `baulk-lnk` / `baulk-winlnk` | Launcher proxies (console/GUI) used by `launchers` fallback mode to resolve `baulk.linkmeta.json`; `docs/help.md` also calls the GUI binary `baulk-wlnk`. Internal commands; do not call them as normal CLI tools. | Created automatically by baulk. |
| `baulk-extension` / `unscrew-extension` | Windows Explorer `IExplorerCommand` shell extensions (registered by the installer or register scripts; not directly callable CLI commands). `baulk-extension` adds "Open Baulk Termianl Here" (source spelling) and launches `baulk-terminal.exe --vs -W <folder>`; `unscrew-extension` adds "Extract Here" and launches `unscrew.exe --flat <selected files>`. | Enable/disable via installer or register scripts; do not call as standalone commands. |

`wind` options (`tools/wind/wind.cc`):

- Effective in current master: `-h|--help`, `-v|--version`, `-V|--verbose`, `-A|--user-agent <name>`, `--https-proxy <url>`, `--no-cache`.
- Registered but ignored in current master: `-W|--cwd <dir>`, `-R|--replace`, `-K|--insecure`, `-O|--output <path>`. `ParseArgv` registers `W/R/K/O` while the dispatch cases use lowercase `w/f/k/o`, so files save to the current directory and an existing file gets a `-(1)`, `-(2)`, etc. suffix instead of being replaced. Change directory before running `wind` and do not rely on these flags.
- Positional arguments are one or more download URLs; each successful file prints `SHA256:` and `BLAKE3:` digests that can be used directly for manifest hash checks. Since `-O` has no effect, the saved name comes from the URL/Content-Disposition.

`baulk-exec` options (`tools/baulk-exec/baulk-exec.cc`, also in `docs/help.md`):

- `-h|--help`, `-v|--version`, `-V|--verbose`
- `-C|--cleanup` use a clean environment baseline
- `-W|--cwd <dir>` set the working directory
- `-A|--arch <arch>` select architecture: `x64`, `arm64`, `x86`, or `arm`
- `-E|--venv <pkg>` load a package venv (repeatable)
- `--vs` / `--vs-preview` load the Visual Studio environment
- `--vs-instance <instanceId>` load the environment for a specific Visual Studio instance
- `--vc-preview` use the Visual C++ Preview toolset
- `--time` summarize child process resource usage
- `--clang` is deprecated; registered in source with no handler
- `KEY=VALUE` arguments before the command set environment variables; built-in aliases are `winsh`, `pwsh`, and `pwsh-preview`

`baulk-terminal` options:

- `-h`, `-v`, `-V`, `-C`
- `-S|--shell pwsh|bash|cmd|wsl`
- `-W|--cwd <dir>`
- `-A|--arch <arch>`
- `-E|--venv <pkg>` (may be repeated)
- `--vs` / `--vs-preview`

`unscrew` options:

- `-h`, `-v`, `-V`
- `-d|--destination <dir>` extraction destination (ignored when extracting multiple archives)
- `-z|--flat` flat output

`baulk-update` options:

- `-h`, `-v`, `-V`, `-F|--force`, `-A|--user-agent`, `-k|--insecure`
- `-S|--specified <version>` download and install a specified version (forces update)
- `--https-proxy`, `--github-proxy`

## Safety and operational boundaries

- Read-only/low risk: `version`, `help`, `list`, `search`, `info`, `b3sum`, `sha256sum`, `brand`, `extract`/`unzip`/`untar` (write only the explicit destination), `wind` (network and downloads into the current directory; does not modify Baulk state; `-W/-O/-R/-K` are ignored in master).
- Configuration/file changes without downloads: `freeze`, `unfreeze`, `bucket` (edits profile; `delete -F` deletes a directory), `cleancache` (deletes `temp`).
- Network and install-state changes: `update`, `install`, `upgrade`, `u`, `remove`.
- These commands really modify the user environment. Confirm targets, back up, or use a disposable test environment; never treat `--force-delete` or `-F` as default; on current master 6.1.0 `--force-delete` crashes outright, so do not run it on unpatched builds. `-P` only switches the profile and does not isolate `packages/`, `buckets/`, etc.
- Network options only affect baulk's HTTP requests. For proxy/TLS issues, verify system proxy and `HTTPS_PROXY` first before using `--https-proxy`; `-k` reduces security.
