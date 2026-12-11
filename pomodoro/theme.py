from __future__ import annotations

"""Theme system: Apple White, Cream Sage, and Dark palettes rendered as QSS."""

from typing import Any, Dict, List, Tuple

THEMES: Dict[str, Dict[str, str]] = {
    "sakura_mist": {
        "name": "海盐樱花",
        "window_bg": "#FAF6F7",
        "text": "#2A2426",
        "muted": "#7D6F74",
        "accent": "#B87A86",
        "accent_hover": "#A46672",
        "accent_pressed": "#8F5560",
        "tomato_light": "#EA9A93",
        "tomato_accent": "#DE7E76",
        "tomato_dark": "#CE6B63",
        "surface": "#FFFFFF",
        "surface_subtle": "#F6EFF1",
        "surface_hover": "#F3E9EC",
        "surface_pressed": "#EADCE0",
        "segmented_bg": "#F1E8EA",
        "menu_bg": "#FFFDFD",
        "scrollbar_thumb": "#D5C4C8",
        "border": "#EADEE1",
        "progress_bg": "#EFE5E7",
        "dial_empty_top": "#FDF6F5",
        "dial_empty_bottom": "#F7E8E6",
        "dial_empty_text": "#6E4A4B",
        "break_accent": "#6C9178",
        "leaf": "#6C9178",
        "leaf_stem": "#567861",
        "user_bubble": "#B87A86",
        "user_bubble_text": "#FFFFFF",
        "ai_bubble": "#FFFFFF",
        "alert_bg": "#FDF5F2",
        "alert_border": "#D99B78",
        "badge_bg": "#F6EAEF",
        "badge_text": "#7D4854",
        "carry_bg": "#FAF0E2",
        "carry_text": "#8C5D32",
        "high_bg": "#FCE9EA",
        "high_text": "#A6444E",
        "pomo_bg": "#FDF0EE",
        "pomo_text": "#B8534B",
    },
    "apple_white": {
        "name": "苹果纯白",
        "window_bg": "#F5F5F7",
        "text": "#1D1D1F",
        "muted": "#6E6E73",
        "accent": "#0071E3",
        "accent_hover": "#0062C4",
        "accent_pressed": "#0055B3",
        "tomato_light": "#EC9B93",
        "tomato_accent": "#DF7D74",
        "tomato_dark": "#CF6A62",
        "surface": "#FFFFFF",
        "surface_subtle": "#F0F0F3",
        "surface_hover": "#F2F2F7",
        "surface_pressed": "#E5E5EA",
        "segmented_bg": "#EBEBF0",
        "menu_bg": "#FFFFFF",
        "scrollbar_thumb": "#C7C7CC",
        "border": "#E5E5EA",
        "progress_bg": "#E8E8ED",
        "dial_empty_top": "#FDF7F6",
        "dial_empty_bottom": "#F7EAE8",
        "dial_empty_text": "#664848",
        "break_accent": "#34C759",
        "leaf": "#34A853",
        "leaf_stem": "#4A7C2A",
        "user_bubble": "#1D1D1F",
        "user_bubble_text": "#FFFFFF",
        "ai_bubble": "#FFFFFF",
        "alert_bg": "#FFF7ED",
        "alert_border": "#F59E0B",
        "badge_bg": "#EEF2FF",
        "badge_text": "#3730A3",
        "carry_bg": "#FEF3C7",
        "carry_text": "#92400E",
        "high_bg": "#FEE2E2",
        "high_text": "#B91C1C",
        "pomo_bg": "#FFF1F0",
        "pomo_text": "#C84B3E",
    },
    "cream_sage": {
        "name": "奶油鼠尾草",
        "window_bg": "#F7F5F0",
        "text": "#262926",
        "muted": "#687069",
        "accent": "#5E7D6A",
        "accent_hover": "#4D6958",
        "accent_pressed": "#3F5749",
        "tomato_light": "#E89B92",
        "tomato_accent": "#DA7F75",
        "tomato_dark": "#CA6C63",
        "surface": "#FFFFFF",
        "surface_subtle": "#F2EFE8",
        "surface_hover": "#EFECE4",
        "surface_pressed": "#E6E1D6",
        "segmented_bg": "#EDEAE2",
        "menu_bg": "#FCFBF8",
        "scrollbar_thumb": "#CBC5B9",
        "border": "#E4DFD5",
        "progress_bg": "#E7E4DC",
        "dial_empty_top": "#FCF6F3",
        "dial_empty_bottom": "#F5E8E3",
        "dial_empty_text": "#6B4E4B",
        "break_accent": "#5E7D6A",
        "leaf": "#5E7D6A",
        "leaf_stem": "#4F6A59",
        "user_bubble": "#5E7D6A",
        "user_bubble_text": "#FFFFFF",
        "ai_bubble": "#FFFFFF",
        "alert_bg": "#FDF6EC",
        "alert_border": "#D99B4E",
        "badge_bg": "#EBF2ED",
        "badge_text": "#3C5746",
        "carry_bg": "#FAF0DC",
        "carry_text": "#8B5E24",
        "high_bg": "#FBEAEA",
        "high_text": "#A6443A",
        "pomo_bg": "#FBF0EE",
        "pomo_text": "#B34B3E",
    },
    "dark": {
        "name": "深邃夜色",
        "window_bg": "#18181B",
        "text": "#F4F4F5",
        "muted": "#A1A1AA",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "accent_pressed": "#1D4ED8",
        "tomato_light": "#E8968D",
        "tomato_accent": "#DA7D74",
        "tomato_dark": "#C4665E",
        "surface": "#242429",
        "surface_subtle": "#2E2E35",
        "surface_hover": "#2C2C34",
        "surface_pressed": "#35353F",
        "segmented_bg": "#1F1F24",
        "menu_bg": "#27272D",
        "scrollbar_thumb": "#4A4A55",
        "border": "#3A3A42",
        "progress_bg": "#33333B",
        "dial_empty_top": "#2B2527",
        "dial_empty_bottom": "#241F21",
        "dial_empty_text": "#F2E4E3",
        "break_accent": "#6FAE5C",
        "leaf": "#6FAE5C",
        "leaf_stem": "#7D9A55",
        "user_bubble": "#2563EB",
        "user_bubble_text": "#FFFFFF",
        "ai_bubble": "#242429",
        "alert_bg": "#2E261B",
        "alert_border": "#D97706",
        "badge_bg": "#333344",
        "badge_text": "#C7D2FE",
        "carry_bg": "#3B2F1B",
        "carry_text": "#FCD34D",
        "high_bg": "#3D2224",
        "high_text": "#FCA5A5",
        "pomo_bg": "#3A2525",
        "pomo_text": "#F87171",
    },
}

DEFAULT_THEME = "sakura_mist"


def theme_names() -> List[Tuple[str, str]]:
    return [(key, THEMES[key]["name"]) for key in THEMES]


def get_theme(key: str) -> Dict[str, Any]:
    if key == "light":
        key = "apple_white"
    return THEMES.get(key, THEMES[DEFAULT_THEME])


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    clean = (hex_color or "").strip().lstrip("#")
    if len(clean) != 6:
        return hex_color
    try:
        r = int(clean[0:2], 16)
        g = int(clean[2:4], 16)
        b = int(clean[4:6], 16)
    except ValueError:
        return hex_color
    clamped_a = max(0.0, min(1.0, float(alpha)))
    return f"rgba({r}, {g}, {b}, {clamped_a:.2f})"


def build_qss(key: str) -> str:
    """Build the app-wide QSS for the given theme key."""
    t = get_theme(key)
    overlay_bg = _hex_to_rgba(t["surface"], 0.92)
    return f"""
    QWidget {{
        background-color: {t['window_bg']};
        color: {t['text']};
        font-family: "MiSans", "HarmonyOS Sans SC", "PingFang SC", "Segoe UI Variable", "Microsoft YaHei UI", sans-serif;
        font-size: 13px;
    }}
    QFrame#cardPanel, QWidget#cardPanel {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 16px;
    }}
    QFrame#sidebarContainer {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 16px;
    }}
    QWidget#transparentContainer, QFrame#todoRow, QWidget#historyRow, QWidget#trashRow, QSplitter {{
        background: transparent;
        border: none;
    }}
    QLabel, QCheckBox, QRadioButton {{
        background: transparent;
    }}
    QLabel#greetingTitle {{
        color: {t['text']};
        font-size: 17px;
        font-weight: 500;
        background: transparent;
    }}
    QPushButton#greetingTitleBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        color: {t['text']};
        font-size: 16px;
        font-weight: 500;
        padding: 0px 2px 0px 0px;
        text-align: left;
    }}
    QPushButton#greetingTitleBtn:hover {{
        background: transparent;
        color: {t['accent']};
    }}
    QPushButton#greetingTitleBtn:pressed {{
        background: transparent;
        color: {t['accent_pressed']};
    }}
    QPushButton#greetingNameBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        color: {t['text']};
        font-size: 16px;
        font-weight: 500;
        padding: 0px 4px;
        text-align: left;
    }}
    QPushButton#greetingNameBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['accent']};
    }}
    QPushButton#greetingNameAddBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        color: {t['muted']};
        font-size: 12px;
        font-weight: 500;
        padding: 2px 6px;
        text-align: left;
    }}
    QPushButton#greetingNameAddBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['accent']};
    }}
    QLineEdit#greetingNameEdit {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['accent']};
        border-radius: 6px;
        padding: 0px 6px;
        font-size: 16px;
        font-weight: 500;
    }}
    QLabel#greetingSubline {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 400;
        background: transparent;
        padding: 0px;
    }}
    QPushButton#companionToggleBtn {{
        background-color: transparent;
        color: {t['text']};
        border: 1px solid transparent;
        border-radius: 10px;
        padding: 5px 11px;
        font-size: 13px;
        font-weight: 400;
    }}
    QPushButton#companionToggleBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
        color: {t['text']};
    }}
    QPushButton#companionToggleBtn:checked {{
        background-color: {t['surface_subtle']};
        border: 1px solid {t['border']};
        color: {t['text']};
        font-weight: 500;
    }}
    QPushButton#companionToggleBtn:checked:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
    }}
    QPushButton#companionToggleBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#topMenuBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 9px;
        padding: 0px;
        min-width: 30px;
        max-width: 30px;
        min-height: 30px;
        max-height: 30px;
    }}
    QPushButton#topMenuBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
    }}
    QPushButton#topMenuBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QLabel#chatHeaderTitle {{
        color: {t['text']};
        font-size: 14px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#chatHint {{
        color: {t['muted']};
        font-size: 12px;
        background: transparent;
        padding: 4px 2px;
    }}
    QLabel#phaseLabel {{
        color: {t['muted']};
        font-size: 13px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#focusBanner {{
        color: {t['muted']};
        font-size: 13px;
        font-weight: 400;
        background: transparent;
        padding: 2px 4px;
    }}
    QLabel#focusBannerActive {{
        color: {t['accent']};
        font-size: 14px;
        font-weight: 500;
        background: transparent;
        padding: 2px 2px;
    }}
    QPushButton#focusTargetBtn {{
        background: transparent;
        color: {t['text']};
        border: none;
        border-radius: 8px;
        padding: 2px 8px;
        font-size: 14px;
        font-weight: 500;
    }}
    QPushButton#focusTargetBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['accent']};
    }}
    QPushButton#focusTargetBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QLabel#groupHeaderLabel {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 500;
        background: transparent;
        padding: 4px 6px 2px 6px;
    }}
    QLabel#groupDeadlineLabel {{
        color: {t['muted']};
        font-size: 11px;
        font-weight: 400;
        background: transparent;
        padding: 4px 6px 2px 6px;
    }}
    QLabel#groupDeadlineUrgent {{
        color: {t['high_text']};
        font-size: 11px;
        font-weight: 500;
        background: transparent;
        padding: 4px 6px 2px 6px;
    }}
    QPushButton#todoSortBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 3px 8px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#todoSortBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#todoSortBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#prioExclaimBtn {{
        background-color: transparent;
        color: {t['high_text']};
        border: none;
        border-radius: 5px;
        padding: 0px 4px;
        font-size: 13px;
        font-weight: 700;
    }}
    QPushButton#prioExclaimBtn:hover {{
        background-color: {t['high_bg']};
    }}
    QPushButton#rowPrioBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 1px 6px;
        font-size: 11px;
        font-weight: 500;
    }}
    QPushButton#rowPrioBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
        color: {t['text']};
    }}
    QPushButton#rowProjectBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 1px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QPushButton#rowProjectBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
        color: {t['text']};
    }}
    QLabel#focusingTag {{
        background-color: {t['badge_bg']};
        color: {t['accent']};
        border-radius: 7px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 500;
    }}
    QFrame#todoRowActive {{
        background-color: {t['surface_subtle']};
        border: none;
        border-left: 3px solid {t['accent']};
        border-radius: 8px;
    }}
    QPushButton#flatTabBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 8px;
        padding: 3px 8px;
        font-size: 14px;
        font-weight: 400;
    }}
    QPushButton#flatTabBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#flatTabBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#flatTabBtnActive {{
        background-color: transparent;
        color: {t['text']};
        border: none;
        border-radius: 8px;
        padding: 3px 8px;
        font-size: 14px;
        font-weight: 500;
    }}
    QPushButton#flatTabBtnActive:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#flatTabBtnActive:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#subpageBackBtn {{
        background-color: transparent;
        color: {t['accent']};
        border: none;
        border-radius: 7px;
        padding: 3px 8px 3px 4px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#subpageBackBtn:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#subpageBackBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QLabel#subpageTitle {{
        color: {t['text']};
        font-size: 14px;
        font-weight: 500;
        background: transparent;
        padding-left: 2px;
    }}
    QLabel#subpageDivider {{
        color: {t['border']};
        font-size: 13px;
        background: transparent;
        padding: 0px 2px;
    }}
    QPushButton#viewSwitcherBtn {{
        background-color: transparent;
        color: {t['text']};
        border: none;
        border-radius: 8px;
        padding: 3px 8px 3px 4px;
        font-size: 15px;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#viewSwitcherBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#viewSwitcherBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#drawerGrabberBtn {{
        background: transparent;
        border: none;
        padding: 0px;
    }}
    QPushButton#collapseChevronBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 4px 8px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton#collapseChevronBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#collapseChevronBtn:pressed {{
        background-color: {t['surface_pressed']};
        color: {t['text']};
    }}
    QPushButton#moreDotsBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 2px 8px;
        font-size: 15px;
        font-weight: 500;
    }}
    QPushButton#moreDotsBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#moreDotsBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QProgressBar#todayProgressRibbon {{
        background-color: {t['border']};
        border: none;
        border-radius: 1px;
        max-height: 3px;
        min-height: 3px;
    }}
    QProgressBar#todayProgressRibbon::chunk {{
        background-color: {t['break_accent']};
        border-radius: 1px;
    }}
    QLabel#statsPill {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 12px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 500;
    }}
    QLabel#quoteLabel {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 400;
        background: transparent;
        border-radius: 8px;
        padding: 6px 12px;
    }}
    QLabel#quoteLabel:hover {{
        color: {t['text']};
        background-color: {t['surface_subtle']};
    }}
    QPushButton {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 6px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
        color: {t['text']};
    }}
    QPushButton:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton:disabled {{
        color: {t['muted']};
        background-color: {t['surface_subtle']};
    }}
    QPushButton#primaryButton {{
        background-color: {t['accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        padding: 7px 20px;
        font-weight: 500;
    }}
    QPushButton#primaryButton:hover {{
        background-color: {t['accent_hover']};
        color: #FFFFFF;
    }}
    QPushButton#primaryButton:pressed {{
        background-color: {t['accent_pressed']};
        color: #FFFFFF;
    }}
    QPushButton#dangerButton {{
        background-color: transparent;
        color: {t['tomato_accent']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 6px 14px;
        font-weight: 500;
    }}
    QPushButton#dangerButton:hover {{
        background-color: {t['high_bg']};
        color: {t['tomato_accent']};
        border-color: {t['tomato_accent']};
    }}
    QPushButton#dangerButton:pressed {{
        background-color: {t['tomato_accent']};
        color: #FFFFFF;
        border-color: {t['tomato_accent']};
    }}
    QPushButton#toolbarBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 5px 10px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#toolbarBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#toolbarBtn:pressed {{
        background-color: {t['surface_pressed']};
        color: {t['text']};
    }}
    QPushButton#applePillSelect {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 5px 11px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#applePillSelect:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
        color: {t['text']};
    }}
    QPushButton#applePillSelect:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#appleTogglePill {{
        background-color: {t['surface_subtle']};
        color: {t['muted']};
        border: 1px solid {t['border']};
        border-radius: 12px;
        min-height: 22px;
        padding: 2px 10px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#appleTogglePill:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#appleTogglePill:checked {{
        background-color: {t['badge_bg']};
        color: {t['accent']};
        border-color: {t['accent']};
        font-weight: 500;
    }}
    QPushButton#chipButton {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 11px;
        min-height: 22px;
        padding: 3px 10px;
        font-size: 12px;
    }}
    QPushButton#chipButton:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['accent']};
        color: {t['accent']};
    }}
    QPushButton#chipButton:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QFrame#segmentedControl {{
        background-color: {t['segmented_bg']};
        border: none;
        border-radius: 9px;
        padding: 2px;
    }}
    QPushButton#segTabBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 4px 12px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#segTabBtn:hover {{
        background-color: transparent;
        color: {t['text']};
    }}
    QPushButton#segTabBtnActive {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 7px;
        padding: 4px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#rowActionBtn {{
        background-color: {t['surface_subtle']};
        color: {t['accent']};
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 3px 10px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#rowActionBtn:hover {{
        background-color: {t['accent']};
        color: #FFFFFF;
    }}
    QPushButton#rowDeleteBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 3px 7px;
        font-size: 13px;
        font-weight: 600;
    }}
    QPushButton#rowDeleteBtn:hover {{
        background-color: {t['high_bg']};
        color: {t['high_text']};
    }}
    QLabel#carryTag {{
        background-color: {t['carry_bg']};
        color: {t['carry_text']};
        border-radius: 7px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#highPrioTag {{
        background-color: {t['high_bg']};
        color: {t['high_text']};
        border-radius: 7px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#pomoBadge {{
        background-color: {t['pomo_bg']};
        color: {t['pomo_text']};
        border-radius: 7px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#focusTimeBadge {{
        background-color: {t['pomo_bg']};
        color: {t['pomo_text']};
        border-radius: 7px;
        padding: 1px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#completedTimeLabel {{
        color: {t['muted']};
        font-size: 11px;
        font-weight: 400;
        background: transparent;
        padding: 0px 4px;
    }}
    QPushButton#expandTaskHintBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 8px;
        padding: 5px 14px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#expandTaskHintBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#expandTaskHintBtn:pressed {{
        background-color: {t['surface_pressed']};
        color: {t['text']};
    }}
    QLabel#projectTag {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 7px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 500;
    }}
    QFrame#projectFilterBanner {{
        background-color: {t['badge_bg']};
        border: 1px solid {t['border']};
        border-radius: 9px;
    }}
    QFrame#projectCard {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 13px;
    }}
    QProgressBar#projectProgress {{
        background-color: {t['progress_bg']};
        border: none;
        border-radius: 3px;
        max-height: 6px;
        min-height: 6px;
    }}
    QProgressBar#projectProgress::chunk {{
        background-color: {t['accent']};
        border-radius: 3px;
    }}
    QPushButton#projectCardPrimaryBtn {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#projectCardPrimaryBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['border']};
        color: {t['text']};
    }}
    QPushButton#projectCardPrimaryBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#projectCardGhostBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 3px 7px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#projectCardGhostBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#projectCardGhostBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QLabel#breakCardTitle {{
        font-size: 13px;
        font-weight: 500;
        color: {t['break_accent']};
        background: transparent;
    }}
    QLabel#breakTimeLabel {{
        font-size: 42px;
        font-weight: 400;
        color: {t['text']};
        background: transparent;
        padding: 2px 0px;
    }}
    QLabel#breakTipLabel {{
        font-size: 12px;
        color: {t['muted']};
        background: transparent;
        padding: 0px 6px;
    }}
    QFrame#breakStrip {{
        background-color: {t['surface_subtle']};
        border: 1px solid {t['border']};
        border-radius: 12px;
    }}
    QLabel#breakStripTitle {{
        font-size: 13px;
        font-weight: 500;
        color: {t['break_accent']};
        background: transparent;
    }}
    QProgressBar#breakProgress {{
        background-color: {t['progress_bg']};
        border: none;
        border-radius: 3px;
        max-height: 6px;
        min-height: 6px;
    }}
    QProgressBar#breakProgress::chunk {{
        background-color: {t['break_accent']};
        border-radius: 3px;
    }}
    QPushButton#docLinkBtn {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 500;
    }}
    QPushButton#docLinkBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['accent']};
        color: {t['accent']};
    }}
    QLabel#dateGroupHeader {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 500;
        background: transparent;
        padding: 4px 4px 2px 4px;
    }}
    QLabel#trashNotice {{
        background-color: {t['surface_subtle']};
        color: {t['muted']};
        border: 1px solid {t['border']};
        border-radius: 10px;
        padding: 7px 10px;
        font-size: 12px;
    }}
    QLineEdit, QComboBox, QSpinBox, QTextEdit {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 6px 10px;
        color: {t['text']};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus {{
        border-color: {t['accent']};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
        background: transparent;
    }}
    QComboBox QAbstractItemView {{
        background-color: {t['menu_bg']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        selection-background-color: {t['accent']};
        selection-color: #FFFFFF;
        outline: none;
    }}
    QMenu {{
        background-color: {t['menu_bg']};
        border: 1px solid {t['border']};
        border-radius: 10px;
        padding: 5px;
    }}
    QMenu::item {{
        padding: 6px 16px;
        border-radius: 6px;
        color: {t['text']};
        background: transparent;
    }}
    QMenu::item:selected {{
        background-color: {t['accent']};
        color: #FFFFFF;
    }}
    QMenu::separator {{
        height: 1px;
        background: {t['border']};
        margin: 4px 8px;
    }}
    QTabWidget::pane {{
        border: 1px solid {t['border']};
        border-radius: 12px;
        background-color: {t['surface']};
        padding: 8px;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 6px 14px;
        margin-right: 4px;
        font-weight: 500;
    }}
    QTabBar::tab:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QTabBar::tab:selected {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        font-weight: 600;
    }}
    QListWidget {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 12px;
        padding: 4px;
        color: {t['text']};
        outline: none;
    }}
    QListWidget::item {{
        padding: 2px 4px;
        border-radius: 8px;
        background: transparent;
    }}
    QListWidget::item:selected {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
    }}
    QFrame#userBubble {{
        background-color: {t['accent']};
        border-radius: 15px;
        padding: 2px;
    }}
    QLabel#userBubbleText {{
        color: #FFFFFF;
        background: transparent;
        font-size: 13px;
    }}
    QFrame#aiBubble {{
        background-color: {t['surface_subtle']};
        border: none;
        border-radius: 15px;
    }}
    QFrame#alertBubble {{
        background-color: {t['alert_bg']};
        border: 1px solid {t['alert_border']};
        border-radius: 15px;
    }}
    QFrame#aiBubble QLabel, QFrame#alertBubble QLabel {{
        background: transparent;
    }}
    QFrame#chatComposer {{
        background-color: {t['surface_subtle']};
        border: 1px solid {t['border']};
        border-radius: 14px;
    }}
    QLineEdit#composerInput {{
        background: transparent;
        border: none;
        padding: 6px 8px;
        color: {t['text']};
        font-size: 13px;
    }}
    QPushButton#composerSendBtn {{
        background-color: {t['accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 11px;
        min-height: 24px;
        padding: 4px 13px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#composerSendBtn:hover {{
        background-color: {t['accent_hover']};
    }}
    QPushButton#composerSendBtn:pressed {{
        background-color: {t['accent_pressed']};
    }}
    QPushButton#composerSendBtn:disabled {{
        background-color: {t['border']};
        color: {t['muted']};
    }}
    QLabel#toolStatusPill {{
        background-color: {t['badge_bg']};
        color: {t['badge_text']};
        border-radius: 10px;
        padding: 3px 8px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#receiptPill {{
        background-color: {t['badge_bg']};
        color: {t['accent']};
        border-radius: 8px;
        padding: 3px 8px;
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#actionHeader {{
        font-size: 11px;
        font-weight: 500;
        color: {t['muted']};
        background: transparent;
        padding-top: 2px;
    }}
    QPushButton#actionPrimaryBtn {{
        background-color: {t['accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#actionPrimaryBtn:hover {{
        background-color: {t['accent_hover']};
        color: #FFFFFF;
    }}
    QPushButton#actionPrimaryBtn:pressed {{
        background-color: {t['accent_pressed']};
        color: #FFFFFF;
    }}
    QPushButton#actionPrimaryBtn:disabled {{
        background-color: {t['surface_pressed']};
        color: {t['muted']};
    }}
    QPushButton#actionSecondaryBtn {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#actionSecondaryBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
        border-color: {t['border']};
    }}
    QPushButton#actionSecondaryBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#actionSecondaryBtn:disabled {{
        background-color: transparent;
        color: {t['muted']};
    }}
    QLabel#chatEffectBar {{
        background-color: {t['surface_subtle']};
        color: {t['muted']};
        border-radius: 8px;
        padding: 5px 10px;
        font-size: 11px;
        font-weight: 500;
    }}
    QPushButton#chatHistoryToggleBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 7px;
        padding: 4px 8px;
        font-size: 12px;
        font-weight: 400;
        text-align: left;
    }}
    QPushButton#chatHistoryToggleBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#chatHistoryToggleBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#actionLinkBtn {{
        background-color: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 6px;
        padding: 3px 4px;
        font-size: 11px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#actionLinkBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['accent']};
    }}
    QPushButton#actionLinkBtn:disabled {{
        color: {t['muted']};
    }}
    QTextBrowser, QPlainTextEdit#thinkingBox {{
        background-color: transparent;
        border: none;
        color: {t['text']};
    }}
    QPlainTextEdit#thinkingBox {{
        background-color: {t['surface']};
        border: 1px dashed {t['border']};
        border-radius: 8px;
        color: {t['muted']};
        font-size: 12px;
        padding: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 2px 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {t['scrollbar_thumb']};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}
    QFrame#focusCapsule {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 23px;
    }}
    QLabel#focusCapsuleText {{
        color: {t['text']};
        font-size: 13px;
        font-weight: 500;
        background: transparent;
    }}
    QPushButton#hoverIconBtn {{
        background-color: {t['surface']};
        color: {t['muted']};
        border: 1px solid {t['border']};
        border-radius: 13px;
        padding: 0px;
        min-width: 26px;
        max-width: 26px;
        min-height: 26px;
        max-height: 26px;
        font-size: 13px;
    }}
    QPushButton#hoverIconBtn:hover {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
    }}
    QPushButton#hoverIconBtn:checked {{
        background-color: {t['badge_bg']};
        color: {t['badge_text']};
        border-color: {t['accent']};
    }}
    QFrame#focusControlsOverlay {{
        background-color: {overlay_bg};
        border: 1px solid {t['border']};
        border-radius: 14px;
    }}
    QDialog#welcomeDialog {{
        background-color: {t['window_bg']};
    }}
    QFrame#welcomeCard {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 18px;
    }}
    QLabel#welcomeEyebrow {{
        color: {t['accent']};
        font-size: 12px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#welcomeTitle {{
        color: {t['text']};
        font-size: 19px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#welcomeBody {{
        color: {t['text']};
        font-size: 13px;
        background: transparent;
    }}
    QLabel#welcomeFooter {{
        color: {t['muted']};
        font-size: 12px;
        background: transparent;
        padding-top: 2px;
    }}
    QFrame#calendarPopupCard {{
        background-color: {t['menu_bg']};
        border: 1px solid {t['border']};
        border-radius: 14px;
    }}
    QPushButton#datePickerIconBtn {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 0px;
        min-width: 32px;
        max-width: 32px;
        min-height: 32px;
        max-height: 32px;
    }}
    QPushButton#datePickerIconBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['accent']};
    }}
    QPushButton#datePickerIconBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QPushButton#calHeaderTitleBtn {{
        background: transparent;
        color: {t['text']};
        border: none;
        border-radius: 7px;
        padding: 4px 8px;
        font-size: 14px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#calHeaderTitleBtn:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#calNavBtn {{
        background: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 14px;
        padding: 0px;
        min-width: 28px;
        max-width: 28px;
        min-height: 28px;
        max-height: 28px;
        font-size: 14px;
        font-weight: 500;
    }}
    QPushButton#calNavBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#calNavBtn:pressed {{
        background-color: {t['surface_pressed']};
    }}
    QLabel#calWeekdayLabel {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 400;
        background: transparent;
    }}
    QPushButton#calDayBtn,
    QPushButton#calDayOtherMonth,
    QPushButton#calDayToday,
    QPushButton#calDaySelected {{
        border-radius: 17px;
        padding: 0px;
        font-size: 13px;
    }}
    QPushButton#calDayBtn {{
        background: transparent;
        color: {t['text']};
        border: none;
        font-weight: 400;
    }}
    QPushButton#calDayBtn:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#calDayOtherMonth {{
        background: transparent;
        color: {t['muted']};
        border: none;
        font-weight: 400;
    }}
    QPushButton#calDayOtherMonth:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#calDayToday {{
        background: transparent;
        color: {t['accent']};
        border: 1px solid {t['accent']};
        font-weight: 500;
    }}
    QPushButton#calDayToday:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#calDaySelected {{
        background-color: {t['accent']};
        color: #FFFFFF;
        border: none;
        font-weight: 500;
    }}
    QPushButton#calDaySelected:hover {{
        background-color: {t['accent_hover']};
        color: #FFFFFF;
    }}
    QPushButton#calMonthBtn {{
        background: transparent;
        color: {t['text']};
        border: none;
        border-radius: 9px;
        padding: 6px 4px;
        font-size: 13px;
        font-weight: 400;
    }}
    QPushButton#calMonthBtn:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#calMonthSelected {{
        background-color: {t['accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 9px;
        padding: 6px 4px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#calMonthSelected:hover {{
        background-color: {t['accent_hover']};
        color: #FFFFFF;
    }}
    QFrame#calDivider {{
        background-color: {t['border']};
        max-height: 1px;
        min-height: 1px;
        border: none;
    }}
    QWidget#focusReminderRoot {{
        background: transparent;
        border: none;
    }}
    QFrame#focusReminderCard {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 16px;
    }}
    QLabel#focusReminderTitle {{
        color: {t['text']};
        font-size: 14px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#focusReminderSubtitle {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 400;
        background: transparent;
    }}
    QPushButton#focusReminderCloseBtn {{
        background: transparent;
        border: none;
        border-radius: 11px;
        color: {t['muted']};
        font-size: 15px;
        font-weight: 500;
        padding: 0px;
    }}
    QPushButton#focusReminderCloseBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#focusReminderPrimaryBtn {{
        background-color: {t['break_accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 9px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#focusReminderPrimaryBtn:hover {{
        background-color: {t['leaf_stem']};
    }}
    QPushButton#focusReminderSecondaryBtn {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 5px 11px;
        font-size: 12px;
        font-weight: 400;
    }}
    QPushButton#focusReminderSecondaryBtn:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#focusReminderGhostBtn {{
        background: transparent;
        color: {t['muted']};
        border: none;
        border-radius: 8px;
        padding: 5px 6px;
        font-size: 12px;
        font-weight: 400;
    }}
    QPushButton#focusReminderGhostBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QFrame#reminderTimeChip {{
        background-color: {t['surface_subtle']};
        border: 1px solid {t['border']};
        border-radius: 12px;
    }}
    QLabel#reminderTimeChipLabel {{
        color: {t['text']};
        font-size: 12px;
        font-weight: 500;
        background: transparent;
    }}
    QPushButton#reminderTimeChipRemove {{
        background: transparent;
        border: none;
        color: {t['muted']};
        font-size: 13px;
        font-weight: 500;
        padding: 0px 1px;
    }}
    QPushButton#reminderTimeChipRemove:hover {{
        color: {t['text']};
    }}
    QPushButton#reminderAddChipBtn {{
        background-color: {t['surface_subtle']};
        color: {t['accent']};
        border: 1px dashed {t['border']};
        border-radius: 12px;
        padding: 4px 11px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#reminderAddChipBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['accent']};
    }}
    QPushButton#reminderAddChipBtn:disabled {{
        color: {t['muted']};
    }}
    QDialog#settingsDialog {{
        background-color: {t['window_bg']};
    }}
    QFrame#settingsSidebar {{
        background-color: {t['surface_subtle']};
        border-right: 1px solid {t['border']};
    }}
    QLabel#settingsSidebarTitle {{
        color: {t['muted']};
        font-size: 11px;
        font-weight: 500;
        padding: 0px 8px;
        background: transparent;
    }}
    QPushButton#settingsNavBtn {{
        background: transparent;
        color: {t['muted']};
        border: 1px solid transparent;
        border-radius: 9px;
        padding: 7px 10px;
        font-size: 13px;
        font-weight: 400;
        text-align: left;
    }}
    QPushButton#settingsNavBtn:hover {{
        background-color: {t['surface_hover']};
        color: {t['text']};
    }}
    QPushButton#settingsNavBtn:checked {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        color: {t['text']};
        font-weight: 500;
    }}
    QWidget#settingsContentArea {{
        background-color: {t['window_bg']};
    }}
    QLabel#settingsPageTitle {{
        color: {t['text']};
        font-size: 17px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#settingsPageSubtitle {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 400;
        background: transparent;
    }}
    QLabel#settingsSectionLabel {{
        color: {t['muted']};
        font-size: 11px;
        font-weight: 500;
        padding: 2px 4px 0px 4px;
        background: transparent;
    }}
    QFrame#settingsGroupCard {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 13px;
    }}
    QLabel#settingsRowTitle {{
        color: {t['text']};
        font-size: 13px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#settingsRowSubtitle {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 400;
        background: transparent;
    }}
    QFrame#settingsRowDivider {{
        background-color: {t['border']};
        max-height: 1px;
        min-height: 1px;
        border: none;
    }}
    QFrame#settingsFooter {{
        background-color: {t['window_bg']};
        border-top: 1px solid {t['border']};
    }}
    QFrame#appleStepper {{
        background-color: {t['surface_subtle']};
        border: 1px solid {t['border']};
        border-radius: 9px;
    }}
    QPushButton#appleStepperBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        color: {t['text']};
        font-size: 14px;
        font-weight: 500;
        padding: 0px;
    }}
    QPushButton#appleStepperBtn:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton#appleStepperBtn:disabled {{
        color: {t['muted']};
    }}
    QLabel#appleStepperValue {{
        color: {t['text']};
        font-size: 12px;
        font-weight: 500;
        background: transparent;
    }}
    QFrame#appleSegTrack {{
        background-color: {t['segmented_bg']};
        border: none;
        border-radius: 9px;
    }}
    QPushButton#appleSegBtn {{
        background: transparent;
        color: {t['muted']};
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 4px 9px;
        font-size: 12px;
        font-weight: 400;
    }}
    QPushButton#appleSegBtn:hover {{
        color: {t['text']};
    }}
    QPushButton#appleSegBtn:checked {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        font-weight: 500;
    }}
    QPushButton#appleSegBtn:disabled {{
        color: {t['muted']};
    }}
    QPushButton#appleTimeBtn {{
        background-color: {t['surface_subtle']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 5px 24px 5px 11px;
        font-size: 13px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#appleTimeBtn:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['accent']};
    }}
    QPushButton#appleTimeBtn:disabled {{
        color: {t['muted']};
    }}
    QFrame#appleTimePopup {{
        background-color: {t['menu_bg']};
        border: 1px solid {t['border']};
        border-radius: 14px;
    }}
    QLabel#appleTimePopupTitle {{
        color: {t['muted']};
        font-size: 12px;
        font-weight: 500;
        background: transparent;
    }}
    QLabel#appleTimePopupPreview {{
        color: {t['accent']};
        font-size: 14px;
        font-weight: 600;
        background: transparent;
    }}
    QListWidget#appleTimeColumn {{
        background-color: {t['surface_subtle']};
        border: 1px solid {t['border']};
        border-radius: 9px;
        padding: 3px;
        outline: none;
    }}
    QListWidget#appleTimeColumn::item {{
        padding: 5px 8px;
        border-radius: 6px;
        color: {t['text']};
        font-size: 13px;
    }}
    QListWidget#appleTimeColumn::item:selected {{
        background-color: {t['accent']};
        color: #FFFFFF;
        font-weight: 500;
    }}
    QPushButton#appleTimeConfirmBtn {{
        background-color: {t['break_accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 9px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#appleTimeConfirmBtn:hover {{
        background-color: {t['leaf_stem']};
    }}
    QSlider::groove:horizontal {{
        border: none;
        height: 4px;
        background: {t['progress_bg']};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {t['break_accent']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 1px solid {t['border']};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{
        border-color: {t['accent']};
    }}
    QLabel#updateVersionBadge {{
        background-color: {t['badge_bg']};
        color: {t['badge_text']};
        border-radius: 7px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QFrame#updateNotesCard {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 13px;
    }}
    QTextBrowser#updateNotesView {{
        background: transparent;
        border: none;
        color: {t['text']};
        font-size: 13px;
    }}
    QProgressBar#updateProgressBar {{
        background-color: {t['progress_bg']};
        border: none;
        border-radius: 4px;
    }}
    QProgressBar#updateProgressBar::chunk {{
        background-color: {t['break_accent']};
        border-radius: 4px;
    }}
    """
