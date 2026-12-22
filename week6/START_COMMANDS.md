# Start Week 6

## 1. Start the database

Open PowerShell and enter Ubuntu.

```powershell
wsl -d Ubuntu-24.04
```

Inside Ubuntu, start PostgreSQL if needed and check its status.

```bash
sudo service postgresql start
pg_lsclusters
```

Expect PostgreSQL 16, cluster `main`, port `55432`, status `online`. The Week 6 database is `week6_kit`. Leave this Ubuntu session open while using the app.

## 2. Start Jira

In a new PowerShell terminal, run from the repository root.

```powershell
cd "C:\Users\Ha Bui\Desktop\Task Manager App\ai-training"
.\.venv\Scripts\python.exe -B -m uvicorn app.mock_jira:app --host 127.0.0.1 --port 8001
```

## 3. Start Week 6

In another PowerShell terminal, run the reporting app.

```powershell
cd "C:\Users\Ha Bui\Desktop\Task Manager App\ai-training"
.\.venv\Scripts\python.exe -B -m uvicorn week6.api:app --host 127.0.0.1 --port 8007 --reload --reload-dir week6
```

## 4. Start the worker

Run the additive database setup once from the repository root, then keep the worker running in a separate terminal.

```powershell
.\.venv\Scripts\python.exe -B -m week6.setup init
.\.venv\Scripts\python.exe -B -m week6.worker
```

Open [Weekly reports](http://127.0.0.1:8007/). Select a demo identity, enable **Authorize**, and generate a report. Open it from **Queue** when it is Ready. Database and paid-model settings come from the repository-root `.env`.

## Demo failures and inspect activity

Select **ALPHA member**, use Sprint 12, and expand **Demo cases** in **New report**. Each button opens the job's Activity panel in Queue. You can reopen it from the job row to inspect retry attempts, retrieval batches, and error messages. The worker logs the same events with job and run IDs.

- **Jira recovers after retry** times out the first sprint read and then reads Jira normally.
- **Jira stays unavailable** times out all sprint reads and saves a partial draft with available document evidence.
- **Document search partially fails** reads Jira, returns an approved passage in batch 1, and times out batch 2. The partial draft keeps that passage and blocks Submit.

These demo jobs use scripted model responses with the local Jira and approved documents. **Generate again** starts a normal job for the same project and sprint.

## Stop

Press `Ctrl+C` in each app terminal. To stop PostgreSQL, run inside Ubuntu.

```bash
sudo service postgresql stop
```
