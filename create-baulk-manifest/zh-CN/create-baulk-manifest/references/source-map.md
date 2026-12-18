# 源码依据与维护索引

本技能依据 `D:\DevData\baulk` 的 `master` 分支编写，核对时工作区干净、HEAD 为：

```text
master 7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6 (VERSION 6.1.0)
```

## 结论来源

| 结论 | 源码位置（相对 baulk 仓库） |
|---|---|
| 原生清单顶层字段、默认 `extension=auto`、`venv` 解析 | `tools/baulk/metadata.cc` `PackageMetaNative` |
| 架构键只有 `64bit`/`32bit`/`arm64`，每块只读 `url`/`hash`，x64 与 ARM64 的回退顺序 | `tools/baulk/metadata.cc` `resolveNativeURL` |
| 原生清单没有顶层 `url`/`url64` 读取逻辑 | `tools/baulk/metadata.cc` 全文（对比 `PackageMetaScoop` 才读取顶层 `url`/`hash`） |
| Scoop 变体的字段子集、`bin` 映射为 `launchers`、固定 `auto` 扩展 | `tools/baulk/metadata.cc` `PackageMetaScoop` |
| `Package`、`PackageEnv`、`LinkMeta` 数据结构 | `tools/baulk/baulk.hpp` |
| 哈希前缀表、无前缀默认 SHA256、结尾匹配规则 | `lib/misc/hash.cc` `hnmaps`、`HashEqual` |
| `links`/`launchers` 的 `path@alias` 解析与默认别名 | `tools/baulk/baulk.hpp` `LinkMeta` |
| 符号链接与启动器生成、`baulk.linkmeta.json`、MSVC 编译与 `baulk-lnk` 代理回退 | `tools/baulk/launcher.cc` |
| `BAULK_FORCE_ENABLE_PROXY_LAUNCHER` 开关 | `tools/baulk/compiler.cc` `Executor::Initialize` |
| 扩展到提取器的映射、7z 查找顺序、扁平化 | `tools/baulk/extractor.cc`、`tools/baulk/extractor.hpp`、`lib/misc/fs.cc`；`lookup_sevenzip()` 存在性判断反转 |
| ZIP 支持的压缩方法 | `lib/archive/zip/decompress.cc` |
| 安装流程、缓存校验、4 次下载重试、单文件 EXE 回退、`force_delete`/`venv.mkdir` | `tools/baulk/pkg.cc` |
| venv 环境变量展开、INCLUDE/LIB/PATH、依赖先加载、深度限制 31、本地配置覆盖 | `include/baulk/venv.hpp` |
| profile 默认内容、bucket 字段、`freeze` 判定 | `tools/baulk/context.cc` |
| 版本/权重选择、升级比较 | `tools/baulk/bucket.cc` `PackageMetaEx`、`PackageUpdatableMeta` |
| bucket GitHub/Git 更新方式与 `buckets.lock.json` | `tools/baulk/bucket.cc`、`tools/baulk/commands.update.cc` |
| bucket 增删改查选项、`buckets.lock.json` 清理 | `tools/baulk/commands.bucket.cc` |
| 命令清单、别名与全局选项 | `tools/baulk/baulk.cc`、`tools/baulk/commands.help.cc` |
| 各命令实现 | `tools/baulk/commands.*.cc` |
| VFS 模式与目录布局 | `lib/vfs/table.cc`、`lib/vfs/vfs.cc`、`include/baulk/vfs.hpp`、`docs/zh-CN/baulk-4.0.md` |
| 配套工具与下载器选项（含 `wind` 选项失效、`baulk-exec --vs-instance`/`--vc-preview`） | `docs/help.md`、`tools/wind/wind.cc`、`tools/baulk-exec/baulk-exec.cc`、`tools/baulk-update/baulk-update.cc` |

## 与旧文档/直觉不同的地方

1. **原生清单必须写 `architecture` 下的 URL/哈希**。旧版 `docs/zh-CN/Concept.md` 里顶层 `url`/`url64`/`url.hash` 的写法在当前 master 的 `PackageMetaNative` 中不会被读取；它们只在 `PackageMetaScoop` 中作为 Scoop 变体的字段被读取。
2. **无前缀哈希按 SHA-256 比较**，不是 BLAKE3；BLAKE3 必须写 `BLAKE3:` 前缀。
3. **`uhash` 不被读取**。官方 bucket 个别历史清单（如 aria2、openjdk8）使用了 `uhash`，但 baulk master 的 `hash` 字段为空时会跳过校验；本技能禁止复制这种写法。
4. **`links`/`launchers`/`venv` 只从顶层读取**，写在 `architecture.<arch>` 里不会生效。
5. **`extension` 为 `exe` 是单文件复制模式**，不是“解压 EXE 安装器”，也**不会**重命名为 `<包名>.exe` 或自动建链接；它按下载文件名移动到包根，入口由清单顶层 `links`/`launchers` 决定。只有 `auto` 遇到无内嵌归档的单 PE 时才走 `expand_fallback_exe`（安装为 `<包名>.exe` 并自动建同名链接）。
6. **7z 查找顺序存在源码缺陷**：意图是注册表（7-Zip / 7-Zip-Zstandard）→ `local/bin/7z.exe` → `PATH`，但 `lookup_sevenzip()` 写成“路径不存在时直接返回该路径，存在时继续查 PATH”，因此实际顺序与意图不同。技能文档已按实际行为标注。
7. **扁平化**：单根目录会被剥离，但遇到名为 `bin` 的唯一目录时停止剥离；空目录也计入目录树（影响 `MakeFlattened` 判断）。载荷路径必须以实际安装后的相对路径为准。
8. **`wind` 的 `-W/-R/-K/-O` 不生效**：`tools/wind/wind.cc` 注册为 `W/R/K/O`，但处理分支是小写 `w/f/k/o`；`-W/--cwd`、`-R/--replace`、`-K/--insecure`、`-O/--output` 实际被忽略，保存位置为当前目录。`-A/--user-agent`、`--https-proxy`、`--no-cache`、`-V`、`-h`、`-v` 可用。
9. **`baulk-update` 的 `-P/--profile` 注册但未处理**：不在其 `--help` 用法中，`ParseArgv` 注册了参数却没有对应 `switch` 分支，实际无效果。
10. **`baulk-lnk`/`baulk-winlnk` 命名**：CMake 目标是 `baulk-winlnk`，`docs/help.md` 里也出现 `baulk-wlnk` 写法；实际二进制是 `baulk-lnk.exe`（控制台）和 `baulk-winlnk.exe`（GUI）。
11. **全局 `--force-delete` 会崩溃**：`tools/baulk/baulk.cc` 的选项 `1002` 设置 `IsForceDelete = true` 后缺少 `break`，落入 `1003` 调用 `SetGhProxy(oa)`，而该选项是无参数选项，`oa` 为 `nullptr`。实测已安装的 `6.1.0`：`baulk --force-delete version` 退出码 `-1073741819`（`0xC0000005`）。因此未修补构建无法通过该选项触发 manifest 的 `force_delete` 路径；修补方式是在 `case 1002` 加 `break;`（或让 `SetGhProxy` 忽略空指针）。
12. **外壳扩展**：`extension/baulk-extension` 暴露 Explorer 命令 `Open Baulk Termianl Here`（标题源码拼写如此），调用 `baulk-terminal.exe --vs -W <目录>`；`extension/unscrew-extension` 暴露 `Extract Here`，调用 `unscrew.exe --flat <文件>`，但 `Invoke` 循环中始终 `GetItemAt(0, ...)`，多选时只会传入第一个项目。它们由安装器/注册脚本管理，不是 CLI 命令。

## 维护检查清单

Baulk 更新后，先重新运行 `scripts/baulk_manifest.py validate` 的测试样例，再核对以下位置是否变化：

1. `metadata.cc`：顶层字段集合、架构键、hash/URL 所在层级、默认扩展。
2. `hash.cc`：前缀表与无前缀默认算法。
3. `extractor.hpp` / `extractor.cc`：扩展枚举、检测格式、7z 查找、扁平化。
4. `pkg.cc` / `launcher.cc` / `venv.hpp`：安装路径、`force_delete`、启动器与 venv 变量。
5. `commands.*.cc` / `baulk.cc`：新增命令、别名、全局选项、profile 字段。
6. 同步更新本技能的中英文 `references/` 与 `scripts/baulk_manifest.py` 常量，再重跑中英文评测。
