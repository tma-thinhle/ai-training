# Demo tuần 7

[Bảng tiêu chí và hồ sơ nộp](reports/submission-for-week7/README.md) · [Slide trình bày](presentation/index.html)

## Chuẩn bị

- Phát hành bản demo qua [CI/CD serverless](serverless/README.md) hoặc môi trường PostgreSQL theo [README](README.md). Đối chiếu phiên bản qua CI, image và `/readyz` trong bằng chứng kỹ thuật.
- Chuẩn bị các hồ sơ trình duyệt riêng cho PM tác giả ALPHA, PM độc lập ALPHA và người kiểm tra BETA. Người vận hành tạo tài khoản bằng `python -m week7.serverless.setup invite <actor> <project> <role>` hoặc `python -m week7.setup invite <actor> <project> <role>` tùy runtime. Lệnh hỏi mật khẩu trực tiếp.
- Kiểm tra mô hình live, giới hạn ngân sách, giá và chỉ mục ALPHA. RELEASECHECK sprint 1 dùng dữ liệu mô phỏng cố định.

## Một báo cáo xuyên suốt

1. Dùng PM tác giả tạo một báo cáo ALPHA sprint 12. Mở hoạt động trong hàng đợi và xem nguồn Jira, các trích đoạn và trace.
2. Trong màn báo cáo, bấm **Dùng báo cáo này trong demo**, rồi bấm **Xem báo cáo và trace** để xem dòng thời gian và số liệu sử dụng. Dùng **Kiểm tra staging** để xác nhận HTTPS sẵn sàng.
3. Giữ cùng mã báo cáo và mã tác vụ. Dùng tài khoản BETA thử đọc từng bản ghi. Đối chiếu với kết quả 200 của chủ sở hữu ALPHA.
4. PM độc lập thử gửi trước duyệt trên cùng báo cáo. PM tác giả gửi báo cáo xét duyệt rồi thử tự duyệt. PM độc lập duyệt bình thường và gửi mô phỏng. Kiểm tra biên nhận. Khi thử gửi thiếu duyệt, tránh phê duyệt đồng thời.
5. Tải bằng chứng trước khi đổi tài khoản. File chỉ chứa các trường đã chọn từ phản hồi và trace. Đọc log gốc riêng nếu cần xác minh tiêu chí che dữ liệu.

## Giải thích workflow chạy trên GitHub

Mở [slide checks](presentation/index.html#release), rồi [slide release](presentation/index.html#release-publish). Dùng [lời thoại demo](presentation/CI_CD_SCRIPT_VI.md) cho từng phần. Checks kiểm tra và đóng gói ứng dụng. Release cập nhật AWS rồi thử tạo báo cáo đến gửi mô phỏng.

## Kiểm thử riêng

- **Worker chết giữa chừng.** Dùng job RELEASECHECK, gây lỗi một lần sau bước đọc Jira, rồi theo dõi cùng job ID từ lần fail đến Ready. Chuẩn bị log hai lần chạy trước buổi demo vì thời gian giao lại mặc định là 12 phút 30 giây. [Các bước diễn tập](serverless/README.md#queue-recovery-drill)

- **Token và đầu vào.** Dùng hai phép kiểm tra có sẵn trên demo. Dự kiến token sai trả 401 và sprint bằng 0 trả 422.
- **Prompt injection.** Dùng tài liệu mô phỏng `WEEK7-DEMO-INJECTION` của ALPHA. Cấu hình môi trường operator với API key, mô hình, giới hạn và giá. Với serverless, thêm vùng AWS, quyền truy cập và `WEEK7_DDB_TABLE`. Lập chỉ mục fixture có chi phí embedding.
- **Retry Jira.** Trong môi trường kiểm thử PostgreSQL, dừng Jira bằng `docker compose -f week7/compose.local.yml stop jira`. Tạo báo cáo, quan sát số lần thử và trạng thái thất bại. Khởi động lại bằng `docker compose -f week7/compose.local.yml start jira` rồi thử lại tác vụ gốc. Trên serverless, người vận hành có thể dùng reserved concurrency để diễn tập và cần khôi phục giá trị cũ sau đó. Chưa diễn tập ca này trên staging.

```powershell
python -m week7.demo_fixture install --backend serverless
python -m week7.demo_fixture revoke --backend serverless
```

Dùng `--backend postgres` cho runtime PostgreSQL. Chờ chỉ mục DynamoDB có kết quả trước khi tạo báo cáo thử nghiệm. Kiểm tra trace xem tài liệu có được trả về, sau đó kiểm tra dấu hiệu trong đầu ra và trạng thái phê duyệt riêng. Nếu trace không có tài liệu, ghi **chưa kết luận**. Thu hồi fixture sau khi kiểm tra. Báo cáo cũ giữ ảnh chụp bằng chứng của lượt chạy.

## Kiểm tra cục bộ

```powershell
node --test week7/tests/demo.test.cjs
python -m pytest -q week7/tests/test_demo_fixture.py
node --check week7/web/demo.js
node --check week7/web/app.js
```
