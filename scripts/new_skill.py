#!/usr/bin/env python3
"""Create a new skill from the repository template."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from skilllib import (
    DESCRIPTION_MAX_LENGTH,
    TEMPLATE_PLACEHOLDERS,
    configure_utf8_stdio,
    validate_skill,
    validate_skill_name,
)
from sync_marketplace import sync_repository, write_plugin_manifest

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKILLS_ROOT = ROOT / "skills"
TEMPLATE_PATH = ROOT / "templates" / "skill" / "SKILL.md"
ALLOWED_RESOURCES = ("scripts", "references", "assets")


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _parse_resources(raw: str | None) -> list[str]:
    if not raw:
        return []
    resources: list[str] = []
    for item in raw.split(","):
        name = item.strip()
        if not name:
            continue
        if name not in ALLOWED_RESOURCES:
            allowed = ", ".join(ALLOWED_RESOURCES)
            raise ValueError(f"不支持的资源目录 `{name}`；可选值：{allowed}")
        if name not in resources:
            resources.append(name)
    return resources


def create_skill(
    target_root: Path,
    name: str,
    description: str,
    *,
    title: str | None = None,
    resources: list[str] | tuple[str, ...] = (),
) -> Path:
    name_errors = validate_skill_name(name)
    if name_errors:
        raise ValueError("；".join(name_errors))

    description = description.strip()
    if not description:
        raise ValueError("description 不能为空")
    if len(description) > DESCRIPTION_MAX_LENGTH:
        raise ValueError(f"description 不能超过 {DESCRIPTION_MAX_LENGTH} 个字符")

    for resource in resources:
        if resource not in ALLOWED_RESOURCES:
            raise ValueError(f"不支持的资源目录：{resource}")

    skill_dir = Path(target_root) / name
    if skill_dir.exists():
        raise FileExistsError(f"技能目录已存在：{skill_dir}")

    if not TEMPLATE_PATH.is_file():
        raise FileNotFoundError(f"缺少技能模板：{TEMPLATE_PATH}")

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    skill_title = (title or " ".join(part.capitalize() for part in name.split("-"))).strip()
    if not skill_title:
        raise ValueError("title 不能为空")

    content = template
    replacements = {
        "{{SKILL_NAME}}": name,
        "{{SKILL_TITLE}}": skill_title,
        "{{DESCRIPTION}}": json.dumps(description, ensure_ascii=False),
    }
    for placeholder, value in replacements.items():
        content = content.replace(placeholder, value)

    leftover = [token for token in TEMPLATE_PLACEHOLDERS if token in content]
    if leftover:
        raise ValueError("模板中有未替换的占位符：" + "、".join(leftover))

    skill_dir.mkdir(parents=True, exist_ok=False)
    skill_file = skill_dir / "SKILL.md"
    with skill_file.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)

    for resource in resources:
        resource_dir = skill_dir / resource
        resource_dir.mkdir(exist_ok=True)
        with (resource_dir / ".gitkeep").open("w", encoding="utf-8", newline="\n"):
            pass

    # 技能目录同时是 Codex 插件根目录：写好该技能的插件清单。
    write_plugin_manifest(skill_dir)

    return skill_dir


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="从模板创建新的 Agent Skill")
    parser.add_argument("name", help="技能名称（小写字母、数字和连字符）")
    parser.add_argument(
        "--description",
        "-d",
        required=True,
        help="技能做什么、何时适用；将成为 frontmatter 的 description",
    )
    parser.add_argument("--title", help="Markdown 标题；缺省由技能名推导")
    parser.add_argument(
        "--resources",
        default="",
        help="要创建的资源目录，逗号分隔：scripts,references,assets",
    )
    parser.add_argument(
        "--path",
        default=str(DEFAULT_SKILLS_ROOT),
        help="技能根目录；缺省为仓库的 skills/",
    )
    args = parser.parse_args(argv)

    try:
        resources = _parse_resources(args.resources)
        skill_dir = create_skill(
            Path(args.path).expanduser(),
            args.name,
            args.description,
            title=args.title,
            resources=resources,
        )
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print(f"创建失败：{exc}", file=sys.stderr)
        return 1

    result = validate_skill(skill_dir)
    print(f"已创建技能：{_display_path(skill_dir)}")
    if resources:
        print("已创建资源目录：" + "、".join(resources))
    if not result.ok:
        print("新技能校验失败：", file=sys.stderr)
        for error in result.errors:
            print(f"  ERROR: {error}", file=sys.stderr)
        return 1

    print("校验结果：通过")
    if Path(args.path).expanduser().resolve() == DEFAULT_SKILLS_ROOT.resolve():
        synced = sync_repository(ROOT)
        print("已同步 Codex 插件市场清单：新技能已成为市场里的独立插件")
        for path in synced["written"]:
            print(f"  已更新：{path.as_posix()}")
    print(f"下一步：编辑 {_display_path(skill_dir / 'SKILL.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
