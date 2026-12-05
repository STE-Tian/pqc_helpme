import hashlib, json, math
from decimal import Decimal as D
from pathlib import Path
import numpy as np
import pandas as pd
from ..market.features import features
from ..strategies.btc_reversal import BTCReversal
from ..risk.gate import RiskState,size

def run(frame, fee_bps=10, slip_bps=5, name="btc_reversal", delay=1):
    f=features(frame); bars=frame.to_pandas(); strategy=BTCReversal()
    events={int(x["available_at"]):x for x in f.to_dict("records")}
    cash=D("1400"); wallet=D("700"); qty=D(0); entry=D(0); stop=D(0); hwm=D(0)
    fee=D(str(fee_bps))/10000; slip=D(str(slip_bps))/10000
    risk=RiskState(); trades=[]; curve=[]; candidates=[]; pending=None; last=None; entry_at=0; fees=D(0); entry_fee=D(0); held=0; rejects={}; entry_cost=D(0)
    previous_quote_volume=0
    for row in bars.itertuples(index=False):
        t=int(row.open_time); day=pd.Timestamp(t,unit="ms",tz="UTC").strftime("%Y-%m-%d")
        # The signal is available at this bar's OPEN, never its predecessor's open.
        if t in events:
            last=events[t]
            if not qty:
                signal=strategy.step(last)
                if name=="simple_reversal": signal=last["rsi"]<30 and last["valid"] and math.isfinite(last["r7d"])
                if name=="simple_momentum": signal=last["ema7"]>last["ema25"] and last["r1h"]>.01 and last["valid"] and math.isfinite(last["r7d"])
                if signal:
                    candidates.append({**last,"signal_time":t})
                    reasons=risk.check(cash,day)
                    if not reasons and pending is None: pending=t+(delay-1)*60000
                    else:
                        for r in reasons: rejects[r]=rejects.get(r,0)+1
        if pending is not None and t>=pending and qty==0 and last is not None:
            p=D(str(row.open))*(1+slip)
            if p>D(str(last["close"]))*D("1.01"):
                rejects["NO_CHASE"]=rejects.get("NO_CHASE",0)+1; pending=None; strategy.state="NORMAL"
            else:
                distance=max(D(".02"),min(D(".04"),D(str(1.5*last["atr"]))/p))
                budget=size(cash,distance,wallet,liquidity=D(str(previous_quote_volume))*D(".001"))
                if budget>=D("5"):
                    qty=(budget/p).quantize(D(".00001"),rounding="ROUND_DOWN")
                    entry=p; entry_cost=qty*p; entry_fee=entry_cost*fee; cash-=entry_cost+entry_fee; wallet-=entry_cost+entry_fee
                    fees+=entry_fee; stop=p*(1-distance); hwm=p; entry_at=t; risk.daily_entries+=1; strategy.entered()
                pending=None
        exit_price=None; reason=None
        if qty:
            held+=1
            # Previous stop only; high of this bar cannot retrospectively tighten its stop.
            if D(str(row.low))<=stop:
                exit_price=min(D(str(row.open)),stop)*(1-slip); reason="STOP"
            elif t-entry_at>=86400000 or (t>entry_at and last and last["ema7"]<last["ema25"]):
                exit_price=D(str(row.open))*(1-slip); reason="TIME_OR_EMA"
            hwm=max(hwm,D(str(row.high)))
            if hwm>=entry*D("1.02"):
                trail=max(D(".02"),min(D(".04"),D(str(2*last["atr"]))/entry))
                stop=max(stop,hwm*(1-trail))
        if exit_price is not None:
            proceeds=qty*exit_price; exit_fee=proceeds*fee; pnl=proceeds-exit_fee-entry_cost-entry_fee
            cash+=proceeds-exit_fee; wallet+=proceeds-exit_fee; fees+=exit_fee
            trades.append(dict(entry_at=entry_at,exit_at=t,qty=float(qty),entry=float(entry),exit=float(exit_price),pnl=float(pnl),fees=float(entry_fee+exit_fee),reason=reason))
            risk.consecutive_losses=risk.consecutive_losses+1 if pnl<0 else 0
            qty=D(0); strategy.exited(t)
        nav=cash+qty*D(str(row.close)); risk.check(nav,day)
        if not curve or curve[-1]["day"]!=day: curve.append(dict(day=day,nav=float(nav)))
        else: curve[-1]["nav"]=float(nav)
        previous_quote_volume=row.quote_volume
    nav=float(cash+qty*D(str(bars.iloc[-1].close)))
    daily=pd.DataFrame(curve); returns=daily.nav.pct_change().dropna(); pnl=np.array([x["pnl"] for x in trades])
    std=returns.std(); downside=returns[returns<0].std()
    metrics=dict(strategy=name,initial_nav=1400,final_nav=nav,net_return=nav/1400-1,max_drawdown=float((daily.nav/daily.nav.cummax()-1).min()),trades=len(trades),win_rate=float((pnl>0).mean()) if len(pnl) else None,profit_factor=float(pnl[pnl>0].sum()/-pnl[pnl<0].sum()) if (pnl<0).any() else None,sharpe=float(returns.mean()/std*np.sqrt(365)) if len(trades) and std>0 else None,sortino=float(returns.mean()/downside*np.sqrt(365)) if len(trades) and downside>0 else None,fees=float(fees),exposure_fraction=held/len(bars),open_qty=float(qty),candidate_count=len(candidates),rejections=rejects,fee_bps=fee_bps,slippage_bps=slip_bps,delay_minutes=delay,annualization="UTC daily returns, 365 days",execution="1m OHLCV conservative; no historical spread/depth; 0.1% bar quote volume cap; open positions marked not forcibly closed")
    return metrics,trades,curve,candidates

def suite(settings,frame):
    root=settings.data_dir/"reports"; root.mkdir(exist_ok=True)
    results=[]
    for name,fee,slip,delay in [("btc_reversal",0,0,1),("btc_reversal",10,5,1),("btc_reversal",20,10,2),("simple_reversal",10,5,1),("simple_momentum",10,5,1)]:
        metrics,trades,curve,candidates=run(frame,fee,slip,name,delay)
        tag=f"{name}-{fee}-{slip}-{delay}"
        pd.DataFrame(trades).to_csv(root/f"{tag}-trades.csv",index=False)
        pd.DataFrame(curve).to_csv(root/f"{tag}-nav.csv",index=False)
        pd.DataFrame(candidates).to_csv(root/f"{tag}-candidates.csv",index=False)
        # Circular daily-block bootstrap on observed portfolio returns (7-day blocks).
        ret=pd.DataFrame(curve).nav.pct_change().dropna().to_numpy()
        rng=np.random.default_rng(42); estimates=[]
        if len(ret):
            for _ in range(500):
                idx=np.concatenate([(np.arange(7)+start)%len(ret) for start in rng.integers(0,len(ret),size=math.ceil(len(ret)/7))])[:len(ret)]
                estimates.append(float(np.prod(1+ret[idx])-1))
        metrics["bootstrap_95pct"]=np.quantile(estimates,[.025,.975]).tolist() if estimates else None
        results.append(metrics)
    first,last=frame["open"][0],frame["close"][-1]
    results.extend([{"strategy":"cash","net_return":0},{"strategy":"BTC_buy_hold_20pct","net_return":.2*(last/first-1)-.2*.003,"cost_assumption":"10bps fee + 5bps slip per side, approximate"},{"strategy":"stock_momentum","status":"BLOCKED","reason":"NO_LICENSED_POINT_IN_TIME_STOCK_HISTORY"},{"strategy":"ML_AI_combination","status":"NOT_EVALUABLE","reason":"NO_QUALIFIED_MODEL_OR_POINT_IN_TIME_NEWS"}])
    manifest=settings.data_dir/"history_progress.json"
    dataset_hash=hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.exists() else None
    report={"data_manifest_sha256":dataset_hash,"data_rows":frame.height,"start_ms":frame["open_time"].min(),"end_ms":frame["open_time"].max(),"timestamp_sha256":hashlib.sha256(frame["open_time"].to_numpy().tobytes()).hexdigest(),"results":results,"limitations":["USDT return units; no historical USD depeg series available","fixed rules; no parameter optimization","no live qualification from this report","stock and AI studies blocked explicitly"]}
    (root/"backtests.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    html="<!doctype html><meta charset='utf-8'><title>AlphaPulse 实验报告</title><h1>真实历史回测</h1><p>成本为实验假设；结果不构成实盘资格。股票/AI 缺少数据，未编造。</p>"+pd.DataFrame(results).to_html(index=False)
    (root/"report.html").write_text(html,encoding="utf-8")
    return report
