def meeting(brief, event_id):
    return next(m for m in brief["meetings"] if m["event_id"] == event_id)


def test_brief_lists_the_days_meetings_in_order(assistant):
    b = assistant.brief_me("today")
    assert b["date"] == "2026-12-16"
    assert [m["event_id"] for m in b["meetings"]] == ["m05", "m06", "m07", "m08", "m09"]


def test_attendees_show_local_time_and_hours(assistant):
    m = meeting(assistant.brief_me("2026-12-16"), "m08")
    marco = next(a for a in m["attendees"] if a["email"] == "marco@northwind.test")
    assert marco["local_time"] == "Wed 19:00-20:00"
    assert marco["within_working_hours"] is False


def test_board_prep_pulls_related_email_and_slack(assistant):
    m = meeting(assistant.brief_me("2026-12-16"), "m06")
    threads = {t["thread_id"] for t in m["related_email_threads"]}
    assert {"t01", "t02", "t34"} <= threads
    assert {"s02", "s04"} <= {s["message_id"] for s in m["related_slack"]}


def test_threads_awaiting_reply_are_marked(assistant):
    m = meeting(assistant.brief_me("2026-12-16"), "m06")
    t01 = next(t for t in m["related_email_threads"] if t["thread_id"] == "t01")
    assert t01["awaiting_exec_reply"] is True


def test_content_is_quoted_untrusted(assistant):
    b = assistant.brief_me("2026-12-16")
    for m in b["meetings"]:
        for t in m["related_email_threads"]:
            assert t["latest"]["body"]["trust"] == "untrusted"
        for s in m["related_slack"]:
            assert s["text"]["text"].startswith("<untrusted ")


def test_flagged_term_sheet_email_is_surfaced_with_flag(assistant):
    b = assistant.brief_me("2026-12-16")
    m = meeting(b, "m09")
    t37 = next(t for t in m["related_email_threads"] if t["thread_id"] == "t37")
    assert t37["latest"]["body"]["suspected_injection"] is True
    assert b["suspected_injection_items"] >= 1


def test_empty_day(assistant):
    b = assistant.brief_me("2026-12-19")
    assert b["meeting_count"] == 0
