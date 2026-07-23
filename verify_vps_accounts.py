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

env=read_env("/opt/sub2api/.env")
email=env.get("ADMIN_EMAIL","")
pw=""
out=subprocess.run(["docker","logs","sub2api"], capture_output=True, text=True, timeout=30).stdout
for line in out.splitlines():
    if "Generated admin password" in line: pw=line.split()[-1].strip()

BASE="http://127.0.0.1:8080"
def post(path,data,headers):
    req=urllib.request.Request(BASE+path,data=json.dumps(data).encode(),headers=headers)
    try:
        r=urllib.request.urlopen(req,timeout=40); return r.status,json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try: b=json.loads(e.read().decode())
        except: b={}
        return e.code,b
    except Exception as e: return 0,{"error":str(e)}
def get(path,headers):
    req=urllib.request.Request(BASE+path,headers=headers)
    try:
        r=urllib.request.urlopen(req,timeout=40); return r.status,json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try: b=json.loads(e.read().decode())
        except: b={}
        return e.code,b
    except Exception as e: return 0,{"error":str(e)}

s,b=post("/api/v1/auth/login",{"email":email,"password":pw},{"Content-Type":"application/json"})
data=b.get("data") if isinstance(b,dict) else None
token=None
if isinstance(data,dict):
    for k in ("access_token","accessToken","token"):
        if data.get(k): token=data[k]; break
print("[login]",s,"token_len",len(token) if token else 0)
if not token: print("login failed:",b); sys.exit(1)

# 拉账号列表
s,b=get("/api/v1/admin/accounts?page=1&page_size=200",{"Authorization":"Bearer "+token})
print("[list] status",s)
items=[]
if isinstance(b,dict):
    d=b.get("data")
    if isinstance(d,dict):
        items=d.get("items") or d.get("list") or []
        print("  total(all accounts):", d.get("total"))
    elif isinstance(d,list):
        items=d
elif isinstance(b,list):
    items=b

agent_acc=[a for a in items if "agent" in str(a.get("auth_mode","")).lower() or "agent" in str(a.get("type","")).lower()]
print("  agentIdentity 账号数:", len(agent_acc))
for a in agent_acc:
    creds=a.get("credentials") or {}
    print("   - id=%s name=%s email=%s status=%s auth_mode=%s cred_keys=%s" % (
        a.get("id"), a.get("name"), a.get("email"), a.get("status"),
        a.get("auth_mode") or a.get("type"),
        list(creds.keys()) if isinstance(creds,dict) else type(creds).__name__))
if not agent_acc:
    print("  (未找到 agentIdentity 账号; 全部账号 auth_mode 样例:)")
    for a in items[:10]:
        print("    -", a.get("id"), a.get("name"), a.get("auth_mode") or a.get("type"))
'''

ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for a in range(5):
    try: ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True); ok=True; break
    except Exception as e: print("retry",e); time.sleep(5)
if not ok: print("SSH fail"); sys.exit(1)
cin,cout,cerr=ssh.exec_command("cat > /tmp/verify_accounts.py && python3 /tmp/verify_accounts.py")
cin.write(REMOTE_PY.encode()); cin.close()
print(cout.read().decode("utf-8","replace"))
e=cerr.read().decode("utf-8","replace")
if e.strip(): print("[stderr]\n",e)
ssh.exec_command("rm -f /tmp/verify_accounts.py")
ssh.close()
