# Reproduce the Week 5 evidence

This packet captures the December 17, 2026 run of the standalone `week5` branch at source revision `7af998a`. Each run manifest contains its fixture paths and SHA-256 hashes. The local Jira mock uses 30 starter issues and 22 workflow issues. The fixtures are synthetic.

The capture used Python 3.13.0, OpenAI Agents SDK 0.18.3, OpenAI 2.54.0, FastAPI 0.165.0, Uvicorn 0.54.0, HTTPX 0.28.1, Pydantic 2.14.3, tiktoken 0.14.0, python-dotenv 1.2.4 and pytest 9.2.0. Agent instructions are versioned in [agent.py](../../jira/agent.py). See [setup and model configuration](../../README.md#setup-and-run).

Run from the repository root in an activated environment.

```powershell
pip install -r week5/requirements.txt
python -B -m pytest -q -p no:cacheprovider week5/tests tests/test_mock_jira.py
python -B scripts/smoke_test.py
python -B -m uvicorn app.mock_jira:app --host 127.0.0.1 --port 18051
```

In a separate terminal, set the Jira origin and create the grants if they are missing. The capture used an isolated local token registry with the same three grants. The denied actor has no membership.

```powershell
$env:JIRA_BASE_URL = 'http://127.0.0.1:18051'
python -m week5.auth create --user linh --project ALPHA
python -m week5.auth create --user minh --project BETA
python -m week5.auth create --user hoa --project GAMMA
```

Configure the root `.env` with the provider key, `WEEK5_ENABLE_MODEL_CALLS=1` and `WEEK5_AGENT_MODEL=gpt-6-luna`. The following runs bill the provider account and expect fresh output directories. The saved defaults freeze the starter suites on December 8 and workflow on December 15, 2026.

```powershell
python -B -m week5.evaluation.run --suite canonical --execute --allow-provider --max-requests 136 --max-input-tokens 800000 --max-output-tokens 140000 --output week5/runs/reproduce-canonical
python -B -m week5.evaluation.run --suite workflow --execute --allow-provider --max-requests 144 --max-input-tokens 800000 --max-output-tokens 148000 --output week5/runs/reproduce-workflow
python -B -m week5.evaluation.run --suite supplemental --execute --allow-provider --max-requests 56 --max-input-tokens 350000 --max-output-tokens 58000 --output week5/runs/reproduce-supplemental
```

The three zero-cost comparisons use the scripted selectors and the in-process Jira mock.

```powershell
python -B -m week5.evaluation.run --mock --suite canonical
python -B -m week5.evaluation.run --mock --suite workflow
python -B -m week5.evaluation.run --mock --suite supplemental
```

For a local demo, keep the mock running and start `python -B -m uvicorn week5.api:app --port 8006` with the same Jira origin and the per-request model settings from the Week 5 README. Open [Jira demo](http://127.0.0.1:8006/jira/), select ALPHA and Workflow practice, enable Authorize, and ask “is ALPHA-1201 still waiting on the signing fix or are we past that?” The UI exposes the tool activity and evidence JSON.
