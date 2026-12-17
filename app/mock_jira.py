"""Read-only mock Jira service for WEEK 5. Synthetic data only.
WARNING: X-Allowed-Project is a teaching mock, NOT production authentication.
"""
import csv
import io
import json
from fastapi import Depends, FastAPI, HTTPException, Header, Query, Response
from .jira_fixtures import DATASET_FILES, DATASET_HEADER, SPRINT_PAGE_SIZE, DatasetKey

app=FastAPI(title="Training Mock Jira", version="0.1")
DATASETS = {key: json.loads(path.read_text(encoding="utf-8")) for key, path in DATASET_FILES.items()}
ISSUES = DATASETS["starter"]
PROJECTS={"ALPHA","BETA","GAMMA"}

def selected_issues(response: Response, dataset: DatasetKey=Header(default="starter", alias=DATASET_HEADER)):
    response.headers[DATASET_HEADER] = dataset
    return DATASETS[dataset]

def require_access(project: str, x_allowed_project: str|None):
    if project not in PROJECTS: raise HTTPException(404,"Project not found")
    if x_allowed_project!=project: raise HTTPException(403,"Training access denied")
@app.get("/projects/{project_key}")
def get_project_info(project_key: str, x_allowed_project: str|None=Header(default=None),
                     issues=Depends(selected_issues)):
    require_access(project_key,x_allowed_project)
    return {"project_key":project_key,"issue_count":sum(x["project_id"]==project_key for x in issues)}
@app.get("/projects/{project_key}/sprints/{sprint_id}/issues")
def get_sprint_issues(project_key: str, sprint_id: int, x_allowed_project: str|None=Header(default=None),
                      issues=Depends(selected_issues), offset: int=Query(0, ge=0),
                      limit: int=Query(SPRINT_PAGE_SIZE, gt=0)):
    require_access(project_key,x_allowed_project)
    items = sprint_items(issues, project_key, sprint_id)
    page = items[offset:offset + min(limit, SPRINT_PAGE_SIZE)]
    return {"total": len(items), "issues": [issue_summary(item) for item in page]}


def issue_summary(item):
    fields = ("project_id", "sprint_id", "issue_key", "summary", "status", "priority", "due_date")
    return {**{key: item[key] for key in fields}, "blocker": (item["blocker"] or "")[:160] or None}


def sprint_items(issues, project_key, sprint_id):
    return [issue for issue in issues if issue["project_id"] == project_key and issue["sprint_id"] == sprint_id]


@app.get("/projects/{project_key}/sprints/{sprint_id}/export.csv")
def export_sprint(project_key: str, sprint_id: int, response: Response,
                  x_allowed_project: str | None = Header(default=None), issues=Depends(selected_issues)):
    require_access(project_key, x_allowed_project)
    items = sprint_items(issues, project_key, sprint_id)
    columns = ("issue_key", "project_id", "sprint_id", "summary", "status", "priority", "issue_type",
               "assignee", "due_date", "blocker", "description", "dependency_keys")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(columns)
    for item in items:
        values = [item.get(column) for column in columns[:-1]] + ["; ".join(item.get("dependency_keys", []))]
        writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                         else value for value in values])
    return Response(output.getvalue(), media_type="text/csv", headers={DATASET_HEADER: response.headers[DATASET_HEADER],
                    "X-Issue-Count": str(len(items))})
@app.get("/issues/{issue_key}")
def get_issue_details(issue_key: str, x_allowed_project: str|None=Header(default=None),
                      issues=Depends(selected_issues)):
    found=next((i for i in issues if i["issue_key"]==issue_key),None)
    if found is None:raise HTTPException(404,"Issue not found")
    require_access(found["project_id"],x_allowed_project)
    return found
