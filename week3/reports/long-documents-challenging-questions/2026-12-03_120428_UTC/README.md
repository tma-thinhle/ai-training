# long-documents-challenging-questions — 2026-12-03_120428_UTC

**Đọc file này để xem kết quả cuối cùng của lần chạy.**

Số câu có đáp án để chấm evidence: 40. Điểm bên dưới đo việc lấy đủ evidence đã gán nhãn trong top-5 chunk.

| Chunker | Đủ evidence @5 | Trạng thái |
| --- | ---: | --- |
| paragraph | 33/40 | Có lỗi |
| library | 35/40 | Hoàn tất |
| llm | 31/40 | Hoàn tất |

paragraph: 1 lỗi xử lý; giữ nguyên trong báo cáo.

Điểm evidence không phải tỷ lệ câu trả lời LLM đúng.

Chi tiết từng chunker nằm trong thư mục `*-chunking/`. Các file dữ liệu, cấu hình,
kiểm tra và ghi chú bổ sung nằm trong [artifacts/](artifacts/).

Library lấy đủ evidence nhiều nhất trong lượt này. Gold có thể bỏ sót đoạn diễn đạt tương đương; chưa chấm tự động độ đúng câu trả lời.
