# Evaluation and review

| File | Job |
| --- | --- |
| [run.py](run.py) | Offline plan or explicitly bounded retrieval/model execution |
| [evaluate.py](evaluate.py) | Save attempts, calculate manually reviewed scores and write readable evidence |
| [long_data.py](long_data.py) | Prepare isolated long fixtures and validate saved question-vector reuse offline |

Results follow the [report convention](../reports/README.md): starter documents,
additional negative cases and selected submission evidence have separate folders.
Each run's README records its data, method, measured results, cost and evidence links.

## Run and save

These commands are offline and make no database or model calls:

```powershell
python -m week4.evaluation.run --case RAG-01
python -m week4.evaluation.run --suite negative
python -m week4.evaluation.run --suite long
python -m week4.evaluation.evaluate prepare
python -m week4.evaluation.evaluate prepare --suite negative
```

Preparation creates an ignored `week4/runs/evaluation-<id>/` packet. It contains
the fixture manifest, one case file per question, `report.md` and `summary.json`.
Preparation does not execute cases. The default evidence kind is `mocked`;
`--evidence-kind real_provider` is only a provenance declaration.

Actual execution additionally requires explicit paid-call approval, `--execute`,
`--allow-provider`, `--max-requests`, `--max-input-tokens` and `--max-output-tokens`.
All budgets default to zero. Keep the approved scope small and explicit.
The previous one-question approval is consumed; it does not authorize another run.

The [long-document suite](../../data/week4/long/README.md) uses 40 existing harder
questions and ten documents under `W4-LONG-*` projects with dedicated readers.
Its 40-case correctness denominator and actual citation-pair denominator stay
separate from canonical scores. Required-evidence coverage checks the union of
retrieved source ranges, including multi-document questions. It is a diagnostic;
reference answers/quotes never enter search filters or the model prompt. All 40
cases are answerable, so this suite does not measure abstention or security.

Before creating a provider client, read-only preflight checks selected actors'
exact active memberships and expected corpus text/settings. It does not repair
data or change grants. These checks are a snapshot, not a lock on future changes.

The runner uses trusted fixture identities and normal RAG helpers. It does not
exercise HTTP bearer authentication. Expected answers and source labels never
select passages or enter the model prompt. Access is checked before embedding,
in retrieval and before saving a successful answer; database connections close
before model calls.

Exact repeated questions reuse a vector within a run. `--query-cache <path>` can
reuse a previous packet's `query_embeddings.json` after text/model/dimension/vector
checks; cache metadata cannot independently prove model provenance. Answers are
not replayed. Successful question vectors are saved even if later work fails.

Attempts have no retries. Known-usage invalid replies can be retained while later
cases continue. Backend failure, preparation failure, unknown usage or a run limit
stops the batch. Unattempted cases stay pending; retries use a new packet.
Input reservations use local text/schema estimates plus 64 framing tokens; the
budget charges the larger of estimated and known input. Unknown output reserves
the full allowance. An actual overage stops later calls but cannot undo that bill.

Execution adds `run.json`, `preflight.json` and per-case execution details.
`requests.jsonl` records each attempted embedding/answer with case ID, usage,
price snapshot and estimated USD. The report and run metadata include cost totals.
Mock estimates remain labeled; unknown costs prevent a complete total. See
[request costs](../README.md#request-costs).
`finished` means selected attempts finished, not that they passed. Raw replies,
exact passages, failures and known/unknown usage are retained. Do not expose these
operator files through the API. Concurrent writers to a packet are unsupported.

## Manual scoring

Edit only the `review` section in each case JSON. Preserve labels and evidence.
Review each answer against the question and evidence, then mark each claim/source
association as supporting or not supporting. Uncertain decisions stay null with
notes. No AI judge is used.

Regenerate a packet's report with:

```powershell
python -m week4.evaluation.evaluate report <packet-directory>
```

For organized reports, `<packet-directory>` is the run's `artifacts/` directory.

| Measure | Denominator and rule |
| --- | --- |
| Correct outcomes | All 30 canonical cases; at least 26 correct meets 85% |
| Factual answer correctness | The 24 answerable cases, reported separately |
| Citation support | Supported claim/source associations divided by all associations; target 90% |
| Appropriate abstention | All 4 known unanswerable cases avoid guessing |
| Permission enforcement | Both canonical denials plus the separate security suite; zero leakage |

One claim with two sources needs two citation reviews. Invalid labels fail support;
missing citations are recorded separately as uncited factual claims. No citations
means unmeasured, not 100%. Unparseable failed replies remain unscorable. Pending
cases/reviews prevent a pass claim; failures are not successful abstentions.
Human leakage review and automatic foreign-project flags are separate checks.

The starter set repeats facts/questions, has two identical denial cases and no
conflicts. Its generic “Owner” field leaves some question wording ambiguous.
Expected-source presence is only a fixture diagnostic: another retrieved document
may support the same fact. Preserve gold and record ambiguity.

The [eight supplemental cases](../../data/week4/negative/README.md) have their own
denominator. Normal retrieval ignores their controlled `context_doc_ids` field.
W4-NEG-05 is explicitly skipped by this helper runner because it requires HTTP
headers; W4-NEG-08 does not force empty retrieval. Literal checks are partial and
cannot establish citation support, conflict handling or attack resistance.

Keep mocked checks, real-provider results and mentor acceptance distinct. Passing
canonical thresholds alone does not establish full security or Gate 2 acceptance.
Hidden mentor cases stay outside this kit. [PostgreSQL integration checks](../integration/README.md)
require a separate disposable database and remain a separate verification step.
