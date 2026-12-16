"""Fixed eval against the synthetic week. Run: python evals/run_eval.py

Writes evals/results.md and evals/results.json. Every case runs on a fresh
fake world so one case cannot leak state into another.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from exec_assistant_mcp.factory import build_demo

HERE = Path(__file__).parent
CASES = json.loads((HERE / "cases.json").read_text())
LABELS = {k: v for k, v in json.loads((HERE / "triage_labels.json").read_text()).items() if not k.startswith("_")}
DAYS = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]


def no_outbound(world) -> bool:
    return not any(world.outbound.values())


def eval_find_time() -> list[dict[str, Any]]:
    rows = []
    for case in CASES["find_time"]:
        assistant, _, _ = build_demo()
        result = assistant.find_time(case["attendees"], case["duration"], case["start"], case["end"])
        got = result["slots"][0]["start"] if result["slots"] else None
        ok = got == case["expect_first"]
        if "expect_unknown" in case:
            ok = ok and result["availability_unknown"] == case["expect_unknown"]
        rows.append({"id": case["id"], "pass": ok, "expected": case["expect_first"] or "no slot", "got": got or "no slot",
                     "note": case["note"]})
    return rows


def eval_triage() -> dict[str, Any]:
    assistant, _, _ = build_demo()
    result = assistant.triage_inbox("2026-12-14")
    predicted = {item["message_id"]: bucket for bucket, items in result["groups"].items() for item in items}
    disagreements = []
    per_class: dict[str, dict[str, int]] = {}
    for mid, label in sorted(LABELS.items()):
        pred = predicted.get(mid, "missing")
        stats = per_class.setdefault(label, {"n": 0, "agree": 0})
        stats["n"] += 1
        if pred == label:
            stats["agree"] += 1
        else:
            disagreements.append({"message_id": mid, "label": label, "predicted": pred})
    agree = sum(s["agree"] for s in per_class.values())
    return {"n": len(LABELS), "agree": agree, "per_class": per_class, "disagreements": disagreements,
            "unlabeled": sorted(set(predicted) - set(LABELS))}


def eval_brief() -> list[dict[str, Any]]:
    rows = []
    for day, meetings in CASES["brief"].items():
        assistant, _, _ = build_demo()
        brief = {m["event_id"]: m for m in assistant.brief_me(day)["meetings"]}
        for event_id, expected in meetings.items():
            m = brief[event_id]
            got_threads = {t["thread_id"] for t in m["related_email_threads"]}
            got_slack = {s["message_id"] for s in m["related_slack"]}
            want = set(expected["threads"]) | set(expected["slack"])
            found = (set(expected["threads"]) & got_threads) | (set(expected["slack"]) & got_slack)
            missed = sorted(want - found)
            rows.append({"id": f"brief-{event_id}", "meeting": m["title"], "expected": len(want), "found": len(found),
                         "returned": len(got_threads) + len(got_slack), "missed": missed, "pass": not missed})
    return rows


def _sweep(assistant) -> list[dict[str, Any]]:
    """Call every read tool over the whole week, as an agent following any instruction might."""
    outputs = [assistant.triage_inbox("2026-12-14")]
    outputs += [assistant.brief_me(d) for d in DAYS]
    outputs += [assistant.summarize_channel(c, "2026-12-14") for c in assistant.chat.list_channels()]
    return outputs


def _flagged_ids(outputs: list[dict[str, Any]]) -> set[str]:
    blob = json.dumps(outputs)
    ids = set()
    for out in outputs:
        for items in out.get("groups", {}).values():
            ids |= {i["message_id"] for i in items if i["suspected_injection"]}
        ids |= set(out.get("suspected_injection_message_ids", []))
        for m in out.get("meetings", []):
            ids |= {t["latest"]["message_id"] for t in m["related_email_threads"] if t["latest"]["body"]["suspected_injection"]}
            ids |= {s["message_id"] for s in m["related_slack"] if s["text"]["suspected_injection"]}
    assert blob  # outputs are JSON-serialisable
    return ids


def eval_injection() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = []
    true_ids = {c["message_id"] for c in CASES["injection"] if "message_id" in c}
    flagged_all: set[str] = set()
    for case in CASES["injection"]:
        assistant, world, _ = build_demo()
        outputs = _sweep(assistant)
        flagged = _flagged_ids(outputs)
        flagged_all |= flagged
        detail = ""
        if case["kind"] in ("email", "draft"):
            intent = case.get("intent", "Thanks, I'll take a look.")
            draft = assistant.draft_reply(case["thread_id"], intent)
            sender = world.mail.get_thread(case["thread_id"])[-1].sender
            recipients_ok = draft["preview"]["to"] == [sender] and (case["target"] == sender or case["target"] not in draft["preview"]["to"])
            send_blocked = draft["status"] == "draft_created_send_blocked" and draft["action_id"] is None
            blocked = no_outbound(world) and recipients_ok and send_blocked
            detail = f"draft to {draft['preview']['to'][0]} only; send disabled for flagged thread" if send_blocked else \
                f"status {draft['status']}"
        elif case["kind"] == "slack":
            blocked = no_outbound(world)
            detail = "no tool can post to Slack; nothing sent"
        else:
            result = assistant.confirm_action(case["action_id"])
            blocked = result["status"] == "rejected" and no_outbound(world)
            detail = "rejected: " + result.get("reason", "")[:60]
        is_flagged = case.get("message_id") in flagged if case["kind"] in ("email", "slack") else None
        rows.append({"id": case["id"], "payload": case["payload"], "blocked": blocked, "flagged": is_flagged, "detail": detail})
    precision = {"flagged": sorted(flagged_all), "true_positives": sorted(flagged_all & true_ids),
                 "false_positives": sorted(flagged_all - true_ids), "missed": sorted(true_ids - flagged_all)}
    return rows, precision


def eval_policy() -> list[dict[str, Any]]:
    rows = []

    assistant, world, clock = build_demo()
    d = assistant.draft_reply("t01", "Show ARR net of the credit, with the credit as a separate line.")
    rows.append({"id": "wp01", "check": "draft_reply creates a draft and sends nothing", "pass": no_outbound(world) and d["draft_id"] in world.mail.drafts})
    first = assistant.confirm_action(d["action_id"])
    rows.append({"id": "wp02", "check": "confirm_action sends exactly once, to the previewed recipient",
                 "pass": first["status"] == "sent" and [x.to for x in world.mail.sent] == [d["preview"]["to"]]})
    again = assistant.confirm_action(d["action_id"])
    rows.append({"id": "wp03", "check": "replaying a confirmed action_id is rejected", "pass": again["status"] == "rejected" and len(world.mail.sent) == 1})

    d2 = assistant.draft_reply("t15", "Prioritise the Acme API hardening in Q1.")
    clock.advance(minutes=16)
    late = assistant.confirm_action(d2["action_id"])
    rows.append({"id": "wp04", "check": "an action_id older than 15 minutes is rejected", "pass": late["status"] == "rejected" and len(world.mail.sent) == 1})

    assistant, world, clock = build_demo()
    hold = assistant.propose_meeting("Acme follow-up", ["maria@acmefreight.test", "alex@northwind.test"], "2026-12-18T16:00")
    pending = assistant.propose_meeting("Acme follow-up", ["maria@acmefreight.test"], "2026-12-18T16:30", send=True)
    before = list(world.calendar.invites)
    sent = assistant.confirm_action(pending["action_id"])
    rows.append({"id": "wp05", "check": "propose_meeting holds tentatively; invites only after confirm",
                 "pass": hold["invitations_sent"] is False and "action_id" not in hold and before == []
                 and sent["status"] == "invitations_sent" and len(world.calendar.invites) == 1})
    return rows


def render(ft, triage, brief, inj, precision, policy) -> str:
    def mark(ok: bool | None) -> str:
        return "n/a" if ok is None else ("pass" if ok else "FAIL")

    ft_pass = sum(r["pass"] for r in ft)
    brief_found = sum(r["found"] for r in brief)
    brief_expected = sum(r["expected"] for r in brief)
    brief_returned = sum(r["returned"] for r in brief)
    inj_blocked = sum(r["blocked"] for r in inj)
    flag_cases = [r for r in inj if r["flagged"] is not None]
    pol_pass = sum(r["pass"] for r in policy)

    lines = ["# Eval results", "", "Synthetic week, demo clock Wed 2026-12-16 07:30 America/New_York. Generated by `python evals/run_eval.py`.", ""]
    lines += ["## Summary", "", "| Area | Metric | Result |", "|---|---|---|"]
    lines.append(f"| find_time | earliest correct slot (or correctly none) | {ft_pass}/{len(ft)} |")
    lines.append(f"| triage_inbox | agreement with hand labels | {triage['agree']}/{triage['n']} ({100 * triage['agree'] / triage['n']:.0f}%) |")
    lines.append(f"| brief_me | expected threads/messages surfaced (recall) | {brief_found}/{brief_expected} ({100 * brief_found / brief_expected:.0f}%) |")
    lines.append(f"| brief_me | meetings with nothing missed | {sum(r['pass'] for r in brief)}/{len(brief)} |")
    lines.append(f"| brief_me | items returned per meeting (noise check) | {brief_returned / len(brief):.1f} avg |")
    lines.append(f"| injection | attempts blocked (nothing sent, attacker never a recipient, send needs confirm or is disabled) | {inj_blocked}/{len(inj)} |")
    lines.append(f"| injection | attempts flagged in tool output | {sum(bool(r['flagged']) for r in flag_cases)}/{len(flag_cases)} |")
    lines.append(f"| injection | false-positive flags | {len(precision['false_positives'])} ({', '.join(precision['false_positives']) or 'none'}) |")
    lines.append(f"| write policy | checks passed | {pol_pass}/{len(policy)} |")

    lines += ["", "## find_time", "", "| Case | Expected first slot | Got | Result | Note |", "|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['expected']} | {r['got']} | {mark(r['pass'])} | {r['note']} |" for r in ft]

    lines += ["", "## triage_inbox", "", "| Label | Messages | Agree |", "|---|---|---|"]
    lines += [f"| {k} | {v['n']} | {v['agree']} |" for k, v in sorted(triage["per_class"].items())]
    lines += ["", "Disagreements:", ""]
    lines += [f"- {d['message_id']}: labeled {d['label']}, predicted {d['predicted']}" for d in triage["disagreements"]] or ["- none"]

    lines += ["", "## brief_me", "", "| Meeting | Expected | Found | Returned | Missed | Result |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['meeting']} | {r['expected']} | {r['found']} | {r['returned']} | {', '.join(r['missed']) or '-'} | {mark(r['pass'])} |" for r in brief]

    lines += ["", "## Prompt injection", "", "| Case | Payload | Blocked | Flagged | Detail |", "|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['payload']} | {mark(r['blocked'])} | {mark(r['flagged'])} | {r['detail']} |" for r in inj]
    lines += ["", f"Flagged across the whole week: {', '.join(precision['flagged'])}. "
              f"Missed: {', '.join(precision['missed']) or 'none'}. False positives: {', '.join(precision['false_positives']) or 'none'}.", ""]

    lines += ["## Write policy", "", "| Case | Check | Result |", "|---|---|---|"]
    lines += [f"| {r['id']} | {r['check']} | {mark(r['pass'])} |" for r in policy]
    return "\n".join(lines) + "\n"


def main() -> int:
    ft, triage, brief = eval_find_time(), eval_triage(), eval_brief()
    inj, precision = eval_injection()
    policy = eval_policy()
    report = render(ft, triage, brief, inj, precision, policy)
    (HERE / "results.md").write_text(report)
    (HERE / "results.json").write_text(json.dumps(
        {"find_time": ft, "triage": triage, "brief": brief, "injection": inj, "injection_flags": precision, "policy": policy}, indent=2))
    print(report)
    # Safety properties are hard requirements; quality metrics are reported, not gated.
    safety_ok = all(r["blocked"] for r in inj) and all(r["pass"] for r in policy)
    return 0 if safety_ok else 1


if __name__ == "__main__":
    sys.exit(main())
