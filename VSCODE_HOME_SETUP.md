# Hướng dẫn Codex thiết lập VS Code ở nhà

## Yêu cầu dành cho agent

Hãy thực hiện thiết lập trên máy nhà, không chỉ trả lời hướng dẫn. Mục tiêu là tái tạo giao diện VS Code trên máy nguồn đã khảo sát ngày 10/12/2026, ưu tiên màu sắc, icon, font và bố cục. Tự kiểm tra hệ điều hành, VS Code và profile đang mở trước khi thực hiện. Phần infra/chạy ứng dụng nằm ngoài phạm vi tài liệu này.

Chỉ cần repo và tài liệu này; không cần đăng nhập tài khoản công ty hoặc lấy thêm file từ máy công ty. Sao lưu cấu hình máy nhà trước khi sửa. Giữ nguyên các settings không liên quan. Không thay code ứng dụng, fixtures hay gold labels để thiết lập editor.

## Kết quả khảo sát máy nguồn

| Thành phần | Giá trị / bằng chứng |
| --- | --- |
| Hệ điều hành | Windows |
| Editor | Microsoft Visual Studio Code; cửa sổ repo dùng bản 1.149.1 |
| Profile repo | Default; không thấy settings riêng của profile |
| Theme đích | `Dark 2026`, tích hợp trong VS Code nguồn |
| Nền editor | `#121314` |
| Nền sidebar, activity bar, status bar | `#191A1B` |
| File/folder icons | `material-icon-theme`; extension `PKief.material-icon-theme` bản `5.41.0` |
| Font editor | Không có user override; mặc định Windows của bản nguồn là `Consolas, 'Courier New', monospace`, 14 px, weight `normal`, line height tự động |
| Bố cục lưu gần nhất | Sidebar trái, khoảng 286 px; panel phía dưới; secondary sidebar rộng 0 |
| Giao diện mới | Trạng thái lưu `modernUI: true`, `modernUICompact: false`; bản nguồn mặc định bật `workbench.experimental.modernUI` |
| Theme phụ đã cài | `ftsamoyed.theme-pink-cat-boo` bản `1.3.0`; `dracula-theme.theme-dracula` bản `2.25.1`; `webfreak.cute-theme` bản `0.0.4` |

**Mức xác nhận:** user settings không đặt `workbench.colorTheme`, nhưng có `workbench.preferredDarkColorTheme: "Pink Cat Boo"`. Settings cũng không bật `window.autoDetectColorScheme`; mặc định của bản nguồn là `false`. Màu trong trạng thái giao diện lưu gần nhất trùng với theme tích hợp `Dark 2026`, khác màu của Pink Cat Boo. Vì thế chọn rõ `Dark 2026` để tái tạo màu đã lưu. Đây là kết luận từ file cấu hình và cache; chưa đối chiếu trực tiếp bằng mắt vì máy nguồn đang khóa màn hình lúc khảo sát.

Không kết luận theme đang dùng chỉ từ danh sách extension đã cài hoặc từ `preferredDarkColorTheme`. Pink Cat Boo có nền editor `#202330`, sidebar `#2d2f42` và status bar `#f3b4bf`; đó là một giao diện khác.

## 1. Kiểm tra và sao lưu máy nhà

1. Kiểm tra VS Code đã cài, phiên bản và CLI `code` có trong PATH chưa. Nếu chưa có CLI, tìm bản VS Code đã cài để dùng CLI đi kèm. Nếu chưa có VS Code, cài bản Microsoft chính thức bằng cách phù hợp với máy.
2. Xác định **profile và cửa sổ repo thực sự đang dùng**. Dùng `Preferences: Open User Settings (JSON)` trong cửa sổ đó để xác định đúng settings. Nếu dùng Remote/WSL/Container, kiểm tra thêm remote settings và cài theme/icon ở phía giao diện local khi cần.
3. Sao lưu `settings.json` của profile đó thành file có timestamp, ví dụ `settings.before-home-setup-YYYYMMDD-HHMMSS.json`, ở ngoài repo. Nếu file chưa tồn tại, ghi nhận điều đó để hoàn tác chính xác. Ghi lại phiên bản VS Code, danh sách extension và các settings sẽ thay đổi.
4. Kiểm tra `.vscode/settings.json`, file `.code-workspace`, remote settings và language-specific settings hiện có vì chúng có thể ghi đè user settings. Không ghi đè toàn bộ file hoặc bỏ các thiết lập dự án không liên quan.
5. Đọc settings theo JSONC (có comment/trailing comma). Merge khóa cụ thể bằng công cụ phù hợp hoặc Settings UI; không dùng bộ đọc JSON thuần rồi làm mất dữ liệu/comment một cách âm thầm.

Đường dẫn user settings thông thường của profile Default:

| Hệ điều hành | Đường dẫn |
| --- | --- |
| Windows | `%APPDATA%\Code\User\settings.json` |
| macOS | `~/Library/Application Support/Code/User/settings.json` |
| Linux | `~/.config/Code/User/settings.json` |

Profile khác có đường dẫn riêng; các đường dẫn trên chỉ là gợi ý tìm kiếm.

## 2. Cài extension giao diện

Lệnh dưới đây dùng CLI của VS Code và profile Default. Với profile khác, nhắm đúng profile bằng tùy chọn CLI tương ứng sau khi kiểm tra `code --help`.

```powershell
code --install-extension PKief.material-icon-theme@5.41.0
code --install-extension ftsamoyed.theme-pink-cat-boo@1.3.0
code --list-extensions --show-versions
```

Material Icons phục vụ giao diện chính. Pink Cat Boo giữ lựa chọn theme tối ưu tiên của máy nguồn và cho phép người dùng chuyển sang sau này. Không cần cài Dracula hoặc Cute Theme để đạt giao diện đích.

Nếu phiên bản extension được chỉ định không còn tải được, báo rõ và dùng bản khả dụng sau khi ghi nhận chênh lệch. Không báo đã khớp phiên bản nếu chưa kiểm tra. `Dark 2026` là theme tích hợp, không cần extension cùng tên từ bên thứ ba.

Nếu VS Code máy nhà không có `Dark 2026`, kiểm tra phiên bản và cập nhật bằng nguồn chính thức. Không thay âm thầm bằng `Dark Modern`: nền của Dark Modern trên bản nguồn là `#1F1F1F`, khác mục tiêu. Nếu chưa cập nhật được, báo phần này chưa đạt. Không bắt buộc hạ phiên bản VS Code chỉ để khớp số phiên bản nguồn.

## 3. Merge cấu hình giao diện

Merge các khóa sau vào **User Settings của profile đang dùng**. Đây là cấu hình tái tạo có chọn rõ giá trị mặc định, không phải bản sao nguyên văn user settings nguồn.

```json
{
  "workbench.colorTheme": "Dark 2026",
  "workbench.preferredDarkColorTheme": "Pink Cat Boo",
  "window.autoDetectColorScheme": false,
  "workbench.iconTheme": "material-icon-theme",
  "editor.fontFamily": "Consolas, 'Courier New', monospace",
  "editor.fontSize": 14,
  "editor.fontWeight": "normal",
  "editor.lineHeight": 0,
  "editor.letterSpacing": 0,
  "editor.fontLigatures": false,
  "window.zoomLevel": 0,
  "workbench.sideBar.location": "left",
  "workbench.panel.defaultLocation": "bottom"
}
```

Các giá trị font và zoom trên là baseline từ mặc định bản nguồn, chưa đo font render hay zoom riêng của từng cửa sổ. Trên Windows, kiểm tra Consolas thực sự tồn tại. Trên macOS/Linux, kiểm tra font hợp lệ người dùng đã có; nếu thiếu Consolas, báo cần người dùng cung cấp/cài font từ nguồn có quyền sử dụng. Không tự tải font từ nguồn không rõ. Font thay thế không thể được báo là giống hoàn toàn.

Kiểm tra setting `workbench.experimental.modernUI` có được phiên bản máy nhà hỗ trợ không; nếu có, đặt `true`. Không thêm khóa này nếu Settings báo không tồn tại. Nếu phiên bản mới đã đổi cơ chế bố cục, báo chênh lệch và dùng tùy chọn tương đương được editor hỗ trợ.

Kiểm tra các override hiện có như `workbench.colorCustomizations`, `editor.tokenColorCustomizations`, `editor.semanticTokenColorCustomizations`, font theo ngôn ngữ và material icon customizations. Máy nguồn không có các override này trong user settings. Sao lưu trước khi bỏ **những override giao diện gây lệch** trên máy nhà; giữ các thiết lập không liên quan. Nếu workspace đang ghi đè giao diện, giải quyết có mục tiêu và ghi rõ thay đổi.

Không chép `globalStorage`, `workspaceStorage` hoặc cơ sở dữ liệu trạng thái từ máy nguồn sang máy nhà. Chúng chỉ được dùng làm bằng chứng khảo sát, không phải gói cấu hình di động.

## 4. Chỉnh bố cục bằng giao diện

1. Chạy `Developer: Reload Window` khi cần để nạp extension/settings.
2. Mở Explorer ở sidebar bên trái. Đặt panel hiện có xuống dưới bằng lệnh `View: Move Panel To Bottom` hoặc menu bố cục tương đương. `workbench.panel.defaultLocation` chỉ là mặc định, không bảo đảm di chuyển panel đã lưu ở vị trí khác.
3. Để activity bar bên trái, status bar hiển thị, secondary sidebar ẩn. Kéo sidebar rộng khoảng 286 px nếu màn hình cho phép; không yêu cầu khớp pixel khi độ phân giải/DPI khác.
4. Giữ một editor group làm baseline; mở terminal ở panel dưới nếu cần đối chiếu. Tab nào đang mở, chiều cao terminal, terminal sessions và nội dung terminal là trạng thái làm việc, không cần sao chép.

Máy nguồn không ghi đè font hay bảng màu terminal trong user settings. Để terminal nhận màu của theme; shell prompt phụ thuộc shell/profile riêng, chưa được khảo sát đầy đủ. Không cài thêm shell theme để suy đoán.

## 5. Hỗ trợ tô màu cú pháp cho repo

Để màu code Python gần máy nguồn, kiểm tra/cài hai extension đã có trên máy nguồn:

```powershell
code --install-extension ms-python.python@2026.10.0
code --install-extension ms-python.vscode-pylance@2026.4.1
```

Nếu cần cài bản khác do tương thích, ghi lại bản thực tế. Giữ semantic highlighting theo theme, trừ khi đang xử lý override cũ gây lệch. Không cần cài toàn bộ extension AI, Git, REST, Terraform hay formatter của máy nguồn để đạt mục tiêu giao diện. Không sao chép credentials, đường dẫn interpreter hoặc terminal profile tuyệt đối của máy nguồn.

## 6. Kiểm tra và bàn giao

Mở cùng repo, chọn đúng language mode và kiểm tra ít nhất:

- `app/mock_jira.py`: màu Python, comment, string, keyword và type/semantic tokens sau khi Pylance nạp xong.
- `requirements.txt`: file văn bản và icon trong Explorer.
- Tài liệu Markdown này: màu Markdown và giao diện chung.

Tiêu chí hoàn thành:

- Theme thực tế được chọn là `Dark 2026`; icon theme là `Material Icon Theme`.
- Nền editor `#121314`, sidebar/status bar `#191A1B`, không có status bar hồng của Pink Cat Boo. Kiểm tra màu do theme cung cấp và các override; trạng thái debug/remote/selection có thể tạo màu riêng.
- Editor font 14 px, Consolas nếu có; zoom của cửa sổ đã kiểm tra ở mức 0. Trên Windows có thể dùng `View: Reset Zoom` để bỏ zoom riêng đã lưu.
- Sidebar trái, panel dưới và secondary sidebar ẩn; các settings áp dụng không hiện cảnh báo khóa không hỗ trợ.
- Ghi lại phiên bản editor/extensions, file settings đã sửa, vị trí backup và mọi phần chưa khớp. Nếu chụp ảnh đối chiếu, tránh để lộ secrets trong editor/terminal.

Chạy lại quy trình không được tạo settings trùng hoặc làm mất cấu hình không liên quan. Không cần chạy API tests chỉ vì thay đổi cấu hình giao diện.

## Hoàn tác

Đóng hoặc reload cửa sổ sau khi khôi phục các khóa đã sửa từ backup. Nếu có thay đổi settings mới của người dùng sau lần backup, merge ngược từng khóa thay vì khôi phục toàn bộ file. Với file settings vốn không tồn tại, chỉ gỡ các khóa quy trình này đã tạo và giữ các khóa người dùng thêm sau đó. Chỉ gỡ extension do quy trình này cài mới nếu người dùng muốn; không gỡ extension vốn có sẵn. Khôi phục lựa chọn theme, icon, zoom và bố cục cũ theo ghi nhận ban đầu.

## Prompt dùng ngay trên máy nhà

> Đọc `VSCODE_HOME_SETUP.md` trong repo và thực hiện thiết lập VS Code theo tài liệu. Kiểm tra máy/profile thực tế, sao lưu rồi merge cấu hình, cài extension cần thiết và kiểm tra giao diện. Ưu tiên theme Dark 2026 cùng Material Icon Theme. Tự xử lý các bước thông thường trong phạm vi đã yêu cầu; báo rõ khác biệt hoặc bước bị chặn. Không sửa code ứng dụng. Kết thúc bằng kết quả kiểm tra và cách hoàn tác.
