# Chạy Week 6 trên desktop ở nhà

## Khởi động hằng ngày

Chạy hai dòng sau trong PowerShell để khởi động PostgreSQL trong Ubuntu WSL và kiểm tra cluster. Kết quả mong đợi là `16 main 5432 online`. Database của app là `week6_kit`.

```powershell
wsl -d Ubuntu-24.04 -- sudo service postgresql start
wsl -d Ubuntu-24.04 -- pg_lsclusters
```

Kiểm tra Jira mock và API trước khi mở thêm terminal. Nếu một endpoint trả dữ liệu, dùng dịch vụ đang chạy và bỏ qua lệnh khởi động tương ứng. `WinError 10048` khi chạy Uvicorn nghĩa là cổng đang được tiến trình khác sử dụng.

```powershell
Invoke-RestMethod 'http://127.0.0.1:8001/projects/ALPHA' -Headers @{ 'X-Allowed-Project' = 'ALPHA' } -TimeoutSec 3
Invoke-RestMethod 'http://127.0.0.1:8007/api/today' -TimeoutSec 3
```

Mở terminal PowerShell riêng cho từng dịch vụ cần khởi động. Nếu worker đang chạy và hiển thị `Waiting for report jobs`, tiếp tục dùng worker đó.

```powershell
# Terminal 1 · Jira mock
Set-Location 'C:\Users\bvha\Desktop\AI_Engineering_Fast_Track_v12_Starter_Kit'
.\.venv\Scripts\python.exe -B -m uvicorn app.mock_jira:app --host 127.0.0.1 --port 8001
```

```powershell
# Terminal 2 · API và giao diện
Set-Location 'C:\Users\bvha\Desktop\AI_Engineering_Fast_Track_v12_Starter_Kit'
.\.venv\Scripts\python.exe -B -m uvicorn week6.api:app --host 127.0.0.1 --port 8007
```

```powershell
# Terminal 3 · Worker
Set-Location 'C:\Users\bvha\Desktop\AI_Engineering_Fast_Track_v12_Starter_Kit'
.\.venv\Scripts\python.exe -B -m week6.worker
```

Mở [Weekly reports](http://127.0.0.1:8007/). Chọn **ALPHA member**, bật **Authorize**, dùng **Sprint 12** và bấm **Generate draft**. Trong **Queue**, mở báo cáo khi job chuyển sang **Ready**. Gửi draft cho PM review, chuyển sang **ALPHA PM**, mở đúng báo cáo, bấm **Approve**, rồi **Simulate send** để kiểm tra trạng thái **Sent** và receipt.

## Thiết lập lần đầu

Các lệnh dưới đây dùng khi tạo lại môi trường hoặc database mới. Với database đã ingest và index trên desktop này, dùng phần khởi động hằng ngày.

Vào Ubuntu từ PowerShell bằng `wsl -d Ubuntu-24.04`. Nếu Ubuntu chưa có PostgreSQL 16 và pgvector, cài hai gói sau.

```bash
sudo apt update
sudo apt install -y postgresql-16 postgresql-16-pgvector
```

Trong Ubuntu, mở `psql` bằng tài khoản quản trị PostgreSQL.

```bash
sudo service postgresql start
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d postgres
```

Chạy khối sau trong `psql` khi role `week6_app` và database `week6_kit` chưa tồn tại. `\password` sẽ hỏi mật khẩu cho role mới.

```sql
CREATE ROLE week6_app LOGIN;
\password week6_app
CREATE DATABASE week6_kit OWNER week6_app;
\connect week6_kit
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
\quit
```

Thêm hoặc cập nhật các biến sau trong `.env` ở thư mục gốc của repo. Dùng OpenAI API key hợp lệ và model mà tài khoản có quyền sử dụng. Trong URL database, mã hóa riêng phần mật khẩu nếu chứa ký tự đặc biệt, ví dụ `@` thành `%40`, `#` thành `%23` và `%` thành `%25`.

```dotenv
WEEK6_DATABASE_URL=postgresql://week6_app:MAT_KHAU_DA_URL_ENCODE@127.0.0.1:5432/week6_kit
OPENAI_API_KEY=OPENAI_API_KEY_CUA_BAN
WEEK6_ENABLE_MODEL_CALLS=1
WEEK6_MODEL=gpt-6-luna
WEEK6_MAX_REQUESTS=7
WEEK6_MAX_INPUT_TOKENS=30000
WEEK6_MAX_OUTPUT_TOKENS=4000
```

Từ PowerShell, tạo `.venv` và cài dependencies nếu chưa có.

```powershell
Set-Location 'C:\Users\bvha\Desktop\AI_Engineering_Fast_Track_v12_Starter_Kit'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r week6/requirements.txt
```

Tạo bảng, nạp user demo và tài liệu, rồi gọi OpenAI để tạo embeddings cho các chunk còn thiếu.

```powershell
.\.venv\Scripts\python.exe -B -m week6.setup init
.\.venv\Scripts\python.exe -B -m week6.setup seed
.\.venv\Scripts\python.exe -B -m week6.setup index
```

Có thể kiểm tra dữ liệu từ Ubuntu. Corpus hiện tại có 15 tài liệu, 15 chunk và 15 embeddings sau khi index thành công.

```bash
psql -X -h 127.0.0.1 -p 5432 -U week6_app -d week6_kit -W \
  -c 'SELECT count(*) AS documents FROM week6.documents;' \
  -c 'SELECT count(*) AS chunks, count(embedding) AS embedded FROM week6.chunks;'
```

## Giả lập lỗi

Chọn **ALPHA member**, dùng **Sprint 12**, rồi mở **Demo cases** trong **New report**. Mỗi nút mở **Activity** trong **Queue**. Có thể mở lại **Activity** từ dòng job để kiểm tra retry và kết quả từng batch.

- **Jira recovers after retry** làm lần đọc Jira đầu tiên timeout. Lần hai thành công và draft cho phép gửi review.
- **Jira stays unavailable** làm cả ba lần đọc Jira timeout. App lưu partial draft có trích dẫn tài liệu và chặn gửi review.
- **Document search partially fails** làm batch 2 timeout. App giữ trích dẫn từ batch 1 trong partial draft và chặn gửi review.

Các job giả lập dùng phản hồi model dựng sẵn. **Generate again** tạo job live cho cùng project và sprint.

## Dừng dịch vụ

Nhấn `Ctrl+C` ở mỗi terminal đang chạy Jira, API và worker. Khi cần dừng PostgreSQL, chạy từ PowerShell.

```powershell
wsl -d Ubuntu-24.04 -- sudo service postgresql stop
```
