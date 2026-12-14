from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

QUEUE = L.state_path("merge-queue.json")
LOG = L.state_path("merge-queue.log")
MAX_AGE = 6 * 3600


def log(line: str) -> None:
    with open(LOG, "a") as f:
        f.write("{} {}\n".format(time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), line))


def main() -> list[str]:
    if L.CONFIG_ERROR:
        sys.exit(L.CONFIG_ERROR)
    if not os.path.exists(QUEUE):
        return []
    notes = []
    with open(QUEUE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(QUEUE) as stream:
            queue = json.load(stream)
        keep = {}
        for key, e in queue.items():
            repo, pr = e["repo"], e["pr"]
            if time.time() - e["at"] > MAX_AGE:
                notes.append(f"{key} expired after six hours. Review again.")
                continue
            automatic = repo.casefold() in {
                name.casefold() for name in L.CFG["issues"]["auto_approve_repos"]
            }
            if e.get("automatic") is not automatic:
                notes.append(f"{key} approval mode changed or unknown. Review again.")
                continue
            verdict = ["--reviewed", e["reviewed"]] if e.get("reviewed") else []
            try:
                p = subprocess.run(
                    L.yuta("merge", repo, pr, "--queued-head", e["head"], *verdict),
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
            except subprocess.TimeoutExpired:
                keep[key] = e
                log(f"{key} timed out")
                continue
            if p.returncode == L.MERGE_PENDING:
                if p.stderr:
                    log(f"{key} PR read failed, retry pending")
                keep[key] = e
                continue
            out = (p.stdout + p.stderr).strip().splitlines()
            tail = out[-1] if out else ""
            log(f"{key} merge rc={p.returncode} {tail[:200]}")
            if p.returncode:
                notes.append(f"Queued merge of {key} failed: {tail[:200]}")
        with open(QUEUE + ".tmp", "w") as stream:
            json.dump(keep, stream, indent=1)
        os.replace(QUEUE + ".tmp", QUEUE)
    return notes


if __name__ == "__main__":
    try:
        for note in main():
            print(note)
    except (OSError, ValueError, KeyError, TypeError) as err:
        sys.exit(f"yuta queue failed: {err}")
