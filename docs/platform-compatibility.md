# 跨平台兼容性

## 统一交付模型

本仓库不按平台维护多份技能源码。`skills/<name>/` 是唯一事实来源，各平台接入分为三类：

| 交付方式 | 适用场景 | 本仓库对应操作 |
| --- | --- | --- |
| 标准技能目录 | 平台支持 Agent Skills 目录发现 | 复制整个 `skills/<name>/` 到平台的项目级或用户级技能目录 |
| 客户端导入 | 平台通过 UI 导入目录或 ZIP | 使用 `package_skill.py` 生成 ZIP，或在界面中选择技能目录 |
| 平台适配器 | 平台需要专属 manifest、字段映射或目录结构 | 在 `adapters/<platform>/` 中读取标准技能并生成产物 |

平台目录、入口名称与导入限制可能随客户端版本变化，因此仓库不把这些路径写死在技能源码里；正式发布到某平台前，以该平台当前文档和一次真实导入结果为准。

## 已知支持策略

| 平台 | 核心格式 | 建议接入方式 | 注意事项 |
| --- | --- | --- | --- |
| Codex | Agent Skills：`SKILL.md` + 可选资源与 `agents/openai.yaml` | 通过仓库根目录的 Codex 插件市场安装（每个技能一个插件，见 README），或复制技能目录到项目级/用户级技能目录 | 插件清单 `.codex-plugin/plugin.json` 由 `sync_marketplace.py` 生成；`agents/openai.yaml` 属于可选增强，不要让核心流程依赖它 |
| ChatGPT | Agent Skills / 技能包 | 通过技能管理界面上传或创建，必要时先打包 ZIP | 上传入口与 ZIP 目录层级要求可能随版本变化，导入后检查 `SKILL.md` 是否位于技能根目录 |
| WorkBuddy | `SKILL.md` 技能目录，客户端支持导入 | 项目/用户技能目录或客户端导入 | 以当前客户端允许的目录结构和导入方式为准 |
| Trae | Agent Skills 技能目录 | 项目/用户技能目录或 IDE 技能管理入口 | 不同版本的技能管理入口可能变化，导入后确认技能可被检索 |
| Qwen Code | Agent Skills 兼容目录 | 对应技能目录或项目级通用技能目录 | 若使用命令行参数白名单，确保所需工具已允许 |
| OpenCode | Agent Skills 兼容目录 | 对应技能目录或项目级通用技能目录 | 可通过配置文件控制是否启用技能，导入后确认配置生效 |

## 示例：Constitution 的运行时适配

[`skills/constitution`](../skills/constitution/SKILL.md) 示范了“技能源码 + 运行时环境适配器”的组合：

- 单一跨平台入口：`scripts/constitution.py`，只依赖 Python 标准库；
- Windows 兼容包装器：`scripts/init-project.ps1`、`scripts/sync-rules.ps1`，只转发到 Python 入口；
- 平台探测与规则入口适配内置在技能中，详见 [平台适配矩阵](../skills/constitution/references/platforms.md)；
- `--json` 输出可用于其他 Harness 或自动化脚本读取探测、同步结果。

这类运行时适配器与仓库构建层的 `adapters/<platform>/` 不同：前者面向目标项目内的规则文件同步，后者面向发布产物的格式转换。

## 可移植性检查清单

- [ ] `SKILL.md` 使用 UTF-8，frontmatter 只依赖 `name` 与 `description` 即可完成发现。
- [ ] 未把某个平台专属工具名写成唯一执行路径。
- [ ] 所有本地引用都在技能目录内，使用相对路径。
- [ ] 脚本要么只使用标准库，要么在技能正文中说明依赖与检查方法。
- [ ] 平台扩展字段和 `agents/` 元数据是可选增强。
- [ ] 至少在目标平台上完成一次真实导入，并走通技能主流程。

## 新增平台适配器

只有出现真实差异时才增加适配器，建议结构如下：

```text
adapters/
└─ <platform>/
   ├─ README.md       # 读取哪些标准字段、生成什么、限制是什么
   └─ build.py        # 从 skills/ 读取并输出到 dist/<platform>/
```

适配器原则：

1. **只读源技能**：不得原地修改 `skills/`。
2. **产物默认不提交**：输出写入 `dist/`；只有维护者明确纳入仓库发布的产物才作为例外提交，并需与源技能保持同步。
3. **保留核心语义**：字段转换不能改变技能目标、权限边界或安全约束。
4. **可验证**：适配器应有最小测试，并在文档中记录已验证的平台版本或日期。
