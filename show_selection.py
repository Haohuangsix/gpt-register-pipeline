# -*- coding: utf-8 -*-
"""只读展示：当前会自动选哪个国家（验证筛选机制，不取号）。"""
import os
import sys

# 让脚本能 import config / core
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import codex as _cfg
from core.sms_country_selector import select_best_country

print(f"SMS_SERVICE={_cfg.SMS_SERVICE}")
print(f"SMS_SELECT_MAX_PRICE={getattr(_cfg, 'SMS_SELECT_MAX_PRICE', 0.08)}")
print(f"SMS_SELECT_PREFER_PHYSICAL={getattr(_cfg, 'SMS_SELECT_PREFER_PHYSICAL', True)}")
print(f"SMS_AUTO_SELECT_COUNTRY={getattr(_cfg, 'SMS_AUTO_SELECT_COUNTRY', True)}")
print(f"(当前写死 SMS_COUNTRY={_cfg.SMS_COUNTRY})\n")

rows = select_best_country()
print(f"=== 符合条件国家数: {len(rows)} ===")
print(f"{'cid':>5}  {'name':<22} {'price$':>8} {'count':>8} {'physical':>9}")
for cid, name, price, cnt, phys in rows[:30]:
    mark = " *真实号" if phys > 0 else ""
    print(f"{cid:>5}  {name:<22} {price:>8.3f} {cnt:>8} {phys:>9}{mark}")

if rows:
    best = rows[0]
    print(f"\n>>> 推荐国家: cid={best[0]} ({best[1]}), price=${best[2]:.3f}, count={best[3]}, physical={best[4]}")
else:
    print("\n>>> 无符合条件国家！(可能全部缺货或超价)")
