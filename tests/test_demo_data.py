from exec_assistant_mcp.demo_data import build_week


def test_week_has_realistic_volume():
    week = build_week()
    assert len(week.emails) == 40
    assert len(week.events) == 15
    assert {m.channel for m in week.slack} == {"board-prep", "acme-escalation", "exec-team"}


def test_all_addresses_use_reserved_test_domains():
    week = build_week()
    addresses = {e.sender for e in week.emails} | {a for e in week.emails for a in e.to + e.cc}
    addresses |= {m.user_email for m in week.slack}
    assert all(a.endswith(".test") for a in addresses)
