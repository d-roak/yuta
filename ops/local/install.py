from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import stat
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
START = "<!-- harness:start -->"
END = "<!-- harness:end -->"
TARGETS = ("all", "shared", "claude", "codex")
LEGACY_TOOLS = ("memory", "gate", "check-hygiene", "create-verification-skill")
HOOK_EVENTS = ("session-start", "guard-bash", "guard-edit", "format")
LEGACY_CODEX_START = "# harness:start (managed by harness/mcp/install.sh)"
LEGACY_CODEX_END = "# harness:end"


def read_object(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON on line {exc.lineno}") from exc
    if not isinstance(data, dict):
        raise TypeError(f"{path}: expected a JSON object")
    return data


def write_text(path: Path, content: str) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        mode = 0o600
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(content.encode("utf-8"))
            file.close()
            temporary.chmod(mode)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path: Path, data: dict[str, object]) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8") if path.exists() else ""


def without_block(path: Path, text: str, start: str, end: str) -> str:
    block = re.compile(
        r"(?m)^"
        + re.escape(start)
        + r"\r?\n[\s\S]*?^"
        + re.escape(end)
        + r"(?:\r?\n|\Z)"
    )
    remaining = block.sub("", text)
    if re.search(r"(?m)^" + re.escape(start) + r"\r?$", remaining) or (
        start == START and re.search(r"(?m)^" + re.escape(end) + r"\r?$", remaining)
    ):
        raise ValueError(f"{path}: incomplete managed block")
    return remaining


def rules_block(persona: bool) -> str:
    sources = [ROOT / "AGENTS.md", *sorted((ROOT / "rules/common").glob("*.md"))]
    parts = [f"{START}\n<!-- managed by {ROOT}/bin/yuta install -->"]
    parts.extend(
        source.read_text(encoding="utf-8")
        .rstrip("\n")
        .replace("$HARNESS_DIR", str(ROOT))
        for source in sources
    )
    if persona:
        parts.append("<!-- yuta:persona -->")
        parts.extend(
            (ROOT / "persona" / f"{name}.md").read_text(encoding="utf-8").rstrip("\n")
            for name in ("SOUL", "IDENTITY", "AGENTS")
        )
    return "\n\n".join(parts) + f"\n{END}\n"


def install_rules(path: Path, persona: bool) -> None:
    user = without_block(path, read_text(path), START, END)
    if user and not user.endswith("\n"):
        user += "\n"
    write_text(path, user + rules_block(persona))
    print(f"rules  -> {path}")


def install_hooks(path: Path, claude: bool) -> None:
    data = read_object(path)
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise TypeError(f"{path}: hooks must be an object")
    ours = read_object(ROOT / "hooks/hooks.json")["hooks"]
    if not isinstance(ours,dict):
        raise TypeError("expected a hooks object")
    legacy_roots = [str(ROOT), *os.environ.get("YUTA_LEGACY_DIRS", "").split(":")]
    owned_commands = {
        command
        for root in legacy_roots
        if root
        for event in HOOK_EVENTS
        for command in (
            f"{Path(root) / 'hooks' / (event + '.sh')}",
            f"{shlex.quote(str(Path(root) / 'bin/yuta'))} hook {event}",
        )
    }
    for event, managed in ours.items():
        current = hooks.get(event, [])
        if not isinstance(current, list) or any(
            not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list)
            for entry in current
        ):
            raise ValueError(f"{path}: hooks.{event} must be a list of hook objects")
        kept = []
        for entry in current:
            commands = [
                hook
                for hook in entry["hooks"]
                if not (
                    isinstance(hook, dict)
                    and isinstance(hook.get("command"), str)
                    and hook["command"] in owned_commands
                )
            ]
            if commands or not entry["hooks"]:
                kept.append({**entry, "hooks": commands})
        for entry in managed:
            for hook in entry["hooks"]:
                hook["command"] = hook["command"].replace(
                    "$YUTA", shlex.quote(str(ROOT / "bin/yuta")), 1
                )
        hooks[event] = kept + managed
    if claude:
        permissions = data.setdefault("permissions", {})
        if not isinstance(permissions, dict):
            raise TypeError(f"{path}: permissions must be an object")
        if permissions.setdefault("defaultMode", "auto") == "auto":
            data.setdefault("skipAutoPermissionPrompt", True)
    write_json(path, data)
    print(f"hooks  -> {path}")


def clean_claude_servers(path: Path) -> None:
    if not path.exists():
        return
    data = read_object(path)
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise TypeError(f"{path}: mcpServers must be an object")
    managed = [
        name
        for name, entry in servers.items()
        if isinstance(entry, dict) and entry.get("__harness__") is True
    ]
    if managed:
        for name in managed:
            del servers[name]
        if not servers:
            del data["mcpServers"]
        write_json(path, data)
        print(f"Removed Yuta-managed server entries from {path}")


def clean_codex_servers(path: Path) -> None:
    if not path.exists():
        return
    previous = read_text(path)
    remaining = without_block(path, previous, LEGACY_CODEX_START, LEGACY_CODEX_END)
    if remaining != previous:
        write_text(path, remaining)
        print(f"Removed Yuta-managed server entries from {path}")


def link(source: Path, destination: Path) -> None:
    if destination.exists() and not destination.is_symlink():
        raise ValueError(f"refusing to replace existing path: {destination}")
    if destination.is_symlink() and Path(os.readlink(destination)) == source:
        return
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        temporary = Path(directory) / destination.name
        temporary.symlink_to(source, target_is_directory=source.is_dir())
        temporary.replace(destination)


def install_shared(home: Path) -> None:
    destinations = (
        home / ".agents/skills",
        home / ".claude/skills",
        home / ".codex/skills",
    )
    for destination in destinations:
        destination.mkdir(parents=True, exist_ok=True)
        for source in sorted((ROOT / "skills").iterdir()):
            if source.is_dir():
                link(source, destination / source.name)
        print(f"skills -> {destination}")
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    link(ROOT / "bin/yuta", bin_dir / "yuta")
    roots = [
        ROOT,
        *(
            Path(path).expanduser().resolve()
            for path in os.environ.get("YUTA_LEGACY_DIRS", "").split(":")
            if path
        ),
    ]
    for name in LEGACY_TOOLS:
        destination = bin_dir / name
        if not destination.is_symlink():
            continue
        target = bin_dir.resolve() / os.readlink(destination)
        if target.name == name and target.parent.resolve() in [
            root / "bin" for root in roots
        ]:
            destination.unlink()
    print(f"tool   -> {bin_dir / 'yuta'}")
    print("shared: done")


def main() -> None:
    parser = argparse.ArgumentParser(prog="yuta install")
    parser.add_argument("targets", nargs="*", metavar="target", help=", ".join(TARGETS))
    parser.add_argument("--persona", action="store_true")
    args = parser.parse_intermixed_args()
    targets = args.targets or ["all"]
    invalid = [target for target in targets if target not in TARGETS]
    if invalid:
        parser.error(f"unknown target {invalid[0]!r}. Allowed: {', '.join(TARGETS)}")
    if "all" not in targets and "shared" not in targets:
        targets.insert(0, "shared")
    targets = (
        ("shared", "claude", "codex")
        if "all" in targets
        else tuple(dict.fromkeys(targets))
    )
    home = Path.home()
    try:
        for target in targets:
            if target == "shared":
                install_shared(home)
            elif target == "claude":
                install_rules(home / ".claude/CLAUDE.md", args.persona)
                install_hooks(home / ".claude/settings.json", claude=True)
                clean_claude_servers(home / ".claude.json")
                print("claude: done")
            elif target == "codex":
                install_rules(home / ".codex/AGENTS.md", args.persona)
                install_hooks(home / ".codex/hooks.json", claude=False)
                clean_codex_servers(home / ".codex/config.toml")
                print("codex: done")
    except (OSError, TypeError, ValueError) as exc:
        parser.exit(1, f"yuta install: {exc}\n")
    if "codex" in targets:
        print("Run /hooks in Codex to trust the new hooks.")
    if "all" in (args.targets or ["all"]):
        print("all: done")


if __name__ == "__main__":
    main()
