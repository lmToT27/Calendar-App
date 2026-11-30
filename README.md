# CAL

CAL là ứng dụng lịch và nhắc việc desktop tối giản, ưu tiên thao tác bằng bàn phím,
hoạt động offline và lưu toàn bộ dữ liệu trên máy người dùng.

Mục tiêu trải nghiệm cuối cùng:

```text
Mở CAL → N → "Meeting với Tuấn thứ 6 15:00" → Enter → xong
```

> Trạng thái hiện tại: MVP M0–M8 đã hoàn thành. CAL có Day/Week/Month view,
> Quick Add, recurrence, reminder chạy nền, settings, backup và import/export ICS.

## 1. Chức năng hiện có

### Dùng được trên giao diện

- Timeline một ngày với trục 24 giờ và cuộn dọc.
- Week view và Month view (`1`/`2`/`3` để chuyển nhanh).
- Hàng riêng cho event cả ngày.
- Hiển thị event theo giờ local và cắt event kéo dài qua ranh giới ngày.
- Đường đỏ biểu diễn thời gian hiện tại.
- Điều hướng ngày và chọn event bằng bàn phím hoặc chuột.
- Form thêm/sửa event có validation; xóa event có xác nhận.
- Undo/redo thật cho thao tác thêm, sửa và xóa event.
- Command Palette tìm lệnh fuzzy, tô đậm kết quả và chạy được bằng bàn phím.
- Quick Add tiếng Việt có live preview và tô màu phần ngày/giờ/lặp.
- Event lặp hỗ trợ hiển thị, sửa/xóa một lần hoặc toàn bộ chuỗi.
- Reminder popup + `notify-send`, nhắc bù sau sleep, snooze và chạy nền.
- Settings UI, backup định kỳ, single-instance và import/export `.ics`.
- Thanh trạng thái thông báo kết quả lệnh và lỗi.
- Đổi phím tắt qua `keybinds.json`, có kiểm tra cú pháp và xung đột.
- Log lỗi xoay vòng, lỗi callback không làm toàn bộ ứng dụng thoát.

### Core và độ tin cậy

- SQLite CRUD cho event.
- Date parser tiếng Việt cho câu như `Họp mai 9h`, `thứ 6 15:00`,
  `25/10`, `cả ngày`, `hàng tuần`.
- Command Registry và tìm kiếm fuzzy bằng C++.
- `History` cho undo/redo theo mô hình Action.
- Chuyển đổi timestamp UTC/local, gồm ngày chuyển giờ DST.
- Model event dùng chung giữa Python và C++ qua pybind11.

### Ngoài phạm vi hiện tại

- Gói binary portable đa distro/Windows và đồng bộ lịch qua mạng.

## 2. Cài đặt và chạy trên NixOS

Dự án hiện được phát triển với Python 3.13, C++17, CMake, Ninja và pybind11.
Các package cần có trong môi trường Nix:

```nix
let
  calPy = pkgs.python313.withPackages (ps: [
    ps.tkinter
    ps.customtkinter
    ps.pybind11
    ps.pytest
  ]);
in {
  home.packages = [
    calPy
    pkgs.cmake
    pkgs.gcc
    pkgs.ninja
    pkgs.libnotify
  ];
}
```

Build module C++:

```bash
./build.sh
```

Phải build lại sau mỗi lần sửa C++, đổi phiên bản Python minor hoặc đổi ABI.
File extension được xuất thẳng vào package `cal/`, nên không cần đặt
`PYTHONPATH` khi chạy từ thư mục gốc.

Chạy ứng dụng:

```bash
python -m cal
```

Chạy kiểm thử:

```bash
python -m pytest
```

Xem log trực tiếp:

```bash
tail -f ~/.local/state/cal/cal.log
```

### Gõ tiếng Việt với Fcitx5 trên XWayland

Tk nhận tiếng Việt từ Fcitx5 qua XIM. Bật Bamboo hoặc Unikey và bảo đảm CAL
nhận biến môi trường `XMODIFIERS=@im=fcitx`. Trên XWayland, Tk cần font bitmap
X11 để khởi tạo XIM. Lệnh `cal` trong `home.nix` đăng ký thư mục font trước
khi mở ứng dụng nếu phiên đang dùng Fcitx5.

Nếu chạy trực tiếp bằng `python -m cal` trên NixOS, có thể đăng ký font cho
phiên hiện tại bằng các lệnh sau.

```bash
xim_fonts=$(nix-build '<nixpkgs>' -A font-misc-misc --no-out-link) &&
  xset fp+ "$xim_fonts/share/fonts/X11/misc"
XMODIFIERS=@im=fcitx python -m cal
```

Nếu CAL đang chạy, dùng `Ctrl+Q` để thoát trước khi mở lại. Bấm `N`, bật bộ
gõ và nhập `tieengs vieetj ` theo Telex. Dấu cách cuối xác nhận chữ đang gõ.

## 3. Hướng dẫn sử dụng hiện tại

| Phím | Chức năng |
|---|---|
| `T` | Quay về hôm nay |
| `Left` | Sang ngày trước |
| `Right` | Sang ngày sau |
| `Up` | Chọn event trước |
| `Down` | Chọn event sau |
| `N` | Mở Quick Add |
| `Shift+N` | Mở biểu mẫu thêm event đầy đủ |
| `E` | Sửa event đang chọn |
| `Delete` | Xóa event đang chọn sau khi xác nhận |
| `Ctrl+Z` | Undo |
| `Ctrl+Shift+Z` hoặc `Ctrl+Y` | Redo |
| `Ctrl+Shift+P` | Mở Command Palette |
| `1` / `2` / `3` | Day / Week / Month view |
| `F2` | Mở Settings |
| `F1` | Hiện danh sách phím tắt trên thanh trạng thái |
| `Ctrl+Q` | Thoát CAL |

Có thể dùng con lăn hoặc scrollbar để cuộn Timeline. Nhấn chuột vào một khối
event để chọn nó. Event được chọn có nền sáng và viền trắng hơn.

Trong Command Palette, nhập một phần tên lệnh không dấu vẫn tìm được lệnh tiếng
Việt có dấu. Dùng `Up`/`Down` để chọn, `Enter` để chạy, `Escape` để đóng; cũng có
thể trỏ chuột và nhấn vào kết quả. Phím tắt hiển thị bên phải là cấu hình đang
có hiệu lực từ `keybinds.json`.

Lệnh `debug.error` không có phím mặc định; nó tồn tại để kiểm tra cơ chế bắt và
hiển thị lỗi trong quá trình phát triển.

### Tùy chỉnh phím

CAL đọc file:

```text
~/.config/cal/keybinds.json
```

Ví dụ:

```json
{
  "nav.today": "H",
  "nav.prev": ["Left", "PageUp"],
  "nav.next": ["Right", "PageDown"],
  "event.select_previous": "Up",
  "event.select_next": "Down",
  "debug.error": null
}
```

Giá trị có thể là một chuỗi, danh sách chuỗi hoặc `null` để bỏ gán. Nếu một mục
sai, CAL bỏ riêng mục đó và dùng phím mặc định. Nếu file JSON hỏng, CAL dùng toàn
bộ mặc định và báo lỗi trên thanh trạng thái.

## 4. Dữ liệu và quy ước thời gian

### Đường dẫn

| Dữ liệu | Đường dẫn mặc định |
|---|---|
| Database | `~/.local/share/cal/cal.db` |
| Backup database | `~/.local/share/cal/backups/` |
| Cấu hình | `~/.config/cal/` |
| Log | `~/.local/state/cal/cal.log` |

Các biến `XDG_DATA_HOME`, `XDG_CONFIG_HOME` và `XDG_STATE_HOME` được tôn trọng
nếu đã thiết lập.

### Event có giờ

`start_ts` và `end_ts` là epoch UTC theo giây. Khi hiển thị, chúng được đổi sang
giờ local của máy. Khoảng thời gian dùng quy ước `[start_ts, end_ts)` — đầu vào
được tính, đầu cuối không được tính.

### Event cả ngày

Event cả ngày biểu diễn ngày lịch, không phải một thời điểm local:

- `start_ts`: 00:00 UTC của ngày bắt đầu.
- `end_ts`: 00:00 UTC của ngày sau ngày cuối cùng.
- Khi đọc phải dùng ngày UTC, không gọi `fromtimestamp()` theo timezone local.

Quy ước này tránh event cả ngày bị đổi sang ngày trước/sau khi máy đổi timezone.

### DST

Ranh giới một ngày local được tính từ hai mốc nửa đêm độc lập. Vì vậy ngày đổi
giờ có thể dài 23 hoặc 25 giờ thay vì luôn giả định 86.400 giây.

## 5. Kiến trúc

```text
cal/
├── __main__.py              # điểm vào chương trình
├── _core*.so                # module C++ được build bằng pybind11
├── _core.pyi                # type stub cho editor
├── core/
│   ├── commands.py          # Command Registry, Action, History, fuzzy bridge
│   ├── database.py          # schema, migration, backup và CRUD SQLite
│   ├── dateparser.py        # parser ngày/giờ tiếng Việt
│   ├── event_actions.py     # Action thêm/sửa/xóa có undo/redo
│   ├── recurrence.py        # RRULE + mở rộng occurrence an toàn với DST
│   ├── reminder.py          # quét nhắc bù, firing và snooze
│   ├── quickadd.py          # ParseResult → Event
│   ├── settings.py          # settings JSON có validate + atomic write
│   ├── single_instance.py   # lock + tín hiệu hiện cửa sổ
│   ├── ics.py               # import/export iCalendar
│   ├── keybinds.py          # chuẩn hóa và kiểm tra keybind JSON
│   ├── logsetup.py          # rotating log
│   ├── models.py            # Event Python ↔ Event C++
│   ├── paths.py             # đường dẫn XDG
│   └── timeutil.py          # local/UTC/all-day/DST
└── ui/
    ├── app.py               # cửa sổ chính và đăng ký lệnh
    ├── ctk.py               # import tương thích CustomTkinter trên Nix
    ├── event_form.py        # form CRUD tạm và validation độc lập UI
    ├── keymap.py            # Tk KeyPress → phím chuẩn của CAL
    ├── palette.py           # Command Palette, tìm kiếm và tô đậm kết quả
    ├── quickadd.py          # live preview parser
    ├── settings.py          # Settings UI
    ├── reminder_popup.py    # popup snooze/dismiss
    ├── views/timeline.py    # Timeline Canvas một ngày
    └── views/grid.py        # Week/Month Canvas

cpp/
├── bindings.cpp             # pybind11 bindings
├── event.hpp                # Event C++17
├── search.{hpp,cpp}         # fuzzy search bằng dynamic programming
├── layout.{hpp,cpp}         # xếp cột event trùng giờ
└── recurrence.{hpp,cpp}     # recurrence planner theo ngày
```

Nguyên tắc phân tầng:

- Python quản lý UI, I/O, SQLite và orchestration.
- C++ chỉ xử lý dữ liệu được truyền vào, không tự đọc/ghi file.
- UI không nên sửa database trực tiếp; thao tác thay đổi dữ liệu đi qua
  `Action` và `History` để có undo/redo.
- Logic tính toán được tách khỏi Canvas/Tk để có thể unit test không cần display.

## 6. Luồng hoạt động chính

### Khởi động

```mermaid
flowchart TD
    A[python -m cal] --> B[Thiết lập rotating log]
    B --> C[Mở SQLite database]
    C --> D[Kiểm tra PRAGMA user_version]
    D --> E[Backup nếu cần migration]
    E --> F[Tạo App + CommandRegistry + History]
    F --> G[Nạp keybinds.json]
    G --> H[Timeline truy vấn event của ngày]
    H --> I[Tách all-day và timed event]
    I --> J[Vẽ Canvas và vào Tk mainloop]
```

### Xử lý bàn phím

```mermaid
flowchart LR
    A[Tk KeyPress] --> B[event_to_spec]
    B --> C{Đang nhập text?}
    C -->|Có| D[Lọc phím ký tự thường]
    C -->|Không| E[Registry tìm command]
    D --> E
    E --> F[registry.run]
    F --> G[Callback điều hướng/chọn/sửa]
    F -->|Exception| H[Log traceback + thanh trạng thái]
```

Chỉ có một binding `KeyPress` ở cửa sổ chính. Caps Lock và Num Lock không làm
thay đổi phím chuẩn. Khi focus ở ô nhập, chữ thường được dành cho việc gõ; chỉ
Ctrl/Alt, Escape và F1–F12 tiếp tục kích hoạt command.

### Hiển thị Timeline

1. Tính khoảng UTC bao phủ cả ngày local và quy ước all-day UTC.
2. Gọi `Database.events_in_range()`.
3. Lọc event all-day theo ngày UTC; lọc timed event theo giao khoảng.
4. Sắp xếp event theo thời điểm bắt đầu.
5. Đổi phút trong ngày thành tọa độ Canvas.
6. Cắt event ở biên ngày và đảm bảo event rất ngắn vẫn có chiều cao tối thiểu.
7. Vẽ event, selection, đường thời gian hiện tại và cập nhật mỗi phút.

## 7. Logic và thuật toán quan trọng

### Date parser tiếng Việt

Parser chạy theo pipeline nhận dạng có thứ tự:

1. Chuẩn hóa NFC, lowercase và bỏ dấu nhưng giữ nguyên số ký tự.
2. Nhận khoảng giờ, all-day, recurrence, ngày cụ thể/tương đối, thứ và giờ.
3. Đánh dấu span đã dùng để các regex sau không nhận chồng lên nhau.
4. Giải quyết ngày dựa trên `now`, gồm giờ đã qua và “tuần sau”.
5. Xóa span thời gian khỏi câu để thu được title.

Việc giữ nguyên độ dài chuỗi chuẩn hóa cho phép vị trí parser trả về ánh xạ
trực tiếp lên câu gốc, phục vụ tô màu live preview sau này.

### Fuzzy search C++

Query được bỏ khoảng trắng và phải là subsequence của candidate. Với query dài
`k` và candidate dài `n`, dynamic programming xét alignment với độ phức tạp
`O(k·n²)`.

Điểm số hiện tại:

- `+10` nếu ký tự khớp ở đầu từ.
- `+8` nếu khớp liền ký tự trước.
- Trừ số ký tự bị bỏ qua giữa hai lần khớp.
- Trừ tối đa 3 điểm cho khoảng trống trước ký tự đầu.

Kết quả được xếp theo điểm giảm dần, candidate ngắn hơn trước, rồi theo thứ tự
đăng ký. C++ trả cả vị trí ký tự để UI Command Palette có thể tô đậm.

### Truy vấn event giao khoảng

Timed event được lấy khi nó giao `[start, end)`. Event lặp có `rrule` và bắt đầu
trước cuối khoảng cũng được lấy để recurrence engine mở rộng ở milestone M5.
Điều kiện SQL được thiết kế để giữ cả event có độ dài bằng 0 nằm trong khoảng.

### Migration và backup

Phiên bản schema nằm trong `PRAGMA user_version`. Trước migration từ database
đã có dữ liệu, CAL dùng SQLite backup API tạo bản sao rồi mới chạy migration
trong transaction. Database mới hơn code sẽ bị từ chối để tránh làm hỏng dữ liệu.

### Undo/redo

Mỗi thay đổi là một `Action` có `do()` và `undo()`. `History.perform()` chỉ đưa
action vào undo stack sau khi `do()` thành công. Tương tự, lỗi trong undo/redo
không làm thay đổi stack. Một action mới sẽ xóa redo stack.

### Keybind resolution

Phím được chuẩn hóa về dạng như `Ctrl+Shift+P`. Override của người dùng được
trộn lên mặc định. Nếu override tạo xung đột, toàn bộ override liên quan được
hoàn nguyên về mặc định thay vì để hai command cùng nhận một phím.

### Chọn event

Thứ tự chọn là all-day trước, sau đó timed event theo thời gian. `Down` bắt đầu
từ event đầu, `Up` bắt đầu từ event cuối. Khi đến biên, selection được giữ ở
event đầu/cuối thay vì quay vòng. Timeline tự cuộn để timed event được chọn nằm
trong viewport.

## 8. Kiểm thử

Test suite hiện bao phủ:

- Database, migration, backup và query khoảng.
- Python/C++ event round-trip.
- Date parser và span Unicode tiếng Việt.
- Key parser, keybind conflict và Tk key dispatch.
- Command Registry, History và fuzzy search.
- Fuzzy search C++ đối chiếu brute-force.
- Chuyển đổi timezone, all-day và ngày DST 23/25 giờ.
- Timeline filtering, tọa độ, clipping và selection.
- Chuyển đổi/validation form event và CRUD Action qua undo/redo.
- Trạng thái, điều hướng và phân đoạn tô đậm của Command Palette.
- Workaround font CustomTkinter trên Nix.
- C++ overlap layout và recurrence qua DST, `COUNT`, `UNTIL`, `BYDAY`.
- Exception từng occurrence, reminder firing/snooze, settings và single-instance.
- Import/export iCalendar.

Canvas rendering vẫn cần kiểm tra trực quan sau thay đổi UI.

## 9. Khả năng chạy trên Windows

### Kết luận ngắn

CAL **chưa chạy tốt trên Windows theo kiểu clone rồi chạy ngay**. Phần lớn core
và UI có tính portable, nên bản hiện tại có thể chạy sau khi tự cài dependency
và build đúng module C++; tuy nhiên Windows chưa phải nền tảng được hỗ trợ hoặc
được test chính thức.

| Thành phần | Đánh giá trên Windows |
|---|---|
| Python 3.13, dataclass, SQLite | Tương thích |
| Tkinter và CustomTkinter | Tương thích |
| Date parser, command/history | Tương thích |
| C++17 và pybind11 | Có thể build bằng MSVC/MinGW |
| `build.sh` | Không chạy native trong PowerShell/cmd |
| CMake output hiện tại | Cần cấu hình output `.pyd` cho Windows/multi-config |
| Đường dẫn XDG | Chạy được nhưng không dùng `%APPDATA%`/`%LOCALAPPDATA%` chuẩn Windows |
| Key modifier từ Tk | Logic đang dựa trên bitmask X11; cần test/sửa Alt trên Windows |
| Notification tương lai | `notify-send` chỉ dành cho Linux |
| Nix/Home Manager setup | Chỉ dành cho Linux/NixOS |

Để hỗ trợ Windows chính thức cần tối thiểu:

1. Thêm `build.ps1` hoặc packaging chuẩn cho extension `.pyd`.
2. Cập nhật CMake với `RUNTIME_OUTPUT_DIRECTORY` và cấu hình multi-config.
3. Thêm cách cài dependency ngoài Nix và CI chạy trên Windows.
4. Dùng `%APPDATA%`/`%LOCALAPPDATA%` cho config, data và log.
5. Kiểm thử/điều chỉnh bitmask Ctrl/Alt/Shift của Tk trên Windows.
6. Dùng Windows Toast Notification thay cho `notify-send` khi làm reminder.

Nếu chạy trong WSL, phần build Linux dễ hơn nhưng GUI, launcher, notification
và tích hợp desktop sẽ không tự nhiên như ứng dụng Windows native.

## 10. Quy ước phát triển

- Sau khi sửa C++: chạy `./build.sh` trước test.
- Khi thêm API C++ binding: cập nhật `cal/_core.pyi`.
- Mỗi bug fix hoặc tính năng phải có test cho logic có thể tách khỏi UI.
- Không thao tác widget Tk từ thread phụ; dùng `after()` hoặc queue.
- Không đọc/ghi file từ C++ core.
- Không commit database, extension build khác ABI, cache hoặc log cá nhân.
