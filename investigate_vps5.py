import os, sys, paramiko, time
HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]
ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ok=False
for attempt in range(1,6):
    try:
        ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=60,auth_timeout=60,look_for_keys=False,allow_agent=False,compress=True)
        ok=True; break
    except Exception as e:
        print(f"[retry {attempt}] {e!r}"); time.sleep(5)
if not ok: print("[!] 失败"); sys.exit(1)

script = r'''
set +e
echo "########## 1. 确认真实路由存在(无鉴权应 401 而非 404) ##########"
for p in "/api/v1/admin/accounts/import/codex-session" "/api/v1/admin/accounts/import/codex-session/"; do
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -X POST "http://127.0.0.1:8080$p" -H 'Content-Type: application/json' -d '[]')
  echo "POST $p -> $code"
done
echo
echo "########## 2. .env 中管理员鉴权相关(脱敏) ##########"
grep -iE 'ADMIN|JWT|SECRET|TOKEN|API_KEY|LOGIN|PASSWORD|USER|INIT' /opt/sub2api/.env | grep -viE 'DB_|REDIS_|POSTGRES_|SMTP|SLACK|WEBHOOK' | sed -E 's/(=).*/\1<hidden>/' | head -40
echo
echo "########## 3. 后端二进制中的管理员登录/鉴权端点 ##########"
docker exec sub2api sh -c 'grep -aoE "/api/[a-zA-Z0-9_/-]*(login|auth|token|admin|session)[a-zA-Z0-9_/-]*" /app/sub2api 2>/dev/null | sort -u | head -30'
echo
echo "########## 4. 前端如何获取管理员 token (前端里的登录/鉴权调用) ##########"
grep -aoE '/api/[a-zA-Z0-9_/-]*(login|auth|token|admin)[a-zA-Z0-9_/-]*' /tmp/index-LDmByCN9.js 2>/dev/null | sort -u | head -20
echo
echo "########## 5. 前端授权方式选项的来源(是否有从后端拉取的选项列表) ##########"
grep -aoE '.{0,30}(oauth|cookie|agentIdentity|authMode|authorizationMethod|auth_method).{0,30}' /tmp/index-LDmByCN9.js 2>/dev/null | head -20
echo
echo "########## 6. 是否有 build flag / 特性开关常量大写 ##########"
docker exec sub2api sh -c 'grep -aoE "ENABLE_[A-Z_]+|FEATURE_[A-Z_]+|AGENT_IDENTITY[A-Z_]*" /app/sub2api 2>/dev/null | sort -u | head'
'''
stdin,stdout,stderr=ssh.exec_command(script,timeout=180)
print(stdout.read().decode("utf-8","replace"))
e=stderr.read().decode("utf-8","replace")
if e.strip(): print("[stderr]\n",e)
ssh.close()
