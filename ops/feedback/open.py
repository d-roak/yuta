from __future__ import annotations

import json, os, subprocess, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import yuta_lib as L

IP = L.CFG["paseo"]["public_host"]
ws = os.path.realpath(sys.argv[1] if len(sys.argv) > 1 else ".")
env = L.paseo_env()

def sh(*cmd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=90, env=env, cwd=ws)

common = sh("git", "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
source = os.path.dirname(common)
if not source.startswith(L.expand(L.CFG["repos_dir"]) + "/"):
    sys.exit("not a workspace of a repo under the configured repos_dir")
trusted = open(source + "/paseo.json", "rb").read()
if "--stop" not in sys.argv and open(ws + "/paseo.json", "rb").read() != trusted:
    sys.exit("paseo.json differs from the source checkout; not starting anything")
scripts = json.loads(trusted)["scripts"]
names = [n for n in ("preview", "feedback") if n in scripts]
if "--stop" not in sys.argv and not os.path.isfile(ws + "/.feedback/index.html"):
    sys.exit("write .feedback/index.html first")

def listing() -> dict[str,dict]:
    p = sh("paseo", "script", "ls", "--cwd", ws, "--json")
    if p.returncode:
        sys.exit("paseo script ls failed: " + p.stderr[:300])
    return {s.get("scriptName", s.get("name")): s for s in json.loads(p.stdout)}

if "--stop" in sys.argv:
    for n in names:
        sh("paseo", "script", "stop", n, "--cwd", ws)
    sys.exit(print("stopped"))
if "preview" in names:
    spaces = json.loads(sh("paseo", "workspace", "ls", "--json").stdout)
    for w in spaces:
        if os.path.realpath(w["cwd"]) != ws and os.path.isdir(w["cwd"]):
            sh("paseo", "script", "stop", "preview", "--cwd", w["cwd"])
    time.sleep(5)
    free = next(int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if l.startswith("MemAvailable"))
    need = next((mb for repo, mb in L.CFG["preview"]["repo_mb"].items() if "/" + repo in source), L.CFG["preview"]["default_mb"])
    if free < need and str(listing().get("preview", {}).get("lifecycle", "")).lower() != "running":
        print("preview SKIPPED: %d MB free, needs about %d MB" % (free, need))
        names.remove("preview")
for n in names:
    if str(listing().get(n, {}).get("lifecycle", "")).lower() != "running":
        p = sh("paseo", "script", "start", n, "--cwd", ws)
        if p.returncode:
            sys.exit("could not start %s: %s" % (n, p.stderr[:300]))
time.sleep(3)
rows = listing()
for n in names:
    port = rows.get(n, {}).get("port")
    url = "http://%s:%s/" % (IP, port)
    ok = False
    for _ in range(40 if n == "preview" else 5):
        try:
            urllib.request.urlopen(url, timeout=3)
            ok = True
            break
        except Exception:
            time.sleep(3)
    print(n, url, "ready" if ok else "NOT RESPONDING (check the script terminal in Paseo)")
    if not port:
        print("raw:", json.dumps(rows.get(n)))
