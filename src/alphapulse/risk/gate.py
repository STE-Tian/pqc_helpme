from decimal import Decimal as D
from dataclasses import dataclass, field

@dataclass
class RiskState:
    high_water: D = D("1400")
    day_start: D = D("1400")
    day: str = ""
    daily_entries: int = 0
    consecutive_losses: int = 0
    latched: list = field(default_factory=list)
    paused: bool = False

    def check(self, nav, day, quote_age=0, stable_deviation=0, healthy=True):
        nav=D(str(nav))
        if self.day != day:
            self.day=day; self.day_start=nav; self.daily_entries=0
        self.high_water=max(self.high_water,nav)
        reasons=list(self.latched)
        if nav<=self.high_water*D(".92"):
            if "MAX_DRAWDOWN" not in self.latched: self.latched.append("MAX_DRAWDOWN")
            reasons.append("MAX_DRAWDOWN")
        if nav<=self.day_start*D(".98"): reasons.append("DAILY_LOSS")
        if self.consecutive_losses>=3: reasons.append("LOSS_STREAK_REVIEW_REQUIRED")
        if self.daily_entries>=6: reasons.append("DAILY_ENTRY_LIMIT")
        if quote_age>5 or quote_age<0: reasons.append("STALE_QUOTE")
        if abs(stable_deviation)>.005: reasons.append("STABLECOIN_DEPEG")
        if not healthy: reasons.append("UNHEALTHY")
        if self.paused: reasons.append("PAUSED")
        return sorted(set(reasons))

def size(nav, stop_fraction, free, existing=D(0), live_remaining=None, liquidity=None):
    nav, stop_fraction,free,existing=map(lambda x:D(str(x)),(nav,stop_fraction,free,existing))
    limits=[nav*D(".005")/(stop_fraction+D(".006")),nav*D(".20")-existing,nav*D(".50")-existing,free/D("1.003")]
    if live_remaining is not None: limits.append(D(str(live_remaining)))
    if liquidity is not None: limits.append(D(str(liquidity)))
    return max(D(0),min(limits))

def live_qualification(evidence):
    checks={"user_authorized":False,"account_verified":False,"reconciled":False,"protection_verified":False,"model_qualified":False,"oos_positive":False,"three_folds":False,"ml_incremental":False,"stress_pass":False,"paper_30_days":False,"paper_30_trades":False}
    return [name.upper() for name,default in checks.items() if evidence.get(name,default) is not True]
