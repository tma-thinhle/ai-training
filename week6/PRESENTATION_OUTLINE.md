# Tuần 6 — Outline HTML và lời thoại demo

**Thời lượng dự kiến là 7 phút 30 giây.** Dùng ALPHA Sprint 12 xuyên suốt. HTML dùng nhãn tiếng Anh như tuần 5. Lời thoại tiếng Việt dùng cách xưng “em”.

Theo bố cục tuần 5, bài mở bằng kết quả có link bằng chứng, giải thích một luồng qua sơ đồ bấm từng bước, rồi chuyển sang app để demo. Tuần 6 dùng hai điểm quan sát chính là trích dẫn trong report và quyền gửi gắn với revision. [HTML tuần 5](../week5/presentation/index.html) · [JavaScript tuần 5](../week5/presentation/presentation.js) · [Tiêu chí tuần 6, slide 32–33](../slide-deck/course_slides.md#slide-32)

## 1. Results · 0:00–0:55

**Trên HTML (`#results`).** Mở bằng hai số **9/10 trong lượt chạy đầu** và **10/10 theo kết quả mới nhất từng ca**. Ghi ngay dưới số thứ hai rằng chỉ ca 09 được chạy lại sau khi sửa prompt. Nút **How scoring works** mở bảng 10 ca với tên, kết quả và link artifact. Đánh dấu ca 06–07 cho quyền và vòng đời duyệt, ca 08–10 cho ba lỗi chèn vào bộ đánh giá.

**Lời thoại.** “Tuần này em dùng Jira và tài liệu dự án đã duyệt để tạo báo cáo có nguồn cho PM. Lượt đánh giá đầu đạt 9 trên 10, vừa đủ ngưỡng 90%. Sau khi sửa lỗi ở ca timeout tài liệu, em chạy lại riêng ca đó và ca này đã pass. Kết quả mới nhất của từng ca là 10 trên 10.”

[Lượt chạy đầu](reports/submission-for-week6/starter-artifacts/summary.json) · [Kết quả theo từng ca](reports/submission-for-week6/current-summary.json) · [Ca 09 chạy lại](reports/submission-for-week6/document-timeout-prompt-fix/case-09.json)

## 2. Report generation · 0:55–2:10

**Trên HTML (`#workflow`).** Sơ đồ có năm làn **Browser · API / PostgreSQL · Worker · Jira / pgvector · Model**. Dùng nút **Previous / Next** để lộ từng bước của cùng một yêu cầu.

| Bước | Thứ hiện trên sơ đồ |
| --- | --- |
| 1. Enqueue | API kiểm tra quyền dự án, chốt ngày báo cáo và trả `202` cùng `job_id`. Queue theo dõi job khi worker xử lý. |
| 2. Read Jira | Worker đọc sprint và các issue liên quan. Python tính số liệu và tập hợp blockers. |
| 3. Retrieve documents | Retrieval tìm trích đoạn trong tài liệu đã duyệt, đúng dự án và có hiệu lực tại ngày báo cáo. |
| 4. Draft and verify | Model viết rủi ro và hành động đề xuất từ evidence. Python kiểm tra trích dẫn và giữ số liệu đã tính. |
| 5. Save draft | Lưu report revision 1, evidence và liên kết đến trace. Job chuyển Ready để người dùng mở report. |

**Lời thoại.** “Bấm Generate đưa yêu cầu vào hàng đợi. Trong cùng một lần chạy, worker đọc Jira để lấy dữ kiện, tra tài liệu đã duyệt để lấy bối cảnh, rồi soạn báo cáo và kiểm tra nguồn trước khi lưu. Em có thể mở lại đúng trích đoạn mà PM sẽ thấy khi đọc bản nháp.”

[Case 01 có report và trace](reports/submission-for-week6/starter-artifacts/case-01.json) · [Workflow hiện tại](reporting/workflow.py) · [Thiết kế Queue](IMPLEMENTATION_ANCHOR.md#2-generate-report-qua-hàng-đợi)

## 3. PM approval · 2:10–4:05

**Trên HTML (`#approval`).** Hiện luồng `Draft → Awaiting review → Approved → Sent` và nhánh `Changes requested → Draft mới`. Cạnh bước Sent hiện điều kiện **PM approval for this revision**. Nút **Open report demo** mở app trong tab riêng.

**Thao tác.** Chọn **ALPHA member**, bật **Authorize**, tạo Sprint 12 và mở report khi job Ready. Mở một citation Jira và một citation tài liệu. Submit, đổi sang **ALPHA PM**, mở cùng report rồi bấm **Approve → Simulate send**. Chỉ vào reviewer, revision và receipt trong lịch sử. Nếu phải chờ job, tiếp tục từ một draft ALPHA đã chuẩn bị và giới thiệu đó là draft tạo trước.

**Lời thoại.** “Đây là hai nguồn PM dùng để kiểm tra bản nháp. Tài khoản member gửi bản này vào review. Khi đổi sang PM, em duyệt đúng revision đang mở. Server kiểm tra quyền và trạng thái của revision trước khi cho Simulate send, rồi lưu receipt cục bộ.”

[Mở app demo](http://127.0.0.1:8007/) · [Bằng chứng kiểm tra quyền](reports/submission-for-week6/starter-artifacts/case-06.json) · [Bằng chứng duyệt theo revision](reports/submission-for-week6/starter-artifacts/case-07.json)

## 4. Concurrent edits · 4:05–5:15

**Trên HTML (`#revisions`).** Dùng ba khung **Incoming version · Merged version · Your version**. Một ví dụ đủ để nhìn thấy hai thay đổi đi vào revision mới.

**Thao tác.** Chuẩn bị sẵn một draft khác đang mở ở hai tab. Member lưu đổi Title từ r1 lên r2. PM đang giữ r1 sửa Proposed actions và bấm Save. Ở màn so sánh, chọn Title từ Incoming và Actions từ Your, rồi lưu r3. Mở lịch sử để kiểm tra hai người sửa.

**Lời thoại.** “Hai người cùng mở revision 1. Member lưu tiêu đề trước, nên PM nhận conflict khi lưu từ bản cũ. Phần Actions của PM vẫn còn. Em chọn tiêu đề mới và Actions vừa sửa, rồi lưu thành revision 3. Lịch sử ghi riêng từng lần lưu.”

[Luồng conflict và thứ tự demo](IMPLEMENTATION_ANCHOR.md#1-chỉnh-sửa-draft-đồng-thời) · [Test hai người sửa](tests/test_workflow.py)

## 5. Recovery and traces · 5:15–7:30

**Trên HTML (`#recovery`).** Lấy cách tuần 5 trình bày **tình huống → cách xử lý → kết quả**. Dùng bảng ngắn dưới đây và link **Open Queue**. Mỗi hàng có chỗ gắn trace đã xác minh. Đoạn mở Job activity dùng bản tóm tắt theo thứ tự thời gian, với nhãn bước, attempt, outcome và mã tham chiếu khi có.

| Nguồn | Tình huống | Điều cần chỉ ra |
| --- | --- | --- |
| Demo trong app | Jira recovers after retry | Lần đọc đầu timeout, lần sau thành công, job tạo draft đầy đủ. |
| Demo trong app | Document search partially fails | Batch 1 có passage, batch 2 timeout. Partial draft giữ passage đã đọc và khóa Submit. |
| Demo trong app, dự phòng | Jira stays unavailable | Các lần đọc Jira kết thúc thất bại. Report giữ evidence tài liệu và đánh dấu dữ kiện Jira chưa xác minh. |
| Artifact đánh giá · case 10 | Invalid model citation | Validator ghi nhận lần chạy thất bại. Artifact chứng minh lần chạy kết thúc trước khi tạo report hay receipt. |

**Thao tác.** Trong **New report → Demo cases**, chạy Jira retry, mở **Queue → Activity** và chỉ cặp `Retry → OK`. Sau đó chạy partial retrieval, mở report và chỉ cảnh báo cùng trạng thái Submit. Kết bằng link case 10. Bảng 10 ca ở phần Results có cả hai ca timeout trong bộ đánh giá, với link ca 09 trỏ tới lượt chạy lại.

**Lời thoại.** “Timeline này cho thấy lần đọc Jira đầu tiên thất bại và lần tiếp theo thành công. Ở lần chạy thứ hai, hệ thống giữ đoạn tài liệu đã đọc được và đánh dấu draft thiếu dữ liệu. PM cần một bản đầy đủ để review, nên Submit bị khóa. Đây là trace đã lưu của ca model đưa citation sai. Bộ kiểm tra đã dừng lần tạo report ở bước xác minh nguồn.”

**Chỗ cần chốt cùng agent đang làm backend.** Xác nhận tên sự kiện, thứ tự và trạng thái cuối trên bản sẽ demo. Chụp lại Activity cho hai ca live và gắn artifact phù hợp. Phần HTML có thể dựng ngay với nhãn bước và link của bộ đánh giá đã lưu.

[Lệnh chạy và ba nút demo](START_COMMANDS.md#demo-failures-and-inspect-activity) · [Mở Queue](http://127.0.0.1:8007/#queue) · [Case 08](reports/submission-for-week6/starter-artifacts/case-08.json) · [Case 09](reports/submission-for-week6/document-timeout-prompt-fix/case-09.json) · [Case 10](reports/submission-for-week6/starter-artifacts/case-10.json)

## Cấu trúc khi dựng HTML

- `week6/presentation/index.html` chứa thanh điều hướng theo năm section, số liệu, chú thích, liên kết tới app và bằng chứng. Nội dung chính đọc được từ HTML.
- `week6/presentation/presentation.js` điều khiển bước hiện tại trong sơ đồ, cập nhật vị trí `n/5` và mở hộp chi tiết cho bảng chấm điểm. Dùng nút chuẩn, giữ focus khi đóng hộp thoại và thông báo số bước cho trình đọc màn hình.
- `week6/presentation/presentation.css` dùng lại bố cục và kiểu điều hướng của bài tuần 5. Ở màn hẹp, cho vùng sơ đồ cuộn ngang và để nút điều khiển ở ngoài vùng cuộn.
- Trước buổi demo, chạy theo `START_COMMANDS.md`, chuẩn bị một draft đầy đủ cho luồng duyệt và một draft khác cho hai tab. Kiểm tra từng link artifact và diễn tập từ đầu đến cuối với đúng build sẽ trình bày.
