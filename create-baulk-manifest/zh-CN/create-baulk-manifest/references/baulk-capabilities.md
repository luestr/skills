# Baulk 全能力命令参考（master）

本文件覆盖 `D:\DevData\baulk` master（版本 `6.1.0`，提交 `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`）中可调用的全部 CLI 能力、配置结构和配套工具。需要创建或校验清单时先看 `SKILL.md` 和 `manifest-schema.md`；需要驱动 baulk 的任一能力时按本文件调用真正的 `baulk` 可执行文件。

## 目录

1. 调用方式
2. 全局选项
3. 命令总表
4. 命令细节与示例
5. 虚拟文件系统（VFS）布局
6. 配套工具
7. 安全与操作边界

## 调用方式

```powershell
baulk [全局选项] <命令> [<参数>...]
baulk help [命令]
baulk --version
```

`baulk` 需要从 PATH 调用；也可用环境变量 `BAULK_BIN` 指定可执行文件路径（本技能脚本支持该变量）。

## 全局选项

| 选项 | 作用 | 备注 |
|---|---|---|
| `-h`, `--help` | 显示总帮助或配合 `help <命令>` | 退出程序。 |
| `-v`, `--version` | 显示版本、模式、分支、提交、构建时间 | 会先初始化上下文。 |
| `-V`, `--verbose` | 调试输出（debug 模式） | 与 `-Q` 同用时会关闭 quiet。 |
| `-Q`, `--quiet` | 关闭进度/提示输出 | 主要用于解压等进度显示。 |
| `-F`, `--force` | 强制模式 | 升级冻结包、清理缓存、删除无本地元数据的包等。 |
| `-P`, `--profile` | 指定 profile 路径 | 默认 `<root>/config/baulk.json`；只改变 profile，不改变 VFS 根布局。 |
| `-A`, `--user-agent` | 设置 HTTP User-Agent | 下载和 bucket 请求使用。 |
| `-k`, `--insecure` | 允许不安全的 TLS 连接 | 跳过证书校验，仅在明确需要时用。 |
| `-T`, `--trace` | 跟踪执行细节 | 例如保留启动器编译临时目录。 |
| `--https-proxy <url>` | 设置 HTTPS 代理 | 等价于 `HTTPS_PROXY` 环境变量。 |
| `--github-proxy <url>` | 设置 GitHub 资源代理 | 下载 GitHub release 资源时使用。 |
| `--force-delete` | `remove` 时执行清单的 `force_delete` 路径 | 只在卸载流程生效，会递归删除。**当前 master 6.1.0 该选项解析时崩溃（缺少 `break`，0xC0000005），未修复版本不要使用。** |

注意：`-V` 在 baulk 中是 verbose/debug，不是显示版本；显示版本用 `-v` 或 `version` 命令。

## 命令总表

| 命令 | 别名 | 作用 | 是否会修改本地状态 |
|---|---|---|---|
| `version` | — | 显示 baulk 版本信息 | 否（初始化上下文，可能创建默认 profile）。 |
| `help` | `h` | 显示帮助；`baulk help <命令>` 查看子命令用法 | 否。 |
| `list` | `l` | 列出已安装包；带包名时只看指定包；显示可升级项和冻结标记 | 否。 |
| `search` | `s` | 在已加载 bucket 元数据中按通配符搜索包名并显示描述 | 否。 |
| `info` | — | 显示一个或多个包的描述、主页、许可、版本、已安装版本、links/launchers、suggest、notes、URLs | 否（读取 bucket 和锁文件）。 |
| `install` | `i` | 安装指定包；已安装则按版本/权重升级；先查 bucket，找不到时自动 `update` 后重试一次 | 是。 |
| `remove` | `r`, `uninstall` | 卸载指定包；删除链接、本地锁元数据和包目录；配合 `--force-delete` 清理清单声明路径 | 是（破坏性）。 |
| `update` | — | 更新所有 bucket 元数据并写入 `buckets.lock.json`，随后扫描提示可升级包 | 是（网络 + buckets）。 |
| `upgrade` | — | 升级所有可升级包，遵循冻结/强制规则 | 是（网络 + 安装）。 |
| `u` | — | 先 `update` 再 `upgrade` | 是（网络 + 安装）。 |
| `freeze` | — | 把包加入 profile 的 `freeze` 列表，阻止后续升级 | 是（改写 profile）。 |
| `unfreeze` | — | 从 `freeze` 列表移除指定包 | 是（改写 profile）。 |
| `b3sum` | — | 计算文件的 BLAKE3 摘要并输出 `<hash> <文件名>` | 否。 |
| `sha256sum` | — | 计算文件的 SHA-256 摘要并输出 `<hash> <文件名>` | 否。 |
| `cleancache` | — | 清理下载临时目录：删除所有目录，以及创建超过 30 天的文件；`-F` 删除全部条目 | 是（删除缓存）。 |
| `bucket` | — | 列出、添加、删除 bucket；配置写入 profile | 是（改写 profile / 可能删除 bucket 目录）。 |
| `untar` | — | 按 TAR/压缩流方式解压 `[归档] [目标目录]` | 否（只写目标目录）。 |
| `unzip` | — | 按 ZIP 方式解压 `[归档] [目标目录]` | 否（只写目标目录）。 |
| `extract` | `e` | 自动检测格式并提取 `[归档] [目标目录]` | 否（只写目标目录）。 |
| `brand` | — | 检测并展示 Windows/设备信息 | 否（初始化 COM）。 |

## 命令细节与示例

### 查询与元数据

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

- `search` 把参数转成小写通配符模式（支持 `*`、`?` 等 shell 风格匹配），对包名做 `FnMatch`；描述只用于展示，不参与匹配。
- `info` 输出到 stderr，带 ANSI 颜色；脚本处理时不要把 stderr 误当失败。
- `list` 的可升级判断会综合版本号和 bucket `weights`（同版本下权重更高的 bucket 可触发替换升级）。

### 安装、升级与卸载

```powershell
baulk install zulu
baulk i curl wget ripgrep
baulk -V install curl          # 查看下载、解压细节
baulk -F install zulu          # 即使 zulu 被冻结也按最新元数据升级
baulk upgrade
baulk -F upgrade
baulk u                        # update + upgrade
baulk remove wget
baulk r curl
baulk uninstall wget
baulk remove -F ghost          # 没有本地锁元数据时也尝试清理目录
# 注意：master 6.1.0 的 --force-delete 解析会崩溃（0xC0000005），未修复版本不要运行
# baulk remove --force-delete bazel
```

安装一个包的流程：

1. 从所有已加载 bucket 查 `<pkg>.json`；版本最高者胜出，版本相同比较 bucket 权重（高权重胜出）。找不到时最多自动刷新一次 bucket 后重试。
2. 读取 `architecture` 选出当前进程架构的 URL/哈希；如果已安装较新版本或同版本且来源权重更高，只重建链接/启动器，不重新下载。
3. 冻结包在非 `-F` 模式跳过升级。
4. 下载前检查 `temp` 里同名缓存文件并用清单哈希校验；下载最多重试 4 次，每次校验哈希。未提供 `hash` 时 baulk 会跳过校验（本技能生成的清单强制要求哈希）。
5. 按 `extension` 解包并扁平化；若 `extension` 为 `auto` 且归档实际是单个无内嵌归档的 PE，会回退为 `<包名>.exe` 并自动建同名链接（显式 `exe` 只移动文件，不会这样回退）。
6. 写入 `locks/<pkg>.json`，按 `venv.mkdir` 创建目录，创建 `links` 和 `launchers`（记录到 `local/bin/baulk.linkmeta.json`）。
7. 安装后打印 `suggest` 建议、`notes` 提示和 `venv.dependencies` 提示；不会自动安装依赖包。

卸载：

- 默认删除 `locks/<pkg>.json` 和 `packages/<pkg>`，并清理 `local/bin` 中归属该包的链接/启动器。
- 只有传入 `--force-delete` 才执行清单中的 `force_delete` 列表；包专属 VFS（`vfs/<pkg>`）和 `venv` 数据默认保留，除非显式列入 `force_delete`。**但当前 master 6.1.0 的 `--force-delete` 在参数解析阶段因空指针崩溃（`case 1002` 缺少 `break`，落入 `SetGhProxy(nullptr)`，已用 `baulk --force-delete version` 复现），未修复版本实际无法触发清理。**
- `-F` 允许删除没有本地锁文件的残留包目录。

### 冻结与强制

```powershell
baulk freeze curl
baulk unfreeze curl
```

`freeze`/`unfreeze` 直接修改 profile 的 `freeze` 数组；升级时被冻结包仍会因 `install`/`upgrade` 检查而被跳过，直到解冻或使用 `-F`。命令会向 profile 写入 `updated` 时间戳。

### 哈希

```powershell
baulk sha256sum .\curl.zip
baulk b3sum .\curl.zip
```

输出格式为 `<hash> <filename>`。清单里推荐写成 `sha256:<hash>` 或 `BLAKE3:<hash>`；其他算法用 `scripts/baulk_manifest.py hash --algorithm ...` 计算，前缀见 `manifest-schema.md`。

### 解压命令

```powershell
baulk extract .\curl.zip
baulk e .\curl.zip .\out-curl
baulk unzip .\curl.zip .\out-curl
baulk untar .\tool.tar.zst .\out-tool
```

- 省略目标目录时，在归档同目录生成去掉扩展名的文件夹；重名时追加 `-(1)`、`-(2)` 等。
- 解压后同样执行单根目录扁平化（规则见 `manifest-schema.md`）。
- `unzip` 只接受 ZIP；`untar` 走 TAR/压缩流解压器；`extract` 自动检测格式，包括 ZIP、TAR 系列、gz/xz/bz2/zstd、MSI、自解压 PE 内嵌归档，以及交给 `7z.exe` 的格式。
- `extract`/`unzip`/`untar` 不会执行安装程序，只把内容解到目标目录；可以用临时目录安全查看清单载荷结构。
- `7z`/`auto` 需要外部 `7z.exe` 时，源码 `lookup_sevenzip()` 的意图顺序是注册表（7-Zip / 7-Zip-Zstandard）→ `local/bin/7z.exe` → `PATH`，但存在性判断写成 `if (...; !PathExists(s7z)) return s7z;`：注册表未命中且 `local/bin/7z.exe` 不存在时会直接返回这个不存在的路径，存在时反而继续查 `PATH`。遇到 7z 解压失败时优先检查该缺陷，或安装/配置好系统 7z。

### 缓存清理

```powershell
baulk cleancache
baulk cleancache -F
```

`cleancache` 遍历 `temp`：目录直接递归删除；文件按创建时间超过 30 天才删除。加 `-F` 会删掉 `temp` 下所有条目。不要把 `temp` 指向包含用户数据的目录。

### Bucket 管理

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

`baulk bucket` 的选项：

| 选项 | 含义 |
|---|---|
| `-N`, `--name` | bucket 名称（省略时从 URL 推导；GitHub 仓库通常取倒数第二段）。 |
| `-U`, `--url` | 仓库或归档源 URL。 |
| `-W`, `--weights` | 权重，默认 99；官方 baulk 为 100。 |
| `-M`, `--mode` | `github`/`github-zip`（0，使用 Atom + zip 归档）或 `git`（1，使用 git ls-remote/clone/pull）；URL 以 `git@` 或 `ssh://` 开头会自动设为 git。 |
| `-A`, `--variant` | `native`（0）或 `scoop`（1）。 |
| `-D`, `--description` | bucket 描述。 |
| `-R`, `--replace` | `add` 时替换同名 bucket。 |
| `-F`, `--force` | `delete` 时同时移除 bucket 本地目录和锁记录（`buckets.lock.json` 中对应项）。 |

`bucket add` 的兼容位置参数顺序为：`[名称] [URL] [权重] [描述]`。选项形式更清晰，脚本中优先用选项。删除 bucket 只改 profile 和（带 `-F` 时）本地 bucket 数据，不会卸载已安装包。

### Profile、bucket 元数据与更新机制

默认 profile 为 `<root>/config/baulk.json`，结构：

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

- `mode`：0 = GitHub 模式，通过 `<url>/commits.atom` 读取最新提交，再下载 `<url>/archive/<id>.zip` 解压到 `buckets/<name>`；1 = Git 模式，用 `git ls-remote <url> HEAD` 取提交，并用 `git clone --depth=1` 或 `git pull --force` 更新。Git 模式需要系统有 `git`。
- `variant`：0 = 原生 Baulk 清单，1 = Scoop 有限兼容清单。
- bucket 权重只在版本相同时影响选择；已安装包同版本切换到更高权重 bucket 也会被视为可升级。
- `locale` 用于 `BestUrl` 的 `#locale` 镜像后缀和网络测速选择；`channel` 当前源码只保留字段，未参与命令分支。
- `update` 成功下载后把各 bucket 最新 id 写入 `buckets.lock.json`；`freeze`/`unfreeze` 和 `bucket` 写回 profile 时会额外写入 `updated` 时间戳。

### 系统信息

```powershell
baulk brand
```

调用 Windows/COM 设备检测并输出机器与系统信息；不需要网络，不修改包状态。

## 虚拟文件系统（VFS）布局

运行模式由 `baulk.env` 或打包标识决定：

- **Portable**：便携目录（`baulk.exe` 所在根目录，无 `baulk.env` 时）。
- **User**：`%LOCALAPPDATA%\baulk`（`baulk.env` 的 `mode` 为 `User`）。
- **System**：`%SystemDrive%\baulk`（`mode` 为 `System`）。
- **Packaged**：Windows Store/Appx 包身份对应的本地状态目录。
- **Legacy**：旧版目录布局（旧安装兼容）：`packages`→`bin\pkgs`、`temp`→`bin\pkgs\.pkgtmp`、`locks`→`bin\locks`、`links`→`bin\links`、`etc`→`bin\etc`、`appdata`→`bin\appdata`、`vfs`→`bin\vfs`，`buckets` 仍在 `<root>\buckets`。

新版（Portable/User/System/Packaged）目录：

```text
<root>/
├── appdata/
├── baulk.env
├── buckets/
├── config/
├── etc/                # venv 本地覆盖配置 <pkg>.local.json 等
├── local/bin/          # links、launchers、baulk.linkmeta.json
├── locks/              # <pkg>.json 本地安装元数据
├── packages/<pkg>/     # 解包后的实际安装目录
├── temp/               # 下载缓存与临时文件
└── vfs/<pkg>/          # 包隔离持久数据目录
```

清单脚本和 venv 使用的运行时变量：

| 变量 | 含义 |
|---|---|
| `BAULK_ROOT` | Baulk 根目录。 |
| `BAULK_APPDATA` | 新版 `appdata` 目录；主要在 `venv.mkdir` 阶段可用。 |
| `BAULK_PKGROOT` / `BAULK_PACKAGE_FOLDER` | `packages/<pkg>`。 |
| `BAULK_VFS` / `BAULK_PACKAGE_VFS` | `vfs/<pkg>`。 |

## 配套工具

| 工具 | 用途 | 常用用法 |
|---|---|---|
| `wind` | 精简文件下载器；支持多 URL、缓存和代理，下载后输出 SHA256/BLAKE3，适合在创建清单前拉取发布包。当前 master 的 `-W/-R/-K/-O` 因源码大小写不匹配而不生效，先切到目标目录再用（或传多个 URL） | `wind https://example.invalid/curl.zip`、`wind --no-cache https://example.invalid/a.zip https://example.invalid/b.zip` |
| `baulk-exec` | 初始化隔离环境后启动任意命令，支持切换架构、加载 venv/Visual Studio 环境、注入 `KEY=VALUE` 环境变量、资源统计，并有内置别名 `winsh`/`pwsh`/`pwsh-preview` | `baulk-exec -E zulu -E go -W C:\work pwsh`、`baulk-exec TUNNEL_DEBUG=1 pwsh`、`baulk-exec --time cmake --version`、`baulk-exec --vs-instance <instanceId> pwsh` |
| `baulk-terminal` | 启动 Windows Terminal/终端并预加载 baulk 环境 | `baulk-terminal -E zulu -S pwsh`、`baulk-terminal -S cmd -W C:\work` |
| `baulk-dock` | 图形化选择并启动隔离环境（仅支持单个 venv） | 直接运行 `baulk-dock.exe` |
| `unscrew` | 图形化归档解压器，支持 Windows 11 右键集成、目标目录和扁平模式 | `unscrew -d C:\out -z archive.tar.zst` |
| `baulk-update` | 更新 baulk 自身，可强制或指定版本 | `baulk-update`、`baulk-update -F`、`baulk-update -S6.0.0` |
| `baulk-lnk` / `baulk-winlnk` | 启动器代理（控制台/Windows GUI），供 `launchers` 回退模式解析 `baulk.linkmeta.json` 使用；`docs/help.md` 里 GUI 版也写作 `baulk-wlnk`。内部命令，不要当普通 CLI 手动调用 | 由 baulk 自动创建。 |
| `baulk-extension` / `unscrew-extension` | Windows 资源管理器 `IExplorerCommand` 外壳扩展（由安装器或注册脚本注册，不是可直接调用的 CLI）。`baulk-extension` 添加“Open Baulk Termianl Here”（源码拼写），启动 `baulk-terminal.exe --vs -W <目录>`；`unscrew-extension` 添加“Extract Here”，启动 `unscrew.exe --flat <选中文件>`。 | 通过安装器/注册脚本启用或禁用，不要当作独立命令调用。 |

`wind` 选项（`tools/wind/wind.cc`）：

- 真正生效：`-h|--help`、`-v|--version`、`-V|--verbose`、`-A|--user-agent <name>`、`--https-proxy <url>`、`--no-cache`。
- 被注册但当前 master 不生效：`-W|--cwd <dir>`、`-R|--replace`、`-K|--insecure`、`-O|--output <path>`。它们在 `ParseArgv` 中注册为 `W/R/K/O`，但处理分支写的是小写 `w/f/k/o`；因此文件实际保存到当前目录，同名文件已存在时会按 `-(1)`、`-(2)` 规则改名，而不是覆盖。用 `wind` 前先切换目录，不要依赖这些开关。
- 单个或多个位置参数是下载 URL；每个成功文件打印 `SHA256:` 与 `BLAKE3:` 摘要，可直接用于清单哈希核对；当 `-O` 无法生效时，保存名来自 URL/Content-Disposition。

`baulk-exec` 选项（`tools/baulk-exec/baulk-exec.cc`，另有 `docs/help.md`）：

- `-h|--help`、`-v|--version`、`-V|--verbose`
- `-C|--cleanup` 使用干净环境基线
- `-W|--cwd <dir>` 设置工作目录
- `-A|--arch <arch>` 选择架构，允许 `x64`、`arm64`、`x86`、`arm`
- `-E|--venv <pkg>` 加载指定包虚拟环境，可重复
- `--vs` / `--vs-preview` 加载 Visual Studio 环境
- `--vs-instance <instanceId>` 加载指定 Visual Studio 实例的环境
- `--vc-preview` 使用 Visual C++ Preview 工具集
- `--time` 汇总子进程资源使用
- `--clang` 已废弃，源码注册但无处理逻辑
- 命令前可写 `KEY=VALUE` 参数设置环境变量；内置别名：`winsh`、`pwsh`、`pwsh-preview`

`baulk-terminal` 选项：

- `-h`、`-v`、`-V`、`-C`
- `-S|--shell pwsh|bash|cmd|wsl`
- `-W|--cwd <dir>`
- `-A|--arch <arch>`
- `-E|--venv <pkg>`（可多个）
- `--vs` / `--vs-preview`

`unscrew` 选项：

- `-h`、`-v`、`-V`
- `-d|--destination <dir>` 解压目标（多个归档时忽略）
- `-z|--flat` 扁平化输出

`baulk-update` 选项：

- `-h`、`-v`、`-V`、`-F|--force`、`-A|--user-agent`、`-k|--insecure`
- `-S|--specified <version>` 下载安装指定版本（自动强制）
- `--https-proxy`、`--github-proxy`

## 安全与操作边界

- 只读/低风险：`version`、`help`、`list`、`search`、`info`、`b3sum`、`sha256sum`、`brand`、`extract`/`unzip`/`untar`（写入明确的目标目录）、`wind`（联网并把文件写入当前目录，不修改 Baulk 状态；注意 `-W/-O/-R/-K` 在 master 不生效）。
- 修改配置或文件但不一定下载：`freeze`、`unfreeze`、`bucket`（改 profile，`delete -F` 删目录）、`cleancache`（删 temp）。
- 会联网并修改安装状态：`update`、`install`、`upgrade`、`u`、`remove`。
- 这些命令会真实改动用户环境。执行前确认目标、备份或改用一次性测试环境；不要把 `--force-delete`、`-F` 当作默认选项；其中 `--force-delete` 在当前 master 6.1.0 会直接崩溃，未修复版本不要执行。`-P` 只切换 profile，不能隔离 `packages/`、`buckets/` 等目录。
- 网络相关选项只影响 baulk 的下载请求；出现代理/TLS 问题时优先确认系统代理和 `HTTPS_PROXY`，再考虑 `--https-proxy` 或 `-k`（`-k` 会降低安全性）。
