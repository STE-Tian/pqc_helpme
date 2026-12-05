# 开发约束

- 使用简体中文。
- 从本目录继续，不引用旧量化系统。
- 未经用户明确授权不得发送真实订单、撤单、兑换或划转；不得签署股票免责声明。
- 不要将 PARTIAL/NOT_PASSED 改写为完成；用实际测试证据更新 docs/DELIVERY_STATUS.md。
- 运行 `uv run pytest -q`、前端 `npm ci && npm run build`、`docker compose config --quiet`；修改撮合后重新运行真实回测。
- 不上传 .env、dashboard.secret、交易密钥或个人账户信息。
