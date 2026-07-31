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
    print("=== INSPECT", cname, "(mounts/env) ===")
    m, _ = run(client, f"docker inspect {cname} --format 'MOUNTS={{{{json .Mounts}}}}'")
    print(m[:2000])
    env, _ = run(client, f"docker inspect {cname} --format 'ENV={{{{json .Config.Env}}}}'")
    print("ENV:", env[:2000])

    print("\n=== APP DIR + auths ===")
    a, _ = run(client, f"docker exec {cname} sh -c 'echo ---APP---; ls -la /app 2>/dev/null; echo ---AUTHS---; ls -la /app/auths 2>/dev/null; find / -maxdepth 5 -type d -name auths 2>/dev/null | head'")
    print(a[:2000])

    print("\n=== SAMPLE codex-*.json (structure only) ===")
    s, _ = run(client, f"docker exec {cname} sh -c 'f=$(find / -maxdepth 6 -iname \"codex-*.json\" 2>/dev/null | head -1); if [ -n \"$f\" ]; then echo FILE=$f; python3 -c \"import json; d=json.load(open(\\\"$f\\\")); print(\\\"KEYS:\\\", list(d.keys())); import re; print(re.sub(r\\\\\\\"(\\\\\\\"access_token\\\\\\\"|\\\\\\\"refresh_token\\\\\\\"|\\\\\\\"id_token\\\\\\\"):\\\\\\\"[^\\\\\\\"]*\\\\\\\", r\\\\\\\"\\\\1:\\\\\\\"<redacted>\\\\\\\", json.dumps(d)[:900]))\"; else echo NO_SAMPLE; fi'")
    print(s[:1500])

    print("\n=== SOURCE GREP: agent identity / auth modes / import ===")
    g, _ = run(client, f"docker exec {cname} sh -c 'grep -rniE \"agent_identity|agentidentity|ed25519|private_key|agent_private_key|auth_mode|auths/|import\" /app --include=*.go 2>/dev/null | grep -iE \"agent|auth_mode|auths|import\" | head -40'")
    print(g[:2000])

    print("\n=== SOURCE GREP: token field names expected ===")
    g2, _ = run(client, f"docker exec {cname} sh -c 'grep -rniE \"refresh_token|access_token|id_token|account_id|\\\"type\\\"\" /app --include=*.go 2>/dev/null | head -30'")
    print(g2[:1500])

    client.close()

if __name__ == "__main__":
    main()
