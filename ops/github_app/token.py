from __future__ import annotations

import base64, json, os, subprocess, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import yuta_lib as L
CFG = L.expand(L.CFG["github_app"]["config_dir"])
CACHE = L.expand(L.CFG["github_app"]["cache_dir"]); os.makedirs(CACHE, mode=0o700, exist_ok=True)
def b64(b: bytes) -> str: return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def api(method: str,path: str,token: str) -> dict | list[dict]:
    req = urllib.request.Request("https://api.github.com" + path, method=method, data=b"" if method == "POST" else None,
                                 headers={"authorization": "Bearer " + token, "accept": "application/vnd.github+json", "user-agent": "yuta-app"})
    return json.load(urllib.request.urlopen(req, timeout=30))
def jwt() -> str:
    app = json.load(open(CFG + "/app.json")); now = int(time.time())
    msg = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + "." + b64(json.dumps({"iat": now - 60, "exp": now + 540, "iss": str(app["id"])}).encode())
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", CFG + "/private-key.pem"], input=msg.encode(), capture_output=True, check=True).stdout
    return msg + "." + b64(sig)
def token_for(owner: str) -> str | None:
    f = "%s/%s.json" % (CACHE, owner.lower())
    if os.path.exists(f):
        c = json.load(open(f))
        if c["expires"] - time.time() > 300: return c["token"]
    j = jwt()
    installations = api("GET", "/app/installations", j)
    if not isinstance(installations,list):
        raise ValueError("expected installation list")
    inst = next((i for i in installations if i["account"]["login"].lower() == owner.lower()), None)
    if not inst: return None
    t = api("POST", "/app/installations/%d/access_tokens" % inst["id"], j)
    if not isinstance(t,dict):
        raise ValueError("expected token response object")
    exp = time.mktime(time.strptime(t["expires_at"], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, json.dumps({"token": t["token"], "expires": exp}).encode()); os.close(fd)
    return t["token"]
if sys.argv[1:2] == ["--git-credential"]:
    if sys.argv[2:3] != ["get"]: sys.exit(0)
    kv = dict(l.split("=", 1) for l in sys.stdin.read().splitlines() if "=" in l)
    if kv.get("host") != "github.com" or not os.path.exists(CFG + "/app.json"): sys.exit(0)
    owner = kv.get("path", "").split("/")[0]
    try: t = token_for(owner) if owner else None
    except Exception: t = None
    if t: print("username=x-access-token\npassword=" + t)
    sys.exit(0)
t = token_for(sys.argv[1]); print(t or "", end="")
sys.exit(0 if t else 1)
