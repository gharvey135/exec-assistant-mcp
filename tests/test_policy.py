from exec_assistant_mcp.policy import ActionLedger


def test_confirm_sends_exactly_once(assistant, world):
    d = assistant.draft_reply("t15", "Hardening first.")
    assert assistant.confirm_action(d["action_id"])["status"] == "sent"
    assert [s.to for s in world.mail.sent] == [["alex@northwind.test"]]
    replay = assistant.confirm_action(d["action_id"])
    assert replay["status"] == "rejected" and "already executed" in replay["reason"]
    assert len(world.mail.sent) == 1


def test_expired_actions_are_rejected(assistant, world, clock):
    d = assistant.draft_reply("t15", "Hardening first.")
    clock.advance(minutes=16)
    r = assistant.confirm_action(d["action_id"])
    assert r["status"] == "rejected" and "expired" in r["reason"]
    assert world.mail.sent == []


def test_unknown_and_cancelled_actions_are_rejected(assistant, world):
    assert assistant.confirm_action("act_deadbeef")["status"] == "rejected"
    d = assistant.draft_reply("t15", "Hardening first.")
    assert assistant.cancel_action(d["action_id"])["status"] == "cancelled"
    assert assistant.confirm_action(d["action_id"])["status"] == "rejected"
    assert world.mail.sent == []


def test_pending_list_and_audit_trail(assistant):
    d = assistant.draft_reply("t15", "Hardening first.")
    pending = assistant.list_pending_actions()["pending"]
    assert [p["action_id"] for p in pending] == [d["action_id"]]
    assistant.confirm_action(d["action_id"])
    events = [a["event"] for a in assistant.ledger.audit]
    assert events == ["proposed", "executed"]


def test_action_ids_are_unguessable(clock):
    ledger = ActionLedger(clock=clock)
    ids = {ledger.propose("send_draft", {}, {}).id for _ in range(50)}
    assert len(ids) == 50 and all(len(i) == len("act_") + 32 for i in ids)


def test_send_refused_if_recipients_drift(assistant, world):
    d = assistant.draft_reply("t15", "Hardening first.")
    assistant.ledger.actions[d["action_id"]].payload["to"] = ["x@evil.test"]
    r = assistant.confirm_action(d["action_id"])
    assert r["status"] == "rejected"
    assert world.mail.sent == []
