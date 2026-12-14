from __future__ import annotations

import json, os, shutil, subprocess, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

alerts = {}
CONF = L.CFG["health"]

def run(*cmd: str, timeout: int=40) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""

def docker_ps() -> str:
    args = ["ps", "-a", "--filter", "status=restarting", "--filter", "status=exited", "--filter", "status=dead", "--format", "{{.Names}} {{.Status}}"]
    for prefix in (["docker"], ["sudo", "-n", "docker"]):
        try:
            p = subprocess.run(prefix + args, capture_output=True, text=True, timeout=40)
        except Exception:
            continue
        if p.returncode == 0:
            return p.stdout
    return ""

if shutil.which("docker"):
    for line in docker_ps().splitlines():
        name = line.split()[0]
        alerts["container:" + name] = "container %s: %s" % (name, line.split(" ", 1)[1])

usage = shutil.disk_usage("/")
used = -(-usage.used * 100 // (usage.used + usage.free))
if used >= CONF.get("disk_percent", 88):
    alerts["disk"] = "disk at %d%%" % used

if CONF["url"]:
    try:
        code = urllib.request.urlopen(CONF["url"], timeout=15).status
    except Exception as err:
        code = getattr(err, "code", "unreachable")
    if code != 200:
        alerts["site"] = "%s returned %s" % (CONF["url"], code)

if shutil.which("systemctl"):
    failed = run("systemctl", "--user", "--failed", "--no-legend", "--plain").split() + run("systemctl", "--failed", "--no-legend", "--plain").split()
    for u in sorted({w for w in failed if w.endswith((".service", ".timer"))}):
        alerts["unit:" + u] = "systemd unit failed: " + u

if shutil.which(L.paseo_bin()) or os.path.exists(L.paseo_bin()):
    try:
        out = subprocess.run([L.paseo_bin(), "ls", "-g", "--json"], capture_output=True, text=True, timeout=40, env=L.paseo_env()).stdout
        for a in json.loads(out or "[]"):
            if str(a.get("status")).lower() == "error":
                alerts["agent:" + a["shortId"]] = "Paseo agent %s (%s) is in error" % (a["shortId"], a.get("name", "")[:40])
    except Exception:
        pass

for cmd in CONF.get("commands", []):
    try:
        alerts.update(json.loads(run(*cmd).strip().splitlines()[-1]))
    except Exception:
        pass

print(json.dumps(alerts))
