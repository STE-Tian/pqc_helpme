import json, secrets, os
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
from sqlalchemy import create_engine, String, Numeric, DateTime, JSON, UniqueConstraint, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
import uuid

class Base(DeclarativeBase): pass
def uid(): return uuid.uuid4().hex
def now(): return datetime.now(timezone.utc)

class Event(Base):
    __tablename__="audit_log"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    topic:Mapped[str]=mapped_column(String,index=True)
    mode:Mapped[str]=mapped_column(String,index=True)
    dedupe_key:Mapped[str]=mapped_column(String,unique=True)
    payload:Mapped[dict]=mapped_column(JSON)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class State(Base):
    __tablename__="runtime_state"
    key:Mapped[str]=mapped_column(String,primary_key=True)
    value:Mapped[dict]=mapped_column(JSON)

class Order(Base):
    __tablename__="orders"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    mode:Mapped[str]=mapped_column(String,index=True)
    symbol:Mapped[str]=mapped_column(String)
    client_order_id:Mapped[str]=mapped_column(String,unique=True)
    side:Mapped[str]=mapped_column(String)
    status:Mapped[str]=mapped_column(String)
    qty:Mapped[Decimal]=mapped_column(Numeric(38,18))
    price:Mapped[Decimal]=mapped_column(Numeric(38,18))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Fill(Base):
    __tablename__="fills"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    order_id:Mapped[str]=mapped_column(String,index=True)
    execution_id:Mapped[str]=mapped_column(String,unique=True)
    mode:Mapped[str]=mapped_column(String,index=True)
    qty:Mapped[Decimal]=mapped_column(Numeric(38,18))
    price:Mapped[Decimal]=mapped_column(Numeric(38,18))
    fee:Mapped[Decimal]=mapped_column(Numeric(38,18))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Ledger(Base):
    __tablename__="ledger_entries"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    transaction_id:Mapped[str]=mapped_column(String,index=True)
    mode:Mapped[str]=mapped_column(String,index=True)
    account:Mapped[str]=mapped_column(String)
    asset:Mapped[str]=mapped_column(String)
    amount:Mapped[Decimal]=mapped_column(Numeric(38,18))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Outbox(Base):
    __tablename__="outbox"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    topic:Mapped[str]=mapped_column(String)
    payload:Mapped[dict]=mapped_column(JSON)
    status:Mapped[str]=mapped_column(String,default="PENDING")

def engine(settings): return create_engine(settings.database_url,pool_pre_ping=True)
def session_factory(settings): return sessionmaker(engine(settings),expire_on_commit=False)
def get_state(db,key,default=None):
    obj=db.get(State,key); return obj.value if obj else default
def set_state(db,key,value):
    obj=db.get(State,key)
    if obj: obj.value=value
    else: db.add(State(key=key,value=value))
def event(db,topic,mode,payload,key=None):
    key=key or uid()
    if db.scalar(select(Event).where(Event.dedupe_key==key)): return False
    db.add(Event(topic=topic,mode=mode,payload=payload,dedupe_key=key)); db.add(Outbox(topic=topic,payload=payload)); return True

def initialize(settings):
    Base.metadata.create_all(engine(settings))
    secret_file=settings.data_dir/"dashboard.secret"
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(32),encoding="utf-8")
        os.chmod(secret_file,0o600)
    with session_factory(settings).begin() as db:
        if get_state(db,"PAPER:portfolio") is None:
            set_state(db,"PAPER:portfolio",{"cash":str(settings.paper_spot_cash_usd),"stock_cash":str(settings.paper_stock_cash_usd),"qty":"0","entry":"0","stop":"0","hwm":"0","entry_at":0})

class Leader:
    def __init__(self,settings): self.settings=settings; self.conn=None
    def acquire(self):
        if not self.settings.database_url.startswith("postgresql"):
            raise RuntimeError("WORKER_REQUIRES_POSTGRES_LEADER_LOCK")
        self.conn=engine(self.settings).connect()
        if not self.conn.scalar(text("SELECT pg_try_advisory_lock(72643591)")):
            self.conn.close(); raise RuntimeError("LEADER_ALREADY_RUNNING")
    def healthy(self):
        if self.conn is None or self.conn.closed or self.conn.invalidated: return False
        try: return self.conn.scalar(text("SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND objid=72643591 AND pid=pg_backend_pid()"))==1
        except Exception: return False
    def close(self):
        if self.conn is not None: self.conn.close()
