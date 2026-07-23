#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把本地 codex_accounts/codex-*.json 按 CLIProxyAPI 命名规范上传到 VPS /root/codex/ 并验证加载。"""
import os, sys, json, glob, time
import paramiko

HOST = os.environ["VPS_HOST"]
PORT = int(os.environ.get("VPS_PORT", "22"))
USER = os.environ["VPS_USER"]
PASS = os.environ["VPS_PASS"]
REMOTE_DIR = os.environ.get("CODEX_REMOTE_DIR", "/root/codex")

def ssh_connect():
    for attempt in range(5):
        try:
            c = paramiko.SSHClient()
            c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(HOST, port=PORT, username=USER, password=PASS,
                      banner_timeout=60, auth_timeout=60, timeout=30)
            return c
        except Exception as e:
            print(f"  连接重试 {attempt+1}/5: {e}")
            time.sleep(5)
    raise RuntimeError("SSH 连接失败")

def run(c, cmd):
    stdin, stdout, stderr = c.exec_command(cmd, timeout=60)
    out = stdout.read().decode("utf-8", "ignore")
    err = stderr.read().decode("utf-8", "ignore")
    return out, err

def main():
    files = sorted(glob.glob("codex_accounts/codex-*.json"))
    files = [f for f in files if not os.path.basename(f).startswith("_")]
    if not files:
        print("没有可导入的 codex JSON")
        return 1
    print(f"待导入 {len(files)} 个文件")

    c = ssh_connect()
    sftp = c.open_sftp()
    run(c, f"mkdir -p {REMOTE_DIR}")

    uploaded = []
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        email = d.get("email")
        acc = d.get("account_id", "")
        prefix = acc.replace("-", "")[:8]
        plan = "free"
        remote_name = f"codex-{prefix}-{email}-{plan}.json"
        remote_path = f"{REMOTE_DIR}/{remote_name}"
        sftp.put(f, remote_path)
        uploaded.append(remote_name)
        print(f"  上传: {remote_name}")

    print("\n=== 远端 /root/codex 目录 ===")
    out, _ = run(c, f"ls -la {REMOTE_DIR}/ | grep -iE 'lotto|trisomy'")
    print(out or "(未匹配到刚上传的文件)")

    # 找 CLIProxyAPI 容器并触发/确认加载
    print("=== cli-proxy-api 容器状态 ===")
    out, _ = run(c, "docker ps --format '{{.Names}} {{.Image}} {{.Status}}' | grep -i proxy")
    print(out or "(未找到 proxy 容器)")

    # 查容器日志里是否加载了新账号（reload/watch）
    print("=== 容器近 20 行日志（看是否 reload auths）===")
    out, _ = run(c, "docker logs --tail 20 cli-proxy-api 2>&1 | tail -20")
    print(out)

    sftp.close()
    c.close()
    print("\n上传完成:", uploaded)
    return 0

if __name__ == "__main__":
    sys.exit(main())
