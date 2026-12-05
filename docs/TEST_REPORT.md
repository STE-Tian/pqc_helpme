# 实际测试与实验报告

日期：2026-12-04。结果来自本机实际执行；没有使用虚构行情或旧系统代码。当前整体交付状态 PARTIAL，不能用于实盘。

## 真实数据

Binance 官方 BTCUSDT 1m，2024-12-04 00:00 UTC 至 2026-12-03 23:59 UTC，共 730 天、1,051,200 行。每个原始 ZIP 通过官方 CHECKSUM SHA256 校验；2025 年起微秒转毫秒。最初月归档未发布造成 30 天缺口，随后使用每日归档补齐。最终重复时间戳 0、分钟缺口 0、非法 OHLC 行 0。原始文件在 data/raw，归一化文件在 data/normalized，校验清单 data/history_progress.json。

## 回测

本金 1400 个美元稳定币账面单位，其中 BTC 钱包限额 700，单 BTC 仓位不超过组合20%；不把 USDT 历史价格无条件声明为美元等值。严格在信号 available_at 后的分钟执行。容量按上一分钟成交额估计，未使用当前分钟完整成交量决定开盘成交；止损使用上一保护线，同根双触发按不利情况处理。没有历史订单簿/价差，不能称逐笔精确回放。

| 策略/场景 | 净收益 | 最大回撤 | 完成交易 | 手续费 |
|---|---:|---:|---:|---:|
| btc_reversal / 手续费0bps / 滑点0bps | -0.5750% | -0.5750% | 5 | 0.000000 |
| btc_reversal / 手续费10bps / 滑点5bps | -0.5352% | -0.5352% | 3 | 1.605429 |
| btc_reversal / 手续费20bps / 滑点10bps | -0.7171% | -0.7171% | 3 | 3.203481 |
| simple_reversal / 手续费10bps / 滑点5bps | -0.1440% | -0.1440% | 3 | 1.612217 |
| simple_momentum / 手续费10bps / 滑点5bps | -0.0326% | -0.7465% | 4 | 2.155313 |

成本是假设，不是 Binance 实际费率。压力场景双倍手续费/滑点并增加1分钟延迟。连续三次亏损后停止开仓且不自动人工复核；因此完成交易很少，不能据低回撤判断策略安全或获利。无成本和含成本会走不同风险状态路径，不能把两者净收益差解释为纯手续费影响。所有不利结果均保留。日净值、交易明细、JSON、HTML 和时间块 bootstrap 结果在 data/reports。

股票历史未提供，返回 BLOCKED。AI 历史时点语料未提供，NOT_EVALUABLE。联合组合和完整 ML 策略回测未完成，不能用这组结果声称满足 P4 全部验收。

## 机器学习

BTC 三重障碍实际生成214个候选：PROFIT_FIRST 5、LOSS_FIRST 21、TIMEOUT 188。诊断拟合使用128条训练、43条尾段测试；LightGBM 分类、Logistic Regression 和 LightGBM 净收益回归均实际执行。LightGBM log loss 0.2097409116，Logistic 0.2103574242，收益回归 MAE 0.0061594634。该样本不足500训练/100样本外/3滚动折；类别严重不均衡，诊断分数不代表合格模型。注册状态 REJECTED，未晋升、未交易。正式校准/三折测试未完成。股票训练缺数据，明确 BLOCKED/REJECTED。

## 软件验证

- `uv run pytest -q`：30 passed，包括18组非LIVE生产写拦截、授权缺失拦截、股票订单字段互斥、Decimal风控、模拟账本配平与幂等、429无盲重试、闭合窗口前缀不变、双障碍先损、美国夏令时/节假日/提前收盘、鉴权/CSRF/Origin/解锁拒绝。
- 发现并修复交易日历传入时区日期不兼容，修复后30项全部通过。
- `npm ci` / `npm run build`：TypeScript和Vite构建通过。
- `npm audit`：升级Vite到6.4.6后0个已知漏洞。
- Python审计先发现20条漏洞，升级FastAPI/Starlette/PyArrow/LangGraph/pytest，最终扫描0个已知漏洞，见 python-audit.json；这不等于全面安全审计。
- Docker真实启动PostgreSQL、Redis、migrate、API、worker、scheduler、UI。数据库迁移版本0001；实际第二实例获取leader锁失败，见 container-integration.json。
- 用 Python subprocess 独立采集真实退出码，compose、train、pytest 均为0，见 command-exit-codes.json。训练中保留 SciPy 对旧 iprint 求解器选项的 OptimizeWarning；模型仍完成拟合，未将该警告隐藏为无警告运行。
- 浏览器访问7个页面，未出现页面脚本错误；真实报价源为Binance public REST；arm-live返回409，live_armed=false。见 e2e-result.json、dashboard.png。
- Docker Hub初次Node/Nginx拉取失败，Debian npm依赖下载亦遇502。最终使用已验证SHA256的官方Node发行包进行React构建，Python本地代理服务UI，未关闭TLS验证。

## 未通过和未执行

未发送任何真实订单、订单测试、兑换或划转。未进行账户私有权限验证、交易所保护订单生命周期验收、完整故障注入、备份恢复、30天前向模拟。当前LIVE不是完整可用功能，固定拒绝解锁。完整差距见 DELIVERY_STATUS.md；不能归因于用户凭证来掩盖内部未完成项。

## 实际命令

```sh
uv sync --frozen
uv run alphapulse doctor
uv run alphapulse history sync --days 730 --end 2026-12-03
uv run alphapulse backtest --strategy all
uv run alphapulse train --strategy btc_reversal
uv run alphapulse train --strategy stock_momentum
uv run alphapulse backtest --strategy stock_momentum
uv run pytest -q
npm ci
npm run build
npm audit
docker compose config --quiet
docker compose up -d --build
```
