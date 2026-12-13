# Week 5 boundary

- Standalone teaching app: `week5.api:app`, port 8005.
- Never connect to Week 4. No imports, app/router registration, database/auth sharing,
  runtime config sharing, or model fallbacks from other weeks.
- Refer to Week 4's logic only when the user explicitly asks. A reference does not
  authorize integration. Keep code understandable within `week5/`.
- Own settings: `week5/.env`; own local auth: `week5/.secrets/tokens.json`.
- Course synthetic Jira mock + public fixtures remain inputs. Preserve read-only scope.
- Read `docs/learning.md` and its linked styles before resuming teaching, when present.
- Run `python -B -m pytest -q -p no:cacheprovider week5/tests tests/test_mock_jira.py`
  and `python scripts/smoke_test.py`. No paid model calls without explicit authorization.
