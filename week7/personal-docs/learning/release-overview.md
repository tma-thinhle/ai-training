# What a Week 7 release looks like

Week 6 delivered a report workflow. Week 7 makes the integrated app reproducible to run, safe to release to staging, and diagnosable when a run fails. A reviewer should be able to use the staged app and find evidence for the release and its safety checks. See [slides 34 and 35](../../../slide-deck/course_slides.md#slide-34).

| Part of the release | Result you can see |
| --- | --- |
| Repeatable local environment | A documented startup path runs the API, background worker, PostgreSQL with pgvector, and synthetic Jira service together. |
| Automated checks | A pull request shows the outcome of application, retrieval, workflow, and safety checks. |
| Staging release | A reviewer can open the staging URL and run through report generation, approval, and simulated send. |
| Operational evidence | An operator can find a report job and see where time went, which tools ran, and what the model used in tokens and estimated cost. |

## A first mental model

```text
Change code → Run CI checks → Build a versioned image → Deploy to staging
                                                            ↓
                                              Verify a report run and its trace
```

- **DevOps** is the work of making changes repeatable to build, release, and operate. The pipeline and the practices for diagnosing failures are both part of that work.
- **Docker** packages the code and runtime dependencies into an image. A running instance of that image is a container. Compose describes how multiple services run together locally.
- **CI** stands for continuous integration. It runs automated checks on proposed changes so you can see what would break before you merge.
- **CD** can mean continuous delivery or continuous deployment. Delivery keeps a change ready for release and allows an approval step. Deployment promotes changes automatically when the configured checks pass. We still need to decide what triggers a Week 7 staging release.
- **Observability** is the ability to understand what the running app is doing from the signals it emits. For a report stuck in the queue, CI can tell us whether the release passed its checks. A trace across the API and worker can tell us where that specific run stopped.

Use this page as a reference when we discuss release decisions or walk through the implemented pipeline together.
