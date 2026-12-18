"""Shared parsing and validation helpers for the skill library."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote

NAME_MAX_LENGTH = 64
DESCRIPTION_MAX_LENGTH = 1024
COMPATIBILITY_MAX_LENGTH = 500
RECOMMENDED_MAX_LINES = 500

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER_KEY_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):(?:\s*(.*))?$")
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
FENCE_RE = re.compile(r"^(`{3,}|~{3,})")

CORE_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}
TEMPLATE_PLACEHOLDERS = ("{{SKILL_NAME}}", "{{SKILL_TITLE}}", "{{DESCRIPTION}}")


def configure_utf8_stdio() -> None:
    """Keep Chinese CLI diagnostics readable on Windows pipes and terminals."""

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


@dataclass
class ValidationResult:
    path: Path
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_skill_name(name: str) -> list[str]:
    errors: list[str] = []
    if not name:
        return ["缺少技能名称"]
    if len(name) > NAME_MAX_LENGTH:
        errors.append(f"技能名称长度不能超过 {NAME_MAX_LENGTH} 个字符：{len(name)}")
    if not NAME_RE.fullmatch(name):
        errors.append(
            "技能名称必须只包含小写字母、数字和单个连字符，且不能以连字符开头或结尾"
        )
    return errors


def discover_skills(root: Path | str) -> list[Path]:
    """Return skill directories under *root* without recursing into groups."""

    root_path = Path(root)
    if not root_path.is_dir():
        return []
    if (root_path / "SKILL.md").is_file():
        return [root_path]
    return sorted(
        (
            child
            for child in root_path.iterdir()
            if child.is_dir()
            and not child.name.startswith(".")
            and (child / "SKILL.md").is_file()
        ),
        key=lambda item: item.name.lower(),
    )


def _strip_yaml_comment(value: str) -> str:
    """Remove a trailing YAML comment while respecting quoted scalars."""

    single = False
    double = False
    escaped = False
    index = 0
    while index < len(value):
        char = value[index]
        if double:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                double = False
        elif single:
            if char == "'":
                if index + 1 < len(value) and value[index + 1] == "'":
                    index += 2
                    continue
                single = False
        elif char == '"':
            double = True
        elif char == "'":
            single = True
        elif char == "#" and (index == 0 or value[index - 1].isspace()):
            return value[:index].rstrip()
        index += 1
    return value.rstrip()


def _decode_scalar(value: str) -> str:
    raw = _strip_yaml_comment(value).strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError:
            return raw[1:-1].replace('\\"', '"')
        return decoded if isinstance(decoded, str) else raw[1:-1]
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    return raw


def _fold_block(lines: list[str]) -> str:
    output: list[str] = []
    buffer: list[str] = []
    for line in lines:
        if line.strip():
            buffer.append(line.strip())
        else:
            if buffer:
                output.append(" ".join(buffer))
                buffer = []
            output.append("")
    if buffer:
        output.append(" ".join(buffer))
    return "\n".join(output)


def _parse_block_scalar(
    lines: list[str], start: int, style: str
) -> tuple[str, int]:
    collected: list[str] = []
    index = start
    while index < len(lines):
        raw = lines[index]
        if not raw.strip():
            collected.append("")
            index += 1
            continue
        if not raw[0].isspace():
            break
        collected.append(raw)
        index += 1

    indents = [len(line) - len(line.lstrip(" \t")) for line in collected if line.strip()]
    indent = min(indents) if indents else 0
    content = [line[indent:] if len(line) >= indent else "" for line in collected]

    if style.startswith(">"):
        value = _fold_block(content)
    else:
        value = "\n".join(content)

    if not style.endswith("+"):
        value = value.rstrip("\n")
    return value, index


def parse_frontmatter(text: str) -> tuple[dict[str, str], str, list[str]]:
    """Parse the small YAML subset needed by Agent Skills frontmatter."""

    errors: list[str] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, ["缺少 YAML frontmatter 起始分隔符 `---`"]

    end_index = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end_index = index
            break
    if end_index is None:
        return {}, text, ["缺少 YAML frontmatter 结束分隔符 `---`"]

    block = lines[1:end_index]
    body = "\n".join(lines[end_index + 1 :])
    fields: dict[str, str] = {}
    index = 0

    while index < len(block):
        raw = block[index]
        if not raw.strip() or raw.lstrip().startswith("#"):
            index += 1
            continue
        if raw[0].isspace():
            errors.append(f"frontmatter 第 {index + 2} 行缩进没有对应的字段")
            index += 1
            continue

        match = FRONTMATTER_KEY_RE.match(raw)
        if not match:
            errors.append(f"frontmatter 第 {index + 2} 行无法解析：{raw.strip()}")
            index += 1
            continue

        key, remainder = match.group(1), (match.group(2) or "").strip()
        index += 1

        if remainder in {"|", "|-", "|+", ">", ">-", ">+"}:
            value, index = _parse_block_scalar(block, index, remainder)
        elif not remainder:
            children: list[str] = []
            while index < len(block):
                child = block[index]
                if child.strip() and not child[0].isspace():
                    break
                if child.strip():
                    children.append(child)
                index += 1
            if key in CORE_FIELDS - {"metadata"} and children:
                value = " ".join(line.strip() for line in children)
            else:
                value = ""
        else:
            value = _decode_scalar(remainder)

        if key in fields:
            errors.append(f"frontmatter 字段 `{key}` 重复定义")
        fields[key] = value.strip()

    return fields, body, errors


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _iter_markdown_links(body: str):
    fence_char: str | None = None
    fence_length = 0
    for line in body.splitlines():
        stripped = line.lstrip()
        if fence_char is not None:
            closing = re.match(
                rf"^{re.escape(fence_char)}{{{fence_length},}}\s*$", stripped
            )
            if closing:
                fence_char = None
                fence_length = 0
            continue

        opening = FENCE_RE.match(stripped)
        if opening:
            fence = opening.group(1)
            fence_char = fence[0]
            fence_length = len(fence)
            continue

        visible_line = re.sub(r"`+[^`]*`+", "", line)
        for match in MARKDOWN_LINK_RE.finditer(visible_line):
            yield match.group(1).strip()


def _link_target(raw: str) -> str:
    if raw.startswith("<"):
        closing = raw.find(">")
        if closing != -1:
            return raw[1:closing].strip()
    return raw.split(maxsplit=1)[0] if raw else ""


def _validate_local_links(skill_dir: Path, body: str) -> list[str]:
    errors: list[str] = []
    root = skill_dir.resolve()
    for raw in _iter_markdown_links(body):
        target = _link_target(raw)
        if not target or target.startswith("#") or "{{" in target:
            continue

        lowered = target.lower()
        if lowered.startswith(
            ("http://", "https://", "mailto:", "tel:", "data:", "javascript:")
        ):
            continue

        clean = target.split("#", 1)[0].split("?", 1)[0]
        if not clean:
            continue
        clean = unquote(clean).replace("\\", "/")

        if clean.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", clean):
            errors.append(f"技能内不能使用绝对路径链接：{target}")
            continue

        candidate = (root / clean).resolve()
        if not _is_within(candidate, root):
            errors.append(f"相对链接不能逃逸技能目录：{target}")
            continue
        if not candidate.exists():
            errors.append(f"相对链接指向的文件不存在：{target}")
    return errors


def _validate_symlinks(skill_dir: Path) -> list[str]:
    errors: list[str] = []
    root = skill_dir.resolve()
    for item in skill_dir.rglob("*"):
        if not item.is_symlink():
            continue
        try:
            resolved = item.resolve()
        except (OSError, RuntimeError) as exc:
            errors.append(f"无法解析符号链接 {item.relative_to(skill_dir)}：{exc}")
            continue
        if not _is_within(resolved, root):
            errors.append(f"符号链接不能指向技能目录外部：{item.relative_to(skill_dir)}")
        elif not resolved.exists():
            errors.append(f"符号链接目标不存在：{item.relative_to(skill_dir)}")
    return errors


def validate_skill(skill_dir: Path | str) -> ValidationResult:
    skill_path = Path(skill_dir)
    result = ValidationResult(path=skill_path)

    if not skill_path.is_dir():
        result.errors.append(f"技能目录不存在：{skill_path}")
        return result

    skill_file = skill_path / "SKILL.md"
    if not skill_file.is_file():
        result.errors.append("缺少必需入口文件 SKILL.md")
        return result

    try:
        text = skill_file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        result.errors.append(f"SKILL.md 不是有效的 UTF-8 文本：{exc}")
        return result
    except OSError as exc:
        result.errors.append(f"无法读取 SKILL.md：{exc}")
        return result

    fields, body, parse_errors = parse_frontmatter(text)
    result.errors.extend(parse_errors)

    name = fields.get("name", "").strip()
    if not name:
        result.errors.append("frontmatter 缺少必需字段 `name`")
    else:
        result.errors.extend(validate_skill_name(name))
        if name != skill_path.name:
            result.errors.append(
                f"frontmatter 的 name `{name}` 与目录名 `{skill_path.name}` 不一致"
            )

    description = fields.get("description", "").strip()
    if not description:
        result.errors.append("frontmatter 缺少必需字段 `description`")
    elif len(description) > DESCRIPTION_MAX_LENGTH:
        result.errors.append(
            f"description 长度不能超过 {DESCRIPTION_MAX_LENGTH} 个字符：{len(description)}"
        )

    if "compatibility" in fields and len(fields["compatibility"]) > COMPATIBILITY_MAX_LENGTH:
        result.errors.append(
            f"compatibility 长度不能超过 {COMPATIBILITY_MAX_LENGTH} 个字符"
        )

    for placeholder in TEMPLATE_PLACEHOLDERS:
        if placeholder in text:
            result.errors.append(f"发现未替换的模板占位符：{placeholder}")

    unknown_fields = sorted(set(fields) - CORE_FIELDS)
    if unknown_fields:
        result.warnings.append(
            "包含非通用 frontmatter 字段，其他平台可能忽略："
            + "、".join(unknown_fields)
        )

    line_count = len(text.splitlines())
    if line_count > RECOMMENDED_MAX_LINES:
        result.warnings.append(
            f"SKILL.md 共 {line_count} 行，建议将细节移到 references/（建议不超过 {RECOMMENDED_MAX_LINES} 行）"
        )

    result.errors.extend(_validate_local_links(skill_path, body))
    result.errors.extend(_validate_symlinks(skill_path))
    return result


def validate_many(skill_dirs: Iterable[Path]) -> list[ValidationResult]:
    return [validate_skill(skill_dir) for skill_dir in skill_dirs]
