import os, sys, json
import paramiko

HOST = os.environ.get("VPS_HOST", "107.174.48.248")
PORT = int(os.environ.get("VPS_PORT", "22"))
USER = os.environ.get("VPS_USER", "root")
PASS = os.environ.get("VPS_PASS", "")

def ssh_run(client, cmd, timeout=30):
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    return out, err

def main():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print(f"=== connecting {USER}@{HOST}:{PORT} ===")
    client.connect(hostname=HOST, port=PORT, username=USER, password=PASS, timeout=20, banner_timeout=20, auth_timeout=20)
    print("connected OK\n")

    probes = {
        "docker_ps": "docker ps -a --format '{{.Names}}\\t{{.Image}}\\t{{.Status}}\\t{{.Ports}}' 2>/dev/null",
        "listening_ports": "ss -tlnp 2>/dev/null | head -40 || netstat -tlnp 2>/dev/null | head -40",
        "opt_dir": "ls -la /opt 2>/dev/null",
        "root_dir": "ls -la /root 2>/dev/null | head -30",
        "find_cliproxy": "find / -iname '*cliproxy*' -maxdepth 7 2>/dev/null | head -20",
        "find_cliproxyapi": "find / -iname '*cli-proxy-api*' -maxdepth 7 2>/dev/null | head -20",
        "find_sub2api_dir": "ls -la /opt/sub2api 2>/dev/null; ls -la /opt/cliproxyapi 2>/dev/null",
    }
    for name, cmd in probes.items():
        print(f"\n========== {name} ==========")
        try:
            out, err = ssh_run(client, cmd)
            print(out)
            if err.strip():
                print("[err]", err[:500])
        except Exception as e:
            print("EXCEPTION:", e)

    client.close()

if __name__ == "__main__":
    main()
