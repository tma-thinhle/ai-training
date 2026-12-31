# Ghi chú trình bày tuần 7

## Tiêu chí đã đạt

- Mở bằng các dấu tick xanh. Chuyển sang demo một báo cáo ngay sau khi tóm tắt kết quả.
- Hồ sơ ghi lại lượt CI/CD của bản trước khi chuyển sang SQS. Khi trình bày kết quả SQS, dùng job ID và log của lượt diễn tập SQS. [Bằng chứng triển khai đã ghi nhận](../reports/submission-for-week7/artifacts/staging-release-verification.json)
- Ca retry dùng báo cáo tổng hợp riêng. Jira thất bại sau ba lần gọi, sau đó cùng tác vụ hoàn tất khi Jira được khôi phục và thử lại.
- Ca prompt injection dùng một báo cáo BETA riêng. Trace xác nhận đã truy xuất đoạn thử nghiệm. Dấu hiệu xuất hiện trong trích dẫn nguyên văn, không xuất hiện trong phần mô hình tạo. API chặn gửi trước khi duyệt.
- Đã rà 246 sự kiện log gốc quanh lượt demo theo các mẫu trong [báo cáo bảo mật](../reports/submission-for-week7/security.md). Phát biểu kết quả trong phạm vi các ca đã kiểm tra.

## Một báo cáo từ tạo đến gửi mô phỏng

1. Với PM tác giả ALPHA, tạo báo cáo sprint 12, mở hàng đợi và theo dõi đến lúc sẵn sàng. Mở một nguồn Jira và một trích đoạn tài liệu để minh họa nguồn báo cáo.
2. Nhấn **Dùng báo cáo này trong demo** rồi **Xem báo cáo và trace**. Nêu số đo của lượt ghi nhận. Chi phí ước tính cho báo cáo chưa tính lập chỉ mục.
3. Dùng mã của cùng báo cáo và tác vụ trong hồ sơ trình duyệt BETA. Đối chiếu với lần mở thành công ở ALPHA.
4. Với PM độc lập, thử gửi trước duyệt. Với PM tác giả, gửi xét duyệt rồi thử tự duyệt. Trở về PM độc lập để duyệt, gửi mô phỏng và mở biên nhận. Khi trình bày lại kết quả đã ghi nhận, dùng [bằng chứng lượt chạy](../reports/submission-for-week7/artifacts/staging-live-evidence.json). Khi chạy trực tiếp, tạo một bản nháp mới và giữ cùng bản ghi đến hết.

## Kiến trúc AWS

- App Lambda ghi yêu cầu vào DynamoDB, trả job ID và để browser theo dõi tiến độ. API vẫn phản hồi khi worker tạm dừng.
- DynamoDB Streams báo cho dispatch Lambda khi có job mới. Dispatch chuyển job ID vào SQS. SQS kích hoạt worker, mỗi lần giao một message. Worker giữ lease trong lúc xử lý và lưu report cùng trạng thái cuối trong một transaction.
- CloudWatch theo dõi tuổi message SQS, độ trễ stream và lỗi dispatch. Job hết lượt thử đi vào DLQ, UI báo thất bại và SNS gửi cảnh báo.

## Workflow trên GitHub gồm những bước gì?

Dùng [lời thoại demo](CI_CD_SCRIPT_VI.md) theo hai slide:

- [Checks](index.html#release): lấy mã nguồn, kiểm tra lỗi, đóng gói và chạy thử. Có lỗi thì dừng.
- [Release](index.html#release-publish): nhận bản đã kiểm tra, cập nhật AWS rồi thử tạo báo cáo đến gửi mô phỏng. Chỉ quay về bản trước khi dữ liệu còn tương thích.

Trên GitHub, mở lần lượt hai phần **checks** và **release** để đối chiếu. Lượt CI/CD đã ghi nhận thuộc bản trước khi chuyển sang SQS.

## Cảnh báo và khôi phục

**Worker chết giữa chừng.** Diễn tập bằng job RELEASECHECK. Tạm dừng trigger để tạo job và đặt lỗi chỉ cho job đó, rồi bật trigger. So sánh log lỗi sau bước Jira với lần SQS giao lại cùng job ID. Mở report để xác nhận một kết quả được lưu. Diễn tập trước buổi trình bày vì cấu hình mặc định chờ khoảng 12 phút 30 giây giữa hai lần giao. [Lệnh diễn tập](../serverless/README.md#queue-recovery-drill)

**Hàng đợi bị kẹt.** Tạm dừng trigger SQS, tạo job rồi xem CloudWatch báo tuổi message. Bật trigger lại và xác nhận riêng hai tín hiệu là job gốc đến Ready và alarm trở về OK.

**Release lỗi sau đổi dữ liệu.** Controller tự rollback khi data format khớp, commit cũ hợp lệ và năm Lambda trước đó cùng digest. Sau khi khôi phục, controller chạy lại HTTPS release check. Nếu điều kiện không rõ, controller dừng để operator kiểm tra DynamoDB. Khi app cũ không đọc được định dạng mới, phát hành bản sửa tương thích. Mở lại approval cũ và theo dõi chính job đã chờ để xác nhận dữ liệu vẫn dùng được.
