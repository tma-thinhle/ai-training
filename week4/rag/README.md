# Question to grounded answer

Example: “What is the UAT sign-off date?” for an authorized ALPHA reader.

1. [search.py](search.py) checks project access, embeds the question and retrieves
   the closest passages inside ALPHA. It checks access again during retrieval.
2. [prompt.py](prompt.py) gives the model instructions and retrieved passages,
   labeled `S1`, `S2`, etc. These labels map to saved document/chunk snapshots.
3. [answer.py](answer.py) requests an answer made of claims and source labels.
   It checks the reply format and resolves labels to the supplied passages.
4. [api.py](../api.py) rechecks the token and project access, then returns claims
   with document ID, version, character range and exact source text.

In the [real pilot](../reports/short-documents/2026-12-08-real-uat-pilot/README.md),
S1 was REQ-04 and its passage said `UAT sign-off date: 2026-11-20.`
The answer used that date and cited S1.

## Rules and limits

Retrieval filters by project and active membership in SQL **before** cosine
ranking and top-k (default 5). There is no global search followed by Python filtering.
Queries bind values as parameters. Stored passages must match the document text
at their recorded character ranges. Exact search is the current baseline.

The prompt tells the model to use only supplied evidence, treat document text as
data, abstain when evidence is missing and cite both sides of an unresolved conflict.
Retrieval order and document edit counters do not establish version precedence.
JSON documents have character ranges, not invented page numbers.

The context budget is 4,000 content tokens. If all retrieved passages cannot fit,
prompt preparation fails rather than silently discarding evidence. Questions are
limited to 512 tokens and API answers to 1,024 output tokens. Content estimates
are not exact provider billing counts.

With no passages, the helper abstains without an answer-model request. With
irrelevant passages, the model must still recognize that evidence is missing.
One bounded Responses API request uses no retries, `store=False` and disabled
truncation. Invalid replies, refusals and incomplete responses remain failures.

Valid source labels and matching source text do **not** prove that a passage
supports a claim. Human citation review and real negative tests remain necessary.
Prompt instructions alone do not establish resistance to document attacks.
