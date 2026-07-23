import os, sys, paramiko
HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]
ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=45,auth_timeout=45,look_for_keys=False,allow_agent=False,compress=True)

script = r'''
set +e
echo "########## 1. docker-compose.yml ##########"
cat /opt/sub2api/docker-compose.yml
echo
echo "########## 2. .env 中和 feature / capability / agent / codex / 选项 相关 ##########"
grep -iE 'FEATURE|CAPABILITY|ENABLE|AGENT|CODEX|AUTH|ALLOW|OPENAI|OPTION' /opt/sub2api/.env | grep -viE 'SECRET|PASSWORD|TOKEN|KEY|DB_|REDIS_|POSTGRES' | head -40
echo
echo "########## 3. 前端 JS 里 'Agent Identity' 周边的选项渲染逻辑 ##########"
# 通过 HTTP 拉前端，找授权方式选项数组
curl -s --max-time 20 http://127.0.0.1:8080/ -o /tmp/index.html 2>/dev/null
echo "--- index.html 引用了哪些 js ---"
grep -oE '(src|href)="[^"]+\.js"' /tmp/index.html 2>/dev/null | head
JS=$(grep -oE '/assets/[^"]+\.js' /tmp/index.html 2>/dev/null | head -1)
echo "--- 主 JS: $JS ---"
if [ -n "$JS" ]; then
  curl -s --max-time 30 "http://127.0.0.1:8080$JS" -o /tmp/app.js 2>/dev/null
  echo "app.js 大小: $(wc -c < /tmp/app.js) bytes"
  echo "--- 搜索 Agent Identity / agentIdentity 上下文 ---"
  grep -aoE '.{80}Agent Identity.{120}' /tmp/app.js 2>/dev/null | head -5
  echo "--- 搜索授权方式选项数组 (常见: authMode / method / options) ---"
  grep -aoE '.{60}agentIdentity.{60}' /tmp/app.js 2>/dev/null | head -8
fi
echo
echo "########## 4. 是否有能力位接口 (capabilities / features) ##########"
curl -s --max-time 15 http://127.0.0.1:8080/api/v1/capabilities 2>/dev/null | head -c 600
echo
curl -s --max-time 15 http://127.0.0.1:8080/api/admin/capabilities 2>/dev/null | head -c 600
echo
echo "########## 5. 直接测 codex-session 导入端点是否存在(无需鉴权看 401/404/405) ##########"
curl -s -o /dev/null -w "POST /api/admin/accounts/import/codex-session -> %{http_code}\n" --max-time 15 -X POST http://127.0.0.1:8080/api/admin/accounts/import/codex-session -H 'Content-Type: application/json' -d '[]' 2>/dev/null
'''
stdin,stdout,stderr=ssh.exec_command(script,timeout=150)
print(stdout.read().decode("utf-8","replace"))
e=stderr.read().decode("utf-8","replace")
if e.strip(): print("[stderr]\n",e)
ssh.close()
