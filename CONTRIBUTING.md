# 贡献指南 (Contributing)

感谢你考虑为 **gpt-register-pipeline** 做贡献！本项目是全自动 iCloud 隐藏邮件别名生成 + ChatGPT/OpenAI 注册 + Codex OAuth 接码 + VPS CPA 导入的流水线工具。

## 行为准则

- 请保持 Issue / PR 聚焦、描述清晰。
- 不要提交任何真实凭证（`.env`、账号、Token、私钥、Cookie 都已由 `.gitignore` 排除）。
- 涉及接码平台 / 邮箱服务商的密钥仅通过 `.env` 本地配置，绝不写回 `config/*.py` 或提交到仓库。

## 开发环境

```bash
# 1. Fork 并 clone
git clone https://github.com/<your-fork>/gpt-register-pipeline.git
cd gpt-register-pipeline

# 2. 创建虚拟环境
python -m venv .venv
source .venv/Scripts/activate        # Windows
# source .venv/bin/activate           # macOS / Linux

# 3. 安装依赖
pip install -r requirements.txt
pip install "ruff>=0.5.0" pytest

# 4. 配置
cp .env.example .env
# 编辑 .env 填入你的密钥（见 README「密钥配置」一节）
```

## 代码风格

- 使用 `ruff` 做静态检查：`ruff check .`
- 行宽 100，目标 Python 3.10。
- 提交前请运行 `pytest` 确保测试通过。
- `tools/scratch`、`tools/verify` 下的调试脚本不参与 CI 检查，请勿在其中引入核心逻辑。

## 提交规范

- 使用清晰、简洁的提交信息，建议前缀：`feat:` / `fix:` / `chore:` / `docs:` / `refactor:`。
- 一个提交尽量只做一件事，便于 review 与回溯。

## 提交流程

1. 从 `main` 切出特性分支：`git checkout -b feat/your-feature`
2. 改动后运行 `ruff check .` 与 `pytest`
3. 提交并 push：`git push -u origin feat/your-feature`
4. 在 GitHub 发起 Pull Request 到 `main`

## 测试用例

- 单元测试位于 `tests/`，使用 `unittest` + `unittest.mock`。
- 手动排查 / 一次性脚本请放在 `tools/scratch` 或 `tools/verify`，不要污染仓库根目录。
- 涉及真实服务的测试请放 `tests/manual/`（CI 不会收集该目录）。
