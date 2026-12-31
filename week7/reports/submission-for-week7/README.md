# Hồ sơ nộp tuần 7

## Tiêu chí đạt

| Tiêu chí | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Đóng gói Docker và tái lập triển khai qua CI/CD | **Đã xác minh** | CI đóng gói, kiểm thử và triển khai một image. Đã đối chiếu digest ở ECR với cả năm Lambda và xác minh ứng dụng qua HTTPS. [Bằng chứng phát hành](artifacts/staging-release-verification.json) |
| Bộ kiểm thử chức năng và an toàn đều đạt trong CI | **Đã xác minh** | CI của bản demo đã chạy kiểm tra giao diện, cấu hình CloudFormation, quy trình chức năng và các ca an toàn serverless. Kiểm tra phát hành tổng hợp qua HTTPS đã đạt. [CI/CD](https://github.com/tma-thinhle/ai-training/actions/runs/52894391474). Bộ SEC của starter kit đạt **10/10** trong [lượt CI bổ sung](https://github.com/tma-thinhle/ai-training/actions/runs/52900789203). |
| Theo dõi độ trễ, token, chi phí và các lần gọi công cụ | **Đã xác minh** | Trace của một báo cáo có các bước Jira, truy xuất tài liệu và tạo bản nháp, kèm số liệu sử dụng mô hình. |
| Xác thực, phân quyền theo dự án và kiểm tra đầu vào | **Đã xác minh** | Token sai, sprint không hợp lệ và tài khoản BETA đọc bản ghi ALPHA đều bị từ chối. |
| Thử lại khi dịch vụ phụ thuộc gặp lỗi | **Đã xác minh** | Jira thất bại sau ba lần gọi. Khôi phục Jira rồi thử lại, chính tác vụ đó chuyển sang sẵn sàng. [Bằng chứng retry](artifacts/staging-jira-retry.json) |
| Kiểm thử phê duyệt thao tác ghi | **Đã xác minh** | Chặn gửi trước khi duyệt và chặn tự duyệt. PM độc lập duyệt và hệ thống ghi nhận gửi mô phỏng. |
| Kiểm thử prompt injection và rò rỉ dữ liệu. Rà soát phát hiện bảo mật nghiêm trọng | **Đã xác minh** | Đã kiểm tra cách ly dự án và chạy thêm ca BETA có truy xuất đoạn thử nghiệm. Không thấy dấu hiệu trong phần mô hình tạo. API chặn gửi. [Bằng chứng injection](artifacts/staging-injection.json) |
| Log không lộ bí mật hoặc dữ liệu nhạy cảm | **Đã xác minh** | Đã rà 246 sự kiện log gốc quanh lượt demo. Không phát hiện dữ liệu khớp các mẫu đã kiểm tra. [Phạm vi và kết quả rà soát](artifacts/staging-log-audit.json) |

Trạng thái **Đã xác minh** áp dụng trong phạm vi đã kiểm tra. Kết quả báo cáo live và diễn tập bảo mật đến từ bản staging trước đó. CI đã phát hành bản demo UI cập nhật và kiểm tra lại luồng tổng hợp trên bản mới. [Yêu cầu tuần 7](../../../slide-deck/course_slides.md#slide-34)

## Một báo cáo từ tạo đến gửi mô phỏng

1. Tạo báo cáo ALPHA sprint 12 với GPT-6 Luna. Hàng đợi chuyển sang sẵn sàng. Báo cáo có 10 nguồn Jira và 4 trích đoạn tài liệu.
2. Mở trace cùng báo cáo. Worker xử lý trong 29,4 giây, dùng 11.051 token đầu vào và 1.288 token đầu ra. Chi phí ước tính là 0,001734 USD cho báo cáo, chưa tính lập chỉ mục.
3. Dùng tài khoản ALPHA mở báo cáo làm đối chứng. BETA đọc cùng báo cáo và tác vụ đều nhận 404.
4. Thử gửi trước khi duyệt và PM tự duyệt. API trả 409 và 403. PM độc lập duyệt, gửi mô phỏng và nhận biên nhận. Cả 15 phép kiểm tra HTTP của lượt này khớp với dự kiến.

## Tài liệu nộp

- [Ứng dụng staging](https://f8282m6cmj.execute-api.ap-southeast-1.amazonaws.com/) và [kiểm tra HTTPS](https://f8282m6cmj.execute-api.ap-southeast-1.amazonaws.com/readyz)
- [Lượt CI kiểm thử và triển khai](https://github.com/tma-thinhle/ai-training/actions/runs/52894391474) và [cách chạy lại](reproduce.md)
- [Trace và 11 sự kiện CloudWatch đã lọc](artifacts/staging-live-evidence.json)
- [Báo cáo kiểm thử bảo mật](security.md)
- [Slide trình bày](../../presentation/index.html) và [nội dung PR](review.md)
