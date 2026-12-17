# Alpha release gates and rollback evidence

Document ID: LONG-A04
Project ID: ALPHA
Revision: synthetic training edition 1

This document describes a fictional release process for Alpha's planning interface. It follows the release candidate, preflight evidence, canary observation, rollback decision, and closure review as distinct objects. The rules are invented for a retrieval benchmark and are not recommendations for operating production software. Similar words in another project's runbook may name different thresholds or owners. A search result must preserve the scope and condition of a rule, rather than extract an isolated number that happens to appear near the word release.

## Candidate identity and scope

A candidate is identified by its build digest and the configuration revision selected for the exercise. A branch name alone is not sufficient because its contents can change after a review. The release record also names the project and the intended deployment group. Reviewers compare these identities before reading test results. A passing result for a different build or a different configuration cannot establish readiness for the candidate currently waiting at the release gate.

The candidate manifest lists executable artifacts, compatibility assumptions, and reversible state changes. Each item has an owner and a verification reference. A vague statement that the latest build was checked is replaced by links to concrete results for the recorded candidate. This makes evidence review possible after the build pipeline has moved on. The manifest remains part of the release history even when the candidate is later rejected or superseded by a corrected build.

Project scope is evaluated independently of build identity. A release operator recognized by the deployment service can still lack authority over the requested project. The deployment request carries the desired target, while server configuration supplies the permitted scope. Both the request guard and the artifact-selection query enforce that boundary. A tool that silently substitutes another project because its build is easier to locate would destroy the meaning of the approved release record.

The gate retains failed and missing checks alongside successful ones. A report generated before an integration job finishes is marked incomplete. A missing result is not treated as a pass because nearby unit tests succeeded. The release reviewer must be able to explain the status of every required item in the manifest. Rebuilding an aggregate percentage from only the checks that returned promptly would hide the very dependencies that could block a safe exercise.

## Preflight checks

Preflight verifies that the candidate can be started with its selected configuration and that the exercise's required service contracts still hold. It also records which failures are expected under denied access. A request that times out does not demonstrate a successful denial. Reviewers distinguish explicit rejection from unavailable infrastructure so that a broken dependency cannot accidentally satisfy a negative test. The recorded error category remains visible in the gate report.

Compatibility evidence covers the current state reader and the rollback reader. The exercise uses a reversible data change, and the rollback reader must understand the data that could exist after partial rollout. A candidate that can write a new field but leaves the old reader unable to load a record has not met that condition. The check focuses on observable behavior for the recorded artifact pair rather than a general claim that the format is backward compatible.

Configuration changes are reviewed with the same care as executable artifacts. A value changed in an operator's shell can alter behavior even when the binary digest remains constant. The run record therefore names the configuration revision actually passed to the process. Reviewers do not rely solely on the repository's example configuration. Secrets remain outside the evidence bundle, while non-secret settings and their approved revision are retained to make the exercise interpretable.

The preflight stage produces an outcome and a collection of evidence references. It does not silently update the candidate to a newer build when a check fails. Corrections become another candidate with its own manifest. Keeping these identities stable allows a later comparison to answer which change improved the outcome. Without that boundary, a passing report could combine checks from several incompatible candidates and appear more convincing than any actual run deserves.

## Canary observation

Alpha's initial canary receives 3 percent of eligible project traffic. Eligibility is determined before traffic selection, so requests from another project never compete for the canary allocation. The observation record identifies the candidate and the comparison group used for that interval. The percentage is a control setting, not evidence that the selected requests are representative. Reviewers still inspect the operations and user paths present in the observed sample.

Canary telemetry distinguishes request completion, business-operation validity, and access-control outcomes. A fast successful response can contain an invalid result. A deliberate denied request can return an error status while correctly enforcing the project's boundary. Combining these states into one undifferentiated error count makes the rollback rule difficult to interpret. The exercise records enough classification detail to explain which kind of behavior changed during the observation window.

The comparison group uses the same project and operation families as the candidate sample. A difference caused by unrelated project traffic should not be attributed to the candidate automatically. Reviewers inspect changes in request mix, missing measurements, and dependency availability before interpreting an aggregate difference. The evidence bundle preserves the original interval data. A later dashboard refresh does not replace the measurements on which an actual release decision was based.

An observation interval with insufficient classified requests is marked inconclusive. The operator can continue observation under the approved exercise plan, but cannot relabel missing evidence as healthy behavior. Inconclusive and failed intervals serve different purposes in the report. The first says the evidence does not support a decision yet; the second records a decision supported by observed behavior. Keeping them separate prevents an apparently stable average from hiding gaps in measurement.

## Rollback triggers and authority

Alpha triggers rollback when the candidate's invalid-result rate exceeds the comparison group by two percentage points in two consecutive five-minute windows. The calculation uses classified business results rather than every HTTP error. Expected permission denials remain in their own category. The trigger record retains both interval identities and the counts used in the calculation, allowing a reviewer to reproduce the decision from the stored evidence.

A rollback decision targets the recorded candidate and deployment group. It does not authorize unrelated configuration changes or a broader project intervention. The operator records the reason and the evidence references before applying the rollback when the exercise remains observable. If an exceptional interruption prevents immediate recording, the missing evidence is explicitly noted in the incident record. The absence of a complete record is a limitation to resolve rather than a reason to invent a cleaner history.

Rollback progress is tracked separately from the decision that initiated it. An accepted rollback command means the controller received work; it does not prove that every affected process has returned to the prior artifact. The controller retains pending and failed targets in the total. Operators inspect those targets instead of reporting completion from the success of the first restarted process. This distinction is especially important when some exercise workers are temporarily unreachable.

The prior artifact remains associated with its own configuration revision. Rolling executable code back while preserving an incompatible new configuration would not restore the previous state. The controller checks the artifact pair selected in the rollback record and rejects an unreviewed combination. Reviewers can then distinguish a failed execution of the approved rollback from a request that never specified a valid target combination in the first place.

## Recovery confirmation

Alpha closes a rollback only after the prior build digest is observed on every targeted worker and a read-only reconciliation sample passes. These are separate confirmation records. The first establishes deployment identity; the second checks the state that the restored reader observes. A green controller status alone does not supply both pieces of evidence. The closing reviewer retains the actual target list and sample identity with the rollback record.

The reconciliation sample is fixed before results are inspected. It covers the operation families affected by the candidate rather than whichever records are easiest to demonstrate. An unavailable sample entry remains visible and prevents a clean completion claim. Reviewers can decide how to continue the exercise, but the original sample outcome is preserved. Selecting another sample after a failure would answer a different question and must be recorded as another reviewed check.

Recovery monitoring continues to distinguish current failures from backlog created during the incident. A decreasing queue can show progress without establishing that the queue is empty. An operator handover therefore includes the last confirmed state, remaining work, and unresolved observations. It does not collapse all of those into a single reassuring status. This enables the next reviewer to continue from recorded evidence rather than infer progress from an old verbal summary.

The closure report includes any periods where telemetry was unavailable. Those gaps qualify the conclusions that can be drawn about recovery. They are not filled by assuming that an unobserved interval behaved like its neighbors. This treatment is intentionally conservative for the training exercise: an honest incomplete observation is more useful than a precise-looking success claim whose supporting measurements never existed.

## Exercise scenarios and revision notes

One synthetic exercise produced healthy response times while the candidate omitted a required field. The transport dashboard looked normal, but the classified business-result check detected the omission. Reviewers followed the relevant result category instead of concluding that a fast response was sufficient proof of correctness. The case is useful because it separates mechanics from meaning: the request completed, yet the output did not satisfy the operation's recorded expectation.

Another exercise showed an apparent increase in errors because the sample contained more intentionally forbidden requests. The permission outcomes were correct, and the business-result comparison did not show the same increase. Reviewers preserved both facts. They did not erase the denied requests from the report, but they also did not treat successful access control as a regression in ordinary operation correctness. The categories existed to support exactly this distinction.

During handover, operators link the candidate manifest, interval records, decision, controller progress, and recovery confirmations. Each link identifies an actual retained artifact. A reference to a chat message can provide context, but it cannot replace the target list or an absent measurement. The incoming reviewer should be able to reproduce the stated outcome without relying on the outgoing operator's memory of which screen looked healthy during the incident.

This fictional policy changes only through a versioned revision. A revised rule applies at its documented exercise boundary and does not rewrite the interpretation of a prior decision. Comparative experiments should hold the candidate inputs and observation definitions stable while changing the intended factor. When several things change at once, the report should describe the combined change rather than attribute the result confidently to one unisolated setting.
