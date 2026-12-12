import json, os, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

target = L.CFG["agents"]["max_parallel"]
dispatch = L.ops_path("dispatch.py")
started = 0
for _ in range(target):
    listing = subprocess.run([L.paseo_bin(), "ls", "-g", "--json"], capture_output=True, text=True, env=L.paseo_env())
    if listing.returncode:
        break
    running = sum(str(a.get("status")).lower() not in ("idle", "error", "closed") for a in json.loads(listing.stdout or "[]"))
    if running >= target:
        break
    out = subprocess.run([sys.executable, "-I", dispatch], capture_output=True, text=True)
    print(out.stdout + out.stderr, end="")
    if out.returncode or not any(line.startswith("started ") for line in out.stdout.splitlines()):
        break
    started += 1
    time.sleep(20)
if started and shutil.which("systemd-run") and subprocess.run(["systemctl", "--user", "is-active", "-q", "yuta-memguard"]).returncode:
    subprocess.run(["systemd-run", "--user", "--collect", "--unit=yuta-memguard", sys.executable, L.ops_path("memguard.py")])
print("fill: started %d" % started)
