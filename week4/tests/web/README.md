# Browser check

`browser_check.js` checks signup/login, localStorage, Ask payloads, duplicate
submission prevention, plain-text answers/citations, abstention/conflict/errors,
logout and expired/revoked sessions. All JSON APIs are mocked in the browser.
It is separate from pytest and requires the existing `playwright-cli` installation.

From the repository root, start a temporary server that blocks database access:

```powershell
$env:WEEK4_ENABLE_MODEL_CALLS = '0'
python -c "from unittest.mock import Mock; import uvicorn; from week4 import api; from week4.infra import database; database.connect_database = Mock(side_effect=database.DatabaseConnectionError('Offline browser verification')); uvicorn.run(api.app, host='127.0.0.1', port=8014, access_log=False)"
```

In another terminal:

```powershell
playwright-cli -s=week4-ui open http://127.0.0.1:8014/login
playwright-cli -s=week4-ui run-code --filename=week4/tests/web/browser_check.js
playwright-cli -s=week4-ui close
```

The result labels the check as mocked. Screenshots go in ignored `week4/docs/`;
CLI snapshots/logs go in ignored `.playwright-cli/`. All credentials are public
dummy values. Stop the temporary server with Ctrl+C. No provider calls or real
database writes are part of this check. It does not measure RAG answer quality.
