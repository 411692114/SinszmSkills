from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import new_skill  # noqa: E402
import sync_marketplace as marketplace  # noqa: E402


class CodexMarketplaceTests(unittest.TestCase):
    """覆盖「skills/ 是唯一事实来源，Codex 市场清单由脚本生成」的约定。"""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.repo = Path(self._temp.name)
        self.skills_root = self.repo / "skills"
        self.skills_root.mkdir()

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write_skill(
        self,
        name: str = "demo-skill",
        *,
        description: str = "生成演示结果，适用于用户明确要求演示输出的场景。",
        metadata_lines: tuple[str, ...] = (),
    ) -> Path:
        skill_dir = self.skills_root / name
        skill_dir.mkdir(parents=True)
        frontmatter = ["---", f"name: {name}", f"description: {description}"]
        if metadata_lines:
            frontmatter.append("metadata:")
            frontmatter.extend(f"  {line}" for line in metadata_lines)
        frontmatter.append("---")
        (skill_dir / "SKILL.md").write_text(
            "\n".join(frontmatter) + "\n\n# Demo\n", encoding="utf-8"
        )
        return skill_dir

    def read_json(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    def test_plugin_manifest_is_derived_from_skill_frontmatter(self) -> None:
        skill_dir = self.write_skill(
            "demo-skill",
            metadata_lines=("version: \"2.3.0\"", "display-name: \"演示技能\""),
        )
        (skill_dir / "assets").mkdir()
        (skill_dir / "assets" / "icon.svg").write_text("<svg/>", encoding="utf-8")

        manifest = marketplace.build_plugin_manifest(skill_dir)

        self.assertEqual(manifest["name"], "demo-skill")
        self.assertEqual(manifest["version"], "2.3.0")
        self.assertEqual(
            manifest["description"], "生成演示结果，适用于用户明确要求演示输出的场景。"
        )
        self.assertEqual(manifest["skills"], "./.")
        self.assertEqual(manifest["interface"]["displayName"], "演示技能")
        self.assertEqual(manifest["interface"]["composerIcon"], "./assets/icon.svg")

    def test_plugin_manifest_defaults_without_metadata(self) -> None:
        skill_dir = self.write_skill("pdf-table-extractor")

        manifest = marketplace.build_plugin_manifest(skill_dir)

        self.assertEqual(manifest["version"], "0.1.0")
        self.assertEqual(manifest["interface"]["displayName"], "Pdf Table Extractor")
        self.assertNotIn("composerIcon", manifest["interface"])

    def test_sync_registers_every_skill_as_separate_plugin(self) -> None:
        self.write_skill("alpha")
        self.write_skill("beta")

        result = marketplace.sync_repository(self.repo)

        self.assertEqual(len(result["written"]), 3)
        document = self.read_json(self.repo / ".agents" / "plugins" / "marketplace.json")
        self.assertEqual(document["name"], "sinszmskills")
        self.assertEqual([plugin["name"] for plugin in document["plugins"]], ["alpha", "beta"])
        self.assertEqual(
            [plugin["source"]["path"] for plugin in document["plugins"]],
            ["./skills/alpha", "./skills/beta"],
        )
        for name in ("alpha", "beta"):
            manifest = self.read_json(
                self.skills_root / name / ".codex-plugin" / "plugin.json"
            )
            self.assertEqual(manifest["name"], name)
            self.assertEqual(manifest["skills"], "./.")
        self.assertEqual(marketplace.check_repository(self.repo), [])

        second = marketplace.sync_repository(self.repo)
        self.assertEqual(second["written"], [])
        self.assertEqual(len(second["unchanged"]), 3)

    def test_check_reports_new_skill_and_stale_marketplace(self) -> None:
        self.write_skill("alpha")
        marketplace.sync_repository(self.repo)

        self.write_skill("beta")
        problems = marketplace.check_repository(self.repo)

        self.assertTrue(any("marketplace.json" in item and "不同步" in item for item in problems))
        self.assertTrue(any("beta/.codex-plugin/plugin.json" in item for item in problems))

        marketplace.sync_repository(self.repo)
        self.assertEqual(marketplace.check_repository(self.repo), [])

    def test_check_rejects_nested_skill_md(self) -> None:
        skill_dir = self.write_skill("alpha")
        marketplace.sync_repository(self.repo)
        references = skill_dir / "references"
        references.mkdir()
        (references / "SKILL.md").write_text("---\nname: nested\n---\n", encoding="utf-8")

        problems = marketplace.check_repository(self.repo)

        self.assertTrue(any("嵌套" in item and "references/SKILL.md" in item for item in problems))

    def test_new_skill_scaffold_writes_plugin_manifest(self) -> None:
        skill_dir = new_skill.create_skill(
            self.skills_root,
            "demo-skill",
            "生成演示结果，适用于用户明确要求演示输出的场景。",
        )

        manifest = self.read_json(skill_dir / ".codex-plugin" / "plugin.json")

        self.assertEqual(manifest["name"], "demo-skill")
        self.assertEqual(manifest["skills"], "./.")

    def test_repository_marketplace_matches_skills(self) -> None:
        self.assertEqual(marketplace.check_repository(ROOT), [])


if __name__ == "__main__":
    unittest.main()
