# create-baulk-manifest

为 Windows 极简包管理器 **Baulk**（master 分支）创建、修复与校验原生 bucket 清单的可复用技能，同时完整覆盖 Baulk CLI 与配套工具的命令能力。

This repository ships the `create-baulk-manifest` skill as two independently installable language versions:

- [简体中文版](zh-CN/create-baulk-manifest/SKILL.md)
- [English version](en-US/create-baulk-manifest/SKILL.md)

## 功能

- 按 Baulk master 源码生成原生 `bucket/<包名>.json` 清单：`architecture`、完整哈希、`extension`、`links`/`launchers`、`venv`、`suggest`、`notes`、`force_delete`、`homepage`、`license` 等。
- 审查与修复旧清单：识别被 master 忽略的 `url64`、`url.hash`、`uhash`、架构内 `links`/`launchers` 等常见错误。
- 附带零第三方依赖的 `scripts/baulk_manifest.py`：
  - `hash`：计算 Baulk 可识别的带前缀摘要（SHA-224/256/384/512、SHA3、BLAKE3；BLAKE3 调用 `baulk b3sum`）。
  - `inspect`：识别归档格式、按 Baulk 扁平化规则列出路径、建议 `links`/`launchers`，并给出哈希。
  - `validate`：校验清单结构与可选归档（哈希、扩展、载荷路径、`venv` 路径）。
- 完整命令参考：覆盖 `baulk` 全部命令、别名、全局选项、profile/bucket 配置、VFS 布局，以及 `wind`、`baulk-exec`、`baulk-terminal`、`baulk-dock`、`unscrew`、`baulk-update`、`baulk-lnk`/`baulk-winlnk`、`baulk-extension`/`unscrew-extension`。
- 源码事实与缺陷提示：核对自 `D:\DevData\baulk` 的 `master`（`6.1.0`，提交 `7240fdc9aee68ee8d2ccc7bb014fd97b75cf24b6`），维护索引见各语言版 `references/source-map.md`；并标注了 master 6.1.0 的已知源码问题（`wind` 的 `-W/-R/-K/-O` 不生效、`--force-delete` 解析崩溃、7z 查找存在性判断反转、显式 `exe` 不自动建链接、`unscrew-extension` 多选只取首项）。

## 使用

把目标语言目录复制或安装到 agent 的技能目录即可；两种语言版本互不依赖。

```bash
# 示例：校验清单与归档
python zh-CN/create-baulk-manifest/scripts/baulk_manifest.py validate bucket/curl.json --archive curl.zip

# 示例：查看归档结构并计算哈希
python zh-CN/create-baulk-manifest/scripts/baulk_manifest.py inspect curl.zip
python zh-CN/create-baulk-manifest/scripts/baulk_manifest.py hash curl.zip --algorithm blake3
```

脚本只需 Python 标准库；SHA-256 优先调用 `baulk sha256sum` 并在缺失时回退到 `hashlib`；BLAKE3 使用 `baulk b3sum`（或独立 `b3sum`）；非 ZIP/TAR 归档检查使用 `baulk extract`。可通过环境变量 `BAULK_BIN` 指定 baulk 可执行文件。

## 目录结构

```text
zh-CN/create-baulk-manifest/
├── SKILL.md
├── scripts/baulk_manifest.py
├── references/{manifest-schema,baulk-capabilities,source-map}.md
└── evals/{evals.json,files/}

en-US/create-baulk-manifest/
├── SKILL.md
├── scripts/baulk_manifest.py
├── references/{manifest-schema,baulk-capabilities,source-map}.md
└── evals/{evals.json,files/}
```
