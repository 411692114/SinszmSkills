# 技能目录

这里是仓库中所有可发布技能的唯一源码目录。

约定：

- 每个技能占一个顶层目录，目录名与 `SKILL.md` 中的 `name` 完全一致。
- 每个技能目录必须包含 `SKILL.md`。
- 可选的 `scripts/`、`references/`、`assets/`、`agents/` 按实际需要创建，不创建空目录。
- 技能目录保持扁平，不再按分类嵌套，以兼容各平台的技能发现机制。
- 本 README 不是技能包，校验脚本会忽略它。


## 当前技能

| 技能 | 说明 |
| --- | --- |
| [`constitution`](constitution/SKILL.md) | 项目治理模板初始化与 Agent/Harness 规则入口适配 |

创建新技能：

```bash
python scripts/new_skill.py my-skill --description "说明技能能力以及适用场景。"
```
