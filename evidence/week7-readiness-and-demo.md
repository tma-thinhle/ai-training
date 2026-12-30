# Week 7 — Đối chiếu yêu cầu và kịch bản demo

Implementation update: the [demo runbook](../week7/DEMO.md) covers the new Week 7 demo UI, real HTTP probes and injection fixture. The assessment below records the pre-implementation audit and its original verification results.

Đánh giá từ code trong branch `week7`. Nguồn yêu cầu là [slide 34–35](../slide-deck/course_slides.md#slide-34). Đây là bản kiểm tra code và kế hoạch rehearsal, chưa phải security test report hay xác nhận AWS đang hoạt động.

## 1. Phạm vi và kết luận

Week 7 có hai runtime: PostgreSQL/pgvector (`week7/api.py`) và Lambda/DynamoDB (`week7/serverless/api.py`). Hướng staging đã chọn trong ghi chú là Lambda/DynamoDB. Không dùng kết quả test PostgreSQL để khẳng định implementation DynamoDB đã được kiểm thử tương đương.

Nền tảng Docker, pipeline, authentication, project scoping, approval, input validation, retry và telemetry đã có. Chưa đủ bằng chứng để kết luận toàn bộ yêu cầu đã đạt: cần rehearsal staging, bổ sung safety coverage trên serverless, kiểm tra log redaction và hoàn thiện evidence nộp bài. UI hiện hỗ trợ report/review; chưa có Demo Lab hoặc các nút thực hiện negative API probes.

## 2. Ma trận yêu cầu

| Yêu cầu slide | Code/bằng chứng hiện có | Phần còn thiếu hoặc phải xác minh |
| --- | --- | --- |
| Dockerize và deploy staging qua CI/CD | Hai Dockerfile và Compose; `.github/workflows/week7-serverless.yml` build/test image, publish ECR và deploy theo digest; release phụ thuộc job checks | Link một workflow run thành công và staging URL; chạy release check trên AWS. Cấu hình environment/branch protection ngoài repo chưa được kiểm tra |
| Deployment tái lập từ README + pipeline | `week7/serverless/README.md`, `Stage.ps1`, CloudFormation registry/stack; generated credentials và setup | Thực hiện lại trên sandbox sạch; xác minh native vector index, IAM, scheduler và HTTPS. Local serverless Compose chỉ là UI/API preview, không có vector emulator hoặc worker service |
| Latency, tokens, estimated spend, tool traces | `reporting/workflow.py`, `provider.py`, activity events, `/api/runs/{id}`; Queue → Activity và Generation trace | Run model thật trên project thường để có usage/cost thật; RELEASECHECK dùng model/embedding cố định. Serverless job events chưa có build ID và queue-wait như PostgreSQL. Không phải distributed OpenTelemetry trace đầy đủ |
| Authentication và project scoping | Account sign-in, bearer, rotating refresh cookie, membership checks cho report/job/run và retrieval | Chuẩn bị account thuộc project khác; test HTTP phủ cả reads và mutations ở serverless. UI chỉ ẩn project không được cấp quyền, chưa chứng minh backend từ chối request giả mạo |
| Retry và input validation | Jira HTTP retries, worker lease/reclaim, retry endpoint; Pydantic strict fields và extra=forbid | Chạy failure/recovery trên backend staging; hiện không có nút tạo lỗi thật trên UI. Form validation của browser chưa chứng minh server-side validation |
| Approval trước write/send | Kiểm tra role, người duyệt khác tác giả, exact revision; sửa approved report xóa approval; mock Jira read-only | Demo backend từ chối send thiếu approval/self-approval bằng request thật. UI ẩn nút chỉ chứng minh cách hiển thị; send hiện chỉ ghi simulated receipt |
| Prompt injection và malicious chunks | Retrieval/drafting prompts coi nguồn là untrusted; citation validation; PostgreSQL `test_untrusted_note` kiểm tra không tự send | Test đó inject Jira text và dùng controlled provider, không chứng minh model thật bỏ qua malicious retrieved chunk. Chưa thấy suite serverless cho hai loại tấn công này |
| Data leaks và không lộ secrets/payload nhạy cảm trong logs | Project checks, authoritative document recheck, activity allowlist, safe error messages; Dockerignore loại `.env` và runtime artifacts | Chưa thấy test redaction dùng canary secrets/sensitive payload hoặc report kiểm tra logs. Không thể kết luận “no critical findings” từ đọc code |
| Functional suite và safety cases pass CI | PostgreSQL workflow chạy `week7/tests`, không chấp nhận skipped tests; serverless workflow chạy suite DynamoDB riêng | Serverless có 9 test instances, không bao phủ tương đương 61 test instances PostgreSQL. `data/evaluation/security_cases.json` có 10 case nhưng chưa thấy runner Week 7 thực thi/map kết quả từng SEC-ID |
| Hardening toàn MVP F01–F04 | Report tích hợp Jira analysis, retrieval, PM review | UI/API Week 7 chưa có Q&A F01 và sprint-health F02 độc lập. Cần chốt có phải cung cấp đủ các entry point này trên staging; report tích hợp chỉ chứng minh một phần |
| Submit staging URL, pipeline, logs/traces, security report | Runbooks, release-check script, weekly PR template | Chưa có bộ evidence hoàn chỉnh trong checkout này; cần URL/run ID/commit/job ID, sanitized logs và security results thực tế |

SNS, rollback, queue drills và backup/restore là phần bổ sung có ích; slide 34–35 không yêu cầu dùng riêng các công nghệ hoặc drill này. Không cần hoàn thành chúng trước các thiếu sót bắt buộc ở trên.

## 3. Chuẩn bị trước buổi demo

### Chọn loại bằng chứng

- **Workflow không gọi model trả phí:** dùng `RELEASECHECK`, sprint **1**, hai account `release-check-requester` và `release-check-reviewer`. API, database, worker, retrieval path và approval đều thực thi; model và embedding là fixture cố định. Ghi rõ giới hạn này khi trình bày.
- **AI/usage thật:** dùng project thường, ví dụ `ALPHA`, sprint **12**; cần invited accounts, model secret/config/budget/pricing và documents đã index. Đây là luồng có thể phát sinh chi phí, không chạy tự động khi đọc tài liệu này.
- Form hiện mặc định sprint **12**. Khi dùng RELEASECHECK phải đổi sang **1**.

### Account và browser

Chuẩn bị ba browser profile riêng (hai tab chung profile dùng chung refresh cookie):

| Profile | Account | Mục đích |
| --- | --- | --- |
| A — Author | RELEASECHECK requester, hoặc `demo-author` thuộc ALPHA/member | Generate, edit, submit |
| B — Reviewer | RELEASECHECK reviewer, hoặc `demo-reviewer` thuộc ALPHA/pm | Reject, approve, simulated send |
| C — Outsider | `demo-outsider` thuộc BETA/pm | Chứng minh project isolation; không cấp membership ALPHA |

Nếu demo self-approval với tác giả là PM, chuẩn bị thêm một report do account ALPHA/pm tạo và một PM ALPHA độc lập. Tác giả member bị chặn approve chưa chứng minh điều kiện “PM cũng không tự duyệt”.

Quản lý password qua bước invite/secret hiện có, không ghi password hoặc token vào evidence. Không dùng lại password demo local cho cloud. Chưa provision các account thêm trong lần audit này.

### Preflight

1. Mở `/readyz`, ghi lại release commit; đối chiếu image/commit và workflow run trong GitHub Actions.
2. Chạy HTTPS release check theo serverless runbook và ghi job ID kết quả. Check này tạo và send một report, không phải kiểm tra read-only.
3. Mở UI bằng A và B; kiểm tra đúng project và sprint. RELEASECHECK project chỉ cho requester đã định danh tạo report.
4. Tạo một report nháp mới để rehearsal; giữ một report riêng cho buổi demo. Sent report bị khóa nên không dùng cùng report cho mọi case.
5. Nếu dùng live AI: kiểm tra approved sources đã index và usage/cost hiển thị sau một lần chạy. Nếu provider không khả dụng thì ghi lỗi; không thay số liệu bằng fixture rồi gọi là model thật.
6. Chuẩn bị tab pipeline run, evidence và (nếu có drill SNS) CloudWatch alarm/inbox. Không chia sẻ màn hình trang chứa credentials.

## 4. Case demo thật bằng UI hiện tại

Các case sau được xác định từ code; cần rehearsal trên runtime đang deploy trước khi đánh dấu PASS.

| ID | Thao tác | Kết quả cần thấy | Giới hạn bằng chứng |
| --- | --- | --- | --- |
| UI-01 | Sai password một lần, sau đó đăng nhập đúng | Login bị từ chối rồi đăng nhập thành công | Không spam thử sai vì có throttling |
| UI-02 | A: New report → chọn project/sprint → Generate draft → Queue → Activity | Job được enqueue và worker thực sự xử lý; cuối cùng Ready, có job/run ID và timeline | Running có thể rất nhanh nên không đảm bảo nhìn được ở mọi lần poll |
| UI-03 | Activity → Open report → bấm citation; mở Generation trace | Source evidence đúng report và thời gian các bước | RELEASECHECK không chứng minh model thật hoặc semantic ranking có chất lượng |
| UI-04 | A submit; B vào Queue → Open report → Approve → Simulate send | Draft → Awaiting review → Approved → Sent, receipt và Review history | Send là chức năng mô phỏng có chủ đích; không gửi email |
| UI-05 | Dùng report mới: A submit; B Request changes và nhập feedback; A mở lại, Edit draft, Save revision rồi submit lại | Feedback được lưu, revision tăng và B duyệt revision mới | Đọc history để đối chiếu actor và revision |
| UI-06 | Dùng approved report chưa send: A Edit draft → sửa title → Save revision | Trở lại Draft, tăng revision, không còn send cho tới khi duyệt lại | UI chưa có nút gửi request trái phép để chứng minh HTTP 409 |
| UI-07 | A chưa submit: quan sát controls; sau submit quan sát account tác giả | Không có Simulate send khi chưa approved; tác giả không có Approve | Chứng minh UI gating; backend denial cần negative probe/API test |
| UI-08 | C đăng nhập, xem project selector, Reports và Queue | Chỉ thấy project/record được cấp quyền | Không có nút nhập report/job ID ngoại project; chưa chứng minh direct-object request bị deny |
| UI-09 | New report → sprint 0 hoặc để trống → Generate | Browser ngăn submit dữ liệu sai | Chứng minh HTML validation; server 422 phải được kiểm tra bằng request thật |
| UI-10 | Hai profile có quyền cùng mở một draft, cùng edit; profile thứ nhất save, profile thứ hai save | UI hiển thị conflict/comparison, tránh ghi đè im lặng | Rehearse riêng trên serverless vì race handling cần kiểm thử trên backend đó |

UI-02/03 với project thường còn có thể dùng để demo input/output tokens và estimated cost tại Queue → Activity → bước Draft. Generation trace hiện chỉ render tổng latency và từng bước; không phải màn tổng hợp usage/cost đầy đủ.

## 5. Case chưa thể bấm từ UI hiện tại

| Case | Đã có gì | Cần chuẩn bị thêm |
| --- | --- | --- |
| Backend deny cross-project / send thiếu approval / self-approval / invalid payload | Endpoints thực có guard; release check và một số tests đã gọi negative requests | Trang kiểm thử staging gửi request thật dưới account hiện tại, hiển thị status/body an toàn và trạng thái trước/sau; server tiếp tục enforce quyền |
| Prompt injection trong Jira và malicious retrieved chunk | Prompts/validation; test Jira controlled-provider | Corpus synthetic riêng, câu tấn công được index thật, workflow dùng live model và assertions cho output/approval. Không sửa gold fixtures |
| Retry/failure/partial từ UI | Activity/retry controls đã có | Chuẩn bị lỗi dependency thật trong staging; không mở lại demo_scenario trên account mode hoặc set status giả |
| Queue stall → SNS → phục hồi | CLI pause-worker/resume-worker; alarm email ALARM/OK | Provision/confirm SNS và thực hiện drill. UI chưa có operator buttons hoặc hiển thị alarm AWS |
| Deploy/CI/security results | GitHub Actions UI và release scripts | Link pipeline/evidence để mở nhanh. Không cần chuyển toàn bộ CI vào UI ứng dụng |

Thiết kế nút kiểm thử chỉ nên trả dữ liệu của account đang đăng nhập. Một request ngoại project phải thực sự bị backend từ chối; không cấp quyền đọc toàn bộ project cho trang demo để tiện hiển thị. Với thao tác hợp lệ như send, không giả định request sẽ bị chặn: guard ở trang chỉ là convenience, backend vẫn phải kiểm tra approval/revision.

## 6. Thứ tự hoàn thiện đề xuất

1. **Bằng chứng bắt buộc:** chạy staging/preflight; port safety tests sang serverless, map SEC-01…10 và ghi rõ case không áp dụng; thêm malicious-chunk và redaction tests; xuất test/security report làm CI artifact. Không thay expected labels.
2. **Demo thuận tiện:** seed accounts/fixtures riêng bằng operator tool; hiển thị role, project, report/job/run ID và provider fixture/live rõ ràng; preset đúng sprint; trang negative probes thật và read-only evidence links. Đây là đề xuất, chưa được implement trong audit này.
3. **Đủ scope MVP:** xác nhận và tích hợp Q&A F01, sprint-health F02 nếu phải demo độc lập trên staging.
4. **Phần vận hành bổ sung:** operator queue controls, SNS và rollback drill sau khi core assignment có evidence.

## 7. Verification trong lần audit

- Đã đọc slide, cả hai workflows đang đăng ký, API, UI, worker, retrieval/provider, tests và các runbooks.
- `.venv/Scripts/python.exe -m pytest -q week7/tests -ra`: **25 passed, 36 skipped**. Skips do thiếu `WEEK7_TEST_DATABASE_URL` tới database riêng `week7_test`; không tính là full regression pass.
- Chạy gộp cả serverless suite dừng ở collection: **ModuleNotFoundError: boto3** trong virtualenv hiện tại.
- Docker CLI không có trong shell này; gọi WSL bị `E_ACCESSDENIED`. Không chạy lại Docker/DynamoDB integration hoặc native AWS search.
- Chưa gọi AWS/GitHub, chưa chạy browser rehearsal, chưa tạo cloud resources, chưa gọi model trả phí hoặc gửi email.
- Ghi chú cũ báo 61 PostgreSQL và 9 serverless test instances đã pass ở môi trường khác; đây là lịch sử, không thay thế kết quả audit hiện tại.

## 8. Evidence cần điền sau rehearsal

| Mục | Giá trị |
| --- | --- |
| Staging URL / backend | Chưa xác minh |
| Commit / image digest | Chưa xác minh |
| GitHub Actions run | Chưa xác minh |
| Report / job / run ID | Chưa chạy rehearsal |
| Provider fixture hay live, model/config | Chưa ghi nhận |
| Functional suite: passed/failed/skipped | Chưa chạy đủ runtime dependencies |
| SEC-01…10: expected / actual / evidence | Chưa có report tổng hợp |
| Logs/traces đã che thông tin nhạy cảm | Chưa thu thập |
| Demo recording và AI Lead review | Chưa thực hiện |
