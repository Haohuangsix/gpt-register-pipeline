import os, sys, paramiko
HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]
ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for attempt in range(1,6):
    try:
        ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True)
        ok=True; break
    except Exception as e:
        print(f"[retry {attempt}] {e!r}"); import time; time.sleep(5)
if not ok:
    print("[!] 多次重试仍失败"); sys.exit(1)

script = r'''
set +e
cd /tmp
echo "########## 1. 完整 index.html 里所有资源引用 ##########"
curl -s --max-time 20 http://127.0.0.1:8080/ -o /tmp/index.html
grep -oE '(src|href)="[^"]+"' /tmp/index.html | sed -E 's/.*="([^"]+)"/\1/' | sort -u > /tmp/assets.txt
cat /tmp/assets.txt
echo
echo "########## 2. 逐个下载 js 并 grep agentIdentity / Agent Identity / codex ##########"
while read a; do
  case "$a" in
    /assets/*) curl -s --max-time 30 "http://127.0.0.1:8080$a" -o "/tmp$(basename "$a")" 2>/dev/null
      cnt=$(grep -aoE 'agentIdentity|Agent Identity|codex-session|agent_identity' "/tmp$(basename "$a")" 2>/dev/null | wc -l)
      echo "$a  -> 大小 $(wc -c < /tmp$(basename "$a") 2>/dev/null) bytes, 命中 $cnt"
      ;;
  esac
done < /tmp/assets.txt
echo
echo "########## 3. 在所有下载的 js 里找 'Agent Identity' 上下文(确认 UI 是否有该选项) ##########"
grep -aoE '.{0,50}Agent Identity.{0,80}' /tmp/*.js 2>/dev/null | head -10
echo "--- 找授权方式选项数组 (auth methods) ---"
grep -aoE '.{0,40}agentIdentity.{0,40}' /tmp/*.js 2>/dev/null | head -10
echo
echo "########## 4. 找前端实际调用的 codex 导入 API 路径 ##########"
grep -aoE '/api/[a-zA-Z0-9_/-]*codex[a-zA-Z0-9_/-]*' /tmp/*.js 2>/dev/null | sort -u | head
grep -aoE 'import/codex[a-zA-Z0-9_/-]*' /tmp/*.js 2>/dev/null | sort -u | head
echo
echo "########## 5. 后端二进制真实路由片段(确认导入端点路径) ##########"
docker exec sub2api sh -c 'grep -aoE "/api/[a-zA-Z0-9_/-]*codex[a-zA-Z0-9_/-]*" /app/sub2api 2>/dev/null | sort -u | head'
docker exec sub2api sh -c 'grep -aoE "import/codex[a-zA-Z0-9_/-]*" /app/sub2api 2>/dev/null | sort -u | head'
docker exec sub2api sh -c 'grep -aoE "accounts/import[a-zA-Z0-9_/-]*" /app/sub2api 2>/dev/null | sort -u | head'
'''
stdin,stdout,stderr=ssh.exec_command(script,timeout=180)
print(stdout.read().decode("utf-8","replace"))
e=stderr.read().decode("utf-8","replace")
if e.strip(): print("[stderr]\n",e)
ssh.close()
