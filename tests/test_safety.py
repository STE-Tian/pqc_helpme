import time
from decimal import Decimal as D
import httpx,pytest
from sqlalchemy import select,func
from alphapulse.settings import Settings
from alphapulse.adapters.binance_spot import BinanceSpot,Blocked,floor_step
from alphapulse.adapters.binance_stocks import order_parameters
from alphapulse.risk.gate import RiskState,size,live_qualification
from alphapulse.storage.db import initialize,session_factory,Ledger,Fill,get_state,set_state
from alphapulse.execution.paper import fill_paper

@pytest.mark.parametrize('mode',['PAPER','BACKTEST','DEMO'])
@pytest.mark.parametrize('method,path',[('POST','/api/v3/order'),('DELETE','/api/v3/order'),('POST','/sapi/v1/equity/order/place'),('POST','/sapi/v1/equity/order/cancel'),('POST','/api/v3/order/test'),('POST','/sapi/v1/asset/transfer')])
async def test_non_live_never_reaches_network(tmp_path,mode,method,path):
    calls=[]
    transport=httpx.MockTransport(lambda r:calls.append(r) or httpx.Response(200,json={}))
    adapter=BinanceSpot(Settings(_env_file=None,data_dir=tmp_path,trading_mode=mode,live_enabled=True),transport=transport)
    with pytest.raises(Blocked): await adapter.request(method,path)
    assert calls==[]
    await adapter.close()

async def test_live_without_authorization_no_network(tmp_path):
    calls=[]
    adapter=BinanceSpot(Settings(_env_file=None,data_dir=tmp_path,trading_mode='LIVE',live_enabled=True),httpx.MockTransport(lambda r:calls.append(r) or httpx.Response(200,json={})))
    with pytest.raises(Blocked): await adapter.request('POST','/api/v3/order')
    assert not calls
    await adapter.close()

def test_stock_contract():
    p=order_parameters('ARQQ','BUY','MARKET','a'*32,notional='20')
    assert p['tokenize']=='false' and p['walletType']=='CARD'
    assert 'quantity' not in p and 'tradingSession' not in p
    p=order_parameters('ARQQ','SELL','LIMIT','b'*32,quantity='1',price='10')
    assert p['tradingSession']=='RTH' and p['timeInForce']=='DAY'
    with pytest.raises(ValueError): order_parameters('ARQQ','BUY','STOP','a'*32)
    with pytest.raises(ValueError): order_parameters('ARQQ','BUY','MARKET','a'*32,quantity='1')

def test_decimal_budget_and_latched_drawdown():
    assert floor_step('1.239','0.01')==D('1.23')
    assert size(1400,.03,700)<=D('1400')*D('.20')
    r=RiskState(); assert 'MAX_DRAWDOWN' in r.check(1200,'2026-01-01')
    assert 'MAX_DRAWDOWN' in r.check(1500,'2026-01-02')
    assert 'STALE_QUOTE' in r.check(1500,'2026-01-02',quote_age=6)
    assert live_qualification({})

def test_atomic_paper_ledger_idempotence(tmp_path):
    s=Settings(_env_file=None,data_dir=tmp_path,database_url='sqlite:///'+str(tmp_path/'test.db'))
    initialize(s); factory=session_factory(s)
    q={'askPrice':'100','bidPrice':'99','askQty':'100','bidQty':'100','observed_at':time.time()}
    with factory.begin() as db: fill_paper(db,'BUY','1',q,'a'*32)
    with factory.begin() as db: assert fill_paper(db,'BUY','1',q,'a'*32) is None
    with factory.begin() as db: fill_paper(db,'SELL','1',q,'b'*32)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Fill))==2
        assert D(get_state(db,'PAPER:portfolio')['qty'])==0
        for asset in ('USDT','BTC'):
            assert abs(db.scalar(select(func.sum(Ledger.amount)).where(Ledger.asset==asset)))<D('1e-12')
    with pytest.raises(ValueError):
        with factory.begin() as db: fill_paper(db,'BUY','100',q,'c'*32)

async def test_429_no_retry(tmp_path):
    calls=[]
    adapter=BinanceSpot(Settings(_env_file=None,data_dir=tmp_path),httpx.MockTransport(lambda r:calls.append(r) or httpx.Response(429,json={'code':-1003},headers={'Retry-After':'120'})))
    with pytest.raises(Blocked): await adapter.quote()
    with pytest.raises(Blocked): await adapter.quote()
    assert len(calls)==1
    await adapter.close()
