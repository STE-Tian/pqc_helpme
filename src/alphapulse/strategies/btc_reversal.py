from dataclasses import dataclass, field
import math

@dataclass
class BTCReversal:
    state: str = "NORMAL"
    since: int = 0
    low: float = float("inf")
    pivots: list = field(default_factory=list)
    highs: list = field(default_factory=list)
    cooldown_until: int = 0
    panic_until: int = 0
    reason: str = "WAIT_OVERSOLD"

    def step(self, f):
        t=int(f["available_at"])
        if f["r1h"]<=-.07: self.panic_until=t+1800000
        if not f["valid"] or not math.isfinite(f["r7d"]):
            self.reason="INCOMPLETE_HISTORY"; return False
        if t<self.cooldown_until:
            self.state="COOLDOWN"; return False
        if self.state=="COOLDOWN": self.state="NORMAL"
        if self.state=="NORMAL":
            if (f["r24"]<=-.05 or f["r7d"]<=-.12) and f["recent_rsi"]<=30:
                self.state="OVERSOLD"; self.since=t; self.low=f["low"]; self.pivots=[]; self.highs=[]
            return False
        if t-self.since>48*3600000:
            self.state="NORMAL"; self.reason="EXPIRED"; return False
        if f["low"]<self.low:
            self.low=f["low"]; self.pivots=[]; self.highs=[]; self.since=t; self.state="OVERSOLD"
        self.highs.append((t,f["high"]))
        if math.isfinite(f["pivot_low"]):
            self.pivots.append((t-2*900000,f["pivot_low"]))
        if t-self.since>=3*900000: self.state="BASE_BUILDING"
        if self.state=="BASE_BUILDING" and len(self.pivots)>=2:
            a,b=self.pivots[-2:]
            between=[h for ht,h in self.highs if a[0]<ht<=b[0]]
            if b[1]>a[1] and between and f["close"]>max(between) and f["rsi"]>=35 and f["buy_ratio"]>=.55 and f["rvol"]>=1.2 and t>=self.panic_until:
                distance=max(.02,min(.04,1.5*f["atr"]/f["close"]))
                if (f["close"]-b[1])/f["close"]>distance:
                    self.reason="STRUCTURE_STOP_TOO_FAR"; return False
                self.state="CONFIRMED"; self.reason="HIGHER_LOW_BREAKOUT"; return True
        self.reason="WAIT_STRUCTURE_CONFIRMATION"; return False

    def entered(self): self.state="LONG"
    def exited(self,t):
        self.state="COOLDOWN"; self.cooldown_until=int(t)+4*3600000
