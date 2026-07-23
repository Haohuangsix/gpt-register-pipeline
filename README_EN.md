# GPT Register Pipeline

> 🌐 Language / 语言: [中文](README.md) · **[English](README_EN.md)**

An automation tool for registering ChatGPT / OpenAI accounts and obtaining Codex OAuth authorization. The project currently supports three registration drivers:

- **protocol**: the original pure-protocol registration, based on `curl_cffi` + Sentinel/PoW.
- **roxy**: RoxyBrowser fingerprint browser + Selenium automated registration, compatible with the new page flows such as `create-account/password`, the `about-you` age/birthday form, and localized region pages.
- **cloak**: CloakBrowser + Playwright adaptation layer for automated registration, supporting free binary, headless mode, humanize, fixed fingerprint seed, and proxy geoip.
- **browser_use**: Browser Use Cloud stealth Chromium + Playwright (optional residential proxy, no local Roxy install required).
- **skyvern**: Skyvern Browser Sessions cloud browser + Playwright CDP.

The project provides both a **CLI** and a **local WebUI**. The WebUI is recommended for daily use.

---

## Feature Overview

### Registration

- Batch-register ChatGPT accounts.
- Supports switching registration drivers:
  - `REGISTRATION_DRIVER = "protocol"`
  - `REGISTRATION_DRIVER = "roxy"`
  - `REGISTRATION_DRIVER = "cloak"`
  - `REGISTRATION_DRIVER = "browser_use"`
  - `REGISTRATION_DRIVER = "skyvern"`
- Supports RoxyBrowser one-profile-per-account: automatically create, open, close, and delete Roxy Profiles.
- Supports Roxy headless launch: `ROXY_OPEN_HEADLESS=True`.
- Supports CloakBrowser: free binary, headless mode, humanize, fixed fingerprint seed, automatic language/timezone/WebRTC matching by exit IP.
- Roxy / Cloak browser registration is compatible with:
  - Going straight to the email verification page after entering the email;
  - First entering `create-account/password` after entering the email, auto-setting the password and continuing;
  - Entering the age number directly on the `about-you/profile` page;
  - Entering year/month/day birthday on the `about-you/profile` page;
  - React Aria birthday select / spinbutton year/month/day controls;
  - The issue of mistakenly clicking third-party login caused by different button order under different exit IPs / page languages.

### Email Sources

Supports multiple email sources:

- Outlook email pool: `email----password----clientId----refreshToken`
- Cloudflare domain email + QQ email IMAP receiving (`cloudflare_domain`)
- Cloudflare Worker temporary email: auto-create + JWT code retrieval (`cloudflare`, compatible with cloudflare_temp_email)
- Generic API email: `email----code URL`
- GPTMail temporary email API: randomly generates an email at runtime and automatically receives the verification code
- `EMAIL_SOURCE` supports combining multiple sources, e.g.:

```python
EMAIL_SOURCE = "outlook,generic_api"
```

- MailNest: Outlook temporary email

### Codex OAuth

- Automatically runs Codex OAuth after successful registration.
- Codex authorization driver options:
  - `CODEX_OAUTH_DRIVER = "protocol"`
  - `CODEX_OAUTH_DRIVER = "roxy"`
  - `CODEX_OAUTH_DRIVER = "cloak"`
  - `CODEX_OAUTH_DRIVER = "browser_use"`
  - `CODEX_OAUTH_DRIVER = "same_as_registration"`
- Supports CPA management interface to generate authorization URL and submit OAuth callback.
- Supports SMS platforms:
  - GrizzlySMS
  - Local L number service, see `L_API.md`
- Phone verification supports auto number acquisition, number entry, code receiving, submission, and failure-retry with number change.
- Codex credentials are saved to `codex_accounts/`.

### WebUI

- Batch-start registration tasks.
- View task logs in real time.
- Dynamically adjust the number of registration threads; newly submitted tasks immediately use the latest value.
- Batch Codex re-run; the re-run thread count takes effect immediately on each submission.
- Manage accounts, email pools, and Codex credentials; the account page supports copying all / selected row, and the email pool list shows import time, used time, and status.
- The config page supports hot-reload; no restart needed after saving.
- Roxy team/project can be fetched and saved on the config page.

---

## Environment Requirements

- Python 3.10+
- Node.js 18+
- Available proxy, system proxy/VPN, or RoxyBrowser proxy environment
- If using Roxy registration: the local RoxyBrowser API must be reachable
- If using Cloak registration: Cloak Chromium binary is downloaded automatically on first run; `CLOAK_GEOIP=True` requires the `cloakbrowser[geoip]` dependency
- If Codex auto-authorization is enabled: SMS platform configuration is required

Install dependencies:

```bash
pip install -r requirements.txt
node --version
```

### Key Configuration (.env)

Important API Keys should be placed in the project root `.env`, not in `config/*.py`.

```bash
cp .env.example .env
# edit .env, e.g.:
# BROWSER_USE_API_KEY=...
# ROXY_API_TOKEN=...
```

Keys currently read from `.env`:

- `WEBUI_AUTH_CODE` (WebUI login authorization code)
- `WEBUI_SESSION_SECRET` (optional, Session Cookie signing key)
- `BROWSER_USE_API_KEY`
- `SKYVERN_API_KEY`
- `ROXY_API_TOKEN`
- `QQ_IMAP_PASSWORD`
- `CLOUDFLARE_API_KEY` / `CLOUDFLARE_CUSTOM_AUTH` (when `EMAIL_SOURCE=cloudflare`)
- `CPA_MANAGEMENT_KEY`
- `SMS_API_KEY`
- `L_ADMIN_AUTH_CODE`
- `H_ADMIN_AUTH_CODE`

The WebUI config page writes these fields to `.env` when saving (not to config source).

---

## Quick Start

### WebUI Authorization Code

After WebUI starts, all pages except `/login` and all `/api/*` interfaces verify the authorization code. It is recommended to configure it in `.env`:

```dotenv
WEBUI_AUTH_CODE=your_auth_code
```

You can also pass it at startup:

```bash
python web.py --auth-code your_auth_code
```

Priority: `--auth-code` > `.env`/environment variable. If neither is set, a temporary authorization code for this run is generated and printed in the logs at startup. API calls can use the logged-in Cookie, or pass `X-Auth-Code: <auth_code>` / `Authorization: Bearer <auth_code>`.

`WEBUI_SESSION_SECRET` is optional; if not set, a stable Session signing key is derived from the fixed auth code, and existing logins auto-expire after the auth code is changed.

### 1. Configure Email Source

#### Outlook Email Pool

Copy the example file:

```bash
cp 用于注册的邮箱.txt.example 用于注册的邮箱.txt
```

Each line format:

```text
email----password----clientId----refreshToken
```

You can also import it on the WebUI "Email Pool" page.

#### Generic API Email

Each line format:

```text
email----code_url
```

Set in `config/email.py`:

```python
EMAIL_SOURCE = "generic_api"
```

Or use a combined source:

```python
EMAIL_SOURCE = "outlook,generic_api,mailnest"
```

#### GPTMail Temporary Email

On the WebUI "Config → Email / OTP" page, fill in the `GPTMail API Key`, then set the email source to:

```python
EMAIL_SOURCE = "gptmail"
```

You can also fill it in the project root `.env`:

```dotenv
GPTMAIL_API_KEY=your_GPTMail_API_Key
```

The service address is fixed at `https://mail.chatgpt.org.uk`. If the Key is not filled in, the task will prompt you to fill in the `GPTMail API Key` and will not use a public test Key.

#### Cloudflare Worker Temporary Email (`cloudflare`)

Compatible with `cloudflare_temp_email`-style Workers: automatically creates a domain email during registration and uses JWT to poll the inbox to extract the OpenAI six-digit verification code.
(Unlike the `cloudflare_domain` / QQ IMAP solution below, do not mix the identifiers.)

```dotenv
EMAIL_SOURCE=cloudflare
CLOUDFLARE_API_BASE=https://your-worker-api-domain
CLOUDFLARE_API_KEY=your_ADMIN_PASSWORD
CLOUDFLARE_AUTH_MODE=x-admin-auth
# commonly used when creating with admin:
# CLOUDFLARE_PATH_ACCOUNTS=/admin/new_address
CLOUDFLARE_DEFAULT_DOMAINS=your-receiving-domain.com
```

Anonymous mode can set `CLOUDFLARE_AUTH_MODE=none` and leave the Key empty; the create path defaults to `/api/new_address`. If blocked by Turnstile, switch to admin mode. More fields are in the WebUI "Config → Email / OTP" or `.env.example`.

#### Cloudflare Domain Email (`cloudflare_domain`)

Set in `config/email.py`:

```python
EMAIL_SOURCE = "cloudflare_domain"
EMAIL_DOMAIN = "your-domain"
QQ_EMAIL = "your-QQ-email"
QQ_IMAP_PASSWORD = "QQ-email-IMAP-auth-code"
```

Cloudflare Email Routing needs to forward domain mail to the QQ email. This mode does not call the Worker creation interface; it only generates addresses locally and fetches via QQ IMAP.

#### MailNest Outlook Temporary Email

You can configure the API Key and project code `MAIL_NEST_PROJECT_CODE` directly in the WebUI, or in the config file.

- `api-key` page: https://mailnest.top/account
- Project code page: https://mailnest.top/buy-email. Default is `chatgpt001`, can be used directly.

---

### 2. Configure Registration Driver

Edit `config/roxybrowser.py`, or modify directly on the WebUI "Config" page.

#### Register with RoxyBrowser

```python
REGISTRATION_DRIVER = "roxy"  # options: protocol / roxy / cloak
ROXY_API_BASE = "http://127.0.0.1:50100"
ROXY_API_TOKEN = "your-Roxy-API-Key"
ROXY_WORKSPACE_ID = "your-workspaceId"
ROXY_PROJECT_ID = "your-projectId"
ROXY_ONE_PROFILE_PER_ACCOUNT = True
ROXY_DELETE_PROFILE_AFTER_RUN = True
ROXY_CREATE_USE_PROXY_POOL = True
```

For headless:

```python
ROXY_OPEN_HEADLESS = True
```

#### Register with CloakBrowser

To switch to CloakBrowser, first install dependencies:

```bash
pip install -r requirements.txt
```

Then change the registration driver in `config/roxybrowser.py` or the WebUI config page to:

```python
REGISTRATION_DRIVER = "cloak"
```

Then set the Codex authorization driver in `config/codex.py` or the WebUI "CPA / Codex" group:

```python
CODEX_OAUTH_DRIVER = "same_as_registration"  # follow the registration driver
# or specify separately: "protocol" / "roxy" / "cloak" / "browser_use"
```

CloakBrowser-specific configuration is in `config/cloakbrowser.py`:

```python
CLOAK_HEADLESS = False          # True=headless; False=show window
CLOAK_HUMANIZE = True           # human-like mouse/keyboard/scroll behavior
CLOAK_GEOIP = True              # auto-match language/timezone/WebRTC by current exit IP
CLOAK_LOCALE = ""               # leave empty for auto; or force e.g. ja-JP / en-US
CLOAK_TIMEZONE = ""             # leave empty for auto; or force e.g. Asia/Tokyo
CLOAK_LICENSE_KEY = ""          # leave empty for free binary; fill Pro key for latest version
CLOAK_FINGERPRINT_SEED = ""     # leave empty for random each time; fixed value = fixed fingerprint
CLOAK_USER_DATA_DIR = ""        # leave empty for temp profile; fill path to persist profile
```

Notes:

- `CLOAK_GEOIP=True` will automatically generate `locale / timezone / Accept-Language` based on the current exit IP and pass them to CloakBrowser and the Playwright context.
- If you use a proxy via the project proxy pool, fill it in `PROXY_POOL` in `config/proxy.py`; if you use a system proxy/VPN, it will also be located automatically by the actual exit IP.
- The free version does not limit the number of windows on the project side; each registration task in this project launches one CloakBrowser instance, i.e., one instance per fingerprint set.
- In WebUI, `Codex Authorization Driver` is located in the "CPA / Codex" group, corresponding to `CODEX_OAUTH_DRIVER` in `config/codex.py`.

#### Register with Protocol

```python
REGISTRATION_DRIVER = "protocol"
```

Protocol registration uses `curl_cffi`, Sentinel/PoW, proxy pool, etc.

#### Register with Browser Use Cloud

```python
REGISTRATION_DRIVER = "browser_use"
```

And fill in `config/browser_use.py` or the WebUI "Config → Browser Use":

```python
BROWSER_USE_API_KEY = "your Browser Use API Key"
BROWSER_USE_PROXY_COUNTRY_CODE = "jp"   # optional: us/sg/de...
BROWSER_USE_USE_PROXY = True
BROWSER_USE_FAST_MODE = True       # recommended: reduces extra Browser Use waits
BROWSER_USE_LOG_TIMING = True      # output stage timing logs for locating slow spots
BROWSER_USE_SESSION_TIMEOUT = 240  # Browser Use keepAlive/timeout, in minutes; keeps the remote browser alive longer when created
```

To also auto-run Codex OAuth with Browser Use after successful registration:

```python
ENABLE_CODEX_AUTO = True
CODEX_OAUTH_DRIVER = "browser_use"
# or CODEX_OAUTH_DRIVER = "same_as_registration", auto-follows when REGISTRATION_DRIVER="browser_use"
```

Dependencies:

```bash
uv pip install playwright --python .venv/bin/python
# or
pip install playwright
```

Notes:

- Browser Use uses a remote stealth Chromium, controlled via Playwright `connect_over_cdp`.
- `BROWSER_USE_SESSION_TIMEOUT=240` sets a longer keepAlive (the `timeout` parameter of the connect URL, in minutes) when Browser Use creates/connects the remote browser, to avoid the cloud session being reclaimed early while waiting for email OTP, SMS, or callback; the code clamps it to `1~240`.
- If you enter the email verification code page for the first time and the code is actually in the mailbox but the program didn't fetch it, it's usually Outlook fetch-link jitter: one round of Graph TLS/REST/IMAP failed, the short-poll slice was too short, or the `after_ts` filter boundary was too tight. The Browser Use driver has relaxed the Outlook single-round fetch slice, records the code filter time early, and will try to click resend and continue waiting after the email OTP wait times out; the resend entry uses DOM structure/position/attribute heuristics, not page text or OCR. You can increase `OTP_MAX_WAIT` to `180~240` in "Email / OTP" and prefer `OUTLOOK_FETCH_MODE = auto`.
- The Outlook fetch log shows the code source: `source=graph`, `source=outlook_rest`, `source=imap_new`, `source=imap_entra_outlook`, `source=remote_graph`, or `source=remote_imap`, to help judge which link succeeded.
- `BROWSER_USE_FAST_MODE=True` skips most human-paced waits; `BROWSER_USE_LOG_TIMING=True` prints the timing of connect, open page, email, OTP, phone, callback stages.
- Supports being a Codex OAuth authorization driver: `CODEX_OAUTH_DRIVER="browser_use"`, can complete the authorization page, email OTP, phone SMS verification, and callback capture.
- Suitable for those who don't want to install local Roxy but want session isolation + cloud proxy.
- Free quota/concurrency is subject to the Browser Use official pricing page.

---

### 3. Configure Proxy

Edit `config/proxy.py`:

```python
PROXY_POOL = [
    "http://user:pass@host:port",
]
```

When Roxy one-profile-per-account has `ROXY_CREATE_USE_PROXY_POOL=True`, it randomly picks a proxy from here and writes it into the Roxy Profile.

---

### 4. Configure Codex OAuth

If you don't need Codex, disable it:

```python
ENABLE_CODEX_AUTO = False
```

For auto-authorization:

```python
ENABLE_CODEX_AUTO = True
# config/codex.py
CODEX_OAUTH_DRIVER = "browser_use"  # options: protocol / roxy / cloak / browser_use / skyvern / same_as_registration
```

SMS configuration is in `config/codex.py`:

```python
SMS_PROVIDER = "l"        # options: grizzly / l / h
SMS_API_KEY = "your GrizzlySMS key"  # only needed for GrizzlySMS
SMS_SERVICE = "openai"
SMS_COUNTRY = "country code"
SMS_MAX_RETRIES = 10
SMS_CODE_WAIT = 120
SMS_POLL_INTERVAL = 5

# If SMS_PROVIDER="h", H fixed reuse:
#   SMS_SERVICE -> H projectId
#   SMS_COUNTRY -> H country
H_API_BASE = "http://localhost:8788"
H_ADMIN_AUTH_CODE = "your H backend auth code"
```

CPA authorization URL source:

```python
CODEX_AUTH_URL_SOURCE = "cpa"
CPA_MANAGEMENT_URL = "your CPA management URL"
CPA_MANAGEMENT_KEY = "your CPA management key"
```

---

## 🚀 Full Pipeline (Email → GPT Account → SMS Code → Deploy)

The project ships an end-to-end orchestrator `pipeline.py` that chains the four capabilities into one automated pipeline:

| Stage | What it does | Script |
|---|---|---|
| 1. email | Generate iCloud Hide My Email aliases (your own iCloud+ account) | `icloud_hme_generator.py` |
| 2. register | Register GPT accounts with aliases (email OTP, `EMAIL_SOURCE=icloud`) | `main.py` |
| 3. codex | Codex OAuth + SMS code for each registered account (**independent phone number, one-time verification**) | `test_one_codex.py` |
| 4. deploy | Upload Codex credentials to VPS / CPA | `import_codex_to_cpa.py` |

Run the full pipeline for 5 accounts (Colombia $0.055 numbers):

```bash
python pipeline.py --count 5 --sms-country 33
```

Run only the first two stages (generate aliases + register GPT, do SMS later):

```bash
python pipeline.py --count 5 --stages email,register
```

Run the first three stages, skip VPS deploy:

```bash
python pipeline.py --count 5 --skip-deploy
```

Prerequisites:
- `icloud_hme_cookie.txt`: paste your iCloud Hide My Email session cookie after logging in to icloud.com (see the header of `icloud_hme_generator.py`).
- `icloud_accounts.json`: contains `primary` (real iCloud email + app-specific password) and an `aliases` list (auto-appended by stage 1).
- `.env`: SMS platform key (`SMS_API_KEY`), proxy, VPS info (stage 4 needs `VPS_HOST/USER/PASS`).

Compliance boundary:
- Each account uses an **independent iCloud alias + an independent phone number** for one-time verification (one phone number per account); it does not bypass platform verification.
- `pipeline.py` defaults to `SMS_PROVIDER=hero` (GrizzlySMS one-time numbers) and does **not** enable the one-number-multiple-accounts reuse mode of `h_backend_server.py`.
- Use only to automate registration and authorization of accounts whose resources you own.

---

## Usage

## WebUI Recommended

Start:

```bash
python web.py --open-browser
```

Default address:

```text
http://127.0.0.1:5000
```

Specify a port:

```bash
python web.py --port 8000 --open-browser
```

Allow LAN access:

```bash
python web.py --host 0.0.0.0 --port 5000
```

WebUI page description:

| Page | Function |
|---|---|
| Register | Set registration count and thread count, start batch registration, view tasks and logs |
| Accounts | View accounts, copy tokens, re-run Codex, batch delete accounts |
| Codex Auth | View/download/delete `codex_accounts/` credentials |
| Email Pool | Import emails, filter by source, mark available/failed, delete emails |
| Config | Modify runtime config and hot-reload, including Roxy, Codex, email, proxy, human pace, etc. |

### Thread Count Notes

- The registration thread count is read each time you click "Start Registration".
- If the thread count differs from the last time, the newly submitted task uses the new thread pool.
- Tasks already queued/running in the old thread pool will continue to finish and will not be forcibly cancelled.
- Each Codex batch re-run creates an independent thread pool based on the re-run thread count submitted this time.

---

## CLI Usage

Register 1:

```bash
python main.py
```

Batch register 10, 3 threads:

```bash
python main.py -n 10 --workers 3 --continue-on-fail
```

Detailed logs:

```bash
python main.py -n 1 --verbose
```

Parameters:

| Parameter | Description | Default |
|---|---|---|
| `-n, --count` | Registration count | 1 |
| `--workers` | Concurrent thread count | 1 |
| `--delay` | Interval seconds after each registration | 0 |
| `--continue-on-fail` | Continue after a single failure | False |
| `--verbose` | DEBUG logs | False |

---

## Codex Re-run

The WebUI Accounts page can re-run Codex for a single account or in batch.

CLI single re-run:

```bash
python tools/test_codex_oauth.py --email <registered-email> --verbose
```

A re-run consumes:

- 1 email OTP
- 1 SMS number

Re-run logs are at:

```text
注册日志/codex-retry-email.log
```

---

## Registration Password Notes

If Roxy registration encounters the new flow:

```text
/create-account/password
```

it will auto-set the password.

Password source:

1. Prefer using `config/register.py`:

```python
REGISTER_PASSWORD = "your fixed password"
```

2. If empty, auto-generate a 14-character strong password with uppercase, lowercase, digits, and symbols.

Save location:

- Account `extra_json.registration_password`
- Batch archive `accounts/YYYYMMDD-.../注册成功账号.json` `extra.registration_password`

Note: The `password` field in the account table is still used for the Outlook email material password and will not be overwritten by the OpenAI registration password.

---

## Important Configuration Files

| File | Description |
|---|---|
| `config/roxybrowser.py` | Registration driver, Roxy API, Roxy environment lifecycle |
| `config/cloakbrowser.py` | CloakBrowser headless/humanize/geoip/language-timezone/fingerprint seed |
| `config/codex.py` | Codex OAuth, authorization driver, CPA management interface, SMS platform |
| `config/email.py` | Email source, OTP polling, QQ IMAP, domain email, Cloudflare Worker temporary email |
| `config/proxy.py` | Proxy pool |
| `config/register.py` | Default email, password, display name |
| `config/twofa.py` | 2FA switch |
| `config/humanize.py` | Random pause / human pace |
| `config/flow_trigger.py` | Trigger Flow after successful registration |
| `config/browser.py` | Protocol-mode browser fingerprint |
| `config/openai_protocol.py` | OpenAI OAuth/Sentinel parameters |

The WebUI config page calls hot-reload after saving; common items like Roxy, Codex, email, proxy, and human pace take effect immediately.

---

## Data and Artifacts

| Path | Content |
|---|---|
| `用于注册的邮箱.txt/json` | Outlook email pool and status |
| `用于注册的API邮箱.txt/json` | Generic API email pool and status |
| `注册成功的邮箱.txt/json` | Successfully registered accounts |
| `注册成功的token.txt` | ChatGPT access token |
| `accounts/` | Batch archive for each run |
| `codex_accounts/` | Codex OAuth credential JSON |
| `注册任务.json` | WebUI registration task table |
| `注册日志/` | Registration task logs, Codex re-run logs |
| `accounts_viewer.html` | Local account viewer page |

Batch directory example:

```text
accounts/20260709-10个-3线程/
├── 注册成功的邮箱.txt
├── 注册成功的token.txt
├── 注册成功整行.txt
└── 注册成功账号.json
```

---

## Current Main Flow

### Roxy Registration Flow

```text
Create/open Roxy Profile
  ↓
Open chatgpt.com/auth/login
  ↓
Locate the email input box by DOM technical attributes, avoiding mis-clicking Google/Apple/Microsoft
  ↓
Submit email form
  ↓
If entering create-account/password: set password and submit
  ↓
Wait for email verification code page
  ↓
Read email OTP and submit
  ↓
If entering about-you/profile: fill in name + age or birthday
  ↓
Enter ChatGPT, read /api/auth/session accessToken
  ↓
Optional 2FA
  ↓
Optional Codex OAuth
  ↓
Save account and batch archive
  ↓
Close/delete Roxy Profile
```

### Codex Roxy Authorization Flow

```text
Get Codex authorization URL (CPA or local PKCE)
  ↓
Roxy opens authorization page
  ↓
Email login + email OTP
  ↓
Phone verification: get number → fill number → send → wait for SMS → fill OTP
  ↓
Wait for consent/workspace/callback
  ↓
Submit callback to CPA or exchange token locally
  ↓
Save codex_accounts/codex-email*.json
```

---

## FAQ

### Config saved but not taking effect?

The WebUI config page hot-reloads after saving. The Codex re-run thread also hot-reloads the config once before starting.

If you edit `config/*.py` directly, the CLI process needs a restart; it is recommended to modify via the WebUI config page.

### Roxy headless still pops up a window after saving?

Check:

```python
ROXY_OPEN_HEADLESS = True
```

And confirm the Roxy version supports the `headless` parameter of `/browser/open`. The log prints the actual `headless` passed.

### Exit IP not Japan but clicking Google login?

The current Roxy registration email entry has been changed to locate only by DOM technical attributes and exclude third-party login buttons. It no longer matches "Continue" by button text.

### Codex shows `Check your phone` misjudged as failure?

Already compatible: `Check your phone / Enter the verification code...` is recognized as the phone verification code page and enters the wait-for-SMS-code flow.

### Phone OTP submitted but log showed failure earlier, then succeeded?

Fixed: after submitting the phone OTP, it waits for the page to leave the phone flow or callback, no longer misjudging failure by old page text after 3 seconds.

### Codex failed but registration succeeded?

The account is saved and the Codex status is marked failed. You can click re-run on the WebUI Accounts page, or use:

```bash
python tools/test_codex_oauth.py --email <email> --verbose
```

### How to configure Cloudflare Worker email?

Set `EMAIL_SOURCE` to `cloudflare` and configure `CLOUDFLARE_API_BASE` etc. (see "Cloudflare Worker Temporary Email" above).
Note that it is not the same source as `cloudflare_domain` (QQ IMAP forwarding).

### Can I register without an SMS platform?

Yes. Disable:

```python
ENABLE_CODEX_AUTO = False
```

The main registration flow does not depend on SMS; only Codex auto-authorization needs it.

---

## Project Structure

```text
.
├── main.py                         # CLI entry
├── web.py                          # WebUI entry
├── config/                         # Configuration
│   ├── roxybrowser.py              # RoxyBrowser registration/Codex driver
│   ├── cloakbrowser.py             # CloakBrowser registration driver config
│   ├── browser_use.py              # Browser Use Cloud config
│   ├── codex.py                    # Codex OAuth / authorization driver / CPA / SMS
│   ├── email.py                    # Email source/OTP
│   ├── proxy.py                    # Proxy pool
│   ├── register.py                 # Default registration info
│   └── ...
├── core/
│   ├── roxy_registration.py        # Roxy / browser registration page flow
│   ├── cloakbrowser_registration.py # Cloak registration entry
│   ├── cloakbrowser_driver.py      # Cloak Playwright→Selenium style adapter
│   ├── browser_use_registration.py # Browser Use + Playwright registration flow
│   ├── browser_use_client.py       # Browser Use CDP client
│   ├── roxy_codex_oauth.py         # Roxy / Cloak browser Codex OAuth page flow
│   ├── roxybrowser_client.py       # Roxy API client
│   ├── registration_service.py     # WebUI registration thread pool
│   ├── codex_oauth.py              # Codex protocol/Roxy/Cloak scheduler
│   ├── email_provider.py           # Email source scheduler
│   ├── cf_temp_mail_client.py      # Cloudflare Worker temporary email
│   ├── sms_provider.py             # SMS platform
│   ├── account_export.py           # Save account/batch archive
│   └── db.py                       # File database
├── webui/
│   ├── app.py                      # Flask API
│   ├── config_editor.py            # Config read/write/hot-reload
│   └── templates/index.html        # Single-page console
├── sentinel/
│   ├── sdk.js
│   └── sentinel-runner.js
├── tools/
│   └── test_codex_oauth.py         # Codex single re-run
└── L_API.md                        # Local L SMS interface docs
```

---

## Usage Suggestions

- Use the WebUI for daily batch operations; do not run multiple CLI processes simultaneously.
- The number of registration threads should not exceed the number of available proxies.
- Roxy one-profile-per-account is recommended to be kept on to reduce environment contamination.
- To debug page issues, you can temporarily set:

```python
ROXY_KEEP_BROWSER_OPEN = True
ROXY_OPEN_HEADLESS = False
```

- Change back to auto-close/delete environment after debugging.

---

## 🙏 Acknowledgements

- [RoxyBrowser](https://roxybrowser.cn/invite/NvH4Jx) — provides 5 free windows
- [CloakBrowser](https://github.com/CloakHQ/CloakBrowser) — Stealth Chromium / Playwright automated fingerprint browser support
- [browser-use](https://github.com/browser-use/browser-use) — Browser Use Cloud / Playwright CDP cloud browser capability support
- [CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI) — Codex OAuth credential format reference
- [curl_cffi](https://github.com/yifeikong/curl_cffi) — underlying HTTP library, provides TLS fingerprint impersonate capability

---

## 🔒 Private Data Notes (read before sharing)

This project shares **code and process** only, with no real accounts, credentials, or private keys. Before running, you need to provide the following private data yourself (all excluded by `.gitignore`, **do not commit**):

| File / Config | Content | How to obtain |
|---|---|---|
| `.env` | hero-sms API Key, proxy pool, VPS info, etc. | Copy `.env.example` and fill in your own |
| `icloud_accounts.json` | Primary iCloud email + app-specific password + alias list | Copy `icloud_accounts.json.example` and fill in (aliases can be generated with `icloud_hme_generator.py`) |
| `codex_accounts/` | Codex OAuth credentials generated after SMS (with refresh_token) | Auto-generated by running `test_one_codex.py` |
| `agent_identities.json` etc. | Agent Identity private key (Ed25519) | Generated by running `gen_agent_identity.py` |
| `accounts/` | Account data archived during registration | Auto-generated during registration |

**Compliance boundary**: This tool uses an **independent phone number** for one-time verification per account (one phone number per account) and does not bypass the platform's verification mechanism; the "one-number-multiple-accounts" reuse mode provided by `h_backend_server.py` is an optional experimental component, **disabled by default and not recommended**.

---

## License

MIT
