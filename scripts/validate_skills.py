#!/usr/bin/env python3
"""Validate one or more Agent Skill packages."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skilllib import (
    ValidationResult,
    configure_utf8_stdio,
    discover_skills,
    validate_skill,
)
from sync_marketplace import check_repository

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKILLS_ROOT = ROOT / "skills"


def collect_targets(raw_paths: list[str]) -> tuple[list[Path], list[str]]:
    targets = raw_paths or [str(DEFAULT_SKILLS_ROOT)]
    skill_dirs: list[Path] = []
    errors: list[str] = []
    seen: set[Path] = set()

    for raw in targets:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        if not path.exists():
            errors.append(f"路径不存在：{raw}")
            continue
        if path.is_file():
            if path.name != "SKILL.md":
                errors.append(f"文件不是 SKILL.md：{raw}")
                continue
            candidates = [path.parent]
        elif (path / "SKILL.md").is_file():
            candidates = [path]
        else:
            candidates = discover_skills(path)

        if not candidates:
            continue
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                skill_dirs.append(candidate)

    return skill_dirs, errors


def print_result(result: ValidationResult, strict: bool) -> None:
    failed = not result.ok or (strict and bool(result.warnings))
    label = "FAIL" if failed else "OK"
    print(
        f"[{label}] {result.path.name} - "
        f"{len(result.errors)} 个错误，{len(result.warnings)} 个警告"
    )
    for error in result.errors:
        print(f"  ERROR: {error}")
    for warning in result.warnings:
        print(f"  WARN:  {warning}")


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="校验 Agent Skills 技能目录")
    parser.add_argument(
        "paths",
        nargs="*",
        help="技能目录、技能根目录或 SKILL.md；缺省校验仓库的 skills/",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="把警告也视为失败",
    )
    args = parser.parse_args(argv)

    skill_dirs, path_errors = collect_targets(args.paths)
    for error in path_errors:
        print(f"ERROR: {error}", file=sys.stderr)

    if not skill_dirs:
        if path_errors:
            return 1
        print("未发现可校验的技能。请在 skills/ 下创建技能。")
        return 0

    results = [validate_skill(path) for path in skill_dirs]
    for result in results:
        print_result(result, args.strict)

    marketplace_problems: list[str] = []
    if not args.paths:
        marketplace_problems = check_repository(ROOT)
        if marketplace_problems:
            print("[FAIL] Codex 插件市场清单")
            for problem in marketplace_problems:
                print(f"  ERROR: {problem}")
        else:
            print("[OK] Codex 插件市场清单与 skills/ 同步（每个技能一个插件）")

    failed = sum(
        1
        for result in results
        if not result.ok or (args.strict and bool(result.warnings))
    )
    warnings = sum(len(result.warnings) for result in results)
    passed = len(results) - failed
    print(
        f"\n共检查 {len(results)} 个技能：{passed} 个通过，{failed} 个失败，"
        f"{warnings} 个警告。"
    )
    return 1 if failed or path_errors or marketplace_problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
