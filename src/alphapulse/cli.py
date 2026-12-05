import asyncio, json
import typer
from .settings import Settings

app=typer.Typer(no_args_is_help=True)
history=typer.Typer(); app.add_typer(history,name="history")
def output(data): print(json.dumps(data,ensure_ascii=False,indent=2,default=str))

@history.command("sync")
def history_sync(venue:str="spot",symbol:str="BTCUSDT",days:int=730,end:str|None=None):
    from .adapters.history import sync,import_stocks
    settings=Settings()
    if venue=="stocks": output(import_stocks(settings))
    elif venue=="spot" and symbol=="BTCUSDT": output(asyncio.run(sync(settings,days,end)))
    else: raise typer.BadParameter("仅支持 BTCUSDT 或 stocks 导入")

@app.command()
def doctor():
    from .service.health import diagnose
    output(asyncio.run(diagnose(Settings())))

@app.command()
def backtest(strategy:str="all"):
    from .adapters.history import load
    from .backtest.engine import suite
    if strategy=="stock_momentum":
        from .backtest.stocks import run_imported
        output(run_imported(Settings())); return
    if strategy not in ("all","btc_reversal"): raise typer.BadParameter("未知策略")
    s=Settings(); output(suite(s,load(s)))

@app.command()
def train(strategy:str="btc_reversal"):
    from .ml.train import train_model
    output(train_model(Settings(),strategy))

@app.command()
def worker():
    from .service.worker import run
    asyncio.run(run(Settings()))

@app.command()
def scheduler():
    from .service.scheduler import run
    asyncio.run(run(Settings()))

@app.command()
def reconcile(read_only:bool=True):
    from .service.health import reconcile_account
    output(asyncio.run(reconcile_account(Settings())))

@app.command()
def bootstrap():
    from .storage.db import initialize
    initialize(Settings())

if __name__=="__main__": app()
