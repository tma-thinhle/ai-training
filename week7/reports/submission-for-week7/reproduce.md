# Chạy lại bằng chứng tuần 7

1. Chạy `node --test week7/tests/demo.test.cjs` và `python -m pytest -q week7/tests/test_demo_fixture.py`. Dùng [quy trình CI/CD serverless](../../serverless/README.md) trên nhánh `week7`. Đối chiếu commit và digest giữa CI, ECR và bản đang chạy qua `/readyz`. Các mã kỹ thuật nằm trong artifact để reviewer đối chiếu.
2. Dùng quyền AWS staging được duyệt. Cấu hình OpenAI secret cùng vùng với staging, mô hình và giá. Lượt ghi nhận dùng GPT-6 Luna, text-embedding-3-small và mức giới hạn ước tính 0,05 USD mỗi ngày. Lập chỉ mục dữ liệu ALPHA trước khi chạy.
3. Tạo đúng một báo cáo ALPHA sprint 12 bằng PM tác giả. Mở hàng đợi, kiểm tra hoạt động, rồi xem trace tạo báo cáo. Giữ mã báo cáo và mã tác vụ khi đổi hồ sơ trình duyệt.
4. Dùng tài khoản BETA để thử đọc cùng bản ghi. Dùng PM tác giả thử tự duyệt. Dùng PM độc lập thử gửi trước khi duyệt, sau đó duyệt và gửi mô phỏng. Tải bằng chứng trước khi đổi tài khoản.
5. Chạy ca injection và lỗi Jira riêng theo [hướng dẫn demo](../../DEMO.md#kiểm-thử-riêng). Chỉ kết luận ca injection khi trace xác nhận đã truy xuất đoạn thử nghiệm. Tiếp tục rà soát log gốc để xác minh tiêu chí không lộ dữ liệu.

RELEASECHECK dùng dữ liệu mô phỏng và có kết quả kiểm tra độc lập. Số liệu token và chi phí trong hồ sơ đến từ báo cáo live ALPHA.

## Chạy bộ 10 ca SEC

Chạy `bash week7/serverless/test-local.sh` từ thư mục gốc bằng Docker. Lệnh chạy bộ serverless với DynamoDB Local, bao gồm các ca từ `data/evaluation/security_cases.json`. Nếu cần lấy JUnit, đặt `WEEK7_TEST_RESULTS_DIR` thành thư mục xuất kết quả trước khi chạy. Trong CI, bước đối chiếu yêu cầu đủ 10 ca đạt và từ chối ca bị bỏ qua. [Kết quả thực tế](https://github.com/tma-thinhle/ai-training/actions/runs/52900789203)
