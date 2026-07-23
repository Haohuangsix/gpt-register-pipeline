# -*- coding: utf-8 -*-
"""
iCloud 邮箱客户端（@icloud.com，IMAP 直连 imap.mail.me.com）。

支持两种模式：

[A] 别名无限模式（alias，推荐做批量注册）
    iCloud 没有批量建号的官方 API，但 iCloud+ 的「隐藏邮件地址 / Hide My Email」
    可以生成几乎无限的 @icloud.com 别名，全部转发到你那一个真实收件箱。
    - 注册时每次分配一个未用过的别名（如 acc1234@icloud.com）
    - 收 OTP 只连「一个」真实 IMAP 收件箱，按邮件 To: 头过滤出对应别名的那封抽码
    - 账号文件格式：
        {
          "primary": {"email": "真实iCloud@icloud.com", "app_password": "APP专用密码"},
          "aliases": ["acc1@icloud.com", "acc2@icloud.com"]
        }
      * primary 是收件箱凭据（App 专用密码，不是 Apple ID 密码）
      * aliases 是你预先在 icloud.com 的 Hide My Email 里建好、且转发到 primary 的别名

[B] 账号池模式（pool，向后兼容）
    多个独立 @icloud.com 主账号，每个单独登录取信。有限，几个号最多注册几个。
    账号文件格式：
        [{"email": "x@icloud.com", "app_password": "APP专用密码"}, ...]

模式自动判定：有 primary + aliases → alias；否则有 pool → pool。
也可用环境变量 ICLOUD_ALIAS_MODE=force-alias|force-pool|auto 强制。

状态（已用/可回收）记在 icloud_accounts.used.json，注册失败可回收复用。
"""
import email as email_lib
import imaplib
import json
import logging
import os
import re
import ssl
import threading
import time
from dataclasses import dataclass
from datetime import timezone
from email.header import decode_header
from pathlib import Path

from config import OTP_MAX_WAIT, OTP_POLL_INTERVAL, OTP_SETTLE_SECONDS
from core.otp_utils import looks_like_openai_email, extract_otp

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
ICLOUD_IMAP_HOST = "imap.mail.me.com"
ICLOUD_IMAP_PORT = 993


def _accounts_file_name() -> str:
    return os.environ.get("ICLOUD_ACCOUNTS_FILE") or "icloud_accounts.json"


def _state_file_name() -> str:
    return os.environ.get("ICLOUD_STATE_FILE") or "icloud_accounts.used.json"


def _alias_mode_env() -> str:
    return (os.environ.get("ICLOUD_ALIAS_MODE") or "auto").lower()


_lock = threading.Lock()
# 缓存：注册用邮箱（别名或主账号） -> ICloudAccount（含登录凭据）
_CONTEXT_CACHE: dict[str, "ICloudAccount"] = {}


@dataclass
class ICloudAccount:
    """一个用于注册的 iCloud 邮箱。

    - email：注册时填到 OpenAI 的地址（别名模式就是别名本身）
    - app_password：该邮箱自身的 App 密码（pool 模式）
    - login_email / login_password：IMAP 实际登录凭据（别名模式=主账号；pool 模式留空则用 email/app_password）
    - is_alias：是否别名模式（决定 OTP 是否按收件人过滤）
    """

    email: str
    app_password: str = ""
    login_email: str = ""
    login_password: str = ""
    is_alias: bool = False


class ICloudClientError(RuntimeError):
    """iCloud 邮箱相关异常。"""


# ============================================================
# 配置加载
# ============================================================

def _accounts_path() -> Path:
    p = Path(_accounts_file_name())
    return p if p.is_absolute() else _PROJECT_ROOT / p


def _state_path() -> Path:
    p = Path(_state_file_name())
    return p if p.is_absolute() else _PROJECT_ROOT / p


def _load_raw() -> dict | list:
    p = _accounts_path()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa
        logger.warning("[iCloud] 账号文件解析失败: %s", e)
        return []


def _load_config() -> dict:
    """返回 {'mode', 'primary', 'aliases', 'pool'}。"""
    raw = _load_raw()

    # 旧格式：列表 -> pool 模式
    if isinstance(raw, list):
        pool = [
            ICloudAccount(email=i["email"].strip().lower(), app_password=i["app_password"])
            for i in raw
            if isinstance(i, dict) and i.get("email") and i.get("app_password")
        ]
        return {"mode": "pool", "primary": None, "aliases": [], "pool": pool}

    # 新格式：对象
    primary = None
    pdata = raw.get("primary") or {}
    if pdata.get("email") and pdata.get("app_password"):
        primary = ICloudAccount(
            email=pdata["email"].strip().lower(),
            app_password=pdata["app_password"],
        )
    aliases = [
        str(a).strip().lower()
        for a in (raw.get("aliases") or [])
        if a and "@" in str(a)
    ]
    pool = [
        ICloudAccount(email=i["email"].strip().lower(), app_password=i["app_password"])
        for i in (raw.get("pool") or [])
        if isinstance(i, dict) and i.get("email") and i.get("app_password")
    ]

    mode_env = _alias_mode_env()
    if mode_env == "force-pool":
        mode = "pool"
    elif mode_env == "force-alias":
        mode = "alias"
    else:  # auto
        if primary and aliases:
            mode = "alias"
        elif pool:
            mode = "pool"
        elif primary and not aliases:
            # 只有主账号、没别名：把主账号当成唯一可注册地址（pool 退化为单账号）
            mode = "pool"
            pool = [primary]
        else:
            mode = "pool"

    return {"mode": mode, "primary": primary, "aliases": aliases, "pool": pool}


def _load_used() -> set[str]:
    p = _state_path()
    if not p.exists():
        return set()
    try:
        return set(json.loads(p.read_text(encoding="utf-8")).get("used", []))
    except Exception:  # noqa
        return set()


def _save_used(used: set[str]) -> None:
    _state_path().write_text(
        json.dumps({"used": sorted(used)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ============================================================
# 公共接口：挑账号 / 取 OTP / 回收
# ============================================================

def pick_account() -> ICloudAccount:
    """挑一个未使用的 iCloud 邮箱（别名模式挑别名，pool 模式挑主账号）。"""
    cfg = _load_config()

    if cfg["mode"] == "alias":
        primary = cfg["primary"]
        if primary is None:
            raise ICloudClientError("iCloud 别名模式缺少 primary 收件箱凭据")
        if not cfg["aliases"]:
            raise ICloudClientError("iCloud 别名模式 aliases 列表为空，请先建好 Hide My Email 别名")
        for alias in cfg["aliases"]:
            with _lock:
                used = _load_used()
                if alias in used:
                    continue
                used.add(alias)
                _save_used(used)
            acc = ICloudAccount(
                email=alias,
                app_password="",
                login_email=primary.email,
                login_password=primary.app_password,
                is_alias=True,
            )
            _CONTEXT_CACHE[alias] = acc
            logger.info("[iCloud] 选中别名: %s（收件箱=%s）", alias, primary.email)
            return acc

    # pool 模式（含仅有主账号的退化情况）
    for acc in cfg["pool"]:
        with _lock:
            used = _load_used()
            if acc.email in used:
                continue
            used.add(acc.email)
            _save_used(used)
        _CONTEXT_CACHE[acc.email] = acc
        logger.info("[iCloud] 选中账号: %s", acc.email)
        return acc

    if cfg["mode"] == "alias":
        raise ICloudClientError(f"iCloud 别名已全部用完（共 {len(cfg['aliases'])} 个）")
    raise ICloudClientError(f"iCloud 账号池已全部用完（共 {len(cfg['pool'])} 个）")


def get_account_context(email: str) -> ICloudAccount | None:
    """根据邮箱查 ICloudAccount 上下文（含登录凭据）。优先缓存，fallback 查配置。"""
    email = (email or "").strip().lower()
    if not email:
        return None
    if email in _CONTEXT_CACHE:
        return _CONTEXT_CACHE[email]
    cfg = _load_config()
    if cfg["mode"] == "alias" and cfg["primary"] and email in cfg["aliases"]:
        acc = ICloudAccount(
            email=email,
            app_password="",
            login_email=cfg["primary"].email,
            login_password=cfg["primary"].app_password,
            is_alias=True,
        )
        _CONTEXT_CACHE[email] = acc
        return acc
    for acc in cfg["pool"]:
        if acc.email == email:
            _CONTEXT_CACHE[email] = acc
            return acc
    return None


def release_account(email: str, status: str = "available", note: str | None = None) -> None:
    """按注册结果更新状态：可重试回 available；已消耗/失败则留在 used 不再复用。"""
    email = (email or "").strip().lower()
    with _lock:
        used = _load_used()
        if status == "available" and email in used:
            used.discard(email)
        else:
            used.add(email)
        _save_used(used)
    _CONTEXT_CACHE.pop(email, None)
    logger.info("[iCloud] 释放账号: %s status=%s note=%s", email, status, note or "")


def is_icloud_email(email: str) -> bool:
    return (email or "").strip().lower().endswith("@icloud.com")


# ============================================================
# IMAP 取信 + OTP 抽取
# ============================================================

def _decode_mime_header(val) -> str:
    if not val:
        return ""
    out = []
    try:
        for b, enc in decode_header(val):
            if isinstance(b, bytes):
                out.append(b.decode(enc or "utf-8", errors="replace"))
            else:
                out.append(str(b))
    except Exception:  # noqa
        return str(val)
    return "".join(out)


def _get_payload(part) -> str:
    try:
        raw = part.get_payload(decode=True)
        if raw is None:
            return ""
        charset = part.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")
    except Exception:  # noqa
        try:
            return part.get_payload(decode=True).decode("utf-8", errors="replace")
        except Exception:  # noqa
            return ""


def _extract_bodies(msg) -> tuple[str, str]:
    text, html = "", ""
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            if ct == "text/plain" and not text:
                text = _get_payload(part)
            elif ct == "text/html" and not html:
                html = _get_payload(part)
    else:
        if msg.get_content_type() == "text/html":
            html = _get_payload(msg)
        else:
            text = _get_payload(msg)
    return text, html


def _message_recipients(msg) -> list[str]:
    """收件人地址集合（To/Cc/Delivered-To/X-Original-To/X-Forwarded-To）。"""
    out: list[str] = []
    for h in ("To", "Cc", "Delivered-To", "X-Original-To", "X-Forwarded-To", "Envelope-To"):
        val = msg.get(h)
        if not val:
            continue
        for token in str(val).split(","):
            m = re.search(r"[\w.+-]+@[\w.-]+", token)
            if m:
                out.append(m.group(0).lower())
    return out


def _proxy_url() -> str | None:
    """IMAP 代理：优先 ICLOUD_IMAP_PROXY，否则复用项目 PROXY_POOL（Clash 等）。"""
    v = os.environ.get("ICLOUD_IMAP_PROXY")
    if v:
        return v
    try:
        from config import email as _email_cfg
        return getattr(_email_cfg, "PROXY_POOL", None) or None
    except Exception:  # noqa
        return None


def _wrap_socks(proxy: str):
    import socks as socks_module
    from urllib.parse import urlparse
    p = urlparse(proxy)
    scheme = (p.scheme or "socks5").lower()
    rdns = scheme.endswith("h")
    stype = socks_module.SOCKS4 if "4" in scheme else socks_module.SOCKS5
    s = socks_module.socksocket()
    s.set_proxy(stype, p.hostname, p.port, rdns=rdns)
    return s


def _imap_connect(account: ICloudAccount) -> imaplib.IMAP4_SSL:
    login_email = account.login_email or account.email
    login_password = account.login_password or account.app_password
    if not login_email or not login_password:
        raise ICloudClientError("iCloud 登录凭据缺失（主账号 App 专用密码未配置）")
    proxy = _proxy_url()
    if proxy:
        sock = _wrap_socks(proxy)
        sock.connect((ICLOUD_IMAP_HOST, ICLOUD_IMAP_PORT))
        ctx = ssl.create_default_context()
        ssock = ctx.wrap_socket(sock, server_hostname=ICLOUD_IMAP_HOST)
        conn = imaplib.IMAP4_SSL.from_socket(ssock)
        logger.info("[iCloud] 经代理 %s 连接 %s（登录=%s）", proxy, ICLOUD_IMAP_HOST, login_email)
    else:
        ctx = ssl.create_default_context()
        conn = imaplib.IMAP4_SSL(ICLOUD_IMAP_HOST, ICLOUD_IMAP_PORT, ssl_context=ctx)
        logger.info("[iCloud] 直连 %s（登录=%s）", ICLOUD_IMAP_HOST, login_email)
    conn.login(login_email, login_password)
    return conn


def _scan_once(account: ICloudAccount, after_ts: float, recipient: str | None = None) -> str | None:
    """扫描最近邮件，返回 after_ts 之后最新的一封 OpenAI 验证码（无则 None）。

    recipient 非空（别名模式）时，只接受收件人含该别名的邮件。
    """
    try:
        conn = _imap_connect(account)
    except Exception as e:  # noqa
        logger.warning("[iCloud] IMAP 登录失败 %s: %s", account.login_email or account.email, e)
        raise ICloudClientError(f"iCloud IMAP 登录失败（检查主账号邮箱/App 专用密码）: {e}")
    try:
        conn.select("INBOX")
        # 别名模式优先用 IMAP TO 检索，缩小范围；失败则回退扫描最近若干封
        ids: list[bytes] = []
        if recipient:
            try:
                status, data = conn.search(None, "TO", f'"{recipient}"')
                if status == "OK" and data and data[0]:
                    ids = data[0].split()
            except Exception as e:  # noqa
                logger.debug("[iCloud] TO 检索失败，回退全量扫描: %s", e)
        if not ids:
            status, data = conn.search(None, "ALL")
            if status != "OK" or not data or not data[0]:
                return None
            ids = data[0].split()
        ids = ids[-80:]  # 只看最近 80 封
        best, best_ts = None, -1
        for mid in ids:
            try:
                # iCloud IMAP 对 RFC822 只返回空壳 'n ()'，必须用 BODY.PEEK[] 才能取到邮件体
                status, msg_data = conn.fetch(mid, "BODY.PEEK[]")
            except Exception:  # noqa
                continue
            if status != "OK" or not msg_data:
                continue
            raw = None
            # msg_data 是列表，元素形如 (b'n (BODY[] {..}', <bytes>)；逐个检查 tuple
            for part in msg_data:
                if isinstance(part, tuple) and len(part) >= 2 and isinstance(part[1], (bytes, bytearray)):
                    raw = part[1]
                    break
            if raw is None:
                continue
            try:
                msg = email_lib.message_from_bytes(raw)
            except Exception:  # noqa
                continue
            try:
                dt = email_lib.utils.parsedate_to_datetime(msg.get("Date", "") or "")
                if dt is None:
                    continue
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                msg_ts = dt.timestamp()
            except Exception:  # noqa
                msg_ts = 0
            if after_ts and msg_ts < after_ts - 5:
                continue
            if recipient:
                recips = _message_recipients(msg)
                if recipient.lower() not in recips:
                    continue
            item = {
                "from": _decode_mime_header(msg.get("From", "")),
                "subject": _decode_mime_header(msg.get("Subject", "")),
            }
            text, html = _extract_bodies(msg)
            item["text"] = text
            item["html"] = html
            if not looks_like_openai_email(item):
                continue
            otp = extract_otp(item)
            if otp and msg_ts > best_ts:
                best, best_ts = otp, msg_ts
        return best
    finally:
        try:
            conn.logout()
        except Exception:  # noqa
            pass


def fetch_latest_otp(
    email: str,
    after_ts: float,
    max_wait: int | None = None,
    poll_interval: int | None = None,
    settle_seconds: int | None = None,
    **kwargs,
) -> str:
    """轮询 iCloud 收件箱，返回 after_ts 之后最新的 OpenAI 6 位验证码。

    别名模式下 email 是别名，内部用主账号凭据登录并按收件人过滤。
    """
    account = get_account_context(email)
    if account is None:
        for acc in _load_config().get("pool", []):
            if acc.email == (email or "").strip().lower():
                account = acc
                break
    if account is None:
        raise ICloudClientError(f"iCloud 上下文找不到 {email}（请确认该地址由 icloud 来源创建）")

    recipient = email if account.is_alias else None
    max_wait = int(max_wait if max_wait is not None else OTP_MAX_WAIT)
    poll = int(poll_interval if poll_interval is not None else OTP_POLL_INTERVAL)
    settle = int(settle_seconds if settle_seconds is not None else OTP_SETTLE_SECONDS)
    end = time.time() + max_wait
    logger.info("[iCloud] 开始轮询 %s 的 OpenAI 验证码，最长 %ss（别名过滤=%s）",
                email, max_wait, bool(recipient))
    while time.time() < end:
        try:
            otp = _scan_once(account, after_ts, recipient=recipient)
        except ICloudClientError:
            raise
        except Exception as e:  # noqa
            logger.warning("[iCloud] 轮询异常（重试）: %s", e)
            otp = None
        if otp:
            if settle and settle > 0:
                time.sleep(settle)
                try:
                    newer = _scan_once(account, after_ts, recipient=recipient)
                except Exception:  # noqa
                    newer = None
                if newer:
                    otp = newer
            logger.info("[iCloud] 锁定 OTP=%s for %s", otp, email)
            return otp
        time.sleep(poll)
    raise ICloudClientError(f"iCloud 在 {max_wait}s 内未收到 OpenAI 验证码: {email}")
