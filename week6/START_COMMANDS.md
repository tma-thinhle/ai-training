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
.\.venv\Scripts\python.exe -B -m uvicorn week6.api:app --host 127.0.0.1 --port 8007
```

Open [Weekly reports](http://127.0.0.1:8007/). Select a demo identity, enable **Authorize**, and generate a report. Database and paid-model settings come from the repository-root `.env`.

## Stop

Press `Ctrl+C` in each app terminal. To stop PostgreSQL, run inside Ubuntu.

```bash
sudo service postgresql stop
```
