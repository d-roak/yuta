from __future__ import annotations

import argparse, os, signal, subprocess, sys, time

parser = argparse.ArgumentParser(prog="yuta sidecar")
parser.add_argument("command", nargs=argparse.REMAINDER)
command = parser.parse_args().command
if command[:1] == ["--"]:
    command = command[1:]
if not command:
    parser.error("a child command is required")

parent = os.getppid()
child = subprocess.Popen(command, start_new_session=True)

def stop(*_: object) -> None:
    try:
        os.killpg(child.pid, signal.SIGTERM)
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    sys.exit(0)

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGHUP, stop)
while child.poll() is None:
    if os.getppid() != parent:
        stop()
    time.sleep(1)
sys.exit(child.returncode)
