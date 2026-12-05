import time
from ..adapters.binance_spot import BinanceSpot,Blocked
from ..adapters.binance_stocks import BinanceStocks

async def diagnose(settings):
    spot=BinanceSpot(settings); stocks=BinanceStocks(settings); checks=[]
    async def check(name,fn):
        try:
            value=await fn(); checks.append({"name":name,"status":"OK","details":value}); return value
        except Exception as e:
            checks.append({"name":name,"status":"BLOCKED","reason":str(e) if isinstance(e,Blocked) else type(e).__name__})
    try:
        offset=await check("spot_time",spot.sync_time)
        if offset is not None and abs(offset)>1000: checks[-1]["status"]="BLOCKED"; checks[-1]["reason"]="CLOCK_SKEW"
        await check("spot_rules",spot.rules)
        await check("spot_quote",spot.quote)
        await check("stock_exchange_info",stocks.rules)
        await check("stock_native_positions",stocks.positions)
        checks.extend([{"name":"live_qualification","status":"BLOCKED","reason":"REQUIRES_QUALIFIED_MODEL_30_DAY_FORWARD_PAPER_AND_EXPLICIT_AUTHORIZATION"},{"name":"stock_history","status":"WARNING" if settings.stock_history_provider!="none" else "BLOCKED","reason":"LICENSED_HISTORY_AND_QQQ_REQUIRED"}])
        return {"mode":settings.trading_mode,"live_armed":False,"observed_at":time.time(),"checks":checks}
    finally:
        await spot.close(); await stocks.close()

async def reconcile_account(settings):
    spot=BinanceSpot(settings)
    try:
        account=await spot.account(); orders=await spot.open_orders(); fills=await spot.fills()
        return {"status":"WARNING","can_trade":account.get("canTrade"),"open_orders_count":len(orders),"fill_count":len(fills),"reason":"OWNERSHIP_AND_LEDGER_RECONCILIATION_REQUIRED"}
    except Blocked as e: return {"status":"BLOCKED","reason":str(e)}
    finally: await spot.close()
