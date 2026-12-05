"""Verified official archives. Missing archives are never replaced with prices."""
import asyncio, hashlib, io, json, zipfile
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
import httpx
import polars as pl

COLS = ["open_time","open","high","low","close","base_volume","close_time","quote_volume","trade_count","taker_buy_base_volume","taker_buy_quote_volume","ignore"]

def normalize(raw, source):
    unit = 1000 if raw["open_time"].max() > 10**14 else 1
    frame = raw.with_columns((pl.col("open_time").cast(pl.Int64)//unit).alias("open_time"), (pl.col("close_time").cast(pl.Int64)//unit+1).alias("available_at"))
    return frame.with_columns(*[pl.col(c).cast(pl.Float64) for c in COLS[1:] if c not in ("close_time","ignore","trade_count")], pl.lit(source).alias("source"),pl.lit("spot").alias("venue"),pl.lit("BTCUSDT").alias("symbol"),pl.lit(True).alias("is_closed"),pl.lit(1).alias("schema_version")).drop("ignore")

async def sync(settings, days=730, end=None, daily_only=False):
    end = date.fromisoformat(end) if end else datetime.now(timezone.utc).date()-timedelta(days=1)
    start = end-timedelta(days=days-1)
    root = settings.data_dir
    rawdir, normdir = root/"raw", root/"normalized"
    rawdir.mkdir(parents=True,exist_ok=True); normdir.mkdir(parents=True,exist_ok=True)
    records=[]
    async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
        cursor=start
        while cursor<=end:
            # Whole months use monthly archives; incomplete months use daily archives.
            next_month = (cursor.replace(day=28)+timedelta(days=4)).replace(day=1)
            monthly=not daily_only and cursor.day==1 and next_month-timedelta(days=1)<=end
            stamp=cursor.strftime("%Y-%m" if monthly else "%Y-%m-%d")
            name=f"BTCUSDT-1m-{stamp}.zip"
            url=f"https://data.binance.vision/data/spot/{'monthly' if monthly else 'daily'}/klines/BTCUSDT/1m/{name}"
            dest=rawdir/name; parquet=normdir/(name[:-4]+".parquet")
            record={"url":url,"partition":stamp,"status":"BLOCKED"}
            try:
                checksum=await client.get(url+".CHECKSUM")
                if checksum.status_code==404 and monthly:
                    daily_records=await sync(settings,(next_month-cursor).days,str(next_month-timedelta(days=1)),daily_only=True)
                    records.extend(daily_records)
                    cursor=next_month
                    continue
                checksum.raise_for_status()
                expected=checksum.text.split()[0]
                if not dest.exists() or hashlib.sha256(dest.read_bytes()).hexdigest()!=expected:
                    response=await client.get(url); response.raise_for_status()
                    if hashlib.sha256(response.content).hexdigest()!=expected: raise ValueError("CHECKSUM_MISMATCH")
                    temp=dest.with_suffix(".part"); temp.write_bytes(response.content); temp.replace(dest)
                if not parquet.exists():
                    with zipfile.ZipFile(dest) as archive:
                        frame=normalize(pl.read_csv(io.BytesIO(archive.read(archive.namelist()[0])),has_header=False,new_columns=COLS,infer_schema_length=10000),url)
                    frame.write_parquet(parquet)
                frame=pl.read_parquet(parquet)
                record.update(status="OK",sha256=expected,rows=frame.height,min_ts=frame["open_time"].min(),max_ts=frame["open_time"].max())
            except Exception as exc:
                record["error"]=type(exc).__name__
            records.append(record)
            (root/"history_progress.json").write_text(json.dumps({"start":str(start),"end":str(end),"partitions":records},indent=2),encoding="utf-8")
            print(json.dumps(record),flush=True)
            cursor=next_month if monthly else cursor+timedelta(days=1)
            await asyncio.sleep(.05)
    return records

def load(settings):
    files=list((settings.data_dir/"normalized").glob("*.parquet"))
    if not files: raise ValueError("HISTORY_MISSING")
    return pl.concat([pl.read_parquet(p) for p in files]).unique("open_time").sort("open_time")

def import_stocks(settings):
    files=list(settings.stock_history_import_dir.glob("*.csv"))+list(settings.stock_history_import_dir.glob("*.parquet"))
    if not files: return {"status":"BLOCKED","reason":"STOCK_HISTORY_MISSING"}
    results=[]
    for path in files:
        f=pl.read_parquet(path) if path.suffix==".parquet" else pl.read_csv(path)
        required={"symbol","open_time","available_at","open","high","low","close","base_volume","source"}
        if not required.issubset(f.columns): raise ValueError("STOCK_IMPORT_SCHEMA_MISSING")
        if f.filter(pl.col("available_at")<=pl.col("open_time")).height: raise ValueError("INVALID_AVAILABILITY_TIME")
        out=settings.data_dir/"stocks"; out.mkdir(exist_ok=True)
        f.write_parquet(out/(path.stem+".parquet")); results.append({"file":path.name,"rows":f.height})
    return {"status":"OK","imports":results,"adjustment":"USER_MUST_DECLARE_PROVIDER_ADJUSTMENT"}
