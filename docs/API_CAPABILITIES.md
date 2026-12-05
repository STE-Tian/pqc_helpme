# 官方接口能力调查（P0）

核对时间：2026-12-04。文档契约与本人账户可用性分别记录；未使用交易密钥，未发送订单。

| 能力 | 官方契约 | 本机实测 |
|---|---|---|
| Spot 时间、交易规则、最优买卖报价 | GET `/api/v3/time`、`exchangeInfo`、`ticker/bookTicker` | OK，见 doctor-result.json |
| Spot 分钟历史 | REST klines + Binance 官方 ZIP/CHECKSUM | OK，730 天，1,051,200 行 |
| Spot 账户/订单/成交 | GET account/openOrders/order/myTrades，HMAC SHA256 | BLOCKED：没有用户凭证，不推定权限 |
| Spot 下单/撤单 | POST/DELETE order，仅独立 LIVE gate 后 | 未发送；PAPER transport spy 验证零生产写调用 |
| Spot 用户流 | WS API userDataStream.subscribe.signature | 已编写订阅代码；私有契约未用账户测试 |
| Stocks 市场目录/报价 | GET `/sapi/v1/equity/market/exchangeInfo`、quote；需 API key | BLOCKED：API_KEY_MISSING |
| Stocks MARKET/LIMIT | `/sapi/v1/equity/order/place`；数量/notional 参数互斥 | 参数构造器和测试已实现；没有实单 |
| Stocks 原生持仓/可卖量 | 未在本次可核实目录中确认权威可卖数量来源 | BLOCKED，禁止股票 LIVE |
| Stocks 历史分钟/QQQ | 不假设 Binance key 提供历史；CSV/Parquet 可导入 | BLOCKED：未提供有许可的股票数据 |
| Stocks 止损 | 当前创建订单契约只有 MARKET/LIMIT | 不声称存在交易所 STOP/TRAILING 创建能力 |

股票市价买使用 notional，市价卖使用 quantity；限价单需要 price、quantity、RTH、DAY。默认 USDC、买入 CARD、tokenize=false。32–36 字符 client ID。S/F 是请求确认，不能当成交。用户流 `wss://nbstream.binance.com/equity/ws/{listenKey}@orderReport` 的枚举不等于 REST 支持的创建类型。股票流尚未接入生产 worker。

Spot 公共历史自 2025 年起为微秒，统一归一到毫秒 UTC。月归档尚未发布时使用每日归档，校验 SHA256，保存原始 ZIP。公开行情域名按官方文档选择；没有使用代理或地区规避。

Funding 查询虽然为只读语义，官方部分接口使用 POST；本版本保守阻止此类生产 POST，不能据此宣称 CARD 钱包已验证。

官方来源：

- [Spot REST](https://developers.binance.com/en/docs/products/spot/rest-api)
- [Spot 用户流](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/ws-api/user-data-stream)
- [官方历史数据](https://github.com/binance/binance-public-data)
- [Stocks 市场契约](https://developers.binance.com/en/docs/catalog/advanced-trading-stocks-trading/api/rest-api/market-data)
- [Stocks 交易契约](https://developers.binance.com/en/docs/catalog/advanced-trading-stocks-trading/api/rest-api/trade)
- [Stocks 用户流](https://developers.binance.com/en/docs/catalog/advanced-trading-stocks-trading/api/ws-streams/user-streams)
- [Wallet 账户目录](https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/account)
