# Week 7 learning handoff

Read this first when a conversation resumes without prior context. This is the record of what the learner has covered, what still needs clarification, and where to pick up. The [implementation brief](../personal-docs/implementation/brief.md) tracks engineering decisions and verification separately.

## Resume here

- **Current milestone:** We started Lesson 1 with images, containers, Docker Engine, and Compose using the Week 7 startup.
- **Next conversation:** Open [Docker and environments](lessons/01-docker-and-environments.md). Discuss the checkpoint about replacing the API container, then move to database volumes and runtime settings.
- **Context:** The learner is new to DevOps and CI/CD. Agents implemented the project, following the instructor's guidance to spend the learning time on fundamentals and the big picture. AWS setup is deferred.
- **Teaching style:** Focus on Week 7. Use simple language, introduce technical terms as needed, and work through one concrete scenario at a time. Use the existing app as evidence. Skip the Week 6 business walkthrough and keep code detail proportional to the concept.

## Syllabus and progress

| Order | Category | Coverage | Learner comfort |
| --- | --- | --- | --- |
| 1 | [Docker and environments](lessons/01-docker-and-environments.md) | Startup covered. Volumes and runtime settings are next. | Unconfirmed |
| 2 | CI/CD and release checks | Previewed during design | Unconfirmed |
| 3 | Deployment and recovery | Previewed during design | Unconfirmed |
| 4 | Security and access | Previewed during design | Unconfirmed |
| 5 | Observability and operating limits | Previewed during design | Unconfirmed |

### 1. Docker and environments

- Distinguish an image, a container, and the role of Compose.
- Identify what comes from the build, runtime settings, and persistent data.
- Explain why local, CI, and staging can run the same application with different settings.

### 2. CI/CD and release checks

- Follow a change through pull-request checks, a versioned build, and a manual staging release.
- Explain what readiness and an end-to-end release check each verify.
- Distinguish repeatable tests with controlled model responses from live AI evaluation.

### 3. Deployment and recovery

- Explain what can happen to queued and running jobs when a worker is replaced.
- Explain why retries can duplicate work and how a stable job ID and ownership checks help.
- Distinguish app rollback from database restore. Explain why a schema change can affect rollback.

### 4. Security and access

- Distinguish identifying a user from deciding what they can access or do.
- Explain how to supply runtime secrets and keep them out of logs and test evidence.
- Explain why permissions and approvals are enforced by the app when AI inputs contain untrusted text.

### 5. Observability and operating limits

- Choose between logs, metrics, and traces when investigating a stalled job.
- Explain when an operator needs an alert.
- Explain how queue and spending limits protect a service when demand increases.

## Milestones and prior questions

- **Overview covered.** We discussed the goal of Week 7 and agreed on the implementation behavior. Comfort with the underlying concepts is unconfirmed.
- **Local system verified.** The stack ran in Ubuntu WSL, and the worker recovery and release rollback rehearsals passed. These are examples to teach from.
- **Questions already raised.** The learner asked why migrations are involved and distinguished the information we capture from how the app behaves when diagnostics fail. Both were clarified in conversation. Revisit them during deployment and observability, respectively. Comfort is unconfirmed.

## Updating this handoff

- Add lesson pages under `lessons/` as we reach them. Record what we actually explained, the examples used, and the learner's questions in their own terms where practical.
- After a session, update coverage and comfort separately. Use **Previewed**, **Covered**, or **Revisit** for coverage. Use **Unconfirmed**, **Needs practice**, or **Comfortable** for comfort. Mark **Comfortable** from the learner's feedback or a concrete explanation they gave.
- If a question comes up again, record what still trips the learner up and which explanation helped. Keep unresolved questions and the next exact starting point easy to find. Create a dedicated example or exercise page only when it helps a future conversation resume.
