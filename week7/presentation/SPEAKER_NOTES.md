# Week 7 · Speaker notes

## Submission

Mở bằng staging URL, CI run, trace đã lọc và security report nếu đã có. Các mục đang chờ chỉ là chỗ dành cho bằng chứng.

## Kiến trúc AWS

- App Lambda ghi yêu cầu vào DynamoDB, trả job ID và để browser theo dõi tiến độ. API vẫn phản hồi khi worker tạm dừng.
- Scheduler gọi worker mỗi phút. Mỗi lần chạy, worker thử nhận tối đa một job và dùng lease để giữ quyền xử lý. Worker đọc Jira, tìm tài liệu rồi lưu report và trạng thái cuối của job trong một transaction.
- Monitor có lịch riêng. Nó đọc job chờ lâu nhất và lease hết hạn trong DynamoDB, rồi gửi `OldestQueuedSeconds` và `ExpiredClaim` lên CloudWatch với dimension `Stack`.

## Từ commit đến staging

Dùng cùng một commit và digest qua bốn sơ đồ. Giá trị trên slide là ví dụ. Khi có CI run thật, mở workflow summary để đối chiếu.

1. Build image từ commit, chạy suite serverless trên image với DynamoDB Local, rồi lưu chính image đó để job release dùng lại.
2. GitHub nhận quyền ngắn hạn qua OIDC, nạp image đã kiểm tra, đẩy lên ECR và lấy digest.
3. So digest trong ECR với `ResolvedImageUri` của năm Lambda. Khi dựng staging lần đầu, dùng `publish_only` rồi `Stage.ps1 up` để CloudFormation tạo hạ tầng.
4. Seed chuẩn bị fixture, kiểm tra vector search. Mở `/readyz` để đối chiếu commit. Luồng RELEASECHECK tạo report sprint 1, kiểm citation, duyệt bằng reviewer độc lập rồi kiểm receipt gửi mô phỏng.

## Alerting & Recovery

**Hàng đợi bị kẹt.** Tạm dừng lịch worker và tạo một report. App vẫn nhận yêu cầu, còn monitor vẫn chạy mỗi phút. Khi tuổi job đạt ngưỡng cấu hình, CloudWatch chuyển ALARM và SNS gửi email. Bật lại worker và theo dõi chính job ban đầu đến Ready. Alarm trở về OK khi tuổi hàng đợi xuống dưới ngưỡng. Hai tín hiệu Ready và OK được kiểm tra riêng. Khi diễn tập, giữ job ID, report ID và lịch sử ALARM → OK.

**Release lỗi sau đổi dữ liệu.** Controller tự rollback khi data format khớp, commit cũ hợp lệ và năm Lambda trước đó cùng digest. Sau khi khôi phục, controller chạy lại HTTPS release check. Nếu điều kiện không rõ, controller dừng để operator kiểm tra DynamoDB. Khi app cũ không đọc được định dạng mới, phát hành bản sửa tương thích. Mở lại approval cũ và theo dõi chính job đã chờ để xác nhận dữ liệu vẫn dùng được.
