"""Durable intent before transport; never retry UNKNOWN blindly."""
from decimal import Decimal as D
from sqlalchemy import select
from ..storage.db import Order,Fill,Ledger,get_state,set_state,event,uid
from ..adapters.binance_spot import Blocked,floor_step
from ..risk.gate import live_qualification
import time

class LiveOMS:
    def __init__(self,settings,factory,adapter,leader):
        self.settings=settings; self.factory=factory; self.adapter=adapter; self.leader=leader
        self.adapter.authorize=self.authorize

    async def authorize(self,method,path,params):
        if not self.leader.healthy(): return False
        with self.factory() as db:
            authorization=get_state(db,"LIVE:authorization",{})
            evidence=get_state(db,"LIVE:qualification",{})
            runtime=get_state(db,"LIVE:health",{})
            if authorization.get("expires_at",0)<=time.time() or not authorization.get("armed"): return False
            if not runtime.get("reconciled") or time.time()-runtime.get("at",0)>5: return False
            # Cancel only a persisted managed order; never withdraw/transfer/convert.
            client=params.get("origClientOrderId") or params.get("newClientOrderId")
            order=db.scalar(select(Order).where(Order.client_order_id==client,Order.mode=="LIVE"))
            if order is None: return False
            if method=="DELETE": return path=="/api/v3/order"
            if live_qualification(evidence): return False
            if get_state(db,"control",{}).get("paused"): return False
            if path!="/api/v3/order" or params.get("symbol")!="BTCUSDT": return False
            if order.qty*order.price>min(self.settings.live_max_order_usd,D(str(authorization.get("max_order",0)))): return False
            return True

    async def submit(self,client_id,side,quantity,price,filters):
        if self.settings.trading_mode!="LIVE": raise Blocked("PRODUCTION_WRITE_FORBIDDEN")
        if side not in ("BUY","SELL"): raise ValueError("LONG_FLAT_ONLY")
        qty=floor_step(quantity,filters["LOT_SIZE"]["stepSize"]); px=floor_step(price,filters["PRICE_FILTER"]["tickSize"])
        if qty<D(filters["LOT_SIZE"]["minQty"]) or qty>D(filters["LOT_SIZE"]["maxQty"]): raise Blocked("LOT_SIZE")
        minimum=filters.get("NOTIONAL",filters.get("MIN_NOTIONAL",{})).get("minNotional")
        if minimum is None or qty*px<D(minimum): raise Blocked("MIN_NOTIONAL")
        with self.factory.begin() as db:
            old=db.scalar(select(Order).where(Order.client_order_id==client_id))
            if old: return {"id":old.id,"status":old.status,"resubmitted":False}
            order=Order(id=uid(),mode="LIVE",symbol="BTCUSDT",client_order_id=client_id,side=side,status="SUBMITTING",qty=qty,price=px)
            db.add(order); event(db,"orders","LIVE",{"id":order.id,"state":"SUBMITTING","client_id":client_id})
        try:
            result=await self.adapter.request("POST","/api/v3/order",{"symbol":"BTCUSDT","side":side,"type":"LIMIT","timeInForce":"GTC","quantity":str(qty),"price":str(px),"newClientOrderId":client_id},signed=True)
            status=result.get("status","ACKED")
            # FILLED status alone is not credited to ledger without execution records.
            with self.factory.begin() as db:
                order=db.scalar(select(Order).where(Order.client_order_id==client_id)); order.status=status
                event(db,"orders","LIVE",{"client_id":client_id,"status":status,"exchange_order_id":str(result.get("orderId",""))})
            return result
        except Exception:
            with self.factory.begin() as db:
                order=db.scalar(select(Order).where(Order.client_order_id==client_id)); order.status="UNKNOWN"
                set_state(db,"LIVE:health",{"reconciled":False,"reason":"ORDER_UNKNOWN"})
            raise

    async def reconcile_order(self,client_id):
        result=await self.adapter.order(client_id)
        fills=await self.adapter.fills()
        with self.factory.begin() as db:
            order=db.scalar(select(Order).where(Order.client_order_id==client_id,Order.mode=="LIVE"))
            if order is None: raise Blocked("UNMANAGED_ORDER")
            order.status=result["status"]
            for item in fills:
                if item["orderId"]!=result["orderId"]: continue
                execution_id="spot:"+str(item["id"])
                if db.scalar(select(Fill).where(Fill.execution_id==execution_id)): continue
                qty,price,fee=D(item["qty"]),D(item["price"]),D(item["commission"])
                db.add(Fill(order_id=order.id,execution_id=execution_id,mode="LIVE",qty=qty,price=price,fee=fee))
                event(db,"fills","LIVE",{"execution_id":execution_id,"fee_asset":item["commissionAsset"],"qty":str(qty),"price":str(price)},execution_id)
        return result

    async def cancel(self,client_id):
        # Transport gate verifies that the order belongs to this system.
        return await self.adapter.request("DELETE","/api/v3/order",{"symbol":"BTCUSDT","origClientOrderId":client_id},signed=True)
