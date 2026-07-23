# -*- coding: utf-8 -*-
"""
注册流程（基础 ChatGPT 账号）的 Selenium 版手机验证恢复。

背景：turb-gpt-free-register 原生的 SMS 接码（core/sms_provider.py）只服务于
Codex OAuth 授权（core/browser_use_codex_oauth.py，Playwright 版）。基础账号
注册时若被 OpenAI 标记需手机验证（/api/auth/session 返回 WARNING_BANNER、拿不到
accessToken），注册流程会卡死。本模块把同一套接码能力改写成 Selenium 版，
挂到注册流程里：

    _fetch_chatgpt_session 取不到 accessToken
        -> 尝试手机验证恢复（取号 -> 填号 -> 等短信 -> 填码）
        -> 重试取 session

重要：只有在页面确实出现手机号输入页时才取号（acquire_number），
避免在没有手机验证页时空烧接码平台费用。
"""
import logging
import os
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

from config import codex as _cfg
from core import sms_provider

logger = logging.getLogger(__name__)

PHONE_INPUT_SELECTORS = [
    "input[type='tel']",
    "input[name*='phone' i]",
    "input[autocomplete='tel']",
    "input[aria-label*='phone' i]",
    "input[placeholder*='phone' i]",
    "input[placeholder*='手机号']",
    "input[aria-label*='電話']",
    "input[placeholder*='電話']",
]

CODE_INPUT_SELECTORS = [
    "input[inputmode='numeric']",
    "input[autocomplete='one-time-code']",
    "input[maxlength='1']",
    "input[name*='code' i]",
    "input[aria-label*='code' i]",
    "input[placeholder*='code' i]",
    "input[placeholder*='验证码']",
    "input[aria-label*='验证码']",
]

ADD_PHONE_URL = "https://auth.openai.com/add-phone"

# 进入手机验证时若当前页面已停在带 OAuth state 的 add-phone URL，则记下它，
# 后续恢复导航时优先用它（裸 ADD_PHONE_URL 无 state 会导致 invalid_auth_step）。
_PHONE_VERIFY_ADD_PHONE_URL = None

# hero-sms / SMS-Activate 国家数字码 -> 国际区号（把取到的本国号码补全为 E.164）。
# 文本协议 getNumber 返回的号码不含国家码，必须在这里补回去，否则 OpenAI
# 会把它当默认国家（美国 +1）处理而拒绝/不发作验证码。
COUNTRY_DIAL = {
    "1": "1",        # USA / Canada
    "33": "57",      # Colombia
    "44": "44",      # United Kingdom
    "81": "81",      # Japan
    "86": "86",      # China
    "187": "1",      # United States (hero-sms 另一码)
    "7": "7",        # Russia
    "91": "91",      # India
    "52": "52",      # Mexico
    "55": "55",      # Brazil
}


# ============================================================
# 开关判定
# ============================================================

def _is_phone_verify_enabled() -> bool:
    enabled = bool(getattr(_cfg, "ENABLE_REG_PHONE_VERIFY", False))
    if not enabled:
        return False
    provider = str(getattr(_cfg, "SMS_PROVIDER", "grizzly") or "grizzly").strip().lower()
    if provider in ("grizzly", "hero"):
        # grizzly / hero 均为云端 API key 模式（hero 兼容 SMS-Activate 文本协议）
        return bool(str(getattr(_cfg, "SMS_API_KEY", "") or "").strip())
    if provider == "l":
        return bool(str(getattr(_cfg, "L_ADMIN_AUTH_CODE", "") or "").strip())
    if provider == "h":
        return bool(str(getattr(_cfg, "H_ADMIN_AUTH_CODE", "") or "").strip())
    return False


# ============================================================
# 工具
# ============================================================

def _digits(value: str) -> str:
    return "".join(ch for ch in (str(value or "")) if ch.isdigit())


def _to_e164(phone: str) -> str:
    d = _digits(phone)
    if not d:
        return ""
    if str(phone or "").strip().startswith("+"):
        return "+" + d
    return "+" + d


def _to_e164_with_country(phone: str, country: str = "") -> str:
    """把本国号码补全成 E.164：若不含国际区号则补上。"""
    d = _digits(phone)
    if not d:
        return ""
    dial = COUNTRY_DIAL.get(str(country or "").strip())
    if dial and not d.startswith(dial):
        d = dial + d
    return "+" + d


def _body_text(driver) -> str:
    """抓取页面可见正文。CloakSeleniumDriver（Playwright 适配层）没有 .text 属性，
    必须用 execute_script / page.evaluate 取 document.body.innerText。"""
    try:
        return driver.execute_script(
            "return (document.body && (document.body.innerText || document.body.textContent)) || ''"
        ) or ""
    except Exception:
        try:
            el = driver.find_element(By.TAG_NAME, "body")
            return el.get_attribute("innerText") or el.get_attribute("textContent") or ""
        except Exception:
            return ""


def _first_phone_input(driver):
    for sel in PHONE_INPUT_SELECTORS:
        try:
            els = driver.find_elements(By.CSS_SELECTOR, sel)
            for el in els:
                if el.is_displayed():
                    return el
        except Exception:
            continue
    return None


def _first_code_input(driver):
    for sel in CODE_INPUT_SELECTORS:
        try:
            els = driver.find_elements(By.CSS_SELECTOR, sel)
            for el in els:
                if el.is_displayed():
                    return el
        except Exception:
            continue
    return None


def _all_code_inputs(driver):
    """返回 DOM 中存在的所有验证码输入框（不要求可见）。OpenAI 多格 OTP 的
    input 在渲染瞬间 is_displayed() 可能仍为 False，宽松匹配更稳。"""
    found = []
    for sel in CODE_INPUT_SELECTORS:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, sel):
                if el not in found:
                    found.append(el)
        except Exception:
            continue
    return found


def _dump_diag(driver, tag: str) -> None:
    """timeout 时把整页源码与截图存盘，方便事后查看 OpenAI 实际显示了什么。

    兼容两种 driver：
      - CloakSeleniumDriver（Playwright 适配层）：用 driver.page.content() / page.screenshot()
      - 原生 Selenium WebDriver：用 driver.page_source / driver.save_screenshot()
    """
    try:
        ts = time.strftime("%H%M%S")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        base = os.path.join(root, f"phone_diag_{tag}_{ts}")
        # 1) 页面 HTML
        src = ""
        try:
            page = getattr(driver, "page", None)
            if page is not None and hasattr(page, "content"):
                src = page.content() or ""
            elif hasattr(driver, "page_source"):
                src = driver.page_source or ""
        except Exception as e:  # noqa
            logger.warning("[手机验证][诊断] 取页面源码失败：%s", e)
        if src:
            try:
                with open(base + ".html", "w", encoding="utf-8") as f:
                    f.write(src)
            except Exception:
                pass
        # 2) 截图
        try:
            page = getattr(driver, "page", None)
            if page is not None and hasattr(page, "screenshot"):
                page.screenshot(path=base + ".png")
            elif hasattr(driver, "save_screenshot"):
                driver.save_screenshot(base + ".png")
        except Exception as e:  # noqa
            logger.warning("[手机验证][诊断] 截图失败：%s", e)
        # 3) 正文文本（最能说明 OpenAI 显示了什么）
        try:
            txt = _body_text(driver)
            logger.warning(
                "[手机验证][诊断] tag=%s url=%s text=%s",
                tag, driver.current_url, (txt or "")[:800],
            )
        except Exception:
            pass
    except Exception:
        pass


def _wait_phone_form_ready(driver, timeout: int = 8) -> bool:
    try:
        WebDriverWait(driver, timeout).until(lambda d: _first_phone_input(d) is not None)
        return True
    except Exception:
        return False


def _read_phone_input_value(driver) -> str:
    el = _first_phone_input(driver)
    if el is None:
        return ""
    try:
        return driver.execute_script("return arguments[0].value || '';", el)
    except Exception:
        try:
            return el.get_attribute("value") or ""
        except Exception:
            return ""


def _force_set_value(driver, element, value: str) -> None:
    driver.execute_script(
        """
        (function(el, val){
            try {
                var proto = Object.getPrototypeOf(el);
                var desc = Object.getOwnPropertyDescriptor(proto, 'value')
                         || Object.getOwnPropertyDescriptor(el, 'value');
                if (desc && desc.set) { desc.set.call(el, val); }
                else { el.value = val; }
            } catch (e) { el.value = val; }
            el.dispatchEvent(new Event('input', {bubbles:true}));
            el.dispatchEvent(new Event('change', {bubbles:true}));
        })(arguments[0], arguments[1]);
        """,
        element,
        value,
    )


def _clear_phone_inputs(driver) -> None:
    for sel in PHONE_INPUT_SELECTORS:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, sel):
                try:
                    el.clear()
                except Exception:
                    pass
                try:
                    _force_set_value(driver, el, "")
                except Exception:
                    pass
        except Exception:
            continue


def _fill_phone(driver, phone: str) -> str:
    country = str(getattr(_cfg, "SMS_COUNTRY", "") or "").strip()
    phone_e164 = _to_e164_with_country(phone, country)
    if not phone_e164:
        raise RuntimeError(f"手机号为空/格式无效：{phone!r}")
    logger.info("[手机验证] 准备填写手机号 E.164：%s", phone_e164)
    if not _wait_phone_form_ready(driver, timeout=8):
        raise RuntimeError("找不到手机号输入框")
    el = _first_phone_input(driver)
    try:
        el.clear()
        el.send_keys(phone_e164)
    except Exception:
        pass
    actual = _read_phone_input_value(driver)
    if _digits(actual) != _digits(phone_e164):
        _force_set_value(driver, el, phone_e164)
        actual = _read_phone_input_value(driver)
    if _digits(actual) != _digits(phone_e164):
        raise RuntimeError(f"手机号未正确写入页面：expected={phone_e164}, actual={actual!r}")
    logger.info("[手机验证] 页面手机号输入值：%r", actual)
    _select_sms_channel(driver)
    if not _click_phone_continue(driver):
        try:
            el.send_keys(Keys.ENTER)
        except Exception:
            pass
    return phone_e164


def _select_sms_channel(driver) -> None:
    """如果 OpenAI 让选验证方式（短信/WhatsApp/电话），优先点短信。"""
    xpath = (
        "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'text')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'sms')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '短信')]"
    )
    try:
        btn = driver.find_element(By.XPATH, xpath)
        if btn.is_displayed():
            btn.click()
            logger.info("[手机验证] 已选择短信验证方式")
    except Exception:
        pass


def _click_phone_continue(driver) -> bool:
    try:
        btn = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
        if btn.is_enabled() and btn.is_displayed():
            btn.click()
            return True
    except Exception:
        pass
    xpath = (
        "//button["
        " contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'continue')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'verify')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'send')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '继续')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '验证')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '发送')"
        " or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '下一步')"
        "]"
    )
    try:
        btn = driver.find_element(By.XPATH, xpath)
        if btn.is_displayed():
            btn.click()
            return True
    except Exception:
        pass
    return False


def _has_visible_phone_code_input(driver) -> bool:
    return _first_code_input(driver) is not None


def _fill_code(driver, code: str) -> None:
    digits = _digits(code)
    if not digits:
        raise RuntimeError(f"验证码为空/无效：{code!r}")

    # 收集验证码输入框：优先可见的，若没有可见的则退而求其次用 DOM 中存在的
    all_boxes = _all_code_inputs(driver)
    boxes = [b for b in all_boxes if b.is_displayed()]
    if not boxes:
        boxes = all_boxes
    logger.info("[手机验证] 找到验证码输入框 %d 个（可见 %d）", len(all_boxes), len(boxes))

    if len(boxes) == 1:
        el = boxes[0]
        try:
            el.clear()
            el.send_keys(code)
        except Exception:
            pass
        actual = ""
        try:
            actual = driver.execute_script("return arguments[0].value || '';", el)
        except Exception:
            actual = el.get_attribute("value") or ""
        if _digits(actual) != digits:
            _force_set_value(driver, el, code)
        logger.info("[手机验证] 已填写手机验证码（单框）：%s", code)
    elif len(boxes) > 1:
        # 多格 OTP：每位数字填一个框，填完最后一格 OpenAI 会自动提交
        if len(digits) > len(boxes):
            digits = digits[: len(boxes)]
        for i, ch in enumerate(digits):
            el = boxes[i]
            try:
                el.clear()
                el.send_keys(ch)
            except Exception:
                pass
            try:
                driver.execute_script(
                    "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));", el
                )
            except Exception:
                pass
        logger.info("[手机验证] 已逐格填写验证码：%s（%d 格）", digits, len(boxes))
    else:
        raise RuntimeError("找不到手机验证码输入框")


def _wait_after_phone_send(driver, timeout: int = 45) -> str:
    end = time.time() + timeout
    while time.time() < end:
        # 宽松判定：DOM 中存在验证码框即认为已进入验证码页
        if _all_code_inputs(driver):
            return "code_page"
        body = _body_text(driver).lower()
        if any(k in body for k in (
            "incorrect", "invalid", "expired", "错误", "过期", "无效",
            "too many", "limit", "couldn", "unable", "not be sent",
            "can't send", "failed to send", "sorry", "发送失败", "无法发送",
        )):
            logger.warning("[手机验证] 提交后页面出现错误/无法发送提示：%s", body[:200])
            _dump_diag(driver, "err_send")
            return "error:" + body[:80]
        time.sleep(0.5)
    # timeout：dump 页面供诊断（提交后 OpenAI 实际显示了什么）
    _dump_diag(driver, "after_send")
    return "timeout"


def _wait_after_phone_otp(driver, timeout: int = 30) -> str:
    end = time.time() + timeout
    while time.time() < end:
        url = (driver.current_url or "").lower()
        if not any(x in url for x in ("add-phone", "phone", "otp", "verification")):
            return "accepted"
        body = _body_text(driver).lower()
        if any(k in body for k in ("incorrect", "invalid", "expired", "错误", "过期", "无效")):
            return "invalid"
        time.sleep(0.5)
    return "unknown"


def _ensure_add_phone_form(driver, reason: str = "") -> bool:
    """确保当前在手机号输入页；不在就直接打开 auth.openai.com/add-phone。

    优先使用进入手机验证时记录、带 OAuth state 的 add-phone URL，避免裸 URL
    导致 OpenAI 报 invalid_auth_step。
    """
    if _wait_phone_form_ready(driver, timeout=2):
        return True
    target = _PHONE_VERIFY_ADD_PHONE_URL if (
        _PHONE_VERIFY_ADD_PHONE_URL and "add-phone" in _PHONE_VERIFY_ADD_PHONE_URL
    ) else ADD_PHONE_URL
    logger.info("[手机验证] 准备定位手机号输入页 reason=%s url=%s target=%s", reason or "recovery", driver.current_url, target)
    for _ in range(2):
        try:
            driver.get(target)
            if _wait_phone_form_ready(driver, timeout=10):
                return True
            driver.refresh()
            if _wait_phone_form_ready(driver, timeout=8):
                return True
        except Exception as exc:
            logger.info("[手机验证] 打开 add-phone 失败：%s", str(exc)[:160])
    logger.warning("[手机验证] 无法定位手机号输入页（可能账号未进入手机验证流程）")
    return False


def _do_registration_phone_verification(driver) -> None:
    logger.info("[手机验证] 启动注册流程手机验证恢复")
    global _PHONE_VERIFY_ADD_PHONE_URL
    cur = str(getattr(driver, "current_url", "") or "")
    if "add-phone" in cur:
        _PHONE_VERIFY_ADD_PHONE_URL = cur
        logger.info("[手机验证] 记录当前 add-phone URL（含 state）：%s", cur)
    # 诊断：手机验证开始时整页 dump，看清 OpenAI 停在哪个页面、有无带 state 的正确入口
    _dump_diag(driver, "pv_start")
    # 关键保护：手机验证只能在「真正停在 add-phone 步骤」时安全进行。
    # 若当前仍是资料页（about-you）或含 ToS 拒绝，说明账号在资料页已被拒，
    # 此时若裸导航 add-phone 会丢失 OAuth state → invalid_auth_step，并白烧接码费用。
    if not _wait_phone_form_ready(driver, timeout=5):
        body = _body_text(driver).lower()
        if "we can't create your account" in body or "terms of use" in body:
            raise RuntimeError("资料页被 OpenAI 以 ToS 拒绝，账号未进入手机验证流程，不取号")
        if "about-you" in cur or "how old are you" in body:
            raise RuntimeError("仍停留在资料页（about-you），账号未进入手机验证流程，不取号")
        raise RuntimeError("当前页面不是 add-phone 步骤，无法安全进行手机验证，不取号")

    http = sms_provider._http()
    max_retries = int(getattr(_cfg, "SMS_MAX_RETRIES", 10) or 10)
    last_error = ""
    try:
        for attempt in range(1, max_retries + 1):
            activation_id = None
            try:
                if not _ensure_add_phone_form(driver, reason=f"attempt-{attempt}"):
                    raise RuntimeError("无法回到手机号输入页")
                logger.info("[手机验证] 需要手机验证，开始取号（%s/%s）", attempt, max_retries)
                activation_id, phone = sms_provider.acquire_number(http)
                logger.info("[手机验证] 已取号：%s activation=%s", phone, activation_id)
                phone_e164 = _fill_phone(driver, phone)
                send_state = _wait_after_phone_send(driver, timeout=45)
                logger.info("[手机验证] 手机号提交后状态：%s phone=%s", send_state, phone_e164)
                if send_state == "error" or send_state.startswith("error:"):
                    raise RuntimeError(f"提交手机号被拒：{send_state}")
                if send_state != "code_page":
                    raise RuntimeError(f"提交手机号后未进入验证码页：{send_state}")
                sms_provider.set_status(activation_id, 1, http=http)
                code = sms_provider.wait_for_sms_code(activation_id, http)
                logger.info("[手机验证] 手机 OTP 收到：%s", code)
                _fill_code(driver, code)
                _click_phone_continue(driver)
                outcome = _wait_after_phone_otp(driver, timeout=30)
                logger.info("[手机验证] 手机 OTP 提交后状态：%s", outcome)
                if outcome in ("accepted", "unknown"):
                    try:
                        sms_provider.complete(activation_id, http)
                    except Exception:
                        pass
                    return
                raise RuntimeError(f"手机验证码未通过：{outcome}")
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {str(exc)[:220]}"
                logger.warning("[手机验证] 失败（%s/%s）：%s", attempt, max_retries, last_error)
                if activation_id:
                    try:
                        sms_provider.cancel(activation_id, http)
                    except Exception:
                        pass
                if attempt >= max_retries:
                    break
                try:
                    _clear_phone_inputs(driver)
                    _ensure_add_phone_form(driver, reason=f"after-fail-{attempt}")
                except Exception:
                    pass
                time.sleep(min(1 + attempt, 4))
        raise RuntimeError(f"手机验证失败，已重试 {max_retries} 次：{last_error}")
    finally:
        try:
            http.close()
        except Exception:
            pass


def fetch_session_with_phone_recovery(driver, timeout: int = 120) -> dict:
    """包装 _fetch_chatgpt_session：拿不到 accessToken 时尝试手机验证恢复再重试。"""
    from core.roxy_registration import _fetch_chatgpt_session

    phone_verify = _is_phone_verify_enabled()
    try:
        # 手机验证场景下禁止强制跳 chatgpt.com：注册流停在 auth.openai.com 的
        # add-phone 步骤，跳转会丢掉 OAuth state，导致提交手机号报 invalid_auth_step。
        return _fetch_chatgpt_session(
            driver, timeout=timeout, allow_chatgpt_jump=not phone_verify
        )
    except RuntimeError as exc:
        if not phone_verify:
            raise
        logger.warning("[手机验证] 读取 accessToken 失败，尝试手机验证恢复：%s", str(exc)[:160])
        try:
            _do_registration_phone_verification(driver)
        except Exception as pv:
            logger.error("[手机验证] 自动手机验证失败：%s: %s", type(pv).__name__, str(pv)[:220])
            raise exc  # 抛原始错误，让上层按失败处理
        # 手机验证完成后重试读取 session
        try:
            return _fetch_chatgpt_session(driver, timeout=max(30, int(timeout // 2)))
        except RuntimeError:
            raise exc
