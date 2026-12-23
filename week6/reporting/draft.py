import re

from ..jira.analysis import KEY
from .models import Item, Sections


def compose(issues, linked, docs, as_of, gaps, *, retrieval=None):
    sections = Sections(progress=[], done=[], blockers=[], risks=[], actions=[], gaps=[])

    def add(section, text, refs, kind="fact"):
        getattr(sections, section).append(Item(text=text, refs=refs, kind=kind))

    if issues is None:
        add("gaps", "Jira unavailable. Sprint counts are unknown.", ["step:sprint"], "gap")
    elif not issues:
        add("progress", "No issues returned for this sprint.", ["step:sprint"])
    else:
        refs = ["jira:" + i["issue_key"] for i in issues]
        done = sum(i["status"] == "Done" for i in issues)
        blocked = sum(i["blocked"] for i in issues)
        overdue = sum(i["overdue"] for i in issues)
        add(
            "progress",
            f"{len(issues)} issues · {done} done · {blocked} blocked · {overdue} overdue",
            refs if len(refs) <= 100 else ["step:sprint"],
        )
        add(
            "gaps",
            "Completion timestamps are unavailable. Done reflects snapshot status only.",
            ["step:sprint"],
            "gap",
        )
    rows = {i["issue_key"]: i for i in (issues or []) + linked}
    for issue in rows.values():
        key = issue["issue_key"]
        ref = "jira:" + key
        summary = f"{key} · {issue['summary']} — {issue['status']}"
        if issue["assignee"]:
            summary += " · " + issue["assignee"]
        if issue["due_date"]:
            summary += " · due " + issue["due_date"]
        if issue["overdue"]:
            summary += " (overdue)"
        if issue in linked:
            summary = "Dependency · " + summary
        if issue["blocked"]:
            note = issue["blocker"] or "No blocker details supplied."
            keys = re.findall(KEY, note)
            if any(k not in rows for k in keys):
                note = "Dependency details require confirmation."
                keys = []
            add("blockers", summary + ". Jira note: " + note, [ref] + ["jira:" + k for k in keys])
            for other in keys:
                if rows[other]["status"] == "Done":
                    add(
                        "gaps",
                        f"{key} references {other}, now Done. Confirm whether the blocker still applies.",
                        [ref, "jira:" + other],
                        "gap",
                    )
        elif issue in linked:
            add("progress", summary, [ref])
        elif issue["status"] == "Done":
            add("done", f"Done as of {as_of} · " + summary, [ref])
        else:
            add("progress", summary, [ref])
    for gap in sorted(set(gaps)):
        add("gaps", gap, ["step:sprint"], "gap")
    if docs is None:
        add(
            "gaps",
            "Project notes unavailable. Project context is unknown.",
            ["step:documents"],
            "gap",
        )
    elif not docs:
        add("gaps", "No relevant approved notes found.", ["step:documents"], "gap")
    if retrieval is not None:
        if docs and retrieval.failed:
            add("gaps", "Document search failed after returning some evidence.", ["step:documents"], "gap")
        for gap in retrieval.gaps:
            keys = list(dict.fromkeys(gap.issue_keys))
            prefix = ", ".join(keys) + " · " if keys else ""
            add(
                "gaps", prefix + gap.missing_evidence,
                ["step:documents", *["jira:" + key for key in keys[:99]]], "gap",
            )
    for ref, doc in (docs or {}).items():
        keys = [key for key in re.findall(KEY, doc["excerpt"]) if key.startswith(doc["project_id"] + "-")]
        if issues is None:
            add("progress", "Project note · “" + doc["excerpt"] + "”", [ref])
            continue
        if keys and not all(k in rows for k in keys):
            continue
        if retrieval is not None:
            keys.extend(key for key, sources in retrieval.sources_by_issue.items() if ref in sources)
        refs = [ref] + ["jira:" + key for key in list(dict.fromkeys(keys))[:99]]
        add("progress", doc["title"] + " · “" + doc["excerpt"] + "”", refs)
    return sections


def validate(sections: Sections, evidence: dict, baseline: Sections):
    for name in ("progress", "done", "blockers", "gaps"):
        if getattr(sections, name) != getattr(baseline, name):
            raise ValueError("Snapshot facts are read-only.")
    for group, kind in ((sections.risks, "inference"), (sections.actions, "proposal")):
        for item in group:
            if item.kind != kind or any(
                r not in evidence or r.startswith("step:") for r in item.refs
            ):
                raise ValueError("Choose a valid supporting source.")
            keys = re.findall(KEY, item.text)
            if any("jira:" + k not in item.refs for k in keys):
                raise ValueError("Issue requires its own citation.")
            prose = re.sub(KEY, "", item.text)
            if re.search(
                r"\d|\b(done|completed|assigned to|due on|status is|is blocked|in progress|in review|to do)\b",
                prose,
                re.IGNORECASE,
            ):
                raise ValueError("Keep dates, counts, assignments and statuses in verified facts.")
    return sections
