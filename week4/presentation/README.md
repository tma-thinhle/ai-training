# Week 4 — RAG

Kết quả 30 cases đặt đầu tiên, tiếp theo là luồng RAG và các phần liên quan. HTML trình bày theo [outline](../docs/presentation_outline.md). Gồm 16 phần chính và một phụ lục cuối trang, ưu tiên hình và tương tác; chi tiết kỹ thuật mở trong dialog. [Script demo tiếng Việt](../docs/demo_script_vi.md) đi đúng thứ tự HTML, gồm lời nói và thao tác. Không có frontend build step.

Từ thư mục gốc:

```powershell
.venv\Scripts\python.exe week4/presentation/serve.py
```

Mở [HTML demo](http://127.0.0.1:8034/week4/presentation/). Server chỉ phục vụ presentation, reports và các nguồn tham chiếu được cho phép; không phục vụ credentials hoặc runs. Dừng bằng Ctrl+C. Có thể mở trực tiếp `index.html` để xem offline; các liên kết ứng dụng cần API riêng ở cổng 8004.

- Mục lục và nút ↑/↓ ở góc dưới; PageUp/PageDown hoặc ←/→ chuyển phần khi không focus control.
- CRUD, ingest, delete, reranking và so sánh kết quả có tương tác.
- Bảng CRUD/rank có nhãn minh họa. Case hỏi đáp hiển thị kết quả thật đã lưu, không gọi API/model.
- Nút mở ứng dụng dẫn tới `/login` của Week 4, không khởi động dịch vụ.
- Các source links mở raw artifacts; review rubric vẫn ở report gốc.

Tạo lại evidence trình bày sau khi chủ động chọn snapshot nguồn mới:

```powershell
.venv\Scripts\python.exe week4/presentation/verify_gold.py
.venv\Scripts\python.exe week4/presentation/prepare_evidence.py
```

Chỉ đọc artifacts/schema và ghi `evidence.js`; không gọi DB/provider. File generated chứa các saved cases, query rewrite thật, summaries và hashes nguồn. Số liệu so sánh trên trang dựa vào các reports được liên kết; thay snapshot cần review lại cả phần trình bày. HTML không sửa corpus hoặc training gold.

Kết quả đầu trang dùng [gold-alignment review](../reports/submission-for-week4/gold_alignment_review.md): 30/30 expected facts/behaviors, gồm diễn giải Owner theo fixture và hai paraphrases đã review. Giữ citation support conservative 51/56. PASS của canonical benchmark tách với full security suite và formal Gate 2 acceptance; strict review 80% vẫn được liên kết trong chi tiết.

Query rewriting minh họa OpenAI Responses API → GPT-6 Luna → query JSON → embedding/search; có prompt và ví dụ thật mở xem. Reranking minh họa 10 đoạn cùng câu hỏi → MiniLM chạy trên máy → chọn 5 đoạn. BM25/hybrid không nằm trong bài trình bày; code và reports thử nghiệm giữ nguyên.


Phụ lục có hai tab Transaction và save_document: giải thích commit/rollback và sơ đồ lưu document theo code hiện tại. Có trong mục lục, nằm sau Độ trễ và chi phí.
