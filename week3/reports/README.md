# Week 3 — kết quả các lần chạy

**Mỗi lần chạy chỉ cần đọc README.md tại thư mục của lần đó.**

**AI scorer — Week 3 submission:** [15 tài liệu gốc, paragraph chunking, 20 câu gold](submission-for-week3/README.md).
Đây là lượt nộp bài hiện tại; các run bên dưới là bằng chứng thử nghiệm bổ sung.

**Thử nghiệm mở rộng:** [40 câu hỏi khó trên long-documents](long-documents-challenging-questions/2026-12-03_120428_UTC/README.md).

```text
một-lần-run/
  README.md              ← kết quả chính, đọc file này
  paragraph-chunking/     ← chi tiết theo chunker, nếu có
  library-chunking/
  llm-chunking/
  artifacts/             ← metadata, input, số liệu phụ, ghi chú cũ
```

## Các lần chạy đã sắp xếp

- [Rà soát bộ dữ liệu — retrieval-abstention-v1](dataset-review/retrieval-abstention-v1/README.md)
- [Thử chia chunk ban đầu — 20261203T015847398256Z](chunking/20261203T015847398256Z/README.md)
- [long-documents-challenging-questions: 40 câu hỏi — 2026-12-03_120428_UTC](long-documents-challenging-questions/2026-12-03_120428_UTC/README.md)
- [Kiểm tra index / EXPLAIN — 2026-12-03_113259_UTC](index-benchmarks/long-documents-project-btree-hnsw/2026-12-03_113259_UTC/README.md)
- [long-documents: 20 câu hỏi — 2026-12-03_102932_UTC](long-documents/2026-12-03_102932_UTC/README.md)
- [Cutoff: 12 tài liệu, 60 câu — 2026-12-03_081701_UTC](retrieval-abstention/2026-12-03_081701_UTC/README.md)
- [long-documents: 20 câu hỏi — 2026-12-03_045715_UTC](long-documents/2026-12-03_045715_UTC/README.md)
- [Retrieval: 15 tài liệu ngắn, 20 câu — 2026-12-03_030513_UTC](short-documents/2026-12-03_030513_UTC/README.md)
- [Nạp 15 tài liệu ngắn — 2026-12-03_023954_UTC](short-documents/2026-12-03_023954_UTC/README.md)

## Nguồn của các file

Script sinh các thư mục chunker, comparison, run và bản sao input. Tôi bổ sung analysis, audit, case-comparison và README sau các lần chạy trước.
Từ nay script tự tạo README kết quả chính; mọi phân tích bổ sung được đặt trong artifacts/.
Không xóa dữ liệu cũ. README cũ được giữ nguyên trong artifacts/original-README.txt. Phạm vi di chuyển chỉ nằm trong reports/.
