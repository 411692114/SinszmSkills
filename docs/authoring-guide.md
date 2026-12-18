# 技能编写指南

## 技能包结构

```text
skills/my-skill/
├─ SKILL.md          # 必需：发现元数据与主流程
├─ scripts/          # 可选：可重复执行的脚本
├─ references/       # 可选：按需读取的详细资料
├─ assets/           # 可选：模板、图片、样例等资源
└─ agents/           # 可选：平台专属 UI/调用元数据
```

没有实际资源时不要创建空目录。脚本创建资源目录时会放入 `.gitkeep`，打包时会自动忽略它。

## `SKILL.md` 规范

### Frontmatter

最小示例：

```yaml
---
name: pdf-table-extractor
description: 从 PDF 中提取并重建表格，适用于需要保留行列结构的场景；不用于普通文本摘要。
---
```

约束：

- `name`：小写字母、数字和单个连字符；1–64 字符；必须与目录名完全一致。
- `description`：非空且不超过 1024 字符。写清楚能力、适用时机，以及容易误触发的排除边界。
- 标准可选字段：`license`、`compatibility`（不超过 500 字符）、`metadata`、`allowed-tools`。
- 不要在 frontmatter 中依赖非通用字段；平台特有字段只能作为可选增强。

### 正文

正文只写会改变执行决策的内容：

- **目标**：要交付什么结果，以及明确不做什么。
- **必要约束**：权限边界、输入要求、输出格式、停止条件。
- **工作流程**：仅当顺序或步骤真正影响正确性时给出；开放任务只写决策准则。
- **资源索引**：用相对链接说明何时读取哪个参考或运行哪个脚本。

避免写通用套话、重复系统策略、把所有边界情况都变成硬性规则，或直接复制长文档到 `SKILL.md`。入口文件建议控制在 500 行以内。

## 渐进披露

- `SKILL.md`：所有任务都需要的核心上下文。
- `references/`：只在特定模式、复杂规则或大量示例下才需要的资料。
- `scripts/`：重复编写容易出现偏差的确定性逻辑。
- `assets/`：会被复制、插入或作为生成输入的文件。

所有本地引用使用技能目录内的相对路径，例如 `[输出规范](references/output-format.md)`。校验器会检查相对链接是否存在并阻止路径逃逸。

## 跨平台写法

1. 用能力描述工具，例如“使用可用的网页检索能力”，不要写死某平台的专属工具名。
2. 平台能力缺失时，给出可执行的替代方案或明确停止条件。
3. 脚本优先只用 Python 标准库，避免仅适用于一种 shell 的命令；必须依赖外部工具时，在正文中说明前置条件和检查方式。
4. 不写个人绝对路径、机器名、凭据或依赖本机缓存的文件。
5. 平台通用行为放在正文；某个平台独有的 UI 元数据放到 `agents/` 或适配层。

## 描述示例

好的描述同时回答“做什么”和“何时使用”：

> `description: 审查并重构 SQL 查询的执行计划与索引使用，适用于明确需要优化查询性能的请求；不用于一般 SQL 语法纠错。`

较差描述只给出宽泛领域，容易误触发：

> `description: 数据库助手。`

## 本地命令

```bash
# 创建技能（description 是必需参数）
python scripts/new_skill.py my-skill --description "..."

# 校验指定技能或整个目录
python scripts/validate_skills.py skills/my-skill
python scripts/validate_skills.py

# 将警告也视为失败（适合严格检查）
python scripts/validate_skills.py --strict

# 生成压缩包
python scripts/package_skill.py my-skill
python scripts/package_skill.py my-skill --flat
```
