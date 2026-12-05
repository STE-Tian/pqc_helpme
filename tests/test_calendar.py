from alphapulse.market.calendar import session_state
def test_us_sessions_dst_holiday_early_close():
    assert session_state('2025-07-04T15:00:00Z')['open'] is False
    assert session_state('2025-01-06T14:40:00Z')['entry'] is False
    assert session_state('2025-01-06T14:46:00Z')['entry'] is True
    assert session_state('2025-07-07T13:46:00Z')['entry'] is True
    assert session_state('2025-11-28T17:45:00Z')['exit_due'] is True
