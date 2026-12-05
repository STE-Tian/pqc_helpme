from dataclasses import dataclass

@dataclass
class StockMomentum:
    state: str = "WATCH"
    since: int = 0
    trigger: float = 0
    cooldown_until: int = 0
    reason: str = "WAIT_DATA"
    def step(self,f):
        required={"available_at","r15","rvol15","ema7","ema25","relative_qqq","breadth_count","breadth_up","spread_bps","rth_entry","close","prior_high","regime","history_days"}
        if not required.issubset(f) or any(f[k] is None for k in required):
            self.reason="REQUIRED_FEATURE_MISSING"; return False
        t=f["available_at"]
        if t<self.cooldown_until: return False
        if f["history_days"]<20 or not f["rth_entry"] or f["regime"] in ("UNKNOWN","PANIC","BEAR"):
            self.reason="SESSION_HISTORY_OR_REGIME"; return False
        if self.state in ("WATCH","COOLDOWN"):
            if f["r15"]>=.015 and f["rvol15"]>=2 and f["ema7"]>f["ema25"] and f["relative_qqq"]>=.005 and f["breadth_count"]>=3 and f["breadth_up"]>=2 and f["breadth_up"]/f["breadth_count"]>=.5:
                self.state="IGNITION"; self.since=t; self.trigger=f["close"]
            return False
        if t-self.since>3600000 or f["close"]>self.trigger*1.05:
            self.state="WATCH"; self.reason="EXPIRED_OR_EXTENDED"; return False
        if f["close"]>f["prior_high"] and f["rvol15"]>=2 and f["spread_bps"]<=30 and t>self.since:
            self.state="CONFIRM"; self.reason="DIRECT_BREAKOUT"; return True
        return False
