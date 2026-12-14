from __future__ import annotations

import io
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent
YUTA = ROOT / "bin/yuta"
CODEX_START = "# harness:start (managed by harness/mcp/install.sh)"


class YutaTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="yuta-test-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.home = self.directory / "home"
        self.config = self.directory / "config/yuta.json"
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "HARNESS_MEMORY_DIR": str(self.directory / "memory"),
            "YUTA_CONFIG": str(self.config),
            "GH_CONFIG_DIR": str(self.directory / "gh"),
            "XDG_CONFIG_HOME": str(self.directory / "xdg"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "YUTA_LEGACY_DIRS": "",
        }
        for name in (
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GITHUB_ENTERPRISE_TOKEN",
        ):
            self.env.pop(name, None)

    def command(
        self,
        *args: str,
        status: int = 0,
        data: str | None = None,
        cwd: Path = ROOT,
    ) -> str:
        result = subprocess.run(
            args,
            check=False,
            input=data,
            cwd=cwd,
            env=self.env,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(
            result.returncode,
            status,
            f"{shlex.join(args)}\n{result.stderr}\n{result.stdout}",
        )
        return result.stdout

    def yuta(
        self, *args: str, status: int = 0, data: str | None = None, cwd: Path = ROOT
    ) -> str:
        return self.command(
            sys.executable, str(YUTA), *args, status=status, data=data, cwd=cwd
        )

    def git(self, repository: Path, *args: str) -> str:
        return self.command(
            "git",
            "-c",
            "user.name=Yuta Test",
            "-c",
            "user.email=test@example.org",
            *args,
            cwd=repository,
        )

    def repo(self) -> Path:
        scratch = self.directory / "scratch"
        scratch.mkdir()
        self.git(scratch, "init", "-q", "-b", "feat/x")
        return scratch

    def write(self, relative: str, content: str) -> Path:
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def hook(self, event: str, status: int, *, cwd: Path = ROOT, **fields: str) -> None:
        self.yuta(
            "hook",
            event,
            status=status,
            data=json.dumps({"cwd": str(cwd), "tool_input": fields}),
        )

    def test_memory_lifecycle(self) -> None:
        self.yuta("memory", "add", "feedback", "fact", "A test fact", data="Body\n")
        self.assertIn("[fact](fact.md)", self.yuta("memory", "list"))
        self.assertIn("type: feedback", self.yuta("memory", "show", "fact"))
        self.assertTrue(
            self.yuta("memory", "search", "body").strip().endswith("fact.md")
        )
        self.yuta("memory", "rm", "fact")
        self.assertEqual(self.yuta("memory", "list"), "")
        self.yuta("memory", "rm", "absent")
        repo = self.repo()
        self.yuta(
            "memory",
            "add",
            "project",
            "repo-fact",
            "Repo scoped",
            "--repo",
            data="Notes",
            cwd=repo,
        )
        self.assertIn("repo-fact", self.yuta("memory", "context", cwd=repo))
        self.assertEqual(self.yuta("memory", "list", cwd=repo), "")

    def test_memory_rejections(self) -> None:
        for args in (
            ("add", "bogus", "fact", "text"),
            ("add", "user", "Bad Slug", "text"),
            ("add", "user", "fact", "bad: description"),
            ("show", "../../sentinel"),
            ("rm", "../../sentinel"),
        ):
            with self.subTest(args=args):
                self.yuta("memory", *args, status=2)
        with tempfile.TemporaryDirectory(dir="/tmp") as outside:
            self.yuta("memory", "list", "--repo", cwd=Path(outside), status=2)

    def test_doctor_detects_rule_drift(self) -> None:
        self.yuta("install", "--persona")
        for tool in ("gh", "claude", "codex"):
            self.write(f"bin/{tool}", "#!/bin/sh\nexit 0\n").chmod(0o755)
        self.env["PATH"] = str(self.home / "bin") + os.pathsep + self.env["PATH"]
        self.yuta("doctor")
        rules = self.home / ".codex/AGENTS.md"
        rules.write_text(rules.read_text().replace("# Yuta", "# Prior version", 1))
        self.yuta("doctor", status=1)

    def test_fresh_install(self) -> None:
        self.yuta("install")
        self.assertEqual(
            [path.name for path in (self.home / ".local/bin").iterdir()], ["yuta"]
        )
        self.assertTrue((self.home / ".agents/skills/plan").is_symlink())
        self.assertFalse((self.home / ".config/opencode").exists())
        self.assertFalse((self.home / ".claude.json").exists())
        self.assertFalse((self.home / ".codex/config.toml").exists())
        claude = json.loads((self.home / ".claude/settings.json").read_text())
        codex = json.loads((self.home / ".codex/hooks.json").read_text())
        self.assertEqual(claude["permissions"], {"defaultMode": "auto"})
        self.assertIs(claude["skipAutoPermissionPrompt"], True)
        self.assertEqual(codex.keys(), {"hooks"})
        self.assertEqual(codex["hooks"], claude["hooks"])
        start = shlex.split(codex["hooks"]["SessionStart"][0]["hooks"][0]["command"])
        result = self.command(*start, data="{}")
        self.assertIn("language rules", result)
        shell_guard = shlex.split(
            codex["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        )
        self.command(
            *shell_guard,
            status=2,
            data=json.dumps({"tool_input": {"command": "git push --force"}}),
        )

    def test_target_install_and_persona(self) -> None:
        rules = self.write(
            ".codex/AGENTS.md",
            "Before\n<!-- harness:start -->\nold\n<!-- harness:end -->\nAfter\n",
        )
        self.yuta("install", "codex", "--persona")
        self.assertFalse((self.home / ".claude/CLAUDE.md").exists())
        self.assertTrue((self.home / ".local/bin/yuta").is_symlink())
        self.assertTrue(rules.read_text().startswith("Before\nAfter\n"))
        self.assertIn("<!-- yuta:persona -->", rules.read_text())
        self.yuta("install", "codex")
        self.assertNotIn("<!-- yuta:persona -->", rules.read_text())

    def test_install_migrates_only_managed_config(self) -> None:
        user_entry = {"command": "personal"}
        settings = {
            "permissions": {"defaultMode": "plan", "allow": ["Read(README.md)"]},
            "skipAutoPermissionPrompt": False,
        }
        legacy_hook = {"type": "command", "command": f"{ROOT}/hooks/session-start.sh"}
        user_hook = {
            "type": "command",
            "command": f"{ROOT}/hooks/personal-session-start",
        }
        self.write(
            ".claude/settings.json",
            json.dumps(
                {
                    **settings,
                    "hooks": {"SessionStart": [{"hooks": [legacy_hook, user_hook]}]},
                }
            ),
        )
        claude = self.write(
            ".claude.json",
            json.dumps(
                {
                    "theme": "dark",
                    "mcpServers": {
                        "blender": user_entry,
                        "fal": {"type": "http", "__harness__": True},
                    },
                }
            ),
        )
        prefix = (
            'model = "example"\n\n[mcp_servers.blender]\ncommand = "user-blender"\n\n'
        )
        suffix = "\n[features]\nfeature = true\n"
        codex = self.write(
            ".codex/config.toml",
            prefix
            + CODEX_START
            + '\n[mcp_servers.fal]\nurl = "https://example.org"\n# harness:end\n'
            + suffix,
        )
        bin_dir = self.home / ".local/bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "memory").symlink_to(ROOT / "bin/memory")
        (bin_dir / "gate").symlink_to(self.write("personal-gate", "personal"))
        self.yuta("install", "claude", "codex")
        self.assertEqual(
            json.loads(claude.read_text()),
            {"theme": "dark", "mcpServers": {"blender": user_entry}},
        )
        self.assertEqual(codex.read_text(), prefix + suffix)
        self.assertFalse((bin_dir / "memory").is_symlink())
        self.assertTrue((bin_dir / "gate").is_symlink())
        installed = json.loads((self.home / ".claude/settings.json").read_text())
        self.assertEqual(installed["permissions"], settings["permissions"])
        self.assertEqual(
            installed["skipAutoPermissionPrompt"], settings["skipAutoPermissionPrompt"]
        )
        self.assertEqual(installed["hooks"]["SessionStart"][0]["hooks"], [user_hook])
        contents = {
            path: path.read_bytes()
            for path in self.home.rglob("*")
            if path.is_file() and not path.is_symlink()
        }
        self.yuta("install")
        self.assertEqual({path: path.read_bytes() for path in contents}, contents)

    def test_install_rejects_removed_targets_before_writing(self) -> None:
        for name in ("mcp", "opencode", "unknown"):
            with self.subTest(target=name):
                self.yuta("install", "codex", name, status=2)
                for destination in (
                    ".agents/skills",
                    ".claude/skills",
                    ".codex/AGENTS.md",
                    ".local/bin/yuta",
                ):
                    self.assertFalse((self.home / destination).exists())

    def test_install_refuses_skill_collision(self) -> None:
        personal = self.write(".agents/skills/plan/personal", "Owned by user")
        self.yuta("install", status=1)
        self.assertEqual(personal.read_text(), "Owned by user")
        self.assertFalse((personal.parent / "plan").exists())

    def test_install_refuses_malformed_legacy_config(self) -> None:
        claude = self.write(".claude.json", "{")
        self.yuta("install", "claude", status=1)
        self.assertEqual(claude.read_text(), "{")
        codex = self.write(".codex/config.toml", CODEX_START + "\n")
        self.yuta("install", "codex", status=1)
        self.assertEqual(codex.read_text(), CODEX_START + "\n")

    def test_shell_guard_rejections(self) -> None:
        for command in (
            "git push --force origin feat",
            "git push -f",
            "git push --force-with-lease origin main",
            "git push --force-with-lease origin agent/issue-1 main",
            "git push --force-with-lease origin :agent/issue-1",
            "git push --force-with-lease origin HEAD:main",
            "git push --force-with-lease --all origin",
            "git push --force --force-with-lease origin agent/issue-1",
            "git push --force-with-lease",
            'git commit -m "fix: x" --no-verify',
            'git commit -m "fix: x" -m "Assisted-by: Claude <noreply@anthropic.com>"',
            'git commit -m "fix: x" -m "Assisted-by: Claude"',
            'git commit -m "fix: x" --author "Yuta <noreply@anthropic.com>"',
            "git commit -m x --author=Claude",
            'git commit -m "fix: x\n\nCo-authored-by: Claude <noreply@anthropic.com>"',
            'git commit --amend -m "x\n\nCo-authored-by: Claude <c@example.org>"',
            "git commit -m \"$(cat <<'EOF'\nfix: x\n\nCo-authored-by: Claude <c@example.org>\nEOF\n)\"",
            "git commit -F - <<EOF\nfix: x\n\nCo-authored-by: Claude <c@example.org>\nEOF",
            "git commit -F -",
            "git commit -F missing-message.txt",
            'git commit -m "x\n\nGenerated with Claude Code"',
            'git commit -m "unbalanced',
            'git -c user.email=noreply@anthropic.com commit -m x',
            "git -c user.name=Claude commit -m x",
            "git -C . commit -m x --no-verify",
            "git --no-pager commit -m x --no-verify",
            "git --no-pager commit -m x --author Claude",
            "GIT_AUTHOR_NAME=Claude git commit -m x",
            "GIT_COMMITTER_EMAIL=bot@anthropic.com git commit -m x",
            "env GIT_AUTHOR_NAME='Claude Code' git commit -m x",
            "git config alias.ci 'commit --author=Claude'",
            "git -c alias.ci='commit --author=Claude' ci",
            "git config user.name Claude",
            "git reset --hard HEAD~1",
            "rm -rf ~",
            "rm -fr /",
            "rm --force --recursive -- /Users/test",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 2, command=command)
        self.hook("guard-bash", 0, command="rm -rf ./dist")
        self.hook("guard-bash", 0, command="npm install", cwd=self.directory)
        (self.directory / "pnpm-lock.yaml").touch()
        self.hook("guard-bash", 2, command="npm install", workdir=str(self.directory))
        self.hook("guard-bash", 0, command="pnpm install", cwd=self.directory)

    def test_commit_attribution_guard(self) -> None:
        repo = self.repo()
        self.git(repo, "config", "alias.ci", "commit -v")
        self.git(repo, "config", "alias.cl", "commit --author=Claude")
        self.git(repo, "config", "alias.sh", "!git commit -m x --author=Claude")
        message = repo / "message.txt"
        message.write_text("fix: x\n\nCo-authored-by: Claude <c@example.org>\n")
        for command in (
            "git ci -m x --author=Claude",
            "git cl -m x",
            "git sh",
            "git -C . ci -m 'x' -m 'Assisted-by: Claude'",
            "git commit -F message.txt",
            "git commit --file=message.txt",
            "git commit -aF message.txt",
            "git -C . commit -F message.txt",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 2, command=command, cwd=repo)
        clean = repo / "clean.txt"
        clean.write_text("fix: x\n\nCo-authored-by: Dana <dana@example.org>\n")
        for command in (
            'git commit -m "Co-authored-by: Dana <dana@example.org>"',
            'git commit -m "docs: assisted-by policy"',
            'git commit -m "docs: explain generated with banner"',
            'git commit -m "feat: parse --author claude flag"',
            'git commit -m "fix: x\n\nCo-authored-by: Dana <dana@example.org>"',
            "git commit -m \"$(cat <<'EOF'\nfix: x\n\nCo-authored-by: Dana <dana@example.org>\nEOF\n)\"",
            "git commit -F - <<EOF\nfix: x\nEOF",
            "git commit -F clean.txt",
            "git commit --author='Dana <dana@example.org>' -m x",
            "git -c user.name=Dana commit -m x",
            "git -C . commit -m x",
            "git --no-pager commit -m x",
            "GIT_AUTHOR_NAME=Dana git commit -m x",
            "git ci -m x",
            "git config alias.ci 'commit -v'",
            "git status",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 0, command=command, cwd=repo)

    def test_commit_guard_regressions(self) -> None:
        repo = self.repo()
        for command in (
            "mkdir nd && cd nd && git init",
            "git clone https://example.org/r.git d && cd d && git checkout -b agent/issue-1",
            "git worktree add ../w2 && cd ../w2 && git status",
            "git init newd2 && cd newd2 && git status",
            "git -C newd init",
            "git -C /nonexistent status",
            "cd /nonexistent && git status",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 0, command=command, cwd=repo)
        for command in (
            'git commit -m \'docs: remove generated with Claude Code banner\'',
            "git commit -m 'fix(guard): deny noreply@anthropic.com trailers'",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 0, command=command, cwd=repo)
        for command in (
            "git commit -m 'x' -m 'Generated with Claude Code'",
            "git commit -m 'x' -m 'Signed-off-by: Bot <noreply@anthropic.com>'",
            'git commit -m "x\n\nGenerated with [Claude Code](https://claude.ai)"',
            "git commit -m $'x\\n\\nCo-authored-by: Claude <a@b.c>'",
            "git commit -m $'x\\r\\nAssisted-by: Claude'",
            "git commit -m $'Co-authored-by: Claude <a@b.c>'",
            "git commit -m x -F /dev/zero",
            "git commit -m x -F /dev",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 2, command=command, cwd=repo)
        large = repo / "large.txt"
        large.write_text("x" * 70000)
        self.hook("guard-bash", 2, command="git commit -F large.txt", cwd=repo)

    def test_guard_degrades_on_unreadable_paths_and_bad_users(self) -> None:
        repo = self.repo()
        noperm = repo / "noperm"
        (noperm / "inner").mkdir(parents=True)
        noperm.chmod(0)
        self.addCleanup(noperm.chmod, 0o755)
        for command in (
            "cd /root/x && git status",
            "cd /proc/1/root/x && git status",
            "cd noperm/inner && git status",
            "git -C noperm/inner/deeper status",
            f"cd {'a' * 300} && git status",
            f"cd {'/'.join(['d' * 50] * 120)} && git status",
            f"git -C {'a' * 300} status",
            "cd ~nosuchuser && ls",
            "cd ~nosuchuser && git status",
            "git -C ~nosuchuser status",
            "echo git commit \"unbalanced",
            "echo done # git commit -m 'unbalanced",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 0, command=command, cwd=repo)
        for command in (
            "git commit -m 'unbalanced",
            "FOO=1 git commit -m 'unbalanced",
            "env git commit -m 'unbalanced",
            "command git commit -m 'unbalanced",
            "cd noperm/inner && git commit -m x --author=Claude",
            "cd ~nosuchuser && git commit -m x --author=Claude",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 2, command=command, cwd=repo)
        banner = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
        for command in (
            f"git commit -m '{banner}'",
            f"git commit -m 'x\n\n{banner}'",
            f'git commit -m "x\n\n{banner}"',
            "git commit -m 'x' -m '🤖 generated with claude'",
        ):
            with self.subTest(command=command):
                self.hook("guard-bash", 2, command=command, cwd=repo)
        self.hook(
            "guard-bash",
            0,
            command="git commit -m 'docs: remove generated with Claude Code banner'",
            cwd=repo,
        )

    def test_guard_allows_unexpected_failures_for_other_commands(self) -> None:
        sys.path.insert(0, str(ROOT / "ops/local"))
        self.addCleanup(sys.path.remove, str(ROOT / "ops/local"))
        import hook

        def boom(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("boom")

        for command, status in (
            ("ls -la", 0),
            ("cd /tmp && git status", 0),
            ("git status", 0),
            ("git commit -m x", 2),
            ("cd /tmp; git commit -m x", 2),
        ):
            with self.subTest(command=command):
                payload = json.dumps(
                    {"cwd": str(ROOT), "tool_input": {"command": command}}
                )
                stdin = io.StringIO(payload)
                stderr = io.StringIO()
                with (
                    mock.patch.object(hook, "bash_denial", boom),
                    mock.patch.object(sys, "stdin", stdin),
                    mock.patch.object(sys, "stderr", stderr),
                    mock.patch.object(sys, "argv", ["hook", "guard-bash"]),
                ):
                    self.assertEqual(hook.main(), status)

    def test_edit_guard(self) -> None:
        self.hook("guard-edit", 2, file_path="/x/app/.env")
        self.hook("guard-edit", 2, file_path="/x/app/pnpm-lock.yaml")
        self.hook("guard-edit", 0, file_path="/x/app/.env.example")
        self.hook("guard-edit", 0, path="/x/app/README.md")
        self.hook(
            "guard-edit",
            2,
            command="*** Begin Patch\n*** Add File: .env\n+example\n*** End Patch",
        )
        self.hook(
            "guard-edit",
            0,
            command="*** Begin Patch\n*** Add File: .env.example\n+example\n*** End Patch",
        )
        self.yuta("hook", "guard-bash", data="{", status=2)

    def test_gate_and_hygiene_enforcement(self) -> None:
        repo = self.repo()
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        source = repo / "a.ts"
        source.write_text("// note\nconst a = 1\n")
        self.git(repo, "add", "a.ts")
        self.hook("guard-bash", 2, command="git commit -m x", cwd=repo)
        source.write_text("// eslint-disable-next-line no-console\nconst a = 1\n")
        self.git(repo, "add", "a.ts")
        self.hook("guard-bash", 0, command="git commit -m x", cwd=repo)
        self.git(repo, "commit", "-q", "-m", "ok")
        self.hook("guard-bash", 2, command="git push origin feat/x", cwd=repo)
        self.hook(
            "guard-bash", 0, command="git push origin --delete feat/old", cwd=repo
        )
        self.hook("guard-bash", 0, command="git push --dry-run origin feat/x", cwd=repo)
        self.yuta("gate", cwd=repo)
        for args in (
            "origin feat/x",
            "github main",
            "--force-with-lease origin agent/issue-408-r2",
            "--force-with-lease=agent/issue-408-r2 origin agent/issue-408-r2",
            "--force-with-lease origin HEAD:agent/issue-12-r3",
        ):
            with self.subTest(args=args):
                self.hook("guard-bash", 0, command=f"git push {args}", cwd=repo)
        (repo / "docs").mkdir()
        (repo / "docs/guide.md").write_text("x\n")
        self.git(repo, "add", "docs")
        self.git(repo, "commit", "-q", "-m", "docs")
        self.yuta("gate", cwd=repo)
        self.hook("guard-bash", 2, command="git push origin feat/x", cwd=repo)

    def test_verification_template(self) -> None:
        repo = self.repo()
        self.yuta("verification-skill", str(repo))
        self.yuta("verify-app", "test", cwd=repo)
        skill = repo / ".claude/skills/verify-app"
        feature = skill / "references/features/example-feature.md"
        self.assertIn("## Sub-features", feature.read_text())
        self.assertIn(
            "multi-surface-journeys.md", feature.with_name("README.md").read_text()
        )
        self.yuta("verify-app", "doctor", cwd=repo, status=1)
        config = {
            "origin": "https://example.com",
            "devCommand": "x",
            "testData": "x",
            "auth": "x",
        }
        (skill / "config.json").write_text(json.dumps(config))
        self.yuta("verify-app", "doctor", cwd=repo, status=1)
        config["origin"] = "http://localhost:3000/"
        (skill / "config.json").write_text(json.dumps(config))
        self.assertEqual(
            json.loads(self.yuta("verify-app", "doctor", cwd=repo))["origin"],
            "http://localhost:3000",
        )
        self.yuta("verify-app", "invalid", cwd=repo, status=2)
        nested = repo / "nested"
        nested.mkdir()
        self.yuta("verification-skill", str(nested), status=2)
        self.yuta("verification-skill", str(repo), status=1)
        (skill / "control-app.py").rename(skill / "control-app.mjs")
        self.yuta("verify-app", "doctor", cwd=repo, status=1)

    def test_configuration_cli(self) -> None:
        self.assertTrue(self.yuta("version").startswith("yuta "))
        self.assertIn("usage: yuta ", self.yuta("help"))
        self.yuta("bogus", status=1)
        self.assertEqual(self.yuta("config", "path").strip(), str(self.config))
        self.yuta("config", "init")
        self.yuta("config", "init", status=1)
        self.assertEqual(
            json.loads(self.yuta("config", "show"))["owner"], "your-github-login"
        )
        self.config.write_text('{"run":{"backend":"opencode"}}')
        self.yuta("run", status=1)
        self.config.write_text("{bad")
        self.yuta("doctor", status=1)

    def test_automation_read_only_commands(self) -> None:
        self.config.parent.mkdir()
        self.config.write_text(
            json.dumps({"state_dir": str(self.directory / "state"), "owner": "test"})
        )
        self.assertEqual(self.yuta("scan", "--dry-run").strip(), "NOTHING")
        self.assertIsInstance(json.loads(self.yuta("health")), dict)
        self.yuta("queue")
        self.yuta("memguard", "--help")
        self.yuta("sidecar", status=2)
        self.yuta("sidecar", sys.executable, "-c", "raise SystemExit(7)", status=7)

    def test_workspace_gate_uses_pnpm_without_a_local_lockfile(self) -> None:
        repo = self.repo()
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        (repo / "package.json").write_text('{"scripts":{"build":"vite build"}}')
        self.assertIn("pnpm run build", self.yuta("gate", "--plan", cwd=repo))

    def test_worktree_checks_do_not_stamp(self) -> None:
        repo = self.repo()
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        source = repo / "untracked.py"
        source.write_text("try:\n    run()\nexcept:\n    raise\n")
        self.yuta("gate", "--worktree", cwd=repo, status=1)
        source.write_text("run()\n")
        self.yuta("gate", "--worktree", cwd=repo)
        self.yuta("gate", "--check", cwd=repo, status=1)
        self.yuta("gate", cwd=repo, status=2)
        self.git(repo, "add", ".")
        (repo / "staged.ts").write_text("// @ts-nocheck\n")
        self.git(repo, "add", ".")
        self.yuta("gate", "--worktree", cwd=repo, status=1)

    def test_review_trigger_rechecks_revisions(self) -> None:
        actions = self.automation()
        self.env["CI_STATE"] = "SUCCESS"
        self.env["OPEN_MAINTENANCE"] = "1"
        config = json.loads(self.config.read_text())
        config["approver"]["trigger"] = ["paseo", "run", "{review}"]
        self.config.write_text(json.dumps(config))
        for head in ("a", "a", "b"):
            self.env["HEAD_OID"] = head * 40
            self.yuta("scan", "--trigger")
        first, second = actions.read_text().splitlines()
        self.assertIn("a" * 40, json.loads(first)[-1])
        self.assertIn("b" * 40, json.loads(second)[-1])

    def test_quality_ratchet(self) -> None:
        repo = self.repo()
        source = repo / "input.ts"
        source.write_text("let previous: any\nlet retained: any\n")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "baseline")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        source.write_text("let retained: any\nconst allowed = any\n")
        self.git(repo, "commit", "-qam", "remove one")
        self.yuta("gate", cwd=repo)
        self.assertEqual(
            len(json.loads(self.yuta("quality", "baseline", cwd=repo))["findings"]), 2
        )
        source.write_text("let retained: any\nlet replacement: any\n")
        self.git(repo, "commit", "-qam", "replace debt")
        findings = json.loads(self.yuta("quality", "diff", cwd=repo, status=1))[
            "findings"
        ]
        self.assertEqual(
            findings, [{"path": "input.ts", "line": 2, "rule": "explicit-any"}]
        )
        self.yuta("gate", cwd=repo, status=1)
        self.yuta("gate", "--check", cwd=repo, status=1)
        self.yuta("quality", "baseline", "--base", "missing", cwd=repo, status=1)

    def automation(self) -> Path:
        repo = self.repo()
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "base")
        self.config.parent.mkdir()
        self.config.write_text(
            json.dumps(
                {
                    "state_dir": str(self.directory / "state"),
                    "agents": {"min_mem_mb": 0, "min_disk_gb": 0},
                    "issues": {
                        "repos": ["app/web"],
                        "auto_approve_repos": ["app/web"],
                        "checkouts": {"app/web": str(repo)},
                    },
                    "approver": {"repos": ["app/web"]},
                    "merge": {"authors": ["worker"]},
                }
            )
        )
        self.env["PATH"] = str(self.home / "bin") + os.pathsep + self.env["PATH"]
        self.env["HEAD_OID"] = "a" * 40
        self.env["CI_STATE"] = "PENDING"
        tool = self.write(
            "bin/gh",
            """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
pr = dict(number=5, state="OPEN", headRefName="agent/issue-4", headRefOid=os.environ["HEAD_OID"],
          baseRefName="main", author={"login":"worker"}, labels=[{"name":"hold"}] if os.environ.get("HELD") else [], isDraft=False,
          mergeable="MERGEABLE", mergeStateStatus="CLEAN", isCrossRepository=False,
          url="example", statusCheckRollup=[{"state":os.environ["CI_STATE"]}])
if args[:2] == ["workspace", "ls"]:
    print(json.dumps([{"isolation":"worktree","cwd":os.environ["WORKSPACE"],"workspaceId":"workspace","project":"web"}]))
elif args[:2] == ["pr","list"] and "WORKSPACE" in os.environ:
    print(json.dumps([dict(pr, headRefName="agent/issue-4", body="Refs #4")]))
elif args[:2] == ["pr","list"] and os.environ.get("RETRY"):
    print(json.dumps([dict(pr, state="MERGED"),dict(pr, headRefName="agent/issue-42")]))
elif args[:2] == ["issue","list"] and os.environ.get("RETRY"):
    print(json.dumps([{"number":4,"author":{"login":"owner"},"labels":[{"name":"rust"}]}]))
elif args[:2] == ["issue","view"]:
    print(json.dumps({"number":4,"author":{"login":"owner"},"labels":[],"comments":[],"state":"OPEN"}))
elif args[:2] == ["pr","view"]:
    if os.environ.get("FAIL_PR_READ"):
        sys.exit(1)
    print(json.dumps(pr))
elif args[:2] in (["pr","merge"], ["issue","close"], ["workspace","archive"]) or args[0] == "run":
    with (Path.home() / "actions").open("a") as stream:
        print(json.dumps(args), file=stream)
elif args[0] == "usage":
    print(json.dumps([{"sourceId":"codex","report":{"status":"available","windows":[{"id":"weekly","remainingPct":95}]}}]))
elif args[:2] == ["pr","list"] and os.environ.get("OPEN_MAINTENANCE"):
    print(json.dumps([dict(pr, headRefName="agent/maintain-20261210")]))
elif args[0] == "ls" or args[1] == "list":
    print("[]")
elif args[:2] == ["repo","view"]:
    print("app")
elif args[:2] != ["script","stop"]:
    sys.exit(2)
""",
        )
        tool.chmod(0o755)
        (tool.parent / "paseo").symlink_to(tool)
        return self.home / "actions"

    def test_archive_preserves_open_issue(self) -> None:
        actions = self.automation()
        workspace = self.home / ".paseo/worktrees/issue"
        workspace.parent.mkdir(parents=True)
        (self.directory / "scratch").rename(workspace)
        self.git(workspace, "switch", "-c", "agent/issue-4")
        self.env["WORKSPACE"] = str(workspace)
        self.env["HEAD_OID"] = self.git(workspace, "rev-parse", "HEAD").strip()
        self.yuta("reap")
        self.assertEqual(
            json.loads(actions.read_text()), ["workspace", "archive", "workspace"]
        )

    def test_retry_scope(self) -> None:
        actions = self.automation()
        config = json.loads(self.config.read_text())
        config["owner"] = "owner"
        config["issues"]["auto_approve_repos"] = []
        config["issues"]["retry_repos"] = ["app/web"]
        config["issues"]["no_retry"] = ["app/web#4"]
        self.config.write_text(json.dumps(config))
        self.env["RETRY"] = "1"
        self.yuta("dispatch")
        self.assertFalse(actions.exists())
        config["issues"]["no_retry"] = []
        self.config.write_text(json.dumps(config))
        self.yuta("dispatch")
        self.assertIn("agent/issue-4-r2", json.loads(actions.read_text())[-1])

    def test_pending_queue_requires_original_manual_head(self) -> None:
        actions = self.automation()
        config = json.loads(self.config.read_text())
        config["issues"]["auto_approve_repos"] = []
        self.config.write_text(json.dumps(config))
        self.yuta("merge", "app/web", "5")
        self.env["CI_STATE"] = "UNRECOGNIZED"
        self.yuta("queue")
        self.env["HEAD_OID"] = "b" * 40
        self.env["CI_STATE"] = "SUCCESS"
        self.assertIn("app/web#5", self.yuta("queue"))
        self.assertFalse(actions.exists())

    def test_pending_queue_resumes(self) -> None:
        actions = self.automation()
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"])
        self.yuta("queue")
        self.assertFalse(actions.exists())
        self.env["FAIL_PR_READ"] = "1"
        self.yuta("queue")
        del self.env["FAIL_PR_READ"]
        self.env["CI_STATE"] = "SUCCESS"
        self.yuta("queue")
        self.assertEqual(json.loads(actions.read_text())[-1], self.env["HEAD_OID"])

    def test_held_pr_remains_blocked(self) -> None:
        actions = self.automation()
        self.env.update(HELD="1", OPEN_MAINTENANCE="1", CI_STATE="SUCCESS")
        self.assertEqual(self.yuta("scan", "--dry-run").strip(), "NOTHING")
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"], status=1)
        self.assertFalse(actions.exists())

    def test_unavailable_app_does_not_switch_accounts(self) -> None:
        actions = self.automation()
        self.env["CI_STATE"] = "SUCCESS"
        self.write(".config/yuta-github-app/app.json", "{}")
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"], status=1)
        self.assertFalse(actions.exists())

    def test_automatic_review(self) -> None:
        actions = self.automation()
        head = self.env["HEAD_OID"]
        merge = ("merge", "app/web", "5")
        self.yuta(*merge, status=1)
        self.yuta(*merge, "--reviewed", "b" * 40, status=1)
        self.yuta(*merge, "--reviewed", head)
        self.env["HEAD_OID"] = "c" * 40
        self.env["CI_STATE"] = "SUCCESS"
        self.yuta("queue")
        self.assertFalse(actions.exists())
        self.env["CI_STATE"] = "PENDING"
        self.yuta(*merge, "--reviewed", self.env["HEAD_OID"])
        self.env["CI_STATE"] = "SUCCESS"
        self.yuta("queue")
        self.assertEqual(
            json.loads(actions.read_text())[-2:],
            ["--match-head-commit", self.env["HEAD_OID"]],
        )

    def test_automatic_maintenance(self) -> None:
        actions = self.automation()
        self.yuta("maintain", "--dry-run")
        self.assertFalse(actions.exists())
        self.yuta("dispatch")
        self.yuta("maintain")
        self.assertEqual(len(actions.read_text().splitlines()), 1)
        self.assertIn("maintenance: app/web", json.loads(actions.read_text()))

    def test_maintenance_review_dry_run(self) -> None:
        actions = self.automation()
        self.env["CI_STATE"] = "SUCCESS"
        self.env["OPEN_MAINTENANCE"] = "1"
        config = json.loads(self.config.read_text())
        config["approver"]["trigger"] = ["paseo", "run"]
        self.config.write_text(json.dumps(config))
        self.assertIn("app/web#5", self.yuta("scan", "--trigger", "--dry-run"))
        self.yuta("maintain")
        self.assertFalse(actions.exists())

    def test_revision_cannot_merge_or_skip_capacity(self) -> None:
        actions = self.automation()
        head = self.env["HEAD_OID"]
        config = json.loads(self.config.read_text())
        config["agents"]["max_parallel"] = 0
        self.config.write_text(json.dumps(config))
        self.yuta("changes", "app/web", "5", head, "duplicate state", status=1)
        self.assertFalse(actions.exists())
        config["agents"]["max_parallel"] = 2
        self.config.write_text(json.dumps(config))
        self.yuta("changes", "app/web", "5", head, "duplicate state")
        self.env["CI_STATE"] = "SUCCESS"
        self.yuta("merge", "APP/WEB", "5", "--reviewed", head, status=1)
        self.assertEqual(len(actions.read_text().splitlines()), 1)

    def test_revision_budget(self) -> None:
        actions = self.automation()
        for char, status in (("a", 0), ("a", 0), ("b", 0), ("c", 1)):
            self.env["HEAD_OID"] = char * 40
            self.yuta(
                "changes",
                "app/web",
                "5",
                char * 40,
                "app.py:5 duplicate state",
                status=status,
            )
        self.yuta("changes", "app/web", "5", "d" * 40, "stale", status=1)
        self.assertEqual(len(actions.read_text().splitlines()), 2)

    def test_forward(self) -> None:
        self.yuta("forward", "65536", "80", status=2)
        with socket.socket() as upstream, socket.socket() as reserved:
            upstream.bind(("127.0.0.1", 0))
            upstream.listen(1)
            upstream.settimeout(5)
            reserved.bind(("127.0.0.1", 0))
            listen = reserved.getsockname()[1]
            target = upstream.getsockname()[1]
            reserved.close()
            proxy = subprocess.Popen(
                [sys.executable, str(YUTA), "forward", str(listen), str(target)],
                env=self.env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                deadline = time.monotonic() + 5
                while True:
                    try:
                        client = socket.create_connection(
                            ("127.0.0.1", listen), timeout=1
                        )
                        break
                    except ConnectionRefusedError:
                        if proxy.poll() is not None or time.monotonic() > deadline:
                            raise
                        time.sleep(0.025)
                with client:
                    client.sendall(b"ping")
                    remote, _ = upstream.accept()
                    with remote:
                        remote.settimeout(5)
                        with (
                            remote.makefile("rb") as incoming,
                            client.makefile("rb") as outgoing,
                        ):
                            self.assertEqual(incoming.read(4), b"ping")
                            remote.sendall(b"pong")
                            self.assertEqual(outgoing.read(4), b"pong")
            finally:
                proxy.terminate()
                proxy.wait(timeout=5)


if __name__ == "__main__":
    unittest.main(argv=["yuta test", *sys.argv[1:]])
