import os, paramiko

HOST = os.environ.get("VPS_HOST", "107.174.48.248")
PORT = int(os.environ.get("VPS_PORT", "22"))
USER = os.environ.get("VPS_USER", "root")
PASS = os.environ.get("VPS_PASS", "")

def run(client, cmd, timeout=40):
    i, o, e = client.exec_command(cmd, timeout=timeout)
    return o.read().decode("utf-8", "replace"), e.read().decode("utf-8", "replace")

def main():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=HOST, port=PORT, username=USER, password=PASS, timeout=20, banner_timeout=20, auth_timeout=20)

    out, _ = run(client, "docker ps -a --no-trunc --format '{{.Names}}||{{.Image}}||{{.Ports}}||{{.ID}}'")
    print("=== DOCKER PS ===")
    print(out)
    cands = [l for l in out.splitlines() if ("cliproxy" in l.lower() or "cpa" in l.lower() or "proxyapi" in l.lower())]
    print("=== CANDIDATE CONTAINERS ===")
    for n in cands:
        print(n)
    if not cands:
        print("NO CLIProxyAPI container found by name; scanning port 8317 owner")
        run(client, "ss -tlnp | grep 8317")
        client.close(); return
    cname = cands[0].split("||")[0]
    print("\n=== INSPECT", cname, "===")
    m, _ = run(client, f"docker inspect {cname} --format 'MOUNTS={{{{json .Mounts}}}}'")
    print(m[:1500])
    env, _ = run(client, f"docker inspect {cname} --format 'ENV={{{{json .Config.Env}}}}'")
    print("ENV:", env[:1500])
    a, _ = run(client, f"docker exec {cname} sh -c 'echo ---APP---; ls -la /app 2>/dev/null; echo ---AUTHS---; ls -la /app/auths 2>/dev/null; find /app -maxdepth 4 -iname \"codex-*.json\" 2>/dev/null | head'")
    print("=== APP/AUTHS ===")
    print(a[:2000])
    # sample auth json structure (redact values but show keys)
    s, _ = run(client, f"docker exec {cname} sh -c 'f=$(find /app -maxdepth 4 -iname \"codex-*.json\" 2>/dev/null | head -1); if [ -n \"$f\" ]; then echo FILE=$f; python3 -c \"import json,sys; d=json.load(open(\\\"$f\\\")); print(\\\"KEYS:\\\", list(d.keys())); print(json.dumps(d, indent=2)[:800])\"; else echo NO_SAMPLE; fi'")
    print("=== SAMPLE AUTH STRUCTURE ===")
    print(s[:1500])
    # grep source for agent identity support
    g, _ = run(client, f"docker exec {cname} sh -c 'grep -rniE \"agent_identity|agentidentity|ed25519|private_key|auth_mode|agent_private_key\" /app --include=*.go 2>/dev/null | head -30'")
    print("=== SOURCE GREP (agent identity support) ===")
    print(g[:1500])
    client.close()

if __name__ == "__main__":
    main()
