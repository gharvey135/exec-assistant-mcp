import pytest


def starts(result):
    return [s["start"] for s in result["slots"]]


def test_two_people_same_zone(assistant):
    r = assistant.find_time(["priya@northwind.test"], 30, "2026-12-17")
    assert starts(r)[0] == "2026-12-17T10:30-05:00"


def test_respects_other_time_zone_working_hours(assistant):
    # Marco is in London: his day ends at 12:00 New York time.
    r = assistant.find_time(["marco@northwind.test"], 60, "2026-12-17")
    assert r["slots"] == []
    assert "busy" in r["explanation"]


def test_no_shared_working_hours_is_explained(assistant):
    r = assistant.find_time(["kenji@northwind.test"], 30, "2026-12-17", "2026-12-18")
    assert r["slots"] == []
    assert "No overlap in working hours" in r["explanation"]


def test_multi_zone_intersection(assistant):
    r = assistant.find_time(["alex@northwind.test", "priya@northwind.test"], 45, "2026-12-18")
    assert starts(r) == ["2026-12-18T16:00-05:00"]
    alex = next(a for a in r["slots"][0]["attendees"] if a["email"] == "alex@northwind.test")
    assert alex["local_time"] == "Fri 13:00-13:45" and alex["within_working_hours"]


def test_never_proposes_past_slots(assistant):
    r = assistant.find_time(["sam@northwind.test"], 30, "today")
    assert starts(r)[0] == "2026-12-16T09:30-05:00"
    assert all(s >= "2026-12-16T07:30" for s in starts(r))


def test_slots_do_not_overlap_each_other(assistant):
    r = assistant.find_time(["lena@northwind.test"], 60, "2026-12-17", "2026-12-18", max_results=5)
    pairs = [(s["start"], s["end"]) for s in r["slots"]]
    assert all(a[1] <= b[0] for a, b in zip(pairs, pairs[1:]))


def test_unknown_external_is_reported(assistant):
    r = assistant.find_time(["newperson@partner.test"], 30, "2026-12-17")
    assert r["availability_unknown"] == ["newperson@partner.test"]
    assert r["working_hours_assumed"] == ["newperson@partner.test"]


def test_tentative_hold_blocks_time(assistant):
    assistant.propose_meeting("Focus", [], "2026-12-17T10:30", 30)
    r = assistant.find_time(["priya@northwind.test"], 30, "2026-12-17")
    assert starts(r)[0] != "2026-12-17T10:30-05:00"


def test_rejects_bad_duration_and_huge_window(assistant):
    with pytest.raises(ValueError):
        assistant.find_time(["sam@northwind.test"], 0, "2026-12-17")
    with pytest.raises(ValueError):
        assistant.find_time(["sam@northwind.test"], 30, "2026-12-17", "2027-02-01")
