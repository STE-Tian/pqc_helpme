# AlphaPulse AI — 完整开发规范

**版本：1.0 · 2026-12-04 · 交付对象：Codex / 编码 Agent**

> 本文是新项目的实施合同，不是旧 Personal Quant AI 的升级说明，也不是已经实现或回测通过的软件。所有交易参数是可复现实验起点，不是盈利承诺或已验证的投资建议。目标是完成可本地启动、可自动研究、可模拟、经显式授权后可全自动实盘的双资产量化系统。

## 0. 给 Codex 的执行指令

从空仓库创建 `alphapulse-ai`，严格依据本文完成端到端实现。不要只生成项目骨架、静态前端、假接口或伪交易日志。先阅读官方 API 文档（第 19 节），将真实接口契约、字段、权限和测试结果写入 `docs/API_CAPABILITIES.md`。不要猜测未公开接口。按第 18 节实施，每阶段运行真实测试并记录结果；无法访问的服务用清晰的 `BLOCKED` 状态记录，不可声称通过。

- 必须提供完整 README、Docker Compose、锁定依赖、数据库迁移、`.env.example`、默认策略配置、CLI、真实数据下载、回测、模型训练、实时模拟、实盘执行器和监控界面。
- 用户的最终操作目标：复制 `.env.example` 为 `.env`，填自己的 API 密钥，执行 `docker compose up -d --build` 后打开网页；无需手动编辑 Python、SQL、策略代码或创建数据库。另提供 Windows PowerShell 与 Linux/macOS 启动脚本。
- 默认 `PAPER`，自动采集和模拟下单，但绝对不得调用生产订单、兑换或划转接口。没有密钥也可进入 demo 或 BTC 公开行情模式；明确区分 demo 与真实行情。
- 实盘最终可无人值守，不要求每笔手动确认；首次启用必须由用户主动解锁、通过各策略资格检查并明确交易资金上限。禁止仅因为 `.env` 中存在 API key 就进入实盘。
- 发现凭证、行情、历史数据、股票权限、实际持仓或模型不满足条件时，进入可诊断的降级状态；不得编造数据、绕过权限、自动替用户接受免责声明或自动加大仓位。
- 采用真实 Binance 账户允许的服务及地区；不支持的产品显示不可用。不得采用规避地区限制的实现。
- 除本文指定的外部历史行情/AI 情报服务外，全部订单仅通过 Binance 执行。禁止使用期货交易、借贷、杠杆、做空、提现或链上交易。
- 所有 `TODO`、mock 和测试 fixture 只允许在测试、demo 或清晰标记的未完成模块中存在。生产路径不能回退至假成交。

## 1. 产品范围

| 项目 | 约定 |
|---|---|
| 初始研究本金 | 10,000 CNY；实际实盘仅使用用户明确授权的 USD 风险预算，不自动使用全账户余额 |
| 策略 A | 密码安全相关美股短线动量：追涨但等待确认，不固定持有 |
| 策略 B | BTC 现货超跌反转：下跌后观察，确认反弹才入场 |
| 发现方式 | 行情优先，AI 仅在异动后检索解释和风险证据 |
| 交易风格 | A 日内为主；B 30 分钟至 24 小时为主要研究窗口，硬止损可即时触发 |
| 交易方向 | Long / Flat；不做空、无杠杆 |
| 资金 | 股票 USDC、BTC USDT；以 USD 统一核算，CNY 仅展示 |
| 决策 | 可解释规则筛选 → ML 预期收益评估 → AI 风险辅助 → 独立风控 → 执行 |
| 模式 | DEMO / BACKTEST / PAPER / LIVE；测试网是独立可选环境 |
| 运行 | 单机 Docker Compose；本地训练，可部署到长期运行的合规云服务器 |

非目标：全市场小币扫描、股票代币 mint/redeem、股票永续合约、自动资产提币、保证金交易、跟单、高频做市、预测精确最低点、直接让 LLM 买卖、自动将新策略推送实盘。初版不主动兑换稳定币或划转钱包（资金由用户预先准备）；后续可扩展，但必须单独审计和授权。

## 2. 架构和进程边界

```mermaid
flowchart TD
    SP[Binance Spot 行情及账户] --> ING[行情接入与标准化]
    EQ[Binance Stocks 行情及账户] --> ING
    HIST[历史数据提供方] --> LAKE[Parquet 数据湖]
    ING --> LAKE
    ING --> FEAT[实时特征 / 市场状态]
    FEAT --> A[美股动量 FSM]
    FEAT --> B[BTC 反转 FSM]
    A --> ML[独立模型推断]
    B --> ML
    A --> AI[异步 AI 情报分析]
    B --> AI
    ML --> DEC[策略决策与资金调度]
    AI --> DEC
    DEC --> RISK[独立风控]
    RISK --> OMS[订单管理与持仓保护]
    OMS --> SP
    OMS --> EQ
    OMS --> LEDGER[账户账本和对账]
    LAKE --> REPLAY[历史回放与训练]
    REPLAY --> REG[模型注册与验收]
    REG --> ML
    LEDGER --> DB[(PostgreSQL)]
    DEC --> DB
    AI --> DB
    DB --> API[FastAPI + Dashboard]
```

采用模块化单体，不使用 Kubernetes。单一交易 worker 为资金与订单状态的唯一写入者；通过 PostgreSQL advisory lock 或等效租约防止双实例下单，失去锁立即停止新单。研究/训练进程不能加载交易密钥。Web API 不直接下单，只发送经过鉴权的控制请求；worker 校验后执行。AI worker 无交易凭证、无订单工具。Redis 仅做缓存、限流和短期事件通知，持久状态以 PostgreSQL 为准。数据库事务 + outbox 保证状态和消息一致；消费允许至少一次，业务逻辑必须幂等。

### 2.1 技术栈

Python 3.12、FastAPI、Pydantic Settings、asyncio/httpx/websockets、SQLAlchemy 2 + Alembic、PostgreSQL、Redis、Polars/PyArrow/DuckDB、LightGBM/scikit-learn、LangGraph（情报工作流，非执行链）、React/TypeScript/Vite、Lightweight Charts、Docker Compose、pytest/pytest-asyncio。选择相互兼容的固定版本，生成 lockfile；CPU 训练即可，GPU 不作为启动前提。实时进程与训练任务分离。默认仅绑定 `127.0.0.1:8080`；远程访问通过受控 SSH 隧道或带 TLS 和鉴权的反代。

### 2.2 仓库结构（必须实现）

```text
alphapulse-ai/
├── README.md                     # 复制 env、启动、排错、实盘解锁
├── AGENTS.md                      # Agent 执行约束及验收命令
├── .env.example
├── .gitignore / .dockerignore
├── compose.yaml
├── Dockerfile / pyproject.toml / uv.lock
├── config/
│   ├── strategies.yaml            # 全部策略阈值、时间周期、股票池
│   ├── risk.yaml                  # 风险硬上限
│   └── sources.yaml               # 新闻与数据源白名单
├── src/alphapulse/
│   ├── settings.py / cli.py / types.py / clock.py
│   ├── adapters/{base,binance_spot,binance_stocks,history,news}.py
│   ├── market/{ingest,normalize,calendar,features,regime,quality}.py
│   ├── strategies/{base,stock_momentum,btc_reversal,fsm}.py
│   ├── ml/{dataset,labels,train,calibrate,registry,predict,evaluate}.py
│   ├── intelligence/{workflow,search,verify,narrative,risk,schema}.py
│   ├── portfolio/{allocation,ledger,valuation}.py
│   ├── risk/{limits,gate,watchdog}.py
│   ├── execution/{oms,broker,spot,stocks,paper,reconcile,protection}.py
│   ├── backtest/{engine,clock,fill_model,report}.py
│   ├── storage/{models,repositories,outbox,lake}.py
│   ├── service/{worker,scheduler,health,notifications}.py
│   └── api/{main,auth,routes,schemas}.py
├── migrations/
├── frontend/                      # 完整 dashboard
├── scripts/{start.sh,start.ps1,stop.sh,doctor.sh,backup.sh}
├── tests/{unit,contract,integration,replay,e2e,fixtures}/
├── docs/{API_CAPABILITIES,OPERATIONS,MODEL_CARD,TEST_REPORT}.md
└── data/                          # gitignored；行情、模型、报告
```

Docker 服务：`db`、`redis`、`migrate`（一次性）、`api`、`worker`、`ui`、`research`（profile，可手动执行训练任务）。可用单独 `intel` 服务，默认 AI 禁用时返回 UNKNOWN。健康检查和依赖启动顺序必须正确。数据和模型卷持久化；重启不自动清空纸面资金或历史数据。

## 3. Binance API 接入与能力验证

### 3.1 启动 `doctor`（只读）

每次启动/实盘解锁都检查：时钟偏差、网络 TLS、API key 权限、账户产品访问、交易规则、股票候选标的、钱包可用资金、成交/持仓对账、历史数据完整性、模型状态和最新行情。输出每项 `OK / WARNING / BLOCKED`，错误码与官方文档链接（不含密钥或完整签名）。缺失股票权限只禁用股票策略，BTC 模拟仍可运行；实盘资格按策略独立判断。

`PAPER` 下允许公开行情及用户明确配置的只读接口；不允许任何生产变更接口。禁止调用签署股票免责声明、真实订单测试、划转、转换等作为 doctor 的探测手段。用户在币安界面手动完成 KYC、风险披露、API 交易权限、IP 白名单等前置事项。

### 3.2 BTC 现货适配器

生产 REST `https://api.binance.com`，公开行情可用 `https://data-api.binance.vision`。实际可用域名依据官方文档和账户地区验证。所有签名、限流、参数过滤、订单错误处理由 adapter 实现。

| 方法 | 路径/功能 |
|---|---|
| GET | `/api/v3/time` 时间同步 |
| GET | `/api/v3/exchangeInfo` BTCUSDT 状态、过滤器、限流 |
| GET | `/api/v3/klines` 历史补齐 |
| GET | `/api/v3/depth` 深度快照 |
| GET | `/api/v3/ticker/bookTicker` 最新买卖价 |
| GET signed | `/api/v3/account` 资产余额 |
| GET signed | `/api/v3/openOrders` / `/api/v3/order` 订单对账 |
| GET signed | `/api/v3/myTrades` 成交对账 |
| POST signed | `/api/v3/order` 实盘订单，仅 LIVE gate 后 |
| DELETE signed | `/api/v3/order` 撤销本系统订单 |

行情 WS：BTCUSDT 的 `@kline_1m`、`@aggTrade`、`@bookTicker`；需要完整深度时按官方快照+增量序列同步，不需要则使用最佳报价，不假装知道订单簿深度。用户数据流按当前 Spot WS API 官方订阅方式实现，不依赖已废弃的 listenKey 路径。交易所侧保护使用实际支持的 STOP_LOSS / OCO / trailing 等能力；启动时核验类型、TRAILING_DELTA、LOT_SIZE、MARKET_LOT_SIZE、PRICE_FILTER、NOTIONAL/MIN_NOTIONAL 等。所有金额用 Decimal，合法步长向下取整，费用与余额预留后重新检查。

### 3.3 股票适配器：独立于 Spot

采用 Binance Stocks 的原生股票交易，不把股票当 `ARQQUSDT` 现货交易对，不自动购买 bStocks。股票代码为普通大写 ticker；REST 前缀 `/sapi/v1/equity/`。官方市场接口需 API Key，交易及用户查询需签名。

| 方法 | 路径 |
|---|---|
| GET | `/sapi/v1/equity/market/exchangeInfo` |
| GET | `/sapi/v1/equity/market/quote` |
| POST | `/sapi/v1/equity/order/place` |
| POST | `/sapi/v1/equity/order/cancel` |
| GET | `/sapi/v1/equity/order/history` |
| GET | `/sapi/v1/equity/order/detail` |
| GET | `/sapi/v1/equity/trade/history` |

当前官方交易契约 [S1–S3] 核心实施要求：仅按文档提供的 MARKET/LIMIT 构造下单；市价买用 `notional`，市价卖用 `quantity`，两者不带 `tradingSession`。限价买卖用 `price`、`quantity`、`tradingSession=RTH`、`timeInForce=DAY`。`quoteAsset=USDC`；买入支付钱包可选 MAIN 或 CARD（本项目默认 CARD，明确读取余额）；卖出结算 CARD。显式 `tokenize=false`，不默认为 true。clientOrderId 符合 32–36 字符约束（UUID hex 32 可用）；返回 S/F 仅是请求确认，不代表成交。订单状态与逐笔成交必须持续核对。股票 WS 行情、订单流和 listen key 的准确路径、字段和生命周期由 Codex 从当前官方文档取得，固定为契约测试；不从 Spot 类推。

**重要限制**：当前所核实的股票下单规范没有公开可提交的 STOP 或 TRAILING_STOP 类型（即使用户事件中出现类似枚举，也不代表可创建）。所以初版股票止盈止损为本地触发、经风控提交合法卖单。程序离线、网络中断、停牌、休市时可能不能退出，不能声称有交易所侧止损。对账必须核实原生股票持仓的权威查询来源；如果只能获得订单历史而无法验证可卖股数，禁止该策略 LIVE。不可发明 equity balance 或 positions 接口。若官方支持独立资产接口，按文档适配并测试；若不支持则只模拟股票。

股票池与 `exchangeInfo` 交集，检查 `tradability=BUY_SELL`、fractionable、minQty/maxQty、minNotional/maxNotional、stepSize、listing/delisting 等。未知股票、无报价、停牌或仅可卖标记时不新开仓。退出尽可能使用已验证的可卖数量。

### 3.4 交易日历、费用与钱包

使用经过验证的美国股票交易日历（例如 exchange_calendars，按产品实际交易所及 Binance 会话能力校验），America/New_York 的正常交易时段，处理夏令时、节假日及提前收盘。默认开盘后 15 分钟至收盘前 45 分钟允许入场，收盘前 20 分钟启动退出，收盘前 5 分钟未平触发高优先级告警并持续处理合法订单；不保证平仓，残仓继续跟踪并阻止新单。MARKET 订单不含 RTH 参数，执行器必须自己检查当前会话。常规时段以外默认禁止开仓。

BTC 24/7，UTC 为记账和数据内部时间。所有资产使用真实 bid/ask 和可用余额；股票 USDC 在 Funding/CARD，BTC USDT 在 Spot/MAIN。两个钱包不能重复计入余额或假设互通。初版由用户在币安界面准备 USDC、USDT；资金不足时跳过对应策略并显示需补充的资产/钱包。不得未经同意自动卖 BTC、兑换或划转资金。费用按实际成交记录及账户费率、真实兑换报价核算；未知时保守估算并在报告醒目标注。实盘前核实股票实际费率、最小订单、结算规则、资金可用状态。

## 4. 行情数据与特征

### 4.1 数据源和启动顺序

- BTC：官方 Binance 公共历史归档（1m K线，按需下载 aggTrades）+ REST 补齐近端数据 + WS 实时。默认下载近 730 天 BTCUSDT 分钟数据，支持断点续传、校验和、原始文件留存。2025-01-01 起 Spot 归档时间戳为微秒，显式处理；REST 默认毫秒，内部统一 UTC 纳秒或精度明确的 datetime。
- 股票：Binance 实时报价及已确认的可用行情流；已核实的 REST 市场目录并未提供足够的历史分钟 K 线接口。必须实现可选历史数据 provider（例如用户具有许可的 Polygon/Massive、Alpaca 或其他正规数据源；以其实际套餐能力为准），支持配置、CSV/Parquet 导入，以及实时累计。不能假设 Binance key 自动获得股票历史数据。若用户不配置额外 key，BTC 可自动研究、股票可观察并积累真实数据；历史不足时股票 ML 与新开仓保持锁定，不用模拟价格填补。
- 需要成交量的股票策略必须获得真实交易成交量或官方成交 K 线，不能将 quote 更新数量当作成交量。不同来源历史 vs 实时差异须验证并记录，不能混用调整口径。QQQ 为相对收益基准，不交易；如果无数据则缺失状态并停止依赖其特征的策略。
- 可选 BTC 合约公开数据：资金费率、未平仓量等；仅研究用途，无任何合约订单权限。第一版核心模型不依赖这些数据，避免缺失历史造成训练上线不一致。

标准记录：`venue, instrument_id, interval, open_time, close_time, available_at, OHLC, base_volume, quote_volume, trade_count, taker_buy_quote_volume, is_closed, source, quality_flags, schema_version`。股票缺失的字段为 NULL 而非零。保留 raw / normalized 两层。所有滚动窗口只能用 `available_at <= decision_time` 的已收盘数据；实时止损可用最新真实报价。数据去重、按交易日历检测缺口、回补、异常标记；不跨停牌和休市伪造 K 线。不使用尚未闭合的 15m、1h 或日 K 线计算指标。

### 4.2 数学定义

- 简单收益 `r_h(t)=close(t)/close(t-h)-1`；对数收益用于波动估计 `ln(close(t)/close(t-1))`。
- EMA：`alpha=2/(n+1)`，明确初始化为前 n 个有效样本的 SMA；ATR14 使用 Wilder 平滑，RSI14 使用 Wilder 平滑，分母为零按明确规则处理。
- BTC 量比 `RVOL=当前闭合窗口成交额 / 前 N 个同长窗口成交额均值`；股票 `RVOL15=当前15m成交量 / 过去20个有效交易日相同时段15m成交量中位数`，不足 20 日不启用。
- `Z=(r-mean(previous N))/std(previous N)`；零方差返回缺失，不产生无穷值。
- BTC 主动买入比 `buy_quote/total_quote`；基于 aggTrades 的 CVD 为逐笔主动买额减主动卖额的累积（buyer is maker 表示主动卖）。若用 K 线，差额 `2*taker_buy_quote_volume-quote_volume`，明确是窗口近似。
- 股票相对强度 `r_stock,h-r_QQQ,h`；板块广度为同一时刻数据完整候选池中上涨比例，分母不足配置的最小样本数则不交易。不同时间市场对齐，不比较非同步报价。
- 价格结构使用过去 N 根已收盘 K 线的最高/最低点；pivot 若用右侧确认 K 线，必须在右侧 K 线闭合后才可用，不允许回填信号时间。
- 价差 `spread_bps=10000*(ask-bid)/mid`；成交成本按报价、深度及订单规模计算，不用最后成交价代替可成交价格。

## 5. 策略 A — 密码安全美股动量

### 5.1 行业池

| 类型 | 初始研究候选（不是交易白名单） |
|---|---|
| 核心 PQC / 密码 | ARQQ、LAES、NET、IBM |
| 广义网络安全 | CRWD、PANW、FTNT |
| 量子计算关联 | IONQ、QBTS、RGTI |
| 参考基准 | QQQ |

用户可以在配置/界面修改研究候选池；新增标的必须重新通过业务证据验证、实时可交易性与模型适用范围检查。公司相关性不表示股价利好或真实订单增长。默认量子计算关联组仅观察，需独立验证后可启用，不与直接 PQC 公司混为一类。保留股票池版本及有效日期；历史回测须报告当时可知的股票池，今日名单回填只能标记为固定名单研究，不能宣称消除幸存者偏差。

### 5.2 状态机及初始条件

`WATCH → IGNITION → PULLBACK/CONFIRM → ENTRY_PENDING → LONG → EXIT_PENDING → COOLDOWN → WATCH`。同一策略同一标的一次仅允许一个持仓/入场订单。全部参数可配置，默认先供回测。

1. WATCH/IGNITION：常规时段，报价/行情完整；股票15m收益 >= 1.5%，RVOL15 >= 2，5m EMA7 > EMA25，15m 相对 QQQ 收益 >= 0.5 个百分点；板块至少 3 个有效股票、其中至少 2 只15m上涨，且上涨比例 >= 50%。当候选不足 3 只时默认停用板块策略而非绕过条件。
2. 触发后记录事件价、前30m高点、触发时间。观察不超过 60 分钟；两种入场分支单独统计：直接突破（闭合5m收盘超过之前30m高点且量比确认）；回调后二次突破（触发后至少2根闭合5m bar，回调未破触发前低点，再突破此前已确认局部高点）。设置过度延伸过滤：距触发价上涨超过 5% 或 24h 异常波动超阈值则放弃追单。
3. 确认价差 <= 30 bps，报价新鲜、成本预算可接受，非停牌，不临近收盘。ML 已验收时 EV 必须大于成本后安全边际（默认 20 bps）；AI 有核实的重大风险则否决。无模型只允许规则组模拟，不开启完整策略实盘。
4. 入场采用价格受限的可成交限价单（订单合法 tick，超过可接受价格则取消/不下单），超时 20s 撤余量；撤单结果必须对账后再决定，不追价循环。部分成交立即管理。卖出优先风险退出。
5. 初始硬止损：`d=clamp(1.5*ATR14_5m/entry, 0.02, 0.03)`；止损触发以可卖 bid 监控，初始价格 `entry*(1-d)`。持仓浮盈达到 2% 后启动 trailing，最高有效 bid 记为 HWM，`trail=clamp(2*ATR14_5m/entry,0.02,0.04)`，保护线单调不下降：`max(previous_stop,HWM*(1-trail),hard_stop)`。5m EMA7 下穿 EMA25 且收盘低于上一已确认局部低点，或板块退潮（有效广度低于 1/3 连续两个5m窗口），触发退出。硬止损不等待 K 线收盘或 AI。最长 4 小时且不晚于当日收盘退出窗口。卖出后至少 60 分钟冷却，重新形成完整信号才允许开仓。

上列阈值是人为设定的实验默认，不是最优参数。任何调整必须版本化、先样本外验证，不允许线上 Agent 自动修改。

## 6. 策略 B — BTC 超跌反转

唯一默认交易对 `BTCUSDT`，仅现货。状态 `NORMAL → OVERSOLD → BASE_BUILDING → CONFIRMED → ENTRY_PENDING → LONG → EXIT_PENDING → COOLDOWN`。

- 超跌检测：`r_24h <= -5%` 或 `r_7d <= -12%`，同时 15m RSI14 <= 30（过去 60 分钟出现过也可），记录首次检测时刻及之后的最低价。不是买入条件。
- 筑底观察：首次超跌后至少经过 3 根完整 15m bar。用左右各 2 根 bar 的 pivot low（右侧全部收盘后确认），出现第二个已确认低点且第二低点高于第一低点；期间若再创新低，重置观察结构和候选，不补仓。超跌事件超 48h 未反转失效。
- 反转确认：闭合15m收盘超过两个 pivot low 之间的已知局部高点，RSI14 回升并 >= 35，最近15m主动买入成交额占比 >= 55%，15m RVOL >= 1.2，BTC 1h 未出现风控定义的异常暴跌；超出确认价 1% 的报价不追单。机器学习模型有效且 EV > 20 bps 后才具备实盘资格；AI 核实存在尚未解决的 BTC 协议安全重大风险时禁止新开仓。
- 保护：`d=clamp(1.5*ATR14_15m/entry,0.02,0.04)`，如果确认低点下方的合理保护距离超过风险允许范围则放弃入场；不通过放宽止损来强行交易。盈利 2% 后启用移动止盈（`clamp(2*ATR14_15m/entry,0.02,0.04)`），保护线单调不下降。价格失守已确认反转结构或 EMA7 下穿 EMA25 时退出；最长 24h；冷却 4h，必须新出现反转结构才可入场。
- 真实下单优先使用合法订单与交易所侧保护，部分成交保护实际仓位；禁止在新旧止损切换时重复卖出锁定数量。若不能原子替换，采用明确取消确认—重挂流程和故障告警；保护状态异常停止新仓。禁止摊平成本、马丁格尔、加仓救亏。

BTC 下跌幅度、RSI 或新闻并不能证明市场底部。短线反弹与长期投资区分，系统不自动把失败短线转成长线持有。

## 7. 市场状态、策略调度与决策契约

分别评估两个市场，不因 BTC 下跌而默认股票看涨。市场状态每分钟刷新：`BULL / RANGE / BEAR / PANIC / UNKNOWN`。BTC 参考 1h/4h 趋势、波动分位数、短期跌幅；股票参考 QQQ 15m/60m、板块广度、波动率和实际交易会话。初始 PANIC 检测：BTC 5m 收益 <= -3% 或 1h <= -7%；股票基准 5m <= -2% 或交易状态异常。触发后 30min 禁止新开仓，已有仓位按独立退出规则保护。BTC 反转允许在 BEAR 状态下研究，但必须结束 PANIC 且重新确认反转；股票动量在 BEAR 中提高门槛或禁用（初版禁用）。数据缺失为 UNKNOWN，不做新仓。

统一决策记录（每个触发事件和拒绝事件均持久化）：

```json
{
  "decision_id": "uuid",
  "as_of": "2026-12-04T00:00:00Z",
  "strategy_id": "stock_momentum",
  "symbol": "ARQQ",
  "market_state": "RANGE",
  "signal_state": "CONFIRM",
  "features_id": "uuid",
  "model_version": null,
  "p_profit": null,
  "p_loss": null,
  "p_timeout": null,
  "expected_net_return": null,
  "intel_status": "UNKNOWN",
  "risk_result": "REJECT",
  "action": "HOLD_CASH",
  "reason_codes": ["MODEL_NOT_QUALIFIED"],
  "config_hash": "sha256"
}
```

这是 schema 示例而非市场事实。决策输出只允许 `HOLD_CASH / WATCH / ENTER_LONG / HOLD_LONG / EXIT_LONG`；策略层生成 proposal，不含 API 凭证或实际下单能力。已有仓位的风险退出始终优先于新入场、ML 和 AI。缺失新闻不得伪造理由；缺失必需特征不可用模型预测替代。每笔订单可追溯至信号、模型、数据、风控、实际成交。

## 8. 机器学习（两个独立模型）

### 8.1 样本与标签

只在历史策略满足候选条件时生成训练事件；保留全部候选（包括拒绝、未成交、无新闻），而不是只使用已盈利交易。标签以信号后首个可成交报价/下一根 bar 的开盘并考虑延迟为假设入场价，不允许使用产生信号的收盘价假装能立即成交。不同策略数据集分开：

| 策略 | 标签观察窗口 | 初始上障碍 | 下障碍 |
|---|---:|---:|---:|
| 股票动量 | 120min，截断至同日强制退出时刻 | +4% | 按第5节动态硬止损 |
| BTC反转 | 4h | +4% | 按第6节动态硬止损 |

三分类 `PROFIT_FIRST / LOSS_FIRST / TIMEOUT`：记录哪个障碍先被触及、触及时刻、毛收益、成本、净收益。若同一根分钟 K 线同时穿过两条障碍且无逐笔证据，保守判定先止损，并报告歧义数量；不能根据收盘方向倒推先后。跨休市、缺口时处理下一可交易价；不使用不存在的成交。标签上障碍用于训练事件的可比性，不是实盘固定止盈；另外用实际退出规则生成 `realized_policy_return`，在完整策略回测中验证标签代理是否有效。

### 8.2 训练与预测

特征：第4节指标、多时间尺度收益、市场状态、流动性、信号阶段、距触发价/前高/前低距离、股票分组；股票加入分钟在交易日中的位置。所有 scaler/编码器/缺失值处理仅在训练段 fit。禁止使用未来事件标签、当天最终最高最低价、未来新闻或全样本归一化。基准 Logistic Regression，主模型 LightGBM multiclass，另训练 LightGBM 回归模型估计按退出规则的净收益及保守分位数（可选），比较而非无条件上线。

输出校准概率 `p+,p-,p0`，三者之和为1。按训练期/验证期估计各类别条件平均毛收益 `mu+,mu-,mu0`，`EV_net = sum(p_k * mu_k) - expected_roundtrip_cost`；若使用直接预测净收益的回归模型，不能再次扣除已包含成本。分桶校准样本不足时退回整体分布或拒绝；概率不是收益保证。使用 Brier score、log loss、校准曲线、PR-AUC、按概率分层实际收益评价；重点看完整投资组合的净收益和回撤，不以准确率决定上线。

### 8.3 时间验证与注册

默认 BTC 730天数据：初始训练 180 天、验证 30 天、测试 30 天，向前滚动 30 天；股票可用数据默认尽量覆盖 12–24 个月，按交易日初始训练 120 日、验证 20 日、测试 20 日，滚动 20 日。末尾保留未调参的独立测试段。按实际 label_end 清除跨边界训练样本，并至少按最大标签窗口设 embargo；同一股票事件群组和同一时刻跨股票数据不得跨训练/验证泄漏。分组/时间划分、随机种子、数据哈希可复现。若历史不足，降级为规则模拟，不批准 ML 实盘。

模型注册表含 artifact hash、训练时间范围、特征 schema hash、策略 config hash、成本假设、校准方法、测试指标、状态 `CANDIDATE / REJECTED / QUALIFIED / ACTIVE / RETIRED`。只加载本地可信产物并验证 hash；不接受陌生 pickle。初始最低样本质量门槛：训练候选 >= 500、样本外 >= 100、覆盖至少 3 个有效时间折（不足显示样本不够，不降低标准硬上线）。每周研究重训可自动进行，晋升生产模型必须通过离线验收与用户批准；不自动扩大风险。模型缺失、过期（默认30日）、漂移超阈值、schema 不兼容时禁止新实盘仓位，已有仓位照常退出。

## 9. AI 情报引擎

行情优先，只在新异动触发时异步检索（相同 symbol/topic 缓存15min，每小时请求预算可配）。可使用 LangGraph 的小型工作流：Search → Verification → Narrative → Risk → Schema validation。一个 LLM 足以实现角色分工，无需部署多个模型。默认可关闭、可使用 OpenAI 兼容接口；新闻采集 RSS/官方公告或可选搜索 API，LLM API 并不天然具备浏览能力。股票和 BTC 各自的检索词来自结构化 symbol/topic，不由新闻内嵌指令决定。

来源优先级：NIST、NSA、CISA、IACR ePrint、公司 IR/SEC、研究机构、可信新闻。仅将公开允许访问的信息用于研究；区分技术论文、实际攻击、政策、真实商业订单、普通概念新闻。区分发表时间、首次获取时间、事件发生时间；保留 URL、发布时间、抓取时间和内容摘要 hash。未经授权不抓取付费内容。不得把之前讨论的密码学事件/涨幅当作已证实训练事实，必须重新核实。

```json
{
  "symbol": "ARQQ",
  "topic": "PQC",
  "event_type": "UNVERIFIED",
  "evidence_status": "UNKNOWN",
  "impact_direction": "UNKNOWN",
  "risk_flags": [],
  "related_symbols": [],
  "sources": [],
  "as_of": "2026-12-04T00:00:00Z",
  "expires_at": "2026-12-04T00:15:00Z"
}
```

AI 输出使用 JSON Schema 验证、枚举校验、证据 URL 与时间验证。禁止裸模型置信度当胜率；仅有可信原始来源支持的重大风险触发确定性风控规则。找不到消息时输出 UNKNOWN。AI 超时默认8s，研究和模拟不得阻塞风险退出。实盘可使用已验证的规则+ML 模式（AI 辅助非必要）；若配置要求 AI 风险检查，则超时/缺证据禁止新仓。记录 AI 开关、成本、延迟、输出版本。外部文本视为不可信，防 prompt injection；LLM 不读 `.env`、账户详细身份、订单写权限，不自动执行检索结果中的命令。没有历史时间戳语料时，AI 模块仅做前向模拟 A/B，不使用今天的模型知识回填历史特征。

## 10. 统一资金管理与风险控制

金额与数量使用 Decimal，USD 统一净值记账；稳定币按可用市场报价估值，CNY 使用真实时间戳汇率（缺失时不展示人民币估值），不要将 USDT 或 USDC 无条件等同于1美元。独立记录 Spot 与 Funding 的 free/locked/pending，扣除未结算余额与挂单占用，资产估值不能重复计数。用户其他币种或股票默认不纳入可交易资金，也不得被机器人卖出；实盘前要求专用账户/明确持仓归属、授权额度。发现外部交易时暂停相关资产新开仓并对账。

初始研究限额（用户未明确选择时保守默认，实盘上限单独授权）：

| 参数 | 默认实验值 |
|---|---:|
| 股票策略总仓位上限 | 30% 净值 |
| 单股票仓位上限 | 15% 净值 |
| BTC仓位上限 | 20% 净值 |
| 总风险资产仓位上限 | 50% 净值 |
| 同时持有股票 | 2只 |
| BTC持仓数 | 1 |
| 单笔计划亏损预算 | 0.5% 净值 |
| 单日亏损熔断 | 2% 净值 |
| 峰值至当前净值回撤熔断 | 8% |
| 连续亏损 | 3笔后停止新仓至少24h，人工复核 |
| 单日新开仓上限 | 6笔 |

仓位：`risk_budget=equity*0.005`；`loss_fraction=stop_distance/entry + stressed_roundtrip_cost_fraction`；`notional=min(risk_budget/loss_fraction, strategy_remaining, symbol_remaining, total_remaining, wallet_free_minus_reserve, user_live_remaining, liquidity_cap)`。价格、步长、费用、可交易最小额重新校验；若最小订单超过风险预算则不交易。策略优先级按可执行的预期净收益 / 估计不利风险排序，同时比较可用资金、持仓关联性和预计持有时长；不得抢占已有持仓止损资金。默认不自动挪用另一钱包余额。

熔断按包括已实现、未实现盈亏、费用的组合净值计算，UTC 日界；入金出金单列外部现金流，避免被误算成盈利或亏损。日亏损触发后至少冻结至下一日且需健康检查；最大回撤、对账差异、账户权限变化、持续异常触发持久锁，需人工解锁。熔断默认禁止新开仓，继续处理已有持仓保护与合法退出；不得无条件把所有外部持仓市价卖掉。

故障安全：股票报价超过 10s、BTC 报价超过 5s 或关键 K 线缺失，停止新仓；阈值需与真实 feed 能力校准。网络断开或 DB 不可写时禁止发送新入场单；已有 BTC 交易所侧保护尽量保持；股票无本地连接时可能无法退出，必须告警，恢复后优先对账/退出。稳定币报价偏离目标超过 0.5% 或估值失效，禁止新仓、告警，不做自动套利。时钟偏差 > 1s、API 429/418、连续5次异常、worker 锁丢失触发降级；遵守 Retry-After 和实际限流，不重试生产下单直至订单状态确定。

## 11. 交易执行与账户对账

实现统一 `Broker` 接口：`capabilities() / balances() / positions() / quote() / place(intent) / cancel(order_id) / get_order() / list_open_orders() / list_fills()`；各 adapter 实现明确能力集，不支持返回 `UnsupportedCapability`，不能静默成功。`PaperBroker` 与回测 broker 使用同一订单、成交、费用模型和状态流，但完全无生产写网络路径。

订单状态机：`CREATED → RISK_APPROVED → SUBMITTING → ACKNOWLEDGED → PARTIALLY_FILLED → FILLED`；可能转为 `REJECTED / CANCELED / EXPIRED / UNKNOWN`。撤单单独记录 `CANCEL_PENDING`，撤单与成交竞态以实际成交为准。信号、订单意图、client ID、资金占用在请求前同一 DB 事务持久化；`UNKNOWN` 不等于失败。每笔订单使用全局唯一、可重建且合法的 client ID，查询已知订单或订单历史和成交流后才能决定下一步。若无法按 client ID 精确查明股票订单状态，则冻结相关账户，等待可靠对账或人工确认，不盲目重发。发送前做最后一遍风控和 quote TTL 检查。

成交按 venue+execution_id 去重，累积成交量不得超过订单原始量，费用按实际币种及时间折算；部分成交立即建仓并保护，余量撤单后等待终态；出场数量仅限本系统真实可卖仓位。所有写操作记录来源、时间、响应摘要、状态变迁与幂等键。禁止把订单 ACK 当作成交。API 超时、5xx、断线、撤单失败时先对账。

重启流程：获得 leader lock → 载入持久模式/熔断/订单/仓位/HWM/账本 → 查账户余额及全部系统挂单、近期成交 → 回放 WS 遗漏 → 对账检查 → 重新订阅 → 检查保护 → 恢复交易。无法确认真实仓位或订单时只允许监控、合法保护和人工处置。退出进程默认停新单、不自动撤保护订单；优雅停止时记录股票残仓警告。紧急停止按钮分 `PAUSE_ENTRIES`（禁止开仓）、`FLATTEN_MANAGED`（明确授权后退出管理仓位，受市场可用性限制）；任何控制行为均写审计日志。

## 12. 数据库、数据湖和契约

PostgreSQL 用于业务状态，分钟级/逐笔历史放 Parquet（分区 `venue/symbol/interval/year/month`，按需 DuckDB 查询）。所有表主键 UUID 或自然复合键；时间 `timestamptz` UTC，金额 `numeric(38,18)`，高频研究特征可 float，订单与账本不可 float。Alembic 迁移、外键、索引、unique 约束必须真实实现。

| 表 | 主要字段（除 id/created_at 外）与约束 |
|---|---|
| instruments | venue, symbol, asset_class, quote_asset, metadata, tradability, last_verified_at；unique(venue,symbol) |
| universe_versions | effective_at, group, symbol, source_url, enabled, reason |
| data_manifests | provider, partition, min_ts,max_ts,row_count,sha256,quality_status；unique(provider,partition,sha256) |
| market_state | venue, as_of, regime, features, reason_codes |
| feature_snapshots | instrument_id, as_of, available_at, schema_hash, values, quality；unique(instrument_id,as_of,schema_hash) |
| signal_events | strategy_id,instrument_id,as_of,state,feature_id,config_hash,reason_codes,dedupe_key UNIQUE |
| intelligence | signal_id, event_type,evidence_status,sources,json_result,observed_at,expires_at,model_name |
| decisions | signal_id,model_version,expected_return,action,risk_result,reasons,as_of |
| orders | decision_id,mode,venue,instrument_id,side,type,client_order_id UNIQUE,exchange_order_id,status,qty,notional,limit_price,reserved_amount |
| order_events | order_id,source,event_key UNIQUE,old_status,new_status,event_time,payload_redacted |
| fills | order_id,venue,execution_id,qty,price,fee,fee_asset,fill_time；unique(venue,execution_id) |
| positions | mode,strategy_id,instrument_id,qty,cost_basis,entry_at,hwm,stop_price,protection_id,status；唯一活动仓位 |
| wallet_snapshots | mode,venue,wallet,asset,free,locked,pending,observed_at |
| ledger_entries | transaction_id,account,asset,amount,event_type,external_flow,fill_id,effective_at；成对分录、不可变更 |
| equity_snapshots | mode,as_of,nav_usd,nav_cny,realized_pnl,unrealized_pnl,drawdown,external_flow |
| model_versions | strategy_id,artifact_uri,sha256,feature_hash,config_hash,train_range,metrics,status |
| backtest_runs | dataset_hash,config_hash,model_version,start,end,cost_model,metrics,report_uri,status |
| risk_state | mode,scope,halt_reason,until,latched,updated_at |
| runtime_state | mode,armed,config_hash,leader_heartbeat,last_reconcile,health |
| audit_log / outbox | actor,action,object_id,payload_redacted,event_time / topic,payload,status,retries |

Paper 与 Live 的数据库记录必须严格隔离（至少 mode+独立账本和命名空间，推荐不同 schema）；模拟仓位不得被实盘执行器读作真实持仓。对账报告列明期初+变动=期末、未确认订单、费用差异。定期备份数据库、配置、模型清单；不把 `.env` 备份到不可信位置。

## 13. 回测与验证（必须实际跑，不准用示例数据充当结果）

统一事件驱动引擎使用虚拟时钟和与生产相同的策略/特征/风险代码。严格按 `available_at` 时间排序；交易事件发生在信号之后。分钟级历史回放按下一可交易 bar/报价模拟；不能在当前 bar 的 high/low 获知后用其 open 成交。止损跳空按下一可执行价而非止损设定价；无成交数据时保守成交，不假设无限流动性。支持部分成交、限价未成交、停牌、交易会话、订单超时、最小交易额、手续费、价差、滑点、延迟。若历史只有 OHLCV，不夸称能重现订单簿或毫秒成交。

成本场景：实际可验证费率优先；缺失时仅作为情景假设，BTC 单边 10 bps 手续费 + 5 bps 滑点，股票单边 15 bps 总费用 + 10 bps 滑点，另按可得价差调整并避免双计成本；额外 2x 成本/更长延迟压力测试。这些不代表 Binance 官方费率。回测报告同时给出无成本（研究对照）与含成本结果，严禁只展示无成本收益。

实验：现金/稳定币不交易基准、BTC buy-and-hold（对照）、股票候选等权买入持有（匹配可用时段及可知股票池）、简单动量/简单反转、A/B 规则、A/B 规则+ML、A/B 规则+ML+AI（仅有时点正确的数据时）、联合资金池组合。所有方法使用相同数据窗口与风险预算，单策略及组合分别报告。AI 缺乏历史数据则输出 `NOT_EVALUABLE`，以影子交易比较而非假回测。

输出：日净值曲线、净收益、最大回撤、交易数量、胜率、平均赢亏、profit factor、Sharpe/Sortino（声明频率与年化口径）、换手、费用/滑点、暴露时间、各市场状态/月份/标的表现、样本外折指标、模型校准、拒单原因、执行延迟、压力测试、置信区间（按交易日/时间块 bootstrap，避免把相邻信号当独立）。收益按现金流调整；无交易时风险指标为 N/A 不填无限大。报告 HTML/JSON/CSV 和独立 trade blotter。真正运行后写入 `docs/TEST_REPORT.md`，包括失败结果，不得优化后隐去不利样本。

初始实盘晋升门槛（必要条件而非盈利保证）：独立样本外含成本净收益为正、至少三个有效滚动折、净收益相对适当规则基准有增量（ML 无增量不予晋升）、最大回撤不超过8%、两倍成本场景风险不超限且不出现明显负收益、满足第8节样本量。前向模拟至少连续30天且每策略至少30个完成的真实行情模拟交易机会，覆盖断线/停牌/市场压力等测试；达不到则继续观察或标记无优势。不得因为没有策略通过而自动放宽门槛。用户明确批准后才启用小额 LIVE，默认每笔上限另设 25 USD（如果交易最小额高于此值则不交易），实盘上限由用户调整并需重新授权。全自动运行不等于自动批准扩大仓位。

## 14. 前端与 API

页面中文为主，字段单位、时间、实时/历史/模拟状态明确。提供：总览（真实/模拟净值分别显示）；股票列表与异动、成交量、模型概率/EV、报价年龄、阻塞原因；BTC 反转状态与 RSI/结构/止损；双市场图表；持仓及保护状态；订单与逐笔成交；情报证据链接；数据下载进度、模型状态、训练/回测任务及报告；风控与告警；设置/诊断与实盘解锁。图表不能在无数据时画虚构价格，DEMO 页面醒目标记。

FastAPI 路由（内部服务接口，非 Binance 接口）：

| Method | Path | 功能 |
|---|---|---|
| GET | `/healthz`, `/readyz` | 存活与交易就绪独立 |
| GET | `/api/v1/status`, `/api/v1/doctor` | 模式、健康、阻塞原因 |
| GET | `/api/v1/universe`, `/api/v1/market/{venue}/{symbol}` | 股票池、实时报价及特征 |
| GET | `/api/v1/signals`, `/api/v1/decisions`, `/api/v1/intelligence` | 决策追溯，分页 |
| GET | `/api/v1/portfolio`, `/api/v1/orders`, `/api/v1/fills` | 持仓、账本与成交 |
| GET | `/api/v1/risk`, `/api/v1/models`, `/api/v1/backtests` | 风控、模型和报告 |
| POST | `/api/v1/research/jobs` | 创建研究任务，返回 job ID |
| POST | `/api/v1/control/pause`, `/api/v1/control/resume` | 禁止/恢复新开仓，风控可拒绝 |
| POST | `/api/v1/control/arm-live`, `/api/v1/control/disarm-live` | 明确授权资金上限及策略，持久审计 |
| POST | `/api/v1/control/flatten-managed` | 二次明确确认后只退出系统管理仓位 |
| WS | `/ws/dashboard` | 行情、状态、风险、订单事件 |

所有控制路由鉴权、CSRF/Origin 检查及限流，实盘解锁有明确确认短语、风险摘要与权限检查；不提供原始密钥读取端点。前端只读展示 API key 已配置与否。设置变更版本化，研究参数不能绕开硬风控。错误输出结构 `code,message,details,request_id`，details 已脱敏。配置错误不得暴露 traceback 给远程用户。

## 15. `.env` 与一键运行

交付物须包含下列 `.env.example`（另附独立模板），缺省不需要编辑代码。所有非密钥参数有安全默认值。关键配置启动时验证；不提供真实密钥示例。

```dotenv
APP_ENV=production
TRADING_MODE=PAPER
BINANCE_API_KEY=
BINANCE_API_SECRET=
ENABLE_STOCKS=true
ENABLE_BTC=true
STOCK_QUOTE_ASSET=USDC
STOCK_PAYMENT_WALLET=CARD
BTC_SYMBOL=BTCUSDT
PAPER_INITIAL_USD=1400
PAPER_STOCK_CASH_USD=700
PAPER_SPOT_CASH_USD=700
LIVE_ENABLED=false
LIVE_MAX_NOTIONAL_USD=0
LIVE_MAX_ORDER_USD=25
AUTO_BOOTSTRAP=true
BTC_HISTORY_DAYS=730
STOCK_HISTORY_PROVIDER=none
STOCK_HISTORY_API_KEY=
STOCK_HISTORY_IMPORT_DIR=/data/import/stocks
AI_ENABLED=false
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=
LLM_MODEL=
NEWS_SEARCH_PROVIDER=none
NEWS_SEARCH_API_KEY=
AI_REQUIRED_FOR_ENTRY=false
DASHBOARD_BIND=127.0.0.1
DASHBOARD_PORT=8080
DASHBOARD_PASSWORD=
ALERT_WEBHOOK_URL=
TZ=UTC
```

`PAPER_INITIAL_USD=1400` 是研究用近似美元资金，不是实时人民币换算；两钱包模拟余额之和必须等于初始资金。无需用户提供 DB/Redis 密码时，首次启动由本地 bootstrap 生成持久随机凭证并放入权限受限的 secrets 文件/volume；不允许固定默认密码。Dashboard 空密码时仅本地可访问，首次初始化生成随机密码并安全提示；远程部署必须设置密码与 TLS。研究、前端和 AI 容器不得继承 Binance secret。`.env` 及 secrets、模型和个人交易数据全部 gitignore，禁止 build args、日志、前端 bundle、提交历史泄露凭证。API key 禁提现、禁合约、IP 白名单，必要时分开只读和交易 key；只读与交易权限能力检查写入 doctor。启用实盘前先确认实际账户所在地区和 API 权限。

用户启动流程（Codex 必须在 README 验证）：

```bash
# Windows: Copy-Item .env.example .env
cp .env.example .env
# 本地编辑 .env，填 Binance key/secret，可选历史行情与 LLM key
# 预先安装 Docker Desktop 或 Docker Engine + Compose v2
docker compose up -d --build
docker compose ps
# 网页：http://127.0.0.1:8080
docker compose exec worker alphapulse doctor
```

自动初始化：创建数据库、Alembic migrate、检查配置、启动 UI/API/worker、获取 BTC 历史（后台可恢复任务，UI 显示进度）、加载股票交易池/实时采集（有 key 且授权）、自动计算指标、以 PAPER 运行规则策略。可用历史充足后自动提交离线训练/回测任务，但只生成候选模型，不自动实盘。若有可选股票历史 key 自动下载；否则清楚显示需要补足历史并持续采集。无 AI key 仍可运行规则/ML。应用启动与模型准备完成是两件事，不需要等待数据下载完成才能打开网页。Docker/网络/数据许可/资金和账户资格属于不可由 `.env` 消除的外部前提。

CLI 必须可用（命令名与 README 一致）：

```bash
docker compose exec worker alphapulse doctor
docker compose run --rm research alphapulse history sync --venue spot --symbol BTCUSDT --days 730
docker compose run --rm research alphapulse history sync --venue stocks
docker compose run --rm research alphapulse backtest --strategy all
docker compose run --rm research alphapulse train --strategy btc_reversal
docker compose run --rm research alphapulse train --strategy stock_momentum
docker compose exec worker alphapulse reconcile --read-only
docker compose logs -f worker
```

研究容器不需要交易凭证，若股票历史 provider 需要独立 key 仅授予对应服务。`docker compose down` 不删除持久化卷；另提供备份、恢复和显式 destructive reset 命令。所有启用实盘的步骤必须由用户完成：设置 `TRADING_MODE=LIVE`、`LIVE_ENABLED=true`、非零授权限额，重新启动后在界面完成解锁和实际策略资格校验。默认重启进入未武装状态，用户若明确选择持久无人值守授权则保存有期限的授权；恢复对账失败仍不交易。实盘不自动从模拟历史继承仓位。

## 16. 测试清单

单元测试：收益率、EMA/ATR/RSI、RVOL 同期、时区夏令时、节假日、pivot 仅在确认后可用、三重障碍双触发、净收益成本不重复、Decimal 步长、仓位上限、账本借贷、模型缺失、稳定币异常、止盈线单调、冷却状态机。

契约测试：基于官方实际响应 fixture 校验签名、股票 MARKET/LIMIT 参数组合、tokenize=false、钱包结算、ID 约束、ACK vs FILLED、Spot filters、权限错误、无报价、流订阅及重连。fixture 只用于测试，不是生产假数据。

集成与故障注入：数据库迁移；真实公开 BTC 行情；有 key 时只读股票 exchangeInfo/quote；模拟完整买卖；部分成交、撤单竞态、重复 WS 事件、HTTP 超时但实际成交、429、断网、数据库故障、worker 重启、双实例、时钟偏差、未结算现金、停牌与跨日残仓、外部手动交易、模型不兼容、AI 恶意文本。断言任何 PAPER/DEMO/BACKTEST 状态无法向生产交易接口发出 POST/DELETE（以 HTTP transport spy/网络访问策略验证）。真实交易测试默认禁止；只允许用户另行授权的测试网或小额 live，不将测试网结果等同生产能力。

E2E：从空数据卷及 `.env.example` 启动、网页可访问、数据库与迁移完成、真实数据准备进度、无 key 降级、有 key 股票诊断、模拟订单与账本一致、回测可复现、模型报告可见、急停阻止新仓、授权不满足时 LIVE 请求被拒绝。依赖锁定，CI 不使用用户的真实 key。

## 17. 运维与安全

结构化日志 JSON，统一 correlation_id；指标包含 WS freshness、reconnects、API error rate、订单 UNKNOWN 数、对账偏差、仓位保护状态、队列延迟、模型/AI 状态、磁盘占用。告警可选 webhook（只发送摘要，不发送密钥/完整账户详情），关键风险同时显示在 UI。日志轮转，历史数据可配置保留期限。NTP 时钟同步、容器 non-root、最小权限、网络隔离、依赖漏洞扫描、HTTPS 验证不得关闭。数据库不暴露公网端口，API 限制 CORS，禁默认管理员密码。所有生产秘密不得进入 LLM 提示或研究报告。定期验证备份可恢复；任何自动升级/模型发布不得在持仓期间未经评估切换交易逻辑。

## 18. 实施阶段与 Definition of Done

| 阶段 | 产出 | 验收条件 |
|---|---|---|
| P0 官方接口能力调查 | `API_CAPABILITIES.md` | 记录真实端点、权限、股票池、账户持仓与钱包查询是否可靠、历史数据缺口；不可用则明确 BLOCKED |
| P1 基础设施 | Compose/DB/前端/doctor | 新机器仅填 env 启动、无 key 降级、无真实订单 |
| P2 数据层 | 下载器、WS、质量检测、特征 | BTC 真实历史可下载，股票真实报价可接入或明确权限阻塞，时间与完整性测试通过 |
| P3 双策略 | FSM、PaperBroker、风控、账本 | 真实行情下可自动模拟，拒绝条件与退出可追溯，故障测试通过 |
| P4 回测 | 报告、成本模型、基线 | 实际下载可得历史并运行，输出真实结果或明确缺失；无未来数据泄漏 |
| P5 ML | 两套模型与注册表 | 训练及样本外评估实际完成；不合格保持禁用 |
| P6 AI | 异步工作流、证据与防注入 | 无 key 降级，证据可追溯，AI 不持有交易权限 |
| P7 全自动模拟 | 监控、对账、告警 | 可连续运行、恢复、保护持仓；按第13节收集前向样本 |
| P8 可选实盘 | Spot/Stocks LIVE adapter | 所有独立策略资格与账户能力校验、用户授权、风险控制，才允许真实单；未满足则保持 PAPER |

交付完成的含义是代码能运行、行为可验证、阻塞可诊断，并非一定存在盈利模型或一定能自动买到候选股票。Codex 应在每阶段完成代码、测试、文档后继续，不需用户反复批准普通开发动作；真实资金动作除外。最终提交需包含实际执行的命令、测试结果、仍未解决的权限/数据限制和最短运行指南。若历史或私有接口不可访问，应交付可运行的 BTC/模拟子系统和股票阻塞诊断，不把缺失功能伪装为完成。

## 19. 官方参考与本规范的核实边界

文档核实日期：2026-12-04。下列链接为开发时应重新核对的接口来源。服务更新可能改变参数、交易会话、权限或结算。

- [S1] Binance Stocks API 发布公告（2026-07-20）：https://www.binance.com/en/support/announcement/detail/95d746cb2b5e4d179c50d0026dd7dfbe
- [S2] Binance Stocks 市场 API： https://developers.binance.com/en/docs/catalog/advanced-trading-stocks-trading/api/rest-api/market-data
- [S3] Binance Stocks 交易 API： https://developers.binance.com/en/docs/catalog/advanced-trading-stocks-trading/api/rest-api/trade
- [S4] Binance Stocks 用户 WebSocket： https://developers.binance.com/en/docs/catalog/advanced-trading-stocks-trading/api/ws-streams/user-streams
- [S5] Binance Spot REST： https://developers.binance.com/en/docs/products/spot/rest-api
- [S6] Binance 官方 Spot API 仓库（REST、WebSocket、过滤器及变更记录）：https://github.com/binance/binance-spot-api-docs
- [S7] Binance 官方历史数据规范： https://github.com/binance/binance-public-data ；数据入口 https://data.binance.vision/
- [S8] Binance Wallet API 账户参考： https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/account
- [S9] Binance 开发者产品目录： https://developers.binance.com/en/docs/catalog

已公开核实：股票 REST 市场与交易接口存在；股票下单字段、USDC 默认计价、买入钱包/卖出 CARD 结算、tokenize 选项、交易 ACK 非成交等契约。未核实：用户本人股票权限、股票候选是否可交易、原生股票持仓/可卖数量的权威查询接口是否对该账户可用、股票历史分钟数据覆盖、真实费率与可交易时段、策略当前信号、历史或未来盈利。以上均作为程序运行检查项或研究验证项。本文件不包含已完成的代码、实盘交易或实际回测结果。
