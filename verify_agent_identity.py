#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""端到端验证：用子2api 同款算法解密 task_id 并构造 AgentAssertion，打一次真实请求。"""
import base64, hashlib, json, time, sys
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import nacl.public
import nacl.signing

PROXY = "http://127.0.0.1:7897"
PROXIES = {"http": PROXY, "https": PROXY}
BASE = "https://auth.openai.com/api/accounts"

def b64std(b): return base64.standard_b64encode(b).decode()
def b64rawurl(b): return base64.urlsafe_b64encode(b).decode().rstrip("=")

def decrypt_task_id(priv_pkcs8_b64, encrypted_task_id):
    priv = serialization.load_der_private_key(base64.b64decode(priv_pkcs8_b64), password=None)
    seed = priv.private_bytes_raw()  # 32-byte Ed25519 seed
    digest = hashlib.sha512(seed).digest()
    cp = bytearray(digest[:32])
    cp[0] &= 248; cp[31] &= 127; cp[31] |= 64
    cp = bytes(cp)
    xpriv = nacl.public.PrivateKey(cp)
    ct = base64.b64decode(encrypted_task_id)
    return nacl.public.SealedBox(xpriv).decrypt(ct).decode()

def register_task(runtime_id, priv_pkcs8_b64):
    priv = serialization.load_der_private_key(base64.b64decode(priv_pkcs8_b64), password=None)
    seed = priv.private_bytes_raw()
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    payload = f"{runtime_id}:{ts}".encode()
    signing_key = nacl.signing.SigningKey(seed)
    sig = signing_key.sign(payload).signature
    body = {"timestamp": ts, "signature": b64std(sig)}
    r = requests.post(BASE + f"/v1/agent/{runtime_id}/task/register",
                      headers={"Content-Type":"application/json","Accept":"application/json"},
                      json=body, proxies=PROXIES, timeout=30)
    r.raise_for_status()
    j = r.json()
    et = j.get("encrypted_task_id") or j.get("encryptedTaskId")
    if et:
        return decrypt_task_id(priv_pkcs8_b64, et)
    return j.get("task_id") or j.get("taskId") or ""

def build_assertion(runtime_id, task_id, priv_pkcs8_b64):
    priv = serialization.load_der_private_key(base64.b64decode(priv_pkcs8_b64), password=None)
    seed = priv.private_bytes_raw()
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    payload = f"{runtime_id}:{task_id}:{ts}".encode()
    signing_key = nacl.signing.SigningKey(seed)
    sig = signing_key.sign(payload).signature
    env = {
        "agent_runtime_id": runtime_id,
        "task_id": task_id,
        "timestamp": ts,
        "signature": b64std(sig),
    }
    return "AgentAssertion " + b64rawurl(json.dumps(env).encode())

def main():
    rec = json.load(open("agent_identities.json", encoding="utf-8"))[0]  # built_webcast0b
    assert rec.get("success"), "该账号注册失败"
    runtime = rec["agent_runtime_id"]
    pk = rec["agent_private_key"]
    print(f"[*] 解密 task_id ... ({runtime})")
    task_id = register_task(runtime, pk)
    print(f"    task_id = {task_id}")
    assert task_id, "task_id 解密失败"
    print("[*] 构造 AgentAssertion 并请求 Responses API ...")
    auth = build_assertion(runtime, task_id, pk)
    r = requests.post("https://api.openai.com/v1/responses",
        headers={"Authorization": auth, "Content-Type": "application/json"},
        json={"model": "gpt-4.1-mini", "input": "Reply with exactly the word: pong"},
        proxies=PROXIES, timeout=40)
    print(f"    HTTP {r.status_code}")
    print("    body:", r.text[:600])

if __name__ == "__main__":
    main()
