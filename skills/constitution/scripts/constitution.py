#!/usr/bin/env python3
"""Initialize project governance files and adapt rule entry points for agent harnesses."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

SKILL_NAME = "constitution"
SKILL_VERSION = "4.0.0"
SKILL_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = SKILL_DIR / "assets" / "templates"

EXIT_OK = 0
EXIT_ROOT_OR_SOURCE = 1
EXIT_TEMPLATE = 2
EXIT_LINK = 3
EXIT_WRITE = 4

TEMPLATES: tuple[tuple[str, str], ...] = (
    ("AGENTS.md", "AGENTS.md"),
    ("constitution.md", "constitution.md"),
    ("config.yaml", "openspec/config.yaml"),
)
SKELETON_DIRS = ("openspec/specs", "openspec/changes/archive")
SKELETON_FILES = ("openspec/specs/.gitkeep", "openspec/changes/archive/.gitkeep")
PROJECT_SKILL_PREFIXES = (
    ".agents/skills",
    ".codex/skills",
    ".qwen/skills",
    ".opencode/skills",
    ".trae/skills",
    ".claude/skills",
)


@dataclass(frozen=True)
class LinkRule:
    source: str
    target: str
    conflict: str = "replace"  # replace | preserve


@dataclass(frozen=True)
class AdapterSpec:
    id: str
    name: str
    mode: str  # native | links | manual
    auto_detect: bool = True
    context_files: tuple[str, ...] = ()
    links: tuple[LinkRule, ...] = ()
    env_names: tuple[str, ...] = ()
    env_values: tuple[tuple[str, str], ...] = ()
    env_prefixes: tuple[str, ...] = ()
    commands: tuple[str, ...] = ()
    project_markers: tuple[str, ...] = ()
    home_markers: tuple[str, ...] = ()
    required_project_dir: str | None = None
    note: str = ""


ADAPTERS: tuple[AdapterSpec, ...] = (
    AdapterSpec(
        id="codex",
        name="Codex",
        mode="native",
        context_files=("AGENTS.md",),
        env_names=(
            "CODEX_THREAD_ID",
            "CODEX_SESSION_ID",
            "CODEX_HOME",
            "CODEX_CI",
            "CODEX_INTERNAL_ORIGINATOR_OVERRIDE",
        ),
        commands=("codex",),
        project_markers=(".codex",),
        home_markers=(".codex",),
        note="Codex 原生读取项目根 AGENTS.md",
    ),
    AdapterSpec(
        id="chatgpt",
        name="ChatGPT",
        mode="manual",
        auto_detect=False,
        context_files=("AGENTS.md", "constitution.md"),
        note=(
            "ChatGPT 无法自动读取本地工程目录；请上传或引用 AGENTS.md 与 constitution.md，"
            "或通过工作区连接器提供这两个文件"
        ),
    ),
    AdapterSpec(
        id="workbuddy",
        name="WorkBuddy",
        mode="native",
        context_files=("AGENTS.md",),
        env_names=("WORKBUDDY_APP_VERSION", "WORKBUDDY_LOCALE"),
        env_values=(("CLIENT_INFO_PRODUCT_NAME", "WorkBuddy"),),
        commands=("workbuddy",),
        project_markers=(".workbuddy",),
        home_markers=(".workbuddy",),
        note="WorkBuddy 原生读取项目根 AGENTS.md",
    ),
    AdapterSpec(
        id="codebuddy",
        name="CodeBuddy",
        mode="native",
        context_files=("AGENTS.md",),
        env_names=("CODEBUDDY_SESSION_ID", "CODEBUDDY_DISABLE_IDE"),
        env_prefixes=("CODEBUDDY_",),
        commands=("codebuddy",),
        project_markers=(".codebuddy",),
        home_markers=(".codebuddy",),
        note="CodeBuddy 原生读取项目根 AGENTS.md",
    ),
    AdapterSpec(
        id="qwen",
        name="Qwen Code",
        mode="links",
        context_files=("QWEN.md",),
        links=(LinkRule("AGENTS.md", "QWEN.md", conflict="preserve"),),
        env_names=("QWEN_CODE_SESSION_ID", "QWEN_CODE_SESSION"),
        commands=("qwen", "qwen-code"),
        project_markers=("QWEN.md", ".qwen"),
        home_markers=(".qwen",),
        note="Qwen Code 默认读取 QWEN.md；适配器将其与 AGENTS.md 硬链接",
    ),
    AdapterSpec(
        id="opencode",
        name="OpenCode",
        mode="native",
        context_files=("AGENTS.md",),
        env_names=("OPENCODE_SESSION_ID", "OPENCODE_CONFIG"),
        env_prefixes=("OPENCODE_",),
        commands=("opencode",),
        project_markers=("opencode.json", ".opencode"),
        home_markers=(".opencode", ".config/opencode"),
        note="OpenCode 原生读取项目根 AGENTS.md",
    ),
    AdapterSpec(
        id="trae",
        name="Trae",
        mode="links",
        context_files=("constitution.md",),
        links=(LinkRule("constitution.md", ".trae/rules/constitution.md"),),
        env_names=("TRAE_SESSION_ID", "TRAE_APP_VERSION"),
        env_prefixes=("TRAE_",),
        commands=("trae", "trae-cn"),
        project_markers=(".trae",),
        home_markers=(".trae", ".trae-cn"),
        required_project_dir=".trae",
        note="Trae 规则目录 .trae/rules/",
    ),
    AdapterSpec(
        id="qoder",
        name="Qoder",
        mode="links",
        context_files=("AGENTS.md", "constitution.md"),
        links=(
            LinkRule("AGENTS.md", ".qoder/rules/AGENTS.md"),
            LinkRule("constitution.md", ".qoder/rules/constitution.md"),
        ),
        env_names=("QODER_SESSION_ID",),
        env_prefixes=("QODER_",),
        commands=("qoder",),
        project_markers=(".qoder",),
        home_markers=(".qoder",),
        required_project_dir=".qoder",
        note="Qoder 规则目录 .qoder/rules/",
    ),
)
ADAPTER_BY_ID = {adapter.id: adapter for adapter in ADAPTERS}


class RootResolutionError(RuntimeError):
    """Raised when no safe project root can be resolved."""


def configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def _is_skill_project_marker(path: Path, home: Path) -> bool:
    if (path / ".git").exists() or (path / ".hg").exists():
        return True
    if path.resolve() == home.resolve():
        return False
    for prefix in PROJECT_SKILL_PREFIXES:
        for dirname in (SKILL_NAME, "Constitution"):
            if (path / prefix / dirname / "SKILL.md").is_file():
                return True
    return False


def _infer_root_from_skill_dir(skill_dir: Path, home: Path) -> Path | None:
    resolved_skill = skill_dir.resolve()
    for candidate in resolved_skill.parents:
        if candidate == home.resolve():
            continue
        for prefix in PROJECT_SKILL_PREFIXES:
            installed = candidate / prefix / resolved_skill.name
            try:
                if installed.exists() and installed.resolve() == resolved_skill:
                    return candidate
            except OSError:
                continue
    return None


def resolve_project_root(
    explicit: str | None,
    *,
    env: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    skill_dir: Path = SKILL_DIR,
    home: Path | None = None,
) -> tuple[Path, str]:
    env_map = os.environ if env is None else env
    current = Path(cwd or Path.cwd()).resolve()
    home_path = Path(home or Path.home()).resolve()

    if explicit is not None:
        candidate = Path(explicit).expanduser()
        if not candidate.is_absolute():
            candidate = current / candidate
        if not candidate.is_dir():
            raise RootResolutionError(
                f"显式项目根路径不存在或不是目录：{candidate}（未写入任何文件）"
            )
        return candidate.resolve(), "explicit"

    env_root = env_map.get("CONSTITUTION_PROJECT_ROOT")
    if env_root:
        candidate = Path(env_root).expanduser()
        if not candidate.is_absolute():
            candidate = current / candidate
        if not candidate.is_dir():
            raise RootResolutionError(
                f"环境变量 CONSTITUTION_PROJECT_ROOT 指向的目录不存在：{candidate}（未写入任何文件）"
            )
        return candidate.resolve(), "env:CONSTITUTION_PROJECT_ROOT"

    inferred = _infer_root_from_skill_dir(Path(skill_dir), home_path)
    if inferred is not None:
        return inferred.resolve(), "skill-path"

    ancestors = [current, *current.parents]
    for candidate in ancestors:
        if _is_skill_project_marker(candidate, home_path):
            return candidate, "cwd-marker"
    for candidate in ancestors:
        if (candidate / "constitution.md").is_file():
            return candidate, "constitution-fallback"

    raise RootResolutionError(
        "未能安全定位项目根。请显式传入 --project-root <目录>，"
        "或设置 CONSTITUTION_PROJECT_ROOT，或在项目根目录下执行。"
    )


def detect_adapter(
    spec: AdapterSpec,
    project_root: Path,
    *,
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] = shutil.which,
    home: Path | None = None,
) -> dict[str, Any]:
    env_map = os.environ if env is None else env
    home_path = Path(home or Path.home())
    signals: list[str] = []

    for name in spec.env_names:
        if env_map.get(name):
            signals.append(f"env:{name}")

    for name, expected in spec.env_values:
        if env_map.get(name, "").lower() == expected.lower():
            signals.append(f"env:{name}={expected}")

    for prefix in spec.env_prefixes:
        for name in sorted(env_map):
            if name.startswith(prefix) and env_map.get(name):
                signal = f"env:{name}"
                if signal not in signals:
                    signals.append(signal)
                break

    for command in spec.commands:
        if which(command):
            signals.append(f"command:{command}")

    for marker in spec.project_markers:
        if (project_root / marker).exists():
            signals.append(f"project:{marker}")

    for marker in spec.home_markers:
        if (home_path / marker).exists():
            signals.append(f"home:~/{marker}")

    active = any(signal.startswith(("env:", "project:")) for signal in signals)
    detected = spec.auto_detect and bool(signals)
    return {
        "id": spec.id,
        "name": spec.name,
        "mode": spec.mode,
        "detected": detected,
        "active": active,
        "signals": signals,
        "note": spec.note,
    }


def choose_selector(
    cli_ide: str | None, env: Mapping[str, str] | None = None
) -> tuple[str, str]:
    env_map = os.environ if env is None else env
    cli_value = (cli_ide or "auto").strip()
    env_value = (env_map.get("CONSTITUTION_IDE") or "").strip()

    if cli_value.lower() != "auto":
        return cli_value, "cli"
    if env_value:
        return env_value, "env:CONSTITUTION_IDE"
    return "auto", "default"


def parse_selector(raw: str) -> tuple[str, list[str]]:
    value = raw.strip().lower()
    if value in {"auto", "all"}:
        return value, []
    ids: list[str] = []
    for part in raw.split(","):
        token = part.strip().lower()
        if not token:
            continue
        if token not in ADAPTER_BY_ID:
            valid = ", ".join(ADAPTER_BY_ID) + ", auto, all"
            raise ValueError(f"未知适配器 `{token}`；可选值：{valid}")
        if token not in ids:
            ids.append(token)
    if not ids:
        raise ValueError("--ide 不能为空；可使用 auto、all 或适配器 ID 列表")
    return "explicit", ids


def build_selection(
    raw_selector: str, detections: Mapping[str, Mapping[str, Any]]
) -> tuple[str, list[AdapterSpec]]:
    mode, ids = parse_selector(raw_selector)
    if mode == "auto":
        selected = [
            adapter
            for adapter in ADAPTERS
            if adapter.auto_detect
            and detections[adapter.id]["detected"]
            and detections[adapter.id]["active"]
        ]
    elif mode == "all":
        selected = list(ADAPTERS)
    else:
        selected = [ADAPTER_BY_ID[adapter_id] for adapter_id in ids]
    return mode, selected


def _same_bytes(left: Path, right: Path) -> bool:
    try:
        if left.stat().st_size != right.stat().st_size:
            return False
        return _digest(left) == _digest(right)
    except OSError:
        return False


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic_copy(source: Path, destination: Path) -> None:
    data = source.read_bytes()
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        try:
            os.chmod(temp_path, stat.S_IMODE(source.stat().st_mode))
        except OSError:
            pass
        os.replace(temp_path, destination)
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def initialize_project(
    project_root: Path, templates_dir: Path = TEMPLATES_DIR
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[str], int]:
    template_root = Path(templates_dir)
    missing_sources = [
        str(template_root / source)
        for source, _ in TEMPLATES
        if not (template_root / source).is_file()
    ]
    if missing_sources:
        return (
            [],
            [],
            ["模板源缺失：" + "、".join(missing_sources)],
            EXIT_TEMPLATE,
        )

    templates: list[dict[str, str]] = []
    skeleton: list[dict[str, str]] = []
    try:
        for source_name, target_name in TEMPLATES:
            source = template_root / source_name
            target = project_root / target_name
            if target.exists() and not target.is_file():
                raise OSError(f"目标路径不是文件：{target}")
            if target.is_file() and _same_bytes(source, target):
                status = "skipped"
            else:
                status = "updated" if target.is_file() else "created"
                _atomic_copy(source, target)
            templates.append(
                {
                    "source": f"assets/templates/{source_name}",
                    "target": target_name,
                    "status": status,
                }
            )

        for relative in SKELETON_DIRS:
            target = project_root / relative
            status = "skipped" if target.is_dir() else "created"
            target.mkdir(parents=True, exist_ok=True)
            skeleton.append({"target": relative + "/", "status": status})

        for relative in SKELETON_FILES:
            target = project_root / relative
            if target.exists():
                status = "skipped"
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
                status = "created"
            skeleton.append({"target": relative, "status": status})
    except OSError as exc:
        return templates, skeleton, [f"写入项目治理文件失败：{exc}"], EXIT_WRITE

    return templates, skeleton, [], EXIT_OK


def apply_link(project_root: Path, rule: LinkRule) -> dict[str, str]:
    source = project_root / rule.source
    target = project_root / rule.target
    result = {
        "source": rule.source,
        "target": rule.target,
        "status": "",
        "message": "",
    }

    if not source.is_file():
        result["status"] = "error"
        result["message"] = f"源文件缺失：{rule.source}"
        return result

    target_exists = target.exists() or target.is_symlink()
    if target_exists:
        try:
            same_file = target.exists() and os.path.samefile(source, target)
        except OSError:
            same_file = False

        if same_file:
            result["status"] = "skipped"
            if target.is_symlink():
                result["message"] = "已存在指向源文件的符号链接"
            else:
                result["message"] = "硬链接已存在且与源文件同步"
            return result

        if rule.conflict == "preserve":
            same_content = (
                target.is_file() and not target.is_symlink() and _same_bytes(source, target)
            )
            if not same_content:
                result["status"] = "conflict"
                result["message"] = (
                    f"{rule.target} 已存在且内容与 {rule.source} 不同，已保留原文件；"
                    "请人工合并后重跑，或移除该文件以建立硬链接"
                )
                return result

        if target.is_dir() and not target.is_symlink():
            result["status"] = "error"
            result["message"] = f"链接目标是目录，无法替换：{rule.target}"
            return result

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target_exists:
            target.unlink()
        os.link(source, target)
        if not os.path.samefile(source, target):
            raise OSError("建立后未通过 samefile 校验")
    except OSError as exc:
        result["status"] = "error"
        result["message"] = (
            f"创建硬链接失败：{rule.target} -> {rule.source}：{exc}；"
            "不会以文件复制静默兜底"
        )
        return result

    result["status"] = "replaced" if target_exists else "linked"
    result["message"] = "已将目标重建为指向源文件的硬链接"
    return result


def sync_selected(
    project_root: Path,
    selected: Sequence[AdapterSpec],
    detections: Mapping[str, Mapping[str, Any]],
    selection_mode: str,
) -> tuple[list[dict[str, Any]], list[str], list[str], int]:
    warnings: list[str] = []
    errors: list[str] = []
    plans: list[dict[str, Any]] = []

    for adapter in selected:
        detection = detections[adapter.id]
        plan: dict[str, Any] = {
            "adapter": adapter,
            "apply_links": False,
            "pre_status": None,
            "message": adapter.note,
        }
        if adapter.mode == "links":
            if selection_mode == "auto" and not detection["active"]:
                plan["pre_status"] = "detected"
                plan["message"] = (
                    "仅检测到已安装或已有配置，当前项目未激活该适配器；未自动创建规则链接"
                )
            elif adapter.required_project_dir and not (
                project_root / adapter.required_project_dir
            ).is_dir():
                plan["pre_status"] = "skipped"
                plan["message"] = (
                    f"项目根缺少 {adapter.required_project_dir}/ 目录，跳过链接；"
                    "请先在目标工具中初始化该项目"
                )
                warnings.append(f"{adapter.id}: {plan['message']}")
            else:
                plan["apply_links"] = True
        plans.append(plan)

    missing_sources: dict[str, list[str]] = {}
    for plan in plans:
        if not plan["apply_links"]:
            continue
        adapter = plan["adapter"]
        for rule in adapter.links:
            if not (project_root / rule.source).is_file():
                missing_sources.setdefault(adapter.id, []).append(rule.source)

    if missing_sources:
        results: list[dict[str, Any]] = []
        for plan in plans:
            adapter = plan["adapter"]
            if adapter.id in missing_sources:
                message = "源文件缺失：" + "、".join(missing_sources[adapter.id])
                errors.append(f"{adapter.id}: {message}")
                status = "error"
            elif plan["pre_status"]:
                status = plan["pre_status"]
                message = plan["message"]
            else:
                status = "not-run"
                message = "前置源文件检查失败，未执行适配"
            results.append(
                {
                    "id": adapter.id,
                    "name": adapter.name,
                    "mode": adapter.mode,
                    "status": status,
                    "message": message,
                    "links": [],
                    "warnings": [],
                }
            )
        return results, warnings, errors, EXIT_ROOT_OR_SOURCE

    results = []
    exit_code = EXIT_OK

    for plan in plans:
        adapter = plan["adapter"]
        result: dict[str, Any] = {
            "id": adapter.id,
            "name": adapter.name,
            "mode": adapter.mode,
            "status": "",
            "message": plan["message"],
            "links": [],
            "warnings": [],
        }

        if plan["pre_status"]:
            result["status"] = plan["pre_status"]
            results.append(result)
            continue

        if adapter.mode == "links":
            link_results = [apply_link(project_root, rule) for rule in adapter.links]
            result["links"] = link_results
            statuses = [item["status"] for item in link_results]
            for item in link_results:
                if item["status"] == "conflict":
                    warning = item["message"]
                    result["warnings"].append(warning)
                    warnings.append(f"{adapter.id}: {warning}")
                elif item["status"] == "error":
                    error = item["message"]
                    errors.append(f"{adapter.id}: {error}")
                    exit_code = EXIT_LINK
            if "error" in statuses:
                result["status"] = "error"
                result["message"] = "部分或全部硬链接失败"
            elif "conflict" in statuses:
                result["status"] = "conflict"
                result["message"] = "适配文件冲突已保留，未覆盖用户内容"
            elif all(status == "skipped" for status in statuses):
                result["status"] = "skipped"
                result["message"] = "规则读取适配已存在且同步"
            else:
                result["status"] = "linked"
                result["message"] = "规则读取适配已同步"
            results.append(result)
            continue

        missing_context = [
            name for name in adapter.context_files if not (project_root / name).exists()
        ]
        if adapter.mode == "manual":
            result["status"] = "manual"
            if missing_context:
                warning = "缺少需提供给平台的上下文文件：" + "、".join(missing_context)
                result["warnings"].append(warning)
                warnings.append(f"{adapter.id}: {warning}")
            results.append(result)
            continue

        if missing_context:
            warning = "缺少原生上下文文件：" + "、".join(missing_context)
            result["status"] = "warning"
            result["message"] = warning
            result["warnings"].append(warning)
            warnings.append(f"{adapter.id}: {warning}")
        else:
            result["status"] = "checked"
        results.append(result)

    return results, warnings, errors, exit_code


def _base_report(
    operation: str,
    selector_raw: str,
    selector_source: str,
) -> dict[str, Any]:
    return {
        "skill": SKILL_NAME,
        "version": SKILL_VERSION,
        "operation": operation,
        "project_root": None,
        "root_source": None,
        "ide": selector_raw,
        "ide_source": selector_source,
        "selection_mode": None,
        "selected": [],
        "detection": [],
        "templates": [],
        "skeleton": [],
        "adapters": [],
        "warnings": [],
        "errors": [],
        "ok": False,
        "exit_code": EXIT_ROOT_OR_SOURCE,
    }


def _finalize(report: dict[str, Any], exit_code: int) -> dict[str, Any]:
    report["exit_code"] = exit_code
    report["ok"] = exit_code == EXIT_OK
    return report


def _print_human(report: dict[str, Any]) -> None:
    print(
        f"==> constitution {report['operation']} | 项目根：{report['project_root']} "
        f"（来源：{report['root_source']}）"
    )
    detection = report.get("detection", [])
    if report["operation"] == "detect":
        print("==> 环境探测")
        for item in detection:
            marker = "SELECT" if item.get("selected") else (
                "DETECTED" if item.get("detected") else "------"
            )
            signals = ", ".join(item.get("signals", [])) or "无信号"
            print(f"    [{marker}] {item['id']} ({item['mode']}): {signals}")
        selected = ", ".join(report.get("selected", [])) or "无"
        print(f"==> 当前选择：{selected}")
        return

    if report.get("templates"):
        print("==> 阶段一：初始化治理模板")
        for item in report["templates"]:
            print(f"    [{item['status'].upper()}] {item['target']}")
        for item in report.get("skeleton", []):
            if item["status"] == "created":
                print(f"    [CREATE] {item['target']}")

    if not report.get("adapters"):
        for warning in report.get("warnings", []):
            print(f"    [WARN] {warning}")
        for error in report.get("errors", []):
            print(f"    [ERROR] {error}")
        if not report.get("warnings") and not report.get("errors"):
            print("==> 未执行适配（已跳过或未检测到目标环境）")
        print("==> 完成" if report["ok"] else "==> 失败")
        return

    print("==> 阶段二：适配 Agent / Harness 规则入口")
    for item in report["adapters"]:
        print(f"    [{item['status'].upper()}] {item['id']}: {item['message']}")
        for link in item.get("links", []):
            print(
                f"        [{link['status'].upper()}] {link['target']} <- {link['source']}: "
                f"{link['message']}"
            )
    for warning in report.get("warnings", []):
        print(f"    [WARN] {warning}")
    for error in report.get("errors", []):
        print(f"    [ERROR] {error}")
    print("==> 完成" if report["ok"] else "==> 失败")


def _emit_report(report: dict[str, Any], json_mode: bool) -> None:
    if json_mode:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        _print_human(report)


def run(args: argparse.Namespace) -> int:
    env = os.environ
    selector_raw, selector_source = choose_selector(args.ide, env)
    report = _base_report(args.command, selector_raw, selector_source)

    try:
        project_root, root_source = resolve_project_root(args.project_root, env=env)
    except RootResolutionError as exc:
        report["errors"].append(str(exc))
        _finalize(report, EXIT_ROOT_OR_SOURCE)
        _emit_report(report, args.json)
        return EXIT_ROOT_OR_SOURCE

    report["project_root"] = str(project_root)
    report["root_source"] = root_source

    detections = {
        adapter.id: detect_adapter(adapter, project_root, env=env) for adapter in ADAPTERS
    }

    try:
        selection_mode, selected = build_selection(selector_raw, detections)
    except ValueError as exc:
        report["errors"].append(str(exc))
        _finalize(report, EXIT_ROOT_OR_SOURCE)
        _emit_report(report, args.json)
        return EXIT_ROOT_OR_SOURCE

    selected_ids = {adapter.id for adapter in selected}
    report["selection_mode"] = selection_mode
    report["selected"] = [adapter.id for adapter in selected]
    report["detection"] = [
        {**detections[adapter.id], "selected": adapter.id in selected_ids}
        for adapter in ADAPTERS
    ]

    if args.command == "detect":
        _finalize(report, EXIT_OK)
        _emit_report(report, args.json)
        return EXIT_OK

    if args.command == "init":
        templates, skeleton, errors, code = initialize_project(project_root)
        report["templates"] = templates
        report["skeleton"] = skeleton
        report["errors"].extend(errors)
        if code != EXIT_OK:
            _finalize(report, code)
            _emit_report(report, args.json)
            return code
        if args.skip_sync:
            report["warnings"].append("已按 --skip-sync 跳过阶段二环境适配")
            _finalize(report, EXIT_OK)
            _emit_report(report, args.json)
            return EXIT_OK

    adapter_results, warnings, errors, code = sync_selected(
        project_root,
        selected,
        detections,
        selection_mode,
    )
    report["adapters"] = adapter_results
    report["warnings"].extend(warnings)
    report["errors"].extend(errors)
    if not selected and selection_mode == "auto":
        report["warnings"].append(
            "未检测到可适配的 Agent / Harness；可显式传入 --ide <适配器或 all>"
        )
    _finalize(report, code)
    _emit_report(report, args.json)
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="初始化项目宪法规范，并为 Agent / Harness 适配规则读取入口"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    common = dict(
        help="项目根目录；缺省时按环境变量、技能安装位置和当前目录标记定位",
    )
    for name, help_text, include_skip in (
        ("init", "初始化治理模板并适配运行环境", True),
        ("sync", "仅同步规则读取适配（不覆盖治理模板）", False),
        ("detect", "仅探测当前环境与适配器选择结果", False),
    ):
        subparser = subparsers.add_parser(name, help=help_text)
        subparser.add_argument("--project-root", **common)
        subparser.add_argument(
            "--ide",
            default="auto",
            help=(
                "auto、all 或逗号分隔的适配器 ID："
                "codex,chatgpt,workbuddy,codebuddy,qwen,opencode,trae,qoder；"
                "显式非 auto 值优先于 CONSTITUTION_IDE，auto 时遵循该环境变量"
            ),
        )
        subparser.add_argument(
            "--json",
            action="store_true",
            help="输出机器可读 JSON 报告",
        )
        if include_skip:
            subparser.add_argument(
                "--skip-sync",
                action="store_true",
                help="只初始化模板，不执行阶段二适配",
            )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
