from __future__ import annotations

import base64
import calendar
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import yuta_lib as L
from identity import APP_ID

CFG = L.expand(L.CFG["github_app"]["config_dir"])
CACHE = L.expand(L.CFG["github_app"]["cache_dir"])
os.makedirs(CACHE, mode=0o700, exist_ok=True)


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def api(method: str, path: str, token: str) -> dict | list[dict]:
    req = urllib.request.Request(
        "https://api.github.com" + path,
        method=method,
        data=b"" if method == "POST" else None,
        headers={
            "authorization": "Bearer " + token,
            "accept": "application/vnd.github+json",
            "user-agent": "yuta-app",
        },
    )
    return json.load(urllib.request.urlopen(req, timeout=30))


def jwt() -> str:
    now = int(time.time())
    msg = (
        b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        + "."
        + b64(
            json.dumps({"iat": now - 60, "exp": now + 540, "iss": str(APP_ID)}).encode()
        )
    )
    sig = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", CFG + "/private-key.pem"],
        input=msg.encode(),
        capture_output=True,
        check=True,
        timeout=15,
    ).stdout
    return msg + "." + b64(sig)


def token_for(owner: str) -> str | None:
    if L.CONFIG_ERROR or not re.fullmatch(r"[a-zA-Z0-9-]+", owner):
        raise ValueError("invalid GitHub owner")
    app = json.loads((Path(CFG) / "app.json").read_text())
    if not isinstance(app, dict) or str(app.get("id")) != str(APP_ID):
        raise ValueError("expected the droak-yuta App")
    f = Path(CACHE) / f"{APP_ID}-{owner.lower()}.json"
    if os.path.exists(f):
        c = json.loads(f.read_text())
        if c["expires"] - time.time() > 300:
            return c["token"]
    j = jwt()
    installations = api("GET", "/app/installations", j)
    if not isinstance(installations, list):
        raise ValueError("expected installation list")
    inst = next(
        (i for i in installations if i["account"]["login"].lower() == owner.lower()),
        None,
    )
    if not inst:
        return None
    t = api("POST", "/app/installations/%d/access_tokens" % inst["id"], j)
    if not isinstance(t, dict):
        raise ValueError("expected token response object")
    exp = calendar.timegm(time.strptime(t["expires_at"], "%Y-%m-%dT%H:%M:%SZ"))
    with tempfile.NamedTemporaryFile("w", dir=CACHE, delete=False) as stream:
        json.dump({"token": t["token"], "expires": exp}, stream)
    os.replace(stream.name, f)
    return t["token"]


def main() -> int:
    helper = sys.argv[1:2] == ["--git-credential"]
    if helper:
        if sys.argv[2:3] != ["get"]:
            return 0
        kv = dict(
            line.split("=", 1) for line in sys.stdin.read().splitlines() if "=" in line
        )
        if kv.get("host") != "github.com" or kv.get("protocol") != "https":
            return 0
        owner = kv.get("path", "").split("/")[0]
    elif len(sys.argv) == 2:
        owner = sys.argv[1]
    else:
        return 1
    try:
        token = token_for(owner)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        token = None
    if not isinstance(token, str) or not token or any(char.isspace() for char in token):
        if helper:
            print("quit=true")
        return 1
    print(
        "username=x-access-token\npassword=" + token if helper else token,
        end="\n" if helper else "",
    )
    return 0


sys.exit(main())
