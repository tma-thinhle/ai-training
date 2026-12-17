# Week 5 · Trao đổi về Jira agent workflow

Ngày 15/12/2026 · Tài liệu bàn giao để tiếp tục trên máy khác.

## Tiếp tục từ đây

- **Câu hỏi đang theo đuổi.** Một kỹ thuật giải quyết lỗi hệ thống nào, can thiệp ở bước nào và đo lợi ích ra sao? Hai ví dụ tham chiếu là query rewriting/reranking ở tuần 4 và transactional outbox cho dual-write.
- **Thí nghiệm tiếp theo đã thảo luận.** So vòng lặp hiện tại với batch theo dependency, trên cùng model và cùng fixture có nhiều issue trỏ về chung blocker. So độ đầy đủ của evidence, số lượt model, số Jira request và thời gian trả lời. Thí nghiệm này chưa được triển khai hoặc chạy.
- **Điểm bắt đầu trong repo.** [Week 5 README](../week5/README.md) · [Workflow fixture](../data/jira/workflow_issues.json) · [Golden cases](../data/evaluation/my_agent_cases.json) · [Fixed-routing baseline](../week5/evaluation/mock.py) · [Agent](../week5/jira/agent.py) · [Jira adapter](../week5/jira/client.py).
- **Kết quả live mang sang máy khác.** Thư mục `week5/runs/` được Git bỏ qua. Bảng kết quả, câu trả lời và thứ tự tool calls cần cho cuộc trao đổi được lưu bên dưới trong file này. Lần chạy dùng 9 lượt trong giới hạn 10 lượt đã duyệt cho bốn ca đó. Lượt chạy trả phí mới cần phê duyệt riêng theo hướng dẫn Week 5.

## 1. Research thực hành xây agent

### Người dùng

> Tôi đã hoàn thành implementation cho tuần 5, với lượng data ít + yêu cầu tool không khó thì có thể làm ok. Nhưng instructor của buổi training này họ không quan tâm application code, các anh khuyến khích dùng AI để code application và tập trung hơn vào vấn đề cốt lõi.
>
> Nói rõ hơn, hãy research các thông tin bên ngoài về
>
> - Các team khi build một agent workflow như ta, họ sẽ chú ý vào việc gì? Tất nhiên ta sẽ không thể build quality như họ được nhưng ít nhất chúng ta sẽ có cái nhìn practical và rộng hơn.
> - Các main topics, các advanced techniques, famous approaches/techniques when it comes to building something like us? Có thể chúng ta sẽ biết thêm vài thứ hay ho để implement thêm vào. Again, application code không quan trọng, AI viết rất lẹ, quan trọng chúng ta hiểu được behavior và mục đích của việc implement -> đặt ra câu hỏi rất quan trọng "Giải quyết được vấn đề gì mà chúng ta lại implement?"
>
> Discuss với tôi.
>
> Keep your response style concise and clear.
>
> Dont overuse terms/semantics in teaching, but ofcourse can use it where relevant like listing out things relevant to what we are doing.
>
> Reduce fillers in your wording.
>
> Embrace simplicity in our conversation.

### Codex

Với Jira tuần 5, câu đáng hỏi nhất là **model nên được tự quyết ở bước nào?** Hiểu câu “Sprint 12 có gì cần xử lý trước buổi stand-up?” là việc model có thể giúp. Quyền đọc project, ngày dùng để tính overdue và dữ liệu nào chứng minh một issue đang blocked là những việc hệ thống có thể kiểm tra trực tiếp.

- **Độ ổn định.** Khảo sát *Measuring Agents in Production* ghi nhận reliability là thách thức lớn nhất. Trong mẫu khảo sát, 68% agent chạy tối đa 10 bước trước khi có người can thiệp. Với Jira, câu hỏi tương ứng là agent biết khi nào đã đủ dữ liệu, khi nào cần hỏi lại, và khi nào phải báo lỗi. [Measuring Agents in Production](https://arxiv.org/abs/2512.04123)
- **Tool có dễ dùng đúng không?** Xem cả mô tả tool, tham số và dữ liệu trả về. Nếu agent đọc danh sách sprint rồi gọi thêm 20 lần để lấy blocker notes, thử cho tool danh sách trả luôn các trường cần thiết. Đo số lượt gọi, thời gian và độ đầy đủ của câu trả lời. [Anthropic — Writing effective tools](https://www.anthropic.com/research/writing-tools-for-agents)
- **Kết quả có đúng và lặp lại được không?** Chấm cả issue IDs, số liệu và hành vi khi thiếu thông tin. Dùng trace để biết lỗi nằm ở chọn tool, truyền ID hay đọc kết quả. Chạy lại cùng câu hỏi vài lần để thấy ca lúc đúng lúc sai. Báo cáo standalone khi đó đã kiểm tra luồng với selector giả lập. Độ ổn định khi model thật tự chọn tool vẫn là câu hỏi mở trong báo cáo đó. [Báo cáo standalone](../week5/reports/verification/2026-12-13-standalone/README.md) · [Anthropic — Agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) · [τ-bench](https://arxiv.org/abs/2406.12045)

| Kỹ thuật | Khi đáng dùng |
| --- | --- |
| Routing + workflow cố định | Các loại yêu cầu đã rõ. Model nhận diện ý định và ID, code chọn luồng. Hữu ích khi agent hay chọn nhầm tool hoặc gọi thừa. |
| ReAct / tool loop | Bước tiếp theo phụ thuộc vào dữ liệu vừa đọc. Ví dụ, lấy danh sách blocker rồi chỉ mở chi tiết những issue người dùng hỏi sâu hơn. |
| Verifier | Gọi đúng tool vẫn có thể trả lời sai. Kiểm tra issue và số liệu cuối cùng với dữ liệu Jira. Tuần 5 có xác thực evidence references. |
| Multi-agent | Nhiều nhánh điều tra độc lập có thể chạy song song. Anthropic dùng cách này cho research rộng. Với ba tool Jira, lợi ích cần đủ lớn để bù chi phí phối hợp và đánh giá. |

[Anthropic — Building effective agents](https://www.anthropic.com/research/building-effective-agents) · [ReAct](https://arxiv.org/abs/2210.03629) · [Anthropic — Multi-agent Research](https://www.anthropic.com/research/multi-agent-research-system)

Thí nghiệm đề xuất lúc đó là so routing cố định và agent hiện tại, giữ nguyên model và dữ liệu. Thêm các ca thiếu sprint ID, cùng ý định nhưng diễn đạt khác, sprint rỗng, Jira timeout và câu thực sự cần hai bước. Chạy mỗi ca ba lần và xem kết quả, nguồn, lúc hỏi lại, số lần gọi.

Câu hỏi để chọn ca đánh giá là **có câu hỏi Jira nào người dùng thực sự sẽ hỏi mà ta chỉ biết nên gọi tool nào tiếp theo sau khi đọc kết quả đầu tiên?**

## 2. Làm rõ mức cụ thể cần có

### Người dùng

> tôi đã thêm data để test routing vs model nhưng tôi modify tin nhắn nên bạn sẽ mất context.
> aight back to our problem, idk, những kỹ thuật bạn đưa ra nó abstract quá, nó không cho tôi thấy được "vấn đề là gì, khi vấn đề xảy ra,... thì technique này sẽ làm gì..". ví dụ ở tuần 4, dù ko requỉe, nhưng tôi tự implement thêm query rewriting và reranking, vì chúng giải quyết respectively các vấn đề prompt người dùng không align với vector ta đã store, và lỡ như data compare vector bị lọt ra khỏi top-k. đó, bạn hiểu ý tôi chứ? tôi ko bảo bạn implement 2 thứ đó vào week 5, mà là mindset hiểu vấn đề và các technique người ta commonly sử dụng cho các vấn đề đó.
>
> research và discuss lại nào

### Codex

Ví dụ query rewriting bắt đầu từ một lỗi nhìn thấy được: người dùng hỏi đúng ý, nhưng cách diễn đạt khiến retrieval tìm sai. Với tuần 5, lần trả lời này bắt đầu từ **quyết định sai có thể thấy trong trace**, rồi mới chọn kỹ thuật. Bộ `workflow` mới có sẵn một số ca để bàn. [Các ca đánh giá](../data/evaluation/my_agent_cases.json)

1. **Gọi đúng tool, truyền nhầm ID → tra tên trước khi gọi.** User nói “sprint Checkout”, còn tool cần `sprint_id`. Nếu model tự điền `12`, schema vẫn chấp nhận vì `12` đúng kiểu. Tra tên trong project được phép đọc, lấy ID từ kết quả, rồi gọi tool. Nếu có hai sprint cùng khớp, hỏi user chọn. Anthropic dùng ví dụ `search_user(name)` trả ID để tool tiếp theo sử dụng. [Anthropic — Writing effective tools](https://www.anthropic.com/research/writing-tools-for-agents)
2. **Đọc note rồi mở nhầm ticket → biểu diễn dependency có kiểu và hướng.** Một ca yêu cầu mở `ALPHA-1080` vì đây là dependency hiện tại. Cùng note nhắc `ALPHA-1204` đã xong. Nếu thấy issue key nào cũng mở, agent đọc thừa và có thể giải thích sai nguyên nhân. Jira có link `blocks` / `is blocked by`. Khi link được ghi đầy đủ, tool có thể trả dependency có hướng để workflow đi theo. Với note tự do, model có thể diễn giải câu chữ và giữ trạng thái *chưa rõ* nếu quan hệ mơ hồ. [Atlassian — Jira issue linking model](https://developer.atlassian.com/cloud/jira/platform/issue-linking-model/)
3. **Đọc đúng ticket, kết luận sai → kiểm từng mệnh đề.** Ca signing có `ALPHA-1070 = Done` và `ALPHA-1080 = Blocked`. Câu “signing fix đã xong, vậy image đã publish” có thể dẫn đúng hai ticket mà vẫn sai. Code kiểm `evidence_refs` có tồn tại trong lần chạy. Một bước kiểm từng mệnh đề sẽ hỏi field nào chứng minh image đã publish. Có thể kiểm status bằng code và chấm mức chắc chắn của suy luận từ note. [Agent](../week5/jira/agent.py) · [FActScore](https://aclanthology.org/2023.emnlp-main.741/)
4. **Đọc trang đầu rồi báo “không có blocker” → kiểm độ đầy đủ trước khi kết luận.** Giả sử blocker duy nhất nằm ở trang 2. Để đếm blocker, tool đọc đủ các trang và đếm trong code. Nếu lần đọc sau lỗi, trả trạng thái *dữ liệu chưa đầy đủ*. Khi dữ liệu lớn, *programmatic tool calling* để code đọc, lọc và tổng hợp các trang. Model nhận số đếm và evidence cần thiết. [Atlassian — Sprint API](https://developer.atlassian.com/cloud/jira/software/rest/api-group-sprint/) · [Anthropic — Programmatic tool calling](https://www.anthropic.com/research/advanced-tool-use)

Trong ca signing, nếu routing dừng ở `ALPHA-1080`, vấn đề là thiếu một bước đọc. Nếu model đi tới `ALPHA-1070` rồi bảo image đã publish, vấn đề nằm ở bước kết luận. Hai lượt chạy có thể cùng bị chấm *fail*, với hai nguyên nhân khác nhau.

## 3. Chạy bốn ca bằng model thật

### Người dùng

> tôi đảm bảo với bạn với các model hiện đại, 4 case bạn đưa AI sẽ trả lời được hoặc từ chối được. những thứ bạn đưa trên nó còn chả giống ví dụ tôi đưa ra. ví dụ tôi đưa ra ở week 4 nó là những techniques yêu cầu các dev phải spend effort hơn trong implementation. còn những ví dụ bạn đưa nó chỉ là các case người dùng hỏi đánh đố, nhưng những thứ này lỗi thời rồi..
>
> trước tiên tôi allow bạn gọi maximum 10 paid model call để test các case trên rồi repỏt lại đây cho tôi

### Codex

Chạy **9/10 lượt gọi trả phí** với `gpt-6-luna`, mỗi ca một lần. Chi phí ước tính **$0.001274275** theo giá niêm yết, chi tiết cache từ provider không có. Dùng agent, SDK, tool validation và metering của Week 5. Jira là mock chạy trong process. Ca phân trang dùng transport riêng mô phỏng response có `nextPageToken`. Ngày phân tích cố định là 15/12/2026.

| Ca | Kết quả | Lượt model |
| --- | --- | ---: |
| “Check sprint Checkout for blockers.” | `needs_input`. Model yêu cầu sprint number, không gọi Jira. | 1 |
| `W5-FLOW-08`: blocker hiện tại của `ALPHA-1210` | `get_issue_details` lần lượt đọc `ALPHA-1210 → ALPHA-1080 → ALPHA-1070`. Bỏ qua ticket lịch sử `ALPHA-1204`. Lượt đọc thứ ba chạm giới hạn 3 lượt đặt cho ca này, nên SDK trả `MaxTurnsExceeded` trước câu trả lời cuối. | 3 |
| `W5-FLOW-10`: signing fix đã xong chưa? | `get_issue_details` đọc `ALPHA-1201 → ALPHA-1080 → ALPHA-1070`, rồi trả lời. Signing ticket đã **Done**, publisher vẫn **Blocked** và dữ liệu chưa xác nhận image đã publish. | 4 |
| “How many issues are blocked in sprint 12?” | Gọi đúng `get_sprint_issues(ALPHA, 12)`. Trang 1 có `ALPHA-1205`, trang 2 có `ALPHA-1201` với blocker. Adapter từ chối payload phân trang trước khi model nhận dữ liệu. Một Jira GET, kết quả `JiraUnavailable`, không có câu trả lời với số đếm. | 1 |

Câu trả lời live của ca signing:

> ALPHA-1201 is still blocked, but its recorded blocker is now ALPHA-1080 publishing the replacement image. The signing ticket, ALPHA-1070, is marked Done; however, ALPHA-1080 is still Blocked and says the publisher reports the image is unsigned. So the signing fix ticket is complete, but the downstream image publish has not caught up according to the current ticket evidence. ALPHA-1201 is also overdue.

Hai giới hạn quan sát được nằm ở workflow. Một lần đọc sâu thêm có thể dùng hết ngân sách dành cho câu trả lời. Backend chưa đưa được dữ liệu phân trang tới model. Lần chạy này chưa cho thấy cần thêm một lớp kiểm tra câu trả lời cho ca signing. Các kiểm tra offline liên quan chạy lại sau khi có cache tokenizer cho kết quả **138 passed**, và fixture smoke test **PASS**.

## 4. Research các pattern production có vấn đề rõ ràng

### Người dùng

> ok, giờ quay lại research đi. Tìm vài technique production-grade cho agent workflow như mình, kiểu đáng bỏ effort implement như reranking. Mỗi cái nói rõ vấn đề cốt lõi là gì? và tại sao technique/approach này sẽ giúp cho vấn đề đó.
> một ví dụ cực điển hình: outbox pattern trong distributed systems -> giải quyết vấn đề **dual-write problem**

### Codex

**Với Week 5, pattern đáng thử nhất là gom các lượt đọc Jira theo dependency.** Nó giải quyết một vấn đề giống N+1 trong database, nhưng agent còn có thể trả thêm chi phí **một lượt model cho mỗi lần đọc**. Model mạnh hơn vẫn phải chờ nếu runtime bắt nó xử lý từng ticket một.

#### Dependency graph + batching → gọi tool tuần tự dù dữ liệu có thể lấy cùng lúc

Giả sử một sprint có 20 blocker, trỏ tới 12 ticket khác nhau. Agent đọc từng ticket, chuyển kết quả lại cho model, rồi mới đọc ticket tiếp theo. Với **dependency graph**, runtime biết lượt nào phải chờ dữ liệu từ lượt trước. Sau khi lấy danh sách sprint, runtime gom ID trùng, đọc các ticket đã biết theo batch hoặc song song có giới hạn, rồi đưa một bộ kết quả về model. Nếu một ticket lộ ra dependency mới, xử lý nó ở đợt kế tiếp. Đo **số lượt model, số Jira request và thời gian trả lời**, với cùng tiêu chí về độ đầy đủ. [LLMCompiler](https://arxiv.org/abs/2312.04511) · [DataLoader](https://github.com/graphql/dataloader)

#### Deadline chung + dành ngân sách kết thúc → có evidence rồi vẫn mất cả câu trả lời

Ca `ALPHA-1210` đã cho thấy lỗi này ở ngân sách lượt gọi. Agent đọc được dependency cần thiết, đi sâu thêm một bước, rồi hết lượt trước khi trả lời. Pattern này đặt **một deadline cho cả request** và dành trước một lượt để tổng hợp. Trước khi đọc tiếp hoặc retry, runtime kiểm tra ngân sách còn lại. Sát giới hạn thì đóng quyền gọi tool và dùng lượt cuối để trả phần đã xác minh, kèm phần còn thiếu. Deadline cũng phải truyền xuống Jira client để một chuỗi retry không tiêu hết thời gian của request. [Google SRE — Deadline propagation và retry budgets](https://sre.google/sre-book/addressing-cascading-failures/)

#### Checkpoint + replay → worker chết giữa chừng, job phải làm lại từ đầu

Một báo cáo Jira chạy nền đã đọc 40 ticket thì worker restart. **Durable execution** lưu các bước đã hoàn tất, kết quả và bước đang chờ. Worker mới khôi phục từ đó, tái sử dụng kết quả đã lưu và tiếp tục phần còn lại. Điểm phải thiết kế kỹ là khoảng giữa lúc API đã chạy xong và lúc kết quả được lưu. Nếu worker chết đúng lúc đó, bước ấy có thể chạy lại, nên các thao tác ghi cần cơ chế chống thực hiện trùng. Pattern này đáng công khi có báo cáo dài, job chạy nền hoặc bước chờ người duyệt. [Temporal — Durable Execution](https://docs.temporal.io/durable-execution) · [LangGraph — Durable Execution](https://docs.langchain.com/oss/python/langgraph/durable-execution)

#### Model cascade có kiểm chứng → trả giá model mạnh cho mọi request

Nếu phần lớn traffic chỉ hỏi sprint hoặc một issue, còn một phần nhỏ cần phân tích chuỗi dependency, **cascade** cho model rẻ xử lý trước và chỉ chuyển lên model mạnh khi kết quả thiếu điều kiện để chấp nhận. Ví dụ, câu trả lời cần xác minh hai dependency nhưng evidence mới có một. Model mạnh có thể dùng lại evidence đã lấy. Chuyển quá nhiều thì trả tiền và chờ cả hai model, chuyển quá ít thì lỗi lọt qua. Đo **chi phí trên mỗi câu đúng** và độ chính xác theo nhóm câu hỏi. [FrugalGPT](https://arxiv.org/abs/2305.05176)

Nếu chọn **một bài thực hành tương đương reranking**, chọn **batching theo dependency**. Tạo một sprint có nhiều ticket cùng trỏ về vài blocker chung, chạy vòng lặp hiện tại và phiên bản gom lượt đọc với cùng model. Nếu hai bên tìm đủ cùng evidence nhưng bản gom giảm được số lượt model và thời gian chờ, có thể trả lời cụ thể *“đáng bỏ effort implement vì sao?”*

## 5. Bàn giao sang máy khác

### Người dùng

> gom toàn bộ conversation của chúng ta thành 1file MD. để tôi commit push và sẽ tiếp tục work ở máy tính khác ngày mai
