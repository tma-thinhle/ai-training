# Week 6 — Chỉnh sửa draft đồng thời và generate report qua hàng đợi

Hai câu hỏi cần trả lời bằng demo

1. Hai người mở cùng một draft và lần lượt lưu thì hệ thống bảo toàn thay đổi của họ thế nào?
2. Người dùng thấy gì khi generate report mất nhiều thời gian hoặc có nhiều yêu cầu cùng lúc?

Hai tính năng đã được triển khai. File này giữ quyết định thiết kế và kịch bản demo. Mục “Trước thay đổi” ghi lại hành vi đã được thay thế. Xem [lệnh chạy](START_COMMANDS.md) để khởi động API, Jira mock và worker.

## 1. Chỉnh sửa draft đồng thời

### Trước thay đổi

- [Store](reporting/store.py) hiện chỉ cho creator sửa và submit. Chỉ sửa ở trạng thái `draft` hoặc `rejected`. PM có quyền yêu cầu chỉnh sửa, approve và simulate send. Khi đang review, đã approve hoặc đã send, nội dung bị khóa.
- `PATCH /api/reports/{id}` nhận `expected_revision`, `expected_state`, `sections` và `title` tùy chọn. Store khóa dòng report bằng `FOR UPDATE`, kiểm tra quyền, revision và state trong transaction, rồi ghi một phiên bản mới và một audit event có người sửa. Lưu report bị reject đưa phiên bản mới về `draft`.
- [Editor](web/app.js) cho sửa Title, Risks và Proposed actions, gồm nội dung và citations của từng item. Progress, Done, Blockers, Gaps và evidence giữ nguyên. [Validator](reporting/draft.py) kiểm tra các ràng buộc này trên server.
- Hiện `409` chỉ hiện thông báo và nút **Reload report**. Khi reload thành công, UI xóa edit buffer nên nội dung chưa lưu có thể mất. `409` cũng có thể do report đã chuyển state trong khi người dùng đang sửa.
- [Tests](tests/test_workflow.py) hiện xác nhận người khác creator bị từ chối sửa và có ca edit gặp khóa review. Ca đó submit trước khi hai request chạy. Cần thêm ca hai người có quyền cùng Save trên một draft.

### Quyết định

- Cho nhiều người trong cùng project sửa draft. Mặc định triển khai đề xuất là member và PM của project có quyền edit ở `draft` và `rejected`. Giữ submit cho creator và các quyền review hiện tại cho PM. Áp dụng cùng một quy tắc cho API và danh sách nút trong UI.
- Mỗi lần **Save thành công** tạo đúng một revision mới, lưu actor và giữ nguyên toàn bộ lịch sử. `409`, tải bản mới và chọn thay đổi trong giao diện đều không tạo revision.
- Mỗi sửa đổi giữa bản gốc, bản trên server và bản người dùng đang sửa cần có quyết định rõ ràng của người dùng trước khi lưu. Quy tắc này áp dụng cả khi hai bên sửa cùng mục lẫn khác mục. Không tự chấp nhận thay đổi hoặc tự gửi lại Save.

### Luồng xử lý `409`

1. Khi mở editor, giữ bản gốc và revision. Khi Save nhận conflict, giữ phần đang sửa, lấy bản mới nhất qua `GET /api/reports/{id}`.
2. Nếu bản mới đang bị khóa review hoặc đã publish, hiển thị lý do và giữ phần đang sửa để người dùng có thể xem hoặc sao chép. Không mở thao tác Save khi state không cho phép sửa.
3. Nếu vẫn sửa được, hiển thị **Incoming version | Merged version | Your version**. Incoming là bản mới trên server. Your là phần chưa lưu. Merged là bản xem trước mà người dùng chọn hoặc sửa. Dùng bản gốc để đánh dấu những mục đã thay đổi. Scope đầu tiên là chọn theo Title, Risks và Proposed actions. Giữ nội dung và citations của mỗi item đi cùng nhau.
4. Cho người dùng chọn **Accept incoming**, **Keep mine** hoặc chỉnh trực tiếp cho mỗi mục có thay đổi. Hiện lựa chọn chưa xử lý và chỉ cho Save khi người dùng đã chọn hết. Cancel khỏi màn hình so sánh không ghi dữ liệu.
5. Save bản đã chọn dựa trên revision và state của Incoming mới nhất. Dùng facts từ bản trên server để tạo payload. Nếu lại nhận `409`, lấy bản server mới hơn và giữ bản ứng viên vừa chọn để người dùng so sánh lại.

**Demo chính.** `alpha-member` và `alpha-pm` mở ALPHA Sprint 12 ở revision 1. Member sửa Title và lưu thành revision 2. PM sửa Proposed actions rồi lưu với revision 1. PM nhận `409`, chủ động chọn Title từ Incoming và Actions từ Your, rồi Save thành revision 3. Lịch sử hiển thị riêng hai lần lưu và người thực hiện. Lặp lại với cả hai cùng sửa Actions để demo chọn giữa hai phiên bản.

**Kiểm tra thêm.** Request lỗi không ghi thêm revision. Nếu creator submit trong lúc người khác sửa, Save bị chặn và phần chưa lưu vẫn còn trong editor. User ngoài project vẫn bị từ chối. Report đã duyệt và receipt giữ nguyên revision đã được duyệt.

## 2. Generate report qua hàng đợi

### Trước thay đổi

- [API](api.py) gọi `generate_report()` trực tiếp trong `POST /api/reports`. UI chờ response và hiện **Working…**. Code hiện tại chưa có job table, polling hay worker riêng.
- [Workflow](reporting/workflow.py) kiểm tra quyền, đọc Jira, lấy tài liệu qua [retrieval agent](documents/agent.py), tạo narrative, kiểm tra rồi lưu report và trace. Retrieval mới có nhiều lượt tìm kiếm và draft dùng một lượt model riêng. Workflow giữ hạn mức chạy riêng. Lỗi nguồn có thể tạo partial draft, còn lỗi narrative lưu failed run. Worker cần giữ nguyên những hành vi này.

### Phương án triển khai đề xuất

1. **FastAPI** kiểm tra quyền và ghi job vào PostgreSQL. `POST /api/reports` trả `202 Accepted` kèm `job_id`. Lưu actor, project, sprint, thời điểm gửi và trạng thái. Chốt ngày report theo ngày server khi nhận job để queue qua nửa đêm không tự đổi kỳ báo cáo so với lúc người dùng yêu cầu.
2. **Worker Python** là process chạy liên tục bên cạnh FastAPI. Mở một terminal riêng từ repo root và chạy `python -m week6.worker`. Worker kiểm tra PostgreSQL để tìm job `queued` cũ nhất. Nếu queue trống, nó ngủ khoảng một giây rồi kiểm tra lại. Nếu có job, nó nhận job và chuyển sang `running` trong cùng một transaction ngắn để hai worker không lấy cùng một job. Sau đó worker gọi workflow hiện có ngoài transaction nhận job, lưu `report_id` khi thành công hoặc lỗi đã lọc và `run_id` nếu có khi thất bại, rồi tìm job tiếp theo.
3. **Trạng thái và quyền**. API trả lại job cũ khi nhận cùng idempotency key. Một lượt generate mới chủ động dùng key mới. Worker kiểm tra lại quyền chạy job. UI poll `GET /api/jobs/{id}` cho job đang theo dõi. Khi Ready, người có quyền mở report bằng endpoint hiện có. Partial draft vẫn có cảnh báo và bị chặn submit.

### Trang Queue

- Thêm trang **Queue** riêng, hiển thị tất cả job của mọi project cho mọi tài khoản demo. Trang tự cập nhật và vẫn xem được các job sau khi refresh.
- Mỗi dòng hiển thị **Project / Sprint**, **Requested by** (người bấm Generate), **Submitted to** (người hoặc nhóm duyệt khi report đã được gửi duyệt), **Status** và thời điểm tạo. Generate chỉ tạo draft nên trước khi Submit, cột này hiện **Chưa gửi duyệt**. Khi đã Submit, hiển thị **PM của project** theo luồng hiện tại, vì chưa có trường gán một PM cụ thể.
- Dùng nhãn chữ và một màu riêng cho mỗi trạng thái job. **Queued** xám, **Running** xanh dương, **Ready** xanh lá, **Failed** đỏ. Ready nghĩa là job đã tạo report. Trạng thái duyệt của report vẫn theo luồng riêng.
- Trang Queue chỉ chia sẻ thông tin tổng quan của job. Mở report, đọc nguồn, xem trace hoặc thao tác trên job/report vẫn theo quyền hiện tại. Dùng endpoint danh sách riêng chỉ trả các cột cần cho trang Queue.

**Demo chính.** Chạy một worker. Dùng độ trễ giả lập để ALPHA hiện Running, sau đó yêu cầu BETA để thấy Queued. Refresh trang, thấy lại job. Khi ALPHA hoàn tất, BETA bắt đầu. Gửi lặp cùng một yêu cầu và kiểm tra chỉ có một job. Có thể dùng provider giả để demo ổn định.

**Scope đầu tiên.** PostgreSQL hiện có kiêm queue và một process Python chạy từng job. Lambda, queue service riêng, cancellation, checkpoint từng bước và tự chạy lại sau khi worker crash để sau. Job state bền qua refresh trình duyệt. Phương án này chưa cam kết tự khôi phục job đang chạy nếu worker dừng bất ngờ.

## Điểm vào code

- Chỉnh sửa đồng thời dùng [editor](web/app.js), [report store](reporting/store.py) và [API tests](tests/test_workflow.py).
- Background generation dùng [API](api.py), [job store](reporting/jobs.py) và [worker](worker.py). Runner dùng API enqueue rồi gọi worker cho đúng job đang đánh giá.
- Giữ scope vào hai luồng demo trên. Diff giữa hai snapshot Jira, kiểm tra freshness trước khi gửi, smart regeneration và impact analysis là các tính năng riêng.
