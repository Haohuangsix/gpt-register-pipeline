import os, paramiko, time, json

HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]

REMOTE = r'''
import json, urllib.request, subprocess
def read_env(p):
    d={}
    try:
        for line in open(p, encoding="utf-8"):
            line=line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            k,v=line.split("=",1); d[k.strip()]=v.strip().strip('"').strip("'")
    except Exception as e: print("[env] err", e)
    return d
env=read_env("/opt/sub2api/.env")
email=env.get("ADMIN_EMAIL","")
pw=""
try:
    out=subprocess.run(["docker","logs","sub2api"],capture_output=True,text=True,timeout=30).stdout
    for line in out.splitlines():
        if "Generated admin password" in line: pw=line.split()[-1].strip()
except Exception as e: print("[admin] err", e)
BASE="http://127.0.0.1:8080"
def call(path, method="GET", data=None, headers=None):
    h=headers or {}
    if data is not None: h["Content-Type"]="application/json"
    req=urllib.request.Request(BASE+path, data=json.dumps(data).encode() if data is not None else None, headers=h, method=method)
    try:
        r=urllib.request.urlopen(req,timeout=40); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read().decode())
        except: return e.code, {}
    except Exception as e:
        return 0, {"error":str(e)}
s,b=call("/api/v1/auth/login","POST",{"email":email,"password":pw},{"Content-Type":"application/json"})
token=None
if isinstance(b,dict):
    data=b.get("data") if isinstance(b.get("data"),dict) else {}
    for k in ("access_token","accessToken","token"):
        if b.get(k): token=b[k]; break
        if data.get(k): token=data[k]; break
s,b=call("/api/v1/admin/accounts","GET",headers={"Authorization":"Bearer "+token})
print("[accounts] status", s)
print("TOP KEYS:", list(b.keys()) if isinstance(b,dict) else type(b))
targets={"lotto_pith9k@icloud.com","trisomy.86.ice@icloud.com","sealers_jocular_2q@icloud.com","tombs_7spans@icloud.com","drivel.suites_5o@icloud.com","donors.maya1q@icloud.com","52bloop_bungles@icloud.com","cape34cranny@icloud.com","slaw_casts.8l@icloud.com","deltas_runaway_6w@icloud.com","95umber_choosy@icloud.com","excises_taut2j@icloud.com","44debts.merrier@icloud.com"}
def walk(o):
    if isinstance(o, dict):
        em=o.get("email") or (o.get("account") or {}).get("email")
        if em in targets:
            print("  MATCH", em, "-> auth_mode=", o.get("auth_mode") or o.get("authMode"))
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(b)
# 也统计全部含 auth_mode 的
modes={}
def walk2(o):
    if isinstance(o, dict):
        m=o.get("auth_mode") or o.get("authMode")
        if m: modes[m]=modes.get(m,0)+1
        for v in o.values(): walk2(v)
    elif isinstance(o, list):
        for v in o: walk2(v)
walk2(b)
print("auth_mode 分布:", modes)
'''

ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for i in range(1,6):
    try:
        ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True)
        ok=True; break
    except Exception as e:
        print(f"[retry {i}] {e!r}"); time.sleep(5)
if not ok: print("[!] SSH 失败"); raise SystemExit(1)
cin,cout,cerr=ssh.exec_command("cat > /tmp/verify_struct.py && python3 /tmp/verify_struct.py")
cin.write(REMOTE.encode()); cin.close()
print(cout.read().decode("utf-8","replace"))
err=cerr.read().decode("utf-8","replace")
if err.strip(): print("[stderr]\n",err)
ssh.exec_command("rm -f /tmp/verify_struct.py")
ssh.close()
