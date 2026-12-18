# 平台适配矩阵

`scripts/constitution.py` 使用一个共享实现维护所有适配器。核心规则文件只有一份：项目根的 `AGENTS.md`、`constitution.md` 和 `openspec/config.yaml`。其他位置只作为 Agent / Harness 的读取入口。

## 适配器行为

| ID | 模式 | 自动检测信号（任一命中） | 适配动作 |
| --- | --- | --- | --- |
| `codex` | 原生读取 | `CODEX_THREAD_ID`、`CODEX_SESSION_ID`、`CODEX_HOME`、`CODEX_CI`、PATH 中的 `codex`、项目 `.codex/`、`~/.codex/` | 仅校验项目根 `AGENTS.md` |
| `chatgpt` | 手动 | 自动模式不探测；需显式 `--ide chatgpt` 或 `--ide all` | 校验 `AGENTS.md` 与 `constitution.md`，提示上传、引用或通过工作区连接器提供 |
| `workbuddy` | 原生读取 | `WORKBUDDY_APP_VERSION`、`WORKBUDDY_LOCALE`、`CLIENT_INFO_PRODUCT_NAME=WorkBuddy`、PATH 中的 `workbuddy`、项目 `.workbuddy/`、`~/.workbuddy/` | 仅校验项目根 `AGENTS.md` |
| `codebuddy` | 原生读取 | `CODEBUDDY_*` 环境变量、PATH 中的 `codebuddy`、项目 `.codebuddy/`、`~/.codebuddy/` | 仅校验项目根 `AGENTS.md` |
| `qwen` | 规则入口硬链接 | `QWEN_CODE_SESSION_ID` / `QWEN_CODE_SESSION` 环境变量、PATH 中的 `qwen` / `qwen-code`、项目 `QWEN.md` 或 `.qwen/`、`~/.qwen/` | 将 `QWEN.md` 硬链接到 `AGENTS.md` |
| `opencode` | 原生读取 | `OPENCODE_*` 环境变量、PATH 中的 `opencode`、项目 `opencode.json` 或 `.opencode/`、`~/.opencode/`、`~/.config/opencode/` | 仅校验项目根 `AGENTS.md` |
| `trae` | 规则目录硬链接 | `TRAE_*` 环境变量、PATH 中的 `trae` / `trae-cn`、项目 `.trae/`、`~/.trae/`、`~/.trae-cn/` | 项目存在 `.trae/` 时，创建 `.trae/rules/constitution.md -> constitution.md` |
| `qoder` | 规则目录硬链接 | `QODER_*` 环境变量、PATH 中的 `qoder`、项目 `.qoder/`、`~/.qoder/` | 项目存在 `.qoder/` 时，创建 `.qoder/rules/AGENTS.md` 与 `.qoder/rules/constitution.md` 硬链接 |

## 自动模式与显式模式

- `--ide auto`：探测所有平台，但只选择并执行具有强信号（进程环境变量或项目内标记）的适配器；仅发现 CLI 安装在 PATH 或用户目录中时只在 `detection` 中报告，不会选中或修改项目。这样不会因为本机装过某个工具就污染每个项目。
- `--ide all`：显式激活全部适配器。`trae` / `qoder` 仍要求项目已有对应 `.trae/` / `.qoder/` 目录，否则跳过并告警；`qwen` 会尝试建立 `QWEN.md`；`chatgpt` 只报告手动步骤。

新项目尚无 `QWEN.md` / `.qwen/` 标记且运行环境没有暴露会话变量时，若确认当前工具是 Qwen Code，请显式使用 `--ide qwen`。
- `--ide codex,qwen,opencode`：按逗号分隔的 ID 显式选择。
- 选择优先级：显式非 `auto` 的 `--ide` → 环境变量 `CONSTITUTION_IDE` → `auto` 探测。

## Qwen 的 `QWEN.md` 冲突处理

Qwen Code 默认从 `QWEN.md` 读取项目上下文。适配器把 `QWEN.md` 做成 `AGENTS.md` 的硬链接，避免出现两份会分叉的规则。

处理规则：

1. `QWEN.md` 不存在：建立硬链接。
2. `QWEN.md` 已是指向 `AGENTS.md` 的硬链接：跳过。
3. `QWEN.md` 内容与 `AGENTS.md` 相同但只是副本：替换为硬链接。
4. `QWEN.md` 已存在且内容不同：**保留用户原文件并告警**，不自动覆盖。人工合并后移除 `QWEN.md` 并重跑 `sync` 即可建立硬链接。

## Trae 与 Qoder

- `trae`：仅链接 `constitution.md` 到 `.trae/rules/constitution.md`。如果项目没有 `.trae/`，脚本不会凭空创建 IDE 目录。
- `qoder`：链接 `AGENTS.md` 与 `constitution.md` 到 `.qoder/rules/` 同名文件。如果项目没有 `.qoder/`，同样跳过并告警。
- 这两类目标若已存在且内容不同，会按现有策略重建为硬链接；它们属于生成型规则入口，不应在其中保存独立定制。

## ChatGPT 与其他无本地文件系统环境

ChatGPT 网页/移动端无法自动扫描本地仓库。使用本技能初始化文件后，用户需要：

1. 上传或粘贴项目根的 `AGENTS.md` 与 `constitution.md`；或
2. 通过代码仓库/工作区连接器提供这两个文件；或
3. 在支持项目文件访问的运行环境中执行本技能并让工作区加载 `AGENTS.md`。

不要把 `chatgpt` 适配器报告为“已自动同步本地文件”。

## 机器可读报告

`detect --json` 与 `init --json` 输出稳定 JSON，便于其他工具调用：

```json
{
  "operation": "init",
  "project_root": "/path/to/project",
  "selected": ["codex"],
  "detection": [
    {
      "id": "codex",
      "mode": "native",
      "detected": true,
      "active": true,
      "signals": ["env:CODEX_THREAD_ID", "command:codex"],
      "selected": true
    }
  ],
  "adapters": [
    {"id": "codex", "status": "checked", "links": []}
  ],
  "warnings": [],
  "errors": [],
  "ok": true,
  "exit_code": 0
}
```

真实报告的 `signals` 可能包含多个证据；`adapters` 中的每个条目还会列出逐个链接的 `status`、`source`、`target` 和 `message`。`--json` 模式下标准输出只包含 JSON。

## 扩展新适配器

在 `scripts/constitution.py` 的 `ADAPTERS` 中新增 `AdapterSpec`，然后：

1. 为原生读取工具填写 `context_files`；
2. 为需要额外入口的工具填写 `LinkRule`；
3. 配置环境变量、命令、项目标记与用户目录标记；
4. 在测试中覆盖显式选择、自动探测与幂等行为；
5. 更新本表与 `SKILL.md` 的适配矩阵。
