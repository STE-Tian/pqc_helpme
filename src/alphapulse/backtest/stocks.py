"""Stock import research: fixed contemporary universe, explicit survivorship caveat."""
import json,math
import pandas as pd
import polars as pl
from ..market.features import smooth
from ..market.calendar import session_state
from ..strategies.stock_momentum import StockMomentum

def stock_features(frame):
    pieces=[]
    for symbol,data in frame.groupby('symbol'):
        data=data.copy(); data.index=pd.to_datetime(data.open_time,unit='ms',utc=True)
        g=data.resample('5min',closed='left',label='left')
        f=g.agg({'open':'first','high':'max','low':'min','close':'last','base_volume':'sum','available_at':'max'})
        f=f[g.close.count()==5].copy()
        f['open_time']=f.index.astype('int64')//10**6; f['available_at']=f.open_time+300000
        f['symbol']=symbol; f['ema7']=smooth(f.close.to_numpy(),7,2/8); f['ema25']=smooth(f.close.to_numpy(),25,2/26)
        f['r15']=f.close/f.close.shift(3)-1
        f['prior_high']=f.high.shift(1).rolling(6).max(); f['prior_low']=f.low.shift(1).rolling(6).min()
        local=f.index.tz_convert('America/New_York'); f['date']=local.date; f['slot']=local.hour*60+local.minute
        f['volume15']=f.base_volume.rolling(3).sum()
        f['rvol15']=f.volume15/f.groupby('slot').volume15.transform(lambda v:v.shift(1).rolling(20,min_periods=20).median())
        f['history_days']=f.groupby('slot').cumcount()
        prev=f.close.shift(1); tr=pd.concat([f.high-f.low,(f.high-prev).abs(),(f.low-prev).abs()],axis=1).max(axis=1)
        f['atr']=smooth(tr.to_numpy(),14,1/14)
        pieces.append(f.reset_index(drop=True))
    allf=pd.concat(pieces)
    qqq=allf[allf.symbol=='QQQ'][['available_at','r15']].rename(columns={'r15':'qqq_r15'})
    allf=allf.merge(qqq,on='available_at',how='left'); allf['relative_qqq']=allf.r15-allf.qqq_r15
    eligible=allf[(allf.symbol!='QQQ')&allf.r15.notna()]
    breadth=eligible.groupby('available_at').r15.agg(breadth_count='count',breadth_up=lambda x:(x>0).sum()).reset_index()
    return allf.merge(breadth,on='available_at',how='left').sort_values(['available_at','symbol'])

def run_imported(settings):
    files=list((settings.data_dir/'stocks').glob('*.parquet'))
    if not files: return {'strategy':'stock_momentum','status':'BLOCKED','reason':'NO_LICENSED_STOCK_HISTORY'}
    frame=pl.concat([pl.read_parquet(p) for p in files]).unique(['symbol','open_time']).sort('open_time').to_pandas()
    if 'QQQ' not in frame.symbol.unique(): return {'strategy':'stock_momentum','status':'BLOCKED','reason':'QQQ_MISSING'}
    f=stock_features(frame); fsms={}; pending={}; positions={}; trades=[]; cash=1400.; fees=0.; events=[]
    feature_map={(int(row['available_at']),row['symbol']):row for row in f.to_dict('records')}
    for row in frame.itertuples(index=False):
        if row.symbol=='QQQ': continue
        t=int(row.open_time); key=row.symbol
        session=session_state(pd.Timestamp(t,unit='ms',tz='UTC'))
        if not session['open']: continue
        fsm=fsms.setdefault(key,StockMomentum())
        if key in pending:
            signal=pending.pop(key)
            if session['entry'] and row.open<=signal['close']*1.003 and len(positions)<2:
                price=row.open*1.001; distance=max(.02,min(.03,1.5*signal['atr']/price))
                budget=min(1400*.15,1400*.30-sum(p['value'] for p in positions.values()),cash,1400*.005/(distance+.01))
                if budget>=5:
                    qty=budget/price; fee=budget*.0015; cash-=budget+fee; fees+=fee
                    positions[key]={'entry':price,'qty':qty,'value':budget,'stop':price*(1-distance),'hwm':price,'time':t,'fee':fee}
                    fsm.state='LONG'
        if key in positions:
            p=positions[key]; exit_price=None; reason=None
            if row.low<=p['stop']: exit_price=min(row.open,p['stop'])*.999; reason='STOP'
            elif session['exit_due'] or t-p['time']>=14400000: exit_price=row.open*.999; reason='SESSION_OR_TIME'
            p['hwm']=max(p['hwm'],row.high)
            if p['hwm']>=p['entry']*1.02: p['stop']=max(p['stop'],p['hwm']*.98)
            if exit_price is not None:
                gross=p['qty']*exit_price; fee=gross*.0015; cash+=gross-fee; fees+=fee
                trades.append({'symbol':key,'entry_at':p['time'],'exit_at':t,'pnl':gross-fee-p['value']-p['fee'],'reason':reason})
                del positions[key]; fsm.state='COOLDOWN'; fsm.cooldown_until=t+3600000
        feat=feature_map.get((t,key))
        if feat is not None and key not in positions:
            feat.update(rth_entry=session['entry'],spread_bps=30,regime='UNKNOWN' if pd.isna(feat['qqq_r15']) else 'BEAR' if feat['qqq_r15']<-.01 else 'RANGE')
            if fsm.step(feat): events.append(feat.copy()); pending[key]=feat
    end_prices=frame.groupby('symbol').close.last().to_dict()
    nav=cash+sum(p['qty']*end_prices[k] for k,p in positions.items())
    out=settings.data_dir/'reports'; out.mkdir(exist_ok=True)
    pd.DataFrame(trades).to_csv(out/'stocks-trades.csv',index=False)
    pd.DataFrame(events).to_csv(out/'stocks-candidates.csv',index=False)
    result={'strategy':'stock_momentum','status':'RESEARCH_ONLY','net_return':nav/1400-1,'trades':len(trades),'fees':fees,'open_positions':list(positions),'limitations':['fixed provided universe; survivorship not eliminated','assumed 15bps fee + 10bps slippage per side; spread filter uses 30bps assumption, not historical quote','unvalidated cross-provider adjustment; NOT live qualification','stock portfolio risk parity and shared event broker not yet fully validated']}
    (out/'stocks.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); return result
