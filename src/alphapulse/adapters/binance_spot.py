import hashlib, hmac, time
from urllib.parse import urlencode
from decimal import Decimal, ROUND_DOWN
import httpx

class Blocked(RuntimeError):
    pass

def floor_step(value, step):
    value, step = Decimal(str(value)), Decimal(str(step))
    if step <= 0 or value < 0:
        raise ValueError("Invalid step/value")
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step

class BinanceSpot:
    """No mutation is allowed without a per-request authorization callback."""
    def __init__(self, settings, transport=None, authorize=None):
        self.settings, self.authorize = settings, authorize
        self.client = httpx.AsyncClient(timeout=15, transport=transport)
        self.offset = 0
        self.blocked_until = 0

    async def close(self):
        await self.client.aclose()

    async def request(self, method, path, params=None, signed=False, keyed=False):
        params = dict(params or {})
        if method != "GET":
            if self.settings.trading_mode != "LIVE" or not self.settings.live_enabled:
                raise Blocked("PRODUCTION_WRITE_FORBIDDEN")
            if not self.authorize or not await self.authorize(method, path, params):
                raise Blocked("LIVE_NOT_AUTHORIZED")
            if (method, path) not in {("POST", "/api/v3/order"), ("DELETE", "/api/v3/order"), ("POST", "/sapi/v1/equity/order/place"), ("POST", "/sapi/v1/equity/order/cancel")}:
                raise Blocked("ENDPOINT_NOT_ALLOWLISTED")
        if time.time() < self.blocked_until:
            raise Blocked("RATE_LIMIT_COOLDOWN")
        headers = {}
        private = signed or keyed
        if private:
            key = self.settings.binance_api_key.get_secret_value()
            if not key:
                raise Blocked("API_KEY_MISSING")
            headers["X-MBX-APIKEY"] = key
        if signed:
            secret = self.settings.binance_api_secret.get_secret_value()
            if not secret:
                raise Blocked("API_SECRET_MISSING")
            params.update(timestamp=int(time.time()*1000)+self.offset, recvWindow=5000)
            params["signature"] = hmac.new(secret.encode(), urlencode(params).encode(), hashlib.sha256).hexdigest()
        base = "https://api.binance.com" if private else "https://data-api.binance.vision"
        try:
            response = await self.client.request(method, base+path, params=params, headers=headers)
        except httpx.HTTPError:
            raise Blocked("NETWORK_UNKNOWN" if method != "GET" else "NETWORK_UNAVAILABLE") from None
        if response.status_code in (429,418):
            self.blocked_until = time.time()+max(60,int(response.headers.get("Retry-After","60")))
        if response.status_code >= 400:
            try:
                code = response.json().get("code", response.status_code)
            except Exception:
                code = response.status_code
            raise Blocked(f"BINANCE_HTTP_{response.status_code}_CODE_{code}")
        return response.json()

    async def sync_time(self):
        before = time.time()*1000
        result = await self.request("GET", "/api/v3/time")
        self.offset = int(result["serverTime"]-(before+time.time()*1000)/2)
        return self.offset

    async def quote(self, symbol="BTCUSDT"):
        result = await self.request("GET", "/api/v3/ticker/bookTicker", {"symbol":symbol})
        return {**result, "observed_at":time.time(), "source":"Binance public REST"}

    async def rules(self, symbol="BTCUSDT"):
        return await self.request("GET", "/api/v3/exchangeInfo", {"symbol":symbol})

    async def account(self):
        return await self.request("GET", "/api/v3/account", signed=True)

    async def order(self, client_id):
        return await self.request("GET", "/api/v3/order", {"symbol":"BTCUSDT","origClientOrderId":client_id}, signed=True)

    async def open_orders(self):
        return await self.request("GET", "/api/v3/openOrders", {"symbol":"BTCUSDT"}, signed=True)

    async def fills(self):
        return await self.request("GET", "/api/v3/myTrades", {"symbol":"BTCUSDT"}, signed=True)
