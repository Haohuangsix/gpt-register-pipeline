import os, sys, paramiko, time, json, subprocess

HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]

REMOTE_PY = r'''
import json, urllib.request, urllib.error, subprocess

def read_env(path):
    d={}
    for line in open(path, encoding="utf-8"):
        line=line.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        k,v=line.split("=",1); d[k.strip()]=v.strip().strip('"').strip("'")
    return d
env=read_env("/opt/sub2api/.env"); email=env.get("ADMIN_EMAIL","")
pw=""
out=subprocess.run(["docker","logs","sub2api"],capture_output=True,text=True,timeout=30).stdout
for line in out.splitlines():
    if "Generated admin password" in line: pw=line.split()[-1].strip()
BASE="http://127.0.0.1:8080"
def post(p,d,h):
    r=urllib.request.Request(BASE+p,data=json.dumps(d).encode(),headers=h)
    try:
        x=urllib.request.urlopen(r,timeout=40); return x.status,json.loads(x.read().decode())
    except urllib.error.HTTPError as e:
        try:b=json.loads(e.read().decode())
        except:b={}
        return e.code,b
def get(p,h):
    r=urllib.request.Request(BASE+p,headers=h)
    try:
        x=urllib.request.urlopen(r,timeout=40); return x.status,json.loads(x.read().decode())
    except urllib.error.HTTPError as e:
        try:b=json.loads(e.read().decode())
        except:b={}
        return e.code,b
s,b=post("/api/v1/auth/login",{"email":email,"password":pw},{"Content-Type":"application/json"})
tok=None
if isinstance(b,dict):
    d=b.get("data") or {}
    for k in ("access_token","accessToken","token"):
        if d.get(k): tok=d[k]; break
print("[login]",s,"tok",len(tok) if tok else 0)
H={"Authorization":"Bearer "+tok}
s,b=get("/api/v1/admin/accounts?page=1&page_size=200",H)
items=[]
if isinstance(b,dict):
    d=b.get("data")
    if isinstance(d,dict): items=d.get("items") or []
    elif isinstance(d,list): items=d
def mask(v):
    if isinstance(v,str): return ("<str len=%d>"%len(v)) if len(v)>6 else v
    if isinstance(v,dict): return {k:mask(x) for k,x in v.items()}
    if isinstance(v,list): return "[list %d]"%len(v)
    return v
for a in items:
    aid=a.get("id")
    s2,det=get("/api/v1/admin/accounts/%s"%aid,H)
    dd = det.get("data") if isinstance(det,dict) and isinstance(det.get("data"),dict) else det
    creds = dd.get("credentials") or {}
    print("="*60)
    print("id=%s name=%s | acct.auth_mode=%s acct.type=%s" % (aid,a.get("name"),a.get("auth_mode"),a.get("type")))
    print("  credentials keys:", list(creds.keys()))
    print("  inner auth_mode:", creds.get("auth_mode"))
    print("  credentials(masked):", json.dumps(mask(creds), ensure_ascii=False)[:700])
'''

ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for a in range(5):
    try: ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True); ok=True; break
    except Exception as e: print("retry",e); time.sleep(5)
if not ok: print("SSH fail"); sys.exit(1)
cin,cout,cerr=ssh.exec_command("cat > /tmp/vd.py && python3 /tmp/vd.py")
cin.write(REMOTE_PY.encode()); cin.close()
print(cout.read().decode("utf-8","replace"))
e=cerr.read().decode("utf-8","replace")
if e.strip(): print("[stderr]\n",e)
ssh.exec_command("rm -f /tmp/vd.py")
ssh.close()
