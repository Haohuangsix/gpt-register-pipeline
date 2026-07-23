#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
复现 OpenAI Codex CLI 的 Agent Identity 注册（agent/register），
为免费 ChatGPT 账号生成可长期使用的 agent identity，并拼成 sub2api 的导入格式。

公钥格式（从 openai/codex 源码 codex-rs/agent-identity/src/lib.rs 还原）：
  agent_public_key = "ssh-ed25519 " + base64("ssh-ed25519" || 32字节原始Ed25519公钥)
 私钥存储 = PKCS#8 DER 的标准 base64（带填充）

请求：
  POST https://auth.openai.com/api/accounts/v1/agent/register
  Authorization: Bearer <ChatGPT access_token>
  body = {
    "abom": {"agent_version":"0.145.0","agent_harness_id":"codex-cli","running_location":"Cli-windows"},
    "agent_public_key": "<ssh-ed25519 字符串>",
    "capabilities": ["responsesapi"],
    "ttl": null
  }
"""
import base64
import json
import os
import struct
import sys
import time

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

PROXY = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "http://127.0.0.1:7897"
PROXIES = {"http": PROXY, "https": PROXY}
BASE = "https://auth.openai.com/api/accounts"
AGENT_VERSION = "0.145.0"
HARNESS_ID = "codex-cli"
RUNNING_LOCATION = "Cli-windows"

SESSION_SOURCE_OS = "windows"  # 当前运行平台


def b64std(b: bytes) -> str:
    return base64.standard_b64encode(b).decode("ascii")


def gen_keys():
    priv = Ed25519PrivateKey.generate()
    priv_pkcs8 = priv.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    priv_pkcs8_b64 = b64std(priv_pkcs8)
    pub = priv.public_key()
    pub_raw = pub.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )  # 32 bytes
    # SSH-ed25519 公钥字符串
    blob = b""
    blob += struct.pack(">I", 11) + b"ssh-ed25519"
    blob += struct.pack(">I", len(pub_raw)) + pub_raw
    pub_ssh = "ssh-ed25519 " + b64std(blob)
    return priv, priv_pkcs8_b64, pub_ssh


def register_agent(token: str, pub_ssh: str):
    url = BASE + "/v1/agent/register"
    body = {
        "abom": {
            "agent_version": AGENT_VERSION,
            "agent_harness_id": HARNESS_ID,
            "running_location": RUNNING_LOCATION,
        },
        "agent_public_key": pub_ssh,
        "capabilities": ["responsesapi"],
        "ttl": None,
    }
    r = requests.post(
        url,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"},
        json=body,
        proxies=PROXIES,
        timeout=30,
    )
    return r


def register_task(token: str, runtime_id: str, priv_pkcs8_b64: str):
    """注册一个 task（sub2api 首次请求也会做；这里预先做一次以便拿到 task_id）。"""
    priv = serialization.load_der_private_key(
        base64.standard_b64decode(priv_pkcs8_b64), password=None
    )
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    payload = f"{runtime_id}:{ts}".encode()
    sig = priv.sign(payload)
    body = {"timestamp": ts, "signature": b64std(sig)}
    url = BASE + f"/v1/agent/{runtime_id}/task/register"
    r = requests.post(
        url,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        json=body,
        proxies=PROXIES,
        timeout=30,
    )
    return r


def main():
    bundle_path = "sub2api_import_bundle.json"
    with open(bundle_path, "r", encoding="utf-8") as f:
        bundle = json.load(f)
    accounts = bundle["data"]["accounts"]

    out = []
    sub2api_items = []
    for acc in accounts:
        name = acc["name"]
        creds = acc["credentials"]
        token = creds.get("access_token", "")
        # 从 access_token 解码 chatgpt_user_id / account_id（若 bundle 没有直接给）
        chatgpt_user_id = acc.get("extra", {}).get("chatgpt_account_id", "")
        # bundle 里 extra.chatgpt_account_id 实际是 account id；user_id 需从 token 取
        account_id = acc.get("extra", {}).get("chatgpt_account_id", "")
        # 从 access_token 的 https://api.openai.com/auth claim 取 chatgpt_user_id
        import base64 as _b64
        def _b64dec(s):
            s += "=" * (-len(s) % 4)
            return _b64.urlsafe_b64decode(s)
        try:
            payload = json.loads(_b64dec(token.split(".")[1]))
            oa = payload.get("https://api.openai.com/auth", {})
            account_id = oa.get("chatgpt_account_id", account_id)
            chatgpt_user_id = oa.get("chatgpt_user_id", chatgpt_user_id)
        except Exception as e:
            print(f"  [warn] {name} 解析 token claims 失败: {e}")
        email = payload.get("https://api.openai.com/profile", {}).get("email") or payload.get("email", "")
        plan_type = oa.get("chatgpt_plan_type", "free") if False else "free"
        plan_type = oa.get("chatgpt_plan_type", "free")

        print(f"[*] {name}: 生成密钥并注册 agent identity ...")
        priv, priv_pkcs8_b64, pub_ssh = gen_keys()
        r = register_agent(token, pub_ssh)
        print(f"    register status={r.status_code} body={r.text[:300]}")
        if r.status_code < 200 or r.status_code >= 300:
            print(f"    [FAIL] {name} agent/register 失败")
            out.append({"name": name, "success": False, "error": r.text[:500]})
            continue
        try:
            resp = r.json()
        except Exception:
            print(f"    [FAIL] {name} 响应非 JSON: {r.text[:300]}")
            out.append({"name": name, "success": False, "error": r.text[:500]})
            continue
        runtime_id = resp.get("agent_runtime_id")
        if not runtime_id:
            print(f"    [FAIL] {name} 响应缺少 agent_runtime_id: {r.text[:300]}")
            out.append({"name": name, "success": False, "error": r.text[:500]})
            continue
        print(f"    runtime_id={runtime_id}")

        # 预注册一个 task（可选，让 sub2api 直接用）
        task_id = ""
        try:
            r2 = register_task(token, runtime_id, priv_pkcs8_b64)
            print(f"    task/register status={r2.status_code} body={r2.text[:200]}")
            if r2.status_code < 300:
                j2 = r2.json()
                task_id = j2.get("task_id") or j2.get("taskId") or j2.get("encrypted_task_id") or j2.get("encryptedTaskId") or ""
        except Exception as e:
            print(f"    [warn] task/register 异常: {e}")

        rec = {
            "name": name,
            "success": True,
            "agent_runtime_id": runtime_id,
            "agent_private_key": priv_pkcs8_b64,
            "public_key_ssh": pub_ssh,
            "task_id": task_id,
            "account_id": account_id,
            "chatgpt_user_id": chatgpt_user_id,
            "email": email,
            "plan_type": plan_type,
            "chatgpt_account_is_fedramp": False,
        }
        out.append(rec)
        sub2api_items.append({
            "auth_mode": "agentIdentity",
            "agent_identity": {
                "agent_runtime_id": runtime_id,
                "agent_private_key": priv_pkcs8_b64,
                "task_id": task_id,
                "account_id": account_id,
                "chatgpt_user_id": chatgpt_user_id,
                "email": email,
                "plan_type": plan_type,
                "chatgpt_account_is_fedramp": False,
            },
        })

    with open("agent_identities.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    with open("agent_identity_sub2api_import.json", "w", encoding="utf-8") as f:
        json.dump(sub2api_items, f, indent=2, ensure_ascii=False)
    ok = sum(1 for x in out if x.get("success"))
    print(f"\n[done] 成功 {ok}/{len(out)} 个账号。输出: agent_identities.json, agent_identity_sub2api_import.json")


if __name__ == "__main__":
    main()
