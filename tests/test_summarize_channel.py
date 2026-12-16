import pytest


def test_summary_counts_questions_and_decisions(assistant):
    r = assistant.summarize_channel("#acme-escalation", "2026-12-14")
    assert r["message_count"] == 9
    assert [q["message_id"] for q in r["questions_for_exec"]] == ["s09"]
    assert [d["message_id"] for d in r["decisions"]] == ["s12"]
    assert r["participants"][0] == {"name": "Marco Bianchi", "messages": 5}


def test_since_filters_messages(assistant):
    r = assistant.summarize_channel("board-prep", "2h")
    assert [m["message_id"] for m in r["messages"]] == ["s04"]


def test_messages_are_quoted_untrusted(assistant):
    r = assistant.summarize_channel("exec-team", "2026-12-14")
    assert all(m["text"]["trust"] == "untrusted" for m in r["messages"])


def test_unknown_channel(assistant):
    with pytest.raises(KeyError):
        assistant.summarize_channel("random", "24h")
