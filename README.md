# AI Builders Digest · GitHub Actions

每天北京时间 08:00，由 GitHub 托管的 Linux runner 拉取 Follow Builders 中央 feed，通过 OpenAI Responses 兼容接口生成英文报告，并通过 Resend 发邮件。当前部署使用 Right Code 的 `gpt-6-sol`，API 地址为 `https://rightapi.ai/v1`。电脑可以关机；GitHub 定时任务可能排队延迟，不能保证 08:00 准点到达。

除 08:00 主计划外，增加北京时间 08:17、08:37、09:17、09:37 四次后备触发。当天已成功发送时，后备运行会在获取 feed 和调用模型前退出，不会重复发邮件。后备触发可减少单次漏触发或运行失败造成的漏发，但仍依赖 GitHub 的同一调度服务，无法保证准点或绝不漏触发。

## 部署配置

使用独立的 **private** 仓库，默认分支为 `main`。上传本目录所有文件（包括 `.github` 和 `.state`）。

在 Settings → Secrets and variables → Actions 添加：

| 类型 | 名称 | 内容 |
|---|---|---|
| Secret | `OPENAI_API_KEY` | 对应模型服务的 API 密钥，需有余额与模型访问权限 |
| Secret | `RESEND_API_KEY` | 已用于本地日报的 Resend 密钥 |
| Secret | `DIGEST_TO` | 收件邮箱 |
| Variable（可选） | `OPENAI_MODEL` | 默认 `gpt-4.1-mini`，需支持 Responses API 结构化输出 |
| Variable（可选） | `OPENAI_BASE_URL` | 默认 `https://api.openai.com/v1`；Right Code 配置为 `https://rightapi.ai/v1`，须支持 Responses API 和结构化输出 |
| Variable（可选） | `DIGEST_FROM` | 默认 `AI Builders Digest <digest@resend.dev>`，可改为 Resend 已验证域名的发件地址 |

Resend 测试域名的收件限制仍然适用。模型请求向配置的服务商发送 feed 文本，按该服务商的 API 规则计费，与 ChatGPT/Codex 订阅独立。

1. 在 Actions → Daily AI Builders Digest → Run workflow 运行一次。
2. 确认任务成功、Resend 接受邮件，并检查邮箱。
3. 验证后再停用原 Codex 本地自动化，避免两个系统同时发送。

## 内容与运行规则

- 固定读取上游 `feed-x.json`、`feed-podcasts.json`、`feed-blogs.json`，不另行抓取 X。
- 不设置作者数量上限；每个新条目必须有一个收录或排除决定。
- 仅使用 feed 的原始链接；模型不能生成或替换链接。
- 播客缺少具体集数链接时略过并说明原因。不会自行猜测链接。
- 每封邮件包含覆盖范围和略过原因；没有新内容时发送简短说明。
- 获取失败、格式错误或 feed 超过 72 小时未更新会让工作流失败，避免误报“没有更新”。
- `.state/state.json` 在私有仓库中保存已处理 URL、最近发送日期，以及发送中的报告。它不包含 API 密钥。
- 同一北京时间日期只发送一次。先保存待发内容，再发送邮件；Resend 幂等键使短时间重试保持同一封邮件。
- 待发状态超过 23 小时会停止自动重发，需要核查 Resend 后人工处理，避免超过其 24 小时幂等窗口后重复发送。
- HTTP 短暂失败自动重试最多 3 次。工作流没有自动无限重跑；失败可在 Actions 页面重跑，并使用 GitHub 自身的 Actions 通知设置接收告警。
- GitHub token 仅授予仓库 contents 写权限，用于状态保存；CI 验证不读取任何生产密钥。

## 本地验证

仅使用 Python 3.12 标准库，无第三方运行依赖、构建步骤或 npm 安装。

```bash
python3 -m py_compile digest.py
python3 -m unittest discover -s tests -v
python3 digest.py --preview
```

`--preview` 只获取 feed 并生成被 git 忽略的 `preview-input.json`，不会调用付费模型、保存发送状态或发邮件。macOS 的独立 Python 如果没有配置 CA，可在本机使用 `SSL_CERT_FILE=/etc/ssl/cert.pem`；不要关闭 TLS 证书验证。

## 恢复与停用

在 Actions 页面 Disable workflow 可停用日程。失败时先读日志里的服务名和错误码；日志不会打印密钥和 HTTP 响应正文。

如果 `.state/state.json` 存在过期 `pending`：先在 Resend 核实该邮件是否已发送。已发送则将 pending.ids 合并到 seen、记录 pending.date 为 last_date，再清空 pending；确定未发送才清空 pending 并重新运行。不要直接删除整个状态文件，否则可能重发旧内容。

## 参考

- [Follow Builders](https://github.com/zarazhangrui/follow-builders)
- [GitHub Actions schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses)
- [Right Code 接入文档](https://docs.rightapi.ai/)
- [Resend 幂等发送](https://resend.com/docs/dashboard/emails/idempotency-keys)
