# Week 7 study and implementation index

Read this page first when resuming Week 7. It records the current state and points to the detailed notes. The [course slides](../../slide-deck/course_slides.md#slide-34) define the assignment. These notes record how we are approaching it.

## Where we are

- We covered the Week 7 deliverables and what a staging deployment should look like. See the [release overview](learning/release-overview.md).
- The learner said DevOps and CI/CD are new to them. We can explain concepts as they come up in design discussions or the implementation walkthrough.
- We agreed on [deployment](implementation/brief.md#agreed-deployment-behavior), [worker and database](implementation/brief.md#agreed-worker-and-database-behavior), [CI and evaluation](implementation/brief.md#agreed-ci-and-evaluation-behavior), [staging access and secrets](implementation/brief.md#agreed-staging-access-and-secrets), [telemetry and incident response](implementation/brief.md#agreed-telemetry-and-incident-response), [capacity and spending](implementation/brief.md#agreed-capacity-and-spending), and [hosting and recovery](implementation/brief.md#agreed-hosting-and-recovery).
- AWS is the approved cloud platform. The learner asked to implement and test locally before creating or applying cloud resources. The AWS region, deployment target, and staging hostname are open.
- Week 7 owns its application, Jira mock, worker, web UI, tests, database schema, and release tooling. We copied the Week 6 baseline into Week 7 and restored earlier application files after the split. Shared starter fixtures are read in place.
- The [local runtime](../README.md#local-baseline) has been exercised over HTTP with separate API, Jira, and worker processes and a disposable WSL pgvector database. See the [implementation progress](implementation/brief.md#implementation-progress) for what was verified and what remains.

## Learning tracker

Update this table when an explanation or question comes up. Track coverage and comfort independently. Record comfort from the learner's feedback and keep unresolved questions visible until addressed.

| Topic | Coverage | Comfort and questions |
| --- | --- | --- |
| Week 7 deliverables and staging | Overview discussed | Comfort unconfirmed |
| Docker images, containers, and Compose | Introduced in the overview | Comfort unconfirmed |
| DevOps, CI, CD, and release artifacts | Overview only | Learner reported being new to DevOps and CI/CD |
| Staging configuration, secrets, migrations, and rollback | Previewed | Comfort unconfirmed |
| Logs, metrics, traces, and model cost | Previewed | Comfort unconfirmed |
| Security checks and regression gates | Previewed | Comfort unconfirmed |

## How we work

1. Discuss implementation decisions together, focusing on behavior, cost, and maintenance. Use concrete scenarios, such as what happens to a queued report during a release. Record decisions and open questions in the [implementation brief](implementation/brief.md).
2. The implementation agent builds and verifies the full agreed scope, handling routine implementation details.
3. Walk through the working implementation together. The learner asks questions and requests changes as needed. Use the actual code, pipeline, and runtime evidence to explain how it works.

Use `learning/` for explanations and worked examples and `implementation/` for proposed behavior, decisions, and pointers to verification. Add a page or subfolder when it has content that benefits from its own home. Keep this index short and link to the relevant page after a change. Use the repository's run instructions and evidence as sources when documenting what actually shipped.
