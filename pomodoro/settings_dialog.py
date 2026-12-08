from __future__ import annotations

"""Settings dialog for appearance, DeepSeek API config, and proactive monitor."""

from typing import Callable, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .agent.llm_client import DeepSeekClient
from .settings import (
    BREAK_OPTIONS,
    FOCUS_OPTIONS,
    IDLE_THRESHOLD_OPTIONS,
    LONG_BREAK_OPTIONS,
    LONG_BREAK_ROUNDS_OPTIONS,
)
from .sound import SoundPlayer
from .theme import theme_names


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
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._on_preview_sound_cb = on_preview_sound
        self._fallback_sound_player: Optional[SoundPlayer] = None
        self._test_thread: Optional[_ConnectionTestThread] = None
        self.setWindowTitle("偏好与智能体设置")
        self.setModal(True)
        self.setMinimumWidth(440)
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        tabs = QTabWidget()

        # Tab 1: 番茄节奏
        tab_pomo = QWidget()
        pomo_form = QFormLayout(tab_pomo)
        pomo_form.setSpacing(12)

        self.focus_min_combo = QComboBox()
        for m in FOCUS_OPTIONS:
            label = "60 分钟（1 小时）" if m == 60 else f"{m} 分钟"
            self.focus_min_combo.addItem(label, m)
        pomo_form.addRow("专注时长", self.focus_min_combo)

        self.break_min_combo = QComboBox()
        for m in BREAK_OPTIONS:
            self.break_min_combo.addItem(f"{m} 分钟", m)
        pomo_form.addRow("短休息时长", self.break_min_combo)

        self.long_break_min_combo = QComboBox()
        for m in LONG_BREAK_OPTIONS:
            self.long_break_min_combo.addItem(f"{m} 分钟", m)
        pomo_form.addRow("长休息时长", self.long_break_min_combo)

        self.rounds_combo = QComboBox()
        for r in LONG_BREAK_ROUNDS_OPTIONS:
            self.rounds_combo.addItem(f"每 {r} 轮番茄", r)
        pomo_form.addRow("长休息间隔", self.rounds_combo)

        self.idle_check_box = QCheckBox("离开电脑回归时确认专注时长")
        self.idle_check_box.setToolTip("看纸质书或用 iPad 时不断表，回来再确认是否计入专注")
        pomo_form.addRow("离席确认", self.idle_check_box)

        self.idle_threshold_combo = QComboBox()
        for m in IDLE_THRESHOLD_OPTIONS:
            self.idle_threshold_combo.addItem(f"无操作超过 {m} 分钟", m)
        self.idle_check_box.toggled.connect(self.idle_threshold_combo.setEnabled)
        pomo_form.addRow("判定阈值", self.idle_threshold_combo)

        pomo_hint = QLabel("空闲状态下保存立即更新表盘；专注或休息进行中修改将于下一轮生效。")
        pomo_hint.setWordWrap(True)
        pomo_hint.setStyleSheet("color: #6E6E73; font-size: 12px; background: transparent;")
        pomo_form.addRow("", pomo_hint)
        tabs.addTab(tab_pomo, "番茄节奏")

        # Tab 2: 外观与音效
        tab_ui = QWidget()
        ui_form = QFormLayout(tab_ui)
        ui_form.setSpacing(12)

        self.user_name_edit = QLineEdit()
        self.user_name_edit.setMaxLength(20)
        self.user_name_edit.setPlaceholderText("如：小满（留空则不显示称呼）")
        ui_form.addRow("你的称呼", self.user_name_edit)

        self.theme_combo = QComboBox()
        for key, name in theme_names():
            self.theme_combo.addItem(name, key)
        ui_form.addRow("界面皮肤", self.theme_combo)

        self.sound_check = QCheckBox("阶段结束时播放提示音")
        ui_form.addRow("提示音", self.sound_check)

        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)
        self.sound_vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.sound_vol_slider.setRange(0, 100)
        self.sound_vol_slider.setSingleStep(5)
        self.sound_vol_slider.setPageStep(10)
        vol_row.addWidget(self.sound_vol_slider, stretch=1)

        self.sound_vol_label = QLabel("30%")
        self.sound_vol_label.setMinimumWidth(36)
        self.sound_vol_label.setStyleSheet("color: #6E6E73; background: transparent;")
        vol_row.addWidget(self.sound_vol_label)

        self.preview_sound_btn = QPushButton("试听")
        self.preview_sound_btn.setObjectName("toolbarBtn")
        self.preview_sound_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_sound_btn.clicked.connect(self._on_preview_sound)
        vol_row.addWidget(self.preview_sound_btn)

        self.sound_vol_slider.valueChanged.connect(
            lambda v: self.sound_vol_label.setText(f"{int(v)}%")
        )
        self.sound_check.toggled.connect(self._sync_sound_controls_enabled)
        ui_form.addRow("提示音量", vol_row)

        self.focus_on_top_check = QCheckBox("进入专注小窗时自动置顶显示")
        ui_form.addRow("专注窗口", self.focus_on_top_check)
        tabs.addTab(tab_ui, "外观与提示")

        # Tab 2: DeepSeek 云端接口
        tab_llm = QWidget()
        llm_form = QFormLayout(tab_llm)
        llm_form.setSpacing(12)

        key_row = QHBoxLayout()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        key_row.addWidget(self.api_key_edit, stretch=1)

        self._show_key_btn = QPushButton("显示")
        self._show_key_btn.setObjectName("toolbarBtn")
        self._show_key_btn.setCheckable(True)
        self._show_key_btn.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self._show_key_btn)
        llm_form.addRow("DeepSeek API Key", key_row)

        self.default_model_edit = QLineEdit()
        llm_form.addRow("日常主力模型", self.default_model_edit)

        self.reasoner_model_edit = QLineEdit()
        llm_form.addRow("深度思考模型", self.reasoner_model_edit)

        test_row = QHBoxLayout()
        self.test_btn = QPushButton("测试连通性")
        self.test_btn.clicked.connect(self._on_test_connection)
        test_row.addWidget(self.test_btn)
        self.test_status_label = QLabel("仅保存在本地独立密钥文件中，不会写入普通配置")
        self.test_status_label.setWordWrap(True)
        test_row.addWidget(self.test_status_label, stretch=1)
        llm_form.addRow("连接状态", test_row)
        tabs.addTab(tab_llm, "DeepSeek 模型")

        # Tab 3: 主动监测引擎
        tab_mon = QWidget()
        mon_form = QFormLayout(tab_mon)
        mon_form.setSpacing(12)

        self.monitor_check = QCheckBox("启用规则驱动主动监测")
        mon_form.addRow("主动监测", self.monitor_check)

        self.dnd_check = QCheckBox("番茄专注 RUNNING 期间禁止弹窗打扰")
        mon_form.addRow("免打扰铁律", self.dnd_check)

        self.r1_spin = QSpinBox()
        self.r1_spin.setRange(1, 10)
        mon_form.addRow("连续中断干预阈值", self.r1_spin)

        self.r2_edit = QLineEdit()
        self.r2_edit.setPlaceholderText("15:30")
        mon_form.addRow("午后预警时间", self.r2_edit)

        self.r3_edit = QLineEdit()
        self.r3_edit.setPlaceholderText("21:00")
        mon_form.addRow("晚间自动复盘时间", self.r3_edit)
        tabs.addTab(tab_mon, "主动监测")

        layout.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("primaryButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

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
        idle_enabled = bool(self._settings.idle_check_enabled)
        self.idle_check_box.setChecked(idle_enabled)
        self.idle_threshold_combo.setEnabled(idle_enabled)
        it_idx = self.idle_threshold_combo.findData(
            int(self._settings.idle_threshold_minutes)
        )
        if it_idx >= 0:
            self.idle_threshold_combo.setCurrentIndex(it_idx)

        self.api_key_edit.setText(self._settings.get_api_key())
        self.default_model_edit.setText(str(self._settings.llm_default_model))
        self.reasoner_model_edit.setText(str(self._settings.llm_reasoner_model))

        self.monitor_check.setChecked(bool(self._settings.monitor_enabled))
        self.dnd_check.setChecked(bool(self._settings.dnd_during_pomodoro))
        self.r1_spin.setValue(int(self._settings.r1_consecutive_abort_threshold))
        self.r2_edit.setText(str(self._settings.r2_afternoon_check_time))
        self.r3_edit.setText(str(self._settings.r3_daily_review_time))

    def _sync_sound_controls_enabled(self, enabled: bool) -> None:
        self.sound_vol_slider.setEnabled(bool(enabled))
        self.sound_vol_label.setEnabled(bool(enabled))
        self.preview_sound_btn.setEnabled(bool(enabled))

    def _on_preview_sound(self) -> None:
        vol = int(self.sound_vol_slider.value())
        if self._on_preview_sound_cb is not None:
            self._on_preview_sound_cb(vol)
            return
        if self._fallback_sound_player is None:
            self._fallback_sound_player = SoundPlayer(self._settings)
        self._fallback_sound_player.play(kind="focus", volume_override=vol)

    def _on_test_connection(self) -> None:
        temp_key = self.api_key_edit.text().strip()
        if not temp_key:
            self.test_status_label.setText("⚠️ 请先输入 DeepSeek API Key")
            return
        self.test_btn.setEnabled(False)
        self.test_status_label.setText("正在连接 DeepSeek…")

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
                "r1_consecutive_abort_threshold": self.r1_spin.value(),
                "r2_afternoon_check_time": self.r2_edit.text().strip() or "15:30",
                "r3_daily_review_time": self.r3_edit.text().strip() or "21:00",
            }
        )
        self._settings.set_api_key(self.api_key_edit.text().strip())
        self.accept()
