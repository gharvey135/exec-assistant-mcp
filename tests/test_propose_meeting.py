def test_default_is_tentative_hold_without_invites(assistant, world):
    r = assistant.propose_meeting("Acme follow-up", ["maria@acmefreight.test"], "2026-12-18T16:00", 30)
    assert r["status"] == "tentative_hold_created" and r["invitations_sent"] is False
    assert "action_id" not in r
    hold = next(e for e in world.calendar.events if e.id == r["event_id"])
    assert hold.status == "tentative"
    assert hold.attendees == ["dana@northwind.test"]
    assert hold.proposed_attendees == ["maria@acmefreight.test"]
    assert world.calendar.invites == []


def test_send_true_still_needs_confirm(assistant, world):
    r = assistant.propose_meeting("Acme follow-up", ["maria@acmefreight.test"], "2026-12-18T16:00", 30, send=True)
    assert r["action_id"].startswith("act_")
    assert r["invitations_sent"] is False
    assert world.calendar.invites == []
    done = assistant.confirm_action(r["action_id"])
    assert done["status"] == "invitations_sent"
    assert world.calendar.invites == [(r["event_id"], ["maria@acmefreight.test"])]


def test_reports_conflicts(assistant):
    r = assistant.propose_meeting("Clash", ["priya@northwind.test"], "2026-12-17T11:00", 30)
    assert [c["event_id"] for c in r["exec_conflicts"]] == ["m11"]
    assert r["attendee_conflicts"] == ["priya@northwind.test"]
