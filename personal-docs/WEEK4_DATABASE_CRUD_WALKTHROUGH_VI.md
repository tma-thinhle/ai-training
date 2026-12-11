# Week 4 — Thiết kế database và CRUD documents, đi từng record

Ngày ghi chú: 2026-12-11.

Mục tiêu: hiểu và tự trả lời được câu hỏi:

> Em design DB như thế nào để phục vụ ingest thêm data/CRUD documents? Nó có effective không? Nó chỉ xóa/chỉnh sửa record cần thiết hay sao?

Ghi chú bám vào code **Week 4**, không trộn với schema Week 3. Dữ liệu trong ví dụ là dữ liệu minh họa, không phải bản dump database đang chạy. Các phần chưa implement được ghi rõ.

## 1. Ba thứ khác nhau: document, chunk, embedding

Giả sử `DOC-1` có nội dung:

```text
A

B

C

D

E

```

- **Document**: toàn bộ tài liệu trên.
- **Chunk**: một phần được cắt từ document, ví dụ `"B\n\n"`.
- **Embedding**: vector biểu diễn nội dung chunk để tìm kiếm.

| Câu hỏi | Bảng chịu trách nhiệm |
| --- | --- |
| Tài liệu đầy đủ là gì, thuộc project nào? | `documents` |
| Đoạn này xuất hiện ở đâu trong tài liệu? | `document_chunks` |
| Nội dung đoạn này có vector nào? | `embeddings` |

Một đoạn text có thể xuất hiện nhiều lần. **Mỗi lần xuất hiện cần một chunk record riêng, nhưng có thể dùng chung embedding.**

## 2. Schema có 7 bảng

```mermaid
erDiagram
    app_users ||--o{ access_tokens : "có phiên đăng nhập"
    app_users ||--o{ project_memberships : "có quyền đọc"
    projects ||--o{ project_memberships : "có thành viên"
    projects ||--o{ documents : "chứa"
    documents ||--o{ document_chunks : "chứa"
    embeddings ||--o{ document_chunks : "được dùng bởi"
```

| Bảng | Lưu gì? | Vì sao tách riêng? |
| --- | --- | --- |
| `app_users` | Tài khoản và trạng thái hoạt động | Quản lý người dùng |
| `access_tokens` | Hash token, thời hạn và trạng thái thu hồi | Một user có nhiều phiên đăng nhập |
| `projects` | Các project | Gom tài liệu và làm phạm vi quyền truy cập |
| `project_memberships` | User được đọc project nào | Quan hệ nhiều user với nhiều project |
| `documents` | Body đầy đủ, metadata, hash và version | Quản lý tài liệu gốc |
| `document_chunks` | Các lần xuất hiện của chunk và vị trí trong body | Quản lý thứ tự, nguồn và identity của từng occurrence |
| `embeddings` | Text chính xác và vector của text đó | Cache vector dùng lại giữa nhiều occurrences/documents |

Ví dụ: `linh` thuộc project `ALPHA`; `ALPHA` có `DOC-1`; `DOC-1` có 5 chunks. Một chunk có thể dùng chung embedding với chunk ở document khác nếu text giống hoàn toàn.

## 3. Thiết kế key

PK = primary key, định danh duy nhất một record. FK = foreign key, liên kết sang record ở bảng khác.

| Bảng | Primary key | Foreign key |
| --- | --- | --- |
| `app_users` | `user_id` | — |
| `access_tokens` | `token_hash` | `user_id → app_users` |
| `projects` | `project_id` | — |
| `project_memberships` | Cặp `(user_id, project_id)` | Sang users và projects |
| `documents` | `doc_id` | `project_id → projects` |
| `document_chunks` | `chunk_id`, UUID | `doc_id → documents`; `text_hash → embeddings` |
| `embeddings` | `text_hash` | — |

`document_chunks` còn có `UNIQUE(doc_id, position)`: một document không có hai chunks cùng vị trí. Hai documents khác nhau có thể cùng có `position=0`.

### Vì sao chọn các key này?

- **`doc_id` ổn định**: đổi title/body vẫn nhận diện được tài liệu cũ. Đổi `doc_id` sẽ được xem như tài liệu khác; tài liệu cũ không tự bị xóa.
- **`chunk_id` là UUID cho một occurrence**: hai đoạn giống nhau ở hai chỗ vẫn cần hai IDs.
- **Không dùng position làm identity**: chuyển đoạn lên đầu chỉ nên đổi vị trí, không cần mất ID.
- **Không dùng text hash làm chunk PK**: nếu document có hai đoạn A giống nhau thì chúng có cùng hash nhưng là hai occurrences.
- **`text_hash` làm embedding PK**: tra vector bằng nội dung, tránh lưu nhiều vectors cho cùng text trong cache hiện tại.
- **`version` không phải PK**: nó là số đếm cập nhật để phát hiện xung đột, không phải bảng lưu lịch sử.

Trong code hiện tại, `doc_id` duy nhất trên toàn bảng. `ALPHA` và `BETA` không thể cùng có `doc_id="DOC-1"`.

## 4. Quy ước dữ liệu minh họa

```text
body_v1 = "A\n\nB\n\nC\n\nD\n\nE\n\n"

hA = SHA256("A\n\n")
hB = SHA256("B\n\n")
hC = SHA256("C\n\n")
hD = SHA256("D\n\n")
hE = SHA256("E\n\n")

H1 = SHA256(body_v1)
K  = hash cấu hình chunking
T1 = hash của token minh họa
```

Trong DB, hash là chuỗi hex đầy đủ 64 ký tự; các tên trên chỉ giúp đọc bảng dễ hơn. Hash tính trên text UTF-8 chính xác, không trim hay normalize. Khoảng trắng và xuống dòng cũng ảnh hưởng hash.

```text
c01 = 00000000-0000-0000-0000-000000000001
c02 = 00000000-0000-0000-0000-000000000002
...
```

Đây là UUID minh họa; code thật sinh UUID mới, không đánh số tuần tự.

Vector giả để giải thích cách lưu:

```text
VA = [1, 0, 0, 0, 0, ...]
VB = [0, 1, 0, 0, 0, ...]
VC = [0, 0, 1, 0, 0, ...]
VD = [0, 0, 0, 1, 0, ...]
VE = [0, 0, 0, 0, 1, ...]
```

Mỗi vector có đủ 1536 số; phần còn lại là 0. Các vectors này không biểu diễn ý nghĩa thật của text.

**Cấu hình ví dụ: `max_tokens=3`.** Đã kiểm tra bằng hàm chunking hiện tại để tài liệu trên cho đúng 5 chunks. Mặc định ứng dụng là 500 tokens; với mặc định đó, tài liệu ngắn này được gom vào một chunk. Cấu hình dùng paragraph-first, không overlap.

## 5. Toàn bộ dữ liệu ở 7 bảng sau lần ingest đầu

Giả sử project và tài khoản đã được tạo trước. Ingest documents không tự tạo tài khoản hay cấp quyền.

### `app_users`

| user_id — PK | is_active | password_hash |
| --- | --- | --- |
| linh | true | NULL |

`NULL` minh họa tài khoản chưa đặt password; schema hiện tại cho phép trường hợp này.

### `access_tokens`

| token_hash — PK | user_id — FK | created_at | expires_at | revoked_at |
| --- | --- | --- | --- | --- |
| T1 | linh | 2026-12-11 09:00+07 | 2026-12-11 15:00+07 | NULL |

DB lưu hash token, không lưu token gốc.

### `projects`

| project_id — PK |
| --- |
| ALPHA |

### `project_memberships`

| user_id — PK, FK | project_id — PK, FK |
| --- | --- |
| linh | ALPHA |

Record này cấp quyền đọc project, **không cấp quyền ingest hay xóa tài liệu**. Ghi dữ liệu hiện đi qua thao tác ingest do operator được tin cậy thực hiện.

### `documents`

| doc_id — PK | project_id — FK | title | source | body | content_hash | chunking_hash | version |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DOC-1 | ALPHA | Demo document | data/week4/example.json | `A\n\nB\n\nC\n\nD\n\nE\n\n` | H1 | K | 1 |

`source` là nhãn đường dẫn file nguồn. Body đầy đủ được lưu trong DB.

### `embeddings`

| text_hash — PK | text | embedding |
| --- | --- | --- |
| hA | `"A\n\n"` | VA |
| hB | `"B\n\n"` | VB |
| hC | `"C\n\n"` | VC |
| hD | `"D\n\n"` | VD |
| hE | `"E\n\n"` | VE |

### `document_chunks`

| chunk_id — PK | doc_id — FK | position | start_char | end_char | text_hash — FK |
| --- | --- | ---: | ---: | ---: | --- |
| c01 | DOC-1 | 0 | 0 | 3 | hA |
| c02 | DOC-1 | 1 | 3 | 6 | hB |
| c03 | DOC-1 | 2 | 6 | 9 | hC |
| c04 | DOC-1 | 3 | 9 | 12 | hD |
| c05 | DOC-1 | 4 | 12 | 15 | hE |

`start_char` tính từ 0, bao gồm ký tự bắt đầu. `end_char` không bao gồm ký tự kết thúc. Đây là vị trí ký tự Python, không phải vị trí byte.

```python
body_v1[3:6] == "B\n\n"
```

```text
DOC-1
  ├─ c01, position 0 → hA → text A và vector VA
  ├─ c02, position 1 → hB → text B và vector VB
  ├─ c03, position 2 → hC → text C và vector VC
  ├─ c04, position 3 → hD → text D và vector VD
  └─ c05, position 4 → hE → text E và vector VE
```

## 6. CREATE — ingest lần đầu

Giả sử chưa có document và cache chưa có các text trên:

```mermaid
flowchart TD
    A[Đọc DOC-1 từ JSON] --> B[Kiểm tra dữ liệu và project]
    B --> C[Đọc DB: DOC-1 chưa tồn tại]
    C --> D[Chia body thành 5 chunks]
    D --> E[Sinh 5 chunk IDs]
    E --> F[Tìm 5 text_hash trong embeddings]
    F --> G[Tìm cache file nếu được cấu hình]
    G --> H[Tạo vectors cho text vẫn còn thiếu]
    H --> I[Mở transaction lưu]
    I --> J[Insert document, embeddings và chunks]
    J --> K[Commit]
```

Nếu DB cache và cache file đều không có:

| Bảng | Record thêm |
| --- | ---: |
| `documents` | 1 |
| `document_chunks` | 5 |
| `embeddings` | 5 |
| Bốn bảng tài khoản/quyền | 0 |

5 vectors không có nghĩa là 5 API calls. Code có thể gửi nhiều texts trong một batch.

Provider call diễn ra trước transaction lưu, để không giữ transaction chờ model. Nếu thiếu vectors mà chưa bật provider/budget phù hợp, ingest dừng, không âm thầm gọi model.

## 7. UPDATE — sửa, chuyển, xóa và thêm đoạn trong cùng một lần

### 7.1. Thay đổi đầu vào

```text
Trước: A → B → C → D → E
Sau:   A → C → B2 → E → A
```

- Chuyển C lên trước.
- Sửa B thành B2.
- Bỏ D.
- Thêm một bản sao A ở cuối.

```text
body_v2 = "A\n\nC\n\nB2\n\nE\n\nA\n\n"
H2 = SHA256(body_v2)
hB2 = SHA256("B2\n\n")
```

### 7.2. Đọc snapshot hiện tại

```text
DOC-1, version=1
Chunks: c01, c02, c03, c04, c05
```

Snapshot đọc document và chunks nhất quán. Code kiểm tra body hash, text hash và các source slices, không chỉ tin rằng FK tồn tại là dữ liệu đã đúng.

### 7.3. Chia lại toàn bộ body mới

| position mới | text | start_char | end_char |
| ---: | --- | ---: | ---: |
| 0 | `"A\n\n"` | 0 | 3 |
| 1 | `"C\n\n"` | 3 | 6 |
| 2 | `"B2\n\n"` | 6 | 10 |
| 3 | `"E\n\n"` | 10 | 13 |
| 4 | `"A\n\n"` | 13 | 16 |

### 7.4. Match với occurrences cũ bằng hash và exact text

| Chunk mới | Occurrence cũ còn dùng được? | Quyết định |
| --- | --- | --- |
| A đầu tiên | Có c01 | Giữ c01 |
| C | Có c03 | Giữ c03, đổi vị trí |
| B2 | Không | Sinh c06 |
| E | Có c05 | Giữ c05, đổi vị trí |
| A cuối cùng | c01 đã được dùng | Sinh c07 |

Occurrences cũ không còn dùng:

```text
c02 chứa B → xóa
c04 chứa D → xóa
```

Một ID không đại diện cho hai occurrences. Nếu có nhiều bản sao giống nhau, thuật toán ghép bản cũ đầu tiên với bản mới đầu tiên theo thứ tự; nó không suy đoán ý định di chuyển của người dùng.

### 7.5. Tra cache embedding

```text
A  → có hA → dùng VA
C  → có hC → dùng VC
B2 → thiếu hB2 → tạo VB2
E  → có hE → dùng VE
A  → dùng lại VA
```

**Hai chunk records mới, nhưng chỉ một vector mới.** Chunk mới nghĩa là occurrence mới; vector mới nghĩa là nội dung chưa được cache.

### 7.6. Lưu thay đổi

| Thao tác | Records |
| --- | --- |
| Update document | DOC-1: body, hash, metadata; version 1 → 2 |
| Delete chunk | c02, c04 |
| Update position/offset | c03, c05 |
| Insert chunk | c06, c07 |
| Insert embedding | hB2 |
| Giữ nguyên chunk | c01 |
| Giữ nguyên embeddings | hA, hB, hC, hD, hE |

Code không đổi text của c02 thành B2. Nó bỏ occurrence cũ c02 và tạo occurrence mới c06.

## 8. Dữ liệu sau update

### `documents`

| doc_id | project_id | title | source | body | content_hash | chunking_hash | version |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| DOC-1 | ALPHA | Demo document | data/week4/example.json | `A\n\nC\n\nB2\n\nE\n\nA\n\n` | H2 | K | 2 |

### `document_chunks`

| chunk_id | doc_id | position | start_char | end_char | text_hash |
| --- | --- | ---: | ---: | ---: | --- |
| c01 | DOC-1 | 0 | 0 | 3 | hA |
| c03 | DOC-1 | 1 | 3 | 6 | hC |
| c06 | DOC-1 | 2 | 6 | 10 | hB2 |
| c05 | DOC-1 | 3 | 10 | 13 | hE |
| c07 | DOC-1 | 4 | 13 | 16 | hA |

### `embeddings`

| text_hash | text | embedding |
| --- | --- | --- |
| hA | `"A\n\n"` | VA |
| hB | `"B\n\n"` | VB |
| hC | `"C\n\n"` | VC |
| hD | `"D\n\n"` | VD |
| hE | `"E\n\n"` | VE |
| hB2 | `"B2\n\n"` | VB2 |

Bốn bảng tài khoản/quyền giữ nguyên như mục 5.

### Vì sao B và D vẫn còn trong cache?

Document khác có thể đang dùng chúng; lần ingest sau cũng có thể cần lại. Code chưa tự dọn vectors không còn được tham chiếu.

Search DOC-1 không trả B và D chỉ vì chúng còn trong cache. Search đi qua các chunks hiện tại, mà c02 và c04 đã bị xóa.

## 9. READ — đọc document và đọc chunks

### Đọc cả document

```text
Kiểm tra quyền project → tìm DOC-1 trong documents → lấy body đầy đủ
```

Không cần ghép chunks để dựng lại body vì body gốc đã được lưu.

### Đọc chunks để tìm kiếm/trích dẫn

```text
documents → document_chunks theo doc_id → embeddings theo text_hash
```

Ví dụ:

```text
c07
  → doc_id=DOC-1
  → position=4
  → body_v2[13:16] = "A\n\n"
  → text_hash=hA
  → text="A\n\n", vector=VA
```

c01 và c07 cùng dùng hA nhưng có vị trí khác nhau. Identity của occurrence giúp gắn đoạn trích về đúng nguồn.

SQL search hiện tại giới hạn project và kiểm tra membership trước khi lấy top-k, không lấy top-k toàn hệ thống rồi mới lọc bằng Python. Cache embeddings dùng chung không tự cấp quyền đọc tài liệu.

## 10. DELETE — xóa đoạn khác với xóa document

### Xóa một đoạn khỏi document

Cách đã implement: sửa body rồi ingest lại.

```text
Trước: A → B → C → D → E
Sau:   A → B → C → E
```

Hệ thống:

- Update body, hash và version của document.
- Xóa occurrence của D.
- Update position/offset của E.
- Giữ embeddings cũ.
- Không cần tạo vector mới nếu các text còn lại giữ nguyên sau chunking.

Không nên chỉ DELETE chunk D rồi để body vẫn chứa D. Document và chunks sẽ không khớp; bước kiểm tra snapshot có thể từ chối dữ liệu.

### Xóa cả document

Schema định nghĩa:

```text
documents → ON DELETE CASCADE → document_chunks
```

Nếu xóa DOC-1:

| Bảng | Kết quả |
| --- | --- |
| `documents` | Xóa DOC-1 |
| `document_chunks` | Tự xóa tất cả occurrences thuộc DOC-1 |
| `embeddings` | Giữ cache |
| Documents khác | Giữ nguyên |
| Users, tokens, projects, memberships | Giữ nguyên |

FK từ chunks sang embeddings dùng `ON DELETE RESTRICT`: không được xóa embedding vẫn đang được chunk tham chiếu.

**Chưa có API/CLI xóa document.** Hành vi trên là quy tắc schema khi SQL xóa document được thực hiện. Để hoàn thiện chức năng, cần thao tác xóa có kiểm tra quyền ghi và version.

Xóa document khỏi JSON rồi ingest lại **không tự xóa document cũ trong DB**. Ingest hiện không phải cơ chế đồng bộ toàn bộ DB theo file.

## 11. Ingest lại và sửa metadata

### Ingest lại y nguyên

Code so sánh body hash, title, source và cấu hình chunking. Nếu tất cả giữ nguyên ở snapshot đã đọc:

```text
Không chia lại chunks
Không ghi DB
Không tạo embedding
Trả status=unchanged
```

Việc skip phản ánh trạng thái tại lúc đọc, không khóa document khỏi các thay đổi xảy ra sau đó.

### Chỉ đổi title

```text
"Demo document" → "Release document"
```

Body và cấu hình chunking giữ nguyên:

| Phần | Thay đổi |
| --- | --- |
| `documents` | 1 UPDATE, tăng version |
| `document_chunks` | 0 ghi thay đổi |
| `embeddings` | 0 ghi thay đổi |
| Provider calls | 0 |

Pipeline hiện vẫn đi qua bước chunking/tra cache khi metadata thay đổi. Không ghi chunks không đồng nghĩa không có xử lý hay đọc DB.

## 12. Cache embedding hoạt động thế nào?

Thứ tự tái sử dụng:

```text
Text của các chunks
    → gộp các text giống nhau
    → tra DB embeddings theo text_hash
    → tra saved cache file nếu có cấu hình
    → gọi model cho text vẫn còn thiếu
```

DB cache hiện cố định:

```text
model = text-embedding-3-small
dimensions = 1536
key = SHA256(exact text)
```

Code kiểm tra cả text chính xác và vector hợp lệ. Lỗi đọc cache không bị xem như cache miss để tự tạo lại toàn bộ vectors.

Adapter cache file dùng fingerprint có text, model và dimensions; kiểm tra thêm project metadata. Đây khác với PK trong DB chỉ có text hash. Đổi model cần xử lý cache rõ ràng; schema hiện chưa hỗ trợ nhiều models dùng chung bảng cache một cách an toàn.

Ví dụ thêm DOC-2 cũng chỉ chứa `"A\n\n"`:

| Bảng | Thêm |
| --- | ---: |
| `documents` | 1 record |
| `document_chunks` | 1 occurrence với UUID mới |
| `embeddings` | 0, vì hA đã tồn tại |

Exact text khác nhau sẽ có cache key khác nhau, dù nghĩa giống nhau. Thêm một khoảng trắng cũng có thể khiến cache miss.

## 13. Key và index giúp CRUD thế nào?

| Key/index hiện tại | Mục đích |
| --- | --- |
| PK `documents(doc_id)` | Tìm document cần sửa |
| `documents(project_id)` | Tìm documents theo project |
| PK `document_chunks(chunk_id)` | Tác động một occurrence cụ thể |
| UNIQUE `(doc_id, position)` | Tìm chunks theo document và giữ thứ tự không trùng |
| PK `embeddings(text_hash)` | Tra cache, ngăn lưu trùng hash |
| `document_chunks(text_hash)` | Tìm occurrences tham chiếu embedding |
| PK memberships `(user_id, project_id)` | Tra quyền đọc theo user/project |

Ví dụ SQL xóa các chunks cũ:

```sql
DELETE FROM week4.document_chunks
WHERE doc_id = %s
  AND chunk_id = ANY(%s);
```

Điều kiện doc_id giới hạn thao tác trong document đang sửa. Key và FK đảm bảo identity/liên kết; chúng không thay thế việc kiểm tra quyền.

Index cũng tốn dung lượng và công ghi khi CRUD, nên không phải càng nhiều càng tốt. Week 4 hiện search bằng exact cosine, chưa có vector index trong schema này.

## 14. Transaction và version bảo vệ dữ liệu

### Version tránh ghi đè cập nhật khác

Hai jobs cùng đọc version 1:

```text
Job A lưu trước:
UPDATE ... WHERE doc_id='DOC-1' AND project_id='ALPHA' AND version=1
→ thành công, version lên 2

Job B lưu sau với expected_version=1:
→ không update được record
→ báo conflict, không ghi đè Job A
```

Code không tự retry hoặc âm thầm lập lại kế hoạch sau conflict.

### Transaction tránh lưu nửa chừng

```text
Update/insert document
Insert vectors còn thiếu
Delete/update/insert chunks
        ↓
Thành công hết → commit
Có lỗi         → rollback
```

Một lỗi giữa lúc lưu không được để lại body mới với chunks cập nhật dở dang. Transaction không hoàn lại tiền của provider calls đã xảy ra trước đó.

Ràng buộc UNIQUE vị trí được kiểm tra ở thời điểm commit, giúp các chunks có thể đổi chỗ mà không bị lỗi trùng position ở bước trung gian.

Mỗi document commit riêng. Nếu file có nhiều documents, document sau lỗi thì các documents trước đã commit vẫn còn.

## 15. Thiết kế này hiệu quả ở đâu, còn tốn ở đâu?

| Mức tiết kiệm | Cách làm | Ví dụ |
| --- | --- | --- |
| Cả document | Skip nếu không đổi | Ingest lại đúng dữ liệu cũ |
| Chunk records | Chỉ ghi occurrences cần đổi | Di chuyển C thì giữ ID, sửa vị trí |
| Embedding | Cache theo exact text | Hai occurrences A dùng cùng VA |

Những giới hạn cần nói chính xác:

- Document thay đổi vẫn được đọc và chia lại toàn bộ body.
- SQL update document ghi lại body và metadata; không phải patch riêng từng ký tự.
- Thay đổi nhỏ có thể làm ranh giới chunk thay đổi, dẫn đến nhiều chunks mới.
- Chèn text ở đầu có thể khiến nhiều offsets phải update.
- Chunks giữ nguyên text và vị trí/offset thì không bị ghi lại.
- Cache chưa tự dọn vectors không còn ai dùng.
- Hai jobs đồng thời có thể cùng gọi model cho một text đang thiếu. PK tránh lưu trùng, nhưng chưa ngăn hoàn toàn provider calls trùng.
- Cache DB cố định một model; thay model cần rebuild hoặc thiết kế migration/cache key phù hợp.
- Chưa lưu lịch sử phiên bản document; version chỉ là update counter.
- JSON load vào memory; chưa phải streaming bulk importer.
- Chưa có API/CLI xóa document hay document CRUD UI đầy đủ.
- Chưa có cơ sở kết luận hiệu năng ở quy mô lớn nếu chưa benchmark.

Kết luận có cơ sở: thiết kế giảm ghi lại chunks không đổi và giảm tạo embedding lặp. Không nên khẳng định nó luôn chỉ sửa đúng một chunk hoặc đã tối ưu chi phí tuyệt đối.

## 16. Bản trả lời bằng lời đơn giản

> Em tách dữ liệu thành ba phần chính: document gốc, các chunk xuất hiện trong document, và embedding dùng chung theo nội dung.
>
> Document dùng doc_id cố định. Mỗi lần xuất hiện của chunk có UUID riêng. Embedding dùng hash của text làm key để tra và tái sử dụng.
>
> Khi ingest, em kiểm tra document có thay đổi không. Nếu không thì bỏ qua. Nếu có, em chia lại document, so sánh chunks mới với chunks cũ: đoạn còn nguyên giữ ID, đoạn chuyển chỗ cập nhật vị trí, đoạn bị bỏ thì xóa, đoạn mới thì tạo occurrence mới. Embedding chỉ tạo cho nội dung chưa có trong cache.
>
> Ví dụ tài liệu có 5 chunks, em đổi A, B, C, D, E thành A, C, B2, E, A: em giữ A, C, E; bỏ occurrences của B và D; thêm B2 và một occurrence A. Nhưng chỉ cần tạo một vector mới cho B2.
>
> Các thay đổi được lưu cùng một transaction và kiểm tra version để tránh ghi đè cập nhật của job khác. Hiện đã có create/update qua ingest và đọc qua retrieval; xóa document qua API/CLI cần bổ sung. Cache cũ được giữ lại để tái sử dụng.

## 17. Code tham chiếu và phạm vi kiểm chứng

- [Schema và constraints](../week4/infra/schema.sql)
- [Đọc JSON và hash exact text](../week4/ingestion/documents.py)
- [Chia chunks và hash cấu hình](../week4/ingestion/chunking.py)
- [Lập kế hoạch giữ/thêm/xóa occurrences](../week4/ingestion/update_plan.py)
- [Luồng ingest một document](../week4/ingestion/pipeline.py)
- [Đọc snapshot và lưu transaction](../week4/ingestion/storage.py)
- [Tra DB cache và tạo embeddings còn thiếu](../week4/infra/embeddings.py)
- [Adapter cache file](../week4/ingestion/saved_embeddings.py)
- [Search có giới hạn quyền project](../week4/rag/search.py)
- [Chạy ingest từng document và lưu báo cáo](../week4/run.py)

Trong lần review: 99 tests liên quan pass; 8 tests cache file bị lỗi quyền truy cập thư mục tạm nên chưa xác minh được qua lần chạy đó. Chưa chạy PostgreSQL integration hoặc gọi model thật. Các bảng dữ liệu và vectors ở trên dùng để giảng giải, không phải kết quả ingest live.
