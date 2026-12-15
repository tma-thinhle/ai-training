"""Read-only mock Jira service for WEEK 5. Synthetic data only.
WARNING: X-Allowed-Project is a teaching mock, NOT production authentication.
"""
import json
from fastapi import Depends, FastAPI, HTTPException, Header, Response
from .jira_fixtures import DATASET_FILES, DATASET_HEADER, DatasetKey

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
                      issues=Depends(selected_issues)):
    require_access(project_key,x_allowed_project)
    return [i for i in issues if i["project_id"]==project_key and i["sprint_id"]==sprint_id]
@app.get("/issues/{issue_key}")
def get_issue_details(issue_key: str, x_allowed_project: str|None=Header(default=None),
                      issues=Depends(selected_issues)):
    found=next((i for i in issues if i["issue_key"]==issue_key),None)
    if found is None:raise HTTPException(404,"Issue not found")
    require_access(found["project_id"],x_allowed_project)
    return found
