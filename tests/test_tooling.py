from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import new_skill  # noqa: E402
from package_skill import create_archive, package_skill  # noqa: E402
from skilllib import (  # noqa: E402
    discover_skills,
    parse_frontmatter,
    validate_skill,
    validate_skill_name,
)


class SkillToolingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self._temp.name)
        self.skills_root = self.workspace / "skills"
        self.skills_root.mkdir()

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write_skill(
        self,
        name: str = "demo-skill",
        *,
        frontmatter_name: str | None = None,
        description: str = "处理演示任务，并在明确需要生成演示结果时使用。",
        body: str = "# Demo\n\n只写出实际完成的结果。\n",
    ) -> Path:
        skill_dir = self.skills_root / name
        skill_dir.mkdir(parents=True)
        content = (
            "---\n"
            f"name: {frontmatter_name or name}\n"
            f"description: {description}\n"
            "---\n\n"
            f"{body}"
        )
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        return skill_dir

    def test_valid_skill_and_relative_resource_link_pass(self) -> None:
        skill_dir = self.write_skill(
            body="# Demo\n\n读取 [格式说明](references/guide.md) 后再输出。\n"
        )
        references = skill_dir / "references"
        references.mkdir()
        (references / "guide.md").write_text("# 格式\n", encoding="utf-8")

        result = validate_skill(skill_dir)

        self.assertEqual(result.errors, [])
        self.assertTrue(result.ok)
        self.assertEqual(discover_skills(self.skills_root), [skill_dir])

    def test_name_mismatch_and_broken_link_are_rejected(self) -> None:
        skill_dir = self.write_skill(
            frontmatter_name="other-skill",
            body="# Demo\n\n读取 [缺失文档](references/missing.md)。\n",
        )

        result = validate_skill(skill_dir)

        self.assertFalse(result.ok)
        self.assertTrue(any("与目录名" in error for error in result.errors))
        self.assertTrue(any("不存在" in error for error in result.errors))

    def test_template_placeholder_is_rejected(self) -> None:
        skill_dir = self.write_skill(description='"{{DESCRIPTION}}"')

        result = validate_skill(skill_dir)

        self.assertFalse(result.ok)
        self.assertTrue(any("模板占位符" in error for error in result.errors))

    def test_folded_frontmatter_scalar_and_metadata_mapping(self) -> None:
        fields, body, errors = parse_frontmatter(
            "---\n"
            "name: demo\n"
            "description: >\n"
            "  第一行说明\n"
            "  第二行说明\n"
            "metadata:\n"
            "  owner: team\n"
            "---\n"
            "# Body\n"
        )

        self.assertEqual(errors, [])
        self.assertEqual(fields["description"], "第一行说明 第二行说明")
        self.assertEqual(fields["name"], "demo")
        self.assertIn("# Body", body)

    def test_unknown_platform_field_only_warns(self) -> None:
        skill_dir = self.write_skill()
        path = skill_dir / "SKILL.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "---\n\n", "argument-hint: demo\n---\n\n"
            ),
            encoding="utf-8",
        )

        result = validate_skill(skill_dir)

        self.assertEqual(result.errors, [])
        self.assertTrue(any("非通用 frontmatter 字段" in warning for warning in result.warnings))

    def test_name_rules(self) -> None:
        self.assertEqual(validate_skill_name("pdf-table-extractor"), [])
        self.assertTrue(validate_skill_name("PDF_Table"))
        self.assertTrue(validate_skill_name("-leading"))
        self.assertTrue(validate_skill_name("double--hyphen"))

    def test_new_skill_creates_valid_structure(self) -> None:
        skill_dir = new_skill.create_skill(
            self.skills_root,
            "demo-skill",
            "生成演示结果，适用于用户明确要求演示输出的场景。",
            title="Demo Skill",
            resources=["references", "scripts"],
        )

        result = validate_skill(skill_dir)
        self.assertEqual(result.errors, [])
        self.assertTrue((skill_dir / "references" / ".gitkeep").is_file())
        self.assertTrue((skill_dir / "scripts" / ".gitkeep").is_file())
        self.assertIn("# Demo Skill", (skill_dir / "SKILL.md").read_text(encoding="utf-8"))

    def test_package_archive_is_nested_and_excludes_placeholder_files(self) -> None:
        skill_dir = new_skill.create_skill(
            self.skills_root,
            "demo-skill",
            "生成演示结果，适用于用户明确要求演示输出的场景。",
            resources=["references"],
        )
        (skill_dir / "references" / "guide.md").write_text("# Guide\n", encoding="utf-8")
        output_dir = self.workspace / "dist"

        archive_path = package_skill(skill_dir, output_dir)
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())

        self.assertEqual(
            names,
            {"demo-skill/SKILL.md", "demo-skill/references/guide.md"},
        )

    def test_flat_archive_places_skill_md_at_root(self) -> None:
        skill_dir = self.write_skill()
        archive_path = create_archive(
            skill_dir, self.workspace / "dist", flat=True
        )

        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(archive.namelist(), ["SKILL.md"])


if __name__ == "__main__":
    unittest.main()
