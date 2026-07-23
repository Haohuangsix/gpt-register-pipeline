#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
最小 H 后台（复用模式）：在本地 127.0.0.1:8788 实现 H 取号服务的 reusable 模式，
包一层 hero-sms(SMS-Activate 兼容) 的 GET 文本接口，使"一个手机号顺序服务多个 GPT 账号"。

端点（与 core/sms_provider.py 对应）：
  POST /api/admin/h/take-reusable-phone  {projectId, country}
        -> {"item": {"id", "phone", "usedCount"}, "reused", "duplicate"}
  POST /api/admin/h/fetch-code            {id}
        -> {"code", "item": {"status"}}
  POST /api/admin/h/release               {"id"} | {"ids"}
        -> {"released", "failed"}

复用逻辑：
  - 同一 (projectId, country) 池在 usedCount 达到 SMS_MAX_REUSE_PER_NUMBER(默认3) 之前，
    复用同一个 hero 号（返回相同 activation_id + phone，reused=True）。
  - usedCount 用 0 基计数（已服务过的账号数），保证调用方 `used < limit` 在第 1/2/3 次都通过，
    第 4 次才换号。
  - fetch-code 对同一个号做"新码去重"：上一个账号已消费的码不会被再次返回给下一个账号。

状态：进程内内存字典（无持久化）。Bearer 校验 H_ADMIN_AUTH_CODE。
"""
import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from curl_cffi.requests import Session as CurlSession

_IMPERSONATE = "chrome146"  # 与 config.browser.IMPERSONATE 保持一致，hero-sms 会拦截非浏览器 UA

# ---------------------------------------------------------------
# 配置：优先环境变量，回退 .env（与项目共用 SMS_API_KEY / SMS_API_BASE 等）
# ---------------------------------------------------------------
def _load_env(path=".env"):
    env = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return env


_ENV = _load_env()
def cfg(name, default=""):
    return os.environ.get(name, _ENV.get(name, default))


SMS_API_KEY = cfg("SMS_API_KEY")
SMS_API_BASE = cfg("SMS_API_BASE", "https://hero-sms.com/stubs/handler_api.php")
SMS_SERVICE = cfg("SMS_SERVICE", "dr")
SMS_MAX_PRICE = cfg("SMS_MAX_PRICE", "")
MAX_REUSE = int(cfg("SMS_MAX_REUSE_PER_NUMBER", "3") or 3)
AUTH_CODE = os.environ.get("H_ADMIN_AUTH_CODE", cfg("H_ADMIN_AUTH_CODE", ""))
LISTEN_HOST = os.environ.get("H_LISTEN_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("H_LISTEN_PORT", "8788"))
REQUEST_TIMEOUT = 30

_lock = threading.Lock()
# 池：key=(projectId, country) -> {"activation_id", "phone", "served_count"}
POOLS = {}
# 激活：activation_id -> {"projectId","country","phone","last_code","created_at"}
ACTIVATIONS = {}


def _hero_get(params: dict) -> str:
    params = dict(params)
    params["api_key"] = SMS_API_KEY
    s = CurlSession(impersonate=_IMPERSONATE)
    try:
        resp = s.get(SMS_API_BASE, params=params, timeout=REQUEST_TIMEOUT)
        return (resp.text or "").strip()
    finally:
        try:
            s.close()
        except Exception:
            pass


def acquire_hero_number(country: str):
    params = {"action": "getNumber", "service": SMS_SERVICE, "country": country}
    if SMS_MAX_PRICE:
        params["maxPrice"] = SMS_MAX_PRICE
    text = _hero_get(params)
    if text.startswith("ACCESS_NUMBER:"):
        parts = text.split(":")
        return parts[1].strip(), parts[2].strip()
    return None, text  # 错误文本


def hero_get_status(activation_id: str) -> str:
    return _hero_get({"action": "getStatus", "id": activation_id})


def hero_cancel(activation_id: str) -> str:
    return _hero_get({"action": "setStatus", "status": "8", "id": activation_id})


# ---------------------------------------------------------------
# 业务逻辑
# ---------------------------------------------------------------
def take_reusable_phone(project_id: str, country: str):
    key = (project_id, country)
    with _lock:
        entry = POOLS.get(key)
        if entry:
            # 全程复用同一 hero 号：不取第二个号，避免多次扣费（实测"一号多账号"用）。
            used_count = entry["served_count"]
            entry["served_count"] += 1
            reused = used_count > 0
            return {
                "item": {
                    "id": entry["activation_id"],
                    "phone": entry["phone"],
                    "usedCount": used_count,
                },
                "reused": reused,
                "duplicate": False,
            }
        # 首次：取一个 hero 号
        aid, phone = acquire_hero_number(country)
        if aid is None:
            return {"error": f"getNumber 失败: {phone}"}
        POOLS[key] = {"activation_id": aid, "phone": phone, "served_count": 1}
        ACTIVATIONS[aid] = {
            "projectId": project_id,
            "country": country,
            "phone": phone,
            "last_code": None,
            "created_at": time.time(),
        }
        return {
            "item": {"id": aid, "phone": phone, "usedCount": 0},
            "reused": False,
            "duplicate": False,
        }


def fetch_code(activation_id: str):
    with _lock:
        act = ACTIVATIONS.get(activation_id)
    if not act:
        return {"code": "", "item": {"status": "NOT_FOUND"}}
    try:
        text = hero_get_status(activation_id)
    except Exception as exc:  # noqa: BLE001
        return {"code": "", "item": {"status": f"ERR:{exc}"}}
    if text.startswith("STATUS_OK:"):
        c = text.split(":", 1)[1].strip()
        # 新码去重：上一个账号已消费的码不再返回给当前账号
        if c != act["last_code"]:
            act["last_code"] = c
            return {"code": c, "item": {"status": "OK"}}
        return {"code": "", "item": {"status": "DUP"}}
    if text == "STATUS_CANCEL":
        return {"code": "", "item": {"status": "CANCEL"}}
    return {"code": "", "item": {"status": text}}


def release_ids(ids):
    # 复用测试模式：release 不再真正取消 hero 号（否则会取第二个号、重复扣费）。
    # 仅做本地状态确认；hero 号靠 20 分钟有效期自然过期回收，本测试最多只取 1 个号。
    released = 0
    failed = []
    for aid in ids:
        with _lock:
            act = ACTIVATIONS.get(aid)
        if act is None:
            failed.append({"id": aid, "reason": "not_found"})
            continue
        released += 1
    return {"released": released, "failed": failed}


# ---------------------------------------------------------------
# HTTP 处理
# ---------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # 简化日志
        print(f"[H] {self.address_string()} {fmt % args}", flush=True)

    def _send(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self):
        if not AUTH_CODE:
            return True
        h = self.headers.get("Authorization", "")
        return h == f"Bearer {AUTH_CODE}"

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n <= 0:
                return {}
            raw = self.rfile.read(n)
            return json.loads(raw.decode("utf-8", "ignore") or "{}")
        except Exception:
            return {}

    def do_POST(self):
        if not self._auth_ok():
            self._send({"error": "unauthorized"}, status=401)
            return
        path = self.path.split("?")[0].rstrip("/")
        data = self._read_json()
        if path == "/api/admin/h/take-reusable-phone":
            pid = str(data.get("projectId") or "").strip()
            country = str(data.get("country") or "").strip()
            if not pid or not country:
                self._send({"error": "projectId/country 不能为空"}, status=400)
                return
            with _lock:
                snapshot = {k: dict(v) for k, v in POOLS.items()}
            print(f"[H] take-reusable-phone projectId={pid} country={country} pools={snapshot}", flush=True)
            self._send(take_reusable_phone(pid, country))
        elif path == "/api/admin/h/fetch-code":
            aid = str(data.get("id") or "").strip()
            if not aid:
                self._send({"error": "id 不能为空"}, status=400)
                return
            self._send(fetch_code(aid))
        elif path == "/api/admin/h/release":
            if "ids" in data:
                ids = [str(x).strip() for x in (data.get("ids") or []) if str(x).strip()]
            else:
                ids = [str(data.get("id") or "").strip()]
            if not ids:
                self._send({"error": "id/ids 不能为空"}, status=400)
                return
            self._send(release_ids(ids))
        else:
            self._send({"error": f"unknown path: {path}"}, status=404)


def _seed_from_env():
    sid = os.environ.get("H_SEED_ID")
    sphone = os.environ.get("H_SEED_PHONE")
    slast = os.environ.get("H_SEED_LASTCODE", "")
    scount = int(os.environ.get("H_SEED_SERVED", "2") or 2)
    if sid and sphone:
        key = (SMS_SERVICE, "33")
        POOLS[key] = {"activation_id": sid, "phone": sphone, "served_count": scount}
        ACTIVATIONS[sid] = {
            "projectId": SMS_SERVICE,
            "country": "33",
            "phone": sphone,
            "last_code": slast or None,
            "created_at": time.time(),
        }
        print(f"[H] 已种入种子号 {sphone} (activation {sid}, last_code={slast}, served={scount})")


def main():
    _seed_from_env()
    print(f"[H] 启动 H 后台 reuse 模式 监听 {LISTEN_HOST}:{LISTEN_PORT}")
    print(f"[H] hero-sms base={SMS_API_BASE} service={SMS_SERVICE} country默认由请求决定")
    print(f"[H] 单号最大复用数 MAX_REUSE={MAX_REUSE}  auth={'开' if AUTH_CODE else '关'}")
    httpd = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        print("[H] 已停止")


if __name__ == "__main__":
    main()
