from __future__ import annotations

import argparse, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

parser = argparse.ArgumentParser(prog="yuta memguard")
parser.parse_args()
if not os.path.isfile("/proc/meminfo"):
    parser.exit(1, "yuta memguard requires Linux /proc/meminfo\n")

P = L.paseo_bin()
env = L.paseo_env()
def mem() -> tuple[int,int]:
    m = {l.split(":")[0]: int(l.split()[1]) // 1024 for l in open("/proc/meminfo")}
    return m["MemAvailable"], m["SwapFree"]
def running() -> list[dict]:
    out = json.loads(subprocess.run([P, "ls", "--json"], capture_output=True, text=True, env=env).stdout)
    return sorted([a for a in out if str(a.get("status")).lower() == "running" and a.get("name", "").startswith("issues:")],
                  key=lambda a: a.get("createdAt", ""))
paused: list[str] = []
idle_since: float | None = None
end = time.time() + 4 * 3600
log = open(L.state_path("memguard.log"), "a")
while time.time() < end:
    avail, swapfree = mem(); run = running()
    if not run and not paused:
        idle_since = idle_since or time.time()
        if time.time() - idle_since > 600: break
    else:
        idle_since = None
    if (avail < 350 or swapfree < 600) and len(run) > 2:
        a = run[-1]; subprocess.run([P, "stop", a["id"]], capture_output=True, env=env); paused.append(a["id"])
        print(time.strftime("%H:%M:%S"), "paused", a["name"], "avail", avail, "swapfree", swapfree, file=log, flush=True)
        time.sleep(90); continue
    if paused and avail > 1500 and len(run) < 4:
        i = paused.pop(0)
        subprocess.run([P, "send", "--no-wait", i, "You were interrupted to relieve memory pressure. Continue where you left off."], capture_output=True, env=env)
        print(time.strftime("%H:%M:%S"), "resumed", i[:8], "avail", avail, "swapfree", swapfree, file=log, flush=True)
        time.sleep(90); continue
    time.sleep(20)
print(time.strftime("%H:%M:%S"), "exit", file=log, flush=True)
