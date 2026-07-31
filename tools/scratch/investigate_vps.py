import os, sys, paramiko

HOST = os.environ["VPS_HOST"]
PORT = int(os.environ.get("VPS_PORT", "22"))
USER = os.environ.get("VPS_USER", "root")
PASS = os.environ["VPS_PASS"]

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
print(f"[*] 连接 {USER}@{HOST}:{PORT} ...")
try:
    ssh.connect(HOST, port=PORT, username=USER, password=PASS,
                timeout=30, banner_timeout=45, auth_timeout=45,
                look_for_keys=False, allow_agent=False,
                compress=True)
except Exception as e:
    print("[!] 连接失败:", repr(e)); sys.exit(1)
print("[+] 连接成功\n")

# 单次执行，尽量少的往返
script = r'''
set +e
echo "########## 1. OS & 内核 ##########"
cat /etc/os-release 2>/dev/null | egrep '^(NAME|VERSION)='
uname -m
echo
echo "########## 2. sub2api 进程 ##########"
ps aux | grep -iE 'sub2api|sub2-api|s2a|codex' | grep -v grep
echo "--- sub2api 相关 docker 容器 ---"
docker ps -a 2>/dev/null | grep -iE 'sub2|codex'
echo
echo "########## 3. 安装位置探测 ##########"
for p in /opt/sub2api /root/sub2api /usr/local/sub2api /home/*/sub2api /srv/sub2api /www/sub2api; do [ -e "$p" ] && echo "FOUND: $p"; done
find / -iname 'sub2api' -maxdepth 6 2>/dev/null | grep -vE '/proc/|/sys/' | head -20
echo
echo "########## 4. 任意 sub2api 可执行/目录 ##########"
ls -la /opt 2>/dev/null | head -30
ls -la /root 2>/dev/null | head -40
echo
echo "########## 5. 前端界面文件(找 Agent Identity 选项) ##########"
find / -iname '*.js' -path '*sub2api*' 2>/dev/null | head -10
find / -type d -iname 'sub2api*' 2>/dev/null | grep -iE 'front|web|dist|build|asset' | head -10
echo
echo "########## 6. 后端可执行找 agent identity 关键字 ##########"
grep -rIl 'agentIdentity\|agent_identity\|AgentIdentity\|codex' /opt /root /usr/local 2>/dev/null | grep -i sub2 | head -20
echo
echo "########## 7. 端口监听 ##########"
ss -ltnp 2>/dev/null | head -20 || netstat -ltnp 2>/dev/null | head -20
echo
echo "########## 8. sub2api 版本号(尝试) ##########"
find / -iname 'package.json' -path '*sub2api*' 2>/dev/null | head -5 | while read f; do echo "-> $f"; grep -m1 '"version"' "$f" 2>/dev/null; done
find / -path '*sub2api*' -name '*.go' 2>/dev/null | head -3
'''
stdin, stdout, stderr = ssh.exec_command(script, timeout=120)
out = stdout.read().decode("utf-8", "replace")
err = stderr.read().decode("utf-8", "replace")
print(out)
if err.strip():
    print("[stderr]\n", err)
ssh.close()
print("\n[*] 诊断完成")
