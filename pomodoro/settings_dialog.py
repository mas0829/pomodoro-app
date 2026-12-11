from __future__ import annotations

"""macOS System-Settings-style preferences dialog with Apple-minimalist controls."""

from typing import Any, Callable, List, Optional, Tuple

from PyQt6.QtCore import QSize, Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .agent.llm_client import DeepSeekClient
from .apple_controls import (
    AppleFlowLayout,
    AppleSegmentedPills,
    AppleStepper,
    AppleTimePickerButton,
    AppleToggleSwitch,
    open_time_picker_popup,
)
from .core.focus_reminder import (
    format_reminder_minutes,
    normalize_hhmm,
    normalize_schedule_times,
)
from .core.updater import ReleaseInfo, is_newer_version
from .focus_reminder_card import StartFocusReminderCard
from .icons import (
    build_bell_icon,
    build_clock_icon,
    build_gemini_sparkle_icon,
    build_info_icon,
    build_palette_icon,
    build_pulse_icon,
)
from .settings import (
    BREAK_OPTIONS,
    FOCUS_OPTIONS,
    FOCUS_REMINDER_INTERVAL_OPTIONS,
    IDLE_THRESHOLD_OPTIONS,
    LONG_BREAK_OPTIONS,
    LONG_BREAK_ROUNDS_OPTIONS,
)
from .sound import SoundPlayer
from .theme import get_theme, theme_names
from .update_dialog import UpdateCheckWorker, UpdateDialog
from .version import APP_VERSION, GITHUB_REPO_URL

_PILL_SHORT_LABELS = {
    30: "30分",
    45: "45分",
    60: "1小时",
    90: "1.5小时",
    120: "2小时",
}


class _ConnectionTestThread(QThread):
    result_ready = pyqtSignal(bool, str)

    def __init__(self, client: DeepSeekClient, parent=None) -> None:
        super().__init__(parent)
        self._client = client

    def run(self) -> None:
        ok, msg = self._client.test_connection()
        self.result_ready.emit(ok, msg)


class SettingsDialog(QDialog):
    def __init__(
        self,
        settings,
        parent=None,
        on_preview_sound: Optional[Callable[[int], None]] = None,
        on_preview_reminder_sound: Optional[Callable[[int], None]] = None,
        focus_preview_getter: Optional[Callable[[], Tuple[str, int]]] = None,
        on_open_update_dialog: Optional[Callable[[ReleaseInfo, QWidget], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._on_preview_sound_cb = on_preview_sound
        self._on_preview_reminder_sound_cb = on_preview_reminder_sound
        self._focus_preview_getter = focus_preview_getter
        self._on_open_update_dialog_cb = on_open_update_dialog
        self._fallback_sound_player: Optional[SoundPlayer] = None
        self._preview_card: Optional[StartFocusReminderCard] = None
        self._schedule_popup = None
        self._schedule_times: List[str] = []
        self._toggles: List[AppleToggleSwitch] = []
        self._nav_buttons: List[QPushButton] = []
        self._test_thread: Optional[_ConnectionTestThread] = None
        self._update_check_worker: Optional[UpdateCheckWorker] = None
        self._found_release: Optional[ReleaseInfo] = None

        self.setObjectName("settingsDialog")
        self.setWindowTitle("偏好设置")
        self.setModal(True)
        self.setMinimumSize(660, 560)
        self.resize(680, 600)

        self._build_ui()
        self._load_values()
        self.finished.connect(self._dismiss_preview_card)

    def select_page(self, index: int) -> None:
        if 0 <= index < len(self._nav_buttons):
            self._nav_buttons[index].setChecked(True)
            self._pages_stack.setCurrentIndex(index)

    def _toggle_palette(self) -> Tuple[str, str]:
        theme_key = str(getattr(self._settings, "theme", "sakura_mist"))
        t = get_theme(theme_key)
        on_hex = t.get("break_accent", "#5E7D6A")
        off_hex = "#3E3E48" if theme_key == "dark" else "#D1D1D6"
        return on_hex, off_hex

    def _new_toggle(self) -> AppleToggleSwitch:
        on_hex, off_hex = self._toggle_palette()
        sw = AppleToggleSwitch(on_color=on_hex, off_color=off_hex)
        self._toggles.append(sw)
        return sw

    def _make_page_scroll(self, title: str, subtitle: str) -> Tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setObjectName("settingsContentArea")

        container = QWidget()
        container.setObjectName("settingsContentArea")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 18, 24, 14)
        layout.setSpacing(10)

        header = QVBoxLayout()
        header.setContentsMargins(0, 0, 0, 2)
        header.setSpacing(2)
        title_lbl = QLabel(title, container)
        title_lbl.setObjectName("settingsPageTitle")
        header.addWidget(title_lbl)

        sub_lbl = QLabel(subtitle, container)
        sub_lbl.setObjectName("settingsPageSubtitle")
        sub_lbl.setWordWrap(True)
        header.addWidget(sub_lbl)
        layout.addLayout(header)

        scroll.setWidget(container)
        return scroll, layout

    def _add_section_label(self, layout: QVBoxLayout, text: str) -> None:
        lbl = QLabel(text)
        lbl.setObjectName("settingsSectionLabel")
        layout.addWidget(lbl)

    def _create_group_card(self, layout: QVBoxLayout) -> Tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("settingsGroupCard")
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)
        layout.addWidget(card)
        return card, card_lay

    def _make_divider(self, parent: QWidget) -> QFrame:
        line = QFrame(parent)
        line.setObjectName("settingsRowDivider")
        return line

    def _add_card_row(
        self,
        card_layout: QVBoxLayout,
        title: str,
        control: QWidget,
        subtitle: str = "",
        add_divider: bool = True,
    ) -> QWidget:
        wrapper = QWidget(card_layout.parentWidget())
        wrapper.setObjectName("transparentContainer")
        v = QVBoxLayout(wrapper)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        if add_divider:
            div_wrap = QHBoxLayout()
            div_wrap.setContentsMargins(16, 0, 16, 0)
            div_wrap.addWidget(self._make_divider(wrapper))
            v.addLayout(div_wrap)

        row_w = QWidget(wrapper)
        row_w.setObjectName("transparentContainer")
        row = QHBoxLayout(row_w)
        row.setContentsMargins(16, 9, 16, 9)
        row.setSpacing(14)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        t_lbl = QLabel(title, row_w)
        t_lbl.setObjectName("settingsRowTitle")
        text_col.addWidget(t_lbl)
        if subtitle:
            s_lbl = QLabel(subtitle, row_w)
            s_lbl.setObjectName("settingsRowSubtitle")
            s_lbl.setWordWrap(True)
            text_col.addWidget(s_lbl)
        row.addLayout(text_col, stretch=1)
        row.addWidget(control, alignment=Qt.AlignmentFlag.AlignVCenter)
        v.addWidget(row_w)

        card_layout.addWidget(wrapper)
        return wrapper

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # Left macOS-style sidebar
        sidebar = QFrame(self)
        sidebar.setObjectName("settingsSidebar")
        sidebar.setFixedWidth(168)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(10, 18, 10, 14)
        sb_lay.setSpacing(4)

        sb_title = QLabel("设置", sidebar)
        sb_title.setObjectName("settingsSidebarTitle")
        sb_lay.addWidget(sb_title)
        sb_lay.addSpacing(4)

        t = get_theme(str(getattr(self._settings, "theme", "sakura_mist")))
        icon_color = t.get("text", "#262926")
        nav_items = [
            ("番茄节奏", build_clock_icon(icon_color, 15)),
            ("开番茄提醒", build_bell_icon(icon_color, 15)),
            ("外观与提示", build_palette_icon(icon_color, 15)),
            ("DeepSeek 模型", build_gemini_sparkle_icon(15)),
            ("主动监测", build_pulse_icon(icon_color, 15)),
            ("关于与更新", build_info_icon(icon_color, 15)),
        ]

        nav_group = QButtonGroup(self)
        nav_group.setExclusive(True)

        self._pages_stack = QStackedWidget(self)
        self._pages_stack.setObjectName("settingsContentArea")

        for idx, (label, icon) in enumerate(nav_items):
            btn = QPushButton(f"  {label}", sidebar)
            btn.setObjectName("settingsNavBtn")
            btn.setIcon(icon)
            btn.setIconSize(QSize(15, 15))
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, i=idx: self._pages_stack.setCurrentIndex(i))
            nav_group.addButton(btn)
            sb_lay.addWidget(btn)
            self._nav_buttons.append(btn)

        sb_lay.addStretch(1)
        body.addWidget(sidebar)

        # Build 5 stacked pages
        self._pages_stack.addWidget(self._build_page_pomodoro())
        self._pages_stack.addWidget(self._build_page_reminder())
        self._pages_stack.addWidget(self._build_page_appearance())
        self._pages_stack.addWidget(self._build_page_llm())
        self._pages_stack.addWidget(self._build_page_monitor())
        self._pages_stack.addWidget(self._build_page_about())
        body.addWidget(self._pages_stack, stretch=1)

        outer.addLayout(body, stretch=1)

        # Footer action bar
        footer = QFrame(self)
        footer.setObjectName("settingsFooter")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 10, 20, 12)
        f_lay.setSpacing(10)
        f_lay.addStretch(1)

        cancel_btn = QPushButton("取消", footer)
        cancel_btn.setObjectName("toolbarBtn")
        cancel_btn.setMinimumWidth(74)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        f_lay.addWidget(cancel_btn)

        save_btn = QPushButton("保存", footer)
        save_btn.setObjectName("primaryButton")
        save_btn.setMinimumWidth(78)
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_accept)
        f_lay.addWidget(save_btn)

        outer.addWidget(footer)
        self.select_page(0)

    def _build_page_pomodoro(self) -> QScrollArea:
        scroll, lay = self._make_page_scroll("番茄节奏", "自定义专注、休息时长与离席保护行为")

        self._add_section_label(lay, "时长配比")
        _c1, c1_lay = self._create_group_card(lay)

        self.focus_min_combo = QComboBox()
        for m in FOCUS_OPTIONS:
            label = "60 分钟（1 小时）" if m == 60 else f"{m} 分钟"
            self.focus_min_combo.addItem(label, m)
        self._add_card_row(c1_lay, "专注时长", self.focus_min_combo, add_divider=False)

        self.break_min_combo = QComboBox()
        for m in BREAK_OPTIONS:
            self.break_min_combo.addItem(f"{m} 分钟", m)
        self._add_card_row(c1_lay, "短休息时长", self.break_min_combo)

        self.long_break_min_combo = QComboBox()
        for m in LONG_BREAK_OPTIONS:
            self.long_break_min_combo.addItem(f"{m} 分钟", m)
        self._add_card_row(c1_lay, "长休息时长", self.long_break_min_combo)

        self.rounds_combo = QComboBox()
        for r in LONG_BREAK_ROUNDS_OPTIONS:
            self.rounds_combo.addItem(f"每 {r} 轮番茄", r)
        self._add_card_row(c1_lay, "长休息间隔", self.rounds_combo)

        self._add_section_label(lay, "离席保护")
        _c2, c2_lay = self._create_group_card(lay)

        self.idle_check_box = self._new_toggle()
        self.idle_check_box.toggled.connect(self._sync_idle_row_visibility)
        self._add_card_row(
            c2_lay,
            "离席回归确认",
            self.idle_check_box,
            subtitle="看纸质书或用平板时不断表，回来再确认时长",
            add_divider=False,
        )

        self.idle_threshold_combo = QComboBox()
        for m in IDLE_THRESHOLD_OPTIONS:
            self.idle_threshold_combo.addItem(f"无操作 {m} 分钟", m)
        self._idle_threshold_row = self._add_card_row(
            c2_lay,
            "判定阈值",
            self.idle_threshold_combo,
            subtitle="无键鼠操作超过该时长视为暂离电脑",
        )

        hint = QLabel("空闲状态下保存立即更新表盘；进行中修改将于下一轮生效。")
        hint.setObjectName("settingsRowSubtitle")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch(1)
        return scroll

    def _build_page_reminder(self) -> QScrollArea:
        scroll, lay = self._make_page_scroll(
            "开番茄提醒",
            "温和提醒启动专注；运行中、休息时或离席 5 分钟后自动暂停累计",
        )

        # Card 1: Idle interval reminder
        card1, c1_lay = self._create_group_card(lay)
        self.rem_interval_check = self._new_toggle()
        self.rem_interval_check.toggled.connect(self._sync_reminder_controls_enabled)
        self._add_card_row(
            c1_lay,
            "空闲间隔提醒",
            self.rem_interval_check,
            subtitle="在电脑前忙碌却未开启番茄时轻推一次",
            add_divider=False,
        )

        self._rem_interval_body = QWidget(card1)
        self._rem_interval_body.setObjectName("transparentContainer")
        ib_lay = QVBoxLayout(self._rem_interval_body)
        ib_lay.setContentsMargins(0, 0, 0, 0)
        ib_lay.setSpacing(0)

        div_wrap = QHBoxLayout()
        div_wrap.setContentsMargins(16, 0, 16, 0)
        div_wrap.addWidget(self._make_divider(self._rem_interval_body))
        ib_lay.addLayout(div_wrap)

        pills_wrap = QHBoxLayout()
        pills_wrap.setContentsMargins(16, 10, 16, 12)
        self.rem_interval_pills = AppleSegmentedPills(self._rem_interval_body)
        for mins in FOCUS_REMINDER_INTERVAL_OPTIONS:
            self.rem_interval_pills.add_option(_PILL_SHORT_LABELS.get(mins, f"{mins}分"), mins)
        self.rem_interval_pills.add_option("自定义", -1)
        self.rem_interval_pills.selection_changed.connect(self._on_rem_pill_selected)
        pills_wrap.addWidget(self.rem_interval_pills, stretch=1)
        ib_lay.addLayout(pills_wrap)

        self.rem_interval_spin = AppleStepper(self._rem_interval_body)
        self.rem_interval_spin.setRange(10, 240)
        self.rem_interval_spin.setSingleStep(5)
        self.rem_interval_spin.setSuffix(" 分钟")
        self.rem_interval_spin.valueChanged.connect(self._on_rem_stepper_changed)
        self._rem_custom_row = self._add_card_row(
            ib_lay,
            "自定义间隔",
            self.rem_interval_spin,
            subtitle="范围 10 – 240 分钟",
        )
        self._rem_custom_row.setVisible(False)
        c1_lay.addWidget(self._rem_interval_body)

        # Card 2: Daily schedule slots
        card2, c2_lay = self._create_group_card(lay)
        self.rem_schedule_check = self._new_toggle()
        self.rem_schedule_check.toggled.connect(self._sync_reminder_controls_enabled)
        self._add_card_row(
            c2_lay,
            "每日定时提醒",
            self.rem_schedule_check,
            subtitle="在固定开工时段准点轻提示，忙碌时自动跳过",
            add_divider=False,
        )

        self._rem_schedule_body = QWidget(card2)
        self._rem_schedule_body.setObjectName("transparentContainer")
        sb_lay = QVBoxLayout(self._rem_schedule_body)
        sb_lay.setContentsMargins(0, 0, 0, 0)
        sb_lay.setSpacing(0)

        div2_wrap = QHBoxLayout()
        div2_wrap.setContentsMargins(16, 0, 16, 0)
        div2_wrap.addWidget(self._make_divider(self._rem_schedule_body))
        sb_lay.addLayout(div2_wrap)

        self._schedule_chips_host = QWidget(self._rem_schedule_body)
        self._schedule_chips_host.setObjectName("transparentContainer")
        self._schedule_chips_flow = AppleFlowLayout(
            self._schedule_chips_host, margin=0, h_spacing=8, v_spacing=8
        )
        chips_pad = QVBoxLayout()
        chips_pad.setContentsMargins(16, 11, 16, 12)
        chips_pad.addWidget(self._schedule_chips_host)
        sb_lay.addLayout(chips_pad)

        self.rem_schedule_add_btn = QPushButton("+ 添加", self._schedule_chips_host)
        self.rem_schedule_add_btn.setObjectName("reminderAddChipBtn")
        self.rem_schedule_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rem_schedule_add_btn.clicked.connect(self._on_open_add_slot_popup)

        c2_lay.addWidget(self._rem_schedule_body)

        # Card 3: Active hours
        card3, c3_lay = self._create_group_card(lay)
        self.rem_active_check = self._new_toggle()
        self.rem_active_check.toggled.connect(self._sync_reminder_controls_enabled)
        self._add_card_row(
            c3_lay,
            "限定生效时段",
            self.rem_active_check,
            subtitle="关闭开关则全天 24 小时均允许提醒",
            add_divider=False,
        )

        range_wrap = QWidget(card3)
        range_wrap.setObjectName("transparentContainer")
        rw_lay = QHBoxLayout(range_wrap)
        rw_lay.setContentsMargins(0, 0, 0, 0)
        rw_lay.setSpacing(8)
        self.rem_active_start_btn = AppleTimePickerButton("09:00", range_wrap)
        self.rem_active_end_btn = AppleTimePickerButton("21:00", range_wrap)
        to_lbl = QLabel("至", range_wrap)
        to_lbl.setObjectName("settingsRowSubtitle")
        rw_lay.addWidget(self.rem_active_start_btn)
        rw_lay.addWidget(to_lbl)
        rw_lay.addWidget(self.rem_active_end_btn)

        self._rem_active_row = self._add_card_row(
            c3_lay,
            "时段范围",
            range_wrap,
        )

        # Bottom preview row
        preview_row = QHBoxLayout()
        preview_row.setContentsMargins(2, 4, 2, 0)
        rem_note = QLabel("弹出时不抢键盘焦点，30 秒未操作自动收起。")
        rem_note.setObjectName("settingsRowSubtitle")
        preview_row.addWidget(rem_note, stretch=1)

        self.preview_reminder_btn = QPushButton("预览效果")
        self.preview_reminder_btn.setObjectName("toolbarBtn")
        self.preview_reminder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_reminder_btn.clicked.connect(self._on_preview_reminder)
        preview_row.addWidget(self.preview_reminder_btn)
        lay.addLayout(preview_row)

        lay.addStretch(1)
        return scroll

    def _build_page_appearance(self) -> QScrollArea:
        scroll, lay = self._make_page_scroll("外观与提示", "个性化称呼、界面主题皮肤与提示音细节")

        self._add_section_label(lay, "个性化")
        _c1, c1_lay = self._create_group_card(lay)

        self.user_name_edit = QLineEdit()
        self.user_name_edit.setFixedWidth(190)
        self.user_name_edit.setMaxLength(20)
        self.user_name_edit.setPlaceholderText("如：小满（留空则不显示）")
        self._add_card_row(
            c1_lay,
            "你的称呼",
            self.user_name_edit,
            subtitle="显示在问候语与 AI 搭子标题中",
            add_divider=False,
        )

        self.theme_combo = QComboBox()
        self.theme_combo.setMinimumWidth(150)
        for key, name in theme_names():
            self.theme_combo.addItem(name, key)
        self._add_card_row(c1_lay, "界面皮肤", self.theme_combo)

        self._add_section_label(lay, "提示音与窗口")
        _c2, c2_lay = self._create_group_card(lay)

        self.sound_check = self._new_toggle()
        self.sound_check.toggled.connect(self._sync_sound_controls_enabled)
        self._add_card_row(
            c2_lay,
            "阶段提示音",
            self.sound_check,
            subtitle="专注或休息完成时播放温和风铃声",
            add_divider=False,
        )

        vol_widget = QWidget()
        vol_widget.setObjectName("transparentContainer")
        vol_row = QHBoxLayout(vol_widget)
        vol_row.setContentsMargins(0, 0, 0, 0)
        vol_row.setSpacing(8)
        self.sound_vol_slider = QSlider(Qt.Orientation.Horizontal, vol_widget)
        self.sound_vol_slider.setRange(0, 100)
        self.sound_vol_slider.setSingleStep(5)
        self.sound_vol_slider.setPageStep(10)
        self.sound_vol_slider.setFixedWidth(130)
        vol_row.addWidget(self.sound_vol_slider)

        self.sound_vol_label = QLabel("30%", vol_widget)
        self.sound_vol_label.setObjectName("settingsRowSubtitle")
        self.sound_vol_label.setMinimumWidth(34)
        self.sound_vol_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        vol_row.addWidget(self.sound_vol_label)

        self.preview_sound_btn = QPushButton("试听", vol_widget)
        self.preview_sound_btn.setObjectName("toolbarBtn")
        self.preview_sound_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_sound_btn.clicked.connect(self._on_preview_sound)
        vol_row.addWidget(self.preview_sound_btn)

        self.sound_vol_slider.valueChanged.connect(
            lambda v: self.sound_vol_label.setText(f"{int(v)}%")
        )
        self._sound_vol_row = self._add_card_row(c2_lay, "提示音量", vol_widget)

        self.focus_on_top_check = self._new_toggle()
        self._add_card_row(
            c2_lay,
            "专注小窗置顶",
            self.focus_on_top_check,
            subtitle="开始专注后小窗自动浮在最前",
        )

        lay.addStretch(1)
        return scroll

    def _build_page_llm(self) -> QScrollArea:
        scroll, lay = self._make_page_scroll(
            "DeepSeek 模型",
            "仅用于右侧 AI 搭子对话与智能拆解，凭证仅存于本地独立密钥文件",
        )

        self._add_section_label(lay, "API 凭证")
        _c1, c1_lay = self._create_group_card(lay)

        key_widget = QWidget()
        key_widget.setObjectName("transparentContainer")
        key_row = QHBoxLayout(key_widget)
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(6)
        self.api_key_edit = QLineEdit(key_widget)
        self.api_key_edit.setFixedWidth(190)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        key_row.addWidget(self.api_key_edit)

        self._show_key_btn = QPushButton("显示", key_widget)
        self._show_key_btn.setObjectName("toolbarBtn")
        self._show_key_btn.setCheckable(True)
        self._show_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show_key_btn.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self._show_key_btn)
        self._add_card_row(c1_lay, "DeepSeek API Key", key_widget, add_divider=False)

        test_widget = QWidget()
        test_widget.setObjectName("transparentContainer")
        test_row = QHBoxLayout(test_widget)
        test_row.setContentsMargins(0, 0, 0, 0)
        test_row.setSpacing(10)
        self.test_status_label = QLabel("未测试", test_widget)
        self.test_status_label.setObjectName("settingsRowSubtitle")
        self.test_status_label.setWordWrap(True)
        test_row.addWidget(self.test_status_label)
        self.test_btn = QPushButton("测试连通性", test_widget)
        self.test_btn.setObjectName("toolbarBtn")
        self.test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_btn.clicked.connect(self._on_test_connection)
        test_row.addWidget(self.test_btn)
        self._add_card_row(c1_lay, "连接状态", test_widget)

        self._add_section_label(lay, "模型配置")
        _c2, c2_lay = self._create_group_card(lay)

        self.default_model_edit = QLineEdit()
        self.default_model_edit.setFixedWidth(190)
        self._add_card_row(c2_lay, "日常主力模型", self.default_model_edit, add_divider=False)

        self.reasoner_model_edit = QLineEdit()
        self.reasoner_model_edit.setFixedWidth(190)
        self._add_card_row(c2_lay, "深度思考模型", self.reasoner_model_edit)

        lay.addStretch(1)
        return scroll

    def _build_page_monitor(self) -> QScrollArea:
        scroll, lay = self._make_page_scroll(
            "主动监测",
            "零 Token 本地守门引擎，仅在连续中断或关键时间节点唤醒搭子",
        )

        self._add_section_label(lay, "监测策略")
        _c1, c1_lay = self._create_group_card(lay)

        self.monitor_check = self._new_toggle()
        self.monitor_check.toggled.connect(self._sync_monitor_controls_enabled)
        self._add_card_row(
            c1_lay,
            "规则驱动主动监测",
            self.monitor_check,
            subtitle="在连断或拖延时由搭子主动给出轻介入",
            add_divider=False,
        )

        self.dnd_check = self._new_toggle()
        self._add_card_row(
            c1_lay,
            "专注期免打扰",
            self.dnd_check,
            subtitle="番茄倒计时进行中绝不弹窗，结束后再推送",
        )

        self._add_section_label(lay, "触发规则")
        self._mon_rules_card, c2_lay = self._create_group_card(lay)

        self.r1_spin = AppleStepper()
        self.r1_spin.setRange(1, 10)
        self.r1_spin.setSingleStep(1)
        self.r1_spin.setSuffix(" 次")
        self._add_card_row(
            c2_lay,
            "连续中断干预阈值",
            self.r1_spin,
            subtitle="当天连续提前中断达到此次数时触发拆解建议",
            add_divider=False,
        )

        self.r2_time_btn = AppleTimePickerButton("15:30")
        self._add_card_row(
            c2_lay,
            "午后预警时间",
            self.r2_time_btn,
            subtitle="此时段高优待办零进展时给出轻启动提醒",
        )

        self.r3_time_btn = AppleTimePickerButton("21:00")
        self._add_card_row(
            c2_lay,
            "晚间自动复盘时间",
            self.r3_time_btn,
            subtitle="汇总当日专注记录，周日自动做深度周复盘",
        )

        lay.addStretch(1)
        return scroll

    def _build_page_about(self) -> QScrollArea:
        scroll, lay = self._make_page_scroll(
            "关于与更新",
            "查看当前版本、联网检查 GitHub 最新发布与数据存储说明",
        )

        self._add_section_label(lay, "应用信息")
        _c1, c1_lay = self._create_group_card(lay)

        ver_badge = QLabel(f"v{APP_VERSION}")
        ver_badge.setObjectName("updateVersionBadge")
        self._add_card_row(
            c1_lay,
            "小李AI番茄钟",
            ver_badge,
            subtitle="当前运行版本 · 本地桌面端",
            add_divider=False,
        )

        repo_btn = QPushButton("打开主页")
        repo_btn.setObjectName("toolbarBtn")
        repo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        repo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_REPO_URL)))
        self._add_card_row(
            c1_lay,
            "GitHub 开源仓库",
            repo_btn,
            subtitle="mas0829/pomodoro-app",
        )

        self._add_section_label(lay, "软件更新")
        _c2, c2_lay = self._create_group_card(lay)

        self.auto_update_check = self._new_toggle()
        self._add_card_row(
            c2_lay,
            "启动时自动检查更新",
            self.auto_update_check,
            subtitle="启动 5 秒后静默查询 GitHub，断网或专注期间绝不打扰",
            add_divider=False,
        )

        upd_widget = QWidget()
        upd_widget.setObjectName("transparentContainer")
        upd_row = QHBoxLayout(upd_widget)
        upd_row.setContentsMargins(0, 0, 0, 0)
        upd_row.setSpacing(8)

        self.update_status_label = QLabel("点击右侧检查最新版本", upd_widget)
        self.update_status_label.setObjectName("settingsRowSubtitle")
        self.update_status_label.setWordWrap(True)
        upd_row.addWidget(self.update_status_label)

        self.open_update_btn = QPushButton("查看并更新", upd_widget)
        self.open_update_btn.setObjectName("primaryButton")
        self.open_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_update_btn.setVisible(False)
        self.open_update_btn.clicked.connect(self._on_open_found_update)
        upd_row.addWidget(self.open_update_btn)

        self.check_update_btn = QPushButton("立即检查", upd_widget)
        self.check_update_btn.setObjectName("toolbarBtn")
        self.check_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_update_btn.clicked.connect(self._on_check_updates_clicked)
        upd_row.addWidget(self.check_update_btn)

        self._add_card_row(
            c2_lay,
            "版本检测",
            upd_widget,
            subtitle="自动跟随系统代理直连 GitHub Releases",
        )

        data_hint = QLabel(
            "所有项目、文稿链接、待办记录与设置保存在本机 .workbuddy 目录，升级新版程序不会丢失数据。"
        )
        data_hint.setObjectName("settingsRowSubtitle")
        data_hint.setWordWrap(True)
        lay.addWidget(data_hint)
        lay.addStretch(1)
        return scroll

    def _toggle_key_visibility(self, checked: bool) -> None:
        self.api_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self._show_key_btn.setText("隐藏" if checked else "显示")

    def _load_values(self) -> None:
        for combo, val in (
            (self.focus_min_combo, int(self._settings.focus_minutes)),
            (self.break_min_combo, int(self._settings.break_minutes)),
            (self.long_break_min_combo, int(self._settings.long_break_minutes)),
            (self.rounds_combo, int(self._settings.rounds_per_long_break)),
        ):
            c_idx = combo.findData(val)
            if c_idx >= 0:
                combo.setCurrentIndex(c_idx)

        idle_enabled = bool(self._settings.idle_check_enabled)
        self.idle_check_box.setChecked(idle_enabled)
        it_idx = self.idle_threshold_combo.findData(
            int(self._settings.idle_threshold_minutes)
        )
        if it_idx >= 0:
            self.idle_threshold_combo.setCurrentIndex(it_idx)
        self._sync_idle_row_visibility(idle_enabled)

        # Page 1: Start-focus reminder
        rem_interval_enabled = bool(
            getattr(self._settings, "focus_reminder_interval_enabled", True)
        )
        self.rem_interval_check.setChecked(rem_interval_enabled)
        rem_mins = max(
            10,
            min(
                240,
                int(getattr(self._settings, "focus_reminder_interval_minutes", 60)),
            ),
        )
        self.rem_interval_spin.blockSignals(True)
        self.rem_interval_spin.setValue(rem_mins)
        self.rem_interval_spin.blockSignals(False)
        if not self.rem_interval_pills.set_current_data(rem_mins):
            self.rem_interval_pills.set_current_data(-1)

        rem_schedule_enabled = bool(
            getattr(self._settings, "focus_reminder_schedule_enabled", False)
        )
        self.rem_schedule_check.setChecked(rem_schedule_enabled)
        raw_slots = getattr(
            self._settings, "focus_reminder_schedule_times", ["09:30", "14:00"]
        )
        self._schedule_times = normalize_schedule_times(raw_slots or [])
        self._rebuild_schedule_chips()

        rem_active_enabled = bool(
            getattr(self._settings, "focus_reminder_active_hours_enabled", True)
        )
        self.rem_active_check.setChecked(rem_active_enabled)
        start_str = (
            normalize_hhmm(
                getattr(self._settings, "focus_reminder_active_start", "09:00")
            )
            or "09:00"
        )
        end_str = (
            normalize_hhmm(
                getattr(self._settings, "focus_reminder_active_end", "21:00")
            )
            or "21:00"
        )
        self.rem_active_start_btn.set_time_str(start_str)
        self.rem_active_end_btn.set_time_str(end_str)
        self._sync_reminder_controls_enabled()

        # Page 2: Appearance
        idx = self.theme_combo.findData(self._settings.theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self.user_name_edit.setText(str(self._settings.user_name or "").strip())
        sound_enabled = bool(self._settings.sound_enabled)
        self.sound_check.setChecked(sound_enabled)
        vol = max(0, min(100, int(getattr(self._settings, "sound_volume", 30))))
        self.sound_vol_slider.setValue(vol)
        self.sound_vol_label.setText(f"{vol}%")
        self._sync_sound_controls_enabled(sound_enabled)
        self.focus_on_top_check.setChecked(bool(self._settings.focus_always_on_top))

        # Page 3: DeepSeek
        self.api_key_edit.setText(self._settings.get_api_key())
        self.default_model_edit.setText(str(self._settings.llm_default_model))
        self.reasoner_model_edit.setText(str(self._settings.llm_reasoner_model))

        # Page 4: Monitor
        mon_on = bool(self._settings.monitor_enabled)
        self.monitor_check.setChecked(mon_on)
        self.dnd_check.setChecked(bool(self._settings.dnd_during_pomodoro))
        self.r1_spin.setValue(int(self._settings.r1_consecutive_abort_threshold))
        self.r2_time_btn.set_time_str(
            normalize_hhmm(str(self._settings.r2_afternoon_check_time)) or "15:30"
        )
        self.r3_time_btn.set_time_str(
            normalize_hhmm(str(self._settings.r3_daily_review_time)) or "21:00"
        )
        self._sync_monitor_controls_enabled(mon_on)

        # Page 5: About & Updates
        self.auto_update_check.setChecked(
            bool(getattr(self._settings, "auto_check_updates", True))
        )

    def _sync_idle_row_visibility(self, enabled: bool) -> None:
        self._idle_threshold_row.setVisible(bool(enabled))
        self.idle_threshold_combo.setEnabled(bool(enabled))

    def _on_rem_pill_selected(self, data: object) -> None:
        if data is None:
            return
        val = int(data)
        if val > 0:
            self.rem_interval_spin.blockSignals(True)
            self.rem_interval_spin.setValue(val)
            self.rem_interval_spin.blockSignals(False)
            self._rem_custom_row.setVisible(False)
        else:
            self._rem_custom_row.setVisible(True)

    def _on_rem_stepper_changed(self, value: int) -> None:
        if self.rem_interval_pills.current_data() != -1:
            if not self.rem_interval_pills.set_current_data(int(value)):
                self.rem_interval_pills.set_current_data(-1)

    def _sync_reminder_controls_enabled(self) -> None:
        interval_on = self.rem_interval_check.isChecked()
        self._rem_interval_body.setVisible(interval_on)
        self._rem_custom_row.setVisible(
            interval_on and self.rem_interval_pills.current_data() == -1
        )

        sched_on = self.rem_schedule_check.isChecked()
        self._rem_schedule_body.setVisible(sched_on)

        active_on = self.rem_active_check.isChecked()
        self._rem_active_row.setVisible(active_on)

    def _rebuild_schedule_chips(self) -> None:
        while self._schedule_chips_flow.count():
            item = self._schedule_chips_flow.takeAt(0)
            w = item.widget()
            if w is None or w is self.rem_schedule_add_btn:
                continue
            w.hide()
            w.setParent(None)
            w.deleteLater()

        for slot in self._schedule_times:
            chip = QFrame(self._schedule_chips_host)
            chip.setObjectName("reminderTimeChip")
            chip_lay = QHBoxLayout(chip)
            chip_lay.setContentsMargins(10, 4, 6, 4)
            chip_lay.setSpacing(5)

            lbl = QLabel(slot, chip)
            lbl.setObjectName("reminderTimeChipLabel")
            chip_lay.addWidget(lbl)

            rm_btn = QPushButton("×", chip)
            rm_btn.setObjectName("reminderTimeChipRemove")
            rm_btn.setFixedSize(16, 16)
            rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rm_btn.setToolTip(f"删除 {slot}")
            rm_btn.clicked.connect(
                lambda _checked=False, s=slot: self._on_remove_schedule_slot(s)
            )
            chip_lay.addWidget(rm_btn)
            self._schedule_chips_flow.addWidget(chip)

        self.rem_schedule_add_btn.setVisible(len(self._schedule_times) < 12)
        self._schedule_chips_flow.addWidget(self.rem_schedule_add_btn)
        self._schedule_chips_host.updateGeometry()

    def _on_open_add_slot_popup(self) -> None:
        default_slot = self._schedule_times[-1] if self._schedule_times else "09:30"
        self._schedule_popup = open_time_picker_popup(
            self.rem_schedule_add_btn,
            default_slot,
            self._add_schedule_slot,
            parent=self,
        )

    def _add_schedule_slot(self, slot: str) -> None:
        self._schedule_times = normalize_schedule_times(
            list(self._schedule_times) + [slot]
        )
        self._rebuild_schedule_chips()

    def _on_remove_schedule_slot(self, slot: str) -> None:
        self._schedule_times = [s for s in self._schedule_times if s != slot]
        self._rebuild_schedule_chips()

    def _sync_sound_controls_enabled(self, enabled: bool) -> None:
        self._sound_vol_row.setVisible(bool(enabled))
        self.sound_vol_slider.setEnabled(bool(enabled))
        self.preview_sound_btn.setEnabled(bool(enabled))

    def _sync_monitor_controls_enabled(self, enabled: bool) -> None:
        self.dnd_check.setEnabled(bool(enabled))
        self._mon_rules_card.setEnabled(bool(enabled))

    def _on_preview_sound(self) -> None:
        vol = int(self.sound_vol_slider.value())
        if self._on_preview_sound_cb is not None:
            self._on_preview_sound_cb(vol)
            return
        if self._fallback_sound_player is None:
            self._fallback_sound_player = SoundPlayer(self._settings)
        self._fallback_sound_player.play(kind="focus", volume_override=vol)

    def _on_preview_reminder(self) -> None:
        if self.sound_check.isChecked():
            vol = int(self.sound_vol_slider.value())
            if self._on_preview_reminder_sound_cb is not None:
                self._on_preview_reminder_sound_cb(vol)
            else:
                if self._fallback_sound_player is None:
                    self._fallback_sound_player = SoundPlayer(self._settings)
                self._fallback_sound_player.play(kind="break", volume_override=vol)

        if self.rem_interval_check.isChecked():
            dur_text = format_reminder_minutes(int(self.rem_interval_spin.value()))
            headline = f"已经忙了 {dur_text}，来一轮专注吧 🍅"
        elif self.rem_schedule_check.isChecked() and self._schedule_times:
            headline = f"到了 {self._schedule_times[0]} 的专注提醒 🍅"
        else:
            headline = "来一轮专注吧 🍅"

        if self._focus_preview_getter is not None:
            task_title, _ = self._focus_preview_getter()
        else:
            task_title = "自由专注"
        focus_mins = int(
            self.focus_min_combo.currentData() or self._settings.focus_minutes
        )

        if self._preview_card is None:
            self._preview_card = StartFocusReminderCard(self)
        self._preview_card.show_reminder(
            headline=headline,
            task_title=task_title,
            focus_minutes=focus_mins,
            preview=True,
        )

    def _dismiss_preview_card(self) -> None:
        if self._preview_card is not None:
            self._preview_card.dismiss_silently()
        if self._update_check_worker is not None and self._update_check_worker.isRunning():
            self._update_check_worker.wait(1000)

    def _on_check_updates_clicked(self) -> None:
        if self._update_check_worker is not None and self._update_check_worker.isRunning():
            return
        self.check_update_btn.setEnabled(False)
        self.open_update_btn.setVisible(False)
        self.update_status_label.setText("正在检查…")

        self._update_check_worker = UpdateCheckWorker(self)
        self._update_check_worker.result_ready.connect(self._on_settings_update_checked)
        self._update_check_worker.start()

    def _on_settings_update_checked(self, info: object, err: str) -> None:
        self.check_update_btn.setEnabled(True)
        if isinstance(info, ReleaseInfo):
            if is_newer_version(info.version, APP_VERSION):
                self._found_release = info
                self.update_status_label.setText(f"发现新版 v{info.version}")
                self.open_update_btn.setVisible(True)
            else:
                self._found_release = None
                self.open_update_btn.setVisible(False)
                self.update_status_label.setText(f"已是最新版 v{APP_VERSION}")
        else:
            self._found_release = None
            self.open_update_btn.setVisible(False)
            self.update_status_label.setText(err or "检查失败，请稍后重试")

    def _on_open_found_update(self) -> None:
        if self._found_release is None:
            return
        if self._on_open_update_dialog_cb is not None:
            self._on_open_update_dialog_cb(self._found_release, self)
            return
        dlg = UpdateDialog(self._found_release, self._settings, parent=self)
        dlg.exec()

    def _on_test_connection(self) -> None:
        temp_key = self.api_key_edit.text().strip()
        if not temp_key:
            self.test_status_label.setText("⚠️ 请先输入 API Key")
            return
        self.test_btn.setEnabled(False)
        self.test_status_label.setText("正在连接…")

        client = DeepSeekClient(
            api_key_getter=lambda: temp_key,
            base_url=str(self._settings.llm_base_url),
            default_model=self.default_model_edit.text().strip() or "deepseek-chat",
            reasoner_model=self.reasoner_model_edit.text().strip() or "deepseek-reasoner",
            timeout_seconds=15,
            max_retries=0,
        )
        self._test_thread = _ConnectionTestThread(client, self)
        self._test_thread.result_ready.connect(self._on_test_finished)
        self._test_thread.start()

    def _on_test_finished(self, ok: bool, msg: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_status_label.setText(("✅ " if ok else "❌ ") + msg)

    def _on_accept(self) -> None:
        self._settings.update_many(
            {
                "focus_minutes": int(self.focus_min_combo.currentData()),
                "break_minutes": int(self.break_min_combo.currentData()),
                "long_break_minutes": int(self.long_break_min_combo.currentData()),
                "rounds_per_long_break": int(self.rounds_combo.currentData()),
                "idle_check_enabled": self.idle_check_box.isChecked(),
                "idle_threshold_minutes": int(
                    self.idle_threshold_combo.currentData()
                ),
                "user_name": self.user_name_edit.text().strip(),
                "theme": self.theme_combo.currentData(),
                "sound_enabled": self.sound_check.isChecked(),
                "sound_volume": int(self.sound_vol_slider.value()),
                "focus_always_on_top": self.focus_on_top_check.isChecked(),
                "llm_default_model": self.default_model_edit.text().strip()
                or "deepseek-chat",
                "llm_reasoner_model": self.reasoner_model_edit.text().strip()
                or "deepseek-reasoner",
                "monitor_enabled": self.monitor_check.isChecked(),
                "dnd_during_pomodoro": self.dnd_check.isChecked(),
                "r1_consecutive_abort_threshold": int(self.r1_spin.value()),
                "r2_afternoon_check_time": self.r2_time_btn.time_str(),
                "r3_daily_review_time": self.r3_time_btn.time_str(),
                "focus_reminder_interval_enabled": self.rem_interval_check.isChecked(),
                "focus_reminder_interval_minutes": max(
                    10, min(240, int(self.rem_interval_spin.value()))
                ),
                "focus_reminder_schedule_enabled": self.rem_schedule_check.isChecked(),
                "focus_reminder_schedule_times": normalize_schedule_times(
                    self._schedule_times
                ),
                "focus_reminder_active_hours_enabled": self.rem_active_check.isChecked(),
                "focus_reminder_active_start": self.rem_active_start_btn.time_str(),
                "focus_reminder_active_end": self.rem_active_end_btn.time_str(),
                "auto_check_updates": self.auto_update_check.isChecked(),
            }
        )
        self._settings.set_api_key(self.api_key_edit.text().strip())
        self.accept()
