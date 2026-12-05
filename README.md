# AlphaPulse AI

从空目录独立实现的真实行情研究与 PAPER 交易系统。没有使用旧量化系统代码。**当前为开发交付版，并未完成规范全部 Definition of Done，不得用于真实资金。** 具体差距见 `docs/DELIVERY_STATUS.md`，不以安全阻塞掩盖未完成工程。

已可执行：Binance 公开行情与校验和历史下载、BTC 结构反转研究、真实分钟回测、成本压力实验、诊断性 LightGBM/Logistic 训练、独立模拟账本、中文 React 控制台、PostgreSQL 迁移、单 worker 锁及 Docker 编排。股票历史不足与原生持仓权限明确阻塞。所有模式默认 PAPER；LIVE 解锁拒绝，不会仅因填写密钥而交易。

## 一键启动

先安装 Docker Desktop/Engine + Compose v2。当前目录执行：

```powershell
Copy-Item .env.example .env
# 可选填写公开/只读接口使用的 Binance key。无 key 也能运行 BTC PAPER。
docker compose up -d --build
docker compose ps
```

Linux/macOS 用 `cp .env.example .env`，也可执行 `sh scripts/start.sh`；Windows 可执行 `./scripts/start.ps1`。

打开 <http://127.0.0.1:8080>。用户名可填 `local`；若 `.env` 没设置 DASHBOARD_PASSWORD，请只在自己终端运行以下命令读取首次随机生成的密码，勿转发日志：

```sh
docker compose exec api cat /data/dashboard.secret
```

数据下载与模型研究不影响页面启动。缺数据时显示等待，不生成演示价格。首次自动下载约 730 天 BTC 分钟数据；官方月档未发布时退回日档。网络中断保留已校验文件，重跑可续传。构建需访问 Docker Hub、Debian 与 Python/npm 镜像源。

## 命令

```sh
docker compose exec worker alphapulse doctor
docker compose run --rm research alphapulse history sync --venue spot --symbol BTCUSDT --days 730
docker compose run --rm research alphapulse history sync --venue stocks
docker compose run --rm research alphapulse backtest --strategy all
docker compose run --rm research alphapulse backtest --strategy stock_momentum
docker compose run --rm research alphapulse train --strategy btc_reversal
docker compose run --rm research alphapulse train --strategy stock_momentum
docker compose exec worker alphapulse reconcile --read-only
docker compose logs -f worker
docker compose down
```

`down` 保留命名卷。勿运行 `down -v`，除非明确希望删除本项目数据。`research` 与 `scheduler` 无交易密钥；API/UI 也不继承 Binance secret。初始化容器生成随机数据库/Redis 凭据，数据库无宿主机端口。

## 本地开发与验证

Python 3.12，Node >=18，uv：

```sh
uv sync --frozen
uv run pytest -q
uv run alphapulse history sync --days 730 --end 2026-12-03
uv run alphapulse backtest --strategy all
uv run alphapulse train --strategy btc_reversal
cd frontend
npm ci
npm run build
npm audit
```

本地研究可使用 SQLite，生产 worker 强制 PostgreSQL advisory lock。开发 SQLite 文件与 Docker 数据卷相互独立。真实实验在 `data/reports/`，模型诊断在 `data/models/`，完整数据校验在 `data/quality.json`；Markdown 汇总见 `docs/TEST_REPORT.md`。

## 股票导入

在 `/data/import/stocks` 放有使用许可的 CSV/Parquet。字段：symbol、open_time（UTC 毫秒）、available_at（UTC 毫秒）、open/high/low/close、base_volume、source。必须包含 QQQ、明确复权口径，不能把 quote 更新数当成交量。无文件时 stocks 命令返回 BLOCKED。`STOCK_HISTORY_PROVIDER` 外部供应商自动下载尚未实现；当前仅支持文件导入。

## 实盘状态

**当前版本不提供可完成解锁的实盘通路。** 有持久意图、幂等键、查询/撤单的 OMS 基础实现及 transport gate，但保护订单生命周期、全面账本对账、故障恢复、资格审计仍未验收。界面的 arm-live 返回 409。即使更改 `.env` 为 LIVE，也不会运行实盘买卖。只有后续工程与策略资格全部验收、30 天前向样本满足要求并获得用户明确授权后，才可开放该功能。
