# -*- coding: utf-8 -*-
"""打印 hero-sms 几个只读接口的原始响应（前 600 字符），确认真实格式。"""
import os, json
import requests

ENV = os.path.join(os.path.dirname(__file__), ".env")
kv = {}
for line in open(ENV, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    kv[k.strip()] = v.strip().strip('"').strip("'")

KEY = kv["SMS_API_KEY"]
BASE = kv.get("SMS_API_BASE", "https://hero-sms.com/stubs/handler_api.php")
SERVICE = kv.get("SMS_SERVICE", "dr")

def call(action, **extra):
    params = {"api_key": KEY, "action": action}
    params.update(extra)
    r = requests.get(BASE, params=params, timeout=30)
    return r.status_code, r.text.strip()

def show(label, resp):
    sc, txt = resp
    print(f"\n===== {label} ===== (HTTP {sc}, len {len(txt)})")
    print(txt[:600])

show("getNumbersStatus (无参)", call("getNumbersStatus"))
show("getNumbersStatus (service=dr)", call("getNumbersStatus", service=SERVICE))
show("getPrices (无参, v1)", call("getPrices"))
show("getPricesV2 (service=dr)", call("getPricesV2", service=SERVICE))
show("getPrices (service=dr, v1)", call("getPrices", service=SERVICE))
