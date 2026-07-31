# -*- coding: utf-8 -*-
"""
只读探查 hero-sms（SMS-Activate 兼容）：
  1. getCountries             -> 国家 id -> 名称
  2. getNumbersStatus(dr)     -> 各国家 openai 服务库存数量
  3. getPricesV2(dr)          -> 各国家 openai 服务价格(USD)
合并后按用户规则筛选：price <= MAX_PRICE 且 count>0，按 count 降序。
不取号、不花钱。
"""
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
MAX_PRICE = float(kv.get("SMS_MAX_PRICE") or "0.08")

print(f"SMS_API_BASE={BASE}")
print(f"SMS_SERVICE={SERVICE}  MAX_PRICE={MAX_PRICE}")

def call(action, **extra):
    params = {"api_key": KEY, "action": action}
    params.update(extra)
    r = requests.get(BASE, params=params, timeout=30)
    return r.text.strip()

# 1) 国家名称
country_name = {}
try:
    countries = json.loads(call("getCountries"))
    for cid, info in countries.items():
        if isinstance(info, dict):
            country_name[str(info.get("id", cid))] = info.get("eng") or info.get("chn") or str(cid)
    print(f"\n[getCountries] 国家数: {len(country_name)}")
except Exception as e:
    print(f"[getCountries] ERR {e}")

# 2) 库存
counts = {}
try:
    raw = call("getNumbersStatus", service=SERVICE)
    data = json.loads(raw)
    # 容错：顶层可能是 服务码分组 或 国家id分组
    if isinstance(data, dict):
        if SERVICE in data and isinstance(data[SERVICE], dict):
            data = data[SERVICE]
        for k, v in data.items():
            try:
                counts[str(k)] = int(v)
            except Exception:
                pass
    print(f"[getNumbersStatus] 有库存国家数: {len(counts)}")
except Exception as e:
    print(f"[getNumbersStatus] ERR {e}\n{raw[:200] if 'raw' in dir() else ''}")

# 3) 价格 (v2, 失败回退 v1)
prices = {}
for act in ("getPricesV2", "getPrices"):
    try:
        raw = call(act, service=SERVICE)
        if not raw or raw.startswith("BAD") or raw.startswith("NO"):
            continue
        data = json.loads(raw)
        if isinstance(data, dict):
            if SERVICE in data and isinstance(data[SERVICE], dict):
                data = data[SERVICE]
            for k, v in data.items():
                # v2: 值可能是 [price, name] 或 price 字符串/数字
                if isinstance(v, list):
                    p = v[0]
                else:
                    p = v
                try:
                    prices[str(k)] = float(p)
                except Exception:
                    pass
        if prices:
            print(f"[getPricesV2] 价格国家数: {len(prices)}")
            break
    except Exception as e:
        print(f"[{act}] ERR {e}")
        continue

# 4) 合并筛选
print(f"\n=== 筛选: price <= {MAX_PRICE} 且 有库存, 按库存降序 (top 30) ===")
rows = []
for cid, cnt in counts.items():
    if cnt <= 0:
        continue
    price = prices.get(cid)
    if price is None:
        continue
    if price > MAX_PRICE:
        continue
    rows.append((cid, country_name.get(cid, "?"), price, cnt))
rows.sort(key=lambda r: r[3], reverse=True)

total_count = sum(r[3] for r in rows)
print(f"符合条件国家数: {len(rows)}  总可用号码: {total_count}")
print(f"{'cid':>5}  {'name':<22} {'price$':>8} {'count':>8}")
for cid, name, price, cnt in rows[:30]:
    print(f"{cid:>5}  {name:<22} {price:>8.3f} {cnt:>8}")

if rows:
    best = rows[0]
    print(f"\n>>> 推荐国家: cid={best[0]} ({best[1]}), price=${best[2]:.3f}, count={best[3]}")

# 额外：明确打印几个候选已知国家
print("\n=== 已知候选国家对照 ===")
for cid, label in [("33","哥伦比亚"),("187","美国"),("117","葡萄牙"),("6","印尼"),("1","乌克兰"),("2","哈萨克"),("10","日本?"),("0","英国")]:
    print(f"  cid={cid:>4} ({label}): price={prices.get(cid,'?')}, count={counts.get(cid,'?')}")
