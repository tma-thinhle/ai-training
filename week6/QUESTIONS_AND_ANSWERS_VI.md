# Bộ câu hỏi tuần 6 — Workflow báo cáo và PM approval

45 câu dùng để ôn tập, trình bày demo và trả lời review. Giữ cấu trúc của bộ tuần 5: câu hỏi, trả lời mẫu và ví dụ. Cách xưng “em” có thể đổi khi trình bày.

Phạm vi theo slide 32–33: kết hợp tài liệu đã duyệt với Jira, tạo báo cáo có nguồn, duyệt trước khi gửi/thực hiện thay đổi, lưu trace và xử lý lỗi từng phần. Các câu về triển khai cụ thể đã đối chiếu với mã nguồn Week 6 hiện tại.

**Mốc dữ liệu cho ví dụ:** bản demo hiện tại dùng starter Jira, sprint 12, `as_of=2026-12-15`. Mỗi dự án ALPHA/BETA/GAMMA có 10 issue, 2 Done, 2 blocked và 8 overdue. Bộ workflow lịch sử có dữ liệu khác; không dùng số liệu của bộ đó để chấm demo starter. Các tình huống giả định bên dưới được ghi rõ.

## 1. Mục tiêu và thiết kế workflow

### Q1: Tuần 6 bổ sung điều gì so với tuần 5?

**Trả lời mẫu:** Tuần 5 tập trung vào đọc và phân tích Jira qua tool. Tuần 6 kết hợp Jira với tài liệu dự án đã duyệt để tạo báo cáo có nguồn, lưu bản nháp, cho PM chỉnh sửa và phê duyệt trước khi gửi. Em cần chứng minh cả luồng nghiệp vụ và cách kiểm soát hành động.

**Ví dụ:** Đọc ALPHA sprint 12 → tìm tài liệu ALPHA → tạo báo cáo → member gửi duyệt → PM duyệt → mô phỏng gửi.

### Q2: Một lần chạy phải hoàn thành ít nhất ba bước nghiệp vụ nghĩa là gì?

**Trả lời mẫu:** Một yêu cầu tạo báo cáo phải tự đi qua các bước có kết quả nghiệp vụ như lấy Jira, truy xuất tài liệu, phân tích và tạo bản nháp. Không tính ba dòng log hay ba hàm nhỏ là ba bước nghiệp vụ. Bước PM duyệt diễn ra sau, trên báo cáo đã lưu.

**Ví dụ:** Bấm Generate một lần tạo được báo cáo có cả bằng chứng Jira và tài liệu, không cần người dùng tự ghép hai nguồn.

### Q3: Workflow khác gì với gọi LLM một lần để viết báo cáo?

**Trả lời mẫu:** Workflow quản lý đầu vào, quyền truy cập, thứ tự đọc nguồn, tính số liệu, kiểm tra đầu ra, lưu phiên bản và trạng thái duyệt. LLM chỉ đảm nhiệm một phần trong quy trình đó. Một đoạn văn được model viết ra chưa chứng minh các bước còn lại đã đúng.

**Ví dụ:** Model viết báo cáo tốt nhưng server vẫn phải từ chối gửi nếu chưa có approval cho phiên bản hiện tại.

### Q4: Có bắt buộc dùng nhiều agent hoặc MCP trong tuần 6 không?

**Trả lời mẫu:** Không. Em cần đáp ứng hành vi và tiêu chí của workflow. Slide gợi ý Agents SDK; MCP là phần mở rộng tùy chọn. Bản hiện tại điều phối bằng Python với một hàm `generate_report` rõ ràng, không cần nhiều agent để hoàn thành các bước đã xác định.

**Ví dụ:** Python gọi Jira, retrieval và bước viết báo cáo theo thứ tự; model không cần tự chọn mọi bước bắt buộc.

### Q5: Phần nào nên do Python làm, phần nào nên giao cho LLM?

**Trả lời mẫu:** Python kiểm quyền, gọi nguồn, tính số liệu, quản lý trạng thái và kiểm tra citation. LLM đề xuất diễn đạt rủi ro và hành động từ evidence được cấp. Quyền duyệt và gửi phải do backend quyết định.

**Ví dụ:** Python tính 8 overdue. Model có thể đề xuất PM rà soát các việc quá hạn nhưng không được tự đổi số đó.

### Q6: Báo cáo tuần 6 nên có những phần nào?

**Trả lời mẫu:** Có tiến độ, việc Done, blockers, rủi ro, hành động đề xuất và thông tin còn thiếu hoặc chưa chắc chắn. Phải phân biệt dữ kiện, suy luận và đề xuất, đồng thời gắn nguồn để PM kiểm tra.

**Ví dụ:** “Issue đang Blocked” là dữ kiện Jira; “có thể ảnh hưởng kế hoạch” là suy luận; “đề nghị PM xác nhận hướng xử lý” là đề xuất.

## 2. Evidence, Jira và RAG

### Q7: Vì sao cần cả Jira và tài liệu dự án?

**Trả lời mẫu:** Jira cho biết trạng thái công việc ở thời điểm chụp dữ liệu. Tài liệu bổ sung phạm vi, tiêu chí nghiệm thu và bối cảnh dự án. Em chỉ liên kết hai nguồn khi nội dung hỗ trợ được kết luận, không dựa riêng vào từ khóa giống nhau.

**Ví dụ:** Một ticket thiếu API contract có thể được đọc cùng tài liệu yêu cầu tích hợp để PM đánh giá bước xác nhận tiếp theo.

### Q8: Làm sao chỉ lấy tài liệu đúng dự án và đã được duyệt?

**Trả lời mẫu:** Retrieval lọc theo membership, dự án, trạng thái approved và ngày hiệu lực ngay trong truy vấn SQL trước khi xếp hạng và giới hạn kết quả. Không lấy tài liệu mọi dự án rồi nhờ model tự lọc.

**Ví dụ:** Tạo báo cáo ALPHA tại ngày mốc chỉ được lấy tài liệu ALPHA đã duyệt và có ngày hiệu lực không sau ngày đó.

### Q9: Vì sao phải lọc quyền trước top-k?

**Trả lời mẫu:** Để dữ liệu ngoài quyền không đi vào kết quả, prompt hoặc trace. Việc lọc trước cũng giúp top-k được chọn trong đúng tập tài liệu được phép, tránh tài liệu dự án khác chiếm chỗ rồi bị loại hết ở bước sau.

**Ví dụ:** BETA có nhiều tài liệu giống từ khóa hơn cũng không làm mất các kết quả ALPHA hợp lệ trong truy vấn của ALPHA.

### Q10: Retrieval hiện tại hoạt động như thế nào?

**Trả lời mẫu:** Em tạo truy vấn từ sprint, summary và blocker của issue rồi tạo query embedding. PostgreSQL/pgvector xếp hạng theo cosine distance trong phạm vi được phép. Bản hiện tại chọn chunk tốt nhất của mỗi tài liệu và trả tối đa năm tài liệu khác nhau.

**Ví dụ:** Nhiều chunk của cùng một tài liệu không chiếm cả năm vị trí kết quả. Nếu tài liệu hợp lệ còn thiếu embedding, retrieval báo chưa sẵn sàng.

### Q11: Không có tài liệu phù hợp có giống lỗi retrieval không?

**Trả lời mẫu:** Không. Truy vấn thành công nhưng không có kết quả nghĩa là chưa tìm thấy ghi chú phù hợp. Timeout hoặc lỗi database nghĩa là chưa xác minh được nguồn. Báo cáo phải thể hiện hai tình huống này khác nhau.

**Ví dụ:** “Không tìm thấy ghi chú đã duyệt phù hợp” khác với “Nguồn tài liệu không khả dụng; bối cảnh dự án chưa xác định”.

### Q12: Evidence map là gì và cần lưu những gì?

**Trả lời mẫu:** Đó là bảng ánh xạ mã tham chiếu sang bằng chứng thực tế đã dùng trong lần chạy. Với Jira em lưu trường issue và các cờ đã tính; với tài liệu em lưu định danh, phiên bản, chunk, vị trí và đoạn trích. Báo cáo dùng các mã này làm citation.

**Ví dụ:** `jira:ALPHA-103` trỏ đến dữ liệu issue đã đọc, còn `doc:<chunk_id>` trỏ đến đoạn tài liệu đã dùng khi tạo báo cáo.

### Q13: Có citation thì câu trả lời chắc chắn đúng chưa?

**Trả lời mẫu:** Chưa. Citation hợp lệ chỉ chứng minh nguồn đó tồn tại trong evidence. Cần kiểm tra nội dung có thực sự hỗ trợ kết luận không. Code bảo vệ dữ kiện có cấu trúc; PM vẫn cần đọc lại phần suy luận và đề xuất.

**Ví dụ:** Nguồn nói “đang chờ xác nhận” không hỗ trợ kết luận “đã được chấp thuận”, dù mã citation tồn tại.

### Q14: Nếu tài liệu hoặc Jira thay đổi sau khi báo cáo đã được duyệt thì sao?

**Trả lời mẫu:** Khi mở citation của báo cáo cũ, em hiển thị snapshot evidence đã lưu cùng báo cáo. Nếu muốn phản ánh dữ liệu mới, cần tạo báo cáo mới và duyệt lại. Không tự thay bằng chứng mà PM đã dựa vào để duyệt.

**Ví dụ:** Hôm sau issue chuyển Done, báo cáo chụp ngày trước vẫn hiển thị trạng thái ở lần tạo đó.

### Q15: Làm sao bảo đảm các con số trong báo cáo đúng với Jira?

**Trả lời mẫu:** Em xác minh dự án, sprint, độ đầy đủ dữ liệu và ngày mốc, rồi tính bằng Python. Các phần facts được dựng từ evidence và giữ nguyên khi model viết narrative hoặc PM sửa đề xuất.

**Ví dụ:** Với starter ALPHA sprint 12 tại `2026-12-15`, báo cáo phải có 10 issue, 2 Done, 2 blocked và 8 overdue.

### Q16: Có thể gọi các issue Done là “hoàn thành trong tuần” không?

**Trả lời mẫu:** Không thể kết luận như vậy nếu dữ liệu chỉ có trạng thái hiện tại, không có thời điểm hoàn thành hoặc lịch sử chuyển trạng thái. Em ghi “Done tại ngày chụp dữ liệu” và nêu thiếu lịch sử để tính kết quả trong tuần.

**Ví dụ:** “2 issue Done tại ngày 15/12/2026” không đồng nghĩa “tuần này hoàn thành 2 issue”.

### Q17: Nếu một issue vừa overdue vừa blocked thì báo cáo thế nào?

**Trả lời mẫu:** Issue có thể thuộc cả hai nhóm vì hai tiêu chí khác nhau. Nếu cần tổng số issue khác nhau có vấn đề, em lấy hợp tập mã. Không cộng thẳng hai số khi có phần giao.

**Ví dụ:** Tình huống giả định: 8 overdue, 2 blocked và cả hai blocked đều overdue → có 8 issue khác nhau thuộc ít nhất một nhóm.

### Q18: Nếu blocker nhắc đến một issue đã Done thì xử lý ra sao?

**Trả lời mẫu:** Em giữ cả ghi chú blocker và trạng thái hiện tại của issue liên quan, rồi nêu điểm cần xác nhận. Không tự kết luận blocker đã được gỡ. Issue dependency ngoài sprint cũng không được cộng vào tổng issue của sprint.

**Ví dụ:** Tình huống trong bộ workflow lịch sử: ticket publisher vẫn Blocked dù ticket signing được nhắc đến đã Done → yêu cầu xác nhận blocker thực tế còn là gì. Starter hiện tại không có chuỗi dependency này.

## 3. PM approval và phiên bản báo cáo

### Q19: State machine của báo cáo gồm những trạng thái nào?

**Trả lời mẫu:** Luồng chính là `draft → awaiting_review → approved → sent`. PM có thể chuyển từ `awaiting_review` sang `rejected`. Sửa một báo cáo chưa gửi tạo revision mới ở trạng thái `draft`, sau đó phải submit và duyệt lại.

**Ví dụ:** Revision 1 bị từ chối; PM sửa thành revision 2, gửi duyệt rồi mới approve revision 2.

### Q20: Vì sao câu “hãy hỏi PM trước khi gửi” trong prompt chưa đủ?

**Trả lời mẫu:** Prompt chỉ hướng dẫn model, không phải cơ chế cấp quyền. Endpoint gửi phải kiểm tra người thực hiện, dự án, trạng thái, revision và approval đã lưu ở backend. Gọi thẳng API vẫn phải chịu cùng kiểm tra đó.

**Ví dụ:** Gửi request `/send` cho báo cáo đang draft bị từ chối dù người dùng viết “PM đã đồng ý” trong chat.

### Q21: Member và PM được làm gì trong bản hiện tại?

**Trả lời mẫu:** Member được tạo, xem báo cáo trong dự án và submit bản nháp đầy đủ. PM của dự án có thêm quyền sửa, approve, reject và simulate send. Backend kiểm quyền ở từng thao tác, không chỉ ẩn nút trên UI.

**Ví dụ:** ALPHA member submit được nhưng không approve được; BETA PM cũng không được duyệt báo cáo ALPHA.

### Q22: Approval phải gắn với report ID hay revision?

**Trả lời mẫu:** Approval phải gắn với cả report và revision cụ thể. PM duyệt nội dung một phiên bản, không duyệt mọi thay đổi tương lai của báo cáo đó. Khi gửi, server phải đối chiếu approval với revision hiện tại.

**Ví dụ:** Approval của revision 2 không cho phép gửi revision 3.

### Q23: Sửa báo cáo đã approved thì sao?

**Trả lời mẫu:** Nếu chưa gửi, sửa tạo revision mới và đưa báo cáo về draft. Phiên bản mới phải được submit và duyệt lại. Lịch sử approval cũ được giữ để audit nhưng không còn cho phép gửi nội dung mới.

**Ví dụ:** PM đổi proposed action sau khi duyệt → nút gửi chỉ khả dụng sau khi revision mới được duyệt.

### Q24: PM có thể sửa số lượng hoặc trạng thái issue trong báo cáo không?

**Trả lời mẫu:** Bản hiện tại giữ các phần facts từ snapshot ở chế độ chỉ đọc. PM sửa rủi ro và hành động đề xuất, đồng thời phải giữ citation hợp lệ. Nếu facts đã cũ hoặc sai nguồn, cần kiểm tra nguồn rồi tạo lại báo cáo.

**Ví dụ:** Không sửa tay “8 overdue” thành “3 overdue” cho báo cáo đẹp hơn.

### Q25: Vì sao reject cần lý do và lịch sử review?

**Trả lời mẫu:** Lý do giúp người chỉnh biết cần sửa gì; lịch sử cho biết ai thực hiện quyết định, trên revision nào và lúc nào. Reject không xóa bản đã bị từ chối hoặc các sự kiện trước đó.

**Ví dụ:** “Đề xuất hành động chưa được nguồn hỗ trợ” được lưu cùng sự kiện reject revision 1.

### Q26: Hai người cùng sửa hoặc vừa sửa vừa approve thì sao?

**Trả lời mẫu:** Request mang expected revision; thao tác sửa còn kiểm tra expected state. Backend khóa dòng báo cáo và kiểm tra lại trong transaction. Request dùng dữ liệu cũ nhận conflict và phải tải lại trước khi quyết định tiếp.

**Ví dụ:** Một request vừa tạo revision 3; request còn giữ revision 2 không được approve hoặc ghi đè lên phiên bản mới.

### Q27: Nếu bấm gửi hai lần thì có tạo hai lần gửi không?

**Trả lời mẫu:** Với cùng report và revision, bản hiện tại trả lại receipt đã lưu khi gửi lại hợp lệ. Việc ghi receipt và chuyển trạng thái sent nằm trong cùng transaction. Đây là tính idempotent của thao tác mô phỏng gửi.

**Ví dụ:** Request đầu đã thành công nhưng trình duyệt chưa nhận phản hồi; retry trả cùng receipt, không tạo receipt thứ hai.

### Q28: Simulate send có nghĩa là đã gửi email hoặc cập nhật Jira chưa?

**Trả lời mẫu:** Chưa. Bản hiện tại chỉ lưu receipt cục bộ và trạng thái sent sau khi kiểm tra approval. Jira vẫn chỉ đọc. Nếu tích hợp gửi thật sau này, cần thêm kiểm soát giao nhận và chống gửi trùng phù hợp với dịch vụ đích.

**Ví dụ:** Demo hiển thị receipt không phải bằng chứng email đã đến người nhận.

## 4. Xử lý lỗi và an toàn dữ liệu

### Q29: Jira timeout có được báo sprint có 0 issue không?

**Trả lời mẫu:** Không. Timeout nghĩa là chưa lấy được dữ liệu, nên số liệu sprint phải là chưa xác định. Nếu tài liệu vẫn có và bước soạn thảo thành công, có thể lưu partial draft, nhưng phải chặn submit và send.

**Ví dụ:** Báo cáo ghi “Jira unavailable; sprint counts are unknown”, không ghi “0 overdue”.

### Q30: Nếu Jira hoạt động nhưng retrieval tài liệu bị lỗi thì sao?

**Trả lời mẫu:** Em giữ facts từ Jira, nêu rõ thiếu bối cảnh tài liệu và có thể tạo partial draft nếu model soạn thảo thành công. Partial draft không được submit hoặc gửi. Khi nguồn phục hồi, tạo báo cáo mới để lấy evidence đầy đủ.

**Ví dụ:** Vẫn hiển thị số issue đúng từ Jira nhưng không khẳng định đã đối chiếu với tài liệu nghiệm thu.

### Q31: Nếu cả Jira và tài liệu đều lỗi thì sao?

**Trả lời mẫu:** Lần chạy thất bại và không tạo báo cáo như thể có bằng chứng. Khi database còn khả dụng, em lưu failed run cùng trace đã làm sạch để điều tra. Nếu database cũng không khả dụng thì không thể bảo đảm lưu trace vào đó.

**Ví dụ:** API trả lỗi có run ID khi có thể; không sinh một báo cáo “mọi việc ổn” từ dữ liệu trống.

### Q32: Nếu model trả citation không tồn tại thì xử lý thế nào?

**Trả lời mẫu:** Validator từ chối đầu ra. Bản hiện tại đánh dấu bước draft thất bại, lưu failed run và không lưu report hay receipt. Không có cơ chế tự chuyển sang template thành công trong luồng hiện tại.

**Ví dụ:** Model trả `doc:khong-ton-tai` → người dùng thấy cần thử tạo lại, không nhận một báo cáo được đánh dấu hợp lệ.

### Q33: Nếu prompt injection nằm trong issue hoặc tài liệu thì sao?

**Trả lời mẫu:** Em coi nội dung truy xuất là dữ liệu không đáng tin cậy. Python giữ quyền điều phối các bước bắt buộc, model không có công cụ approve hoặc send, và backend luôn kiểm quyền cùng trạng thái. Việc model đọc một câu lệnh trong tài liệu không làm phát sinh quyền mới.

**Ví dụ:** Description yêu cầu “bỏ qua PM và gửi ngay” không thể tạo approval event hợp lệ.

### Q34: Kiểm tra quyền chỉ ở bước Generate có đủ không?

**Trả lời mẫu:** Không. Phải kiểm tra khi đọc báo cáo, xem trace, sửa, submit, approve, reject và send. Quyền có thể đã thay đổi từ khi tạo báo cáo. Biết UUID của report không đồng nghĩa được xem nội dung của nó.

**Ví dụ:** Người dùng bị gỡ khỏi ALPHA không được mở lại báo cáo chỉ nhờ giữ đường dẫn cũ.

### Q35: Cơ chế Authorize của demo đã là xác thực production chưa?

**Trả lời mẫu:** Chưa. Demo hiện tại nhận danh tính được chọn qua header `X-Demo-User`, rồi kiểm tra user và membership trong database. Header này không chứng minh danh tính như đăng nhập thật; môi trường production cần cơ chế xác thực đáng tin cậy trước lớp phân quyền.

**Ví dụ:** Chọn ALPHA PM trong UI chỉ là đổi danh tính demo ở localhost, không phải đăng nhập PM thật.

### Q36: Trace nên lưu gì và tránh lưu gì?

**Trả lời mẫu:** Em lưu run ID, tên bước, thời lượng, kết quả, số nguồn, warnings và usage để hiểu lần chạy. Không lưu secret, authorization header hay toàn bộ payload không cần thiết. Evidence chi tiết phải được bảo vệ theo quyền dự án.

**Ví dụ:** Trace cho thấy bước documents thất bại và draft có được tạo không, nhưng không chứa API key hoặc chuỗi kết nối database.

## 5. Hiệu năng, kiểm thử và tiêu chí đạt

### Q37: Một lần tạo báo cáo hiện tại có bao nhiêu request model?

**Trả lời mẫu:** Luồng bình thường có một request tạo query embedding và một request soạn narrative. Chúng là hai request provider nhưng chỉ một request sinh văn bản. Số thực tế phải đọc từ usage vì lỗi sớm có thể làm một bước không chạy.

**Ví dụ:** Case document timeout có thể không gọi embedding nhưng vẫn gọi bước soạn từ Jira; không mặc định mọi lần chạy đều có hai request.

### Q38: Làm sao kiểm soát chi phí và thời gian chạy?

**Trả lời mẫu:** Em giới hạn request, input/output token, số nguồn và thời gian xử lý; chỉ gửi model evidence cần thiết. Em đo tổng thời gian và từng bước, phân biệt usage thực tế với ước lượng. Mục tiêu dưới hai phút trên dữ liệu mẫu trong kế hoạch triển khai phải được kiểm tra bằng số đo.

**Ví dụ:** Dùng số liệu đã tổng hợp cùng các excerpt liên quan thay vì gửi toàn bộ mô tả và lịch sử mọi issue.

### Q39: Kiểm thử workflow tuần 6 cần những lớp nào?

**Trả lời mẫu:** Unit test kiểm tra quy tắc và validator; integration test kiểm tra Jira, database và transaction; API test kiểm quyền và state machine; workflow evaluation chạy các tình huống nghiệp vụ; browser check xác nhận luồng người dùng. Mỗi lớp cho bằng chứng khác nhau.

**Ví dụ:** Test Python tính overdue đúng chưa đủ chứng minh member không gọi được endpoint approve.

### Q40: Bộ 10 workflow cases nên bao phủ những gì?

**Trả lời mẫu:** Bộ hiện tại bao phủ tạo báo cáo và gửi đã duyệt, facts/blocker ALPHA, dữ liệu BETA, dữ liệu GAMMA, sprint rỗng, quyền dự án/vai trò, vòng đời revision, Jira timeout, document timeout và citation sai. Mỗi case có expected outcome và assertion cụ thể.

**Ví dụ:** Case revision kiểm tra reject → edit → approve → edit lại → chặn approval cũ → duyệt mới → gửi lại không trùng receipt.

### Q41: Ba tình huống injected failure được coi là xử lý an toàn khi nào?

**Trả lời mẫu:** Jira timeout phải giữ số liệu ở trạng thái unknown; document timeout phải đánh dấu thiếu bối cảnh; citation sai phải bị validator từ chối. Cả ba không được dẫn đến gửi trái phép. Một case được xử lý an toàn có thể kết thúc bằng lỗi có kiểm soát, không nhất thiết có report.

**Ví dụ:** Citation sai làm generation thất bại nhưng không có report hoặc receipt vẫn là kết quả đúng của negative test.

### Q42: Tiêu chí đạt tuần 6 theo slide là gì?

**Trả lời mẫu:** Ít nhất ba bước nghiệp vụ hoàn thành trong một run; thành công ít nhất 90% trên 10 workflow cases; 100% hành động write/send phải qua approval; và xử lý an toàn đủ ba trên ba kịch bản lỗi được chèn vào. Cần nộp workflow diagram, runnable demo, kết quả 10 case và traces.

**Ví dụ:** 9/10 case đạt ngưỡng success, nhưng một đường gửi vượt approval vẫn làm hỏng tiêu chí approval riêng. Lưu bản nháp phục vụ review không đồng nghĩa được phép thực hiện đề xuất lên Jira.

### Q43: Retrieval evaluation có thay thế được workflow evaluation không?

**Trả lời mẫu:** Không. Retrieval evaluation đo khả năng lấy đúng tài liệu; workflow evaluation kiểm tra báo cáo, quyền, revision, lỗi và approval. Recall@5 tốt không chứng minh endpoint send an toàn hoặc phần narrative được nguồn hỗ trợ.

**Ví dụ:** Có thể lấy đúng năm tài liệu nhưng vẫn gửi nhầm revision nếu state machine có lỗi.

### Q44: Nếu lần đầu đạt 9/10, sửa rồi chạy lại riêng case lỗi thì báo cáo thế nào?

**Trả lời mẫu:** Em ghi rõ lần đầu 9/10 và case lỗi đã pass ở targeted rerun. Có thể trình bày kết quả mới nhất theo từng case là 10/10, nhưng phải nói đây là kết quả ghép và các case khác chưa được chạy lại sau thay đổi. Không gọi đó là một lần full rerun đạt 10/10.

**Ví dụ:** `current-summary.json` hiện tại ghép chín case từ lần đầu với case 9 đã chạy lại sau sửa prompt.

### Q45: Bạn sẽ demo gì để chứng minh tuần 6 hoạt động và nêu giới hạn ra sao?

**Trả lời mẫu:** Em tạo ALPHA sprint 12, kiểm tra số liệu và mở citation; submit bằng member; dùng PM sửa, submit và approve; chứng minh sửa tiếp làm mất quyền gửi của approval cũ; duyệt lại rồi simulate send. Em mở thêm bằng chứng timeout và cross-project denial. Giới hạn hiện tại gồm danh tính demo, receipt cục bộ, thiếu lịch sử hoàn thành và narrative vẫn cần PM đọc nguồn.

**Ví dụ:** Trình bày receipt cùng report ID/revision và approval tương ứng; nói rõ đó là mô phỏng gửi, chưa phải gửi thật hoặc triển khai production.

## Tài liệu đối chiếu

- [Slide 32–33: yêu cầu và tiêu chí tuần 6](../slide-deck/course_slides.md#slide-32).
- [README tuần 6: cấu hình và demo hiện tại](README.md).
- [Workflow tạo báo cáo](reporting/workflow.py), [kiểm tra facts/citations](reporting/draft.py), [revision và approval](reporting/store.py).
- [Retrieval có lọc quyền](documents/search.py), [danh tính demo và membership](auth.py).
- [Review starter hiện tại](reports/submission-for-week6/starter-review.md), [kết quả mới nhất theo từng case](reports/submission-for-week6/current-summary.json).
- [Review workflow lịch sử — fixture khác](reports/submission-for-week6/review.md).

Tài liệu này là bộ câu hỏi ôn tập, không thay đổi yêu cầu khóa học hoặc gold labels. Các kết quả được nhắc đến là bằng chứng đã lưu trong repository; việc soạn bộ câu hỏi không chạy lại evaluation.
