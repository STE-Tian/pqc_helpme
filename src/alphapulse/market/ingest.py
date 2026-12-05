import asyncio,json,time,uuid,hmac,hashlib
from urllib.parse import urlencode
import websockets

async def public_stream(stop=None):
    delay=1
    while stop is None or not stop.is_set():
        try:
            async with websockets.connect("wss://data-stream.binance.vision/stream?streams=btcusdt@kline_1m/btcusdt@aggTrade/btcusdt@bookTicker",ping_interval=20,ping_timeout=20,max_size=2**20) as ws:
                delay=1
                async for message in ws:
                    item=json.loads(message)
                    if "data" in item: yield {"received_at":time.time(),**item}
        except (OSError,websockets.WebSocketException):
            yield {"status":"DISCONNECTED","received_at":time.time()}
            await asyncio.sleep(delay); delay=min(delay*2,60)

async def user_stream(settings):
    key=settings.binance_api_key.get_secret_value(); secret=settings.binance_api_secret.get_secret_value()
    if not key or not secret: raise ValueError("USER_STREAM_KEY_MISSING")
    params={"apiKey":key,"timestamp":int(time.time()*1000)}
    params["signature"]=hmac.new(secret.encode(),urlencode(sorted(params.items())).encode(),hashlib.sha256).hexdigest()
    async with websockets.connect("wss://ws-api.binance.com:443/ws-api/v3") as ws:
        await ws.send(json.dumps({"id":uuid.uuid4().hex,"method":"userDataStream.subscribe.signature","params":params}))
        async for message in ws:
            payload=json.loads(message)
            if payload.get("status",200)!=200: raise ValueError("USER_STREAM_SUBSCRIPTION_REJECTED")
            yield payload
