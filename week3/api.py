"""Local project-scoped search API; run separately from previous weeks."""

from typing import Literal
from datetime import datetime, timezone

import psycopg
from fastapi import FastAPI, HTTPException
from openai import APITimeoutError, OpenAIError, RateLimitError
from pydantic import BaseModel, ConfigDict, Field

from week3.embeddings import EMBEDDING_MODEL, create_client
from week3 import rag
from week3.search import (
    MAX_QUESTION_CHARACTERS,
    MAX_COSINE_DISTANCE,
    NO_CONTEXT_MESSAGE,
    TOP_K,
    SearchConfigurationError,
    load_allowed_project,
    require_project_access,
    search_documents,
    validate_question,
)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: Literal["ALPHA", "BETA", "GAMMA"]
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARACTERS, pattern=r"\S")


class SearchChunk(BaseModel):
    chunk_id: str
    doc_id: str
    project_id: str
    title: str
    source: str
    page: int | None = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    text: str
    token_count: int = Field(gt=0)
    embedding_model: str
    distance: float = Field(allow_inf_nan=False)


class SearchResponse(BaseModel):
    project_id: str
    top_k: Literal[5] = TOP_K
    embedding_model: str = EMBEDDING_MODEL
    metric: Literal["cosine_distance"] = "cosine_distance"
    chunks: list[SearchChunk] = Field(max_length=TOP_K)
    max_distance: float = MAX_COSINE_DISTANCE
    status: Literal["context_found", "no_relevant_context"] = "context_found"
    message: str | None = None


app = FastAPI(title="Week 3 Document Search", version="0.1")


@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest) -> SearchResponse:
    try:
        allowed_project = load_allowed_project()
        require_project_access(request.project_id, allowed_project)
    except SearchConfigurationError:
        raise HTTPException(503, "Search project scope is not configured.") from None
    except PermissionError:
        raise HTTPException(403, "Project access denied.") from None
    try:
        validate_question(request.question)
    except ValueError:
        raise HTTPException(422, "Question exceeds the search input limit.") from None
    try:
        client = create_client()
    except OpenAIError:
        raise HTTPException(503, "Embedding service is not configured.") from None
    try:
        with client:
            chunks = search_documents(client, request.question, request.project_id, allowed_project)
            return SearchResponse(
                project_id=request.project_id, chunks=chunks,
                status="context_found" if chunks else "no_relevant_context",
                message=None if chunks else NO_CONTEXT_MESSAGE,
            )
    except APITimeoutError:
        raise HTTPException(504, "Embedding service timed out.") from None
    except RateLimitError:
        raise HTTPException(503, "Embedding service is rate limited.") from None
    except OpenAIError:
        raise HTTPException(502, "Embedding request failed.") from None
    except (SearchConfigurationError, psycopg.Error):
        raise HTTPException(503, "Search database is unavailable or not configured.") from None
    except ValueError:
        raise HTTPException(502, "Search backend returned invalid data.") from None


class AnswerResponse(rag.Answer):
    project_id: str
    chunks: list[SearchChunk] = Field(max_length=TOP_K)
    max_distance: float = MAX_COSINE_DISTANCE


@app.post("/ask", response_model=AnswerResponse)
def ask(request: SearchRequest) -> AnswerResponse:
    # search() performs the same authorization, retrieval and cutoff as /search.
    context = search(request)
    try:
        if not context.chunks:
            result = rag.respond(None, request.question, {"chunks": []}, "")
        else:
            with create_client() as client:
                result = rag.respond(
                    client, request.question, {"chunks": [chunk.model_dump() for chunk in context.chunks]},
                    datetime.now(timezone.utc).isoformat(),
                )
        return AnswerResponse(project_id=request.project_id, chunks=context.chunks,
                              **{field: result[field] for field in ("decision", "message", "citations")})
    except APITimeoutError:
        raise HTTPException(504, "Answer service timed out.") from None
    except RateLimitError:
        raise HTTPException(503, "Answer service is rate limited.") from None
    except (OpenAIError, ValueError):
        raise HTTPException(502, "Answer service returned invalid data or failed.") from None
