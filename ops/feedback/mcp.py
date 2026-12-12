import json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import yuta_lib as L
pw = L.paseo_password()
agent, what = sys.argv[1], sys.argv[2]
params = {} if what == "tools/list" else {"name": sys.argv[3], "arguments": json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}}
method = "tools/list" if what == "tools/list" else "tools/call"
req = urllib.request.Request("http://%s:%s/mcp/agents?callerAgentId=" % (L.CFG["paseo"]["host"], L.CFG["paseo"]["port"]) + agent,
    data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
    headers={"Authorization": "Bearer " + pw, "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
body = urllib.request.urlopen(req, timeout=60).read().decode()
if body.lstrip().startswith("event") or "\ndata:" in body or body.startswith("data:"):
    body = [l[5:] for l in body.splitlines() if l.startswith("data:")][-1]
r = json.loads(body)
if method == "tools/list" and "result" in r:
    print(" ".join(sorted(t["name"] for t in r["result"]["tools"])))
else:
    print(json.dumps(r.get("result", r))[:1500])
