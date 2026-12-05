import numpy as np
import pandas as pd

def smooth(values, n, alpha):
    out=np.full(len(values),np.nan); seed=[]; prev=None
    for i,x in enumerate(values):
        if not np.isfinite(x):
            seed=[]; prev=None; continue
        if prev is None:
            seed.append(x)
            if len(seed)==n: prev=float(np.mean(seed)); out[i]=prev
        else:
            prev=alpha*x+(1-alpha)*prev; out[i]=prev
    return out

def features(frame, minutes=15):
    data=frame.to_pandas() if hasattr(frame,"to_pandas") else frame.copy()
    data.index=pd.to_datetime(data.open_time,unit="ms",utc=True)
    grouped=data.resample(f"{minutes}min",label="left",closed="left")
    f=grouped.agg({"open":"first","high":"max","low":"min","close":"last","base_volume":"sum","quote_volume":"sum","taker_buy_quote_volume":"sum","available_at":"max"})
    f["count"]=grouped.close.count()
    # No interpolation. Discard incomplete windows; detect continuity separately.
    f=f[f["count"]==minutes].copy()
    f["open_time"]=f.index.astype("int64")//10**6
    f["available_at"]=f.open_time+minutes*60000
    close=f.close.to_numpy(); delta=np.diff(close,prepend=np.nan)
    up=smooth(np.maximum(delta,0),14,1/14); down=smooth(np.maximum(-delta,0),14,1/14)
    with np.errstate(divide="ignore",invalid="ignore"):
        f["rsi"]=np.where(down==0,np.where(up==0,50,100),100-100/(1+up/down))
    prev=f.close.shift(1)
    tr=pd.concat([f.high-f.low,(f.high-prev).abs(),(f.low-prev).abs()],axis=1).max(axis=1)
    f["atr"]=smooth(tr.to_numpy(),14,1/14)
    f["ema7"]=smooth(close,7,2/8); f["ema25"]=smooth(close,25,2/26)
    for name,period in [("r24",1440//minutes),("r7d",10080//minutes),("r1h",60//minutes)]:
        f[name]=f.close/f.close.shift(period)-1
    f["rvol"]=f.quote_volume/f.quote_volume.shift(1).rolling(20).mean().replace(0,np.nan)
    f["buy_ratio"]=f.taker_buy_quote_volume/f.quote_volume.replace(0,np.nan)
    f["recent_rsi"]=f.rsi.rolling(4).min()
    f["prior_high"]=f.high.shift(1).rolling(max(2,30//minutes)).max()
    # A structural pivot becomes visible only two full bars later.
    f["pivot_low"]=f.low.shift(2).where((f.low.shift(2)<f.low.shift(4)) & (f.low.shift(2)<f.low.shift(3)) & (f.low.shift(2)<f.low.shift(1)) & (f.low.shift(2)<f.low))
    f["pivot_high"]=f.high.shift(2).where((f.high.shift(2)>f.high.shift(4)) & (f.high.shift(2)>f.high.shift(3)) & (f.high.shift(2)>f.high.shift(1)) & (f.high.shift(2)>f.high))
    gap=f.open_time.diff().fillna(minutes*60000)!=minutes*60000
    f["valid"]=gap.rolling(10080//minutes,min_periods=1).sum()==0
    return f.reset_index(drop=True)
