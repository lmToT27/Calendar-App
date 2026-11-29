# CAL — Development Plan & Status (Python + C++ Edition, v4)

> Cập nhật: 2026-11-29 · Tiến độ: **MVP hoàn thành (M0–M8)**

## 0. Cách làm việc (working agreement)

- Môi trường: NixOS, mọi gói khai báo trong `home.nix`. **Không** dùng venv, **không** dùng flake devShell.
- Vai trò: trợ lý coding triển khai Python/C++/CMake/binding/stub/test; chủ dự án review, kiểm tra GUI trên desktop thật và quyết định hướng đi.
- Mỗi milestone chia thành bước nhỏ; mỗi bước kết thúc bằng: build (nếu có C++) → `python -m pytest` → (nếu có GUI) checklist kiểm tra tay → commit.
- Phạm vi hiện tại: chạy tốt trên máy cá nhân. Đóng gói/public để sau MVP.

Lệnh thường dùng:

```bash
./build.sh              # build lại .so (BẮT BUỘC sau khi sửa C++)
python -m pytest        # chạy toàn bộ test
python -m cal           # chạy app
tail -f ~/.local/state/cal/cal.log
```

## 1. Định nghĩa project

CAL là một desktop calendar/reminder app tối giản, chạy offline hoàn toàn.

Tạo một event nhanh nhất có thể, nhưng vẫn có đầy đủ khả năng của một desktop calendar thực sự.

Workflow lý tưởng: Mở CAL → `N` → "Meeting với Tuấn thứ 6 15:00" → Enter → Done.

Chuột được hỗ trợ đầy đủ, nhưng bàn phím là đường đi nhanh nhất.

**Thứ tự ưu tiên khi phải chọn:** UX → Core correctness → Data reliability → Keyboard workflow → Reminder reliability → Visual polish → Extra features.

## 2. Công nghệ & nguyên tắc

1. Python quản lý UI và I/O; C++ xử lý logic lõi và thuật toán nội bộ, nối qua pybind11.
2. Hạn chế thư viện ngoài, ưu tiên thư viện chuẩn Python.
3. Không framework web, không ORM, không server, không network, không telemetry.

| Thành phần | Lựa chọn |
|---|---|
| UI | Python 3.13 + CustomTkinter (Tkinter làm nền) |
| Core engine | C++17 + pybind11 |
| Database | SQLite qua `sqlite3` (stdlib) |
| Settings / keybinds | `json` (stdlib) |
| Build | CMake + Ninja, gói trong `build.sh` |
| Môi trường | NixOS, gói qua `home.nix` |
| Test | `pytest` |
| Thông báo | popup Tk + `notify-send` (libnotify) |

```nix
let
  calPy = pkgs.python313.withPackages (ps: [
    ps.tkinter ps.customtkinter ps.pybind11 ps.pytest
  ]);
in {
  home.packages = [ calPy pkgs.cmake pkgs.gcc pkgs.ninja pkgs.libnotify ];
}
```

Quy ước build:

- CMake xuất `.so` thẳng vào package: `cal/_core*.so`, import bằng `from cal import _core`. Chạy `python -m cal` từ gốc repo, không cần `PYTHONPATH`.
- Khi nixpkgs đổi minor version Python, phải build lại `.so` (tên file chứa `cpython-313`).
- Editor: `cal/_core.pyi` (stub cho Pylance, **phải cập nhật mỗi khi thêm hàm/class vào binding**) và `.vscode/settings.json` trỏ `C_Cpp.default.compileCommands` tới `build/compile_commands.json`.

## 3. Kiến trúc & cấu trúc thư mục

Quy tắc:

- UI không gọi trực tiếp Database ở tầng thấp; thao tác sửa dữ liệu đi qua `Action` + `History` (undo/redo).
- C++ không đọc/ghi file; chỉ nhận/trả struct do Python truyền (bản sao qua ranh giới).
- Exception từ C++/lệnh được bắt ở `registry.run()`, log kèm traceback, UI hiện thông báo gọn ở thanh trạng thái.

Cấu trúc hiện tại:

```
Calendar-App/
├─ AGENT.md  README.md  home.nix  build.sh  CMakeLists.txt  pytest.ini
├─ cpp/
│  ├─ event.hpp  bindings.cpp  search.hpp  search.cpp
│  └─ layout.{hpp,cpp}  recurrence.{hpp,cpp}
├─ cal/
│  ├─ __main__.py  _core.pyi
│  ├─ core/  paths.py  models.py  database.py  dateparser.py  recurrence.py
│  │         keybinds.py  commands.py  logsetup.py  reminder.py  timeutil.py
│  │         settings.py  quickadd.py  single_instance.py  ics.py
│  └─ ui/    app.py  keymap.py  palette.py  quickadd.py  settings.py
│            reminder_popup.py  event_form.py  views/{timeline,grid}.py
└─ tests/  334 test bao phủ core, C++, DB, parser, UI logic và reliability
```

Đường dẫn dữ liệu (XDG): config `~/.config/cal/{settings,keybinds}.json` · dữ liệu `~/.local/share/cal/cal.db` · backup `~/.local/share/cal/backups/` · log `~/.local/state/cal/cal.log` (xoay vòng).

## 4. Quyết định kỹ thuật đã chốt

**Thời gian & dữ liệu**
- `start_ts`, `end_ts`: epoch UTC (int giây), hiển thị theo múi giờ local; `end_ts >= start_ts`.
- Event cả ngày (`all_day = 1`): coi là *ngày*, không phải thời điểm. `start_ts` = 00:00 UTC của ngày bắt đầu, `end_ts` = 00:00 UTC của ngày **sau** ngày cuối (end loại trừ). Hiển thị đọc bằng `datetime.fromtimestamp(ts, UTC).date()`, không đổi sang giờ local.
- Schema v1: `events`, `reminders(event_id, offset_min, fired_at)`, `exceptions(event_id, occurrence_ts, kind IN ('skip','override'), override_event)`. Migration bằng `PRAGMA user_version`; backup DB trước mỗi migration (bằng sqlite backup API).
- `Database.events_in_range(s, e)`: event giao với `[s, e)` **cộng mọi event lặp bắt đầu trước `e`** (việc mở rộng lần lặp làm ở recurrence, M5).
- Python `Event` (dataclass, `models.py`) ↔ C++ `cal::Event` (`event.hpp`, dùng `std::optional` cho `id` và `rrule`); chuyển đổi bằng `to_core()` / `from_core()`.

**Date Parser (Python, `dateparser.py`)**
- `normalize()` giữ nguyên độ dài ký tự (lowercase, bỏ dấu, `đ→d`) nên span của chuỗi chuẩn hoá ánh xạ trực tiếp lên chuỗi gốc (dùng cho tô màu preview).
- Có ngày không có giờ → cả ngày. Có giờ không có ngày → hôm nay, hoặc ngày mai nếu giờ đã qua. Thứ → lần sắp tới (kể cả hôm nay, trừ khi giờ đã qua). `tuần sau/tới` đứng riêng = +7 ngày; kèm thứ = thứ đó của tuần Thứ 2–CN kế tiếp. Ngày không năm → lần sắp tới. Mặc định 60 phút; khoảng giờ có end < start thì end sang ngày hôm sau.
- `mai` chỉ tính là "ngày mai" khi viết thường (tránh nhầm tên "Mai"); `mốt` chỉ khi có dấu (tránh nhầm "một"). Chuỗi vô nghĩa không bao giờ làm crash.
- Output là datetime *naive local*; việc đổi sang epoch UTC (và quy ước all-day) làm ở helper riêng (xem M3b/M4).

**Command Registry & phím (`commands.py`, `keybinds.py`)**
- Phím dạng chuỗi chuẩn: `Ctrl+Shift+P`, `N`, `Delete`, `F5`. Hỗ trợ chữ, số, F1–F12, Enter/Escape/Delete/Backspace/Tab/Space, mũi tên, Home/End/PageUp/PageDown.
- `keybinds.json`: giá trị là chuỗi, danh sách chuỗi, hoặc `null` (bỏ gán). File hỏng → dùng toàn bộ mặc định + báo lỗi. Mục sai → bỏ riêng mục đó. Cấu hình gây trùng phím bị từ chối nguyên cả mục (lệnh quay về mặc định); hoán đổi phím giữa hai lệnh vẫn hợp lệ.
- `History`: `perform(action)` / `undo()` / `redo()`; `do`/`undo` ném lỗi thì ngăn xếp không đổi. Lệnh sửa dữ liệu tạo `Action` (`label`, `do()`, `undo()`) rồi gọi `history.perform`.
- `registry.search(query, limit)`: chuẩn hoá tiếng Việt (bỏ dấu, hoa/thường) → gọi `_core.fuzzy_search` → `SearchHit(command, score, positions)`; `merge_positions()` gộp vị trí liền nhau để tô đậm. Tiêu đề lệnh được ép về NFC khi đăng ký.

**Fuzzy search (C++, `search.cpp`)**
- Query bỏ khoảng trắng; rỗng → trả mọi candidate theo thứ tự gốc, `score = 0`. `limit <= 0` → rỗng.
- Điểm một alignment: +10 mỗi ký tự khớp ở đầu từ (đầu chuỗi hoặc sau `" _-/.:"`); +8 nếu khớp liền sát ký tự trước; −(khoảng trống) giữa hai ký tự khớp; −min(p₀, 3) cho khoảng trống trước ký tự đầu. Điểm candidate = max trên mọi alignment (quy hoạch động, O(k·n²)).
- Thứ tự kết quả: điểm giảm → độ dài candidate tăng → index tăng. Test brute force trong `tests/test_search.py` giữ các hằng số điểm khớp với C++.

**UI (`ui/app.py`, `ui/keymap.py`)**
- Một binding `<KeyPress>` duy nhất ở cửa sổ chính: `event_to_spec()` đổi sự kiện Tk thành chuỗi chuẩn (bỏ qua Caps Lock/NumLock, nên không lo Caps Lock), rồi `registry.find_by_key()`.
- Đang gõ trong ô nhập thì chỉ phím có Ctrl/Alt, Escape, F1–F12 mới kích hoạt lệnh.
- `registry.on_error` → thanh trạng thái (đỏ, tự tắt); lỗi bất ngờ trong callback Tk (`report_callback_exception`) → log + thanh trạng thái, app không chết.
- Đóng cửa sổ mặc định = ẩn xuống nền; `Ctrl+Q` thoát hẳn. Instance thứ hai gửi tín hiệu hiện cửa sổ cũ.

## 5. Lộ trình và trạng thái

### ✅ M0 — Foundation
- [x] `home.nix`, `build.sh`, `CMakeLists.txt`, module pybind11, `pytest.ini`
- [x] `python -m cal` import được `cal._core`, pytest xanh

### ✅ M1 — Data
- [x] Schema + migration + backup, `database.py` CRUD, `events_in_range`
- [x] C++ `Event` + binding + `sort_events`, test round-trip Python ↔ C++

### ✅ M2 — Parser & Command Registry
- [x] M2a `DateParser` V1 (80+ test case)
- [x] M2b `CommandRegistry`, `History`, `keybinds.json` + validate
- [x] M2c C++ fuzzy search (có test brute force)
- [x] M2d `registry.search()` hiểu tiếng Việt

### ✅ M3 — First usable CAL & Command Palette
- [x] Timeline, điều hướng/chọn event, CRUD Action + undo/redo và Command Palette.

### ✅ M4 — Quick Add
- [x] `N` mở live preview có tô màu; parser hỗ trợ buổi, thời lượng, ngày chữ, `COUNT`/`UNTIL`; chuyển đổi UTC/all-day và lưu qua Action.

### ✅ M5 — Calendar completeness
- [x] Day/Week/Month view, C++ overlap layout và recurrence planner, DST test, occurrence exception và lựa chọn “lần này/toàn bộ”.

### ✅ M6 — Reminder
- [x] Poll trên Tk main thread, quét bù, firing theo occurrence, snooze bền vững, popup + `notify-send`, single instance và chạy nền.

### ✅ M7 — Production quality
- [x] Settings UI/validation/atomic write, exception boundary/logging và backup định kỳ.

### ✅ M8 — Daily driver
- [x] Launcher `cal`, desktop entry và systemd user service tùy chọn trong `home.nix`.

### Sau MVP
- [x] Import/export `.ics`
- Đóng gói để public: `buildPythonApplication` (chính trên Nix), PyInstaller cho distro khác (build trong container/CI; binary build trên NixOS gắn với `/nix/store` nên không portable)
- Hỗ trợ distro khác

## 6. Thứ tự đã triển khai

M3 Timeline/CRUD/Palette → M4 Quick Add → M5 Week/Month/recurrence → M6 Reminder → M7 reliability → M8 launcher.

## 7. Định nghĩa MVP

| Tiêu chí | Trạng thái |
|---|---|
| Thêm/Xoá/Sửa hoàn toàn bằng phím, có undo/redo | ✅ |
| Command Palette (Ctrl+Shift+P) | ✅ |
| Đổi phím qua `keybinds.json`, có validate | ✅ |
| Quick Add có live preview, phản hồi tức thì | ✅ |
| C++ xử lý xếp chồng lịch và mở rộng recurrence | ✅ |
| Reminder không sót sau khi khởi động lại hoặc sleep | ✅ |
| Có test cho parser, DB, layout, recurrence | ✅ |
| Chạy được bằng lệnh `cal` từ `home.nix` | ✅ |

## 8. Rủi ro & lưu ý

- **Wayland/XWayland:** Tk chạy qua XWayland (cần bật XWayland; với Niri là `xwayland-satellite`). `topmost` có thể không hiệu lực, dựa vào `notify-send` cho reminder.
- **Tkinter thread-safety:** mọi thao tác UI ở main thread; dùng `after()` hoặc `queue`.
- **Python minor version đổi:** build lại `.so` sau mỗi lần nâng nixpkgs.
- **Parser tiếng Việt:** dễ phình to; giữ phạm vi hẹp, mở rộng từng bước bằng test.
- **Recurrence + múi giờ/DST:** viết test ngày chuyển giờ trước khi mở rộng tính năng; quy ước all-day (UTC midnight) phải được tôn trọng ở mọi nơi hiển thị.
- **Canvas UI khó test tự động:** tách logic (tính toạ độ, đổi thời gian ↔ pixel, chọn event) khỏi code vẽ để test được; phần vẽ kiểm tra tay bằng checklist.
- **`_core.pyi` dễ quên:** thêm hàm vào binding mà không cập nhật stub thì Pylance báo lỗi (runtime vẫn chạy).

## 9. Trạng thái bàn giao

- Build C++ và toàn bộ test phải xanh trước mỗi commit/push.
- Canvas/Tk vẫn nên được kiểm tra trực quan trên phiên Wayland/XWayland thật sau thay đổi giao diện.
