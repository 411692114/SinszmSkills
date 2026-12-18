from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CONSTITUTION_SCRIPTS = ROOT / "skills" / "constitution" / "scripts"
if str(CONSTITUTION_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(CONSTITUTION_SCRIPTS))

import constitution  # noqa: E402


class ConstitutionSkillTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self._temp.name)
        self.project = self.workspace / "project"
        self.project.mkdir()
        (self.project / ".git").mkdir()
        self.cli = CONSTITUTION_SCRIPTS / "constitution.py"

    def tearDown(self) -> None:
        self._temp.cleanup()

    def run_cli(
        self,
        *arguments: str,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.pop("CONSTITUTION_IDE", None)
        env.pop("CONSTITUTION_PROJECT_ROOT", None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, str(self.cli), *arguments],
            cwd=self.project,
            env=env,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )

    def test_explicit_missing_project_root_fails_without_fallback(self) -> None:
        missing = self.workspace / "missing"

        with self.assertRaises(constitution.RootResolutionError):
            constitution.resolve_project_root(
                str(missing),
                env={},
                cwd=self.project,
                skill_dir=ROOT / "skills" / "constitution",
                home=self.workspace / "home",
            )

    def test_resolves_project_root_from_project_level_skill_location(self) -> None:
        installed = self.project / ".agents" / "skills" / "constitution"
        installed.mkdir(parents=True)
        (installed / "SKILL.md").write_text("# test\n", encoding="utf-8")

        root, source = constitution.resolve_project_root(
            None,
            env={},
            cwd=self.workspace,
            skill_dir=installed,
            home=self.workspace / "home",
        )

        self.assertEqual(root, self.project.resolve())
        self.assertEqual(source, "skill-path")

    def test_selector_precedence_and_env_detection(self) -> None:
        self.assertEqual(
            constitution.choose_selector("auto", {"CONSTITUTION_IDE": "qwen"}),
            ("qwen", "env:CONSTITUTION_IDE"),
        )
        self.assertEqual(
            constitution.choose_selector("codex", {"CONSTITUTION_IDE": "qwen"}),
            ("codex", "cli"),
        )

        detection = constitution.detect_adapter(
            constitution.ADAPTER_BY_ID["codex"],
            self.project,
            env={"CODEX_THREAD_ID": "thread-1"},
            which=lambda _: None,
            home=self.workspace / "empty-home",
        )
        self.assertTrue(detection["detected"])
        self.assertTrue(detection["active"])
        self.assertIn("env:CODEX_THREAD_ID", detection["signals"])

    def test_auto_selection_ignores_installed_only_signals(self) -> None:
        home = self.workspace / "home"
        (home / ".qwen").mkdir(parents=True)
        detections = {
            adapter.id: constitution.detect_adapter(
                adapter,
                self.project,
                env={},
                which=(lambda name: "qwen" if name == "qwen" else None),
                home=home,
            )
            for adapter in constitution.ADAPTERS
        }

        mode, selected = constitution.build_selection("auto", detections)

        self.assertEqual(mode, "auto")
        self.assertNotIn("qwen", {adapter.id for adapter in selected})

    def test_installed_only_signal_does_not_create_link_in_auto_mode(self) -> None:
        home = self.workspace / "home"
        (home / ".qwen").mkdir(parents=True)
        adapter = constitution.ADAPTER_BY_ID["qwen"]
        detection = constitution.detect_adapter(
            adapter,
            self.project,
            env={},
            which=lambda _: None,
            home=home,
        )
        self.assertTrue(detection["detected"])
        self.assertFalse(detection["active"])
        detections = {
            item.id: {
                "active": item.id == "qwen" and detection["active"],
                "detected": item.id == "qwen",
            }
            for item in constitution.ADAPTERS
        }

        results, warnings, errors, code = constitution.sync_selected(
            self.project,
            [adapter],
            detections,
            selection_mode="auto",
        )

        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(results[0]["status"], "detected")
        self.assertFalse((self.project / "QWEN.md").exists())

    def test_init_all_creates_templates_and_hardlinks_idempotently(self) -> None:
        (self.project / ".trae").mkdir()
        (self.project / ".qoder").mkdir()

        completed = self.run_cli(
            "init",
            "--project-root",
            str(self.project),
            "--ide",
            "all",
            "--json",
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(
            set(report["selected"]),
            {adapter.id for adapter in constitution.ADAPTERS},
        )

        for source_name, target_name in (
            ("AGENTS.md", "AGENTS.md"),
            ("constitution.md", "constitution.md"),
            ("config.yaml", "openspec/config.yaml"),
        ):
            source = (
                ROOT
                / "skills"
                / "constitution"
                / "assets"
                / "templates"
                / source_name
            )
            target = self.project / target_name
            self.assertEqual(target.read_bytes(), source.read_bytes())
        self.assertTrue((self.project / "openspec" / "specs" / ".gitkeep").is_file())
        self.assertTrue(
            (self.project / "openspec" / "changes" / "archive" / ".gitkeep").is_file()
        )

        link_pairs = (
            (
                self.project / "constitution.md",
                self.project / ".trae" / "rules" / "constitution.md",
            ),
            (self.project / "AGENTS.md", self.project / ".qoder" / "rules" / "AGENTS.md"),
            (
                self.project / "constitution.md",
                self.project / ".qoder" / "rules" / "constitution.md",
            ),
            (self.project / "AGENTS.md", self.project / "QWEN.md"),
        )
        for source, target in link_pairs:
            self.assertTrue(target.exists(), f"missing link target: {target}")
            self.assertTrue(os.path.samefile(source, target), f"not a hardlink: {target}")

        by_id = {item["id"]: item for item in report["adapters"]}
        self.assertEqual(by_id["trae"]["status"], "linked")
        self.assertEqual(by_id["qoder"]["status"], "linked")
        self.assertEqual(by_id["qwen"]["status"], "linked")
        self.assertEqual(by_id["chatgpt"]["status"], "manual")
        self.assertEqual(by_id["codex"]["status"], "checked")

        again = self.run_cli(
            "init",
            "--project-root",
            str(self.project),
            "--ide",
            "all",
            "--json",
        )
        self.assertEqual(again.returncode, 0, again.stderr)
        second = json.loads(again.stdout)
        self.assertTrue(all(item["status"] == "skipped" for item in second["templates"]))
        self.assertTrue(
            all(
                item["status"] == "skipped"
                for item in second["skeleton"]
            )
        )
        second_by_id = {item["id"]: item for item in second["adapters"]}
        for adapter_id in ("trae", "qoder", "qwen"):
            self.assertEqual(second_by_id[adapter_id]["status"], "skipped")
            self.assertTrue(
                all(link["status"] == "skipped" for link in second_by_id[adapter_id]["links"])
            )

    def test_qwen_sync_preserves_conflicting_existing_file(self) -> None:
        init = self.run_cli(
            "init",
            "--project-root",
            str(self.project),
            "--ide",
            "codex",
            "--skip-sync",
            "--json",
        )
        self.assertEqual(init.returncode, 0, init.stderr)
        custom = "# 本地 Qwen 规则\n\n保留这段定制内容。\n"
        (self.project / "QWEN.md").write_text(custom, encoding="utf-8")

        completed = self.run_cli(
            "sync",
            "--project-root",
            str(self.project),
            "--ide",
            "qwen",
            "--json",
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertTrue(report["warnings"])
        self.assertEqual(report["adapters"][0]["status"], "conflict")
        self.assertEqual(
            (self.project / "QWEN.md").read_text(encoding="utf-8"), custom
        )
        self.assertFalse(
            os.path.samefile(self.project / "AGENTS.md", self.project / "QWEN.md")
        )

    def test_hardlink_failure_never_falls_back_to_copy(self) -> None:
        (self.project / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")

        with mock.patch("constitution.os.link", side_effect=OSError("denied")):
            result = constitution.apply_link(
                self.project,
                constitution.LinkRule("AGENTS.md", "QWEN.md", conflict="preserve"),
            )

        self.assertEqual(result["status"], "error")
        self.assertIn("不会以文件复制", result["message"])
        self.assertFalse((self.project / "QWEN.md").exists())

    def test_detect_command_reports_codex_environment(self) -> None:
        completed = self.run_cli(
            "detect",
            "--project-root",
            str(self.project),
            "--ide",
            "auto",
            "--json",
            extra_env={"CODEX_THREAD_ID": "unit-test-thread"},
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertIn("codex", report["selected"])
        codex = next(item for item in report["detection"] if item["id"] == "codex")
        self.assertIn("env:CODEX_THREAD_ID", codex["signals"])

    def test_windows_wrapper_forwards_to_python_cli(self) -> None:
        shell = shutil.which("powershell") or shutil.which("pwsh")
        wrapper = CONSTITUTION_SCRIPTS / "init-project.ps1"
        if not shell or not wrapper.is_file():
            self.skipTest("PowerShell is not available")

        shell_args = [shell, "-NoProfile"]
        if Path(shell).stem.lower() == "powershell":
            shell_args.extend(["-ExecutionPolicy", "Bypass"])
        shell_args.extend(
            [
                "-File",
                str(wrapper),
                "-ProjectRoot",
                str(self.project),
                "-Ide",
                "codex",
                "-SkipSync",
                "-Json",
            ]
        )
        completed = subprocess.run(
            shell_args,
            cwd=self.project,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["selected"], ["codex"])
        self.assertTrue((self.project / "AGENTS.md").is_file())


if __name__ == "__main__":
    unittest.main()
