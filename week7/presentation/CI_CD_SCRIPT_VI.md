# Workflow trên GitHub

## Checks: kiểm tra bản mới

[Mở slide checks](index.html#release)

> “Phần checks lấy mã nguồn, kiểm tra lỗi tự động, rồi đóng gói ứng dụng và chạy thử với dữ liệu mô phỏng. Nếu đạt, GitHub lưu bản đã kiểm tra để dùng cho bước phát hành. Có lỗi thì dừng ở đây.”

## Release: cập nhật ứng dụng trên AWS

[Mở slide release](index.html#release-publish)

> “Phần release nhận lại đúng bản đã kiểm tra, kết nối AWS rồi cập nhật ứng dụng demo. Sau đó, hệ thống thử tạo báo cáo, duyệt và gửi mô phỏng. Nếu bản mới chạy lỗi, hệ thống chỉ quay về bản trước khi dữ liệu còn tương thích.”

## Thao tác khi demo

Mở [lần chạy trên GitHub](https://github.com/tma-thinhle/ai-training/actions/runs/52894391474), lần lượt chỉ vào **checks**, rồi **release**.

## Khi được hỏi thêm

**Khi nào release chạy?** Checks phải đạt. Với cấu hình hiện tại, chạy tay trên nhánh `week7` hoặc thêm `[deploy week7 staging]` vào thông điệp commit cuối để yêu cầu phát hành. Đẩy code thông thường bỏ qua các bước này. Pull request có thay đổi liên quan chỉ chạy checks.

**Chọn gì khi chạy tay?** Chọn nhánh `week7`. Khi môi trường demo đã có sẵn, bỏ chọn `publish_only` để cập nhật ứng dụng. Bật tùy chọn này thì chỉ lưu bản đóng gói trên AWS và bỏ qua cập nhật cùng chạy thử báo cáo.

**Bài chạy thử có gọi mô hình thật?** Bài kiểm tra sau cập nhật dùng dữ liệu và phản hồi mô phỏng. Phần demo báo cáo ALPHA trình bày lượt gọi mô hình thật riêng.

[Đối chiếu cấu hình workflow](../../.github/workflows/week7-serverless.yml)
