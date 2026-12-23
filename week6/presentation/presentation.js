const actors = ["Người dùng / PM", "Browser", "API", "Worker / Python", "Jira", "Chat model", "Embedding API", "PostgreSQL"];
const row = (from, to, label, type = "", detail = "", db = "") => ({from, to, label, type, detail, db});
const branch = (title, ...rows) => ({title, rows});
const stages = [
  {name:"Generate", title:"Bấm Generate draft · tạo job và bắt đầu theo dõi", items:[
    row(0,1,"Generate draft"),
    row(1,2,"POST /api/reports", "", "Browser gửi project, sprint và Idempotency-Key. API dùng ngày local của backend làm as_of."),
    row(2,7,"Kiểm tra quyền project · ghi job queued"),
    row(2,1,"202 Accepted · job_id","return"),
    row(3,7,"Claim job → running · Hai worker cùng claim?", "", "", "queue"),
    row(1,2,"GET /api/jobs/{id}/activity ↻", "", "Khi mở Job activity, browser đọc trạng thái và các event theo từng bước trong lúc worker xử lý."),
    row(2,1,"Job status + timeline","return"),
    branch("Nếu request bị lặp hoặc không có quyền",
      row(7,2,"Cùng actor + key → lấy job đã có","return"),
      row(2,1,"Cùng key, khác yêu cầu → 409","return"),
      row(2,1,"Project không khả dụng → từ chối","return"))
  ]},
  {name:"Đọc Jira", title:"Đọc snapshot sprint và dependency", items:[
    row(3,7,"Kiểm tra lại quyền project"),
    row(3,4,"GET sprint issues"),
    row(4,3,"Issues thuộc sprint","return"),
    row(3,4,"GET dependency details khi cần"),
    row(4,3,"Linked findings hoặc thiếu dữ liệu","return"),
    branch("Jira timeout · retry hoặc tiếp tục với tài liệu",
      row(3,4,"Retry · tối đa 3 lần thử mỗi lượt đọc", "", "Client retry với các lỗi đủ điều kiện. Mỗi lần thử vẫn chịu giới hạn thời gian của run."),
      row(4,3,"Đọc được → tiếp tục luồng thường","return"),
      row(3,3,"Vẫn unavailable → ghi cảnh báo","failure")),
    branch("Đầu vào retrieval · có issues, sprint rỗng hoặc Jira unavailable",
      row(3,3,"Có issues → context theo issue"),
      row(3,3,"Sprint rỗng / Jira unavailable → context project", "", "Context vẫn phân biệt sprint rỗng với Jira unavailable. Query cấp project dùng issue_keys=[]. Khi model chọn nguồn cấp project, issue_key là null."))
  ]},
  {name:"Retrieval", title:"Agent loop · flow hiện tại tối đa 3 lượt retrieval", items:[
    row(3,5,"Lượt 1 · findings + tool schema + ngân sách", "", "Flow hiện tại dùng tối đa 3 lượt model: 2 lượt có thể gọi search và 1 lượt chốt. MAX_TURNS = 4 là trần trong code. Vì tool chỉ được gọi tối đa 2 lần và Selection kết thúc vòng lặp, flow này không đi đến lượt 4. Tổng số query hợp lệ tối đa là 6."),
    row(5,3,"search_documents([Q1, Q2, Q3])","return", "Tool nhận issue_keys và query text. Q1 gộp hai issue cần contract verification. Q2 cần deployment readiness. Q3 dùng tên tài liệu rollback-checklist.md để tạo query rollback checklist for release risks."),
    row(3,3,"Kiểm tra issue keys và ngân sách query", "", "Python đưa các query hợp lệ vào batch. Tool output ghi số query bị bỏ qua và lỗi validation nếu có."),
    row(3,7,"Kiểm tra corpus đã có embeddings"),
    row(3,6,"1 request · input = [Q1.text, Q2.text, Q3.text]"),
    row(6,3,"3 vectors · một vector mỗi text","return", "Provider sắp vector theo index và kiểm tra đủ index cho mọi input. Python chạy lần lượt theo thứ tự query gốc."),
    row(3,7,"Q1 · SELECT cosine với vector 1"),
    row(3,7,"Q2 · SELECT cosine với vector 2"),
    row(3,7,"Q3 · SELECT cosine với vector 3"),
    row(7,3,"Tối đa 3 đoạn cho mỗi query","return", "Mỗi SELECT lọc quyền thành viên, project, approval và ngày hiệu lực. Trong ca test, Q3 tìm được một đoạn liên quan nằm sâu trong tài liệu rollback."),
    row(3,5,"Lượt 2 · gửi kết quả Batch 1 cho model"),
    {handoff:"Tổng request OpenAI mỗi nhánh đã tính 1 chat request soạn report, với 1 embedding request cho mỗi batch semantic thành công."},
    {openByDefault:true, ...branch("Nếu đủ evidence · chốt ở lượt 2 · 3 chat + 1 embedding",
      row(5,3,"Selection · chọn citations và ghi gaps","return"),
      row(3,3,"Python xác minh citations → kết thúc"))},
    {openByDefault:true, ...branch("Nếu thiếu evidence · chạy Batch 2, chốt ở lượt 3 · 4 chat + 2 embedding",
      row(5,3,"Model yêu cầu tìm thêm → Batch 2","return", "Trong ca test, model yêu cầu tìm identity rollout và gửi thêm một query có issue key lạ. Python loại query có key lạ, rồi embed một text và chạy một SELECT."),
      row(3,3,"Python chạy Batch 2"),
      row(3,5,"Lượt 3 · gửi kết quả Batch 2 · chỉ chốt"),
      row(5,3,"Selection · chọn citations và ghi gaps","return"),
      row(3,3,"Python xác minh citations → kết thúc"))},
    branch("Issue có hoặc không nhắc tài liệu · cách model viết query",
      row(5,5,"Không nhắc tài liệu → dùng chủ đề từ summary / blocker"),
      row(5,5,"Tên tài liệu có nghĩa → đưa từ khóa vào query"),
      row(5,5,"ID/link khó hiểu → tìm chủ đề trong issue"),
      row(5,5,"Chỉ có ID/link, thiếu chủ đề → ghi gap")),
    branch("Không có query hợp lệ, hết budget hoặc batch 2 timeout",
      row(3,3,"Batch bị loại hết → 0 embedding request"),
      row(5,3,"Có Selection hợp lệ → chốt sớm","return"),
      row(3,5,"Hết budget → lượt chốt không cấp tool"),
      row(7,3,"Batch 2 timeout → ghi nhận lỗi retrieval","failure"),
      row(3,5,"Chốt từ passage đã nhận ở batch 1")),
    {handoff:"Kết thúc agent loop · Python đã chốt evidence cho bước soạn draft."}
  ]},
  {name:"Draft ready", title:"Soạn draft · lưu report, revision 1 và kết quả job", items:[
    row(3,3,"Python dựng facts + gaps từ evidence đã chốt"),
    row(3,5,"Request mới · gửi evidence đã chốt", "", "Provider.compose gửi hai messages mới. system chứa chỉ dẫn soạn risks và next actions. user chứa JSON evidence. Response tuân theo schema Narrative. Lời gọi này tính vào ngân sách chung của run và nằm ngoài vòng lặp retrieval."),
    {prompt:[
      ["Dữ liệu","Jira issues, đoạn tài liệu đã chọn, liên kết nguồn theo issue và trạng thái nguồn."],
      ["Yêu cầu","Viết risks dưới dạng khả năng và next actions dưới dạng đề xuất. Tránh lặp lại facts đã có."],
      ["Dẫn nguồn","Mỗi mục dùng citation jira: hoặc doc: có trong evidence. Nếu thiếu căn cứ, trả mảng rỗng."]
    ]},
    row(5,3,"Narrative · risks[] + actions[] có citations","return"),
    row(3,3,"Python kiểm tra citations rồi ghép vào draft"),
    row(3,7,"Lưu draft r1 · Hai member cùng sửa?", "", "", "edit"),
    row(1,2,"GET /api/reports/{id}"),
    row(2,1,"Hiển thị Draft ready · r1","return"),
    branch("Partial draft hoặc job failed",
      row(3,7,"Một nguồn lỗi · lưu partial nếu soạn được","failure"),
      row(2,1,"Partial vẫn xem được · submit bị chặn","return"),
      row(3,7,"Cả hai nguồn unavailable / draft lỗi → job failed","failure"),
      row(2,1,"Hiển thị lỗi · cho phép chạy lại","return"))
  ]},
  {name:"PM review", title:"Submit → PM duyệt → Send mô phỏng", items:[
    row(0,1,"Creator · Submit revision hiện tại"),
    row(1,2,"POST submit · expected_revision"),
    row(2,7,"Awaiting review · Có người bấm Lưu?", "", "", "edit"),
    row(0,1,"PM · Approve"),
    row(1,2,"POST approve · expected_revision"),
    row(2,7,"FOR UPDATE · approved · ghi event"),
    row(0,1,"PM · Send"),
    row(1,2,"POST send · expected_revision"),
    row(2,7,"Kiểm tra approval đúng r · ghi receipt", "", "Send chạy trong transaction sau khi khóa report. Receipt trỏ đến approval event và cặp report/revision. Gửi lại cùng revision đã sent trả trạng thái cùng receipt đã có."),
    row(2,1,"Sent · receipt mô phỏng","return"),
    branch("PM reject · sửa thành revision mới rồi submit lại",
      row(0,1,"PM · Reject kèm lý do"),
      row(1,2,"POST reject · expected_revision"),
      row(2,7,"FOR UPDATE · rejected · ghi event"),
      row(1,2,"PATCH report · expected_state và revision"),
      row(2,7,"Ghi revision r+1 · state → draft"),
      row(2,1,"Creator có thể submit lại","return")),
    branch("Tab cũ, chỉnh sửa trong review hoặc send sớm",
      row(1,2,"Action kèm revision đã cũ"),
      row(2,1,"409 · revision mới hơn","return"),
      row(2,1,"409 · edit bị khóa / chưa đủ điều kiện send","return"))
  ]}
];

const element = (tag, text) => {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
};
const get = id => document.getElementById(id);

const schemaGroups = [
  {
    name: "Quyền truy cập", purpose: "Ai thuộc project và có vai trò gì?",
    cards: [
      ["users", ["actor","PK"], ["active",""]],
      ["projects", ["project_id","PK"]],
      ["memberships", ["actor + project_id","PK · FK"], ["role","member / pm"]]
    ],
    relation: "users 1 → N memberships N ← 1 projects"
  },
  {
    name: "Tài liệu và retrieval", purpose: "Đoạn nào được phép dùng làm evidence?",
    cards: [
      ["documents", ["doc_id","PK"], ["project_id","FK"], ["version · approved · effective",""]],
      ["chunks", ["chunk_id","PK"], ["doc_id","FK"], ["position · excerpt · embedding",""]]
    ],
    relation: "projects 1 → N documents 1 → N chunks"
  },
  {
    name: "Hàng đợi và theo dõi", purpose: "Job đang ở đâu và lần chạy đã làm gì?",
    cards: [
      ["report_jobs", ["job_id","PK"], ["requested_by + request_key","UNIQUE"], ["status · run_id · report_id",""]],
      ["report_job_events", ["event_id","PK"], ["job_id","FK"], ["stage · outcome · details",""]],
      ["runs", ["run_id","PK"], ["actor · project_id","FK"], ["outcome · steps · warnings",""]]
    ],
    relation: "report_jobs 1 → N report_job_events · report_jobs.run_id → runs.run_id"
  },
  {
    name: "Báo cáo và phê duyệt", purpose: "Revision nào đang mở, đã duyệt hoặc đã gửi?",
    cards: [
      ["reports", ["id","PK"], ["run_id","FK · UNIQUE"], ["revision · state · complete",""]],
      ["report_versions", ["id + revision","PK"], ["id · editor","FK"], ["title · sections",""]],
      ["review_events", ["event_id","PK"], ["id + revision","FK"], ["actor · action · state",""]],
      ["send_receipts", ["id + revision","PK · FK"], ["approval","FK · UNIQUE"], ["sender · destination",""]]
    ],
    relation: "reports 1 → N report_versions 1 → N review_events · send_receipts.approval → review_events.event_id"
  }
];

for (const group of schemaGroups) {
  const panel = element("section");
  panel.className = "db-group";
  panel.append(element("h3", group.name));
  const purpose = element("p", group.purpose);
  purpose.className = "db-purpose";
  const cards = element("div");
  cards.className = "schema-cards";
  for (const [name, ...fields] of group.cards) {
    const card = element("article");
    card.className = "schema-card";
    const heading = element("h4");
    heading.append(element("code", name));
    card.append(heading);
    for (const [name, key] of fields) {
      const field = element("div");
      field.className = "schema-field";
      const badge = element("span", key);
      badge.className = "schema-key";
      field.append(element("code", name), badge);
      card.append(field);
    }
    cards.append(card);
  }
  const relation = element("p");
  relation.className = "db-relation";
  relation.append(element("code", group.relation));
  panel.append(purpose, cards, relation);
  get("db-groups").append(panel);
}


let sequenceLink;
function showScenario(key, source) {
  sequenceLink = source;
  const scenario = get("scenario-" + key);
  document.getElementById(scenario.getAttribute("aria-labelledby")).focus({preventScroll:true});
  scenario.scrollIntoView({block:"start"});
}
for (const back of document.querySelectorAll(".back-to-sequence")) {
  back.addEventListener("click", () => {
    const target = sequenceLink && !sequenceLink.closest(".stage").hidden
      ? sequenceLink
      : get("sequence-heading");
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"center", inline:"nearest"});
  });
}

const dialog = get("detail");
const viewport = get("viewport");
const previous = get("previous");
const next = get("next");
const full = get("full");
const position = get("position");
const laneCenter = index => ((index + 0.5) / actors.length) * 100;
get("lanes").append(...actors.map(actor => element("span", actor)));
let current = 0;
let revealed = 0;
let showingAll = false;

function renderRow(message) {
  const {from, to, label, type, detail, db} = message;
  const entry = element("li");
  entry.className = ["message", type, from > to ? "reverse" : "", from === to ? "local" : ""].join(" ");
  entry.style.setProperty("--left", Math.min(laneCenter(from), laneCenter(to)) + "%");
  entry.style.setProperty("--width", Math.abs(laneCenter(from) - laneCenter(to)) + "%");
  entry.style.setProperty("--center", (laneCenter(from) + laneCenter(to)) / 2 + "%");
  const line = element("span");
  line.className = "track";
  line.setAttribute("aria-hidden","true");
  const caption = element(detail || db ? "button" : "span", label);
  caption.className = db ? "label db-point" : "label";
  caption.setAttribute("aria-label", (from === to ? actors[from] : actors[from] + " → " + actors[to]) + ". " + label);
  if (db) {
    caption.type = "button";
    caption.addEventListener("click", () => showScenario(db, caption));
  }
  if (detail) {
    caption.type = "button";
    caption.addEventListener("click", () => {
      get("detail-title").textContent = label;
      get("detail-text").textContent = detail;
      dialog.showModal();
    });
  }
  entry.append(line, caption);
  return entry;
}

function renderItems(target, items) {
  let group;
  for (const item of items) {
    if (item.handoff || item.prompt) {
      const note = element("aside");
      note.className = item.handoff ? "handoff" : "prompt-summary";
      if (item.handoff) {
        note.append(element("strong", item.handoff));
      } else {
        const fields = element("dl");
        for (const [label, value] of item.prompt) {
          fields.append(element("dt", label), element("dd", value));
        }
        note.append(element("h3", "Prompt soạn draft · tóm tắt"), fields);
      }
      target.append(note);
      group = undefined;
    } else if (item.rows) {
      const detail = element("details");
      detail.className = "branch";
      detail.open = Boolean(item.openByDefault);
      if (item.openByDefault) detail.classList.add("retrieval-path");
      detail.append(element("summary", item.title));
      renderItems(detail, item.rows);
      target.append(detail);
      group = undefined;
    } else {
      if (!group) {
        group = element("ol");
        group.className = "group";
        target.append(group);
      }
      group.append(renderRow(item));
    }
  }
}

const sections = stages.map((stage, index) => {
  const section = element("section");
  section.className = "stage";
  section.append(element("h2", stage.title));
  renderItems(section, stage.items);
  const button = element("button", stage.name);
  button.type = "button";
  button.addEventListener("click", () => select(index));
  get("steps").append(button);
  get("messages").append(section);
  return {section, button};
});

function select(index, scroll = true) {
  current = index;
  revealed = Math.max(revealed, index);
  sections.forEach(({section, button}, i) => {
    section.hidden = !showingAll && i > revealed;
    section.classList.toggle("active", i === current);
    if (i === current) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  previous.disabled = current === 0;
  next.disabled = current === stages.length - 1;
  position.textContent = stages[current].name + " · " + (current + 1) + "/" + stages.length;
  if (scroll) {
    const stage = sections[current].section;
    if (showingAll) {
      stage.scrollIntoView({block:"start", inline:"nearest"});
    } else {
      const header = get("lanes");
      viewport.scrollTop += stage.getBoundingClientRect().top - viewport.getBoundingClientRect().top - header.offsetHeight;
    }
  }
}

previous.addEventListener("click", () => select(current - 1));
next.addEventListener("click", () => select(current + 1));
full.addEventListener("click", () => {
  showingAll = !showingAll;
  full.setAttribute("aria-pressed", String(showingAll));
  full.textContent = showingAll ? "Về chế độ từng chặng" : "Xem toàn bộ";
  viewport.classList.toggle("full-view", showingAll);
  for (const detail of viewport.querySelectorAll(".branch")) detail.open = showingAll || detail.classList.contains("retrieval-path");
  select(current, false);
});
select(0, false);
