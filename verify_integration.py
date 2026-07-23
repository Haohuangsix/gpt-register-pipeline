# -*- coding: utf-8 -*-
"""轻量验证：acquire_number 的自动选国是否生效（只查价格，不取号、不花钱）。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import codex as _cfg
from core import sms_provider

print(f"SMS_AUTO_SELECT_COUNTRY = {getattr(_cfg, 'SMS_AUTO_SELECT_COUNTRY', False)}")
print(f"写死 SMS_COUNTRY        = {_cfg.SMS_COUNTRY}")
print(f"_resolve_country() 返回 = {sms_provider._resolve_country()!r}")
print("（若不花钱、返回 6 即印尼，说明自动选国集成成功）")
