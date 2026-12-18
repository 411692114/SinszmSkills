#!/usr/bin/env python3
"""从 skills/ 生成 Codex 插件市场清单。

每个技能目录 `skills/<name>/` 同时就是一个 Codex 插件根目录，
插件清单写在 `skills/<name>/.codex-plugin/plugin.json`，
市场清单写在 `.agents/plugins/marketplace.json`。

技能仍然只有 skills/ 一份源码：清单是生成物，不复制技能内容。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from skilllib import configure_utf8_stdio, discover_skills, parse_frontmatter

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKILLS_ROOT = ROOT / "skills"

MARKETPLACE_NAME = "sinszmskills"
MARKETPLACE_DISPLAY_NAME = "SinszmSkills"
DEFAULT_VERSION = "0.1.0"
SHORT_DESCRIPTION_MAX_LENGTH = 120
AUTHOR_NAME = "Sinszm"
AUTHOR_URL = "https://github.com/411692114"
REPOSITORY_URL = "https://github.com/411692114/SinszmSkills"
HOMEPAGE_URL = REPOSITORY_URL

MARKETPLACE_FILE = Path(".agents/plugins/marketplace.json")
PLUGIN_MANIFEST_FILE = Path(".codex-plugin/plugin.json")

# Codex 从插件的 skills 路径开始递归查找技能。插件根目录本身就是技能目录时，
# "./" 找不到根级 SKILL.md，必须用 "./." 才会把插件根目录自身当作技能根。
# 副作用是递归扫描：技能目录内不能再出现嵌套的 SKILL.md（check_repository 会报错）。
CODEX_SKILLS_FIELD = "./."

ICON_FILENAMES = ("icon.png", "icon.jpg", "icon.jpeg", "icon.svg", "icon.webp")
ICON_DIRECTORY = "assets"
SYNC_COMMAND = "python scripts/sync_marketplace.py"


def _clean_scalar(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return text.strip()


def read_metadata(skill_md_text: str) -> dict[str, str]:
    """读取 frontmatter 中 `metadata:` 下的一层键值，供 Codex 清单取版本/显示名。"""

    lines = skill_md_text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    metadata: dict[str, str] = {}
    inside_metadata = False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            inside_metadata = line.split(":", 1)[0].strip() == "metadata"
            continue
        if not inside_metadata:
            continue
        key, separator, value = line.strip().partition(":")
        if separator:
            metadata[key.strip()] = _clean_scalar(value)
    return metadata


def _short_description(description: str) -> str:
    text = " ".join(description.split())
    if len(text) <= SHORT_DESCRIPTION_MAX_LENGTH:
        return text
    return text[: SHORT_DESCRIPTION_MAX_LENGTH - 1].rstrip() + "…"


def _display_name(skill_name: str, metadata: dict[str, str]) -> str:
    for key in ("display-name", "display-name-en"):
        value = metadata.get(key, "").strip()
        if value:
            return value
    return " ".join(part.capitalize() for part in skill_name.split("-"))


def _icon_path(skill_dir: Path) -> str | None:
    for filename in ICON_FILENAMES:
        if (skill_dir / ICON_DIRECTORY / filename).is_file():
            return f"./{ICON_DIRECTORY}/{filename}"
    return None


def build_plugin_manifest(skill_dir: Path | str) -> dict:
    """把单个技能目录翻译成 Codex 插件清单。"""

    skill_path = Path(skill_dir)
    text = (skill_path / "SKILL.md").read_text(encoding="utf-8-sig")
    fields, _body, _errors = parse_frontmatter(text)
    metadata = read_metadata(text)

    name = skill_path.name
    description = fields.get("description", "").strip()
    interface: dict[str, object] = {
        "displayName": _display_name(name, metadata),
        "shortDescription": _short_description(description),
        "longDescription": description,
        "developerName": AUTHOR_NAME,
        "category": "Productivity",
        "capabilities": [],
        "websiteURL": REPOSITORY_URL,
    }
    icon = _icon_path(skill_path)
    if icon:
        interface["composerIcon"] = icon
        interface["logo"] = icon

    return {
        "name": name,
        "version": metadata.get("version") or DEFAULT_VERSION,
        "description": description,
        "author": {"name": AUTHOR_NAME, "url": AUTHOR_URL},
        "homepage": HOMEPAGE_URL,
        "repository": REPOSITORY_URL,
        "skills": CODEX_SKILLS_FIELD,
        "interface": interface,
    }


def build_marketplace(skill_dirs: list[Path]) -> dict:
    """生成市场清单；每个技能一个插件条目。"""

    plugins: list[dict] = []
    for skill_dir in skill_dirs:
        manifest = build_plugin_manifest(skill_dir)
        plugins.append(
            {
                "name": manifest["name"],
                "source": {"source": "local", "path": f"./skills/{skill_dir.name}"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": manifest["interface"]["category"],
                "interface": {"displayName": manifest["interface"]["displayName"]},
            }
        )
    return {
        "name": MARKETPLACE_NAME,
        "interface": {"displayName": MARKETPLACE_DISPLAY_NAME},
        "plugins": plugins,
    }


def render_json(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def expected_documents(repo_root: Path | str) -> dict[Path, str]:
    """返回 {绝对路径: 期望文件内容}：市场清单 + 每个技能的插件清单。"""

    root = Path(repo_root)
    skill_dirs = discover_skills(root / "skills")
    documents: dict[Path, str] = {}
    for skill_dir in skill_dirs:
        documents[skill_dir / PLUGIN_MANIFEST_FILE] = render_json(
            build_plugin_manifest(skill_dir)
        )
    documents[root / MARKETPLACE_FILE] = render_json(build_marketplace(skill_dirs))
    return documents


def write_plugin_manifest(skill_dir: Path | str) -> Path:
    """只写某个技能的 `.codex-plugin/plugin.json`（new_skill 脚手架会调用）。"""

    skill_path = Path(skill_dir)
    manifest_path = skill_path / PLUGIN_MANIFEST_FILE
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_json(build_plugin_manifest(skill_path)))
    return manifest_path


def sync_repository(repo_root: Path | str = ROOT) -> dict[str, list[Path]]:
    """重新生成市场清单与全部插件清单，返回写入/未变动的文件列表。"""

    root = Path(repo_root)
    written: list[Path] = []
    unchanged: list[Path] = []
    for path, content in expected_documents(root).items():
        relative = path.relative_to(root).as_posix()
        existing = path.read_text(encoding="utf-8") if path.is_file() else None
        if existing == content:
            unchanged.append(Path(relative))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        written.append(Path(relative))
    return {"written": written, "unchanged": unchanged}


def check_repository(repo_root: Path | str = ROOT) -> list[str]:
    """校验市场清单是否与 skills/ 同步；返回问题列表，空列表表示通过。"""

    root = Path(repo_root)
    skill_dirs = discover_skills(root / "skills")
    problems: list[str] = []
    if not skill_dirs:
        problems.append("skills/ 下没有可发布的技能")

    for path, content in expected_documents(root).items():
        relative = path.relative_to(root).as_posix()
        if not path.is_file():
            problems.append(f"缺少生成文件 {relative}；请运行 {SYNC_COMMAND}")
        elif path.read_text(encoding="utf-8") != content:
            problems.append(f"{relative} 与 skills/ 不同步；请运行 {SYNC_COMMAND}")

    for skill_dir in skill_dirs:
        for nested in sorted(skill_dir.rglob("SKILL.md")):
            if nested == skill_dir / "SKILL.md":
                continue
            problems.append(
                f"{skill_dir.name} 内存在嵌套的 SKILL.md："
                f"{nested.relative_to(skill_dir).as_posix()}；"
                "Codex 插件会递归扫描并把每个 SKILL.md 当成独立技能，请重命名该文件"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="从 skills/ 生成或校验 Codex 插件市场清单"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="只校验清单是否与 skills/ 同步，不写文件",
    )
    args = parser.parse_args(argv)

    if args.check:
        problems = check_repository(ROOT)
        if problems:
            print("[FAIL] Codex 插件市场清单")
            for problem in problems:
                print(f"  ERROR: {problem}")
            return 1
        print("[OK] Codex 插件市场清单与 skills/ 同步")
        return 0

    result = sync_repository(ROOT)
    for path in result["written"]:
        print(f"已更新：{path.as_posix()}")
    for path in result["unchanged"]:
        print(f"无变化：{path.as_posix()}")

    skill_dirs = discover_skills(DEFAULT_SKILLS_ROOT)
    names = "、".join(skill_dir.name for skill_dir in skill_dirs) or "（无）"
    print(f"市场 {MARKETPLACE_NAME} 当前包含 {len(skill_dirs)} 个插件：{names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
