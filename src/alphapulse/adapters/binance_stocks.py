import re
from .binance_spot import BinanceSpot, Blocked

class BinanceStocks(BinanceSpot):
    async def rules(self, symbol=None):
        return await self.request("GET", "/sapi/v1/equity/market/exchangeInfo", {"symbol":symbol} if symbol else {}, keyed=True)
    async def quote(self, symbol):
        return await self.request("GET", "/sapi/v1/equity/market/quote", {"symbol":symbol}, keyed=True)
    async def positions(self):
        raise Blocked("AUTHORITATIVE_NATIVE_EQUITY_POSITIONS_UNVERIFIED")
    async def history(self):
        return await self.request("GET", "/sapi/v1/equity/order/history", signed=True)

def order_parameters(symbol, side, kind, client_id, *, quantity=None, notional=None, price=None):
    if not re.fullmatch(r"[A-Z]{1,10}", symbol) or not re.fullmatch(r"[a-zA-Z0-9_-]{32,36}", client_id):
        raise ValueError("INVALID_IDENTIFIER")
    if side not in ("BUY","SELL") or kind not in ("MARKET","LIMIT"):
        raise ValueError("UNSUPPORTED_ORDER")
    p = dict(symbol=symbol,side=side,orderType=kind,clientOrderId=client_id,quoteAsset="USDC",tokenize="false")
    if side == "BUY": p["walletType"] = "CARD"
    if kind == "LIMIT":
        if quantity is None or price is None or notional is not None: raise ValueError("LIMIT_FIELDS")
        p.update(quantity=str(quantity),price=str(price),tradingSession="RTH",timeInForce="DAY")
    elif side == "BUY":
        if notional is None or quantity is not None or price is not None: raise ValueError("MARKET_BUY_FIELDS")
        p["notional"] = str(notional)
    else:
        if quantity is None or notional is not None or price is not None: raise ValueError("MARKET_SELL_FIELDS")
        p["quantity"] = str(quantity)
    return p
