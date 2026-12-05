import pandas as pd
import exchange_calendars as xc
def session_state(timestamp):
    t=pd.Timestamp(timestamp)
    if t.tzinfo is None: raise ValueError("TIMEZONE_REQUIRED")
    t=t.tz_convert("UTC"); cal=xc.get_calendar("XNYS")
    session=t.tz_convert("America/New_York").normalize().tz_localize(None)
    if not cal.is_session(session): return {"open":False,"entry":False,"exit_due":False}
    opening,closing=cal.session_open(session),cal.session_close(session)
    return {"open":opening<=t<closing,"entry":opening+pd.Timedelta(minutes=15)<=t<closing-pd.Timedelta(minutes=45),"exit_due":closing-pd.Timedelta(minutes=20)<=t<closing,"residual_alert":closing-pd.Timedelta(minutes=5)<=t<closing,"close":closing.isoformat()}
