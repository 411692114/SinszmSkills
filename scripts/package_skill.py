#!/usr/bin/env python3
"""Create upload-ready ZIP archives from canonical skill directories."""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

from skilllib import (
    ValidationResult,
    configure_utf8_stdio,
    discover_skills,
    validate_skill,
)

ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT / "skills"
DEFAULT_OUTPUT = ROOT / "dist"

EXCLUDED_NAMES = {
    ".DS_Store",
    ".git",
    ".gitattributes",
    ".gitignore",
    ".gitkeep",
    "Thumbs.db",
}
EXCLUDED_DIRS = {".git", "__pycache__", ".codex-plugin"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path)


def _should_exclude(relative_path: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in relative_path.parts[:-1]):
        return True
    if relative_path.name in EXCLUDED_NAMES:
        return True
    return relative_path.suffix in EXCLUDED_SUFFIXES


def resolve_target(raw: str) -> Path:
    candidate = Path(raw).expanduser()
    if candidate.is_absolute():
        options = [candidate]
    else:
        options = [Path.cwd() / candidate, SKILLS_ROOT / candidate]
    for option in options:
        resolved = option.resolve()
        if resolved.is_dir():
            return resolved
        if resolved.is_file() and resolved.name == "SKILL.md":
            return resolved.parent
    raise FileNotFoundError(f"找不到技能：{raw}")


def create_archive(
    skill_dir: Path,
    output_dir: Path = DEFAULT_OUTPUT,
    *,
    flat: bool = False,
) -> Path:
    skill_dir = Path(skill_dir).resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / f"{skill_dir.name}.zip"
    temp_path = output_dir / f".{skill_dir.name}.zip.tmp"

    files: list[tuple[Path, str]] = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(skill_dir)
        if _should_exclude(relative):
            continue
        relative_posix = relative.as_posix()
        arcname = relative_posix if flat else f"{skill_dir.name}/{relative_posix}"
        files.append((path, arcname))

    if not files:
        raise ValueError(f"技能目录中没有可打包的文件：{skill_dir}")

    try:
        with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for source, arcname in files:
                info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, source.read_bytes())
        if archive_path.exists():
            archive_path.unlink()
        temp_path.replace(archive_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    return archive_path


def package_skill(
    skill_dir: Path,
    output_dir: Path = DEFAULT_OUTPUT,
    *,
    flat: bool = False,
) -> Path:
    result = validate_skill(skill_dir)
    if not result.ok:
        details = "\n".join(f"- {error}" for error in result.errors)
        raise ValueError(f"技能校验未通过：{skill_dir}\n{details}")
    return create_archive(skill_dir, output_dir, flat=flat)


def _print_validation(result: ValidationResult) -> None:
    for error in result.errors:
        print(f"  ERROR: {error}", file=sys.stderr)
    for warning in result.warnings:
        print(f"  WARN:  {warning}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="将技能打包为 ZIP 导入包")
    parser.add_argument(
        "skills",
        nargs="*",
        help="技能名称、技能目录或 SKILL.md 的路径",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="打包 skills/ 下的全部技能",
    )
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUTPUT),
        help="输出目录；缺省为仓库的 dist/",
    )
    parser.add_argument(
        "--flat",
        action="store_true",
        help="把 SKILL.md 放到压缩包根目录，而不是 <skill-name>/ 下",
    )
    args = parser.parse_args(argv)

    if args.all and args.skills:
        parser.error("--all 与指定技能不能同时使用")
    if not args.all and not args.skills:
        parser.error("请指定技能，或使用 --all")

    output_dir = Path(args.out).expanduser()
    if args.all:
        targets = discover_skills(SKILLS_ROOT)
        if not targets:
            print("未发现可打包的技能。请在 skills/ 下创建技能。")
            return 0
    else:
        targets = []
        for raw in args.skills:
            try:
                targets.append(resolve_target(raw))
            except FileNotFoundError as exc:
                print(f"ERROR: {exc}", file=sys.stderr)
                return 1

    failed = 0
    for skill_dir in targets:
        result = validate_skill(skill_dir)
        if not result.ok:
            print(f"[FAIL] {skill_dir.name}")
            _print_validation(result)
            failed += 1
            continue
        if result.warnings:
            print(f"[WARN] {skill_dir.name}")
            _print_validation(result)
        archive_path = create_archive(skill_dir, output_dir, flat=args.flat)
        print(f"[OK]   {skill_dir.name} -> {_display_path(archive_path)}")

    if failed:
        print(f"\n{failed} 个技能未通过校验，未生成对应压缩包。", file=sys.stderr)
        return 1
    print(f"\n已生成 {len(targets)} 个压缩包。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
