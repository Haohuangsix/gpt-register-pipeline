# -*- coding: utf-8 -*-
"""诊断 GrizzlySMS：余额 + 哪些 service/country 有可用号码。不打印 key 明文。"""
import os, re, urllib.parse
import requests

# 从 .env 读取 SMS_API_KEY（不回显）
env_path = os.path.join(os.path.dirname(__file__), ".env")
kv = {}
if os.path.exists(env_path):
    for line in open(env_path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        kv[k.strip()] = v.strip().strip('"').strip("'")
KEY = kv.get("SMS_API_KEY", "")
BASE = kv.get("SMS_API_BASE", "https://api.grizzlysms.com/stubs/handler_api.php")
print("SMS_API_KEY 长度:", len(KEY), "(已脱敏)")
print("SMS_API_BASE:", BASE)
print("当前 .env SMS_SERVICE:", kv.get("SMS_SERVICE", "(未设置)"))
print("当前 .env SMS_COUNTRY:", kv.get("SMS_COUNTRY", "(未设置)"))
print("当前 .env SMS_PROVIDER:", kv.get("SMS_PROVIDER", "(未设置)"))
print()

def call(action, **extra):
    params = {"api_key": KEY, "action": action}
    params.update(extra)
    r = requests.get(BASE, params=params, timeout=30)
    return r.text.strip()

print("=== 1) getBalance ===")
print(call("getBalance"))
print()

# 候选 service 码：openai / dr；候选 country：当前10 / 美国187 / 葡萄牙117
services = ["openai", "dr", "fb", "go", "vm"]
countries = ["10", "187", "117"]
print("=== 2) getNumbersStatus (service x country) 查库存 ===")
for s in services:
    for c in countries:
        try:
            txt = call("getNumbersStatus", service=s, country=c)
            # 返回形如 ACCESS_NUMBER_COUNT:0 或空
            print(f"  service={s:8} country={c:4} -> {txt[:120]}")
        except Exception as e:
            print(f"  service={s:8} country={c:4} -> ERR {e}")
print()
print("=== 3) getCountries (前若干) ===")
try:
    print(call("getCountries")[:400])
except Exception as e:
    print("ERR", e)
print()
print("=== 4) getServices (前若干) ===")
try:
    print(call("getServices")[:400])
except Exception as e:
    print("ERR", e)
