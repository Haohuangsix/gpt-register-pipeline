import os, sys, paramiko
HOST=os.environ["VPS_HOST"]; PORT=int(os.environ.get("VPS_PORT","22"))
USER=os.environ.get("VPS_USER","root"); PASS=os.environ["VPS_PASS"]
ssh=paramiko.SSHClient(); ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST,port=PORT,username=USER,password=PASS,timeout=30,banner_timeout=45,auth_timeout=45,look_for_keys=False,allow_agent=False,compress=True)

script = r'''
set +e
echo "########## A. 部署脚本 ##########"
cat /root/deploy_vps.sh 2>/dev/null
echo
echo "########## B. 容器镜像与创建时间 ##########"
docker inspect sub2api --format 'Image={{.Config.Image}}  Created={{.Created}}  Restart={{.HostConfig.RestartPolicy.Name}}' 2>/dev/null
echo "--- 宿主机 /opt/sub2api 结构 ---"
ls -la /opt/sub2api 2>/dev/null
echo
echo "########## C. 容器内 /app 与版本探测 ##########"
docker exec sub2api sh -c 'ls -la /app 2>/dev/null; echo "--- version ---"; (/app/sub2api --version 2>&1 | head -3); (/app/sub2api version 2>&1 | head -3)'
echo
echo "########## D. 二进制内是否含 Agent Identity / codex 特性 ##########"
docker exec sub2api sh -c 'grep -ao "agentIdentity\|agent_identity\|Agent Identity\|codex-session\|import/codex\|agent/register" /app/sub2api 2>/dev/null | sort | uniq -c'
echo "--- 若上面为空，说明当前二进制未编译该特性 ---"
echo
echo "########## E. docker images 实际 digest ##########"
docker images --digests weishaw/sub2api 2>/dev/null
echo
echo "########## F. docker-compose / 启动参数 ##########"
find / -maxdepth 4 \( -name 'docker-compose.yml' -o -name 'docker-compose.yaml' -o -name 'compose.yml' \) 2>/dev/null | grep -i sub2
grep -ril 'weishaw/sub2api' /opt /root /etc 2>/dev/null | head
'''
stdin,stdout,stderr=ssh.exec_command(script,timeout=120)
print(stdout.read().decode("utf-8","replace"))
e=stderr.read().decode("utf-8","replace")
if e.strip(): print("[stderr]\n",e)
ssh.close()
