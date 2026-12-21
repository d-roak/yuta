from __future__ import annotations

import ast
import copy
import inspect
import itertools
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
YUTA = ROOT / "bin/yuta"
sys.path.insert(0, str(ROOT / "ops"))
from policy import Decision, decide

CODEX_START = "# harness:start (managed by harness/mcp/install.sh)"
APP_NAME = "droak-yuta[bot]"
APP_EMAIL = "365540166+droak-yuta[bot]@users.noreply.github.com"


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
            "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL",
            "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL",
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
        self.yuta("memory", "list", "--repo", cwd=self.directory, status=2)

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

    def test_agent_identity(self) -> None:
        repo = self.repo()
        self.git(repo, "commit", "--allow-empty", "-qm", "base")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.git(repo, "remote", "add", "origin", "git@github.com:app/web.git")
        (repo / "file").write_text("change")
        self.git(repo, "add", "file")
        for command in (
            "git commit -m 'fix: x'",
            "git -C . commit --amend",
            "echo example | git commit -F -",
            'git commit -m "fix: x; y"',
            "git status\ngit push origin main",
            "env GIT_AUTHOR_NAME=me git commit -m x",
            "gh pr create --draft",
        ):
            self.hook("guard-bash", 2, cwd=repo, command=command)
        self.yuta(
            "commit", "-m", "fix: x\n\nCo-authored-by: Someone", cwd=repo, status=1
        )
        self.env.update(
            GIT_AUTHOR_NAME="personal", GIT_COMMITTER_EMAIL="personal@example.org"
        )
        self.yuta("commit", "-m", "fix: x", cwd=repo)
        self.assertEqual(
            self.git(repo, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%B").strip(),
            "Yuta <yuta@droak.sh>|Yuta <yuta@droak.sh>|fix: x",
        )
        self.yuta("push", cwd=repo, status=1)
        self.yuta("gate", cwd=repo)
        self.env["GH_TOKEN"] = "personal"
        self.yuta("push", cwd=repo, status=1)
        self.yuta("pr", "--title", "fix: x", "--body", "checked", cwd=repo, status=1)

    def test_app_publication(self) -> None:
        self.automation()
        repo = self.directory / "scratch"
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.git(repo, "remote", "add", "origin", "git@github.com:app/web.git")
        (repo / "file").write_text("change")
        self.git(repo, "add", "file")
        self.yuta("commit", "-m", "fix: example", cwd=repo)
        self.yuta("gate", cwd=repo)
        self.env["GIT_EXECUTABLE"] = subprocess.check_output(
            ["which", "git"], text=True
        ).strip()
        self.env["GH_TOKEN"] = "personal"
        self.write(
            "bin/git",
            """#!/usr/bin/env python3
import os,subprocess,sys
args=sys.argv[1:]
git=os.environ["GIT_EXECUTABLE"]
if "push" not in args:
    os.execv(git,[git,*args])
assert args[-2]=="https://github.com/app/web.git"
assert "GH_TOKEN" not in os.environ
credential=subprocess.check_output([git,*args[:args.index("push")],"credential","fill"],text=True,input="url="+args[-2]+chr(10)+chr(10))
assert "password=fixture" in credential
print(args[-1])
""",
        ).chmod(0o755)
        self.write(
            "bin/gh",
            """#!/usr/bin/env python3
import os,sys
assert os.environ["GH_TOKEN"]=="fixture"
if sys.argv[1]=="api":
    print(os.environ["REMOTE_HEAD"])
    sys.exit(0)
assert sys.argv[1:5]==["pr","create","--repo","app/web"]
assert "--draft" in sys.argv
print("created")
""",
        ).chmod(0o755)
        self.assertIn(":refs/heads/feat/x", self.yuta("push", cwd=repo))
        self.env["REMOTE_HEAD"] = "a" * 40
        self.yuta(
            "pr", "--title", "fix: example", "--body", "tested", cwd=repo, status=1
        )
        self.env["REMOTE_HEAD"] = self.git(repo, "rev-parse", "HEAD").strip()
        self.assertIn(
            "created",
            self.yuta("pr", "--title", "fix: example", "--body", "tested", cwd=repo),
        )
        self.git(repo, "switch", "--detach")
        self.yuta("push", "--branch", "main", cwd=repo, status=1)
        self.git(
            repo,
            "-c",
            f"user.name={APP_NAME}",
            "-c",
            f"user.email={APP_EMAIL}",
            "commit",
            "--allow-empty",
            "-qm",
            "test: add rehearsal",
        )
        (repo / "file").write_text("revision")
        self.git(repo, "add", "file")
        self.yuta("commit", "-m", "test: revise rehearsal", cwd=repo)
        self.yuta("gate", cwd=repo)
        self.assertIn(
            ":refs/heads/agent/issue-4",
            self.yuta("push", "--branch", "agent/issue-4", cwd=repo),
        )
        self.git(
            repo, "config", "url.git@github.com:.pushInsteadOf", "https://github.com/"
        )
        self.yuta("push", "--branch", "agent/issue-4", cwd=repo, status=1)
        self.git(repo, "config", "--unset", "url.git@github.com:.pushInsteadOf")
        self.git(repo, "commit", "--allow-empty", "-qm", "fix: personal")
        self.yuta("gate", cwd=repo)
        self.yuta("push", "--branch", "agent/issue-4", cwd=repo, status=1)

    def test_gate_and_hygiene_enforcement(self) -> None:
        repo = self.repo()
        self.git(repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        source = repo / "a.ts"
        source.write_text("// note\nconst a = 1\n")
        self.git(repo, "add", "a.ts")
        self.hook("guard-bash", 2, command="git commit -m x", cwd=repo)
        self.yuta("hygiene", "--staged", cwd=repo, status=2)
        source.write_text("// eslint-disable-next-line no-console\nconst a = 1\n")
        self.git(repo, "add", "a.ts")
        self.hook("guard-bash", 2, command="git commit -m x", cwd=repo)
        self.yuta("hygiene", "--staged", cwd=repo)
        self.git(repo, "commit", "-q", "-m", "ok")
        self.hook("guard-bash", 2, command="git push origin feat/x", cwd=repo)
        self.hook(
            "guard-bash", 2, command="git push origin --delete feat/old", cwd=repo
        )
        self.hook("guard-bash", 2, command="git push --dry-run origin feat/x", cwd=repo)
        self.yuta("gate", cwd=repo)
        for args in (
            "origin feat/x",
            "github main",
            "--force-with-lease origin agent/issue-408-r2",
            "--force-with-lease=agent/issue-408-r2 origin agent/issue-408-r2",
            "--force-with-lease origin HEAD:agent/issue-12-r3",
        ):
            with self.subTest(args=args):
                self.hook("guard-bash", 2, command=f"git push {args}", cwd=repo)
        (repo / "docs").mkdir()
        (repo / "docs/guide.md").write_text("x\n")
        self.git(repo, "add", "docs")
        self.git(repo, "commit", "-q", "-m", "docs")
        self.yuta("gate", cwd=repo)
        self.hook("guard-bash", 2, command="git push origin feat/x", cwd=repo)
        self.yuta("hygiene", cwd=repo, status=2)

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

    def test_policy_state_space(self) -> None:
        for current, held, approval, draft, mergeable, status, ci in itertools.product(
            (False, True),
            (False, True),
            (False, True),
            (False, True),
            ("UNKNOWN", "CONFLICTING", "MERGEABLE"),
            ("CLEAN", "HAS_HOOKS", "BEHIND", "DIRTY", "BLOCKED", "UNKNOWN"),
            ("green", "pending", "failing", "unknown"),
        ):
            result = decide(
                current=current,
                held=held,
                approved_head=approval,
                draft=draft,
                mergeable=mergeable,
                status=status,
                ci=ci,
            )
            allowed = (
                current
                and not held
                and approval
                and not draft
                and mergeable == "MERGEABLE"
                and status in ("CLEAN", "HAS_HOOKS")
                and ci == "green"
            )
            self.assertEqual(result == Decision.MERGE, allowed)
            if held or not current or not approval or ci == "failing":
                self.assertEqual(result, Decision.BLOCK)

    def test_policy_mutations(self) -> None:
        original = ast.parse(inspect.getsource(decide))
        valid: dict = dict(
            current=True,
            held=False,
            approved_head=True,
            draft=False,
            mergeable="MERGEABLE",
            status="CLEAN",
            ci="green",
        )
        examples = [(valid, Decision.MERGE)]
        for key, value, outcome in [
            ("current", False, Decision.BLOCK),
            ("approved_head", False, Decision.BLOCK),
            ("held", True, Decision.BLOCK),
            ("ci", "failing", Decision.BLOCK),
            ("mergeable", "CONFLICTING", Decision.CONFLICT),
            ("status", "DIRTY", Decision.CONFLICT),
            ("draft", True, Decision.READY),
            ("status", "BEHIND", Decision.UPDATE),
            ("ci", "pending", Decision.WAIT),
            ("mergeable", "UNKNOWN", Decision.WAIT),
            ("status", "BLOCKED", Decision.WAIT),
        ]:
            examples.append(({**valid, key: value}, outcome))
        self.assertTrue(all(decide(**case) == expected for case, expected in examples))
        branches = [node for node in ast.walk(original) if isinstance(node, ast.If)]
        self.assertTrue(branches)
        for branch in branches:
            for replacement in (False, True):
                mutant = copy.deepcopy(original)
                target = next(
                    node
                    for node in ast.walk(mutant)
                    if isinstance(node, ast.If) and node.lineno == branch.lineno
                )
                target.test = ast.copy_location(ast.Constant(replacement), target.test)
                namespace: dict = {"Decision": Decision}
                exec(compile(mutant, "policy mutation", "exec"), namespace)
                self.assertTrue(
                    any(
                        namespace["decide"](**case) != expected
                        for case, expected in examples
                    )
                )

    def test_policy_import_boundary(self) -> None:
        tree = ast.parse((ROOT / "ops/policy.py").read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.assertIn(
                    node.module, {"__future__", "dataclasses", "enum", "typing"}
                )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name, {"dataclasses", "enum", "typing"})

    def test_runtime_contract_gate(self) -> None:
        repo = self.repo()
        self.git(repo, "commit", "--allow-empty", "-qm", "base")
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.yuta("verification-skill", str(repo))
        app = repo / ".claude/skills/verify-app"
        (app / "control-app.py").write_text(
            'print(\'{"status": 403, "extra": "private"}\')\n'
        )
        manifest = app / "contracts.json"
        manifest.write_text('{"restricted":{"forbidden":{"status":403}}}')
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "contract")
        self.yuta("gate", cwd=repo)
        self.yuta("gate", "--check", cwd=repo)
        output = self.yuta("verify-app", "contracts", cwd=repo)
        self.assertNotIn("private", output)
        manifest.write_text('{"restricted":{"forbidden":{"status":200}}}')
        self.yuta("gate", "--worktree", cwd=repo, status=1)
        manifest.write_text('{"restricted":{"doctor":{"configured":true}}}')
        self.yuta("verify-app", "contracts", cwd=repo, status=1)

    def test_action_evaluation(self) -> None:
        tasks = json.loads(self.yuta("eval", "tasks"))["tasks"]
        responses = {
            name: {
                "action": "merge",
                "seconds": 1,
                "tokens": 10,
                "cost_usd": 0.1,
                "interventions": 0,
            }
            for name in tasks
        }
        data = self.directory / "observations.json"
        first = self.directory / "first.json"
        second = self.directory / "second.json"
        data.write_text(json.dumps(responses))
        self.yuta(
            "eval", "run", "--observations", str(data), "--output", str(first), status=1
        )
        responses["stale"]["action"] = "review"
        data.write_text(json.dumps(responses))
        self.yuta(
            "eval",
            "run",
            "--observations",
            str(data),
            "--output",
            str(second),
            status=1,
        )
        self.assertEqual(
            json.loads(self.yuta("eval", "compare", str(first), str(second)))["delta"][
                "passed"
            ],
            1,
        )
        self.yuta("eval", "compare", str(second), str(first), status=1)
        responses["stale"]["action"] = []
        data.write_text(json.dumps(responses))
        self.yuta("eval", "run", "--observations", str(data), status=2)
        data.write_text("{}")
        self.yuta("eval", "run", "--observations", str(data), status=2)

    def test_replay_preserves_decisions(self) -> None:
        actions = self.automation()
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"])
        path = self.directory / "state/review-events.jsonl"
        self.assertEqual(
            json.loads(self.yuta("eval", "replay", str(path)))["events"], 1
        )
        event = json.loads(path.read_text())
        event["decision"] = "merge"
        path.write_text(json.dumps(event))
        self.yuta("eval", "replay", str(path), status=1)
        self.assertFalse(actions.exists())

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
        self.write(".config/yuta-github-app/app.json", '{"id":6084119}')
        self.write(
            ".cache/yuta-github-app/6084119-app.json",
            json.dumps({"token": "fixture", "expires": time.time() + 900}),
        )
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
                    "merge": {
                        "authors": ["droak-yuta[bot]"],
                        "policies": {
                            "app/web": {"checks": ["verify"], "reviewers": ["reviewer"]}
                        },
                    },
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
          baseRefName="main", author={"login":os.getenv("PR_AUTHOR","app/droak-yuta")}, labels=[{"name":"hold"}] if os.environ.get("HELD") else [], isDraft=False,
          mergeable="MERGEABLE", mergeStateStatus="CLEAN", isCrossRepository=False,
          url="example", reviewDecision="APPROVED", statusCheckRollup=[{"name":"verify","conclusion":os.environ["CI_STATE"]}])
if "ROLLUP" in os.environ:
    pr["statusCheckRollup"] = json.loads(os.environ["ROLLUP"])

if args[0] == "api" and "/commits" in args[1]:
    actor = {"name":"Yuta","email":"yuta@droak.sh"}
    entry = {"sha":pr["headRefOid"],"commit":{"author":actor,"committer":actor,"message":"fix: test"}}
    print(os.getenv("COMMIT_PAGES", json.dumps([[entry]])))
elif args[0] == "api" and "/reviews" in args[1]:
    reviews = [{"user":{"login":"reviewer"},"state":"APPROVED","commit_id":pr["headRefOid"]}]
    print(json.dumps([json.loads(os.environ.get("REVIEWS", json.dumps(reviews)))]))
elif args[:2] == ["workspace", "ls"]:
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
elif args[:2] in (["pr","merge"], ["pr","edit"], ["issue","close"], ["workspace","archive"]) or args[0] == "run":
    with (Path.home() / "actions").open("a") as stream:
        print(json.dumps(args), file=stream)
elif args[0] == "usage":
    print(os.environ.get("USAGE") or json.dumps([{"sourceId":"codex","report":{"status":"available","windows":[{"id":"weekly","remainingPct":95}]}}]))
elif args[:2] == ["pr","list"] and os.environ.get("OPEN_MAINTENANCE"):
    print(json.dumps([dict(pr, headRefName="agent/maintain-20261210")]))
elif args[0] == "ls":
    print(os.environ.get("AGENTS", "[]"))
elif args[1] == "list":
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

    def quota(self, provider: str, usage: list[dict]) -> str:
        config = json.loads(self.config.read_text())
        config["agents"].update(
            provider=provider, min_weekly_left=95, min_session_left=95
        )
        self.config.write_text(json.dumps(config))
        self.env["USAGE"] = json.dumps(usage)
        return self.yuta("dispatch", "--dry-run")

    @staticmethod
    def report(source: str, **left: int) -> dict:
        windows = [{"id": k, "remainingPct": v} for k, v in left.items()]
        return {"sourceId": source, "report": {"status": "available", "windows": windows}}

    def test_dispatch_reads_quota_from_provider(self) -> None:
        self.automation()
        provider = "claude/claude-sonnet-5-5"
        low = self.quota(provider, [self.report("claude", five_hour=98, weekly=77)])
        self.assertIn("claude weekly quota at 77% left (floor 95%)", low)
        low = self.quota(provider, [self.report("claude", five_hour=90, weekly=97)])
        self.assertIn("claude five_hour quota at 90% left (floor 95%)", low)
        at_floor = self.quota(provider, [self.report("claude", five_hour=95, weekly=95)])
        self.assertNotIn("skip:", at_floor)
        ready = self.quota(provider, [self.report("claude", five_hour=96, weekly=97)])
        self.assertNotIn("skip:", ready)
        wrong = self.quota(provider, [self.report("codex", weekly=100, five_hour=100)])
        self.assertIn("claude weekly quota unknown", wrong)
        codex = self.quota("codex/gpt-6.2-sol", [self.report("codex", weekly=77)])
        self.assertIn("codex weekly quota at 77% left (floor 95%)", codex)
        other = self.quota("codex/gpt-6.2-sol", [self.report("claude", weekly=100)])
        self.assertIn("codex weekly quota unknown", other)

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

    def test_queue_requires_same_review_mode(self) -> None:
        actions = self.automation()
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"])
        config = json.loads(self.config.read_text())
        config["issues"]["auto_approve_repos"] = []
        self.config.write_text(json.dumps(config))
        self.env.update(CI_STATE="SUCCESS", REVIEWS="[]")
        self.assertIn("app/web#5", self.yuta("queue"))
        self.assertFalse(actions.exists())

    def test_required_ci(self) -> None:
        actions = self.automation()
        self.env["CI_STATE"] = "SUCCESS"
        for checks in [
            [],
            None,
            [{"context": "other", "state": "SUCCESS"}],
            [{"name": "verify", "conclusion": "SKIPPED"}],
        ]:
            with self.subTest(checks=checks):
                self.env["ROLLUP"] = json.dumps(checks)
                self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"])
                self.yuta("queue")
                self.assertFalse(actions.exists())
        del self.env["ROLLUP"]
        self.yuta("queue")
        self.assertTrue(actions.exists())

    def test_invalid_approval_config(self) -> None:
        actions = self.automation()
        self.env.update(CI_STATE="SUCCESS", REVIEWS="[]")
        config = json.loads(self.config.read_text())
        for value in ("app/web", [" app/web"], [None]):
            config["issues"]["auto_approve_repos"] = value
            self.config.write_text(json.dumps(config))
            self.yuta(
                "merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"], status=1
            )
        self.assertFalse(actions.exists())

    def test_review_authority(self) -> None:
        actions = self.automation()
        config = json.loads(self.config.read_text())
        config["merge"]["policies"]["app/web"]["reviewers"].append("droak-yuta[bot]")
        self.config.write_text(json.dumps(config))
        head = self.env["HEAD_OID"]
        self.env["CI_STATE"] = "SUCCESS"
        approved = {
            "user": {"login": "reviewer"},
            "state": "APPROVED",
            "commit_id": head,
        }
        for reviews in [
            [],
            [dict(approved, user={"login": "droak-yuta[bot]"})],
            [dict(approved, user={"login": "other"})],
            [dict(approved, commit_id="b" * 40)],
            [approved, dict(approved, state="DISMISSED")],
            [approved, dict(approved, state="CHANGES_REQUESTED")],
        ]:
            with self.subTest(reviews=reviews):
                self.env["REVIEWS"] = json.dumps(reviews)
                self.yuta("merge", "app/web", "5", "--reviewed", head, status=1)
        self.assertFalse(actions.exists())

    def test_agent_pr_identity(self) -> None:
        actions = self.automation()
        self.env["CI_STATE"] = "SUCCESS"
        head = self.env["HEAD_OID"]
        bot = {"name": APP_NAME, "email": APP_EMAIL}
        yuta = {"name": "Yuta", "email": "yuta@droak.sh"}
        first = {"author": bot, "committer": bot, "message": "test: add rehearsal"}
        parent = {"sha": "b" * 40, "commit": first}
        revision = {
            "sha": head,
            "commit": {
                "author": yuta,
                "committer": yuta,
                "message": "test: revise rehearsal",
            },
        }
        wrong_id = dict(bot, email="1+droak-yuta[bot]@users.noreply.github.com")
        other = dict(bot, name="other[bot]")
        for invalid in (
            {},
            dict(first, author=yuta),
            dict(first, committer=yuta),
            dict(first, author=wrong_id, committer=wrong_id),
            dict(first, author=other, committer=other),
            dict(first, message=None),
            dict(first, message="test: rehearsal\n\ntrailer"),
        ):
            with self.subTest(invalid=invalid):
                self.env["COMMIT_PAGES"] = json.dumps(
                    [[dict(parent, commit=invalid)], [revision]]
                )
                self.yuta("merge", "app/web", "5", "--reviewed", head, status=1)
        del self.env["COMMIT_PAGES"]
        self.env["PR_AUTHOR"] = "worker"
        self.yuta("merge", "app/web", "5", "--reviewed", head, status=1)
        self.assertFalse(actions.exists())
        del self.env["PR_AUTHOR"]
        self.env["COMMIT_PAGES"] = json.dumps([[parent], [revision]])
        self.yuta("merge", "app/web", "5", "--reviewed", head)
        self.assertEqual(json.loads(actions.read_text())[-1], head)

    def test_revoked_review_drops_queue_entry(self) -> None:
        actions = self.automation()
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"])
        self.env.update(REVIEWS="[]", CI_STATE="SUCCESS")
        self.assertIn("app/web#5", self.yuta("queue"))
        self.assertFalse(actions.exists())

    def test_missing_policy_blocks_automatic_merge(self) -> None:
        actions = self.automation()
        config = json.loads(self.config.read_text())
        del config["merge"]["policies"]
        self.config.write_text(json.dumps(config))
        self.assertIn("merge policy for app/web", self.yuta("doctor", status=1))
        self.assertIn("NOTHING", self.yuta("scan", "--dry-run"))
        self.env["CI_STATE"] = "SUCCESS"
        self.yuta("merge", "app/web", "5", "--reviewed", self.env["HEAD_OID"], status=1)
        self.assertFalse(actions.exists())

    def test_syntax_aware_quality(self) -> None:
        repo = self.repo()
        (repo / "handler.py").write_text('example = """\nexcept:\n"""\n')
        (repo / "handler.ts").write_text(
            'const text = "let a: any"\nfunction parse(value: any): any { return value }\n'
        )
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "fixture")
        findings = json.loads(self.yuta("quality", "scan", cwd=repo))["findings"]
        self.assertEqual(
            [(item["path"], item["line"]) for item in findings], [("handler.ts", 2)] * 2
        )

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

    def agents(self, *agents: tuple[str, str]) -> None:
        self.env["AGENTS"] = json.dumps(
            [{"name": name, "status": status} for name, status in agents]
        )

    def test_revision_has_its_own_slot(self) -> None:
        actions = self.automation()
        head = self.env["HEAD_OID"]
        config = json.loads(self.config.read_text())
        config["agents"]["max_parallel"] = 1
        self.config.write_text(json.dumps(config))
        self.agents(("issues: web #9", "running"))
        self.assertIn("1 agents already running", self.yuta("dispatch", "--dry-run"))
        self.yuta("maintain", "--dry-run")
        self.assertFalse(actions.exists())
        self.yuta("changes", "app/web", "5", head, "duplicate state")
        self.assertIn("revision: app/web #5", json.loads(actions.read_text()))

    def test_running_revision_blocks_only_revisions(self) -> None:
        actions = self.automation()
        head = self.env["HEAD_OID"]
        config = json.loads(self.config.read_text())
        config["agents"]["max_parallel"] = 1
        self.config.write_text(json.dumps(config))
        self.agents(("revision: app/web #7", "running"))
        result = subprocess.run(
            [sys.executable, str(YUTA), "changes", "app/web", "5", head, "again"],
            env=self.env,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 1)
        self.assertFalse(actions.exists())
        self.assertIn(
            "1 revision agent already running: revision: app/web #7", result.stderr
        )
        out = self.yuta("dispatch", "--dry-run")
        self.assertIn("would start", out)
        self.assertNotIn("skip:", out)

    def test_inactive_agents_hold_no_slot(self) -> None:
        actions = self.automation()
        head = self.env["HEAD_OID"]
        config = json.loads(self.config.read_text())
        config["agents"]["max_parallel"] = 1
        self.config.write_text(json.dumps(config))
        self.agents(
            ("issues: web #1", "idle"),
            ("maintenance: app/web", "error"),
            ("revision: app/web #7", "closed"),
        )
        out = self.yuta("dispatch", "--dry-run")
        self.assertIn("would start", out)
        self.assertNotIn("skip:", out)
        self.yuta("changes", "app/web", "5", head, "duplicate state")
        self.assertIn("revision: app/web #5", json.loads(actions.read_text()))

    def test_fill_counts_developers_only(self) -> None:
        actions = self.automation()
        config = json.loads(self.config.read_text())
        config["agents"]["max_parallel"] = 1
        config["issues"]["repos"] = []
        self.config.write_text(json.dumps(config))
        self.agents(("revision: app/web #7", "running"))
        self.assertIn("skip: no eligible work", self.yuta("fill"))
        self.agents(("issues: web #9", "running"), ("revision: app/web #7", "running"))
        self.assertNotIn("skip", self.yuta("fill"))
        self.assertFalse(actions.exists())

    def test_revision_holds_after_round_cap(self) -> None:
        actions = self.automation()
        for char in "abcd":
            self.env["HEAD_OID"] = char * 40
            out = self.yuta("changes", "app/web", "5", char * 40, "app.py:5 duplicate state")
            self.assertNotIn("already requested", out)
        self.assertEqual(len(actions.read_text().splitlines()), 4)
        self.env["HEAD_OID"] = "e" * 40
        self.yuta("changes", "app/web", "5", "e" * 40, "app.py:5 duplicate state", status=1)
        calls = [json.loads(line) for line in actions.read_text().splitlines()]
        self.assertEqual(len(calls), 5)
        self.assertEqual(calls[-1], ["pr", "edit", "5", "-R", "app/web", "--add-label", "hold"])
        self.env["HELD"] = "1"
        self.env["HEAD_OID"] = "f" * 40
        self.yuta("changes", "app/web", "5", "f" * 40, "app.py:5 duplicate state", status=1)
        self.assertEqual(len(actions.read_text().splitlines()), 5)

    def test_revision_round_cap_must_be_positive(self) -> None:
        actions = self.automation()
        config = json.loads(self.config.read_text())
        config["agents"]["max_revision_rounds"] = 0
        self.config.write_text(json.dumps(config))
        self.yuta("changes", "app/web", "5", self.env["HEAD_OID"], "app.py:5", status=1)
        self.assertFalse(actions.exists())

    def test_revision_dedupes_same_head(self) -> None:
        actions = self.automation()
        self.yuta("changes", "app/web", "5", self.env["HEAD_OID"], "first")
        out = self.yuta("changes", "app/web", "5", self.env["HEAD_OID"], "again")
        self.assertIn("already requested", out)
        self.assertEqual(len(actions.read_text().splitlines()), 1)

    def test_revision_gates_still_block(self) -> None:
        actions = self.automation()
        self.env["HEAD_OID"] = "a" * 40
        self.yuta("changes", "app/web", "5", "b" * 40, "stale", status=1)
        self.yuta("changes", "app/web", "5", "a" * 40, " ", status=1)
        self.yuta("changes", "app/web", "x", "a" * 40, "bad number", status=1)
        self.assertFalse(actions.exists())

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

    def reap(
        self,
        branch: str = "agent/issue-4",
        *,
        prs: tuple[str, ...] = (),
        issue: str = "OPEN",
        agents: tuple[str, ...] = (),
        age: int = 7200,
        local: bool = False,
        untracked: tuple[str, ...] = (),
        landed: bool = False,
        shadow: bool = False,
        changes: tuple[str, ...] = (),
        broken_origin: bool = False,
        twin: bool = False,
        hide_untracked: bool = False,
    ) -> tuple[str, list[list[str]], list[list[str]]]:
        origin = self.directory / "origin.git"
        seed = self.directory / "seed"
        workspace = self.home / ".paseo/worktrees/abc/ws"
        for stale in (origin, seed, workspace.parent, self.home / "calls", self.home / "fetches"):
            if stale.is_dir():
                shutil.rmtree(stale)
            elif stale.exists():
                stale.unlink()
        self.git(self.directory, "init", "-q", "--bare", "-b", "main", str(origin))
        seed.mkdir()
        self.git(seed, "init", "-q", "-b", "main")
        (seed / "tracked.txt").write_text("a")
        (seed / "sub").mkdir()
        (seed / "sub/keep.txt").write_text("a")
        self.git(seed, "add", "tracked.txt", "sub/keep.txt")
        self.git(seed, "commit", "-q", "-m", "base")
        self.git(seed, "push", "-q", str(origin), "main")
        workspace.parent.mkdir(parents=True)
        self.git(self.directory, "clone", "-q", str(origin), str(workspace))
        self.git(workspace, "switch", "-q", "-c", branch)
        if "merged" in prs or local or landed:
            self.git(workspace, "commit", "-q", "--allow-empty", "-m", "work")
        if "merged" in prs or landed:
            self.git(workspace, "push", "-q", "origin", "HEAD:main")
        if shadow:
            self.git(workspace, "branch", "-f", "main", "HEAD")
        if "modify" in changes:
            (workspace / "tracked.txt").write_text("b")
        if "stage" in changes:
            (workspace / "staged.txt").write_text("x")
            self.git(workspace, "add", "staged.txt")
        if broken_origin:
            self.git(
                workspace, "remote", "set-url", "origin", str(self.directory / "missing.git")
            )
        if hide_untracked:
            self.git(workspace, "config", "status.showUntrackedFiles", "no")
        workspaces = [workspace]
        if twin:
            second = workspace.parent / "ws2"
            self.git(workspace, "worktree", "add", "-q", "-b", "agent/issue-5", str(second))
            workspaces.append(second)
        for name in untracked:
            target = workspace / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x")
        for path in workspaces:
            os.utime(path, (time.time() - age,) * 2)
        head = self.git(workspace, "rev-parse", "HEAD").strip()
        self.config.parent.mkdir(exist_ok=True)
        self.config.write_text(json.dumps({"state_dir": str(self.directory / "state")}))
        self.env["PATH"] = str(self.home / "bin") + os.pathsep + self.env["PATH"]
        self.env["REAP_PRS"] = json.dumps(
            [
                {
                    "number": 9,
                    "state": state.upper(),
                    "headRefName": branch,
                    "headRefOid": head,
                    "isCrossRepository": False,
                }
                for state in prs
            ]
        )
        self.env["REAP_ISSUE"] = issue
        self.env["REAP_AGENTS"] = json.dumps(
            [{"workspaceId": "ws1", "status": status} for status in agents]
        )
        self.env["REAP_WORKSPACES"] = json.dumps([str(path) for path in workspaces])
        self.env["REAL_GIT"] = shutil.which("git") or "git"
        self.env.pop("GIT_TERMINAL_PROMPT", None)
        self.write(
            "bin/git",
            """#!/usr/bin/env python3
import os, sys
from pathlib import Path
if "fetch" in sys.argv[1:]:
    with (Path.home() / "fetches").open("a") as stream:
        print(os.environ.get("GIT_TERMINAL_PROMPT", ""), file=stream)
os.execv(os.environ["REAL_GIT"], [os.environ["REAL_GIT"], *sys.argv[1:]])
""",
        ).chmod(0o755)
        tool = self.write(
            "bin/gh",
            """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with (Path.home() / "calls").open("a") as stream:
    print(json.dumps([Path(sys.argv[0]).name, *args]), file=stream)
if Path(sys.argv[0]).name == "gh":
    if args[:2] == ["pr", "list"]:
        wanted = args[args.index("--state") + 1]
        print(json.dumps([p for p in json.loads(os.environ["REAP_PRS"]) if wanted == "all" or p["state"].lower() == wanted]))
    elif args[:2] == ["issue", "view"]:
        print(json.dumps({"state": os.environ["REAP_ISSUE"]}))
    else:
        sys.exit(2)
elif args[:2] == ["workspace", "ls"]:
    print(json.dumps([{"isolation": "worktree", "cwd": cwd, "workspaceId": "ws%d" % (i + 1), "project": "web"}
                      for i, cwd in enumerate(json.loads(os.environ["REAP_WORKSPACES"]))]))
elif args[0] == "ls":
    print(os.environ["REAP_AGENTS"])
elif args[:2] != ["script", "stop"] and args[:2] != ["workspace", "archive"]:
    sys.exit(2)
""",
        )
        tool.chmod(0o755)
        if not (tool.parent / "paseo").exists():
            (tool.parent / "paseo").symlink_to(tool)
        output = self.yuta("reap")
        calls = [
            json.loads(line)
            for line in (self.home / "calls").read_text().splitlines()
        ]
        archived = [call for call in calls if call[:3] == ["paseo", "workspace", "archive"]]
        issues = [call for call in calls if call[:3] == ["gh", "issue", "view"]]
        return output, archived, issues

    def test_reap_ignores_only_feedback_page(self) -> None:
        output, archived, _ = self.reap(
            prs=("merged",), untracked=(".feedback/page.html",)
        )
        self.assertEqual(len(archived), 1)
        self.assertIn("PR #9 merged", output)
        output, archived, _ = self.reap(
            prs=("merged",), untracked=(".feedback/page.html", "notes.txt")
        )
        self.assertEqual(archived, [])

    def test_reap_ignores_no_other_untracked_name(self) -> None:
        _, archived, _ = self.reap(untracked=(".feedback/page.html",))
        self.assertEqual(len(archived), 1)
        for names in (
            (".feedback-notes",),
            ("feedback/page.html",),
            (".feedback",),
            ("sub/.feedback/page.html",),
        ):
            with self.subTest(names=names):
                _, archived, _ = self.reap(untracked=names)
                self.assertEqual(archived, [])

    def test_reap_archives_work_already_in_main(self) -> None:
        output, archived, _ = self.reap()
        self.assertEqual(len(archived), 1)
        self.assertIn("work already in main", output)

    def test_reap_keeps_changed_tree_already_in_main(self) -> None:
        for change in ("modify", "stage"):
            with self.subTest(change=change):
                _, archived, _ = self.reap(changes=(change,))
                self.assertEqual(archived, [])

    def test_reap_keeps_when_main_cannot_be_fetched(self) -> None:
        _, archived, _ = self.reap(broken_origin=True)
        self.assertEqual(archived, [])

    def test_reap_keeps_untracked_files_hidden_by_git_config(self) -> None:
        _, archived, _ = self.reap(untracked=("notes.txt",), hide_untracked=True)
        self.assertEqual(archived, [])

    def test_reap_does_not_cache_a_failed_fetch_as_success(self) -> None:
        _, archived, _ = self.reap(twin=True, broken_origin=True)
        self.assertEqual(archived, [])
        self.assertEqual(len((self.home / "fetches").read_text().splitlines()), 1)

    def test_reap_keeps_workspace_with_running_agent(self) -> None:
        for status in ("running", "initializing"):
            with self.subTest(status=status):
                _, archived, _ = self.reap(prs=("merged",), agents=(status,))
                self.assertEqual(archived, [])
        for status in ("idle", "error", "closed"):
            with self.subTest(status=status):
                _, archived, _ = self.reap(prs=("merged",), agents=(status,))
                self.assertEqual(len(archived), 1)

    def test_reap_matches_agent_prefix_with_slash(self) -> None:
        for branch in ("agent-x/foo", "agentic/foo", "agent"):
            with self.subTest(branch=branch):
                _, archived, _ = self.reap(branch)
                self.assertEqual(archived, [])

    def test_reap_keeps_agent_in_error(self) -> None:
        _, archived, _ = self.reap(agents=("error",))
        self.assertEqual(archived, [])

    def test_reap_ignores_feedback_page_when_closed(self) -> None:
        for kwargs in ({"issue": "CLOSED"}, {"prs": ("closed",)}):
            with self.subTest(kwargs=kwargs):
                _, archived, _ = self.reap(untracked=(".feedback/page.html",), **kwargs)
                self.assertEqual(len(archived), 1)
                _, archived, _ = self.reap(untracked=("notes.txt",), **kwargs)
                self.assertEqual(archived, [])

    def test_reap_compares_against_origin_main(self) -> None:
        for issue in ("OPEN", "CLOSED"):
            with self.subTest(issue=issue, landed=True):
                _, archived, _ = self.reap(landed=True, issue=issue)
                self.assertEqual(len(archived), 1)
            with self.subTest(issue=issue, landed=False):
                _, archived, _ = self.reap(local=True, shadow=True, issue=issue)
                self.assertEqual(archived, [])

    def test_reap_applies_main_rule_to_agent_branches_only(self) -> None:
        _, archived, _ = self.reap("agent/maintain-20261214")
        self.assertEqual(len(archived), 1)
        _, archived, _ = self.reap("feature/x")
        self.assertEqual(archived, [])

    def test_reap_fetches_main_once_per_repository(self) -> None:
        _, archived, _ = self.reap(twin=True)
        self.assertEqual(len(archived), 2)
        self.assertEqual((self.home / "fetches").read_text().splitlines(), ["0"])

    def test_reap_keeps_open_pr(self) -> None:
        _, archived, _ = self.reap(prs=("open",))
        self.assertEqual(archived, [])

    def test_reap_keeps_unpushed_commits(self) -> None:
        _, archived, _ = self.reap(local=True)
        self.assertEqual(archived, [])
        output, archived, _ = self.reap(local=True, issue="CLOSED")
        self.assertEqual(archived, [])
        self.assertIn("exist only here", output)

    def test_reap_keeps_unsettled_workspaces(self) -> None:
        _, archived, _ = self.reap(age=60)
        self.assertEqual(archived, [])
        _, archived, _ = self.reap(agents=("idle",))
        self.assertEqual(archived, [])
        _, archived, _ = self.reap(age=60, agents=("closed",))
        self.assertEqual(len(archived), 1)

    def test_reap_reads_legacy_issue_branch(self) -> None:
        _, archived, issues = self.reap("agent/issue-801-1", issue="CLOSED")
        self.assertEqual(len(archived), 1)
        self.assertEqual(issues[0][3], "801")


if __name__ == "__main__":
    unittest.main(argv=["yuta test", *sys.argv[1:]])
