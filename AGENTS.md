# Repository Guidelines

本仓库是跨平台 Agent Skills 技能库。与用户沟通时使用中文。

## 核心约定

- `skills/` 是唯一事实来源。每个技能一个顶层目录，目录名必须等于 `SKILL.md` frontmatter 中的 `name`。
- 不要把完整技能复制到平台专用目录，也不要提交本机安装副本；`dist/` 默认是生成物，只有维护者明确纳入发布的 ZIP（当前为 `dist/constitution.zip`）可以提交，并且必须由 `package_skill.py` 重新生成、与 `skills/` 保持同步。
- `.agents/plugins/marketplace.json` 与 `skills/<name>/.codex-plugin/plugin.json` 是 Codex 插件市场清单（每个技能一个插件），由 `scripts/sync_marketplace.py` 从 `skills/` 生成，不要手改；新增或修改技能后重新生成并提交。
- `templates/` 只用于脚手架，不是可发布技能。
- 技能内容保持平台无关；平台特有配置必须可选，并且不能阻断核心流程。
- 只有当某个平台确实需要格式转换时，才新增 `adapters/<platform>/`；适配器不得反向成为技能内容的来源。
- 优先使用已有脚本；不要为单个示例在技能中堆叠平台专用规则。

## 编写技能

- `SKILL.md` 只写会改变智能体行为与结果质量的说明；删除通用套话。
- `description` 同时说明“做什么”和“何时适用”，必要时补充不适用边界。
- 详细流程、模式说明或长资料放入 `references/`，由 `SKILL.md` 按需引用。
- 可重复且容易出错的逻辑放入 `scripts/`；能用标准库解决时不要引入依赖。
- 不提交密钥、个人路径、机器专属配置或无法再分发的二进制文件。
- 技能目录内（根 `SKILL.md` 之外）不要放嵌套的 `SKILL.md`：Codex 插件会递归扫描，把它当成另一个技能。

## 修改后的验证

至少运行：

```bash
python scripts/validate_skills.py
python -m unittest discover -s tests -v
```

新增或修改技能后，还应实际走一遍该技能描述的核心流程，确认资源引用和脚本可执行。
