import asyncio,json,secrets,time
from pathlib import Path
from fastapi import FastAPI,Depends,HTTPException,Request,WebSocket
from fastapi.security import HTTPBasic,HTTPBasicCredentials
from fastapi.responses import JSONResponse,FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from ..settings import Settings
from ..storage.db import initialize,session_factory,get_state,set_state,event,Event,Order,Fill,Ledger,uid
from ..risk.gate import live_qualification

s=Settings(); initialize(s); factory=session_factory(s); app=FastAPI(title="AlphaPulse AI",docs_url=None,redoc_url=None)
security=HTTPBasic(); attempts={}

def auth(c:HTTPBasicCredentials=Depends(security)):
    expected=s.dashboard_password.get_secret_value() or (s.data_dir/"dashboard.secret").read_text().strip()
    if not secrets.compare_digest(c.password.encode(),expected.encode()): raise HTTPException(401,"认证失败",headers={"WWW-Authenticate":"Basic"})
    return c.username

async def control_auth(request:Request,user=Depends(auth)):
    origin=request.headers.get("origin")
    if origin and origin not in ("http://127.0.0.1:8080","http://localhost:8080"): raise HTTPException(403,"ORIGIN_REJECTED")
    if request.headers.get("x-alphapulse-control")!="1": raise HTTPException(403,"CSRF_HEADER_REQUIRED")
    key=request.client.host; now=time.time(); attempts[key]=[x for x in attempts.get(key,[]) if now-x<60]
    if len(attempts[key])>=20: raise HTTPException(429,"CONTROL_RATE_LIMIT")
    attempts[key].append(now); return user

@app.exception_handler(HTTPException)
async def error(request,exc): return JSONResponse(status_code=exc.status_code,content={"code":"REQUEST_REJECTED","message":str(exc.detail),"details":{},"request_id":uid()},headers=exc.headers)

@app.get("/healthz")
def health(): return {"status":"OK"}
@app.get("/readyz")
def ready():
    with factory() as db: h=get_state(db,"health",{})
    ok=h.get("status")=="OK" and time.time()-h.get("at",0)<15
    return JSONResponse(status_code=200 if ok else 503,content={"ready":ok,"trading_ready":False})

@app.get("/api/v1/status",dependencies=[Depends(auth)])
def status():
    with factory() as db:
        return {"mode":s.trading_mode,"live_armed":False,"health":get_state(db,"health",{"status":"WAITING"}),"quote":get_state(db,"quote"),"features":get_state(db,"features"),"fsm":get_state(db,"PAPER:fsm"),"control":get_state(db,"control",{"paused":False}),"stock_status":"BLOCKED: 原生持仓、历史行情与权限尚未验证"}
@app.get("/api/v1/doctor",dependencies=[Depends(auth)])
async def doctor():
    from ..service.health import diagnose
    return await diagnose(s)
@app.get("/api/v1/portfolio",dependencies=[Depends(auth)])
def portfolio():
    with factory() as db: return {"mode":"PAPER","portfolio":get_state(db,"PAPER:portfolio"),"live":None,"valuation":"USDT/USDC账面数量；无真实汇率时不声称USD/CNY净值"}
@app.get("/api/v1/universe",dependencies=[Depends(auth)])
def universe(): return {"symbols":[{"symbol":x,"status":"BLOCKED","reason":"HISTORY_AND_ACCOUNT_UNVERIFIED"} for x in ["ARQQ","LAES","NET","IBM","CRWD","PANW","FTNT","IONQ","QBTS","RGTI","QQQ"]]}
@app.get("/api/v1/market/{venue}/{symbol}",dependencies=[Depends(auth)])
def market(venue:str,symbol:str):
    if venue!="spot" or symbol!="BTCUSDT": return {"status":"BLOCKED","reason":"NO_VERIFIED_FEED"}
    with factory() as db: return {"quote":get_state(db,"quote"),"features":get_state(db,"features")}

@app.get("/api/v1/{resource}",dependencies=[Depends(auth)])
def resource(resource:str,offset:int=0,limit:int=100):
    if not 0<=offset or not 1<=limit<=500: raise HTTPException(400,"分页范围错误")
    if resource in ("backtests","models","history"):
        files=list((s.data_dir/"models").glob("*.json")) if resource=="models" else [s.data_dir/("reports/backtests.json" if resource=="backtests" else "history_progress.json")]
        return {"items":[json.loads(p.read_text(encoding="utf-8")) for p in files if p.exists()]}
    if resource=="risk": return {"live_blockers":live_qualification({}),"pause_entries":True,"limits":{"drawdown":.08,"daily_loss":.02,"per_trade_risk":.005}}
    with factory() as db:
        if resource=="chart": return {"bars":get_state(db,"chart",{"bars":[]})["bars"]}
        if resource in ("orders","fills"):
            cls=Order if resource=="orders" else Fill
            rows=db.scalars(select(cls).where(cls.mode==s.trading_mode).offset(offset).limit(limit)).all()
            return {"items":[{c.name:str(getattr(r,c.name)) for c in cls.__table__.columns} for r in rows]}
        if resource in ("signals","decisions","intelligence","jobs","audit"):
            rows=db.scalars(select(Event).where(Event.topic==resource).order_by(Event.created_at.desc()).offset(offset).limit(limit)).all()
            return {"items":[{"id":r.id,"mode":r.mode,"at":r.created_at,"data":r.payload,"progress":get_state(db,"job:"+r.id)} for r in rows]}
    raise HTTPException(404,"未找到资源")

class Control(BaseModel):
    confirm:str=""
    max_notional_usd:str="0"
    strategies:list[str]=[]
@app.post("/api/v1/control/{action}")
def control(action:str,body:Control,user=Depends(control_auth)):
    with factory.begin() as db:
        if action=="arm-live":
            event(db,"audit",s.trading_mode,{"actor":user,"action":action,"result":"REJECTED","reasons":live_qualification({})})
            return JSONResponse(status_code=409,content={"code":"LIVE_NOT_QUALIFIED","message":"实盘资格尚未通过，未解锁","details":{"blockers":live_qualification({})},"request_id":uid()})
        if action in ("pause","resume","disarm-live"):
            set_state(db,"control",{"paused":action!="resume"}); event(db,"audit",s.trading_mode,{"actor":user,"action":action}); return {"status":"OK"}
        if action=="flatten-managed": raise HTTPException(409,"尚未提供已验收的平仓控制链，使用暂停并人工核对")
        raise HTTPException(404,"未知控制")

class Job(BaseModel): strategy:str="btc_reversal"; kind:str="backtest"
@app.post("/api/v1/research/jobs")
def job(body:Job,user=Depends(control_auth)):
    if body.kind not in ("backtest","train","history"): raise HTTPException(400,"不支持的任务")
    with factory.begin() as db:
        key=uid(); event(db,"jobs",s.trading_mode,{"id":key,"kind":body.kind,"strategy":body.strategy,"status":"QUEUED"},key)
    return {"job_id":key,"status":"QUEUED"}

@app.websocket("/ws/dashboard")
async def websocket(ws:WebSocket):
    # Browser Basic credentials are sent automatically after the same-origin login.
    import base64
    header=ws.headers.get("authorization","")
    expected=s.dashboard_password.get_secret_value() or (s.data_dir/"dashboard.secret").read_text().strip()
    try: supplied=base64.b64decode(header.split(" ")[1]).decode().split(":",1)[1]
    except Exception: supplied=""
    if not secrets.compare_digest(supplied,expected): await ws.close(code=1008); return
    await ws.accept()
    try:
        while True: await ws.send_json(status()); await asyncio.sleep(3)
    except Exception: pass
