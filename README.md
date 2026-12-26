# AI Builders Digest · 本地 Strata / Qwen + GitHub Actions

每天北京时间 08:00 后，由 GitHub Actions 调度你 Mac 上的 self-hosted runner，读取免费的 Follow Builders 中央 feed，调用本机 Strata 的 Qwen 生成英文日报，再通过 Resend 发邮件。摘要模型不再调用 Right Code/OpenAI，也不需要它们的 API 密钥。Resend 仍是邮件服务，费用和配额按其账户规则执行。

本机已验证的模型为 `qwen4-35b-a3b-compact`，地址为 `http://127.0.0.1:18500/v1`。Strata 必须开启 API 并加载模型；Mac 必须开机、登录、联网且未睡眠，runner 必须运行。仅打开 Strata 窗口不代表 API 已就绪。

## 工作方式

- 08:00 主触发；每小时第 17、47 分钟再次触发，GitHub 调度可能延迟。
- 08:00 前不生成当天新日报；当天成功发送后，后续任务直接跳过模型和邮件调用。
- Mac 离线时，任务等待可用 runner。重新上线后，排队任务或下一次触发会处理**当前北京时间日期**的日报，不逐日补发关机期间每一天的历史日报。上游 feed 也不保证保留所有历史内容。
- Strata 关闭、模型不可用或输出校验失败时，任务失败，后续触发再尝试；不会回退到付费模型。
- GitHub 托管 runner 不能访问你的 `localhost`。采用本机 runner 后不需要公网端口、反向代理或 Strata 隧道。
- 摘要请求使用 `/chat/completions`、非流式 JSON Schema 输出；按最多 8 条、默认 100000 字符分批。不会悄悄截断长文章；超预算会停止并给出配置提示。

## 一次性安装 Mac runner

1. 打开仓库 **Settings → Actions → Runners → New self-hosted runner**，选择 **macOS / ARM64**。
2. 在本机固定目录执行 GitHub 页面提供的下载和校验命令，例如 `~/Library/AI-Builders-Digest/runner`。不要将 runner 安装在工作流 checkout 的目录内。macOS 登录服务应使用不受 Documents 隐私限制、且路径不含空格的目录。
3. 执行页面提供的 `./config.sh --url ... --token ...`，交互时为 runner 添加自定义标签 **`ai-builders-digest`**。默认的 `self-hosted`、`macOS`、`ARM64` 标签也应保留。注册令牌只在本机使用，不提交到代码。
4. 先用 `./run.sh` 验证连接，页面应显示 runner 在线。若要登录后自动启动，停止前台 runner 后，在同一目录运行：

```bash
./svc.sh install
./svc.sh start
./svc.sh status
```

这是用户登录后的服务，睡眠/关机期间不会执行任务。重新登录后服务自动启动。Strata 的开机启动和模型加载可在 Strata 自身设置中配置。

此 runner 有权在你的 Mac 上执行代码。仓库目前为 public；日报工作流只接受 `main` 的定时/手动任务，PR 检查继续使用 GitHub 托管 Linux runner。不要给个人电脑配置执行外部 PR 的工作流；只让可信维护者修改 `main` 和 workflow。安装新 workflow 前应审阅内容。

本机要求 `/usr/local/bin/python3` 为 Python 3.12+（当前 Mac 已满足），没有第三方 Python 运行依赖。不在每次日报时下载或安装 Python。

## 配置

在 Settings → Secrets and variables → Actions 保留现有邮件配置：

| 类型 | 名称 | 内容 |
|---|---|---|
| Secret | `RESEND_API_KEY` | 现有 Resend 密钥 |
| Secret | `DIGEST_TO` | 收件邮箱 |
| Variable，可选 | `DIGEST_FROM` | Resend 已验证发件地址，默认 `AI Builders Digest <digest@resend.dev>` |
| Variable，可选 | `LOCAL_MODEL_BASE_URL` | 默认 `http://127.0.0.1:18500/v1`，只接受回环地址 |
| Variable，可选 | `LOCAL_MODEL_NAME` | 默认 `qwen4-35b-a3b-compact`，须与 Strata `/v1/models` 的 id 一致 |
| Secret，可选 | `LOCAL_MODEL_API_KEY` | Strata 的 API 密钥；也可直接使用下述本机配置读取方式 |
| Variable，可选 | `LOCAL_MODEL_BATCH_CHARS` | 默认 `100000`，可设 1000–600000；须配合模型上下文大小调整 |

`scripts/run_local.py` 在未显式提供密钥时，只读取当前用户 `~/.strata/data/native-instances/*.json` 中模型名称匹配、且端口/主机与配置地址完全一致的 Strata 配置。密钥仅放入当前 Python 进程环境，不打印、不提交到 GitHub。多个配置匹配时停止，需显式提供密钥。更改模型或 Strata 端口后同步更新配置。

原 `OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_BASE_URL` 已不再使用，可在切换成功后从 GitHub 删除。不要把旧第三方密钥填进 `LOCAL_MODEL_API_KEY`。

## 切换验证

先注册好 runner，再将本次变更合并到 `main`；合并前原工作流仍使用原付费模型。合并后无需改 workflow 名称，在 Actions → Daily AI Builders Digest → Run workflow 手动运行一次即可。必须选择 `main`。

```bash
python3 scripts/run_local.py --check-model
python3 -m py_compile digest.py scripts/run_local.py
python3 -m unittest discover -s tests -v
SSL_CERT_FILE=/etc/ssl/cert.pem python3 digest.py --preview
```

Mac 启动脚本在 Python 默认 CA 缺失时使用 `/etc/ssl/cert.pem`，保留 TLS 证书验证。

`--check-model` 验证本地接口，不发邮件。`--preview` 只获取 feed 并保存被 Git 忽略的 `preview-input.json`，不调用模型、不保存发送状态、不发邮件。已有当天发送记录时，正常执行会跳过，不要为测试而删除状态。

## 内容与发送保障

- 读取上游 `feed-x.json`、`feed-podcasts.json`、`feed-blogs.json`，不另行抓取 X。
- 保留英文日报、来源链接、覆盖范围和排除原因。每条新内容必须有一次收录或排除决定。
- 模型不能生成/替换来源链接；播客缺少具体集数链接时略过并说明。
- raw.githubusercontent.com 获取失败时，回退到 GitHub Contents API 读取相同免费 feed；两个入口均失败、格式错误或 feed 超过 72 小时会使任务失败。
- `.state/state.json` 保留已处理 URL、发送日期和待发内容，不含 API 密钥。当前仓库公开，提交的状态及历史版本也公开；如果需要保护收件地址和待发正文，请使用私有仓库。不要在公开 issue/日志粘贴状态全文。
- 先保存精确待发内容，再通过 Resend 幂等键发送；成功后保存发送记录。同一北京时间日期最多发送一封。
- 待发状态超过 23 小时停止自动重发，防止超过 Resend 的 24 小时幂等窗口后重复发送。需在 Resend 核查后人工恢复。
- 本地模型请求每批最多等待 10 分钟；工作流整体最多 120 分钟。不同运行串行，防止并发更新状态。
- Feed、邮件和 GitHub 短暂错误最多重试 3 次；模型失败交给后续定时任务重试。

## 恢复与停用

在 Actions 页面 Disable workflow 停止调度。在 runner 安装目录执行 `./svc.sh stop` 停止本机服务，`./svc.sh uninstall` 移除登录启动服务。

若 pending 过期，先核实 Resend 是否已发送。已发送则将 pending.ids 合并到 seen，记录 pending.date 为 last_date，再清空 pending；确定未发送才能清空 pending 后重新运行。不要删除整个状态文件。

## 参考

- [Follow Builders](https://github.com/zarazhangrui/follow-builders)
- [添加 self-hosted runner](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
- [将 runner 配置为服务](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/configure-the-self-hosted-runner-application-as-a-service)
- [Resend 幂等发送](https://resend.com/docs/dashboard/emails/idempotency-keys)
