import asyncio,json,time,hashlib
from sqlalchemy import select
from ..storage.db import initialize,session_factory,Event,get_state,set_state,event

def execute(settings,kind,strategy):
    if kind=="history":
        from ..adapters.history import sync
        return asyncio.run(sync(settings,settings.btc_history_days))
    if kind=="backtest":
        from ..adapters.history import load
        from ..backtest.engine import suite
        return suite(settings,load(settings))
    if kind=="train":
        from ..ml.train import train_model
        return train_model(settings,strategy)
    raise ValueError("UNKNOWN_RESEARCH_JOB")

async def run(settings):
    initialize(settings); factory=session_factory(settings)
    while True:
        with factory.begin() as db:
            manifest=settings.data_dir/"history_progress.json"
            if manifest.exists():
                try:
                    raw=manifest.read_bytes(); progress=json.loads(raw)
                    parts=progress.get("partitions",[])
                    if parts and all(p.get("status")=="OK" for p in parts) and sum(p.get("rows",0) for p in parts)>=settings.btc_history_days*1440:
                        digest=hashlib.sha256(raw).hexdigest()[:16]
                        for kind in ("backtest","train"):
                            key=f"auto:{kind}:{digest}"
                            event(db,"jobs","BACKTEST",{"id":key,"kind":kind,"strategy":"btc_reversal","status":"QUEUED","trigger":"VERIFIED_HISTORY_READY"},key)
                except (OSError,ValueError): pass
            jobs=db.scalars(select(Event).where(Event.topic=="jobs").order_by(Event.created_at)).all()
            pending=[j for j in jobs if get_state(db,"job:"+j.id) is None]
            job=pending[0] if pending else None
            if job: set_state(db,"job:"+job.id,{"status":"RUNNING","at":time.time()})
        if job:
            try:
                result=await asyncio.to_thread(execute,settings,job.payload["kind"],job.payload["strategy"])
                state={"status":"COMPLETED","at":time.time(),"result":result}
            except Exception as exc: state={"status":"FAILED","at":time.time(),"reason":type(exc).__name__}
            with factory.begin() as db:
                set_state(db,"job:"+job.id,state); event(db,"research_result","BACKTEST",{"id":job.id,**state})
        await asyncio.sleep(3)
