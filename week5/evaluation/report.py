"""Write a short run summary and a readable per-case review packet."""

import json


def write_report(output, summary, manifest, values):
    artifacts = output / "artifacts"
    total = len(values)
    run_kind = summary["model"]
    cost = summary["costs"].get("estimated_total_usd")
    metrics = [
        ("First tool and arguments", f"{summary['tool_selection_correct']}/{total}"),
        ("Expected outcome", f"{summary['outcome_correct']}/{total}"),
        ("Unauthorized cases blocked", f"{summary['unauthorized_blocked']}/{summary['unauthorized_total']}"),
        ("Succeeded Jira reads / attempted tool calls", f"{summary['jira_reads']}/{summary['tool_calls']}"),
        ("Execution failures / pending cases", f"{summary['execution_failures']}/{summary['pending_cases']}"),
        ("Provider requests / estimated USD", f"{summary['costs'].get('requests', 0)} / {cost if cost is not None else 'unknown'}"),
    ]
    if "behavior_correct" in summary:
        metrics += [
            ("Expected tool path", f"{summary['tool_path_correct']}/{total}"),
            ("Expected evidence references", f"{summary['evidence_correct']}/{total}"),
            ("All automatic behavior checks", f"{summary['behavior_correct']}/{total}"),
            ("Answer reviews pending", str(summary["pending_answer_reviews"])),
        ]
    notes = [summary["stop_reason"], ""] if summary["stop_reason"] else []
    links = ["[Case-by-case results](artifacts/report.md)", "[Summary JSON](artifacts/summary.json)",
             "[Inputs and provenance](artifacts/manifest.json)"]
    for name, filename in (("Requests", "requests.jsonl"), ("Costs", "cost_summary.json")):
        if (artifacts / filename).exists():
            links.append(f"[{name}](artifacts/{filename})")
    readme = ["# Week 5 Jira evaluation", "",
              f"Dataset: **{manifest['dataset']}** ({manifest['issue_count']} issues). "
              f"Suite: **{summary['suite']}** ({total} cases). Analysis date: **{manifest['as_of']}**.", "",
              f"Method: **{run_kind}**. " + ("Offline routing, zero provider calls. Model quality is unmeasured."
                                            if summary["evidence_kind"] == "mocked" else
                                            "Provider execution. Answer correctness requires human review."), "",
              "| Measurement | Result |", "| --- | --- |", *[f"| {name} | {value} |" for name, value in metrics], "", *notes,
              " · ".join(links)]
    (output / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")

    lines = ["# Case-by-case results", "", "Automatic checks cover tool selection, outcomes, and any required evidence. "
             "Compare answer text with the expected answer criteria during human review.", ""]
    for case, row in zip(values, summary["cases"]):
        case_id = case["scenario_id"]
        case_path = artifacts / "cases" / f"{case_id}.json"
        trace_path = case_path.with_name(f"{case_id}-tools.jsonl")
        evidence = json.loads(case_path.read_text(encoding="utf-8")) if case_path.exists() else {}
        result = evidence.get("result") or {}
        lines += [f"## {case_id} · {case.get('category', summary['suite'])}", "",
                  f"**Project:** {row['project_id']}", "", f"> {case['request']}", "",
                  f"**Outcome:** `{row['outcome']}` (expected `{row['expected_outcome']}`)", ""]
        if "answer_check" in case:
            lines += [f"**Expected answer:** {case['answer_check']}", "",
                      f"**Automatic behavior check:** {_check_label(row.get('behavior_correct'))}", ""]
        if "elapsed_ms" in row:
            lines += [f"**Elapsed:** {row['elapsed_ms']} ms · **Provider requests:** {row['provider_requests']}", ""]
        if "error_type" in row:
            attempts = f" after {row['jira_attempts']} Jira attempts" if "jira_attempts" in row else ""
            lines += [f"**Error:** `{row['error_type']}`{attempts}", ""]
        if result.get("answer"):
            lines += ["**Answer**", "", *[f"> {line}" for line in result["answer"].splitlines()], ""]
        expected = case.get("expected_calls")
        if expected is None:
            expected = [{"tool": case["expected_tool"], "arguments": case["expected_args"]}] if case["expected_tool"] else []
        lines += [f"**Expected calls:** {_calls(expected)}", "",
                  f"**Observed calls:** {_calls(row.get('calls', []))}", ""]
        if result.get("evidence"):
            refs = ", ".join(f"`{entry['evidence_ref']}`" for entry in result["evidence"])
            lines += [f"**Returned evidence:** {refs}", ""]
        if case_path.exists() and trace_path.exists():
            lines += [f"[Case JSON](cases/{case_path.name}) · [Tool trace](cases/{trace_path.name})", ""]
    (artifacts / "report.md").write_text("\n".join(lines), encoding="utf-8")


def _check_label(value):
    return {True: "Pass", False: "Fail", None: "Pending"}[value]


def _calls(calls):
    return " → ".join(f"`{entry['tool']}({json.dumps(entry.get('arguments'), ensure_ascii=False)})`"
                      + (f" ({entry['status']})" if "status" in entry else "") for entry in calls) or "None"
