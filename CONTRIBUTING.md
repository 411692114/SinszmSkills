# 贡献指南

## 新增技能

```bash
python scripts/new_skill.py my-skill \
  --description "说明技能解决的问题、触发场景和关键边界。"
```

按需传入 `--resources scripts,references,assets` 创建资源目录，然后编辑 `skills/my-skill/SKILL.md`。

脚手架会同时生成 `skills/my-skill/.codex-plugin/plugin.json`（Codex 插件清单）并刷新 `.agents/plugins/marketplace.json`（Codex 插件市场清单，新技能即成为一个可搜索的插件）。两者都是生成物，不要手工编辑；手工创建或修改技能后运行 `python scripts/sync_marketplace.py` 重新生成。

## 质量标准

1. **可发现**：`description` 清楚区分该技能与相似能力，不堆砌关键词。
2. **简洁**：`SKILL.md` 只保留目标、关键约束和真正需要的流程；大段细节移到 `references/`。
3. **可移植**：描述所需能力，不绑定某一个平台的工具名；存在平台差异时提供无该能力时的降级方式。
4. **可验证**：脚本无第三方依赖或明确声明依赖；修改后实际执行核心路径。
5. **自包含**：技能不依赖仓库外的个人文件；相对链接必须指向技能目录内存在的文件。

## 提交前检查

```bash
python scripts/validate_skills.py
python -m unittest discover -s tests -v
```

`validate_skills.py` 默认还会检查 Codex 插件市场清单（`.agents/plugins/marketplace.json` 与各技能的 `.codex-plugin/plugin.json`）是否与 `skills/` 同步；不同步时按提示运行 `python scripts/sync_marketplace.py`。

如需平台导入包：

```bash
python scripts/package_skill.py my-skill
```

`dist/` 默认是生成物，不提交到版本库。维护者明确纳入发布的 ZIP（当前为 `dist/constitution.zip`）可以提交，但必须用 `package_skill.py` 重新生成，并确保与 `skills/` 同步。若技能只支持部分平台，请在 `docs/platform-compatibility.md` 中补充说明。
