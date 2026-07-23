import os, paramiko

HOST = os.environ.get("VPS_HOST", "107.174.48.248")
PORT = int(os.environ.get("VPS_PORT", "22"))
USER = os.environ.get("VPS_USER", "root")
PASS = os.environ.get("VPS_PASS", "")

def run(client, cmd, timeout=60):
    i, o, e = client.exec_command(cmd, timeout=timeout)
    return o.read().decode("utf-8", "replace"), e.read().decode("utf-8", "replace")

def main():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=HOST, port=PORT, username=USER, password=PASS, timeout=20, banner_timeout=20, auth_timeout=20)

    print("=== 宿主读取样本 codex-*.json 结构（脱敏）===")
    cmd = ("python3 - <<'PYEOF'\n"
           "import json,glob\n"
           "fs=sorted(glob.glob('/root/codex/codex-*.json'))\n"
           "print('COUNT', len(fs))\n"
           "f=fs[0]\n"
           "print('FIRST', f)\n"
           "d=json.load(open(f))\n"
           "print('KEYS', list(d.keys()))\n"
           "for k in d:\n"
           "    v=d[k]\n"
           "    if isinstance(v,str) and len(v)>40: print(' ', k, '<len=%d>'%len(v))\n"
           "    else: print(' ', k, repr(v)[:160])\n"
           "PYEOF")
    s, err = run(client, cmd)
    print(s)
    if err.strip():
        print("[err]", err[:300])

    print("\n=== /root/codex 目录 mtime / 是否像被 watch ===")
    a, _ = run(client, "ls -la --time-style=+%H:%M:%S /root/codex/ | head; echo '---'; stat -c '%y' /root/codex")
    print(a)

    client.close()

if __name__ == "__main__":
    main()
