# -*- coding: utf-8 -*-
"""
接码国家自动筛选。

背景：hero-sms（SMS-Activate 兼容）的 openai 服务码是 "dr"。
`getPrices(service=dr)` 一个调用就能拿到所有国家的价格+库存：

    {"国家id": {"dr": {"cost": 0.099, "count": 100, "physicalCount": 0}}, ...}

  - cost         : 该国家单号价格（USD）
  - count        : 可用号码总数（含虚拟/物理）
  - physicalCount: 真实手机号数量（OpenAI 更可能接受；纯虚拟号常被静默拒）

筛选规则（用户要求）：
  1. 价格 <= SMS_SELECT_MAX_PRICE（默认 0.08 USD），超过的不要；
  2. 必须有货（count > 0）；
  3. 按"手机号多"排序——优先 physicalCount>0 的真实号，再按库存降序，
     尽量选库存最多的国家，同时规避之前踩到的"美国虚拟号被 OpenAI 静默拒"。

只读 getPrices/getCountries，不取号、不花钱。结果缓存 5 分钟。
"""
import json
import logging
import time

from curl_cffi.requests import Session as CurlSession
from config import codex as _cfg
from config import IMPERSONATE

logger = logging.getLogger(__name__)

# 模块级缓存：避免每次取号都查一次 API
_CACHE_TTL = 300
_cache = {"at": 0.0, "rows": None}


class SmsSelectError(RuntimeError):
    """国家筛选失败。"""


def _http() -> CurlSession:
    s = CurlSession(impersonate=IMPERSONATE)
    s.timeout = _cfg.SMS_REQUEST_TIMEOUT
    return s


def fetch_openai_prices(http=None) -> dict:
    """getPrices(service=dr) -> {country_id(str): {"cost":float,"count":int,"physical":int}}"""
    own = http is None
    http = http or _http()
    try:
        params = {
            "api_key": _cfg.SMS_API_KEY,
            "action": "getPrices",
            "service": _cfg.SMS_SERVICE,
        }
        resp = http.get(_cfg.SMS_API_BASE, params=params)
        text = (resp.text or "").strip()
        if not text or text.startswith("BAD") or text.startswith("NO"):
            raise SmsSelectError(f"getPrices 失败：{text[:120]}")
        data = json.loads(text)
        out = {}
        for cid, svc_map in data.items():
            if not isinstance(svc_map, dict):
                continue
            svc = svc_map.get(_cfg.SMS_SERVICE) or svc_map.get(str(_cfg.SMS_SERVICE))
            if not isinstance(svc, dict):
                continue
            try:
                out[str(cid)] = {
                    "cost": float(svc.get("cost", 0)),
                    "count": int(svc.get("count", 0)),
                    "physical": int(svc.get("physicalCount", 0)),
                }
            except Exception:
                continue
        return out
    finally:
        if own:
            http.close()


def fetch_country_names(http=None) -> dict:
    """getCountries -> {country_id(str): name}"""
    own = http is None
    http = http or _http()
    try:
        params = {"api_key": _cfg.SMS_API_KEY, "action": "getCountries"}
        resp = http.get(_cfg.SMS_API_BASE, params=params)
        text = (resp.text or "").strip()
        try:
            data = json.loads(text)
        except Exception:
            return {}
        names = {}
        for cid, info in data.items():
            if isinstance(info, dict):
                names[str(info.get("id", cid))] = (
                    info.get("eng") or info.get("chn") or str(cid)
                )
        return names
    finally:
        if own:
            http.close()


def select_best_country(
    max_price: float | None = None,
    prefer_physical: bool | None = None,
    force_refresh: bool = False,
    http=None,
) -> list:
    """
    返回排序后的候选列表：
        [(cid, name, cost, count, physical), ...]，rows[0] 即最优。

    排序：
      prefer_physical=True（默认）：
        优先 physical>0 的真实号国家；组内按 (physical, count) 降序。
      prefer_physical=False：
        直接按 count 降序。
    """
    max_price = (
        max_price
        if max_price is not None
        else float(getattr(_cfg, "SMS_SELECT_MAX_PRICE", 0.08) or 0.08)
    )
    prefer_physical = (
        prefer_physical
        if prefer_physical is not None
        else bool(getattr(_cfg, "SMS_SELECT_PREFER_PHYSICAL", True))
    )

    global _cache
    if (
        not force_refresh
        and _cache["rows"] is not None
        and (time.time() - _cache["at"]) < _CACHE_TTL
    ):
        return _cache["rows"]

    own = http is None
    http = http or _http()
    try:
        prices = fetch_openai_prices(http)
        names = fetch_country_names(http)
    finally:
        if own:
            http.close()

    rows = []
    for cid, info in prices.items():
        if info["count"] <= 0:
            continue
        if info["cost"] > max_price:
            continue
        rows.append(
            (cid, names.get(cid, "?"), info["cost"], info["count"], info["physical"])
        )

    if prefer_physical:
        rows.sort(key=lambda r: (r[4] > 0, r[4], r[3]), reverse=True)
    else:
        rows.sort(key=lambda r: r[3], reverse=True)

    _cache = {"at": time.time(), "rows": rows}
    return rows


def pick_country_id(
    max_price: float | None = None,
    prefer_physical: bool | None = None,
    force_refresh: bool = False,
) -> str | None:
    """返回最优国家 id 字符串；无可用时返回 None。"""
    rows = select_best_country(
        max_price=max_price, prefer_physical=prefer_physical, force_refresh=force_refresh
    )
    if not rows:
        return None
    return rows[0][0]


def clear_cache() -> None:
    """强制下次重新拉取。"""
    global _cache
    _cache = {"at": 0.0, "rows": None}
