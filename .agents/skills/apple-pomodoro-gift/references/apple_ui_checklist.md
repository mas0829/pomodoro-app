# Apple Minimalist UI & PyQt6 Windows Checklist

Reference checklist summarizing visual hierarchy rules and Windows Qt pitfalls encountered and verified in production.

## 1. Top Bar & Navigation Hierarchy
- **Left (Two-line breathing layout)**:
  - Primary line: clickable flat `QPushButton` (`#greetingTitleBtn`, 18px demi-bold, borderless, accent color on hover) displaying `<period>，<name>` (or `<period>` when name is empty). Clicking reopens the welcome dialog without adding a toolbar button.
  - Secondary line: borderless `QLabel` (`#greetingSubline`, 12px muted) showing `MM月DD日 · 今日 X 番茄 · Y 分钟`, with task completion progress placed in its tooltip rather than another bordered pill.
- **Right (Dual minimalist buttons)**:
  - Companion dock toggle (`#companionToggleBtn`, `QPushButton`, checkable): fixed label `"搭子"` (or `"搭子 •"` on unread proactive alert when collapsed) so width never jumps, paired with a HiDPI 2x vector multicolor Gemini 4-point sparkle icon (`QLinearGradient` across `#4285F4` -> `#9B72CB` -> `#D96570` -> `#F28B82`).
  - Overflow menu (`#topMenuBtn`, 30×30): HiDPI 2x thin-stroke gear icon drawn with theme `t["muted"]`, opening a `QMenu` containing `切换皮肤 ▸` (checkable theme selector), `偏好与称呼设置…`, and `查看欢迎卡`.

## 2. Task Drawer Simplification
- **Default Collapsed**: `task_panel_visible: False` by default so launch opens directly to the calm tomato dial and clickable daily note.
- **iOS Centered Drawer Grabber**: place a 72×16 clickable button (`_DrawerGrabberButton`) centered at the top edge of the task drawer, painting a centered 36×4 rounded pill (`scrollbar_thumb`, expanding to 44×4 `muted` on hover). Keep theme refresh hooked via `update()`.
- **Single Title Dropdown**: replace multi-tab segmented frames and dual `▾`/`⋯`/`▴` buttons with one left-aligned borderless dropdown `#viewSwitcherBtn`:
  - Show `"此刻 · N ▾"` when `N > 0`, and `"此刻 ▾"` (no `(0)`) when `N == 0`.
  - Combine view switching (`此刻` / `项目` / `战果` / separator / `回收站`) and clear actions (`清空今日已完成` / `清空当前全部待办`) into this single menu, leaving the right side empty.
- **0-Progress Ribbon Hiding**: hide `#todayProgressRibbon` unless on the `"此刻"` view with `today_done_count > 0`.

## 3. Windows Qt & QSS Pitfalls
1. **Pill Corner Fallback**: On Windows Qt, if `border-radius` exceeds half of the button's rendered height, Qt silently falls back to square corners. Always pair `border-radius: Npx` with an explicit `min-height: 2*N px` (e.g., `min-height: 22px; border-radius: 11px;`).
2. **Nested Container Stripes**: Global `QWidget { background-color: window_bg; }` leaks beige/gray bands into plain child `QWidget` containers inside white `#cardPanel` frames. Give transparent wrappers `#transparentContainer` / explicit transparent row object names and apply `QSplitter { background: transparent; border: none; }`.
3. **Microscopic Ellipsis Glyphs**: `⋯` (`U+22EF`) at 12px muted looks nearly invisible on Windows ClearType. If used, render at >= 18px bold with primary text color (or prefer merging low-frequency actions into one title dropdown).
4. **Circular Dial Hit-Testing**: Subclass `mouseMoveEvent` / `mousePressEvent` with Euclidean distance `(dx*dx + dy*dy) <= r*r` and `setMouseTracking(True)` so outer widget padding stays draggable during frameless focus mode and never misfires focus start.
5. **Every Theme Needs Full Key Parity**: Any new palette in `THEMES` (e.g., `sakura_mist`) must define every key interpolated by `build_qss()` (`accent_pressed`, `surface_hover`, `surface_pressed`, `segmented_bg`, `menu_bg`, `scrollbar_thumb`, `break_accent`, `leaf`, `leaf_stem`, etc.) and be validated by `test_all_themes_render_qss`.

## 4. Cross-Day & Late-Night Sync Rules
- Align `get_greeting_period` and `is_late_night` strictly on `22:30` and `05:00`:
  - `05:00–11:59`: `早上好` (daily notes)
  - `12:00–17:59`: `下午好` (daily notes)
  - `18:00–22:29`: `晚上好` (daily notes)
  - `22:30–04:59`: `夜深了` (late-night care notes)
- Trigger `sync_time_context(now)` from:
  1. 60-second background timer tick,
  2. tray restore (`show_from_tray`),
  3. window `showEvent` and `changeEvent` (`ActivationChange` when active).
- Reset the bottom quote **only** when `prev_date != now.date()` or `prev_late_night != is_late_night(now)` so background ticks never overwrite a quote the user clicked to read.
