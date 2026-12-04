
SELECT * FROM (
SELECT chunk_id, doc_id, project_id, title, source, page,
       start_char, end_char, text, token_count, embedding_model,
       embedding <=> %s::vector AS distance
FROM document_chunks
WHERE project_id = %s
ORDER BY distance ASC
LIMIT %s
) AS nearest
ORDER BY distance ASC, chunk_id ASC
