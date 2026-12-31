# Week 6 · Chốt behavior cho weekly report

File này ghi lại các quyết định về behavior, fixture và demo để bàn giao cho agent triển khai. Các đề xuất sẽ được cập nhật sau khi trao đổi.

## Mốc trao đổi

| Mốc | Trạng thái |
| --- | --- |
| Tạo file bàn giao | Đã tạo |
| Đối chiếu F03, Week 6 và behavior hiện tại | Đã đối chiếu |
| Chốt cách chọn kỳ | Đã chốt Sprint 10/11/12 → Tuần 1/2 |
| Ghi quy tắc lọc, fixture và demo theo kỳ đã chọn | Đã cập nhật |
| Rà soát retrieval và prompt theo tuần đã chọn | Đã ghi behavior hiện tại và đề xuất tối thiểu |

## Ràng buộc đã thống nhất

- Mục tiêu là học và demo bài Week 6. Ưu tiên behavior dễ giải thích và ít thành phần.
- Giai đoạn này chốt behavior, fixture và demo. Agent ở phiên sau sẽ triển khai.

## Yêu cầu và khoảng cách hiện tại

F03 yêu cầu báo cáo của tuần này với progress, completed work, risks, blockers và next actions. Week 6 yêu cầu kết hợp Jira với tài liệu đã duyệt, dẫn nguồn, có PM approval và xử lý lỗi từng bước. Slide giao bài không quy định cách tính đầu tuần. [F03](../slide-deck/course_slides.md#slide-11) · [Week 6](../slide-deck/course_slides.md#slide-32)

App đọc tất cả issues của sprint đang chọn. `as_of` là ngày local của backend, dùng để tính overdue và lọc tài liệu có hiệu lực. Fixture gốc có `status` và `due_date` nhưng thiếu ngày hoàn thành. `Done as of ...` hiện mô tả snapshot của sprint. [API](api.py) · [Jira mock](../app/mock_jira.py) · [Soạn draft](reporting/draft.py)

## Behavior

| Phần | Behavior |
| --- | --- |
| UI | Trong project đang chọn, dropdown Sprint có `10`, `11`, `12`. Sau khi chọn sprint, chọn `Tuần 1` hoặc `Tuần 2`. Report hiển thị sprint, số tuần và khoảng ngày. |
| Kỳ | Mỗi sprint có `start_date` cố định trong fixture. Tuần 1 là 7 ngày đầu, tuần 2 là 7 ngày tiếp theo. Server suy ra khoảng ngày từ sprint và tuần. Khi mở report đã lưu, dùng kỳ của lần generate đó. |
| Completed this week | Gọi Jira theo `project_id` và `sprint_id` để lấy issues thuộc sprint. Sau đó lọc riêng mục Completed bằng điều kiện `status == "Done"` và `week_start <= completed_on < week_start + 7 ngày`. Mỗi mục dẫn citation đến issue. |
| Thiếu evidence | Issue `Done` có `completed_on=null` hoặc thiếu field xuất hiện trong `gaps` với citation Jira. Khi có ca như vậy, ghi “0 việc được xác nhận hoàn thành trong kỳ” nếu chưa xác nhận được việc nào. Khi dữ liệu đọc được và đủ ngày hoàn thành, có thể ghi “0 việc hoàn thành trong kỳ”. Jira timeout hiện trạng thái chưa xác minh được và dùng partial flow hiện tại. |
| Progress và blockers | Dùng snapshot Jira của sprint và ghi rõ đó là trạng thái lúc đọc dữ liệu. Một issue đang Blocked thường có `completed_on=null` và vẫn được xét ở mục Blockers. |
| Risks và actions | Dùng luồng hiện tại với Jira và approved docs. Giữ review và send mô phỏng qua PM approval. Thiếu ngày của một issue được công khai trong `gaps`, theo cách app hiện xử lý dữ liệu Jira đã đọc thành công. |

`completed_on` là ngày issue chuyển sang Done tương ứng với trạng thái hiện tại của fixture. Chọn tuần cũ cho phép phân loại việc đã hoàn thành theo ngày. Với dữ liệu snapshot, report chỉ biết trạng thái progress/blockers tại lúc đọc Jira. Giờ generate và tuần được chọn là hai thông tin riêng.

## Fixture Jira đề xuất

Bổ sung `start_date` cho từng sprint và field tùy chọn `completed_on` kiểu `YYYY-MM-DD` hoặc `null` cho issue. `completed_on` phải đi qua parsing và evidence. Dùng fixture synthetic riêng cho demo Week 6 để giữ bộ dữ liệu và gold labels dùng chung. [Issue model hiện tại](jira/analysis.py) · [Fixture gốc](../data/jira/issues.json)

Ví dụ lịch cố định cho fixture. Sprint 10 bắt đầu `2026-11-02`, sprint 11 bắt đầu `2026-11-16`, sprint 12 bắt đầu `2026-11-30`. Các issue dưới đây cùng project `ALPHA`, sprint `12`. Tuần 1 là `30/11–06/12/2026`, tuần 2 là `07–13/12/2026`.

| Issue demo | Status | `completed_on` | `due_date` | Kỳ vọng |
| --- | --- | --- | --- | --- |
| `ALPHA-601` | Done | `2026-12-06` | `2026-12-09` | Completed tuần 1, dù deadline ở tuần 2. |
| `ALPHA-602` | Done | `2026-12-07` | `2026-12-04` | Completed tuần 2, dù deadline ở tuần 1. |
| `ALPHA-603` | Done | `2026-12-13` | `2026-12-13` | Completed tuần 2, đúng ngày cuối kỳ. |
| `ALPHA-604` | Done | `null` | `2026-12-10` | Hiện trong `gaps` với citation. Chưa xác minh được tuần hoàn thành. |
| `ALPHA-605` | Blocked | `null` | `2026-12-04` | Có trong snapshot Blockers. |

Thêm ít nhất một issue ở mỗi sprint 10 và 11. Đặt ngày hoàn thành của một issue thuộc project khác hoặc sprint khác trùng kỳ demo để xác minh giới hạn theo project và sprint trước khi lọc ngày. Lịch cố định giúp demo ra cùng kết quả dù chạy vào ngày nào.

## Kịch bản demo và tiêu chí nghiệm thu

1. Chọn `ALPHA → Sprint 12 → Tuần 1`, rồi bấm Generate. Header hiển thị `30/11–06/12/2026`. Mục Completed có `ALPHA-601`.
2. Giữ nguyên project và sprint, đổi sang Tuần 2 rồi generate. Header hiển thị `07–13/12/2026`. Mục Completed có `ALPHA-602` và `ALPHA-603`.
3. Mở citation Jira để đối chiếu `completed_on` với `due_date` của `ALPHA-601` và `ALPHA-602`.
4. Chỉ vào `gaps` cho `ALPHA-604` và blocker `ALPHA-605`. PM có thể duyệt draft có caveat từ dữ liệu đã đọc thành công. Trường hợp Jira timeout vẫn là partial draft theo behavior hiện tại.
5. Mở lại report Tuần 1 đã lưu. Kỳ và evidence của lần generate ban đầu vẫn hiển thị.

Khi kiểm tra tự động, thêm ca đủ dữ liệu nhưng không có completion trong kỳ và ca thiếu ngày hoàn thành. Hai ca này phải hiển thị được sự khác nhau giữa số 0 đã xác minh và việc thiếu bằng chứng. Dùng fixture ở trên để kiểm tra hai đầu kỳ và kiểm tra issue thuộc sprint khác hoặc project khác.

## Phần tiếp theo · Retrieval và prompt

### Behavior hiện tại

- Workflow đưa toàn bộ issue chính của sprint vào retrieval. App ghép summary và blocker thành một chuỗi, giới hạn phần text Jira ở 4.000 ký tự và embed một lần. Vector tài liệu nằm ở `chunks.embedding`. SQL so cosine distance, giữ một chunk tốt nhất mỗi document, rồi lấy tối đa 5 documents trong phạm vi project được phép. Dependency Jira đọc thêm được đưa vào evidence ở bước sau. [Retrieval](documents/search.py) · [Workflow](reporting/workflow.py)
- Prompt gửi JSON evidence gồm records `jira:...`, excerpt `doc:...` và trạng thái các bước. Python soạn các mục facts và gaps, model trả risks và actions có citation. [Prompt](provider.py) · [Soạn facts](reporting/draft.py)
- Top-5 là giới hạn cho cả report. Nếu 3 issues cần 6 documents khác nhau, ít nhất một document nằm ngoài tập retrieval. Fixture chuẩn có 5 docs mỗi project, nên demo hiện tại chưa thể hiện được trường hợp hạng 6. [Manifest](../data/documents/manifest.json)

### Đề xuất tối thiểu cho lần triển khai weekly report

1. Giữ một lượt vector search top-5 như hiện tại. Ưu tiên text của issue hoàn thành trong tuần và blocker còn mở khi tạo query. Nếu cả hai nhóm rỗng, dùng query project/sprint như nguồn bối cảnh chung. Scope quyền project và approval vẫn áp dụng trước ranking.
2. Đưa sprint, khoảng ngày của tuần và danh sách issue đã được Python xác nhận hoàn thành trong tuần vào context để model viết risks/actions. Các blocker đi kèm nhãn snapshot. Python tiếp tục quyết định mục Completed bằng `completed_on`.
3. Mô tả docs lấy từ vector search là bối cảnh bổ sung. Retrieval có thể trả ít hơn 5 docs và không có bảo đảm coverage theo từng issue.

### Chốt lại dữ liệu thực tế

Jira fixture không khai báo tài liệu nào thuộc issue nào. Ví dụ 10 issues × 3–4 docs là giả định để hỏi về giới hạn retrieval. Bỏ đề xuất thêm `document_ids` và lookup theo ID khỏi phạm vi báo cáo tuần. Field mới cho issue vẫn là `completed_on`. [Jira fixture](../data/jira/issues.json) · [Issue model](jira/analysis.py)

Một lượt vector search trả tối đa 5 docs cho cả report và có thể ưu tiên chủ đề nổi bật trong query gộp. Tiêu chí cho lab là draft dùng được evidence Jira và trích đoạn tài liệu liên quan khi retrieval tìm thấy. Nếu muốn kiểm tra độ phủ về sau, tạo ca có hai chủ đề rõ ràng và ghi trong kỳ vọng của ca demo đoạn nào hỗ trợ mỗi chủ đề. Điều đó kiểm tra retrieval mà không cần thêm quan hệ Jira–document vào fixture runtime.

### Một query có thể lấy đủ docs khi nào?

Ví dụ hai issue được chọn làm evidence có `document_ids` lần lượt là `[D1, D2, D3]` và `[D3, D4, D5, D6]`. Một vector search top-5 cho toàn report không thể trả đủ 6 docs. Tăng `k` cũng không tự bảo đảm đủ tham chiếu vì vector search xếp hạng theo độ tương đồng.

Nếu fixture biết ID, gom danh sách ID thành `{D1, D2, D3, D4, D5, D6}` rồi lookup theo tập ID trong một câu SQL. Giữ mapping `issue → document_ids` để biết mỗi tài liệu hỗ trợ issue nào. Lọc theo project, quyền, approval và hiệu lực. ID tham chiếu không truy xuất được cần có dấu hiệu thiếu evidence mà không tiết lộ nội dung ngoài quyền. Giới hạn top-5 của vector search không áp vào lookup theo ID. Số tài liệu lấy được và số đoạn đủ để gửi vào prompt là hai việc khác nhau.

Đề xuất nếu chọn demo coverage tài liệu: dùng hai issue có sáu ID riêng biệt sau khi khử trùng lặp, rồi kiểm tra trace có đủ sáu tài liệu được phép. Nếu issue chỉ có mô tả tự do, có thể vector search theo từng issue hoặc nhóm chủ đề để cải thiện coverage, nhưng kết quả vẫn là xếp hạng theo độ tương đồng.

### Điểm demo

Chọn Sprint 12, đổi giữa Tuần 1 và Tuần 2. Lần theo một issue từ `completed_on` tới mục Completed và một excerpt từ bước documents tới citation trong draft nếu excerpt được sử dụng. Tài liệu có thể giống nhau giữa hai tuần, vì cả hai báo cáo cùng project và có thể cần cùng bối cảnh. Phần phải đổi theo kỳ là tập issue hoàn thành được xác nhận.

### Ví dụ đã kiểm tra từ run lịch sử

[GAMMA Sprint 12, case 04](reports/submission-for-week6/artifacts/case-04.json) có hai chủ đề cần xử lý riêng, quyền xem billing dashboard (`GAMMA-3201`) và quyền chạy invoice export (`GAMMA-3202`), cùng issue thứ ba về nhãn thuế. Query dùng summary và blocker của cả ba. Trace trả `TEC-01:v1:6`, `PM-02:v1:6`, `TEC-04:v1:6`, `PM-05:v1:6`, `REQ-03:v1:6`. Cả năm excerpt đều ghi `The main delivery risk is staging access delays.` Prompt có cả năm excerpt và năm record Jira (ba issue sprint, hai dependency). Chi tiết hai nguyên nhân đến từ Jira dependencies. Output risks/actions của case này cite Jira. Ví dụ cho thấy top-5 có thể đủ năm docs nhưng chỉ đem lại một ý chung. Case dùng fixture lịch sử và chạy trước khi có lựa chọn Tuần 1/2.
