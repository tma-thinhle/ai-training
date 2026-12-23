# Week 6 · Script demo

[Slide demo Week 6](presentation/index.html) · [Tham chiếu bố cục tuần 5](../week5/presentation/index.html)

## 1. Kết quả Week 6

Đây là báo cáo của **ALPHA Sprint 12**. Báo cáo tổng hợp tiến độ và blocker từ Jira, rồi dùng tài liệu đã duyệt để bổ sung bối cảnh cho risks và next actions. Ví dụ, phần blocker về checkout preview dẫn về issue `ALPHA-1201`. Khi PM duyệt và gửi mô phỏng, app lưu receipt gắn với chính phiên bản được duyệt.

Bộ kết quả đã lưu ghi nhận **10 trên 10 workflow cases đạt** và **3 trên 3 ca lỗi được xử lý an toàn**. Đây là lần đánh giá trước cập nhật retrieval hiện tại. [Kết quả Gate 3](reports/submission-for-week6/README.md)

## 2. Tạo draft và kiểm tra nguồn

Mình tạo một draft mới cho cùng sprint. Trong khi app chạy, **Job activity** cho biết đang đọc Jira, tìm tài liệu hay soạn draft.

Khi draft sẵn sàng, có hai loại nội dung. Tiến độ, việc đã xong và blocker được Python tính từ snapshot Jira. Risks và next actions là phần model suy luận hoặc đề xuất từ evidence đã thu thập. Citation cho phép mình quay về đúng issue hoặc đoạn tài liệu để kiểm tra nội dung đó có căn cứ hay không. Phần nào chưa đủ căn cứ sẽ xuất hiện trong gaps.

## 3. Từ Generate đến Sent

Bản đồ database có **12 bảng** chia thành bốn nhóm. Quyền truy cập cho biết ai thuộc project và ai là PM. Tài liệu và chunks cung cấp nội dung để tìm kiếm. Jobs, events và runs ghi tiến độ xử lý. Các bảng report giữ draft, revision, lịch sử review và receipt. Khi một job thành công, mình có thể đi từ **job ID → run ID → report ID**.

### Generate và đọc Jira

Khi mình bấm **Generate draft**, Browser gửi project, sprint và khóa chống gửi lặp. API kiểm tra quyền, ghi một job `queued` vào PostgreSQL rồi trả `202` cùng job ID. Browser dùng ID này để hỏi tiến độ.

Worker chạy riêng và kiểm tra database khoảng mỗi giây khi rảnh. Thấy job đang chờ, nó claim job, chuyển sang `running` rồi bắt đầu xử lý. Worker đọc các issue của sprint và mở thêm dependency khi cần. Jira timeout có thể được thử lại. Nếu Jira vẫn unavailable, retrieval có thể tìm bối cảnh cấp project và report ghi rõ phần Jira chưa xác minh được.

### Retrieval và Batch 1

Python gửi findings từ Jira cho chat model ở **lượt 1**. Model quyết định còn thiếu evidence gì và có thể gộp các issue có cùng nhu cầu vào một query. Nếu issue nhắc một tài liệu có tên rõ nghĩa, tên đó giúp viết query. Nếu chỉ có mã hoặc link mà issue cũng thiếu chủ đề, model ghi gap.

Trong ví dụ trên diagram, model yêu cầu ba query. Python kiểm tra issue keys rồi gửi **ba query text trong một embedding request**. API trả **ba vector**. Python ghép từng vector về đúng query theo index và chạy **ba câu `SELECT` riêng**. Mỗi câu tìm tối đa ba đoạn trong tài liệu được phép dùng cho project. [Ca kiểm thử multi-query](tests/test_retrieval_agent.py#L103)

### Chốt ở lượt 2 hoặc tìm thêm ở lượt 3

Ở **lượt 2**, Python đưa kết quả Batch 1 cho model. Nếu đã đủ evidence, model trả danh sách citation theo từng issue và ghi các gap còn lại. Python kiểm tra các citation đó rồi kết thúc agent loop.

Nếu còn thiếu một phần quan trọng, model yêu cầu **Batch 2**. Python chạy tìm kiếm và gửi kết quả lại ở **lượt 3**. Hai lần search đã dùng hết, nên model chốt citation và gaps ở lượt này. Vì vậy luồng hiện tại đi tối đa **ba lượt chat cho retrieval**.

### Soạn và lưu draft

Đến đây agent loop đã kết thúc. Python dựng facts và gaps, rồi gửi **một request mới** tới chat model. Prompt có thể tóm gọn như sau. *Đây là các issue Jira và đoạn tài liệu đã xác minh. Hãy nêu risks có thể xảy ra và đề xuất việc nên làm tiếp. Mỗi mục phải dẫn nguồn có trong evidence. Nếu thiếu căn cứ, trả mảng rỗng.*

Tính cả request soạn draft, chốt sau Batch 1 dùng **3 chat + 1 embedding**. Chạy cả Batch 2 dùng **4 chat + 2 embedding**. Python kiểm tra nội dung và citation, lưu report ở revision 1, rồi đánh dấu job `ready`. Browser có thể mở draft từ job đó.

### PM review và receipt

Người tạo submit revision hiện tại. Từ lúc report vào `awaiting_review`, app khóa chỉnh sửa để PM xem đúng bản đã submit. Nếu PM yêu cầu sửa, người tạo lưu bản mới và submit lại. Nếu PM duyệt, app lưu approval cho revision đó.

Khi PM chọn **Simulate send**, server kiểm tra approval của đúng revision. Nếu hợp lệ, report chuyển sang `sent` và app ghi receipt. Nếu chưa có approval, request gửi bị chặn. [Trace approval và gửi](reports/submission-for-week6/artifacts/case-01.json)

## 4. Recovery

App xử lý Jira timeout, rate limit và phản hồi sai, cũng như lỗi tìm tài liệu, hết ngân sách và lỗi model hoặc citation. Server cũng chặn thao tác sai quyền, revision cũ hoặc gửi khi chưa có approval.

Trong ca mô phỏng này, **Batch 1 thành công nhưng Batch 2 timeout**. Timeline ghi lại cả hai kết quả. App có thể giữ các passage đã xác minh từ Batch 1 và tạo partial draft có cảnh báo. Partial draft vẫn đọc được, nhưng chưa thể submit.

Jira unavailable cũng có thể cho ra partial draft nếu tài liệu còn dùng được. Nếu cả hai nguồn đều unavailable, hoặc model trả citation không hợp lệ khi soạn draft, job thất bại. [Trace Jira timeout](reports/submission-for-week6/artifacts/case-08.json) · [Trace citation không hợp lệ](reports/submission-for-week6/artifacts/case-10.json)

## 5. Bonus

### Nếu hai người cùng mở một bản draft?

Giả sử A và B cùng mở revision 1. Nếu A lưu trước, report chuyển sang revision 2. B vẫn gửi revision 1 nên nhận `409`. Nếu A submit trước, revision vẫn là 1 nhưng report đã vào review. B cũng nhận `409` vì lúc này không được sửa.

Server dùng `FOR UPDATE` để xử lý từng lần ghi trên cùng dòng report. Nếu A đang giữ khóa, B đợi. Khi lấy được khóa, server đọc lại revision và trạng thái hiện tại rồi mới quyết định có cho B lưu hay không.

### Nếu Generate mất thời gian, hoặc nhiều người cùng bấm nút?

API nhận yêu cầu, xếp hàng và trả job ID. Browser theo dõi tiến độ trong lúc worker tạo báo cáo ở nền. Worker biết có việc mới bằng cách **poll PostgreSQL**. Khi rảnh, nó kiểm tra hàng đợi khoảng mỗi giây.

Nếu hai worker cùng tìm việc, `FOR UPDATE SKIP LOCKED` cho worker thứ hai bỏ qua dòng mà worker đầu đang khóa để tìm job khác. Nhờ vậy một job chỉ được một worker claim. [Queue](reporting/jobs.py) · [Worker](worker.py)
