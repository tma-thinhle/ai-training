# Ghi chú trình bày tuần 7


## Xác thực bằng access token và refresh token
Trình duyệt giữ access token trong bộ nhớ và gửi nó trong header Bearer. API kiểm tra quyền dự án sau khi xác thực người dùng.
- Khi yêu cầu API trả 401, trình duyệt thử làm mới qua `/api/auth/refresh`. API cấp cặp token mới, đánh dấu refresh token cũ đã dùng. Sau khi làm mới thành công, trình duyệt gửi lại yêu cầu đang mở báo cáo.
- Cookie refresh trên staging dùng `HttpOnly`, `Secure` và `SameSite=Strict`. Nếu refresh trả 401, ứng dụng yêu cầu đăng nhập lại. Nếu dùng lại refresh token đã dùng, máy chủ thu hồi phiên. Khi trình bày chỉ mở sơ đồ, không chiếu giá trị token hay cookie thật.

## Kiến trúc AWS

“Khi người dùng mở app, trình duyệt đi qua API Gateway tới App Lambda. Lambda này phục vụ cả giao diện lẫn API. Khi tôi bấm Generate report cho ALPHA sprint 12, app kiểm tra quyền truy cập project, lưu yêu cầu vào DynamoDB và trả ngay một job_id. Giao diện dùng ID đó để theo dõi tiến độ, nên người dùng có thể tiếp tục dùng app trong lúc báo cáo đang được tạo.”

[Chỉ từ DynamoDB qua Dispatch Lambda đến SQS]

“Khi yêu cầu được lưu, DynamoDB Streams ghi nhận thay đổi. Dispatch Lambda nhận sự kiện đó và gửi job_id vào Amazon SQS. Nếu Dispatch Lambda gặp lỗi khi gửi, sự kiện vẫn có thể được thử lại. Điểm quan trọng ở đây là yêu cầu đã được lưu trước khi chuyển sang hàng đợi. Cách này xử lý được tình huống API dừng ngay sau khi ghi job.”

[Chỉ vào Worker Lambda, Jira và OpenAI]
“SQS kích hoạt Worker Lambda khi có việc. . Khi xong, worker lưu báo cáo và chuyển job sang Ready trong cùng một giao dịch. Giao diện mở kết quả bằng chính job_id ban đầu.”

[Chỉ vào SQS và nhánh DLQ]

“Giả sử worker gặp lỗi khi đang generate báo cáo. SQS vẫn giữ message và sẽ giao lại sau một khoảng chờ gọi là visibility timeout. Worker tạo lại báo cáo từ đầu. Nếu báo cáo đã được lưu ở lần trước, worker thấy job đã Ready và kết thúc ngay. cùng một job đã chạy lại thành công và chỉ có một báo cáo được lưu.”

“Nếu hết ba lượt giao, SQS chuyển message sang Dead-Letter Queue. App hiện Failed và CloudWatch phát cảnh báo qua SNS. Khi kiểm tra sự cố, tôi dùng cùng job_id để đối chiếu trạng thái trên giao diện với log của worker.”

[Chỉ vào hàng triển khai ở dưới]

“Phần infra được dựng bằng CloudFormation. GitHub Actions build và test image, đẩy lên ECR, rồi triển khai đúng image đã kiểm thử lên Lambda. Sau deploy, release check đi qua HTTPS và thực sự tạo, duyệt, rồi gửi mô phỏng một báo cáo để xác nhận cả luồng đang hoạt động.”

## Workflow trên GitHub gồm những bước gì?
Workflow có hai job Checks và Release. Checks build và test image. Release deploy chính image đã pass lên staging, rồi chạy release check qua HTTPS.
[Checks](index.html#release)
1. Checkout đúng commit đang chạy workflow.
2. Validate CloudFormation template và chạy UI tests.
3. Build Docker image chứa app code và dependencies.
4. Run integration tests bằng image vừa build, với test database và các ca kiểm tra phân quyền. Nếu Checks fail, Release sẽ không chạy.
Khi demo, mở bước Docker build rồi chuyển sang test results. Nói ngắn gọn “Đây là image vừa build. Các test bên dưới chạy bằng chính image này.”
[Release](index.html#release-publish)
1. Push to ECR. Đẩy image đã test lên registry và lấy image digest để xác định đúng bản cần deploy.
2. Deploy to Lambda. Cập nhật Lambda bằng digest đó và kiểm tra Lambda đang chạy đúng image.
3. Run the release check. Gọi staging URL qua HTTPS và chạy trọn luồng Generate → Review → Approve → Simulated send. Check này dùng fixture RELEASECHECK với model responses giả lập nên không tốn OpenAI credit.
Nếu release check fail, workflow chỉ auto-rollback khi bản trước còn tương thích với dữ liệu hiện tại. Sau rollback, nó chạy lại release check. Nếu chưa xác định được compatibility, workflow dừng để operator kiểm tra.

## Cảnh báo và khôi phục

**Worker chết giữa chừng.** Diễn tập bằng job RELEASECHECK. Tạm dừng trigger để tạo job và đặt lỗi chỉ cho job đó, rồi bật trigger. So sánh log lỗi sau bước Jira với lần SQS giao lại cùng job ID. Mở report để xác nhận một kết quả được lưu. Diễn tập trước buổi trình bày vì cấu hình mặc định chờ khoảng 12 phút 30 giây giữa hai lần giao. [Lệnh diễn tập](../serverless/README.md#queue-recovery-drill)

**Hàng đợi bị kẹt.** Tạm dừng trigger SQS, tạo job rồi xem CloudWatch báo tuổi message. Bật trigger lại và xác nhận riêng hai tín hiệu là job gốc đến Ready và alarm trở về OK.

**Release lỗi sau đổi dữ liệu.** Controller tự rollback khi data format khớp, commit cũ hợp lệ và năm Lambda trước đó cùng digest. Sau khi khôi phục, controller chạy lại HTTPS release check. Nếu điều kiện không rõ, controller dừng để operator kiểm tra DynamoDB. Khi app cũ không đọc được định dạng mới, phát hành bản sửa tương thích. Mở lại approval cũ và theo dõi chính job đã chờ để xác nhận dữ liệu vẫn dùng được.
