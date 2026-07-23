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
    cname = "cli-proxy-api"

    print("=== /root/.cli-proxy-api 全部文件 ===")
    a, _ = run(client, f"docker exec {cname} sh -c 'ls -la /root/.cli-proxy-api/'")
    print(a[:1500])

    print("\n=== 样本文件结构（token 已脱敏）===")
    cmd = (f"docker exec -i {cname} python3 - <<'PYEOF'\n"
           "import json,glob\n"
           "fs=glob.glob('/root/.cli-proxy-api/codex-*.json')\n"
           "print('FILES', fs)\n"
           "if fs:\n"
           "    d=json.load(open(fs[0]))\n"
           "    print('KEYS', list(d.keys()))\n"
           "    for k in d:\n"
           "        v=d[k]\n"
           "        if isinstance(v,str) and len(v)>40:\n"
           "            print(k, '<len=%d>'%len(v))\n"
           "        else:\n"
           "            print(k, repr(v)[:140])\n"
           "PYEOF")
    s, _ = run(client, cmd)
    print(s[:1500])

    print("\n=== config.yaml（非密钥行）===")
    c, _ = run(client, f"docker exec {cname} sh -c \"grep -viE 'key|secret|token|password|apikey|auth' /CLIProxyAPI/config.yaml | head -60\"")
    print(c[:1500])

    print("\n=== 管理 API 探测（容器内）===")
    m, _ = run(client, f"docker exec {cname} sh -c 'curl -s -m 5 -o /dev/null -w \"GET / -> %{{http_code}}\\n\" http://127.0.0.1:8317/ ; curl -s -m 5 -o /dev/null -w \"GET codex-auth-url -> %{{http_code}}\\n\" http://127.0.0.1:8317/v0/management/codex-auth-url'")
    print(m)

    client.close()

if __name__ == "__main__":
    main()
