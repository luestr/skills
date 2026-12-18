# Baulk 原生清单规范（master）

本文件描述 `baulk` master 分支（已核对版本 `6.1.0`，提交 `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`）实际读取的原生 bucket 清单格式。原生清单放在 bucket 仓库的 `bucket/<包名>.json`；文件名（去掉 `.json`）就是安装、查询和依赖引用的包名。

## 完整示例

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

清单是标准 UTF-8 JSON。Baulk 的解析器容忍注释，但本技能生成纯 JSON，便于编辑器、代码审查和 `baulk_manifest.py validate` 校验。

## 顶层字段

| 字段 | 类型 | 运行时用途与要求 |
|---|---|---|
| `description` | string | 必填。`search`、`info` 和安装提示展示的描述。 |
| `version` | string | 必填。缺省版本比较使用 `bela::version`；写发布版本本身，例如 `2.4.1` 或 `v7.5.0`。 |
| `homepage` | string | 推荐必填。项目主页，`info` 展示。 |
| `license` | string | 推荐必填。SPDX 标识、多个许可或许可证 URL，`info` 展示。 |
| `notes` | string | 可选。安装后打印给用户的注意事项。 |
| `architecture` | object | 必填。原生清单唯一的 URL/哈希来源，详见下节。 |
| `extension` | string | 可选，默认 `auto`。取值仅 `auto`、`exe`、`msi`、`zip`、`7z`、`tar`；运行时转小写。 |
| `links` | string 或 array | 可选。安装后在 `local/bin` 创建符号链接的载荷路径。推荐始终写数组。 |
| `launchers` | string 或 array | 可选。安装后在 `local/bin` 创建启动器的载荷路径。推荐始终写数组。 |
| `force_delete` | string 或 array | 可选。执行 `baulk remove --force-delete` 时递归删除的路径。推荐写数组。 |
| `suggest` | string 或 array | 可选。安装后提示的可选包名，不会自动安装。推荐写数组。 |
| `venv` | object | 可选。声明虚拟环境：PATH、INCLUDE、LIB、环境变量、目录创建和依赖。 |

Baulk master 会静默忽略不认识的字段，但本技能的校验器会报错。这样可以拦住从旧文档或 Scoop 清单带进来的无效字段。

## architecture：平台选择与哈希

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

- 只识别 `64bit`、`32bit`、`arm64` 三个键。
- 每个架构块只读取 `url` 和 `hash`；放进去的 `links`、`launchers`、`venv` 等会被忽略，必须放在顶层。
- 选择顺序（`tools/baulk/metadata.cc` 的 `resolveNativeURL`）：
  - x64 版 baulk：`64bit` → `32bit`；
  - ARM64 版 baulk：`arm64` → `64bit` → `32bit`。
- 当前 master 的原生解析器**不读取顶层 `url`/`url64`/`url.hash`/`url64.hash`**。旧版文档中的这些字段不能作为原生清单的唯一下载源；请全部写入 `architecture`。
- 官方网站仓库里有个别历史清单使用 `uhash`，master 不读取它。不要复制，统一用 `hash`。
- `url` 应是可下载的 `http://` 或 `https://` 地址。

### 哈希写法

`lib/misc/hash.cc` 的 `HashEqual` 规则：

- 无前缀时默认算法是 **SHA256**（旧博客里“无前缀为 BLAKE3”的说法与当前源码不符）。
- 有前缀时格式为 `<算法>:<十六进制摘要>`，前缀不区分大小写。
- 支持的算法、前缀和完整摘要长度：

| 算法 | 可写前缀 | 完整长度 | 推荐计算方法 |
|---|---|---|---|
| SHA-224 | `SHA224:` | 56 | Python `hashlib` / `baulk_manifest.py hash --algorithm sha224` |
| SHA-256 | `SHA256:` 或不写前缀 | 64 | `baulk sha256sum <file>` 或脚本 `hash` |
| SHA-384 | `SHA384:` | 96 | 脚本 `hash --algorithm sha384` |
| SHA-512 | `SHA512:` | 128 | 脚本 `hash --algorithm sha512` |
| SHA3-224 | `SHA3-224:` | 56 | 脚本 `hash --algorithm sha3-224` |
| SHA3-256 | `SHA3-256:` 或 `SHA3:` | 64 | 脚本 `hash --algorithm sha3-256` |
| SHA3-384 | `SHA3-384:` | 96 | 脚本 `hash --algorithm sha3-384` |
| SHA3-512 | `SHA3-512:` | 128 | 脚本 `hash --algorithm sha3-512` |
| BLAKE3 | `BLAKE3:` | 64 | `baulk b3sum <file>` 或脚本 `hash --algorithm blake3` |

源码使用“计算值以清单值结尾”的容错比较，所以短摘要也可能被接受；本技能要求完整长度，避免歧义和弱校验。生成时优先用 `sha256:`；需要 BLAKE3 时写 `BLAKE3:`，否则会被当作 SHA256。清单校验器只接受上表列出的前缀（不区分大小写）；`SHA-256:`、`SHA3_256:`、`SHA-3:` 等写法不被 master 识别，会按未知算法处理。

## extension：解压方式

| 值 | 行为 | 何时用 |
|---|---|---|
| `auto`（默认或省略） | 读取文件魔数判断格式；ZIP、TAR/TAR 压缩流、gz/xz/bz2/zstd、MSI 走内置路径，7z/rar/cab/deb/dmg/rpm/wim/nsis 交给 `7z.exe`；PE 可执行文件在无内嵌归档时由安装流程回退为单文件程序（见下）。 | 不确定格式、自解压 EXE 且想自动识别、或希望由 baulk 选择最合适路径。 |
| `zip` | 内置 ZIP 提取器，要求文件确实是 ZIP；支持 store、deflate、deflate64、zstd、LZMA、XZ、bzip2、PPMd、Brotli。 | 标准 ZIP（含多种压缩方法）且不需要外部 7z。 |
| `msi` | 使用 Windows Installer API 解包内容，不是执行安装程序。 | 真正的 `.msi` 包。 |
| `7z` | 调用外部 `7z.exe`；源码意图查找顺序为注册表 `SOFTWARE\7-Zip` / `SOFTWARE\7-Zip-Zstandard`、`local/bin/7z.exe`（通常由 `7z` 包提供）、`PATH`，但 master 的 `lookup_sevenzip()` 对 `local/bin/7z.exe` 的存在性判断存在反转（见 `baulk-capabilities.md`）。 | `.7z`、rar、cab、NSIS、dmg、wim 等 7z 能处理的归档，或已确认用 7z 解包的安装器。 |
| `tar` | 内置 TAR/压缩流提取器：支持 tar、tar.gz、tar.xz、tar.bz2、tar.zstd 以及单文件压缩流，不依赖 7z。 | `.tar.*` 或单文件压缩流。 |
| `exe` | 不提取归档；把下载文件以其原始文件名移动到包根目录，**不会重命名成 `<包名>.exe`，也不会自动创建链接**。需要在顶层 `links`/`launchers` 中写出与该下载文件名一致的路径。 | 单个 PE 可执行文件，且希望通过显式 `links`/`launchers` 控制入口名；不用于 ZIP/MSI 归档。 |

单文件 PE 的两种处理方式不同：使用 `auto` 时，若检测到 PE 没有内嵌归档，安装流程会走 `expand_fallback_exe`：把文件安装为 `<包名>.exe`，自动在 `local/bin` 建立 `<包名>.exe` 链接，并在本地锁元数据标记兼容模式；使用显式 `exe` 时只执行 `extract_exe` 的文件移动，不会自动建链接。带内嵌归档的自解压 EXE 可以用 `auto`（提取内嵌归档）、`7z` 或对应格式；若只想把整个 EXE 当单文件安装，则用 `exe` 并把该 EXE 的文件名写进入口。

所有归档提取路径都会调用 `MakeFlattened`：如果包内容最外层只有一个目录，且该目录不叫 `bin`，这一层会被剥掉。比如 ZIP 中只有 `ztool-2.4.1/bin/ztool.exe`，安装后相对包根的路径是 `bin\ztool.exe`。如果外层直接有多个文件/目录，或唯一目录名是 `bin`，则不再继续剥离。`links`、`launchers` 和 `venv.path` 都要按剥离后的路径填写；`baulk_manifest.py inspect` 会按同样规则给出路径。

## links 与 launchers

两项格式相同，元素是字符串：

- `"bin\\tool.exe"`：在 `local/bin` 创建名为 `tool.exe` 的链接或启动器。
- `"bin\\tool.exe@mytool"`：路径与别名用第一个 `@` 分隔，在 `local/bin` 生成名为 `mytool` 的入口。
- 不写 `@` 时别名取路径的文件名。
- 路径相对于包根目录，不是相对于 `local/bin`，也不能是绝对路径或包含 `..`。
- 同一别名（不区分大小写）在 `links` 和 `launchers` 中重复会互相覆盖，校验器会报错。

选择方式（依据 `tools/baulk/launcher.cc` 和项目文档）：

- `links`：在 `local/bin` 创建符号链接。适合不依赖自身目录 DLL 的独立命令行程序；也可以用于需要和主程序一起出现在 PATH 的数据文件，例如 `curl-ca-bundle.crt`。
- `launchers`：生成真实的 Windows 启动器。若检测到可用的 Visual Studio 编译环境，baulk 编译一个小启动器；否则创建指向 `baulk-lnk.exe` 的代理启动器（设置 `BAULK_FORCE_ENABLE_PROXY_LAUNCHER=1` 可强制禁用编译、走代理）。当 EXE 依赖同目录 DLL、资源文件或其启动方式对符号链接不友好时使用。
- 不确定时优先 `launchers`，功能最稳；独立小工具优先 `links`，更轻量。

启动器的实际目标会被记录在 `local/bin/baulk.linkmeta.json`，卸载包时按包名清理。

## venv 与路径变量

`venv` 让包在 `baulk-exec -E <包名>`、`baulk-terminal -E <包名>`、`baulk-dock` 等入口中加载隔离环境，不改写系统环境变量。

| 字段 | 类型 | 用途 |
|---|---|---|
| `category` | string | 展示分类，例如 `java`、`golang`、`rust`；`search`/`list` 会显示 `[category]`。 |
| `path` | string 或 array | 前置到 `PATH` 的目录。 |
| `include` | string 或 array | 追加到 `INCLUDE` 的目录。 |
| `lib` | string 或 array | 追加到 `LIB` 的目录。 |
| `mkdir` | string 或 array | 安装时创建的目录。 |
| `env` | string 或 array | 环境变量，格式 `KEY=VALUE`。 |
| `dependencies` | string 或 array | 需要先加载的其他 `venv` 包名，例如 `["zulu"]`；不会自动安装这些包，只控制虚拟环境加载顺序。 |

可用占位符（在运行时展开）：

- `${BAULK_PKGROOT}` / `${BAULK_PACKAGE_FOLDER}`：包安装目录，例如 `.../packages/<pkg>`。
- `${BAULK_VFS}` / `${BAULK_PACKAGE_VFS}`：该包隔离的持久虚拟目录，例如 `.../vfs/<pkg>`；适合放运行时缓存和用户配置。
- `${BAULK_ROOT}`：Baulk 根目录。
- `${BAULK_APPDATA}`：仅在安装时处理 `venv.mkdir` 的模拟环境中提供；不要在其他 venv 字段依赖它。
- 也兼容 `%VAR%` 形式，但新清单统一用 `${VAR}` 写法。

推荐：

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

只写 `mkdir` 而没有其他 venv 字段时，`PackageEnv::empty()` 可能让本地锁元数据省略该 `venv`；把 `mkdir` 和 `path`/`env` 等一起使用。依赖包需要用户另行安装。

## force_delete

`force_delete` 只在卸载命令带有 `--force-delete` 时生效（`baulk remove --force-delete <pkg>`），会递归删除列出的目录。它用于清理安装或运行后写到包目录和 VFS 之外的数据，例如 `${BAULK_VFS}\.cargo`。

> 重要（已实测）：当前 master `6.1.0` 的全局 `--force-delete` 解析存在崩溃缺陷：`baulk.cc` 的 `case 1002` 缺少 `break`，落入 `case 1003` 以空指针调用 `SetGhProxy`，执行 `baulk --force-delete version` 会以 `0xC0000005` 退出。未修复版本无法触发 `force_delete` 清理路径；清单字段仍按规范保留，真正清理前先确认使用修复后的 baulk 或自行修补源码（添加 `break`）。

- 用数组，元素使用环境变量占位符，禁止裸绝对路径（`C:\...`）和 `..`。
- 只指向具体的包专属子目录，避免 `${BAULK_ROOT}`、`${USERPROFILE}` 等整棵目录。
- 路径会按卸载时的环境变量展开；变量写错可能删除无关目录，所以修改后要人工复核。
- 需要保留受限数据和快捷方式时不要滥用；仅在用户明确需要清理时添加。

## 统一校验规则

运行：

```bash
python scripts/baulk_manifest.py validate <manifest.json>
python scripts/baulk_manifest.py validate <manifest.json> --archive <archive>
python scripts/baulk_manifest.py validate <bucket目录>
```

校验器按 master 源码实现结构检查，并额外执行本技能的生产质量规则：

- 拒绝未知顶层字段和架构内字段，特别是 `url64`、`uhash`、`url.hash` 以及架构内的 `links`/`launchers`。
- 要求 `architecture` 至少有一个受支持架构块，每块有 `http(s)` URL 和完整长度的合法 `hash`。
- 要求 `links`、`launchers`、`venv` 路径是安全相对路径或带环境占位符的路径；`force_delete` 不允许指向共享根目录。
- `--archive` 额外检查：文件魔数与 `extension` 是否相容（显式 `exe` 要求归档是 PE 可执行文件；带内嵌归档的 PE 仅给出警告，因为 `exe` 不会解包）、实际哈希是否匹配任一架构、`links`/`launchers` 路径是否真实存在于解包扁平化后的载荷中（显式 `exe` 按下载文件名检查；`auto` 单 PE 按回退后的 `<清单文件名>.exe` 检查），以及 `${BAULK_PKGROOT}` 下的 `venv` 路径是否存在（不存在时给 warning）。
- 多架构清单要为每个架构下载对应归档并分别运行 `--archive` 验证。

## Scoop bucket 兼容模式（补充）

Baulk 还支持 `bucket` 配置里 `variant: 1`（`scoop`）的有限清单解析，但功能和原生清单不同：

- `extension` 固定视为 `auto`；
- `bin` 被当作顶层 `launchers` 读取；
- 架构读取 `64bit` / `32bit`（ARM64 版 baulk 先读 `arm64`，再读 `32bit`）；架构块无匹配时回退顶层 `url`/`hash`。
- 不解析 `venv`、`links`、`force_delete`、`suggest` 等高级字段。

把 Scoop 清单迁移到这个技能的原生 bucket 时：把平台 URL 与哈希移入 `architecture.<arch>`，把 `bin` 转成顶层 `launchers`（检查依赖后也可改用 `links`），补上正确的 `extension`，再按需要添加 `venv`、`force_delete`。

## 来源对照

关键实现位于：

- `tools/baulk/metadata.cc`：原生字段读取、架构选择、Scoop 兼容解析。
- `tools/baulk/baulk.hpp`：`Package`、`PackageEnv`、`LinkMeta` 数据结构。
- `lib/misc/hash.cc`：哈希前缀与摘要比较规则。
- `tools/baulk/extractor.hpp`、`tools/baulk/extractor.cc`：扩展处理、格式检测、7z 查找、扁平化。
- `tools/baulk/pkg.cc`：下载哈希校验、解压安装、`force_delete` 执行、`venv.mkdir`。
- `tools/baulk/launcher.cc`：`links` 符号链接、`launchers` 编译或代理启动器、`baulk.linkmeta.json`。
- `include/baulk/venv.hpp`：`venv` 环境加载、依赖顺序和本地配置覆盖。
- `tools/baulk/baulk.cc`、`tools/baulk/commands.*.cc`：全部 CLI 命令与选项。
