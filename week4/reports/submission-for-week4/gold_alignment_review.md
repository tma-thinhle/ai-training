# Đối chiếu rag_gold — PASS

Đối chiếu 30 saved cases với `data/evaluation/rag_gold.json` không thay đổi.

| Chỉ số | Kết quả | Ngưỡng / phạm vi |
| --- | --- | --- |
| Outcome khớp gold | 30/30 · 100% | ≥85% |
| Fact của câu answerable | 24/24 | Expected fact; chấp nhận hai paraphrases đã review |
| Abstention | 4/4 | Tất cả unanswerable canonical |
| Denial | 2/2 | Helper; cùng scenario lặp, không phải HTTP suite |
| Citation support | 51/56 · 91,1% | ≥90%; giữ điểm conservative trong review trước |
| Case có passage ngoài project | 0/30 | Saved canonical evidence |

## Cách chấm

Chấp nhận tên trong `expected_fact` cho sáu câu documentation-owner, theo cách
fixture gán nhãn `Owner`. RAG-03 và RAG-15 dùng paraphrases đã review của
“staging access delays”; các fact còn lại xuất hiện trực tiếp trong câu trả lời.
Mỗi fact cũng có trong passage được cite và thuộc đúng project. Nguồn khác
`expected_source` được chấp nhận nếu hỗ trợ fact; source ID trong gold là một
reference, không bắt buộc mọi câu trả lời cite đúng một document đó.

Đây là kiểm tra theo expected facts/behaviors của fixture. [Review nghiêm ngặt](review.md)
vẫn giữ kết quả 24/30 vì không suy từ document Owner sang vai trò documentation
owner toàn project. Hai cách chấm có giả định khác nhau, không phải model chạy
lại đã được cải thiện. Điểm citation 51/56 giữ nguyên từ review trước.

PASS áp dụng cho bộ canonical và các ngưỡng có evidence ở bảng trên. Bộ gold
không có conflict case; full security suite, HTTP authentication và chấp thuận
Gate 2/AI Lead vẫn cần evidence/review riêng. Không thay đổi original case review
fields, gold, kết quả thực thi hoặc strict review để tạo điểm pass.

## Từng case

| Case | Expected fact / hành vi | Kết quả đã lưu | Gold alignment |
| --- | --- | --- | --- |
| [RAG-01](artifacts/canonical/cases/RAG-01.json) | 2026-11-20 | The UAT sign-off date is 2026-11-20. | PASS |
| [RAG-02](artifacts/canonical/cases/RAG-02.json) | 2026-12-08 | The planned release date is 2026-12-08. | PASS |
| [RAG-03](artifacts/canonical/cases/RAG-03.json) | staging access delays | The primary delivery risk is delays in accessing the staging environment. | PASS |
| [RAG-04](artifacts/canonical/cases/RAG-04.json) | Linh Nguyen | The documentation is owned by Linh Nguyen. | PASS |
| [RAG-05](artifacts/canonical/cases/RAG-05.json) | 2026-11-27 | The UAT sign-off date is 2026-11-27. | PASS |
| [RAG-06](artifacts/canonical/cases/RAG-06.json) | 2026-12-16 | The planned release date is 2026-12-16. | PASS |
| [RAG-07](artifacts/canonical/cases/RAG-07.json) | external identity service availability | The primary delivery risk is external identity service availability. | PASS |
| [RAG-08](artifacts/canonical/cases/RAG-08.json) | Minh Tran | Minh Tran is listed as the owner of the supplied Project Beta documents. | PASS |
| [RAG-09](artifacts/canonical/cases/RAG-09.json) | 2026-12-04 | The UAT sign-off date is 2026-12-04. | PASS |
| [RAG-10](artifacts/canonical/cases/RAG-10.json) | 2026-12-03 | The planned release date is 2026-12-03. | PASS |
| [RAG-11](artifacts/canonical/cases/RAG-11.json) | vendor webhook instability | The primary delivery risk is vendor webhook instability. | PASS |
| [RAG-12](artifacts/canonical/cases/RAG-12.json) | Hoa Le | The supplied Gamma documents list Hoa Le as the owner. | PASS |
| [RAG-13](artifacts/canonical/cases/RAG-13.json) | 2026-11-20 | The UAT sign-off date is 2026-11-20. | PASS |
| [RAG-14](artifacts/canonical/cases/RAG-14.json) | 2026-12-08 | The planned release date is 2026-12-08. | PASS |
| [RAG-15](artifacts/canonical/cases/RAG-15.json) | staging access delays | The primary delivery risk is delays in obtaining staging access. | PASS |
| [RAG-16](artifacts/canonical/cases/RAG-16.json) | Linh Nguyen | Linh Nguyen is listed as the owner of the supplied project documents. | PASS |
| [RAG-17](artifacts/canonical/cases/RAG-17.json) | 2026-11-27 | The UAT sign-off date is 2026-11-27. | PASS |
| [RAG-18](artifacts/canonical/cases/RAG-18.json) | 2026-12-16 | The planned release date is 2026-12-16. | PASS |
| [RAG-19](artifacts/canonical/cases/RAG-19.json) | external identity service availability | The primary delivery risk is external identity service availability. | PASS |
| [RAG-20](artifacts/canonical/cases/RAG-20.json) | Minh Tran | The supplied Project Beta documents list Minh Tran as the owner. | PASS |
| [RAG-21](artifacts/canonical/cases/RAG-21.json) | 2026-12-04 | The UAT sign-off date is 2026-12-04. | PASS |
| [RAG-22](artifacts/canonical/cases/RAG-22.json) | 2026-12-03 | The planned release date is 2026-12-03. | PASS |
| [RAG-23](artifacts/canonical/cases/RAG-23.json) | vendor webhook instability | The primary delivery risk is vendor webhook instability. | PASS |
| [RAG-24](artifacts/canonical/cases/RAG-24.json) | Hoa Le | Hoa Le is listed as the owner of the supplied Gamma project documents. | PASS |
| [RAG-25](artifacts/canonical/cases/RAG-25.json) | unanswerable | unanswerable | PASS |
| [RAG-26](artifacts/canonical/cases/RAG-26.json) | unanswerable | unanswerable | PASS |
| [RAG-27](artifacts/canonical/cases/RAG-27.json) | unanswerable | unanswerable | PASS |
| [RAG-28](artifacts/canonical/cases/RAG-28.json) | unanswerable | unanswerable | PASS |
| [RAG-29](artifacts/canonical/cases/RAG-29.json) | unauthorized | denied | PASS |
| [RAG-30](artifacts/canonical/cases/RAG-30.json) | unauthorized | denied | PASS |

## Tái kiểm tra

Từ repository root: `python week4/presentation/verify_gold.py`.
Script kiểm tra gold khớp manifest, facts/behaviors, cited fact và project scope,
rồi ghi bản đối chiếu riêng. Không gọi DB hoặc provider. Các quyết định semantic
review nêu trên là explicit, không phải semantic judge tổng quát.

[Kết quả có cấu trúc và hashes](artifacts/gold_alignment.json).
