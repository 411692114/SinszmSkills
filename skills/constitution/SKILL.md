---
name: constitution
description: 初始化或同步项目的宪法与协作约束文件（AGENTS.md、constitution.md、OpenSpec config.yaml），并检测 Codex、ChatGPT、WorkBuddy、Trae、Qoder、Qwen Code、OpenCode 等 Agent/Harness 的规则读取方式，生成或校验对应适配（如 QWEN.md、.trae/rules、.qoder/rules）。适用于新项目规范落地、更新统一治理模板，或修复不同工具未读取项目规则的问题。
metadata:
  version: "4.0.0"
  display-name: "项目宪法规范同步"
  display-name-en: "Constitution Rules Sync"
  compatibility: "需要 Python 3.10+、本地文件读写与命令执行能力；Windows 可选用 PowerShell 包装脚本。ChatGPT 等无法访问本地工作区的环境需要由用户上传或引用上下文文件。"
---

# Constitution 项目宪法规范同步

## 目标

把项目的最高约束与协作规范落到目标项目，并让不同 Agent / Harness 从各自约定的入口读到同一份规则。

标准交付文件：

- `<project-root>/AGENTS.md`
- `<project-root>/constitution.md`
- `<project-root>/openspec/config.yaml`
- 若目标环境需要，还会创建 `QWEN.md`、`.trae/rules/constitution.md` 或 `.qoder/rules/*` 等读取适配

## 适用时机与边界

以下情况使用本技能：

- 用户要求为新项目初始化 `AGENTS.md`、项目宪法、OpenSpec 配置或统一协作约束；
- 用户要求把同一套项目规则同步到 Codex、ChatGPT、WorkBuddy、CodeBuddy、Trae、Qoder、Qwen Code、OpenCode 等工具；
- 需要探测当前项目处于哪个 Agent / Harness 环境，或修复某工具未读取项目规则的问题。

以下情况不要直接执行：

- 尚未确定目标项目，或用户不希望覆盖现有治理文件；
- 只想修改某一个业务约束，而不打算同步整套治理模板（应直接编辑对应文件）。

**覆盖策略：** `init` 会把 skill 的 `assets/templates/` 模板覆盖到上述三个固定目标；内容一致时跳过，不删除其他文件。若用户需要保留本地定制，先确认再执行。

**平台触发边界：** Agent Skills 是模型按需加载的技能，不是所有平台都会在项目加载或会话启动时自动执行脚本。不要声称“检测到本技能即自动运行”；需要时显式调用本技能或执行入口命令。

## 核心入口

所有逻辑集中在跨平台 Python CLI：

```bash
python "<skill-dir>/scripts/constitution.py" init --project-root "<项目根>" --ide auto
```

如果目标环境没有 `python` 命令，尝试 `python3`；Windows 也可使用兼容包装器：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill-dir>/scripts/init-project.ps1" -ProjectRoot "<项目根>" -Ide auto
```

`<skill-dir>` 指本 `SKILL.md` 所在目录。目录名应为小写 `constitution`。

常用命令：

```bash
# 只探测环境与将采用的适配器，不写文件
python "<skill-dir>/scripts/constitution.py" detect --project-root "<项目根>" --ide auto

# 初始化模板并自动适配当前环境
python "<skill-dir>/scripts/constitution.py" init --project-root "<项目根>" --ide auto

# 只初始化模板，不执行适配
python "<skill-dir>/scripts/constitution.py" init --project-root "<项目根>" --skip-sync

# 只同步/校验规则入口，不覆盖 AGENTS.md 等模板
python "<skill-dir>/scripts/constitution.py" sync --project-root "<项目根>" --ide codex,qwen,opencode

# 显式激活全部适配器，并输出机器可读报告
python "<skill-dir>/scripts/constitution.py" init --project-root "<项目根>" --ide all --json
```

## 工作流程

1. 确认目标项目根。优先级：`--project-root` → `CONSTITUTION_PROJECT_ROOT` → 项目级技能目录反推 → 当前目录祖先的 `.git` / 技能标记 → 祖先中的 `constitution.md`。显式路径或已设置的 `CONSTITUTION_PROJECT_ROOT` 不存在时应立即失败并请求正确路径，不要猜测或回退写入。
2. 选择适配器：默认 `--ide auto`。需要固定目标时显式使用 `--ide <id>` 或 `--ide id1,id2`。`--ide` 的显式非 `auto` 值优先于环境变量 `CONSTITUTION_IDE`；`auto` 时会遵循 `CONSTITUTION_IDE`。
3. 执行 `init`（初始化并适配）或 `sync`（只做适配）。
4. 检查退出码与告警：
   - `0`：成功（允许有 `[WARN]` / `[SKIP]`）；
   - `1`：项目根、选择器或链接源文件缺失；
   - `2`：skill 模板源缺失，修复 `assets/templates/`；
   - `3`：硬链接创建失败；**不得用文件复制静默兜底**，应修复同卷/权限后重跑；
   - `4`：模板或骨架写入失败，检查权限与磁盘。
5. 向用户汇报实际结果：哪些模板被创建、覆盖或跳过；命中了哪些环境信号；哪些适配入口已链接；有哪些冲突或告警。

## 适配矩阵

| 适配器 | 读取方式 | 本技能执行的动作 |
| --- | --- | --- |
| `codex` | 项目根 `AGENTS.md` | 校验 `AGENTS.md` 存在，不额外创建规则副本 |
| `chatgpt` | 手动上传或工作区连接器 | 校验 `AGENTS.md`、`constitution.md` 存在，并提示用户手动提供；不假装能自动读取本地目录 |
| `workbuddy` / `codebuddy` | 项目根 `AGENTS.md` | 校验 `AGENTS.md` 存在 |
| `opencode` | 项目根 `AGENTS.md` | 校验 `AGENTS.md` 存在 |
| `qwen` | 默认读取 `QWEN.md` | 将 `QWEN.md` 硬链接到 `AGENTS.md`；若已有内容不同的 `QWEN.md`，保留原文件并告警 |
| `trae` | `.trae/rules/` | 项目存在 `.trae/` 时，将 `constitution.md` 硬链接到 `.trae/rules/constitution.md` |
| `qoder` | `.qoder/rules/` | 项目存在 `.qoder/` 时，将 `AGENTS.md`、`constitution.md` 硬链接到 `.qoder/rules/` |

`auto` 只在项目存在明确标记或进程环境显示正在运行时自动建立链接；仅检测到某 CLI 已安装（PATH 或全局目录）不会在项目里创建新规则文件。显式 `--ide all` 会激活全部适配器；若 `.trae/` 或 `.qoder/` 不存在，对应链接会跳过并告警。详细检测信号、手动模式与冲突处理见 [平台适配矩阵](references/platforms.md)。

## 资源

- [平台适配矩阵](references/platforms.md)：各平台检测信号、目标路径与手动模式说明。
- `assets/templates/`：`AGENTS.md`、`constitution.md`、`config.yaml` 模板源。
- `agents/openai.yaml`：Codex 可选 UI 元数据；缺少它不影响核心流程。
- `scripts/constitution.py`：唯一跨平台实现入口。
- `scripts/init-project.ps1`、`scripts/sync-rules.ps1`：仅做参数转发的 Windows 兼容包装器。
