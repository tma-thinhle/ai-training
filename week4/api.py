"""Authenticated project Q&A; model work is disabled unless an operator enables it."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Iterator
from uuid import UUID, uuid4
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from argon2.exceptions import HashingError
import psycopg

from week4.rag import answer, prompt, rerank, rewrite, search
from week4 import accounts, auth
from week4.infra import costs, database, embeddings, provider
from week4.ingestion.chunking import count_tokens
from week4.infra.timing import measure
from week4.web.routes import STATIC_ROOT, router as web_router

MAX_QUESTION_TOKENS = 512
MAX_ANSWER_TOKENS = 1024
COST_RUNS_ROOT = Path(__file__).resolve().parent / "runs"

app = FastAPI(title="Week 4 Knowledge Assistant", version="0.1")
app.mount("/assets", StaticFiles(directory=STATIC_ROOT), name="assets")
app.include_router(web_router)
bearer = HTTPBearer(auto_error=False)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path in {"/signup", "/login"}:
        # FastAPI's default errors can echo the submitted password/body.
        return JSONResponse(status_code=422, content={"detail": "Invalid signup or login input."})
    return await request_validation_exception_handler(request, exc)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    user_id: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=8, max_length=128)

    @field_validator("user_id")
    @classmethod
    def clean_user_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("User ID must contain text.")
        return value.strip()


class SignupRequest(LoginRequest):
    project_id: str = Field(min_length=1, max_length=100)

    @field_validator("project_id")
    @classmethod
    def clean_project_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Project ID must contain text.")
        return value.strip()


class SessionResponse(BaseModel):
    user_id: str
    project_ids: list[str]
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


def session_response(session: accounts.Session, response: Response) -> SessionResponse:
    response.headers["Cache-Control"] = "no-store"
    return SessionResponse(user_id=session.user_id, project_ids=list(session.project_ids),
                           access_token=session.access_token, expires_at=session.expires_at)


@app.post("/signup", response_model=SessionResponse, status_code=201)
def signup(request: SignupRequest, response: Response) -> SessionResponse:
    try:
        session = accounts.signup(request.user_id, request.password.get_secret_value(), request.project_id)
        return session_response(session, response)
    except accounts.UserExistsError:
        raise HTTPException(409, "User ID already exists.") from None
    except accounts.UnknownProjectError:
        raise HTTPException(400, "Project does not exist.") from None
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError, psycopg.Error, HashingError):
        raise HTTPException(503, "Authentication service is unavailable.") from None


@app.post("/login", response_model=SessionResponse)
def login(request: LoginRequest, response: Response) -> SessionResponse:
    try:
        session = accounts.login(request.user_id, request.password.get_secret_value())
        return session_response(session, response)
    except accounts.InvalidCredentialsError:
        raise HTTPException(401, "Invalid user ID or password.") from None
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError, psycopg.Error):
        raise HTTPException(503, "Authentication service is unavailable.") from None


@app.get("/projects", response_model=list[str])
def projects() -> list[str]:
    try:
        return accounts.list_projects()
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError, psycopg.Error):
        raise HTTPException(503, "Project list is unavailable.") from None


def get_current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    """Resolve identity from a bearer credential, never a caller-supplied user ID."""
    try:
        if credentials is None:
            raise auth.InvalidTokenError("Invalid or inactive token.")
        token_hash = auth.hash_token(credentials.credentials)
        with measure("access"), database.connect_database() as connection:
            record = auth.find_token_record(connection, token_hash)
            return auth.verify_token(credentials.credentials, record, datetime.now(timezone.utc))
    except auth.InvalidTokenError:
        raise HTTPException(
            status_code=401, detail="Invalid or inactive token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError,
            psycopg.Error, ValueError):
        raise HTTPException(503, "Authentication service is unavailable.") from None


@app.post("/logout", status_code=204)
def logout(user_id: str = Depends(get_current_user),
           credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Response:
    try:
        accounts.logout(user_id, credentials.credentials)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError, psycopg.Error):
        raise HTTPException(503, "Authentication service is unavailable.") from None


class CurrentUserResponse(BaseModel):
    user_id: str


@app.get("/me", response_model=CurrentUserResponse)
def me(user_id: str = Depends(get_current_user)) -> CurrentUserResponse:
    return CurrentUserResponse(user_id=user_id)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    project_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=16000)

    @field_validator("project_id", "question")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value must contain text.")
        return value

    @field_validator("question")
    @classmethod
    def bound_question(cls, value: str) -> str:
        if count_tokens(value) > MAX_QUESTION_TOKENS:
            raise ValueError("Question exceeds the 512-token limit.")
        return value


class CitationResponse(BaseModel):
    source_id: str
    doc_id: str
    title: str
    source: str
    document_version: int
    chunk_id: UUID
    start_char: int
    end_char: int
    text_hash: str
    passage: str


class ClaimResponse(BaseModel):
    text: str
    citations: list[CitationResponse]


class AskResponse(BaseModel):
    project_id: str
    status: answer.AnswerStatus
    claims: list[ClaimResponse]


@dataclass(frozen=True)
class AskRuntime:
    user_id: str
    client: OpenAI
    model: str
    reranker: rerank.MiniLMRanker | None = None
    rewrite_enabled: bool = False


def _check_project_access(user_id: str, project_id: str) -> None:
    with measure("access"), database.connect_database() as connection:
        connection.read_only = True
        auth.require_project_access(connection, user_id, project_id)


def get_ask_runtime(request: AskRequest, user_id: str = Depends(get_current_user)) -> Iterator[AskRuntime]:
    """Authorize before reading provider credentials; never enable work from a body field."""
    try:
        _check_project_access(user_id, request.project_id)
        settings = provider.load_settings()
        model = settings.get("WEEK4_ANSWER_MODEL")
        if settings.get("WEEK4_ENABLE_MODEL_CALLS") != "1" or not isinstance(model, str) or not model.strip():
            raise HTTPException(503, "Question answering is not enabled.")
        flag = settings.get("WEEK4_ENABLE_RERANKER")
        if flag not in (None, "0", "1"):
            raise rerank.RerankError("WEEK4_ENABLE_RERANKER accepts 0 or 1.")
        rewrite_flag = settings.get("WEEK4_ENABLE_QUERY_REWRITE")
        if rewrite_flag not in (None, "0", "1"):
            raise ValueError("WEEK4_ENABLE_QUERY_REWRITE accepts 0 or 1.")
        ranker = rerank.load_reranker(settings.get("WEEK4_RERANKER_MODEL_DIR")) if flag == "1" else None
        client = provider.create_client(settings)
    except PermissionError:
        raise HTTPException(403, "Project access denied.") from None
    except rerank.RerankError:
        raise HTTPException(503, "Reranking is unavailable.") from None
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError,
            psycopg.Error, ValueError, OSError, UnicodeError):
        raise HTTPException(503, "Question answering is unavailable.") from None
    try:
        yield AskRuntime(user_id, client, model.strip(), ranker, rewrite_flag == "1")
    finally:
        client.close()


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, runtime: AskRuntime = Depends(get_ask_runtime),
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> AskResponse:
    try:
        directory = COST_RUNS_ROOT / ("api-" + uuid4().hex)
        with costs.CostLog(directory) as cost_log:
            with measure("retrieve"):
                search_query = None
                if runtime.rewrite_enabled:
                    with measure("rewrite"):
                        search_query = rewrite.rewrite_question(
                            request.question, client=runtime.client, model=runtime.model,
                            cost_log=cost_log, reference_id=directory.name, project_id=request.project_id)
                candidate_k = rerank.CANDIDATES if runtime.reranker is not None else search.DEFAULT_TOP_K
                retrieved = search.retrieve(request.question, user_id=runtime.user_id, project_id=request.project_id,
                                            client=runtime.client, max_input_tokens=MAX_QUESTION_TOKENS,
                                            top_k=candidate_k, cost_log=cost_log, reference_id=directory.name,
                                            search_query=search_query)
                if runtime.reranker is not None and retrieved.hits:
                    with measure("rerank"):
                        order, _, _ = runtime.reranker.rank(retrieved.question, [hit.text for hit in retrieved.hits])
                        retrieved = replace(retrieved, hits=tuple(retrieved.hits[i] for i in order[:search.DEFAULT_TOP_K]))
            with measure("prompt"):
                prepared = prompt.build_prompt(retrieved)
            with measure("answer"):
                generated = answer.generate_answer(prepared, client=runtime.client, model=runtime.model,
                                                   max_output_tokens=MAX_ANSWER_TOKENS, cost_log=cost_log,
                                                   reference_id=directory.name, project_id=request.project_id)
            # A long provider request must not keep using a token/membership revoked meanwhile.
            if get_current_user(credentials) != runtime.user_id:
                raise HTTPException(401, "Invalid or inactive token.", headers={"WWW-Authenticate": "Bearer"})
            _check_project_access(runtime.user_id, request.project_id)
            claims = []
            for claim in generated.answer.claims:
                citations = [CitationResponse(
                    source_id=source.source_id, doc_id=source.hit.doc_id, title=source.hit.title,
                    source=source.hit.source, document_version=source.hit.document_version,
                    chunk_id=source.hit.chunk_id, start_char=source.hit.start_char,
                    end_char=source.hit.end_char, text_hash=source.hit.text_hash, passage=source.hit.text)
                    for source in claim.citations]
                claims.append(ClaimResponse(text=claim.text, citations=citations))
            return AskResponse(project_id=request.project_id, status=generated.answer.status, claims=claims)
    except prompt.PromptBudgetError:
        raise HTTPException(503, "Retrieved evidence exceeds the configured context limit.") from None
    except PermissionError:
        raise HTTPException(403, "Project access denied.") from None
    except (embeddings.EmbeddingRequestError, answer.GenerationFailure, rewrite.RewriteFailure):
        raise HTTPException(502, "The model did not return a usable response.") from None
    except rerank.RerankError:
        raise HTTPException(503, "Reranking is unavailable.") from None
    except (database.DatabaseConfigurationError, database.DatabaseConnectionError,
            psycopg.Error, ValueError, KeyError, TypeError, costs.CostLoggingError):
        raise HTTPException(503, "Question answering is unavailable.") from None


# Week 5 extends this app; account, web and RAG routes keep their existing helpers.
from week5.api import create_router as _create_jira_router

app.include_router(_create_jira_router(authenticate=get_current_user,
                                      check_access=_check_project_access, bearer=bearer))
