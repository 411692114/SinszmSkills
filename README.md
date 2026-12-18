# SinszmSkills

面向 Codex、ChatGPT、WorkBuddy、Trae、Qwen Code、OpenCode 等智能体平台的跨平台 Agent Skills 技能库。

本仓库以 Agent Skills 开放格式为基础：每个技能是一个包含 `SKILL.md` 的独立目录，并可按需附带 `scripts/`、`references/`、`assets/` 和平台可选的 `agents/` 元数据。技能只维护一份源码，平台导入包与适配逻辑由工具链生成或隔离管理。

## 设计原则

- **单一事实来源**：所有可发布技能都位于 `skills/<skill-name>/`，不维护多份平台副本。
- **标准优先**：`SKILL.md` 的 YAML frontmatter 使用通用 `name`、`description` 等核心字段，正文使用 Markdown。
- **渐进披露**：入口只保留目标、约束和必要流程；长资料与确定性逻辑分别放入 `references/` 与 `scripts/`。
- **平台解耦**：技能描述所需能力而不是某一个平台的专属工具名；平台特有扩展必须可选。
- **可验证**：用零依赖脚本统一完成脚手架、校验和 ZIP 打包，并由 CI 持续检查。

## 项目结构

```text
.
├─ .agents/plugins/
│  └─ marketplace.json           # Codex 插件市场清单（生成物：每个技能一个插件）
├─ skills/                       # 唯一源码目录：一个子目录即一个可发布技能
│  └─ README.md                  # 目录约定，会校验时被忽略
├─ templates/
│  └─ skill/SKILL.md             # 新技能模板，不属于可发布技能
├─ scripts/
│  ├─ skilllib.py                # 共享解析与校验逻辑
│  ├─ new_skill.py               # 创建技能脚手架
│  ├─ validate_skills.py         # 校验技能包与 Codex 市场清单
│  ├─ sync_marketplace.py        # 从 skills/ 生成 Codex 插件市场清单
│  └─ package_skill.py           # 生成平台导入用 ZIP
├─ docs/
│  ├─ architecture.md            # 架构与演进边界
│  ├─ authoring-guide.md         # 技能编写规范
│  └─ platform-compatibility.md  # 跨平台约定与接入方式
├─ tests/                        # 工具链测试
├─ .github/workflows/ci.yml      # 自动校验
├─ AGENTS.md                     # 仓库内智能体协作约定
└─ CONTRIBUTING.md               # 贡献流程
```

## 当前内置技能

| 技能 | 用途 | 入口 |
| --- | --- | --- |
| [`constitution`](skills/constitution/SKILL.md) | 初始化项目宪法、协作规范与 OpenSpec 配置，并为 Codex、ChatGPT、WorkBuddy、CodeBuddy、Trae、Qoder、Qwen Code、OpenCode 等环境适配规则读取入口 | `skills/constitution/scripts/constitution.py` |

`constitution` 同时提供 `detect`（只探测环境）、`sync`（只同步入口）和 `init`（初始化并适配）三个子命令；详细平台矩阵见 [skills/constitution/references/platforms.md](skills/constitution/references/platforms.md)。

## 快速开始

需要 Python 3.10+，工具脚本只使用标准库。

```bash
# 1. 创建一个能通过校验的技能
python scripts/new_skill.py my-skill \
  --description "说明这个技能做什么、何时适用，以及必要时不适用的边界。"

# 2. 校验全部技能
python scripts/validate_skills.py

# 3. 运行工具链测试
python -m unittest discover -s tests -v

# 4. 为平台导入生成 ZIP（输出到 dist/）
python scripts/package_skill.py my-skill
```

创建资源目录：

```bash
python scripts/new_skill.py my-skill \
  --description "..." \
  --resources scripts,references,assets
```

一次打包全部技能：

```bash
python scripts/package_skill.py --all
```

## 在 Codex 中作为插件市场使用

仓库根目录就是一份 Codex 插件市场：`skills/` 下的**每个技能各自登记为一个独立插件**，可以单独搜索、安装和卸载；插件根目录就是技能目录 `skills/<name>/` 本身，技能依然只有一份源码。

- `.agents/plugins/marketplace.json`：市场清单，市场名 `sinszmskills`，每个技能对应一条插件记录；
- `skills/<name>/.codex-plugin/plugin.json`：该技能的 Codex 插件清单，`skills` 写成 `./.`（插件根目录自身即技能目录）；
- 两者都是生成物，由 `scripts/sync_marketplace.py` 从 `skills/` 生成，不要手改。

```bash
# 添加市场：Git 源（仓库需已推送本清单）或本地克隆路径
codex plugin marketplace add 411692114/SinszmSkills --ref main
codex plugin marketplace add <本地仓库路径>

# 浏览、搜索市场里的插件
codex plugin list --available

# 安装插件；随后技能以 <plugin>:<skill> 出现在 Codex 技能列表（当前为 constitution:constitution）
codex plugin add constitution@sinszmskills
```

插件卡片的信息直接取自技能自身：`version` 取 `SKILL.md` 的 `metadata.version`（缺省 `0.1.0`），显示名取 `metadata.display-name` / `display-name-en`（缺省由目录名推导），描述取 frontmatter 的 `description`，图标取 `assets/icon.*`。

新增或修改技能后刷新市场：

```bash
python scripts/new_skill.py my-skill --description "..."   # 自动写入插件清单并刷新市场清单
python scripts/sync_marketplace.py                          # 手工修改技能后重新生成
python scripts/sync_marketplace.py --check                  # 只校验是否同步（validate_skills.py 也会检查）
```

然后重新安装对应插件即可刷新已安装副本：`codex plugin add my-skill@sinszmskills`（Git 市场可先执行 `codex plugin marketplace upgrade`）。卸载：`codex plugin remove my-skill@sinszmskills`、`codex plugin marketplace remove sinszmskills`。

> Codex 会递归扫描插件目录，因此技能子目录（如 `references/`）内不要再放名为 `SKILL.md` 的文件，否则会被当成另一个技能；`validate_skills.py` 会把这种情况判为错误。

## 跨平台交付

核心交付物始终是 `skills/<skill-name>/` 目录本身：

1. 支持项目级或用户级技能发现目录的平台，可直接复制该技能目录到目标位置。
2. 通过界面上传技能的平台，使用 `package_skill.py` 生成的 ZIP，或按平台要求选择技能目录。
3. 仅当平台需要字段转换或目录重组时，才新增 `adapters/<platform>/`；适配器属于生成层，不反向修改 `skills/`。

仓库当前保留发布包 `dist/constitution.zip`，便于直接下载或上传；它由 `package_skill.py` 从 `skills/constitution/` 生成，修改技能后应重新打包。

具体发布方式、可移植性边界和接入注意事项见 [docs/platform-compatibility.md](docs/platform-compatibility.md)。

## 开发约束

- 技能目录保持扁平，目录名与 frontmatter 的 `name` 完全一致。
- `.agents/plugins/marketplace.json` 与 `skills/<name>/.codex-plugin/plugin.json` 是 Codex 插件市场清单，由 `scripts/sync_marketplace.py` 生成，不要手工编辑；新增或修改技能后重新生成并提交。
- 默认不提交 `dist/` 生成物、密钥、个人绝对路径或本机平台安装副本；当前明确纳入发布的 `dist/constitution.zip` 是例外，修改技能后必须重新生成并同步提交。
- 修改技能后运行校验与测试；修改脚本后同时补充或更新 `tests/`。
- 仓库协作约定见 [AGENTS.md](AGENTS.md)，贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
