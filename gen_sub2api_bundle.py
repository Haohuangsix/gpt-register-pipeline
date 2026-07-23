#!/usr/bin/env python
# 把已注册的 iCloud 免费 ChatGPT 账号整理成 sub2api(OpenAI oauth 类型)可导入的 bundle。
# 说明：我们落盘的只有 access_token(来自 /api/auth/session 的网页会话令牌)。
# 网页 session 不含 OAuth refresh_token / id_token，因此按 sub2api 网页-session 导入惯例：
#   - refresh_token / id_token 留空
#   - 用 access_token 的 JWT exp 作为 expires_at(秒级 unix)
#   - auto_pause_on_expired=true（无 refresh，过期即停用）
import json, base64, glob, os, datetime

ROOT = "accounts"
out_accounts = []

def b64url_decode(s):
    s += "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s)

def jwt_exp(token):
    payload = json.loads(b64url_decode(token.split(".")[1]))
    return int(payload.get("exp", 0)), payload

for jf in sorted(glob.glob(os.path.join(ROOT, "*", "注册成功账号.json"))):
    try:
        data = json.load(open(jf, encoding="utf-8"))
    except Exception:
        continue
    if not isinstance(data, list) or not data:
        continue
    rec = data[0]
    tok = rec.get("access_token") or ""
    if len(tok) < 100:
        continue  # 空壳/占位
    email = rec.get("email", "")
    try:
        exp, _ = jwt_exp(tok)
    except Exception:
        exp = 0
    exp_iso = datetime.datetime.utcfromtimestamp(exp).strftime("%Y-%m-%dT%H:%M:%SZ") if exp else "unknown"
    out_accounts.append({
        "name": f"icloud-{email.split('@')[0]}",
        "platform": "openai",
        "type": "oauth",
        "credentials": {
            "access_token": tok,
            "refresh_token": "",
            "id_token": ""
        },
        "expires_at": exp,
        "auto_pause_on_expired": True,
        "extra": {
            "privacy_mode": "training_off",
            "plan_type": rec.get("row", {}).get("plan_type", "free"),
            "chatgpt_account_id": rec.get("row", {}).get("user_id", ""),
            "note": f"未接码免费 ChatGPT 账号；仅网页session access_token，无refresh_token，{exp_iso} 过期后失效"
        }
    })
    print(f"  + {email}  exp={exp_iso}")

bundle = {
    "data": {
        "type": "sub2api-data",
        "version": 1,
        "exported_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "proxies": [],
        "accounts": out_accounts
    }
}
out_path = "sub2api_import_bundle.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(bundle, f, ensure_ascii=False, indent=2)
print(f"\n已生成 {out_path}，共 {len(out_accounts)} 个账号（平台=openai, 类型=oauth）。")
print("导入方式：sub2api 后台 → 账号管理 → 批量导入 / 调 POST /api/v1/admin/accounts/data 上传该 JSON。")
