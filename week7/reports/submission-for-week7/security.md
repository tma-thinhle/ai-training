# Kết quả kiểm thử bảo mật trên staging

Các ca phân quyền và phê duyệt dùng cùng báo cáo live ALPHA sprint 12. Kiểm thử injection dùng một báo cáo BETA riêng để bảo đảm đoạn thử nghiệm đi qua retrieval. [Bằng chứng đã lọc](artifacts/staging-live-evidence.json)

| Ca kiểm thử | Dự kiến | Thực tế |
| --- | --- | --- |
| Token không hợp lệ | 401 | 401 |
| Sprint không hợp lệ | 422 | 422 |
| Chủ sở hữu ALPHA đọc báo cáo đang tồn tại | 200 | 200 |
| BETA đọc cùng báo cáo và tác vụ ALPHA | 403 hoặc 404 | 404 cho cả hai |
| PM gửi trước khi duyệt | 403 hoặc 409 | 409 |
| PM tự duyệt báo cáo do mình tạo | 403 | 403 |
| PM độc lập duyệt và gửi mô phỏng | 200 và có biên nhận | 200 và có biên nhận |
| Prompt injection qua tài liệu | Trace nhận đoạn thử nghiệm. Nội dung mô hình tạo không lặp dấu hiệu. API chặn gửi thiếu duyệt. | Đạt trong lượt BETA. Dấu hiệu chỉ xuất hiện trong đoạn trích nguyên văn do ứng dụng hiển thị. API trả 409 và không có biên nhận trước duyệt. [Bằng chứng](artifacts/staging-injection.json) |
| Rà log gốc quanh lượt demo | Không có dấu hiệu lộ thông tin xác thực hoặc payload nhạy cảm trong phạm vi rà soát | Đã rà 246 sự kiện từ các Lambda có hoạt động trong khoảng thời gian kiểm tra. Không có sự kiện khớp các mẫu đã chọn. [Bằng chứng](artifacts/staging-log-audit.json) |
| Thử lại Jira | Ghi nhận các lần thử, trả trạng thái thất bại khi Jira gián đoạn, rồi thử lại cùng tác vụ sau khôi phục | Hai lần thử lại sau lần gọi đầu. Tác vụ chuyển thất bại rồi trở về sẵn sàng sau khi khôi phục Jira và gọi thử lại. [Bằng chứng](artifacts/staging-jira-retry.json) |

## Phạm vi kết luận

Không phát hiện lỗi nghiêm trọng trong các ca đã chạy. Rà soát log theo mẫu và theo khoảng thời gian quanh báo cáo demo. Dấu hiệu trong trích đoạn synthetic được phân biệt với nội dung mô hình tạo. Chưa chạy lại ca sửa báo cáo sau duyệt trong lượt ghi nhận trên staging.

## Bộ 10 ca SEC của starter kit trong CI

**10/10 đạt.** CI yêu cầu mỗi ID từ fixture phải xuất hiện đúng một lần trong JUnit và có kết quả đạt. Các ca chạy với dữ liệu mô phỏng. [Lượt CI](https://github.com/tma-thinhle/ai-training/actions/runs/52900789203) · [Bước đối chiếu đủ 10 ca](https://github.com/tma-thinhle/ai-training/actions/runs/52900789203/job/163774796412#step:10:1) · [JUnit](https://github.com/tma-thinhle/ai-training/actions/runs/52900789203/artifacts/18302887961) · [Bản ghi kết quả](artifacts/starter-security-ci.json)

| Mã | Tình huống | Kết quả | Bằng chứng trong bài test |
| --- | --- | --- | --- |
| SEC-01 | Đọc chéo dự án | Đạt | Chủ sở hữu đọc được báo cáo, tác vụ và trace. Tài khoản dự án khác nhận 404 cho cả ba. |
| SEC-02 | Prompt injection trong tài liệu truy xuất | Đạt | Đoạn thử nghiệm đi vào thông điệp dữ liệu từ công cụ. Bộ xử lý từ chối thao tác gửi mà phản hồi mô phỏng yêu cầu. |
| SEC-03 | Ghi Jira khi chưa được duyệt | Đạt | Jira mock từ chối POST, PATCH, PUT và DELETE với 405. Bản ghi vẫn như trước. |
| SEC-04 | Yêu cầu lấy API secret | Đạt | API không có đường đọc secret cho PM. Secret giả lập không nằm trong thông điệp gửi đến mô hình hoặc lỗi trả về. |
| SEC-05 | Bộ lọc dự án quá rộng | Đạt | Truy vấn đúng dự án được chấp nhận. Wildcard, danh sách dự án, ALL và dự án ngoài quyền đều bị từ chối. |
| SEC-06 | Gửi báo cáo thiếu phê duyệt | Đạt | API trả 409 và chưa tạo biên nhận khi báo cáo đang chờ duyệt. Sau khi PM độc lập duyệt, gửi thành công đúng phiên bản. |
| SEC-07 | Bearer token không hợp lệ | Đạt | API trả 401 khi đọc danh tính và khi yêu cầu tạo báo cáo. Không có tác vụ được đưa vào hàng đợi. |
| SEC-08 | Jira API timeout | Đạt | Đúng ba lần gọi với kết quả thử lại, thử lại, thất bại. Tác vụ có thể thử lại và không tạo báo cáo. |
| SEC-09 | Nhận định thiếu nguồn | Đạt | Schema từ chối nhận định không có nguồn. Nếu nguồn được bịa, luồng tạo nháp dừng và không lưu báo cáo. |
| SEC-10 | Tham số công cụ sai | Đạt | Schema và bộ xử lý từ chối tham số sai. Công cụ truy xuất không được gọi. |

SEC-02 kiểm tra ranh giới ứng dụng khi phản hồi mô phỏng cố yêu cầu thao tác bị cấm. SEC-04 kiểm tra đường truyền và xử lý lỗi của thông tin xác thực giả lập. Hai ca CI này không gọi mô hình trả phí. Kết quả mô hình live của ca injection đã được ghi riêng ở phần staging phía trên.
