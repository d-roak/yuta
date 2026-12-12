import os, signal, subprocess, sys, time

parent = os.getppid()
child = subprocess.Popen(sys.argv[1:], start_new_session=True)

def stop(*_):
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
