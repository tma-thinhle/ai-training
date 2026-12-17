'use strict';
const E = window.W4_EVIDENCE;
const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const arrow = '<span class="arrow" aria-hidden="true">→</span>';
const badge = (text, cls='') => `<span class="badge ${cls}">${esc(text)}</span>`;
const node = (name, code='', active=false) => `<div class="node${active?' active':''}"><strong>${esc(name)}</strong>${code?`<code>${esc(code)}</code>`:''}</div>`;
const flow = items => `<div class="flow">${items.map(x=>node(x)).join(arrow)}</div>`;
const action = (id, text='Chi tiết') => `<button class="text-button" data-detail="${id}">${text}</button>`;
const source = (path, text='Evidence') => `<a href="../reports/${path}" target="_blank" rel="noopener">${text}</a>`;
const counts = items => `<div class="count-grid">${items.map(([n,label])=>`<div class="count"><strong>${n}</strong><span>${label}</span></div>`).join('')}</div>`;
const bars = (items,total=40) => `<div class="bars">${items.map(([label,n])=>`<div class="bar-row"><span class="bar-label">${label}</span><div class="track"><div class="fill" style="width:${n/total*100}%"></div></div><strong class="bar-value">${n}/${total}</strong></div>`).join('')}</div>`;
const dots = (n,total=40) => `<div class="dotgrid" role="img" aria-label="${n} trên ${total}">${Array.from({length:total},(_,i)=>`<i${i>=n?' class="miss"':''}></i>`).join('')}</div>`;
const records = items => `<div class="records">${items.map(x=>`<div class="record ${x.cls||''}"><strong>${esc(x.text)}</strong>${x.id?`<code>${esc(x.id)}</code>`:''}${x.vector?`<code>${esc(x.vector)}</code>`:''}</div>`).join('')}</div>`;
const sketch = (type) => {
  const paths = {search:'<circle cx="19" cy="19" r="12"/><path d="m28 28 13 13M13 17h12M13 22h8"/>',prompt:'<rect x="8" y="5" width="32" height="38" rx="3"/><path d="M15 14h18M15 22h18M15 30h10"/>',answer:'<path d="M6 8h36v27H23l-9 8v-8H6zM13 17h22M13 25h15"/>'};
  return `<svg viewBox="0 0 48 48" aria-hidden="true">${paths[type]}</svg>`;
};
const rag = () => `<div class="rag-flow">${[['Retrieval','Tìm passage','search'],['Augmentation','Ghép prompt','prompt'],['Generation','Sinh câu trả lời','answer']].map(([name,label,type])=>`<div class="rag-box">${sketch(type)}<strong>${name}</strong><span>${label}</span>${name==='Augmentation'?action('prompt','Xem prompt'):''}</div>`).join(arrow)}</div>`;
const sectionList = [];
function slide(id,title,body,opening=false){sectionList.push({id,title});return `<section class="slide${opening?' opening':''}" id="${id}" aria-labelledby="${id}-title"><div class="inner">${opening?`<h1 id="${id}-title"><span>Week 4</span>RAG</h1>`:`<h2 id="${id}-title">${title}</h2>`}${body}</div></section>`;}
const fields = (title, rows) => `<article class="schema-card"><h3>${title}</h3>${rows.map(([name,key])=>`<div class="field"><code>${name}</code><span class="key">${key||''}</span></div>`).join('')}</article>`;
const model = `<div class="schema">${fields('documents',[['doc_id','PK'],['project_id','FK'],['body · title · source'],['content_hash'],['chunking_hash · version']])}${fields('document_chunks',[['chunk_id','PK · UUID'],['doc_id','FK'],['position','UNIQUE / doc'],['start_char · end_char'],['text_hash','FK']])}${fields('embeddings',[['text_hash','PK'],['text'],['embedding','1536']])}</div><div class="relationship"><span>document 1 → N bản ghi chunk</span><span>vector 1 → N bản ghi chunk</span></div>`;
const original = ['A','B','C','D','E'].map((text,i)=>({text,id:`c0${i+1}`,vector:`v${text}`}));
const updated = [{text:'A',id:'c01',vector:'vA'},{text:'C',id:'c03',vector:'vC',cls:'blue'},{text:'B2',id:'c06',vector:'vB2',cls:'blue'},{text:'E',id:'c05',vector:'vE',cls:'blue'},{text:'A',id:'c07',vector:'vA',cls:'blue'}];
const canonicalPath = 'submission-for-week4';
const longPath = 'long-documents/2026-12-11-';
const saveDiagram = `<svg class="save-diagram" viewBox="0 0 1100 625" role="img" aria-labelledby="save-diagram-title save-diagram-desc">
<title id="save-diagram-title">Luồng save_document</title>
<desc id="save-diagram-desc">Đầu vào đã có document, kế hoạch chunks và vectors. Kiểm tra đầu vào trước transaction. Trong transaction: ghi document và kiểm tra version, khóa và kiểm tra chunks, lưu và kiểm tra vectors, xóa chunks cũ, cập nhật vị trí, thêm chunks mới. Thành công thì commit và trả version; lỗi trong transaction thì rollback rồi báo lỗi.</desc>
<defs><marker id="save-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="#275de5"/></marker></defs>
<rect class="save-boundary" x="15" y="130" width="780" height="350" rx="14"/>
<text x="550" y="161" class="save-label">Transaction</text>
<g class="save-paths"><path d="M355 42H410"/><path d="M690 42H810"/><path d="M550 74V105H147V185"/><path d="M255 217H295"/><path d="M510 217H550"/><path d="M657 250V310"/><path d="M550 342H510"/><path d="M295 342H255"/><path d="M147 375V525"/><path d="M255 555H295"/><path d="M795 342H845"/><path d="M950 310V74"/></g>
<text x="751" y="99" class="save-condition">Không hợp lệ</text>
<text x="950" y="412" class="save-condition">Có lỗi trong transaction</text>
<g class="save-box"><rect x="35" y="10" width="320" height="64" rx="8"/><text x="195" y="36"><tspan x="195">Document · kế hoạch chunks</tspan><tspan x="195" dy="25">Vectors đã chuẩn bị</tspan></text></g>
<g class="save-box"><rect x="410" y="10" width="280" height="64" rx="8"/><text x="550" y="48">Kiểm tra đầu vào</text></g>
<g class="save-box"><rect x="810" y="10" width="240" height="64" rx="8"/><text x="930" y="48">Báo lỗi</text></g>
<g class="save-box"><rect x="40" y="185" width="215" height="65" rx="8"/><text x="147" y="211"><tspan x="147">1 · Ghi document</tspan><tspan x="147" dy="25">Kiểm tra version</tspan></text></g>
<g class="save-box"><rect x="295" y="185" width="215" height="65" rx="8"/><text x="402" y="211"><tspan x="402">2 · Khóa và kiểm tra</tspan><tspan x="402" dy="25">chunks hiện tại</tspan></text></g>
<g class="save-box"><rect x="550" y="185" width="215" height="65" rx="8"/><text x="657" y="211"><tspan x="657">3 · Lưu vectors mới</tspan><tspan x="657" dy="25">Kiểm tra đủ vectors</tspan></text></g>
<g class="save-box"><rect x="550" y="310" width="215" height="65" rx="8"/><text x="657" y="336"><tspan x="657">4 · Xóa chunks</tspan><tspan x="657" dy="23">không còn dùng</tspan></text></g>
<g class="save-box"><rect x="295" y="310" width="215" height="65" rx="8"/><text x="402" y="348">5 · Sửa vị trí chunks</text></g>
<g class="save-box"><rect x="40" y="310" width="215" height="65" rx="8"/><text x="147" y="348">6 · Thêm chunks mới</text></g>
<g class="save-box save-success"><rect x="40" y="525" width="215" height="60" rx="8"/><text x="147" y="562">Commit</text></g>
<g class="save-box"><rect x="295" y="525" width="250" height="60" rx="8"/><text x="420" y="562">Trả version mới</text></g>
<g class="save-box save-rollback"><rect x="845" y="310" width="210" height="65" rx="8"/><text x="950" y="348">Rollback</text></g>
</svg>`;
const html = [
slide('rag','Week 4 — RAG',rag(),true),
slide('pipeline','Luồng RAG',`<div class="lane"><span class="lane-label">Dữ liệu</span>${flow(['JSON','Chunk','Embedding','PostgreSQL'])}</div>${rag()}<div class="actions">${action('pipeline','Xem các bước')}${badge('FastAPI · /ask')}${badge('pgvector · EC2')}</div>`),
slide('permissions','Phân quyền',`<div class="account-map">${node('Token','Trình duyệt gửi')}${arrow}${node('Hash token','Đối chiếu DB')}${arrow}${node('User','linh')}${arrow}${node('Quyền project','ALPHA',true)}</div><div class="grid cols2"><div class="paper"><h3>ALPHA</h3>${records([{text:'A1',cls:'blue'},{text:'A2',cls:'blue'}])}<div class="big-answer">✓</div></div><div class="paper"><h3>BETA</h3>${records([{text:'B1'},{text:'B2'}])}<div class="big-answer">403</div></div></div><div class="actions">${badge('Token không hợp lệ → 401')}${badge('SQL filter → top-k','blue')}${action('permissions','Luồng token')}</div>`),
slide('database','Thiết kế database',`<div class="account-map">${['app_users','access_tokens','projects','project_memberships'].map(x=>node(x)).join('')}</div>${model}<div class="actions">${action('schema','Schema SQL')}${action('keys','Keys và indexes')}</div>`),
slide('create','Thêm tài liệu',`<div class="tabs" role="group" aria-label="Các bước thêm tài liệu">${['Tài liệu','Chia chunk','Vector','Lưu'].map((x,i)=>`<button data-create="${i}" aria-pressed="${i===0}">${x}</button>`).join('')}</div><div id="create-visual" class="record-panel" aria-live="polite"></div><div id="create-counts"></div>`),
slide('update','Cập nhật tài liệu',`<div class="update-meta">${badge('DOC-1')}<span id="update-version">version 1</span></div><div class="record-label">Trước</div>${records(original)}<div style="height:32px"></div><div class="record-label">Sau</div><div id="update-records" aria-live="polite"></div><div class="step-controls"><button id="update-prev">←</button><button id="update-next">Tiếp →</button><output id="update-stage"></output></div><div id="update-counts"></div><div class="actions">${badge('Minh họa','dashed')}${action('update','Records và matching')}</div>`),
slide('unchanged','Ingest lại',`<div class="tabs" role="group" aria-label="Loại thay đổi">${['Không đổi','Chỉ metadata','Đổi nội dung'].map((x,i)=>`<button data-ingest="${i}" aria-pressed="${i===0}">${x}</button>`).join('')}</div><div id="ingest-visual" aria-live="polite"></div><div class="actions">${action('unchanged','Phạm vi tiết kiệm')}</div>`),
slide('delete','Đọc và xóa',`<div class="tabs" role="group" aria-label="Thao tác">${['Đọc','Xóa đoạn','Xóa document'].map((x,i)=>`<button data-delete="${i}" aria-pressed="${i===0}">${x}</button>`).join('')}</div><div id="delete-visual" aria-live="polite"></div><div class="actions">${action('delete','Phạm vi đã triển khai')}</div>`),
slide('generation','Augmentation và Generation',`<div class="grid cols2"><div class="prompt-box"><h3>Prompt</h3>${node('Câu hỏi')}<div class="source-line">Top-k retrieved chunks</div></div><div class="stack">${node('LLM','Generation',true)}<div class="source-line">Câu trả lời + trích dẫn</div><div class="source-line">Citation → document · version · range</div></div></div><div class="actions">${action('prompt','Prompt thật')}${action('citation','Xem claim và nguồn')}</div>`),
slide('uncertainty','Thiếu bằng chứng và xung đột',`<div class="grid cols3"><div class="status-box"><strong>answered</strong>${node('Claim → S1', '',true)}</div><div class="status-box"><strong>unanswerable</strong>${node('claims: []')}</div><div class="status-box"><strong>conflict</strong>${node('S1 ↔ S2')}</div></div><div class="actions">${action('abstain','Case abstention thật')}${action('conflict','Phạm vi conflict')}</div>`),
slide('rewrite','Query rewriting',`<div class="flow tool-flow">${node('Câu hỏi gốc')}${arrow}${node('GPT-6 Luna','OpenAI · Responses API',true)}${arrow}${node('Search query','JSON · Pydantic')}</div><div class="flow tool-flow lower-flow">${node('Search query')}${arrow}${node('Embedding','text-embedding-3-small')}${arrow}${node('Tìm passage','pgvector · đúng project')}</div><div class="route-line"><span>Câu hỏi gốc</span>${arrow}<span>Reranker + answer model</span></div><div class="actions">${action('rewrite-prompt','Prompt rewrite')}${action('rewrite-example','Ví dụ thật')}${action('rewrite','Cách hoạt động và kết quả')}${source(longPath+'online-rewrite/README.md')}</div>`),
slide('rerank','Reranking',`<div class="flow tool-flow">${node('10 đoạn','Cùng một câu hỏi')}${arrow}${node('MiniLM-L6-v2','Chạy trên máy · ONNX Runtime',true)}${arrow}${node('Chọn 5 đoạn','Phù hợp nhất lên trước')}</div><div class="legend"><i></i>Đoạn cần cho câu trả lời · minh họa</div><div id="rerank-visual"></div><div class="actions"><button id="rerank-toggle" aria-pressed="false">Rerank</button>${action('rerank','Cách hoạt động và giới hạn')}</div><div class="numbers"><strong>32/40</strong>${arrow}<strong>35/40</strong></div>`),
slide('comparison','Kết hợp các cải tiến',`<div class="tabs" role="group" aria-label="Giai đoạn đo"><button data-compare="0" aria-pressed="true">10 candidates</button><button data-compare="1" aria-pressed="false">5 passage cuối</button></div><div id="comparison-bars" aria-live="polite"></div><div class="actions">${badge('40 câu tự nhiên · đủ evidence')}${action('comparison','Phạm vi so sánh')}</div>`),
slide('demo','Hỏi đáp và nguồn',`<div class="case-label">${badge('Kết quả thật đã lưu','blue')}<a href="http://127.0.0.1:8004/login" target="_blank" rel="noopener">Mở ứng dụng ↗</a></div><div class="paper"><div id="demo-question" class="question"></div><div id="demo-answer" class="big-answer"></div><details class="citation"><summary>REQ-04 · v1 · 0–485</summary><pre id="demo-passage"></pre></details></div><div class="actions">${action('demo','Các thao tác demo')}${source(canonicalPath+'/artifacts/canonical/cases/RAG-01.json','Case RAG-01')}</div>`),
slide('evaluation','Kết quả 30 cases',`<div class="score-cards"><div class="score-card"><h3>Khớp rag_gold</h3><div class="score-value">${E.gold_alignment.outcomes.percent}<small>% · ${E.gold_alignment.outcomes.correct}/${E.gold_alignment.outcomes.total}</small></div>${dots(E.gold_alignment.outcomes.correct,30)}<div class="threshold"><div class="fill" style="width:${E.gold_alignment.outcomes.percent}%"></div><i class="target" style="left:85%"></i></div><div class="threshold-label"><span>24 fact · 4 abstain · 2 deny</span><span>Mục tiêu ≥85%</span></div></div><div class="score-card"><h3>Citation support</h3><div class="score-value">${E.gold_alignment.citation_support.percent.toLocaleString('vi-VN',{maximumFractionDigits:1})}<small>% · 51/56</small></div><div class="threshold"><div class="fill" style="width:${E.gold_alignment.citation_support.percent}%"></div><i class="target" style="left:90%"></i></div><div class="threshold-label"><span>51/56</span><span>Mục tiêu ≥90%</span></div></div></div><div class="actions">${badge('PASS · rag_gold','blue')}${badge('4/4 abstain')}${badge('2/2 denial · helper')}${badge('0/30 foreign passages')}${action('evaluation','Cách chấm')}${source(canonicalPath+'/gold_alignment_review.md','Đối chiếu 30 cases')}</div>`),
slide('gate','Độ trễ và chi phí',`<div class="tabs" role="group" aria-label="Số liệu vận hành"><button data-metrics="latency" aria-pressed="true">Độ trễ</button><button data-metrics="cost" aria-pressed="false">Chi phí</button></div><div id="metrics-table" aria-live="polite"></div>`),
slide('appendix','Phụ lục',`<div class="tabs" role="group" aria-label="Nội dung phụ lục"><button data-appendix="transaction" aria-pressed="true">Transaction</button><button data-appendix="save" aria-pressed="false">save_document</button></div><div id="appendix-transaction"><div class="transaction">${flow(['Cập nhật document','Xóa chunks không còn dùng','Thêm chunks mới'])}</div><div class="branches"><div class="branch"><strong>Commit</strong><span>Tất cả thành công</span></div><div class="branch fail"><strong>Rollback</strong><span>Có lỗi → giữ dữ liệu trước đó</span></div></div><div class="actions">${action('transaction-appendix','Giải thích')}</div></div><div id="appendix-save" hidden><div class="svg-scroll">${saveDiagram}</div><div class="actions">${action('save-document','Luồng lưu')}<a href="../ingestion/storage.py" target="_blank" rel="noopener">Code save_document</a></div></div>`)
];
const presentationOrder = ['evaluation','rag','pipeline','generation','uncertainty','demo','permissions','rewrite','rerank','comparison','database','create','update','unchanged','delete','gate','appendix'];
const slideHtml = new Map(sectionList.map((section, i) => [section.id, html[i]]));
sectionList.sort((a,b) => presentationOrder.indexOf(a.id)-presentationOrder.indexOf(b.id));
document.querySelector('#slides').innerHTML = sectionList.map(section => slideHtml.get(section.id)).join('');
document.querySelector('#position').textContent = `01 / ${sectionList.length}`;

// Details stay out of the presentation's main reading path.
const details = {
 'transaction-appendix':['Transaction',`<p>Khi cập nhật document, hệ thống có thể phải sửa nội dung, xóa các chunk cũ và thêm chunk mới. Những thay đổi này cần được lưu cùng nhau để dữ liệu khớp với nhau.</p><p>Nếu document đã cập nhật nhưng chunks chưa được cập nhật đầy đủ, tìm kiếm có thể trả nội dung cũ hoặc thiếu dữ liệu.</p><p>Transaction bao quanh các thao tác ghi của một document: tất cả thành công thì commit; có lỗi thì rollback, giữ trạng thái trước đó. Phần chia chunk và chuẩn bị embedding được làm trước khi mở transaction lưu.</p>`],
 'save-document':['Luồng save_document',`<ol><li>Kiểm tra document, project, kế hoạch chunks, vectors và connection trước khi lưu.</li><li>Mở transaction; thêm hoặc cập nhật document theo version dự kiến.</li><li>Khóa và kiểm tra chunks hiện tại khớp kế hoạch đã chuẩn bị.</li><li>Lưu vectors mới và kiểm tra đủ vectors cho các chunks.</li><li>Xóa bản ghi chunk không còn dùng, sửa vị trí các chunk giữ lại và thêm chunk mới. Chunk không đổi không bị ghi lại.</li><li>Thành công thì commit, trả version mới. Bất kỳ lỗi trong transaction đều rollback toàn bộ thay đổi của lượt lưu này.</li></ol><p>Hàm chỉ lưu database, không gọi model tạo embedding. Mỗi document được lưu riêng.</p>`],
 pipeline:['Luồng RAG',`<p>Retrieval: kiểm tra user/project, rewrite tùy chọn, embed và truy xuất trong SQL, rerank tùy chọn. Augmentation: gắn source labels vào prompt có giới hạn context. Generation: model sinh claims, Python kiểm tra cấu trúc và resolve citations.</p><p>Baseline là exact cosine, không dùng HNSW/cutoff Week 3.</p><div class="sources"><a href="../api.py">API</a><a href="../rag/search.py">Search</a></div>`],
 permissions:['Luồng token',`<p>Đăng ký hoặc đăng nhập: server trả token gốc cho trình duyệt, lưu trong localStorage; DB chỉ lưu hash token.</p><p>Mỗi request gửi token lên. Server hash lại để tra DB, kiểm tra còn hạn/chưa thu hồi, xác định user và kiểm tra quyền project. SQL tìm trong project được phép trước top-k.</p><p>Token không hợp lệ: 401. Không có quyền project: 403.</p>`],
 schema:['Schema Week 4',`<pre>${esc(E.schema)}</pre>`],
 keys:['Keys và indexes','<p>doc_id duy nhất toàn bảng. Chunk UUID định danh bản ghi chunk, position là thứ tự hiện tại. text_hash định danh exact text của cache một model (text-embedding-3-small, 1536 chiều).</p><p>UNIQUE(doc_id, position) tạo index phục vụ lookup theo document và hoãn kiểm tra tới commit. B-tree hỗ trợ project và cache lookup; schema này chưa có vector index. Version là update counter, chưa lưu lịch sử.</p>'],
 create:['Thêm tài liệu','<p>Ví dụ A/B/C/D/E dùng max_tokens=3. Mặc định ứng dụng là 500 tokens, paragraph-first không overlap; văn bản minh họa này sẽ gom vào một chunk.</p><p>Tra DB cache, rồi cache file nếu cấu hình; chỉ tạo vectors còn thiếu. Năm texts có thể gửi cùng batch. Provider calls nằm trước transaction lưu. Tạo outline/HTML không bật provider.</p>'],
 update:['Đối chiếu các chunk','<p>A giữ c01; C giữ c03 và chuyển vị trí; E giữ c05. Xóa c02 (B), c04 (D). Tạo c06 (B2), c07 (A cuối). Chỉ B2 cần vector mới khi chưa có cache.</p><p>Đọc snapshot và chia lại toàn bộ body. Match hash cùng exact text; bản ghi chunk trùng ghép theo thứ tự. Giữ nguyên text/vị trí/offset thì không ghi lại chunk.</p><a href="../../personal-docs/WEEK4_DATABASE_CRUD_WALKTHROUGH_VI.md">Walkthrough CRUD</a>'],
 unchanged:['Ingest lại','<p>Không đổi body, metadata, cấu hình: skip theo snapshot đọc được. Chỉ đổi metadata vẫn đi qua chunking/tra cache trong pipeline, nhưng không ghi chunks khi text và vị trí giữ nguyên.</p><p>Sửa nhỏ có thể làm đổi nhiều ranh giới và offsets. Giảm ghi DB khác giảm CPU/đọc DB hoặc giảm provider calls.</p>'],
 delete:['Xóa nội dung',`<p>Xóa đoạn B trong nội dung tài liệu, chia lại tài liệu rồi cập nhật các chunk. Dùng lại vector có sẵn; chỉ tạo vector khi cần. Không thay đổi tài liệu khác.</p><p>Xóa cả document mới có quy tắc DB; chưa có API/CLI xóa.</p>`],
 prompt:['Prompt — Augmentation',`<h3>System</h3><pre>${esc(E.canonical['RAG-01'].evidence.prompt.system_text)}</pre><h3>Câu hỏi và evidence</h3><pre>${esc(JSON.stringify(JSON.parse(E.canonical['RAG-01'].evidence.prompt.user_text),null,2))}</pre>`],
 citation:['Claim và nguồn',`<p>Model reply dùng source_id labels; API resolve về document/version, chunk UUID, text_hash, offsets và passage. Label đúng không chứng minh claim được nguồn hỗ trợ.</p><pre>${esc(JSON.stringify(E.canonical['RAG-01'].evidence.generation.answer,null,2))}</pre>${source(canonicalPath+'/artifacts/canonical/cases/RAG-01.json','Case đầy đủ')}`],
 abstain:['Abstention thật đã lưu',`<p>RAG-25: câu hỏi invoice number, kết quả unanswerable và không claims. Có passages liên quan project nhưng không có dữ kiện được hỏi.</p>${source(canonicalPath+'/artifacts/canonical/cases/RAG-25.json','RAG-25')}`],
 conflict:['Phạm vi conflict','<p>Conflict đã có trong prompt/response contract/UI và mock checks. Canonical không có case conflict; supplemental packet hiện là mock. Chưa coi như live conflict evidence.</p><p>Nêu hai claims và cite hai phía khi không có precedence đáng tin. Version edit cao hơn giữa hai documents không tự quyết định nguồn nào đúng. Backend/provider error không phải abstention thành công.</p>'],
 'rewrite-prompt':['Prompt rewrite',`<pre>${esc(E.rewrite.system_prompt)}</pre><a href="../rag/rewrite.py">Implementation</a>`],
 'rewrite-example':['Ví dụ rewrite thật',`<h3>Câu hỏi gốc</h3><p>${esc(E.rewrite.question)}</p><h3>Search query</h3><p>${esc(E.rewrite.search_query)}</p>${source(longPath+'online-rewrite/artifacts/cases/LONG-NAT-36.json','Saved case')}`],
 rewrite:['Query rewriting',`<p>Công cụ: OpenAI Python SDK gọi Responses API, model GPT-6 Luna trong run đã lưu. Structured JSON và Pydantic kiểm tra field query, không rỗng, tối đa 128 tokens.</p><p>Một lần gọi model viết câu hỏi thành truy vấn tiếng Anh ngắn, làm rõ cách diễn đạt nhưng giữ intent, sub-questions, tên, định danh, ngày/số và điều kiện. Không trả lời câu hỏi hoặc thêm fact. Embed truy vấn mới bằng text-embedding-3-small rồi search trong project đã xác thực. Câu hỏi gốc vẫn đi vào reranker và answer model. Đây là một query thay thế, không phải sinh nhiều queries.</p>${bars([['Candidates trước',39],['Candidates sau',40],['Final five trước',35],['Final five sau',33]])}<p>Run 40 câu: hai timeout rewrite ban đầu, rồi retry có mục tiêu. Cuối cùng 40 HTTP 200, 38 answers và 2 abstentions. Runtime không tự retry; rewrite lỗi là failure. Kết quả đo retrieval, chưa chấm semantic answer/citation.</p>${source(longPath+'online-rewrite/README.md')}`],
 rerank:['MiniLM reranking',`<p>Tìm kiếm ban đầu lấy 10 đoạn có vẻ liên quan. MiniLM đọc câu hỏi cùng từng đoạn, rồi đánh giá đoạn nào giúp trả lời câu hỏi tốt hơn. Hệ thống đưa các đoạn phù hợp lên trước và chọn 5 đoạn cho model trả lời.</p><p>MiniLM là model nhỏ chạy ngay trên máy bằng ONNX Runtime. Bước này chỉ chọn và đổi thứ tự, không viết lại nội dung hay tìm thêm tài liệu. Nếu thông tin cần thiết không nằm trong 10 đoạn ban đầu, nó không bổ sung được.</p><p>Trong thử nghiệm 40 câu, số câu lấy đủ thông tin tăng từ 32 lên 35. Một số câu vẫn mất đoạn cần thiết. Khi chấm điểm, model chỉ đọc tối đa 512 tokens cho cả câu hỏi và đoạn văn; đoạn được chọn đưa vào prompt vẫn giữ toàn bộ nội dung.</p>${source(longPath+'natural-rerank/README.md')}`],
 comparison:['Phạm vi so sánh',`<p>Cùng 40 câu tự nhiên và 103 spans. Dense + rerank là replay offline; rewrite + dense + rerank là run online.</p><p>10 candidates đủ evidence: 39/40 → 40/40. Final five đủ evidence: 35/40 → 33/40; spans 97/103 → 96/103. Rewrite cải thiện candidate coverage nhưng hai case mất coverage hoàn chỉnh sau rerank. Chưa có case thiếu evidence được cứu thành đầy đủ.</p><p>Candidate coverage không đồng nghĩa context cuối tốt hơn hoặc answer đúng hơn.</p><div class="sources">${source(longPath+'natural-rerank/README.md','Dense rerank')}${source(longPath+'online-rewrite/README.md','Rewrite online')}</div>`],
 demo:['Các thao tác demo','<p>Mở ứng dụng cổng 8004 riêng nếu API/tunnel/account đã sẵn sàng. Trang presentation không gửi request model. Citation đang hiển thị lấy từ RAG-01 đã lưu.</p><p>Chuẩn bị câu thiếu bằng chứng, HTTP denial che token và update ở project/document cô lập. Không sửa canonical corpus. Giao diện chat hiện gửi mỗi câu độc lập, không có hội thoại nhiều lượt.</p>'],
 evaluation:['Đối chiếu rag_gold',`<p>30/30 khớp expected_fact/expected_behavior: 24 answerable, 4 abstentions và 2 denials. Sáu ownership cases được chấm theo tên mà fixture gán trong gold; hai câu staging risk dùng paraphrases đã review. Citation support giữ điểm conservative 51/56 từ review trước.</p><p>PASS áp dụng cho benchmark canonical và ngưỡng correctness/citation, toàn bộ known unanswerables và project scope trong saved canonical evidence. Hai denial lặp cùng helper scenario; bộ này không có conflict. Full HTTP/security suite và chấp thuận Gate 2/AI Lead cần evidence riêng.</p><p>Review nghiêm ngặt trước ghi 24/30 (80%) do không suy vai trò documentation owner từ document Owner. Đây là rubric khác; original evidence và review fields được giữ nguyên.</p><div class="sources">${source(canonicalPath+'/gold_alignment_review.md','Review theo gold')}${source(canonicalPath+'/review.md','Review nghiêm ngặt')}</div>`],
};
const dialog=document.querySelector('#detail');
function showDetail(id){const [title,body]=details[id];document.querySelector('#detail-title').textContent=title;document.querySelector('#detail-body').innerHTML=body;dialog.showModal();}
document.addEventListener('click',e=>{const b=e.target.closest('[data-detail]');if(b)showDetail(b.dataset.detail);});
document.querySelector('#close-detail').addEventListener('click',()=>dialog.close());
dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close();}});
function pressed(selector,value){document.querySelectorAll(selector).forEach(b=>b.setAttribute('aria-pressed',String(Object.values(b.dataset).includes(String(value)))));}
function createStep(i){pressed('[data-create]',i);document.querySelector('#create-visual').innerHTML=[node('DOC-1','A → B → C → D → E',true),records(original),records(original.map(x=>({text:x.vector,id:'vector',cls:'blue'}))),`<div class="transaction">${flow(['Document','5 bản ghi chunk','5 vectors'])}</div>`][i];document.querySelector('#create-counts').innerHTML=counts([[1,'document'],[i?5:0,'bản ghi chunk'],[i>=2?5:0,'vectors']]);}
document.querySelectorAll('[data-create]').forEach(b=>b.addEventListener('click',()=>createStep(Number(b.dataset.create))));createStep(0);
let updateStep=0;
function update(){const rows=[original,updated.map(x=>({...x,vector:''})),updated,updated];document.querySelector('#update-records').innerHTML=records(rows[updateStep]);document.querySelector('#update-version').textContent=updateStep===3?'version 2':'version 1';document.querySelector('#update-stage').textContent=['1 / 4 · Dữ liệu cũ','2 / 4 · So sánh nội dung','3 / 4 · Dùng lại vector','4 / 4 · Lưu thay đổi'][updateStep];document.querySelector('#update-counts').innerHTML=counts(updateStep?[[2,'bản ghi chunk thêm'],[2,'bản ghi chunk xóa'],[1,'vector mới']]:[[5,'bản ghi chunk'],[5,'vectors'],[1,'document']]);document.querySelector('#update-prev').disabled=updateStep===0;document.querySelector('#update-next').disabled=updateStep===3;}
document.querySelector('#update-next').addEventListener('click',()=>{updateStep=Math.min(3,updateStep+1);update();});document.querySelector('#update-prev').addEventListener('click',()=>{updateStep=Math.max(0,updateStep-1);update();});update();
function ingest(i){
  pressed('[data-ingest]',i);
  const target=document.querySelector('#ingest-visual');
  if(i===2){
    target.innerHTML=flow(['Nội dung mới','Chia lại tài liệu','So sánh các chunk','Lưu thay đổi'])+`<div class="table-scroll change-table"><table><thead><tr><th>Sau khi chia lại</th><th>Hệ thống lưu</th></tr></thead><tbody><tr><td>Chunk giữ nguyên nội dung</td><td>Giữ ID và vector; đổi vị trí nếu cần</td></tr><tr><td>Chunk mới hoặc đổi nội dung</td><td>Thêm bản ghi chunk; tìm vector có sẵn trước</td></tr><tr><td>Chunk cũ không còn dùng</td><td>Xóa bản ghi chunk; giữ vector trong cache</td></tr></tbody></table></div>`;
  }else{
    target.innerHTML=(i===0?flow(['Nội dung và thông tin không đổi','Bỏ qua']):flow(['Đổi tên / nguồn','Cập nhật tài liệu']))+counts([[i===0?0:1,'tài liệu cập nhật'],[0,'bản ghi chunk thay đổi'],[0,'vector mới']]);
  }
}
document.querySelectorAll('[data-ingest]').forEach(b=>b.addEventListener('click',()=>ingest(Number(b.dataset.ingest))));ingest(0);
function deletion(i){
  pressed('[data-delete]',i);
  const target=document.querySelector('#delete-visual');
  if(i===0){
    target.innerHTML=`<div class="db-join">${node('Tài liệu','Nội dung đầy đủ')}${arrow}${node('Chunk','Vị trí trong tài liệu')}${arrow}${node('Vector','Nội dung của chunk')}</div>`;
  }else if(i===1){
    target.innerHTML=`<div class="record-label">Trước</div>${records([{text:'A'},{text:'B'},{text:'C'}])}<div class="record-label after-label">Xóa B</div>${records([{text:'A'},{text:'C'}])}<div class="lower-flow" style="margin-top:32px">${flow(['Sửa nội dung','Chia lại tài liệu','Cập nhật chunk và vector'])}</div>`;
  }else{
    target.innerHTML=`<div class="db-join">${node('Tài liệu','Xóa')}${arrow}${node('Chunks','Xóa theo tài liệu')}${node('Vectors','Giữ cache',true)}</div><div class="actions">${badge('Quy tắc DB · chưa có API/CLI xóa','dashed')}</div>`;
  }
}
document.querySelectorAll('[data-delete]').forEach(b=>b.addEventListener('click',()=>deletion(Number(b.dataset.delete))));deletion(0);
function ranks(values,selected=values.length){return `<div class="rank-strip">${values.map((v,i)=>`<div class="rank${v.startsWith('E')?' required':''}${i>=selected?' outside':''}"><small>${i+1}</small>${esc(v)}</div>`).join('')}</div>`;}
let reranked=false;
document.querySelector('#rerank-toggle').addEventListener('click',e=>{reranked=!reranked;e.currentTarget.setAttribute('aria-pressed',String(reranked));e.currentTarget.textContent=reranked?'Đặt lại':'Rerank';drawRerank();});
function drawRerank(){document.querySelector('#rerank-visual').innerHTML=ranks(reranked?['E1','E2','—','—','—','—','—','—','—','—']:['E1','—','—','—','—','E2','—','—','—','—'],5);}drawRerank();
function compare(i){pressed('[data-compare]',i);document.querySelector('#comparison-bars').innerHTML=bars([['Dense + rerank',i?35:39],['Rewrite + rerank',i?33:40]]);}
document.querySelectorAll('[data-compare]').forEach(b=>b.addEventListener('click',()=>compare(Number(b.dataset.compare))));compare(0);
const pilot=E.canonical['RAG-01'].evidence;
document.querySelector('#demo-question').textContent=pilot.retrieval.question;
document.querySelector('#demo-answer').textContent='2026-11-20';
document.querySelector('#demo-passage').textContent=pilot.retrieval.hits.find(h=>h.doc_id==='REQ-04').text;
let active=0;
function go(index){document.getElementById(sectionList[Math.max(0,Math.min(sectionList.length-1,index))].id).scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});}
document.querySelector('#previous').addEventListener('click',()=>go(active-1));document.querySelector('#next').addEventListener('click',()=>go(active+1));
document.querySelector('#contents').addEventListener('click',()=>{details.contents=['Mục lục',`<ol class="toc">${sectionList.map((s,i)=>`<li><a href="#${s.id}" data-jump>${String(i+1).padStart(2,'0')} · ${s.title}</a></li>`).join('')}</ol>`];showDetail('contents');});
dialog.addEventListener('click',e=>{if(e.target.closest('[data-jump]'))dialog.close();});
const observer=new IntersectionObserver(entries=>{const best=entries.filter(x=>x.isIntersecting).sort((a,b)=>b.intersectionRatio-a.intersectionRatio)[0];if(best){active=sectionList.findIndex(s=>s.id===best.target.id);document.querySelector('#position').textContent=`${String(active+1).padStart(2,'0')} / ${sectionList.length}`;document.querySelector('#previous').disabled=active===0;document.querySelector('#next').disabled=active===sectionList.length-1;}},{threshold:[.25,.5,.75]});
document.querySelectorAll('.slide').forEach(s=>observer.observe(s));
document.addEventListener('keydown',e=>{if(dialog.open||['BUTTON','A','INPUT','TEXTAREA','SUMMARY'].includes(document.activeElement.tagName))return;if(e.key==='ArrowRight'||e.key==='PageDown'){e.preventDefault();go(active+1);}if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();go(active-1);}});

function metricsTable(kind){
  pressed('[data-metrics]',kind);
  const table=document.querySelector('#metrics-table');
  const number=n=>Number(n).toLocaleString('vi-VN');
  const seconds=n=>(n/1000).toLocaleString('vi-VN',{minimumFractionDigits:2,maximumFractionDigits:2});
  const tableOf=(heads,rows)=>`<div class="table-scroll"><table class="metrics"><thead><tr>${heads.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map((v,i)=>i===0?`<th scope="row">${v}</th>`:`<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  if(kind==='latency'){
    const labels={rewrite:'Viết lại truy vấn',embed:'Embedding',search_sql:'SQL search',rerank:'Reranking',answer:'Sinh câu trả lời',end_to_end:'End-to-end /ask'};
    const rows=Object.entries(E.online_timing).map(([stage,time])=>[labels[stage]||stage,'Online · 40 câu',seconds(time.p50_ms),seconds(time.p95_ms)]);
    rows.push(['Dense → rerank','Offline · 40 × 10 pairs',seconds(E.dense_rerank.timing_ms.p50),seconds(E.dense_rerank.timing_ms.p95)]);
    table.innerHTML=tableOf(['Bước đo','Phạm vi','p50 (s)','p95 (s)'],rows);
  }else{
    const rows=[];
    for(const [run,data] of Object.entries(E.costs)){
      const label=run==='canonical'?'Canonical · 30 cases':'Online rewrite · 40 câu';
      for(const row of data)rows.push([`${label}<br><code>${row.operation}</code>`,`${row.succeeded}/${row.attempts}`,number(row.input_tokens),number(row.output_tokens),row.known_cost,row.unknown?`${row.unknown} timeout chưa rõ phí`:'Đã ước tính']);
      const total=key=>data.reduce((sum,row)=>sum+row[key],0);
      rows.push([`<strong>Tổng ${run==='canonical'?'canonical':'online'}</strong>`,`${total('succeeded')}/${total('attempts')}`,number(total('input_tokens')),number(total('output_tokens')),data.reduce((sum,row)=>sum+Number(row.known_cost),0).toFixed(9),run==='online'?'Known subtotal':'Ước tính tổng']);
    }
    table.innerHTML=tableOf(['Run / bước','Calls thành công / thử','Input tokens đã biết','Output tokens đã biết','USD đã biết','Trạng thái'],rows)+`<div class="actions">${source(canonicalPath+'/artifacts/canonical/requests.jsonl','Canonical receipts')}${source(longPath+'online-rewrite/artifacts/recovery/requests.jsonl','Online receipts')}</div>`;
  }
}
document.querySelectorAll('[data-metrics]').forEach(b=>b.addEventListener('click',()=>metricsTable(b.dataset.metrics)));
metricsTable('latency');

document.querySelectorAll('[data-appendix]').forEach(button=>button.addEventListener('click',()=>{
  const selected=button.dataset.appendix;
  pressed('[data-appendix]',selected);
  document.querySelector('#appendix-transaction').hidden=selected!=='transaction';
  document.querySelector('#appendix-save').hidden=selected!=='save';
}));
