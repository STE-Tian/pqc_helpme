from decimal import Decimal as D
import time
from ..storage.db import Order,Fill,Ledger,uid,get_state,set_state,event

def fill_paper(db,side,qty,quote,signal_key):
    """Atomic paper-only fill, actual bid/ask; deterministic idempotency key."""
    from sqlalchemy import select
    if db.scalar(select(Order).where(Order.client_order_id==signal_key)): return None
    if time.time()-quote["observed_at"]>5: raise ValueError("STALE_QUOTE")
    price=D(quote["askPrice"] if side=="BUY" else quote["bidPrice"])
    qty=D(str(qty)); available=D(quote["askQty"] if side=="BUY" else quote["bidQty"])
    qty=min(qty,available*D(".1"))
    if qty<=0 or price<=0: raise ValueError("NO_LIQUIDITY")
    p=dict(get_state(db,"PAPER:portfolio")); cash=D(p["cash"]); held=D(p["qty"])
    if side=="SELL": qty=min(qty,held)
    value=qty*price; fee=value*D(".001")
    if side=="BUY" and value+fee>cash: raise ValueError("INSUFFICIENT_PAPER_CASH")
    if side not in ("BUY","SELL") or qty<=0: raise ValueError("INVALID_SIDE_OR_SIZE")
    order=Order(id=uid(),mode="PAPER",symbol="BTCUSDT",client_order_id=signal_key,side=side,status="FILLED",qty=qty,price=price)
    db.add(order); db.add(Fill(order_id=order.id,mode="PAPER",execution_id=signal_key,qty=qty,price=price,fee=fee))
    sign=D(1) if side=="BUY" else D(-1)
    for asset,account,amount in [("USDT","cash",-sign*value-fee),("USDT","trade_clearing",sign*value),("USDT","fees",fee),("BTC","position",sign*qty),("BTC","trade_clearing",-sign*qty)]:
        db.add(Ledger(transaction_id=order.id,mode="PAPER",account=account,asset=asset,amount=amount))
    p.update(cash=str(cash-sign*value-fee),qty=str(held+sign*qty))
    if side=="BUY": p.update(entry=str(price),hwm=str(price),entry_at=time.time())
    set_state(db,"PAPER:portfolio",p)
    event(db,"fills","PAPER",{"side":side,"qty":str(qty),"price":str(price),"fee":str(fee),"reason":"REAL_QUOTE_PAPER_ESTIMATE"},signal_key)
    return p
