import os, sys, paramiko, time, json

HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]

local_json = r"C:\Users\ProxyHuang\WorkBuddy\2026-07-21-09-17-44\agent_identity_sub2api_import.json"
arr = json.load(open(local_json, encoding="utf-8"))
agent_bytes = json.dumps(arr, ensure_ascii=False).encode("utf-8")

REMOTE_PY = r'''
import json, urllib.request, urllib.error, sys, subprocess

def read_env(path):
    d={}
    try:
        for line in open(path, encoding="utf-8"):
            line=line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            k,v=line.split("=",1)
            d[k.strip()]=v.strip().strip('"').strip("'")
    except Exception as e:
        print("[env] read error:", e)
    return d

env=read_env("/opt/sub2api/.env")
email=env.get("ADMIN_EMAIL","")

# 从容器首次启动日志提取自动生成的管理员密码
pw=""
try:
    out=subprocess.run(["docker","logs","sub2api"], capture_output=True, text=True, timeout=30).stdout
    for line in out.splitlines():
        if "Generated admin password" in line:
            pw=line.split()[-1].strip()
    print("[admin] email=", email, "| password from logs len=", len(pw))
except Exception as e:
    print("[admin] log read error:", e)

BASE="http://127.0.0.1:8080"
def post(path, data, headers):
    req=urllib.request.Request(BASE+path, data=json.dumps(data).encode(), headers=headers)
    try:
        r=urllib.request.urlopen(req, timeout=40)
        return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try: body=json.loads(e.read().decode())
        except: body={}
        return e.code, body
    except Exception as e:
        return 0, {"error":str(e)}

status, body = post("/api/v1/auth/login", {"email":email,"password":pw}, {"Content-Type":"application/json"})
print("[login] status:", status)
token=None
if isinstance(body, dict):
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    for key in ("access_token","accessToken","token","jwt","id_token"):
        if body.get(key):
            token=body[key]; break
        if data.get(key):
            token=data[key]; break
    if body.get("requires_2fa") or body.get("requires_2FA"):
        print("[login] 2FA required -> 需要用户提供的 TOTP 码，停止。response:", {k:v for k,v in body.items() if k.lower() not in ('access_token','token','jwt','id_token')})
        sys.exit(2)
if not token:
    print("[login] NO TOKEN. response:", {k:v for k,v in body.items() if k.lower() not in ('access_token','token','jwt','id_token')})
    sys.exit(1)
print("[login] token acquired, len=", len(token))

arr=json.load(open("/tmp/agent_import.json", encoding="utf-8"))
payload={"content": json.dumps(arr, ensure_ascii=False)}
status, body = post("/api/v1/admin/accounts/import/codex-session", payload,
                    {"Content-Type":"application/json","Authorization":"Bearer "+token})
print("[import] status:", status)
if isinstance(body, dict):
    for k in ("created","updated","failed","total","message","summary"):
        if k in body: print("   ", k, "=", body[k])
    items=body.get("items") or body.get("Items")
    if items:
        for it in items:
            safe={k:v for k,v in it.items() if k.lower() not in ("credentials","private_key","agent_private_key","secret","refresh_token","access_token")}
            print("   item:", safe)
    errs=body.get("errors") or body.get("Errors")
    if errs:
        for e in errs:
            print("   error:", {k:v for k,v in e.items() if k.lower() not in ("credentials","private_key","secret")})
    if not any(k in body for k in ("created","updated","failed","items","errors")):
        print("   body keys:", list(body.keys()))
else:
    print("   body:", str(body)[:400])
'''

ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for attempt in range(1,6):
    try:
        ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True)
        ok=True; break
    except Exception as e:
        print(f"[retry {attempt}] {e!r}"); time.sleep(5)
if not ok:
    print("[!] SSH 连接失败"); sys.exit(1)

cin,_,_ = ssh.exec_command("cat > /tmp/agent_import.json")
cin.write(agent_bytes); cin.close()
time.sleep(1)

cin, cout, cerr = ssh.exec_command("cat > /tmp/do_import.py && python3 /tmp/do_import.py")
cin.write(REMOTE_PY.encode()); cin.close()
out = cout.read().decode("utf-8","replace")
err = cerr.read().decode("utf-8","replace")
print(out)
if err.strip(): print("[stderr]\n", err)

ssh.exec_command("rm -f /tmp/agent_import.json /tmp/do_import.py")
ssh.close()
