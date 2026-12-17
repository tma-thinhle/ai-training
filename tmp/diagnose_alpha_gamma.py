"""Read-only live RAG diagnostic; saves exact prompt and raw model output."""
import json
from pathlib import Path
from datetime import datetime, timezone

from week4.infra import costs, provider
from week4.rag import answer, prompt, search


def main():
    output = Path("tmp/alpha-gamma-diagnostic") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    output.mkdir(parents=True, exist_ok=True)
    settings = provider.load_settings()
    cases = [
        ("combined-alpha", "linh", "ALPHA", "When is Project Alpha uat signoff date? And how about GAMMA release?"),
        ("alpha-only", "linh", "ALPHA", "When is Project Alpha uat signoff date?"),
        ("alpha-typo", "linh", "ALPHA", "When is Project Alpha uatsisignoff date?"),
        ("gamma-in-alpha", "linh", "ALPHA", "When is GAMMA release?"),
        ("gamma-only", "hoa", "GAMMA", "When is GAMMA release?"),
    ]
    with provider.create_client(settings) as client, costs.CostLog(output) as log:
        for name, user, project, question in cases:
            record = {"case": name, "project_id": project, "question": question,
                      "model": settings["WEEK4_ANSWER_MODEL"],
                      "configuration": "dense top-5, no rewrite, no rerank; real DB/provider; existing authorized reader"}
            try:
                retrieved = search.retrieve(question, user_id=user, project_id=project, client=client,
                                            max_input_tokens=512, cost_log=log, reference_id=name)
                prepared = prompt.build_prompt(retrieved)
                record["prompt"] = prepared.to_messages()
                record["hits"] = [{"doc_id": hit.doc_id, "project_id": hit.project_id,
                                   "chunk_id": str(hit.chunk_id), "distance": hit.distance,
                                   "text": hit.text} for hit in retrieved.hits]
                generated = answer.generate_answer(prepared, client=client, model=settings["WEEK4_ANSWER_MODEL"],
                                                   max_output_tokens=1024, cost_log=log, reference_id=name,
                                                   project_id=project)
                record["raw_response"] = generated.raw_response
                record["status"] = generated.answer.status
                record["answer_requests"] = generated.requests
                record["response_id"] = generated.response_id
            except Exception as error:
                record["error_type"] = type(error).__name__
                if isinstance(error, answer.GenerationFailure):
                    record["failure_reason"] = error.reason
                    record["raw_response"] = error.raw_response
            (output / (name + ".json")).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({k: v for k, v in record.items() if k not in {"prompt", "hits"}}, ensure_ascii=False), flush=True)
            print("hits", [(h["doc_id"], round(h["distance"], 4)) for h in record.get("hits", [])], flush=True)


if __name__ == "__main__":
    main()
