# -*- coding: utf-8 -*-
"""诊断：打开 Codex authorize 地址，dump 页面上 input/button 的真实属性，定位邮箱输入框选择器。"""
import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config.env_loader import load_env
load_env(override=False)

from core.cloakbrowser_driver import build_cloak_driver
from core import codex_oauth as proto

state = proto._generate_state()
verifier, challenge = proto._generate_pkce()
auth_url = proto._build_authorize_url(state, challenge, prompt="login")
print("AUTH_URL:", auth_url[:160], flush=True)

driver, opened = build_cloak_driver(proxy=None)
try:
    driver.get(auth_url)
    # Cloudflare 可能先弹 "Just a moment..." 质询，轮询等待它放行
    for _i in range(12):
        time.sleep(5)
        cur = driver.current_url
        has_email = driver.execute_script(r"""
        return !!document.querySelector('input[type=email],input[name=email],input[name=username],input[autocomplete=email]');
        """)
        _title = driver.execute_script("return document.title")
        print(f"[poll {_i}] url_has_cf={ 'cf_chl' in cur } has_email_input={has_email} title={_title!r}", flush=True)
        if has_email:
            print("CF_CLEARED -> email input appeared", flush=True)
            break
    print("CURRENT_URL:", driver.current_url, flush=True)
    body = driver.execute_script(r"""
    return {
      url: location.href,
      title: document.title,
      bodyText: (document.body ? document.body.innerText : '').slice(0, 500),
      bodyHtmlLen: document.body ? document.body.innerHTML.length : -1,
      htmlHead: (document.head ? document.head.innerHTML : '').slice(0, 600),
      iframes: document.querySelectorAll('iframe').length
    };
    """)
    print("BODY:", json.dumps(body, ensure_ascii=False)[:2000], flush=True)
    data = driver.execute_script(r"""
    const visible = el => !!el && !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
      && getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none' && !el.disabled;
    const dump = el => ({
      tag: el.tagName, type: el.getAttribute('type')||'', name: el.getAttribute('name')||'',
      id: el.id||'', ac: el.getAttribute('autocomplete')||'', role: el.getAttribute('role')||'',
      aria: el.getAttribute('aria-label')||'', ph: el.getAttribute('placeholder')||'',
      cls: (el.className||'').toString().slice(0,80), val: (el.value||'').slice(0,40),
      text: (el.innerText||'').replace(/\\s+/g,' ').slice(0,40)
    });
    const inputs = [...document.querySelectorAll('input')].filter(visible).map(dump);
    const btns = [...document.querySelectorAll('button,a,[role=button],input[type=button],input[type=submit]')].filter(visible).map(dump);
    return {title: document.title, inputs, btns};
    """)
    print("PAGE_DATA:", json.dumps(data, ensure_ascii=False)[:3000], flush=True)
finally:
    try:
        driver.quit()
    except Exception:
        pass
