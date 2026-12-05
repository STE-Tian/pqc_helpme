# 运维与恢复

默认仅绑定 127.0.0.1:8080。不要将当前开发版直接暴露公网；远程使用受控 SSH 隧道。API 使用 HTTP Basic，控制请求还要求 Origin 校验与 X-AlphaPulse-Control: 1。

`/healthz` 仅表示 API 存活，`/readyz` 单独检查 worker 心跳，`trading_ready` 仍为 false。doctor 为只读探测，生产 POST/DELETE 在非 LIVE 模式一律拒绝。ACK 不计入纸面或实盘成交。

`docker compose logs --tail 100 worker` 查看行情/下载异常；`doctor` 查看权限和时钟。下载 BLOCKED 时先检查网络，再重跑 history sync，不手工填行情。`API_KEY_MISSING` 不影响 BTC 公共行情。最大回撤等风险触发后不要通过删除数据库绕过。

`sh scripts/backup.sh` 创建 pg_dump，不包含 .env。此版本尚未完成备份恢复演练，不能标记生产可恢复。数据、原始 ZIP、模型和报告在 app_data 卷；本地研究结果在仓库 data/。停止使用 compose down，保留卷。

初始密码保存在权限受限的 `/data/dashboard.secret`，不要复制到报告或公开仓库。数据库凭据存储于专用 secrets 卷。首次随机密码读取命令见 README。研究和 UI 容器没有 Binance 密钥。当前 AI 未作为自动交易服务启用。

实盘保护尚未完成，因此当前禁止解锁 LIVE。股票本地止损在断线、休市或停牌时无法保证成交；即使后续上线，也不得标记为交易所托管止损。
