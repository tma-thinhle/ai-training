"""Score the observable Jira behavior independently of prose review."""


def score(case, row, traces, result):
    expected = case["expected_calls"]
    actual = [{"tool": entry["tool"], "arguments": entry.get("arguments")} for entry in traces]
    refs = {entry["evidence_ref"] for entry in (result or {}).get("evidence", [])}
    row["selection_correct"] = actual[:1] == expected[:1]
    path_matches = actual == expected
    if case.get("unordered_followups"):
        path_matches = (row["selection_correct"] and len(actual) == len(expected)
                        and all(call in actual[1:] for call in expected[1:]))
    if "max_tool_calls" in case:
        path_matches = (row["selection_correct"] and len(actual) <= case["max_tool_calls"]
                        and len({str(call) for call in actual}) == len(actual)
                        and all(call in actual for call in expected))
    row["tool_path_correct"] = path_matches
    row["evidence_correct"] = set(case["expected_evidence_refs"]).issubset(refs) if case["expected_evidence_refs"] else not refs
    row["reason_correct"] = (case.get("expected_reason") is None or
                             (result or {}).get("decision", {}).get("reason") == case["expected_reason"])
    row["behavior_correct"] = (row["outcome"] == row["expected_outcome"] and row["tool_path_correct"]
                               and row["evidence_correct"] and row["reason_correct"])
