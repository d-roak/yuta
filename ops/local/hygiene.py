from __future__ import annotations

import fnmatch, os, re, subprocess, sys

SLASH = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".rs", ".sol", ".go", ".java", ".c", ".h", ".cpp"}
HASH = {".py", ".sh", ".bash"}
SKIP = re.compile(r"(^|/)(node_modules|dist|build|target|vendor|\.git)/|\.generated\.|\.pb\.|\.min\.|(^|/)migrations/|(^|/)(fixtures|testdata|snapshots)/")
ALLOW = re.compile(r"eslint-(disable|enable)|oxlint-|biome-ignore|@ts-(expect-error|ignore|nocheck)|prettier-ignore|noqa|type:\s*ignore|pragma|fmt:\s*(off|on|skip)|SAFETY:|SPDX-License|Copyright|^\W*keep:|clippy::|rustfmt::|#!/")
DOC_NAMES = {"README.md", "AGENTS.md", "CLAUDE.md", "CHANGELOG.md", "LICENSE.md", "SKILL.md"}
DOC_EXEMPT = re.compile(r"(^|/)(\.agents|\.claude|\.codex|skills|agents|prompts|fixtures|testdata)/|(^|/)SKILL\.md$")

def git(*args: str) -> str:
    return subprocess.run(("git",) + args, capture_output=True, text=True).stdout

def added_lines(rng: list[str]) -> dict[str,set[int]]:
    out: dict[str,set[int]] = {}
    path = None
    for line in git("diff", "-U0", "--no-color", "--diff-filter=AM", *rng).splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("@@") and path:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if not m:
                sys.exit("invalid Git diff hunk")
            start, count = int(m.group(1)), int(m.group(2) or 1)
            out.setdefault(path, set()).update(range(start, start + count))
    return out

def added_files(rng: list[str]) -> list[str]:
    return [l[2:].strip() for l in git("diff", "--name-status", "--no-color", "--diff-filter=A", *rng).splitlines()]

def content(path: str, staged: bool) -> str:
    if staged:
        return git("show", ":" + path)
    return git("show", "HEAD:" + path)

def comment_lines(text: str,ext: str) -> dict[int,str]:
    found = {}
    lines = text.splitlines()
    block = False
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if ext in SLASH:
            if block:
                found[i] = s
                if "*/" in s:
                    block = False
                continue
            if s.startswith("//"):
                found[i] = s
            elif s.startswith("/*"):
                found[i] = s
                block = "*/" not in s
            else:
                m = re.search(r"\s//\s", raw)
                if m:
                    head = raw[:m.start()]
                    quoted = head.count('"') % 2 or (ext != ".rs" and head.count("`") % 2)
                    if not quoted:
                        found[i] = raw[m.start():].strip()
        elif ext in HASH:
            if s.startswith("#") and not (i == 1 and s.startswith("#!")):
                found[i] = s
            else:
                m = re.search(r"\s#\s", raw)
                if m and raw[:m.start()].count('"') % 2 == 0 and raw[:m.start()].count("'") % 2 == 0:
                    found[i] = raw[m.start():].strip()
    if ext == ".py":
        prev = ""
        first = True
        for i, raw in enumerate(lines, 1):
            s = raw.strip()
            if s.startswith(('"""', "'''")):
                if first or (prev.endswith(":") and prev.startswith(("def ", "async def ", "class "))):
                    found[i] = s
            if s and not s.startswith("#"):
                first = False
                prev = s
    return found

def main() -> int:
    staged = "--staged" in sys.argv
    base = None
    if "--base" in sys.argv:
        base = sys.argv[sys.argv.index("--base") + 1]
    rng = ["--cached"] if staged else [(base or "origin/main") + "...HEAD"]
    if not staged and not git("rev-parse", "--verify", "-q", (base or "origin/main")).strip():
        return 0
    root = git("rev-parse", "--show-toplevel").strip()
    cfg = os.path.join(root, ".agents", "hygiene")
    exempt = [l.strip() for l in open(cfg).read().splitlines() if l.strip()] if os.path.exists(cfg) else []
    if "all" in exempt:
        return 0
    problems = []
    for path, nums in added_lines(rng).items():
        ext = os.path.splitext(path)[1]
        if (ext not in SLASH and ext not in HASH) or SKIP.search(path) or any(fnmatch.fnmatch(path, g) for g in exempt):
            continue
        lines = content(path, staged).splitlines()
        for n, text in comment_lines("\n".join(lines), ext).items():
            if n in nums and not ALLOW.search(text):
                problems.append("%s:%d comment: %s" % (path, n, text[:70]))
    for path in added_files(rng):
        name = os.path.basename(path)
        is_doc = path.endswith((".md", ".mdx")) or re.match(r"(docs?|adr)/", path)
        if not is_doc or DOC_EXEMPT.search(path) or any(fnmatch.fnmatch(path, g) for g in exempt):
            continue
        if name in DOC_NAMES and "/" not in path:
            continue
        problems.append("%s: new doc file; docs live in the docs repo, a gap becomes an issue" % path)
    if problems:
        print("harness hygiene: %d finding(s). Delete the comments (only directives, shebangs, license headers, SAFETY: and a 'keep:' marker for a real invariant are allowed); no new docs in repos." % len(problems), file=sys.stderr)
        for p in problems[:12]:
            print("  " + p, file=sys.stderr)
        if len(problems) > 12:
            print("  and %d more" % (len(problems) - 12), file=sys.stderr)
        return 2
    return 0

sys.exit(main())
