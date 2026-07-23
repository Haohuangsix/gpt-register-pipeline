import os, sys, paramiko, time

HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]

REMOTE_PY = r'''
import json, urllib.request, urllib.error, subprocess, sys

def log(m):
    print(m, flush=True)
try:
    def read_env(path):
        d={}
        for line in open(path, encoding="utf-8"):
            line=line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            k,v=line.split("=",1); d[k.strip()]=v.strip().strip('"').strip("'")
        return d
    env=read_env("/opt/sub2api/.env"); email=env.get("ADMIN_EMAIL","")
    pw=""
    try:
        out=subprocess.run(["docker","logs","sub2api"],capture_output=True,text=True,timeout=30).stdout
        for line in out.splitlines():
            if "Generated admin password" in line: pw=line.split()[-1].strip()
    except Exception as e:
        log("docker logs err: "+str(e))
    BASE="http://127.0.0.1:8080"
    def post(p,d,h):
        r=urllib.request.Request(BASE+p,data=json.dumps(d).encode(),headers=h)
        try:
            x=urllib.request.urlopen(r,timeout=40); return x.status,json.loads(x.read().decode())
        except urllib.error.HTTPError as e:
            try:b=json.loads(e.read().decode())
            except:b={}
            return e.code,b
        except Exception as e:
            return 0,{"error":str(e)}
    def get(p,h):
        r=urllib.request.Request(BASE+p,headers=h)
        try:
            x=urllib.request.urlopen(r,timeout=40); return x.status,json.loads(x.read().decode())
        except urllib.error.HTTPError as e:
            try:b=json.loads(e.read().decode())
            except:b={}
            return e.code,b
        except Exception as e:
            return 0,{"error":str(e)}
    s,b=post("/api/v1/auth/login",{"email":email,"password":pw},{"Content-Type":"application/json"})
    tok=None
    if isinstance(b,dict):
        d=b.get("data") or {}
        for k in ("access_token","accessToken","token"):
            if d.get(k): tok=d[k]; break
    log("[login] "+str(s)+" tok "+str(len(tok) if tok else 0))
    if not tok:
        log("login failed: "+str(b)[:200]); sys.exit(0)
    H={"Authorization":"Bearer "+tok}
    # 1) VPS -> OpenAI 连通性
    try:
        r=urllib.request.urlopen("https://api.openai.com/v1/models", timeout=15)
        log("[conn] VPS->OpenAI HTTP %s" % r.status)
    except Exception as e:
        log("[conn] VPS->OpenAI FAILED: "+repr(e))
    # 2) 单账号 SSE 探活
    s,b=get("/api/v1/admin/accounts?page=1&page_size=200",H)
    items=[]
    if isinstance(b,dict):
        d=b.get("data")
        if isinstance(d,dict): items=d.get("items") or []
        elif isinstance(d,list): items=d
    if not items:
        log("no accounts"); sys.exit(0)
    a=items[0]; aid=a.get("id"); an=a.get("name")
    log("--- testing id=%s %s (SSE) ---" % (aid, an))
    body=json.dumps({"model_id":"gpt-4o-mini","prompt":"say hi","mode":"chat"}).encode()
    req=urllib.request.Request(BASE+"/api/v1/admin/accounts/%s/test"%aid, data=body, headers={**H,"Content-Type":"application/json"})
    try:
        resp=urllib.request.urlopen(req, timeout=75)
        log("test HTTP status=%s" % resp.status)
        n=0
        for raw in resp:
            n+=1
            line=raw.decode("utf-8","replace").rstrip("\n")
            if not line.startswith("data:"): continue
            payload=line[5:].strip()
            if not payload or payload=="[DONE]": continue
            try:
                ev=json.loads(payload)
                t=ev.get("type") or ev.get("event") or ev.get("status")
                msg=ev.get("message") or ev.get("error") or (json.dumps(ev.get("data"),ensure_ascii=False) if ev.get("data") else "")
                log("  event[%d] type=%s msg=%s" % (n, t, str(msg)[:260]))
            except Exception:
                log("  raw[%d]: %s" % (n, payload[:160]))
            if n>300: break
        log("  total SSE lines: %d" % n)
    except urllib.error.HTTPError as e:
        log("test HTTPError %s: %s" % (e.code, e.read().decode()[:240]))
    except Exception as e:
        log("test exception: "+repr(e))
except Exception as e:
    import traceback; traceback.print_exc()
'''

ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for a in range(5):
    try: ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True); ok=True; break
    except Exception as e: print("retry",e); time.sleep(5)
if not ok: print("SSH fail"); sys.exit(1)
try:
    cin,cout,cerr=ssh.exec_command("cat > /tmp/ta.py && python3 /tmp/ta.py", timeout=280)
    cin.write(REMOTE_PY.encode()); cin.close()
    print(cout.read().decode("utf-8","replace"))
    e=cerr.read().decode("utf-8","replace")
    if e.strip(): print("[stderr]\n",e)
    ssh.exec_command("rm -f /tmp/ta.py")
except Exception as e:
    print("exec error:", repr(e))
ssh.close()
