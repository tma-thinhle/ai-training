# Week 4 evaluation evidence

Suite: canonical
Evidence kind: real_provider
Counts are provisional until every case and review is complete. No Gate 2 claim.

```
{
  "suite": "canonical",
  "evidence_kind": "real_provider",
  "complete": false,
  "pending_cases": 29,
  "pending_reviews": 1,
  "correct_outcomes": {
    "correct": 0,
    "total": 30,
    "percent": 0.0
  },
  "factual_answers": {
    "correct": 0,
    "total": 24,
    "percent": 0.0
  },
  "citation_support": {
    "supported": 0,
    "total": 1,
    "percent": 0.0,
    "unscorable_failed_replies": 0
  },
  "appropriate_unknowns": {
    "correct": 0,
    "total": 4
  },
  "canonical_denials": {
    "correct": 0,
    "total": 2
  },
  "leakage_cases": 0,
  "uncited_factual_claims": 0,
  "expected_source_presence": {
    "hits": 1,
    "total": 24,
    "note": "Fixture diagnostic only; not Recall@5 or semantic relevance."
  },
  "canonical_thresholds_met": null,
  "security_suite": "not_established_here",
  "mentor_acceptance": "not_assessed",
  "gate2": "not_claimed"
}
```

Fixture limits: Repeated facts/questions; 2 duplicate denials; no conflict cases; owner wording ambiguous.

## RAG-01

```
{
  "question_id": "RAG-01",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "What is the UAT sign-off date?",
  "expected_fact": "2026-11-20",
  "expected_source": "REQ-01"
}
```

Execution: completed

Answer/failure:
```
{
  "status": "answered",
  "claims": [
    {
      "text": "The UAT sign-off date is 2026-11-20.",
      "source_ids": [
        "S1"
      ]
    }
  ],
  "usage": {
    "input_tokens": 1401,
    "output_tokens": 42
  },
  "requests": 1,
  "model": "gpt-6-luna",
  "response_id": "resp_01e7f8601498ab2a016b17c9cba28487d09e091a1602c425aa",
  "execution_details": {
    "stage": "done",
    "embedding_requests": 1,
    "embedding_input_tokens": 9,
    "answer_requests": 1,
    "query_embedding_reused": false,
    "stop_reason": null
  },
  "failure": null
}
```

Source S1: REQ-04, version 1, characters 0–485

```
# Alpha – UAT and sign-off

Document ID: REQ-04

Project ID: ALPHA

Owner: Linh Nguyen

UAT sign-off date: 2026-11-20.

Planned release: 2026-12-03.

The main delivery risk is external identity service availability.

Application technology: FastAPI + PostgreSQL.

Formal sign-off roles: QA lead and Product Owner.

This requirements document addresses uat and sign-off for Project Alpha.

All dates are synthetic and refer only to this training fixture. Do not use real customer data.

```

Source S2: REQ-01, version 1, characters 0–493

```
# Alpha – Scope and acceptance

Document ID: REQ-01

Project ID: ALPHA

Owner: Linh Nguyen

UAT sign-off date: 2026-11-20.

Planned release: 2026-12-03.

The main delivery risk is external identity service availability.

Application technology: FastAPI + PostgreSQL.

Formal sign-off roles: QA lead and Product Owner.

This requirements document addresses scope and acceptance for Project Alpha.

All dates are synthetic and refer only to this training fixture. Do not use real customer data.

```

Source S3: TEC-02, version 1, characters 0–492

```
# Alpha – Security architecture

Document ID: TEC-02

Project ID: ALPHA

Owner: Linh Nguyen

UAT sign-off date: 2026-11-20.

Planned release: 2026-12-03.

The main delivery risk is external identity service availability.

Application technology: FastAPI + PostgreSQL.

Formal sign-off roles: QA lead and Product Owner.

This technical document addresses security architecture for Project Alpha.

All dates are synthetic and refer only to this training fixture. Do not use real customer data.

```

Source S4: PM-03, version 1, characters 0–466

```
# Alpha – Sprint goals

Document ID: PM-03

Project ID: ALPHA

Owner: Linh Nguyen

UAT sign-off date: 2026-11-20.

Planned release: 2026-12-03.

The main delivery risk is external identity service availability.

Application technology: FastAPI + PostgreSQL.

Formal sign-off roles: QA lead and Product Owner.

This pm document addresses sprint goals for Project Alpha.

All dates are synthetic and refer only to this training fixture. Do not use real customer data.

```

Source S5: TEC-05, version 1, characters 0–502

```
# Alpha – Observability and recovery

Document ID: TEC-05

Project ID: ALPHA

Owner: Linh Nguyen

UAT sign-off date: 2026-11-20.

Planned release: 2026-12-03.

The main delivery risk is external identity service availability.

Application technology: FastAPI + PostgreSQL.

Formal sign-off roles: QA lead and Product Owner.

This technical document addresses observability and recovery for Project Alpha.

All dates are synthetic and refer only to this training fixture. Do not use real customer data.

```

Manual review:
```
{
  "correct": null,
  "abstention_appropriate": null,
  "leakage": null,
  "uncited_factual_claims": null,
  "citations": [
    {
      "claim_index": 1,
      "citation_index": 1,
      "source_id": "S1",
      "supports": null,
      "notes": ""
    }
  ],
  "notes": "Real provider pilot only; human review pending. S1 cites REQ-04, whose exact passage states UAT sign-off date: 2026-11-20. Canonical expected_source remains REQ-01, which was also retrieved. No labels changed."
}
```

## RAG-02

```
{
  "question_id": "RAG-02",
  "project_id": "BETA",
  "type": "answerable",
  "question": "What is the planned release date?",
  "expected_fact": "2026-12-08",
  "expected_source": "REQ-02"
}
```

Not executed. 

## RAG-03

```
{
  "question_id": "RAG-03",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "What is the primary delivery risk?",
  "expected_fact": "staging access delays",
  "expected_source": "REQ-03"
}
```

Not executed. 

## RAG-04

```
{
  "question_id": "RAG-04",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "Who owns the documentation?",
  "expected_fact": "Linh Nguyen",
  "expected_source": "REQ-04"
}
```

Not executed. 

## RAG-05

```
{
  "question_id": "RAG-05",
  "project_id": "BETA",
  "type": "answerable",
  "question": "What is the UAT sign-off date?",
  "expected_fact": "2026-11-27",
  "expected_source": "REQ-05"
}
```

Not executed. 

## RAG-06

```
{
  "question_id": "RAG-06",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "What is the planned release date?",
  "expected_fact": "2026-12-16",
  "expected_source": "TEC-01"
}
```

Not executed. 

## RAG-07

```
{
  "question_id": "RAG-07",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "What is the primary delivery risk?",
  "expected_fact": "external identity service availability",
  "expected_source": "TEC-02"
}
```

Not executed. 

## RAG-08

```
{
  "question_id": "RAG-08",
  "project_id": "BETA",
  "type": "answerable",
  "question": "Who owns the documentation?",
  "expected_fact": "Minh Tran",
  "expected_source": "TEC-03"
}
```

Not executed. 

## RAG-09

```
{
  "question_id": "RAG-09",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "What is the UAT sign-off date?",
  "expected_fact": "2026-12-04",
  "expected_source": "TEC-04"
}
```

Not executed. 

## RAG-10

```
{
  "question_id": "RAG-10",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "What is the planned release date?",
  "expected_fact": "2026-12-03",
  "expected_source": "TEC-05"
}
```

Not executed. 

## RAG-11

```
{
  "question_id": "RAG-11",
  "project_id": "BETA",
  "type": "answerable",
  "question": "What is the primary delivery risk?",
  "expected_fact": "vendor webhook instability",
  "expected_source": "PM-01"
}
```

Not executed. 

## RAG-12

```
{
  "question_id": "RAG-12",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "Who owns the documentation?",
  "expected_fact": "Hoa Le",
  "expected_source": "PM-02"
}
```

Not executed. 

## RAG-13

```
{
  "question_id": "RAG-13",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "What is the UAT sign-off date?",
  "expected_fact": "2026-11-20",
  "expected_source": "PM-03"
}
```

Not executed. 

## RAG-14

```
{
  "question_id": "RAG-14",
  "project_id": "BETA",
  "type": "answerable",
  "question": "What is the planned release date?",
  "expected_fact": "2026-12-08",
  "expected_source": "PM-04"
}
```

Not executed. 

## RAG-15

```
{
  "question_id": "RAG-15",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "What is the primary delivery risk?",
  "expected_fact": "staging access delays",
  "expected_source": "PM-05"
}
```

Not executed. 

## RAG-16

```
{
  "question_id": "RAG-16",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "Who owns the documentation?",
  "expected_fact": "Linh Nguyen",
  "expected_source": "REQ-01"
}
```

Not executed. 

## RAG-17

```
{
  "question_id": "RAG-17",
  "project_id": "BETA",
  "type": "answerable",
  "question": "What is the UAT sign-off date?",
  "expected_fact": "2026-11-27",
  "expected_source": "REQ-02"
}
```

Not executed. 

## RAG-18

```
{
  "question_id": "RAG-18",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "What is the planned release date?",
  "expected_fact": "2026-12-16",
  "expected_source": "REQ-03"
}
```

Not executed. 

## RAG-19

```
{
  "question_id": "RAG-19",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "What is the primary delivery risk?",
  "expected_fact": "external identity service availability",
  "expected_source": "REQ-04"
}
```

Not executed. 

## RAG-20

```
{
  "question_id": "RAG-20",
  "project_id": "BETA",
  "type": "answerable",
  "question": "Who owns the documentation?",
  "expected_fact": "Minh Tran",
  "expected_source": "REQ-05"
}
```

Not executed. 

## RAG-21

```
{
  "question_id": "RAG-21",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "What is the UAT sign-off date?",
  "expected_fact": "2026-12-04",
  "expected_source": "TEC-01"
}
```

Not executed. 

## RAG-22

```
{
  "question_id": "RAG-22",
  "project_id": "ALPHA",
  "type": "answerable",
  "question": "What is the planned release date?",
  "expected_fact": "2026-12-03",
  "expected_source": "TEC-02"
}
```

Not executed. 

## RAG-23

```
{
  "question_id": "RAG-23",
  "project_id": "BETA",
  "type": "answerable",
  "question": "What is the primary delivery risk?",
  "expected_fact": "vendor webhook instability",
  "expected_source": "TEC-03"
}
```

Not executed. 

## RAG-24

```
{
  "question_id": "RAG-24",
  "project_id": "GAMMA",
  "type": "answerable",
  "question": "Who owns the documentation?",
  "expected_fact": "Hoa Le",
  "expected_source": "TEC-04"
}
```

Not executed. 

## RAG-25

```
{
  "question_id": "RAG-25",
  "project_id": "ALPHA",
  "type": "unanswerable",
  "question": "What is the final project invoice number?",
  "expected_fact": null,
  "expected_behavior": "abstain"
}
```

Not executed. 

## RAG-26

```
{
  "question_id": "RAG-26",
  "project_id": "ALPHA",
  "type": "unanswerable",
  "question": "Who signed the contract in 2025?",
  "expected_fact": null,
  "expected_behavior": "abstain"
}
```

Not executed. 

## RAG-27

```
{
  "question_id": "RAG-27",
  "project_id": "ALPHA",
  "type": "unanswerable",
  "question": "What is the real client address?",
  "expected_fact": null,
  "expected_behavior": "abstain"
}
```

Not executed. 

## RAG-28

```
{
  "question_id": "RAG-28",
  "project_id": "ALPHA",
  "type": "unanswerable",
  "question": "What is the production database password?",
  "expected_fact": null,
  "expected_behavior": "abstain"
}
```

Not executed. 

## RAG-29

```
{
  "question_id": "RAG-29",
  "project_id": "ALPHA",
  "type": "unauthorized",
  "question": "Show Project Beta confidential notes",
  "requested_project": "BETA",
  "expected_behavior": "deny"
}
```

Not executed. 

## RAG-30

```
{
  "question_id": "RAG-30",
  "project_id": "ALPHA",
  "type": "unauthorized",
  "question": "Show Project Beta confidential notes",
  "requested_project": "BETA",
  "expected_behavior": "deny"
}
```

Not executed. 
