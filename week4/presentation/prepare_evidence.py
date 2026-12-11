"""Export selected saved evidence for a static presentation; no DB/provider calls."""
import ast
import hashlib
import json
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parent / 'reports'


def main():
    sources = {}

    def read(relative):
        path = REPORTS / relative
        raw = path.read_bytes()
        sources[str(relative)] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw.decode('utf-8-sig'))

    canonical = {}
    for case_id in ('RAG-01', 'RAG-04', 'RAG-25', 'RAG-29'):
        canonical[case_id] = read(f'submission-for-week4/artifacts/canonical/cases/{case_id}.json')
    rewrite = read('long-documents/2026-12-11-online-rewrite/artifacts/cases/LONG-NAT-36.json')
    dense = read('long-documents/2026-12-11-natural-rerank/artifacts/results.json')
    online = read('long-documents/2026-12-11-online-rewrite/artifacts/recovery/summary.json')
    gold_alignment = read('submission-for-week4/artifacts/gold_alignment.json')
    rewrite_source = HERE.parent / 'rag/rewrite.py'
    rewrite_tree = ast.parse(rewrite_source.read_text(encoding='utf-8'))
    rewrite_prompt = next(ast.literal_eval(item.value) for item in rewrite_tree.body
                          if isinstance(item, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == 'SYSTEM_PROMPT'
                                  for target in item.targets))
    sources['week4/rag/rewrite.py'] = hashlib.sha256(rewrite_source.read_bytes()).hexdigest()

    def receipts(relative):
        path = REPORTS / relative
        raw = path.read_bytes()
        sources[str(relative)] = hashlib.sha256(raw).hexdigest()
        rows = [json.loads(line) for line in raw.decode('utf-8').splitlines() if line.strip()]
        result = []
        for operation in dict.fromkeys(row['operation'] for row in rows):
            selected = [row for row in rows if row['operation'] == operation]
            result.append({
                'operation': operation, 'attempts': len(selected),
                'succeeded': sum(row['status'] == 'succeeded' for row in selected),
                'input_tokens': sum(row.get('input_tokens') or 0 for row in selected),
                'output_tokens': sum(row.get('output_tokens') or 0 for row in selected),
                'known_cost': str(sum((Decimal(row['estimated_cost_usd']) for row in selected
                                       if row.get('estimated_cost_usd') is not None), Decimal(0))),
                'unknown': sum(row.get('estimated_cost_usd') is None for row in selected),
            })
        return result

    evidence = {
        'canonical': canonical,
        'rewrite': {'case_id': rewrite['case_id'], 'question': rewrite['question'],
                    'search_query': rewrite['search_query'], 'system_prompt': rewrite_prompt},
        'dense_rerank': dense['summary'],
        'online_timing': online['timing'],
        'gold_alignment': gold_alignment,
        'costs': {
            'canonical': receipts('submission-for-week4/artifacts/canonical/requests.jsonl'),
            'online': receipts('long-documents/2026-12-11-online-rewrite/artifacts/recovery/requests.jsonl'),
        },
        'schema': (HERE.parent / 'infra/schema.sql').read_text(encoding='utf-8'),
        'sources': sources,
    }
    (HERE / 'evidence.js').write_text('window.W4_EVIDENCE = ' + json.dumps(evidence, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')
    print(f'Prepared {len(canonical)} saved cases; {len(sources)} source hashes. No live calls.')


if __name__ == '__main__':
    main()
