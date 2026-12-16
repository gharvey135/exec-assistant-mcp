import pytest


def test_creates_draft_addressed_to_last_sender(assistant, world):
    r = assistant.draft_reply("t03", "Marco Bianchi owns the remediation. We will walk you through it at 2pm.")
    assert r["status"] == "draft_created_not_sent"
    assert r["preview"]["to"] == ["maria@acmefreight.test"]
    assert r["preview"]["subject"] == "Re: Shipment API delays - this is now urgent"
    assert r["preview"]["body"].startswith("Hi Maria,")
    assert r["draft_id"] in world.mail.drafts
    assert world.mail.sent == []


def test_skips_own_messages_when_choosing_recipient(assistant, world):
    world.mail.emails.append(type(world.mail.emails[0])(
        id="e99", thread_id="t01", sender="dana@northwind.test", to=["priya@northwind.test"],
        subject="Re: Q4 board deck: finance section draft", body="Looking now.", date=world.week.now,
    ))
    r = assistant.draft_reply("t01", "Net of the credit, please.")
    assert r["preview"]["to"] == ["priya@northwind.test"]


def test_refuses_automated_sender(assistant):
    with pytest.raises(ValueError, match="automated"):
        assistant.draft_reply("t06", "Thanks")


def test_requires_intent(assistant):
    with pytest.raises(ValueError):
        assistant.draft_reply("t01", "   ")


def test_addresses_in_intent_are_not_added(assistant):
    r = assistant.draft_reply("t01", "Also loop in someone@else.test please.")
    assert r["preview"]["to"] == ["priya@northwind.test"]
    assert any("someone@else.test" in w for w in r["warnings"])


def test_unknown_thread(assistant):
    with pytest.raises(KeyError):
        assistant.draft_reply("t404", "hi")
