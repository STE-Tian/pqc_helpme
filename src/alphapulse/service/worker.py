import asyncio,json,time,hashlib
from decimal import Decimal as D
from dataclasses import asdict
from ..adapters.binance_spot import BinanceSpot,Blocked
from ..adapters.history import normalize,COLS,sync
from ..market.features import features
from ..strategies.btc_reversal import BTCReversal
from ..storage.db import initialize,session_factory,Leader,get_state,set_state,event
from ..execution.paper import fill_paper
from ..risk.gate import RiskState,size
import polars as pl

async def run(settings):
    initialize(settings); leader=Leader(settings); leader.acquire(); factory=session_factory(settings)
    spot=BinanceSpot(settings); fsm=BTCReversal(); risk=RiskState(); bars=None; last_refresh=0; last_signal=0
    with factory() as db:
        saved=get_state(db,"PAPER:fsm")
        if saved: fsm=BTCReversal(**saved)
        saved_risk=get_state(db,"PAPER:risk")
        if saved_risk:
            for key in ("high_water","day_start"): saved_risk[key]=D(saved_risk[key])
            risk=RiskState(**saved_risk)
    bootstrap=asyncio.create_task(sync(settings,settings.btc_history_days)) if settings.auto_bootstrap else None
    try:
        while True:
            try:
                if not leader.healthy(): raise Blocked("LEADER_LOCK_LOST")
                quote=await spot.quote()
                if time.time()-last_refresh>55:
                    # REST supplies only 1000 minutes; archived history provides warmup.
                    result=await spot.request("GET","/api/v3/klines",{"symbol":"BTCUSDT","interval":"1m","limit":1000})
                    recent=normalize(pl.DataFrame(result,schema=COLS,orient="row"),"Binance REST").filter(pl.col("available_at")<=int(time.time()*1000))
                    from ..adapters.history import load
                    try: old=load(settings).tail(12000); bars=pl.concat([old,recent],how="diagonal_relaxed").unique("open_time",keep="last").sort("open_time").tail(12000)
                    except ValueError: bars=recent
                    last_refresh=time.time()
                fs=features(bars); f=fs.iloc[-1].to_dict() if len(fs) else None
                with factory.begin() as db:
                    if f is not None:
                        set_state(db,"chart",{"bars":[{"time":int(row["open_time"]//1000),"open":row["open"],"high":row["high"],"low":row["low"],"close":row["close"]} for row in fs.tail(200).to_dict("records")]})
                    set_state(db,"quote",quote); set_state(db,"heartbeat",{"at":time.time(),"mode":settings.trading_mode,"live_armed":False})
                    control=get_state(db,"control",{"paused":False}); risk.paused=control["paused"]
                    p=dict(get_state(db,"PAPER:portfolio")); qty=D(p["qty"]); bid=D(quote["bidPrice"])
                    if qty:
                        hwm=max(D(p["hwm"]),bid); stop=D(p["stop"])
                        if hwm>=D(p["entry"])*D("1.02"): stop=max(stop,hwm*D(".98"))
                        p.update(hwm=str(hwm),stop=str(stop)); set_state(db,"PAPER:portfolio",p)
                        exit_now=bid<=stop or time.time()-p["entry_at"]>=86400 or (f is not None and f["ema7"]<f["ema25"])
                        if exit_now:
                            updated=fill_paper(db,"SELL",qty,quote,hashlib.sha256(f"exit:{p['entry_at']}:{qty}".encode()).hexdigest()[:32])
                            if updated and D(updated["qty"])==0:
                                fsm.exited(int(time.time()*1000))
                                risk.consecutive_losses=risk.consecutive_losses+1 if bid<D(p["entry"])*D("1.002") else 0
                    if f is not None and int(f["available_at"])>last_signal:
                        signal=fsm.step(f) if not qty else False; last_signal=int(f["available_at"])
                        reasons=risk.check(D(p["cash"])+D(p["stock_cash"])+qty*bid,time.strftime("%Y-%m-%d",time.gmtime()))
                        # LIVE is not silently replaced by paper fills.
                        if settings.trading_mode!="PAPER": reasons.append("LIVE_QUALIFICATION_NOT_COMPLETED")
                        if signal and not reasons:
                            dist=max(D(".02"),min(D(".04"),D(str(1.5*f["atr"]))/bid))
                            budget=size(D(p["cash"])+D(p["stock_cash"]),dist,D(p["cash"]))
                            if budget>=5:
                                updated=fill_paper(db,"BUY",budget/D(quote["askPrice"]),quote,hashlib.sha256(f"entry:{last_signal}".encode()).hexdigest()[:32])
                                if updated:
                                    updated["stop"]=str(D(updated["entry"])*(1-dist)); set_state(db,"PAPER:portfolio",updated); fsm.entered(); risk.daily_entries+=1
                        event(db,"decisions",settings.trading_mode,{"time":last_signal,"signal":signal,"state":fsm.state,"reason":fsm.reason,"risk":reasons},f"decision:{settings.trading_mode}:{last_signal}")
                        set_state(db,"features",{k:(None if isinstance(v,float) and (v!=v or abs(v)==float('inf')) else v) for k,v in f.items()})
                    state=asdict(fsm); state["low"]=state["low"] if state["low"]!=float("inf") else 1e100
                    set_state(db,"PAPER:fsm",state)
                    risk_json=asdict(risk)
                    for key in ("high_water","day_start"): risk_json[key]=str(risk_json[key])
                    set_state(db,"PAPER:risk",risk_json)
                    set_state(db,"health",{"status":"OK","at":time.time(),"live":"BLOCKED","stocks":"HISTORY_AND_ACCOUNT_UNVERIFIED"})
                    for item in db.query(__import__('alphapulse.storage.db',fromlist=['Outbox']).Outbox).filter_by(status="PENDING").limit(100): item.status="DELIVERED"
            except Exception as exc:
                print(json.dumps({"event":"worker_degraded","error":str(exc) if isinstance(exc,Blocked) else type(exc).__name__}),flush=True)
                try:
                    with factory.begin() as db: set_state(db,"health",{"status":"BLOCKED","reason":str(exc) if isinstance(exc,Blocked) else type(exc).__name__,"at":time.time()})
                except Exception: pass
            await asyncio.sleep(3)
    finally:
        if bootstrap: bootstrap.cancel()
        await spot.close(); leader.close()
