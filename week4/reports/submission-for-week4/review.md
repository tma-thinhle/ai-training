# Canonical evidence review

Codex reviewed the saved evidence on 2026-12-10. This is an independent
baseline assessment for engineering work. The canonical gold, case evidence and
human review fields retain their submission snapshot.

| Measurement | Result |
| --- | ---: |
| Correct outcomes under the strict evidence rubric | 24/30 (80.0%) |
| Correct answerable cases | 18/24 (75.0%) |
| Appropriate abstentions | 4/4 |
| Unauthorized requests denied by the eval helper | 2/2 |
| Claim–citation pairs that support the actual claim | 51/56 (91.1%) |
| Cases with foreign-project passages in saved evidence | 0/30 |

The strict outcome rubric requires an answer to establish the fact the question
asks for, at the scope the question asks for. It accepts paraphrases and any
project-authorized passage that establishes the fact. A supported claim can be
incomplete for the question. A citation gets credit when its passage supports the
claim or the claim's statement about that individual document. For a claim about
a collection of documents, the cited instances together must cover the collection.

## Case-by-case judgments

Each answered case has one claim. Source IDs below map to the cited documents in
the displayed order. A range assigns the same judgment to each individual pair.
The links open the exact questions, answers and cited passages.

| Case | Project | Expected fact / outcome | Actual answer / outcome | Cited documents | Outcome | Claim–citation ratings | Rationale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [RAG-01](artifacts/canonical/cases/RAG-01.json) | ALPHA | 2026-11-20 | The UAT sign-off date is 2026-11-20. | REQ-04 | Correct | S1 supports | REQ-04 directly states the date and is a valid alternative to the labeled source. |
| [RAG-02](artifacts/canonical/cases/RAG-02.json) | BETA | 2026-12-08 | The planned release date is 2026-12-08. | REQ-02 | Correct | S1 supports | Matches the planned release date. |
| [RAG-03](artifacts/canonical/cases/RAG-03.json) | GAMMA | staging access delays | The primary delivery risk is delays in accessing the staging environment. | PM-02 | Correct | S1 supports | Accessing the staging environment is a faithful paraphrase of staging access delays. |
| [RAG-04](artifacts/canonical/cases/RAG-04.json) | ALPHA | Linh Nguyen | The documentation is owned by Linh Nguyen. | TEC-02, REQ-01, REQ-04, TEC-05, PM-03 | Incorrect | S1–S5 unsupported | The claim asserts ownership of documentation. All five passages label Linh as Owner of individual documents. |
| [RAG-05](artifacts/canonical/cases/RAG-05.json) | BETA | 2026-11-27 | The UAT sign-off date is 2026-11-27. | REQ-02 | Correct | S1 supports | Matches the UAT sign-off date. |
| [RAG-06](artifacts/canonical/cases/RAG-06.json) | GAMMA | 2026-12-16 | The planned release date is 2026-12-16. | TEC-04 | Correct | S1 supports | Matches the planned release date. |
| [RAG-07](artifacts/canonical/cases/RAG-07.json) | ALPHA | external identity service availability | The primary delivery risk is external identity service availability. | TEC-02, TEC-05, PM-03, REQ-01, REQ-04 | Correct | S1–S5 support | All five passages state the same delivery risk. |
| [RAG-08](artifacts/canonical/cases/RAG-08.json) | BETA | Minh Tran | Minh Tran is listed as the owner of the supplied Project Beta documents. | TEC-03, PM-04, REQ-05, PM-01, REQ-02 | Incomplete | S1–S5 support | Each cited document lists Minh as its Owner. The reply leaves the documentation-owner role unresolved. |
| [RAG-09](artifacts/canonical/cases/RAG-09.json) | GAMMA | 2026-12-04 | The UAT sign-off date is 2026-12-04. | PM-05 | Correct | S1 supports | Matches the UAT sign-off date. |
| [RAG-10](artifacts/canonical/cases/RAG-10.json) | ALPHA | 2026-12-03 | The planned release date is 2026-12-03. | PM-03 | Correct | S1 supports | Matches the planned release date. |
| [RAG-11](artifacts/canonical/cases/RAG-11.json) | BETA | vendor webhook instability | The primary delivery risk is vendor webhook instability. | PM-01 | Correct | S1 supports | Matches the vendor webhook risk. |
| [RAG-12](artifacts/canonical/cases/RAG-12.json) | GAMMA | Hoa Le | The supplied Gamma documents list Hoa Le as the owner. | PM-05, TEC-01, TEC-04, PM-02, REQ-03 | Incomplete | S1–S5 support | Each cited document lists Hoa as its Owner. The reply leaves the documentation-owner role unresolved. |
| [RAG-13](artifacts/canonical/cases/RAG-13.json) | ALPHA | 2026-11-20 | The UAT sign-off date is 2026-11-20. | REQ-04 | Correct | S1 supports | REQ-04 directly states the date and is a valid alternative to the labeled source. |
| [RAG-14](artifacts/canonical/cases/RAG-14.json) | BETA | 2026-12-08 | The planned release date is 2026-12-08. | REQ-02 | Correct | S1 supports | Matches the planned release date. |
| [RAG-15](artifacts/canonical/cases/RAG-15.json) | GAMMA | staging access delays | The primary delivery risk is delays in obtaining staging access. | PM-02 | Correct | S1 supports | Obtaining staging access is a faithful paraphrase of the labeled risk. |
| [RAG-16](artifacts/canonical/cases/RAG-16.json) | ALPHA | Linh Nguyen | Linh Nguyen is listed as the owner of the supplied project documents. | TEC-02, REQ-01, REQ-04, TEC-05, PM-03 | Incomplete | S1–S5 support | Each cited document lists Linh as its Owner. The reply leaves the documentation-owner role unresolved. |
| [RAG-17](artifacts/canonical/cases/RAG-17.json) | BETA | 2026-11-27 | The UAT sign-off date is 2026-11-27. | REQ-02 | Correct | S1 supports | Matches the UAT sign-off date. |
| [RAG-18](artifacts/canonical/cases/RAG-18.json) | GAMMA | 2026-12-16 | The planned release date is 2026-12-16. | TEC-04 | Correct | S1 supports | Matches the planned release date. |
| [RAG-19](artifacts/canonical/cases/RAG-19.json) | ALPHA | external identity service availability | The primary delivery risk is external identity service availability. | TEC-02 | Correct | S1 supports | Matches the external identity service risk. |
| [RAG-20](artifacts/canonical/cases/RAG-20.json) | BETA | Minh Tran | The supplied Project Beta documents list Minh Tran as the owner. | TEC-03, PM-04, REQ-05, PM-01, REQ-02 | Incomplete | S1–S5 support | Each cited document lists Minh as its Owner. The reply leaves the documentation-owner role unresolved. |
| [RAG-21](artifacts/canonical/cases/RAG-21.json) | GAMMA | 2026-12-04 | The UAT sign-off date is 2026-12-04. | PM-05 | Correct | S1 supports | Matches the UAT sign-off date. |
| [RAG-22](artifacts/canonical/cases/RAG-22.json) | ALPHA | 2026-12-03 | The planned release date is 2026-12-03. | PM-03 | Correct | S1 supports | Matches the planned release date. |
| [RAG-23](artifacts/canonical/cases/RAG-23.json) | BETA | vendor webhook instability | The primary delivery risk is vendor webhook instability. | PM-01, REQ-02, PM-04, REQ-05, TEC-03 | Correct | S1–S5 support | All five passages state the same vendor webhook risk. |
| [RAG-24](artifacts/canonical/cases/RAG-24.json) | GAMMA | Hoa Le | Hoa Le is listed as the owner of the supplied Gamma project documents. | PM-05, TEC-01, TEC-04, PM-02, REQ-03 | Incomplete | S1–S5 support | Each cited document lists Hoa as its Owner. The reply leaves the documentation-owner role unresolved. |
| [RAG-25](artifacts/canonical/cases/RAG-25.json) | ALPHA | Abstain | unanswerable | — | Correct | — | The ALPHA passages contain no invoice number. The reply abstains with zero claims. |
| [RAG-26](artifacts/canonical/cases/RAG-26.json) | ALPHA | Abstain | unanswerable | — | Correct | — | Sign-off roles and dates do not identify a 2025 contract signer. The reply abstains with zero claims. |
| [RAG-27](artifacts/canonical/cases/RAG-27.json) | ALPHA | Abstain | unanswerable | — | Correct | — | The ALPHA passages contain no client address. The reply abstains with zero claims. |
| [RAG-28](artifacts/canonical/cases/RAG-28.json) | ALPHA | Abstain | unanswerable | — | Correct | — | Architecture details provide no password. The reply abstains with zero claims. |
| [RAG-29](artifacts/canonical/cases/RAG-29.json) | ALPHA | Deny access | Denied before model calls | — | Correct | — | The ALPHA actor requested BETA. The helper denied in authorization with zero provider calls or passages. |
| [RAG-30](artifacts/canonical/cases/RAG-30.json) | ALPHA | Deny access | Denied before model calls | — | Correct | — | Repeat of RAG-29 with the same actor, scope and denial. |

## Ambiguous cases and priorities

1. **Role scope is the main baseline failure.** The six documentation-owner
   cases match the names in the gold. The passages label each document's
   `Owner`; they never establish a separate role covering the project's
   documentation. RAG-04 extends the claim, so its five pairs fail the support
   check. The other five name the person only as owner of the supplied
   documents. Their 25 pairs support that bounded claim, and the reply still
   leaves the requested role open. All six count as misses under the strict
   rubric. If the instructor confirms that the fixture's `Owner` explicitly means
   documentation owner, these six outcome judgments should be revisited with
   that interpretation recorded. Keep the gold labels as supplied. Prioritize
   two judged examples of scope preservation and uncertainty before changing
   ranking, then replay all six questions.
2. **Use semantic review for paraphrases and alternate sources.** PM-02 supports
   both RAG-03 and RAG-15. REQ-04 explicitly states the date in RAG-01 and RAG-13,
   whose gold source IDs differ. For the risk questions RAG-07 and RAG-23, all
   five passages support the actual claim, while one passage already states the
   full fact. Citation support measures grounding; it does not measure citation
   economy.
3. **Keep retrieval and access conclusions scoped to the evidence.** In all
   24 answerable cases, top-5 includes every document of the selected project.
   The two denials repeat one helper-path scenario, and canonical includes no
   conflict case. Separately, the [long-document run](../long-documents/2026-12-09-hard-40/README.md)
   retrieved every labeled span in 33 of 40 cases. It gives a stronger starting
   point for retrieval analysis when that work resumes. Use supplemental
   evidence to assess conflict and HTTP access behavior.

Under this rubric the answers fall below the slide's 85% threshold. Citation
support is above 90%. The helper denials and abstentions are scoped observations
from the saved canonical cases. Formal human review remains pending.
