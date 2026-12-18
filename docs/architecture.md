# 架构说明

## 目标

让技能内容只写一次，并能稳定分发到不同智能体平台，同时把平台差异限制在可替换的外围层。

非目标：

- 不在仓库中维护各平台的技能副本。
- 不在技能核心 workflow 中依赖某个平台独有的工具名。
- 不为尚无真实需求的平台预建空适配目录。

## 分层

```text
templates/          authoring scaffold
      │
      ▼
skills/             canonical Agent Skill packages  ──►  validate_skills.py
                                                          │
                                                          ├──► package_skill.py ──► dist/*.zip
                                                          │
                                                          └──► adapters/<platform>/（按需增加）
```

### 1. 技能源码层：`skills/`

- 每个一级子目录是一个技能，入口固定为 `SKILL.md`。
- 可选目录职责固定：`scripts/` 放确定性脚本，`references/` 放按需读取的细节，`assets/` 放输出所需素材，`agents/` 放平台可选元数据。
- 不按类别嵌套，因为多数平台只扫描一层技能目录，而且目录名需要与 `name` 一致。

### 2. 编写支撑层：`templates/` 与 `scripts/`

- `templates/` 只服务新技能创建，校验器不会把它当成技能。
- `scripts/skilllib.py` 提供 frontmatter 解析、命名规则、相对链接与包结构校验。
- 工具链只依赖 Python 标准库，便于在 Windows、macOS、Linux 与 CI 中运行。

### 3. 分发层：`dist/` 与未来的 `adapters/`

- `dist/` 默认是可丢弃的构建产物，不提交到 Git；被维护者明确纳入仓库发布的产物（当前为 `dist/constitution.zip`）是例外，必须由 `package_skill.py` 重新生成并与 `skills/` 保持同步。
- ZIP 打包默认保留技能顶层目录；如目标平台要求 `SKILL.md` 位于压缩包根目录，可使用 `--flat`。
- 若某个平台需要特殊的 manifest、字段映射或目录结构，新增 `adapters/<platform>/`，并让适配器读取 `skills/<name>/` 后生成平台产物。
- 平台差异不应回灌到核心技能。只有“缺失该平台能力时如何降级”的必要提示可以留在技能正文中。
- Codex 插件市场清单同样属于生成层：`scripts/sync_marketplace.py` 从 `skills/` 生成 `.agents/plugins/marketplace.json` 与每个技能的 `.codex-plugin/plugin.json`（每个技能一个插件，插件根目录即技能目录）。这些清单需要提交，并与 `skills/` 保持同步。

## 兼容性边界

属于通用核心、应当始终保持可移植的内容：

- `SKILL.md` 的 YAML frontmatter 与 Markdown 正文。
- 描述“需要什么能力”的说明，而不是绑定平台工具名的命令。
- UTF-8 文本、相对路径引用，以及可选的 `scripts/`、`references/`、`assets/` 目录。
- 标准 Agent Skills 核心 frontmatter 字段：`name`、`description`、`license`、`compatibility`、`metadata`、`allowed-tools`。

可能不通用、需要谨慎使用的内容：

- 平台特有的额外 frontmatter 字段。
- `agents/openai.yaml` 等平台专属元数据，以及依赖某个平台 UI 的行为。
- 依赖特定 shell、系统命令或第三方包的脚本。

这些扩展必须满足：缺少它们时，技能的核心流程仍能工作；否则应通过适配器处理，或在兼容性矩阵中明确标注仅支持的目标平台。

## 演进建议

1. 先持续积累可移植技能，保持校验与测试通过。
2. 出现首个真实平台差异时，再实现最小 `adapters/<platform>/` 和对应的打包命令。
3. 当技能数量增长后，可按主题拆分发布标签或独立技能包，但 `skills/` 仍保持单层发现结构。
4. 在宣布某个平台“已验证”前，至少完成一次真实安装或导入，并走通技能主流程。
