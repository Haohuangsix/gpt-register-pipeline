#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pipeline.py — 端到端全自动流水线编排（邮件 → GPT 账号 → 短信接码 → 部署）

把项目里已有的四个能力串成一条流水线：

  阶段 1  email     生成 iCloud Hide My Email 别名   icloud_hme_generator.py
  阶段 2  register  用别名注册 GPT 账号(邮箱 OTP)    main.py  (EMAIL_SOURCE=icloud)
  阶段 3  codex     对注册成功账号做 Codex OAuth      test_one_codex.py
                      + 短信接码(独立手机号一次性验证)
  阶段 4  deploy    把 Codex 凭证导入 VPS / CPA       import_codex_to_cpa.py

用法:
  python pipeline.py --count 5                       # 跑全流程 5 个
  python pipeline.py --count 5 --stages email,register   # 只跑前两段
  python pipeline.py --count 5 --skip-deploy         # 跑前三段，不部署
  python pipeline.py --count 5 --sms-country 33      # 指定接码国家(默认哥伦比亚 33)

合规边界（重要）:
  - 每个账号使用【独立 iCloud 别名】+【独立手机号】做一次性验证（一个手机号对应一个账号）。
  - 不使用、不启用 h_backend_server.py 的「一号多账号」复用模式；本脚本默认 SMS_PROVIDER=hero
    （GrizzlySMS 一次性号，每次新号），不绕过平台验证机制。
  - 仅用于自动化你自己拥有资源的账号注册与授权。

私有数据（均已被 .gitignore 排除，切勿提交）:
  .env / icloud_accounts.json / icloud_hme_cookie.txt / codex_accounts/ / accounts/
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

# 注册成功清单（累计，每行一个邮箱）
SUCCESS_TXT = ROOT / "注册成功的邮箱.txt"
SUCCESS_JSON = ROOT / "注册成功的邮箱.json"


def log(stage, msg):
    print(f"[pipeline:{stage}] {msg}", flush=True)


def run(stage, cmd, env_extra=None):
    """以子进程运行一条命令，环境变量叠加 env_extra，日志实时透传。"""
    env = os.environ.copy()
    if env_extra:
        env.update({k: str(v) for k, v in env_extra.items()})
    log(stage, "$ " + " ".join(str(c) for c in cmd))
    proc = subprocess.run([str(c) for c in cmd], cwd=str(ROOT), env=env)
    return proc.returncode == 0


def read_success_emails():
    """读取当前累计的注册成功邮箱集合。"""
    emails = set()
    if SUCCESS_TXT.exists():
        for line in SUCCESS_TXT.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and "@" in line:
                emails.add(line)
    elif SUCCESS_JSON.exists():
        try:
            data = json.loads(SUCCESS_JSON.read_text(encoding="utf-8"))
            for item in data:
                e = item.get("email") if isinstance(item, dict) else item
                if e:
                    emails.add(e)
        except Exception:
            pass
    return emails


# ----------------------------------------------------------------------------
# 各阶段
# ----------------------------------------------------------------------------

def stage_email(count, region="china"):
    """阶段 1：生成 iCloud Hide My Email 别名。需要先在 icloud_hme_cookie.txt 粘贴 cookie。"""
    cookie = ROOT / "icloud_hme_cookie.txt"
    if not cookie.exists():
        log("email", "缺少 icloud_hme_cookie.txt：请先按 icloud_hme_generator.py 头部说明粘贴 iCloud HME 会话 cookie。")
        return False
    log("email", f"生成 {count} 个 @icloud.com 别名（region={region}）...")
    return run("email", [PY, "icloud_hme_generator.py", "--count", str(count), "--region", region])


def stage_register(count):
    """阶段 2：用别名注册 GPT 账号。强制 EMAIL_SOURCE=icloud、USE_EMAIL_SERVICE=True。"""
    before = read_success_emails()
    log("register", f"注册前已有 {len(before)} 个成功账号；本次目标 {count} 个。")
    ok = run(
        "register",
        [PY, "main.py", "-n", str(count), "--continue-on-fail", "--delay", "5"],
        env_extra={
            "EMAIL_SOURCE": "icloud",
            "USE_EMAIL_SERVICE": "True",
            "REGISTER_EMAIL": "",  # 必须留空，走别名池自动分配
        },
    )
    after = read_success_emails()
    new_emails = sorted(after - before)
    log("register", f"本次新注册成功 {len(new_emails)} 个：{new_emails}")
    # 把新增邮箱写到一个临时文件，供阶段 3 使用
    (ROOT / ".pipeline_new_emails.txt").write_text("\n".join(new_emails), encoding="utf-8")
    return ok, new_emails


def stage_codex(new_emails, sms_country=33, sms_max_price=0.07):
    """阶段 3：对注册成功账号做 Codex OAuth + 短信接码（独立手机号）。"""
    if not new_emails:
        log("codex", "没有新增账号可做 Codex，跳过。")
        return False
    email_list = ",".join(new_emails)
    log("codex", f"对 {len(new_emails)} 个账号做 Codex OAuth + 短信接码（SMS_PROVIDER=hero, country={sms_country}）...")
    return run(
        "codex",
        [PY, "test_one_codex.py"],
        env_extra={
            "EMAIL": email_list,
            "SMS_PROVIDER": "hero",          # 一次性号，一号一账号（合规）
            "SMS_COUNTRY": str(sms_country),
            "SMS_MAX_PRICE": str(sms_max_price),
            "SMS_AUTO_SELECT_COUNTRY": "False",
            "ENABLE_CODEX_AUTO": "true",
            "CODEX_AUTH_URL_SOURCE": "local",
            "CODEX_OAUTH_DRIVER": "cloak",   # 或 same_as_registration
        },
    )


def stage_deploy():
    """阶段 4：把 Codex 凭证导入 VPS / CPA。需要 VPS_HOST/PORT/USER/PASS（可写在 .env）。"""
    needed = ["VPS_HOST", "VPS_USER", "VPS_PASS"]
    missing = [k for k in needed if not os.environ.get(k)]
    if missing:
        log("deploy", f"缺少 VPS 环境变量 {missing}（可在 .env 配置），跳过部署。")
        return False
    log("deploy", "上传 codex_accounts/ 到 VPS /root/codex/ ...")
    return run("deploy", [PY, "import_codex_to_cpa.py"])


# ----------------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="端到端流水线：iCloud 别名 → GPT 注册 → 短信接码 → 部署")
    ap.add_argument("--count", type=int, default=5, help="要处理的账号数量（默认 5）")
    ap.add_argument("--stages", default="email,register,codex,deploy",
                    help="要运行的阶段，逗号分隔（默认全流程）")
    ap.add_argument("--skip-deploy", action="store_true", help="跳过阶段 4 部署")
    ap.add_argument("--sms-country", default="33", help="接码国家代码（默认 33=哥伦比亚）")
    ap.add_argument("--sms-max-price", default="0.07", help="单号价格上限（默认 0.07）")
    ap.add_argument("--region", default="china", choices=["china", "global"], help="iCloud HME 区域")
    args = ap.parse_args()

    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    if args.skip_deploy and "deploy" in stages:
        stages = [s for s in stages if s != "deploy"]

    log("main", f"启动流水线：count={args.count}, stages={stages}, sms_country={args.sms_country}")
    log("main", "合规声明：每个账号独立 iCloud 别名 + 独立手机号一次性验证（一号一账号），不绕过平台验证。")

    new_emails = []
    if "email" in stages:
        stage_email(args.count, region=args.region)
    if "register" in stages:
        _, new_emails = stage_register(args.count)
    if "codex" in stages:
        stage_codex(new_emails, sms_country=args.sms_country, sms_max_price=float(args.sms_max_price))
    if "deploy" in stages:
        stage_deploy()

    log("main", "流水线结束。")
    log("main", f"本次新增注册账号 {len(new_emails)} 个：{new_emails}")
    log("main", "提示：Codex 凭证在 codex_accounts/；注册归档在 accounts/；日志见各阶段输出。")


if __name__ == "__main__":
    main()
