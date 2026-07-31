#!/usr/bin/env python3
# icloud_hme_generator.py
# ============================================================================
# 通过抓取的 iCloud 网页端「隐藏邮件地址 (Hide My Email)」会话 cookie，
# 自动生成 @icloud.com 别名，并写入 icloud_accounts.json 的 aliases 列表，
# 供 turb-gpt-free-register 批量注册 GPT free 账号使用。
#
# 为什么用 cookie 而不是账号密码：苹果 Hide My Email 没有官方 API，纯 Python
# 走 SRP 登录极不稳定；社区验证最稳的是——在浏览器里登录后抓取网页端
# hidemyemail 应用的会话 cookie，再直接调接口。本脚本就是这个思路。
#
# ---------------------------------------------------------------------------
# 使用步骤（每一步都在你自己的机器 / 本环境完成）：
#   1) 浏览器登录 https://www.icloud.com.cn  ->  iCloud+  ->  隐藏邮件地址
#   2) 按 F12 打开开发者工具 -> Network，
#      在隐藏邮件地址页面随便点一下（或刷新），找到任意发往
#      p217-maildomainws.icloud.com.cn 或 hidemyemail 的请求，
#      右键 -> Copy -> Copy as cURL，把整段内容粘贴进 icloud_hme_cookie.txt
#      （只复制请求头里的 “Cookie: xxx” 那一长串也行）
#   3) 运行： python icloud_hme_generator.py --count 5
#
# 注意速率限制：iCloud 大约每 30~40 分钟只能生成 5 个别名。
# 脚本在 generate 无响应时按 --pace（默认 2400s=40 分钟）冷却；单别名 reserve
# 多次失败按 --lock-wait（默认 1800s=30 分钟）冷却；成功别名之间按 --gap
# （默认 180s）间隔。所有长冷却都拆成带进度日志的小片段，避免被误判卡死。
# ============================================================================
import argparse
import json
import os
import re
import sys
import time
import uuid

try:
    import requests
except ImportError:
    sys.exit("缺少 requests，请先执行: python -m pip install requests PySocks")

PROXY = os.environ.get("PROXY_POOL", "")
REGION = {
    "china": {
        "maildomain_host": "p217-maildomainws.icloud.com.cn",
        "web_origin": "https://www.icloud.com.cn",
    },
    "global": {
        "maildomain_host": "p68-maildomainws.icloud.com",
        "web_origin": "https://www.icloud.com",
    },
}
CLIENT_BUILD = "2536Project32"
CLIENT_MASTERING = "2536B20"


def log(*a):
    print("[hme]", *a, flush=True)


def sleep_with_status(seconds, label=""):
    """带进度日志、可中断的冷却等待。

    把一次可能很长的 sleep 拆成 30s 小片，并周期性打印剩余时间，避免：
      - 长时间无任何输出，被外部监控 / 后台任务调度误判为「卡死」而杀掉进程；
      - 单次超长阻塞导致 Ctrl-C 要等很久才响应。

    Apple HME 的频控冷却本身就是几十分钟量级，透明化等待比「静默阻塞」更稳。
    """
    seconds = int(seconds)
    if seconds <= 0:
        return
    tag = ("（%s）" % label) if label else ""
    log("冷却开始%s：约 %d 分 %d 秒" % (tag, seconds // 60, seconds % 60))
    end = time.time() + seconds
    last_tip = time.time()
    while True:
        remaining = int(end - time.time())
        if remaining <= 0:
            break
        time.sleep(min(30, remaining))
        now = time.time()
        rem2 = int(end - now)
        if now - last_tip >= 60:
            last_tip = now
            log("  冷却中%s，剩余约 %d 分 %d 秒" % (tag, max(0, rem2) // 60, max(0, rem2) % 60))
    log("冷却结束%s" % tag)


def _req_headers(cookie, region_cfg, content_type="text/plain"):
    return {
        "Cookie": cookie,
        "Content-Type": content_type,
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
        "Origin": region_cfg["web_origin"],
        "Referer": region_cfg["web_origin"] + "/",
        "Accept": "*/*",
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }


def _dsid_from_webauth_user(value):
    # X-APPLE-WEBAUTH-USER 形如 "v=1:s=1:d=18108417658"，其中 d= 后为 dsid
    m = re.search(r"d=(\d+)", value or "")
    return m.group(1) if m else None


def load_cookie_and_dsid(path):
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
    cookie = None
    dsid = None

    # 形式一：浏览器导出的 JSON cookie 数组（EditThisCookie / Cookie-Editor 等）
    if raw.startswith("[") or raw.startswith("{"):
        try:
            data = json.loads(raw)
            items = data if isinstance(data, list) else data.get("cookies", [])
            pairs = []
            for c in items:
                name = c.get("name")
                val = c.get("value", "")
                if not name:
                    continue
                pairs.append("%s=%s" % (name, val))
                if name == "X-APPLE-WEBAUTH-USER":
                    dsid = _dsid_from_webauth_user(val) or dsid
            cookie = "; ".join(pairs)
        except Exception as e:
            raise SystemExit("解析 JSON cookie 失败: %s" % e)
    # 形式二：整段 cURL
    elif raw.lower().startswith("curl "):
        m = re.search(r"Cookie:\s*([^\r\n'\"]+)", raw)
        if m:
            cookie = m.group(1).strip().strip("'\"")
        mu = re.search(r"[?&]dsid=(\d+)", raw)
        if mu:
            dsid = mu.group(1)
        if not cookie:
            mc = re.search(r"--cookie\s+['\"]([^'\"]+)['\"]", raw)
            if mc:
                cookie = mc.group(1)
    # 形式三：纯 Cookie 头字符串
    else:
        cookie = raw

    if cookie and not dsid:
        mw = re.search(r"X-APPLE-WEBAUTH-USER=([^;]+)", cookie)
        if mw:
            dsid = _dsid_from_webauth_user(mw.group(1))

    if not cookie:
        raise SystemExit("无法从 %s 解析出 Cookie，请粘贴 JSON cookie 数组 / cURL / Cookie 头" % path)
    return cookie, dsid


def get_proxies():
    if not PROXY:
        return None
    return {"http": PROXY, "https": PROXY}


def fetch_dsid(cookie, region_cfg):
    url = "https://www.icloud.com/setup/ws/1/accountLogin"
    headers = _req_headers(cookie, region_cfg, content_type="application/json")
    headers["Accept"] = "application/json"
    try:
        r = requests.get(url, headers=headers, proxies=get_proxies(), timeout=30, verify=True)
        data = r.json()
        dsid = data.get("dsid") or (data.get("webservices") or {}).get("dsid")
        if dsid:
            return str(dsid)
        log("accountLogin 返回异常: %s" % r.text[:300])
    except Exception as e:
        log("accountLogin 解析 dsid 失败:", e)
    return None


def extract_email(resp):
    if not isinstance(resp, dict):
        return None
    for k in ("hme", "email", "address", "result"):
        v = resp.get(k)
        if isinstance(v, str) and "@icloud.com" in v:
            return v

    def scan(o):
        if isinstance(o, str):
            m = re.search(r"[\w.]+@icloud\.com", o)
            if m:
                return m.group(0)
        if isinstance(o, dict):
            for vv in o.values():
                r = scan(vv)
                if r:
                    return r
        if isinstance(o, list):
            for vv in o:
                r = scan(vv)
                if r:
                    return r
        return None

    return scan(resp)


def main():
    ap = argparse.ArgumentParser(description="iCloud Hide My Email 别名自动生成器")
    ap.add_argument("--count", type=int, default=5, help="要生成的别名数量")
    ap.add_argument("--region", default="china", choices=["china", "global"])
    ap.add_argument("--cookie-file", default="icloud_hme_cookie.txt")
    ap.add_argument("--config", default="icloud_accounts.json")
    ap.add_argument("--label-prefix", default="gptreg")
    ap.add_argument("--pace", type=int, default=2400, help="每生成5个后的冷却秒数(默认2400=40分钟)")
    ap.add_argument("--no-pace", action="store_true", help="关闭自动冷却(风险：可能触发限流)")
    ap.add_argument("--gap", type=int, default=180, help="每个别名之间的间隔秒数(默认180=3分钟，应对 reserve 限流)")
    ap.add_argument("--max-attempts", type=int, default=6, help="单别名 reserve 最大尝试次数(默认6)，全失败则长冷却后跳到下一个")
    ap.add_argument("--lock-wait", type=int, default=1800, help="疑似 HME 临时限流时的冷却秒数(默认1800=30分钟)")
    args = ap.parse_args()

    if not os.path.exists(args.cookie_file):
        log("缺少 cookie 文件: %s" % args.cookie_file)
        log("请先按脚本头部说明，从浏览器复制 Hide My Email 请求的 cURL 粘贴进去。")
        sys.exit(1)

    region_cfg = REGION[args.region]
    cookie, dsid = load_cookie_and_dsid(args.cookie_file)
    if not dsid:
        dsid = fetch_dsid(cookie, region_cfg)
    if not dsid:
        log("无法获取 dsid。请确认 cookie 有效，或在 cURL 中提取 dsid= 参数。")
        sys.exit(1)
    log("已获取 dsid:", dsid)

    params = {
        "clientBuildNumber": CLIENT_BUILD,
        "clientMasteringNumber": CLIENT_MASTERING,
        "clientId": str(uuid.uuid4()),
        "dsid": dsid,
    }
    base_v1 = "https://%s/v1/hme" % region_cfg["maildomain_host"]

    session = requests.Session()
    if get_proxies():
        session.proxies.update(get_proxies())

    cfg = {}
    if os.path.exists(args.config):
        with open(args.config, encoding="utf-8") as f:
            cfg = json.load(f)
    aliases = cfg.get("aliases", []) or []
    existing = set(aliases)

    total = args.count
    done = 0
    for i in range(total):
        reserved_ok = False
        email = None
        for attempt in range(args.max_attempts):
            try:
                g = session.post(
                    base_v1 + "/generate",
                    params=params,
                    json={"langCode": "en-us"},
                    headers=_req_headers(cookie, region_cfg),
                    timeout=30,
                )
                resp = g.json()
                email = extract_email(resp)
                if not email:
                    log("第 %d 次 generate 未返回邮箱，响应: %s" % (i + 1, str(resp)[:400]))
                    sleep_with_status(args.pace, "generate 无响应")
                    continue
                # reserve 可能因限流返回 -41003/-41015，按 retryAfter 重试几次
                for r in range(4):
                    res = session.post(
                        base_v1 + "/reserve",
                        params=params,
                        json={"hme": email, "label": "%s-%d" % (args.label_prefix, i + 1),
                              "note": "auto by turb-gpt-free-register"},
                        headers=_req_headers(cookie, region_cfg),
                        timeout=30,
                    ).json()
                    if res.get("success"):
                        reserved_ok = True
                        break
                    err = res.get("error") or {}
                    wait = err.get("retryAfter", 3)
                    log("reserve 未成功(%s)，%ss 后重试..." % (err.get("errorCode") or res, wait))
                    sleep_with_status(max(30, int(wait) + 1), "reserve 重试")
                if reserved_ok:
                    break
                # 单别名多次 reserve 失败：疑似 HME 临时限流，长冷却后重试
                log("别名 %s reserve 失败，疑似 HME 临时限流，冷却 %d 秒（%d/%d）" % (
                    email, args.lock_wait, attempt + 1, args.max_attempts))
                sleep_with_status(args.lock_wait, "HME 限流")
            except Exception as e:
                log("第 %d 次出错: %s" % (i + 1, e))
                time.sleep(args.lock_wait)
        if not reserved_ok:
            log("放弃该别名(reserve 多次失败，未写入): %s" % email)
            continue

        log("生成并保留: %s -> success" % email)
        if email not in existing:
            aliases.append(email)
            existing.add(email)
            cfg["aliases"] = aliases
            with open(args.config, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            done += 1
        # 每个成功别名之间留间隔，避免触发 reserve 限流
        sleep_with_status(args.gap, "别名间隔")

    log("完成：本次新增 %d 个别名，当前 aliases 共 %d 个。" % (done, len(aliases)))
    if done == 0:
        log("未生成任何别名。常见原因：cookie 失效 / HME 临时限流锁定 / dsid 错误。"
            "HME 限流通常 30~60 分钟解除，请冷却后重试，或重新抓 cookie。")


if __name__ == "__main__":
    main()
