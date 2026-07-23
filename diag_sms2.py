# -*- coding: utf-8 -*-
"""实测：service=dr 在候选国家取号，成功立即取消。不打印 key。"""
import os, json, time
import requests

env_path = os.path.join(os.path.dirname(__file__), ".env")
kv = {}
for line in open(env_path, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    kv[k.strip()] = v.strip().strip('"').strip("'")
KEY = kv.get("SMS_API_KEY", "")
BASE = kv.get("SMS_API_BASE", "https://hero-sms.com/stubs/handler_api.php")
SERVICE = "dr"

def call(action, **extra):
    params = {"api_key": KEY, "action": action}
    params.update(extra)
    return requests.get(BASE, params=params, timeout=30).text.strip()

# 1) 国家 33 是什么
print("=== getCountries：找 id=33 ===")
try:
    countries = json.loads(call("getCountries"))
    for cid, info in countries.items():
        if str(info.get("id")) == "33":
            print("  国家33 =", info.get("eng"), info.get("chn"))
except Exception as e:
    print("  ERR", e)

# 2) 实测取号：候选国家
candidates = ["33", "0", "187", "117", "9", "6", "1", "2"]
print("\n=== getNumber 实测 (service=dr) ===")
for c in candidates:
    try:
        txt = call("getNumber", service=SERVICE, country=c)
        if txt.startswith("ACCESS_NUMBER:"):
            parts = txt.split(":")
            aid = parts[1]
            phone = parts[2] if len(parts) > 2 else "?"
            print(f"  country={c:4} -> 成功取号 id={aid} phone={phone}  （立即取消）")
            # 立即取消释放
            try:
                cancel = call("setStatus", status="8", id=aid)
                print(f"           取消结果: {cancel[:60]}")
            except Exception as e:
                print(f"           取消失败: {e}")
        else:
            print(f"  country={c:4} -> {txt[:40]}")
    except Exception as e:
        print(f"  country={c:4} -> ERR {e}")
    time.sleep(1)
