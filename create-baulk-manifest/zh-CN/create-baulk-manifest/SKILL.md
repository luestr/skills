---
name: create-baulk-manifest
description: 为 Windows 包管理器 Baulk（master 分支）创建、修复、审查和校验原生 bucket 清单（文件名为包名.json），并调用 baulk 的全部命令能力。用户提到 Baulk manifest、bucket/包名.json、给 ZIP/MSI/EXE/TAR 发布包写 baulk 元数据、维护 links/launchers/venv/force_delete、计算 Baulk 支持的哈希、迁移 Scoop 清单，或需要使用 baulk 的 install/remove/update/upgrade/search/info/list/freeze/unfreeze/bucket/extract/b3sum/sha256sum/cleancache/brand 等任意能力时使用。即使用户没有直接说“技能”或“manifest”，只要任务是为 Baulk 收录、修复、验证包元数据或驱动 baulk CLI，也应使用本技能。
metadata:
  language: zh-CN
  version: "1.0.0"
---

# 创建 Baulk 清单（master）

以 `D:\DevData\baulk` 的 `master` 源码为准（编写时 `6.1.0`，提交 `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`），把发布产物转换成 Baulk 原生 bucket 清单，必要时修复已有清单，并能调用 baulk 的全部命令能力。

## 先按请求选路径

- **创建清单**：从下方「主工作流」开始。
- **修复/审查已有清单**：读取清单与对应发布物，跑 `scripts/baulk_manifest.py validate`；按报错修正字段层级、哈希、扩展、路径和 `venv`，不要无故改版本和描述。
- **只校验或解释格式**：查 `references/manifest-schema.md` 并运行校验脚本，不擅自重写清单。
- **使用 baulk 任意命令**：直接调用用户环境里的 `baulk`（或用 `BAULK_BIN` 指定路径）；完整命令、选项、bucket/profile 结构和配套工具见 `references/baulk-capabilities.md`。
- **需要核对源码依据或升级技能**：看 `references/source-map.md`。

## 主工作流

### 1. 明确包身份与发布信息

1. 包名来自文件名：目标文件是 `<bucket>/bucket/<包名>.json`（包名小写、可含 `.` `_` `+` `-`，例如 `curl.json`、`kotlin-native.json`）。如果用户没说输出位置，询问或使用约定路径 `bucket/<包名>.json`。
2. 从发布说明、Release 页面或用户提供的元数据收集：
   - `version`：发布版本本身，不自行改写格式；
   - 每个目标架构对应的下载 URL 与本地归档（如 64bit/arm64/32bit）；
   - `description`、`homepage`、`license`、`notes`、`suggest`。
3. 不要猜测 URL、哈希、许可证或主页。缺失字段时从用户提供的资料/上游发布信息获取；确实无从得知时说明并保留为 warning/待确认，而不是编造。

### 2. 计算每个架构的校验值

以下命令中的 `scripts/...` 相对于本技能目录；在任意工作目录可用技能的完整路径调用脚本。Baulk 自带的 `wind` 可在空临时目录中下载发布归档并在完成后打印 SHA256/BLAKE3：

```bash
cd <empty-temp-dir>                     # master 的 wind 没有有效的 -W/-O/-R，文件会保存到当前目录
wind <https-url>
python scripts/baulk_manifest.py hash <downloaded-file> --algorithm sha256
python scripts/baulk_manifest.py hash <downloaded-file> --algorithm blake3
baulk sha256sum <downloaded-file>
baulk b3sum <downloaded-file>
```

- 清单标准写法是带前缀的完整摘要，例如 `sha256:...`、`BLAKE3:...`；多架构要分别计算，不能复用同一哈希。
- 无前缀在 baulk master 中按 SHA256 解释；BLAKE3 必须带 `BLAKE3:`。
- 支持 SHA224/SHA256/SHA384/SHA512/SHA3-224/SHA3-256/SHA3-384/SHA3-512/BLAKE3；完整表见 `references/manifest-schema.md`。优先用 `sha256:`，除非上游只提供其他算法或用户明确要求。只使用表中列出的 Baulk 前缀，不要写 `SHA-256:`、`SHA-3:` 等变体。
- 先从可信 HTTPS 源下载归档到临时目录；不要执行下载的安装器。若上游公布校验和，先核对一致再写入清单。
- `wind` 当前 master 的 `-W/--cwd`、`-R/--replace`、`-K/--insecure`、`-O/--output` 因源码大小写不匹配而不生效（`--help` 仍会显示）；需要固定下载目录时先 `cd` 到空临时目录，详见 `references/baulk-capabilities.md`。

### 3. 检查归档载荷

```bash
python scripts/baulk_manifest.py inspect <archive>
baulk extract <archive> <tmp-dir>      # 需要自己检查完整目录结构时
```

`inspect` 会按 baulk 的扁平化规则列出最终相对路径、建议的 `extension`、可执行文件候选及 `kind_hint`，并输出 sha256/blake3。路径按 Windows 反斜杠给出，可直接用于清单。

- 归档最外层若只有一个目录且不是 `bin`，baulk 会剥掉这一层；清单路径必须是**剥掉后**相对包根目录的路径。
- 逐个列出需要暴露到 `local/bin` 的程序；不要不加判断地把包内所有 `.exe` 都写进去。
- `links` 与 `launchers` 的选择：
  - 独立程序、没有同目录私有 DLL 依赖、符号链接启动正常：`links`，例如 `"bin\\cmake.exe"`；
  - 程序依赖包内 DLL、资源或对符号链接启动敏感：`launchers`，例如 `"bin\\ztool.exe"`；
  - 不确定时用 `launchers`，它通过真实启动器/代理启动，兼容性最稳。
  - 需要改变命令名时写 `"相对路径@别名"`，如 `"bin\\tool.exe@mytool"`。
  - 配置文件也可以放进 `links`，例如 `curl` 的 `bin\\curl-ca-bundle.crt`。
- 归档检查失败（如外置 7z 格式本机没有 7z.exe）时明确说明，仍可先写到临时目录或让用户提供解包结果；不要凭空填载荷路径。

### 4. 选择 `extension`

| 实际内容 | 建议值 |
|---|---|
| 标准 ZIP | `zip` |
| 真正 MSI | `msi` |
| tar / tar.gz / tar.xz / tar.bz2 / tar.zstd 或单文件压缩流 | `tar` |
| 7z、rar、cab、NSIS、dmg、wim 等（依赖 `7z.exe`） | `7z` |
| 单个绿色 PE EXE（无内嵌归档） | `auto`（推荐：安装为 `<包名>.exe` 并自动建同名链接）或 `exe`（保留下载文件名，需在顶层 `links`/`launchers` 写出该文件名） |
| 自解压 EXE、格式不确定或想让 baulk 自动判断 | `auto`（省略时也是 `auto`） |

使用 `exe` 时不会解包，也不会把文件重命名为 `<包名>.exe` 或自动创建链接；按 `inspect` 给出的下载文件名写 `links`/`launchers`。单文件 PE 用 `auto` 会走兼容回退安装（`<包名>.exe` + 同名链接）；带内嵌载荷的自解压 EXE 不要把 `exe` 当成“解包”，应选 `auto`、`7z` 或匹配的归档格式。

### 5. 按需配置 `venv`、`suggest`、`force_delete`

- **`venv`**：只有当包需要 PATH/INCLUDE/LIB、环境变量或依赖环境时才添加。
  - 路径使用占位符：`${BAULK_PKGROOT}\bin`（安装目录）、`${BAULK_VFS}\data`（包隔离持久数据）、`${BAULK_ROOT}`（根目录）。
  - `env` 使用 `KEY=VALUE`；`dependencies` 只控制虚拟环境加载顺序，不会自动安装依赖包。
  - `mkdir` 在安装时创建目录；不要写只有 `mkdir` 的空壳 `venv`，把它和 `path`/`env` 等一起定义。
  - 常见组合示例见 `references/manifest-schema.md`。
- **`suggest`**：可选的关联包名数组，安装后仅作提示，不含强制依赖。
- **`force_delete`**：仅在用户确认需要清理包专属数据时写；只使用 `${BAULK_VFS}\...`、`${BAULK_PKGROOT}\...` 等具体子路径，禁止整个 `${BAULK_ROOT}`、`${USERPROFILE}` 或裸绝对路径。默认不添加。注意：当前 master 6.1.0 的全局 `--force-delete` 选项会在解析时崩溃（`case 1002` 缺少 `break`，已实测 0xC0000005），清单字段仍按规范写入，但未修复版本不要执行该选项，清理前先确认 baulk 已修补。

### 6. 写清单

按 `references/manifest-schema.md` 写纯 UTF-8 JSON（4 空格缩进，无注释），确保：

- 顶层只有 `description`、`version`、`homepage`、`license`、`notes`、`architecture`、`extension`、`links`、`launchers`、`force_delete`、`suggest`、`venv` 这些受支持字段；
- 所有下载地址与哈希都在 `architecture.<arch>` 内，不在顶层 `url`/`url64`；
- 字段名、拼写、大小写和层级与规范一致。

### 7. 校验并交付

```bash
python scripts/baulk_manifest.py validate <manifest.json> --archive <对应归档>
python scripts/baulk_manifest.py validate <bucket目录>
```

- 每个架构有独立归档时分别对同一清单运行 `--archive`；脚本会核对哈希、扩展与归档魔数、扁平化后的 `links`/`launchers` 路径及 `${BAULK_PKGROOT}` 下的 `venv` 路径。
- 修复全部 `ERROR`；`WARN` 逐条判断（如缺少 homepage/license 应尽量补齐，无法获得时说明）。
- 交付时报告：输出文件路径、各架构哈希、扩展、links/launchers 选择理由、校验结果，以及仍待用户确认的项。
- 需要真实安装验证时，先征得用户同意，并在一次性 Windows 环境/便携副本中运行 `baulk info <pkg>`、`baulk install <pkg>`、`baulk list <pkg>`、`baulk remove <pkg>`。不要在用户真实 bucket 或已安装环境中擅自 `update`、`install`、`remove`、`bucket delete` 或 `cleancache`。

## 调用 Baulk 的全部能力

所有能力都通过真实 `baulk` 可执行文件调用；完整语法、字段和注意事项在 `references/baulk-capabilities.md`。常用入口：

| 能力组 | 命令/别名 | 说明 |
|---|---|---|
| 版本与帮助 | `version`、`help`/`h`、`help <命令>`、`--version` | 查看版本、模式、用法。 |
| 查询 | `list`/`l`、`search`/`s`、`info` | 查已安装、按通配符搜包、看包详情。 |
| 安装管理 | `install`/`i`、`upgrade`、`u`、`remove`/`r`/`uninstall`、`update` | 安装、升级、更新+升级、卸载、刷新 bucket。 |
| 冻结 | `freeze`、`unfreeze` | 修改 profile 的冻结列表，阻止/恢复升级。 |
| 哈希 | `b3sum`、`sha256sum` | BLAKE3 与 SHA-256 摘要。 |
| 解压 | `extract`/`e`、`unzip`、`untar` | 自动检测/限定 ZIP/限定 TAR 系列解压到目标目录。 |
| 缓存与系统 | `cleancache`、`brand` | 清理 temp、显示系统/设备信息。 |
| Bucket 管理 | `bucket list/add/delete`、`-N -U -W -M -A -D -R -F` | 管理 profile 中 bucket、权重、GitHub/Git 模式和 native/scoop 变体。 |
| 全局选项 | `-h -v -V -Q -F -P -A -k -T --https-proxy --github-proxy --force-delete` | 控制帮助、版本、调试、安静、强制、profile、网络和卸载清理。 |
| 配套工具 | `wind`、`baulk-exec`、`baulk-terminal`、`baulk-dock`、`unscrew`、`baulk-update`、`baulk-lnk`/`baulk-winlnk`、`baulk-extension`/`unscrew-extension` | 下载与摘要、隔离执行/终端/环境坞/图形解压/自更新/启动器代理/资源管理器外壳扩展。 |

执行会改状态的命令前先说明影响；尤其 `install`、`upgrade`、`remove`、`update`、`bucket add/delete`、`freeze`/`unfreeze`、`cleancache` 和 `--force-delete`/`-F`。

## 必须记住的源码事实

- **原生 URL/哈希只在 `architecture` 下**；顶层 `url`、`url64`、`url.hash`、`url64.hash` 在当前 master 的原生解析中不生效。
- **默认哈希是 SHA256**；`BLAKE3:` 必须显式写前缀；`uhash` 不被读取，官方仓库中个别旧清单的 `uhash` 不要照抄。
- **架构选择**：x64 用 `64bit → 32bit`；ARM64 用 `arm64 → 64bit → 32bit`。每个架构写自己的 URL/哈希。
- **`links`/`launchers` 在顶层**，不是架构块内；路径相对包根，按解包扁平化后的实际位置填写；别名冲突会覆盖。
- **`extension` 控制解包方式而非文件后缀**；`zip`/`msi`/`tar` 有独立内置路径；`7z` 依赖外部 `7z.exe`（查找逻辑有已知源码缺陷，见参考文档）；显式 `exe` 只移动文件、保留原下载文件名且不自动建链接，`auto` 遇到无内嵌归档的单 PE 才回退为 `<包名>.exe` 并自动建同名链接；`auto` 其余情况自动检测。
- **`force_delete` 只在 `remove --force-delete` 时执行**；当前 master 6.1.0 的该全局选项在解析阶段会崩溃（见 `source-map.md`），未修补版本不能触发清理。`venv` 的 `dependencies` 只影响环境加载顺序，不安装包。
- **bucket 与冻结属于 profile，不属于单包清单**：`config/baulk.json` 里的 `bucket`、`freeze`、`locale` 等由 `baulk bucket`/`freeze` 维护；不要把 `bucket`/`weight` 写进包清单。
- **Scoop 变体是受限兼容**：`variant: 1` 的 bucket 才读取 `bin` 和顶层 URL/hash；本技能默认产出原生清单，迁移时显式转换。

## 打包脚本速查

```bash
python scripts/baulk_manifest.py hash <file> [--algorithm sha256|blake3|sha3-256|...]
python scripts/baulk_manifest.py inspect <archive>
python scripts/baulk_manifest.py validate <manifest.json|bucket-dir> [--archive <archive>]
```

脚本只依赖 Python 标准库；BLAKE3 调用 `baulk b3sum`（或 `b3sum`），非 ZIP/TAR 载荷检查调用 `baulk extract` 到临时目录；可用 `BAULK_BIN` 指定 baulk 路径。哈希校验优先调用 `baulk sha256sum`，缺失时对标准算法回退到 `hashlib`。

## 参考文件

- `references/manifest-schema.md`：字段表、哈希算法、extension、links/launchers、venv、force_delete、Scoop 差异和校验规则。
- `references/baulk-capabilities.md`：全部 CLI 命令、全局选项、profile/bucket 结构、VFS 布局、配套工具和安全边界。
- `references/source-map.md`：master 源码依据、旧文档差异、baulk 升级后的维护检查清单。
