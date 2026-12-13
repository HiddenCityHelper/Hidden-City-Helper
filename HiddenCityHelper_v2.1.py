#HiddenCityHelper2.1
#part01
import ctypes
from ctypes import wintypes
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import cv2
import numpy as np
from PIL import Image, ImageGrab, ImageOps, ImageTk

# High DPI（高解像度モニター）でのキャプチャ座標ズレ防止設定
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# 64bit環境でのポインタ切り詰めを防ぐためWin32 APIの型を明示定義
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

user32.GetWindowDC.argtypes = [wintypes.HWND]
user32.GetWindowDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


gdi32.GetDIBits.argtypes = [
    wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
    ctypes.c_void_p, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int

#part02
CAPTURE_PRESETS = {
    "PC版 / Steam / Store": {"window_titles": ["Hidden City"]},
    "BlueStacks 5": {"window_titles": ["Hidden City", "BlueStacks App Player"]},
    "LDPlayer": {"window_titles": ["LDPlayer"]},
    "NoxPlayer": {"window_titles": ["NoxPlayer"]},
    "MEmu": {"window_titles": ["MEmu"]},
    "MuMu Player 12": {"window_titles": ["MuMu", "MuMuPlayer"]},
    "カスタム（タイトル指定）": {"window_titles": []},
}

APP_TITLE = "探索ゲーム 画面比較＆マーカー補助ツール Ver 2.1"
DEBUG_LOG_ENABLED = False
DEFAULT_SPLIT_OFFSET_PAST = 0
DEFAULT_SPLIT_OFFSET_MIRROR = 1


def get_base_dir() -> str:
    """設定JSONやログを永続保存するEXE/スクリプト自身のフォルダを返す"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_resource_path(rel_path: str) -> str:
    """PyInstaller(--onefile)の一時展開先(sys._MEIPASS)または通常フォルダから同梱ファイルを取得"""
    base = getattr(sys, "_MEIPASS", get_base_dir())
    return os.path.join(base, rel_path)


def get_config_path() -> str:
    return os.path.join(get_base_dir(), "viewer_helper_config.json")


def get_debug_log_path() -> str:
    return os.path.join(get_base_dir(), "debug_log.txt")


def write_debug_log(msg: str, reset: bool = False):
    if not DEBUG_LOG_ENABLED:
        return
    try:
        path = get_debug_log_path()
        mode = "w" if reset else "a"
        ts = time.strftime("%H:%M:%S")
        with open(path, mode, encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def load_app_config() -> dict:
    default_cfg = {
        "menu_align": "right",
        "geometry": "1220x880+100+100",
        "is_maximized": False,
        "link_item_clear": False,
        "capture_preset": "PC版 / Steam / Store",
        "custom_window_title": "",
        "default_marker_radius": 35,
        "flicker_interval_ms": 500,
        "split_offset_x_past": DEFAULT_SPLIT_OFFSET_PAST,
        "split_offset_x_mirror": DEFAULT_SPLIT_OFFSET_MIRROR,
        "mode_btn_font_size": 10,
        "mode_btn_pad_x": 12,
        "sub_btn_font_size": 9,
        "sub_btn_pad_x": 8,
        "debug_log_enabled": False,
        "app_icon_choice": "icon_A",
        "pause_cut_px": 70,
        "item_cut_px": 101,
        "show_ingame_cut_adjust": False,
    }
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                default_cfg.update(data)
        except Exception:
            pass
    return default_cfg


def save_app_config(cfg: dict):
    path = get_config_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

#part03
class WindowCapture:
    """64bit対応のWin32 APIで対象ウィンドウの描画領域を安全にキャプチャするクラス"""

    @staticmethod
    def _get_hwnd_exe_name(hwnd) -> str:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not h_proc:
            return ""
        try:
            size = wintypes.DWORD(512)
            buf = ctypes.create_unicode_buffer(512)
            if kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            kernel32.CloseHandle(h_proc)

    @classmethod
    def scan_visible_windows(cls, preset_name: str = "PC版 / Steam / Store"):
        """選択されたプラットフォーム（エミュレーター・ゲーム本体）に該当するウィンドウのみ抽出して返す"""
        write_debug_log(f"稼働中ウィンドウ一覧取得開始 (preset={preset_name})")
        preset_exe_map = {
            "PC版 / Steam / Store": {"hiddencity.exe", "g5_hiddencity.exe", "wwa.exe"},
            "BlueStacks 5": {"hd-player.exe"},
            "LDPlayer": {"dnplayer.exe"},
            "NoxPlayer": {"nox.exe"},
            "MEmu": {"memu.exe"},
            "MuMu Player 12": {"mumuplayer.exe", "mumunxdevice.exe", "nemudplayer.exe"},
        }
        all_emu_exes = {
            "hd-player.exe", "dnplayer.exe", "nox.exe", "memu.exe",
            "mumuplayer.exe", "mumunxdevice.exe", "nemudplayer.exe",
        }
        ignore_exes = {
            "explorer.exe", "applicationframehost.exe", "textinputhost.exe",
            "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
            "code.exe", "devenv.exe", "cmd.exe", "powershell.exe", "windowsterminal.exe",
            "discord.exe", "slack.exe", "line.exe", "taskmgr.exe",
        }

        target_exes = preset_exe_map.get(preset_name)
        items = []
        seen_titles = set()
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enum_proc(hwnd, lParam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value.strip()
            if not title or APP_TITLE in title:
                return True

            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if w < 200 or h < 200:
                return True

            exe_name = cls._get_hwnd_exe_name(hwnd)
            if exe_name in ignore_exes:
                return True

            if preset_name == "カスタム（タイトル指定）":
                matched = True
            elif preset_name == "PC版 / Steam / Store":
                matched = (
                    (exe_name in target_exes)
                    or ("hidden city" in title.lower())
                    or ("hiddencity" in exe_name)
                )
            else:
                matched = (exe_name in target_exes) or (exe_name in all_emu_exes)

            if matched and title not in seen_titles:
                seen_titles.add(title)
                disp = f"[{exe_name or 'app'}]  {title}  ({w}x{h})"
                items.append({"title": title, "exe": exe_name, "display": disp})
            return True

        user32.EnumWindows(WNDENUMPROC(enum_proc), 0)
        write_debug_log(f"稼働中ウィンドウ一覧取得完了: {len(items)}件")
        return items

    @staticmethod
    def find_target_window(preset_name: str = "PC版 / Steam / Store", custom_title: str = ""):
        preset = CAPTURE_PRESETS.get(preset_name, CAPTURE_PRESETS["PC版 / Steam / Store"])
        target_titles = list(preset.get("window_titles", []))
        if custom_title and custom_title.strip():
            target_titles.insert(0, custom_title.strip())

        found_priority = ctypes.c_void_p(0)
        found_secondary = ctypes.c_void_p(0)
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enum_windows_proc(hwnd, lParam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value
                if APP_TITLE in title:
                    return True
                for idx, kw in enumerate(target_titles):
                    if kw and kw.lower() in title.lower():
                        if idx == 0 and not found_priority.value:
                            found_priority.value = hwnd
                        elif not found_secondary.value:
                            found_secondary.value = hwnd
                        break
            return True

        user32.EnumWindows(WNDENUMPROC(enum_windows_proc), 0)
        main_hwnd = found_priority.value if found_priority.value else found_secondary.value
        if not main_hwnd:
            return None, None

        wrect = wintypes.RECT()
        user32.GetWindowRect(main_hwnd, ctypes.byref(wrect))
        main_area = max(1, (wrect.right - wrect.left) * (wrect.bottom - wrect.top))

        inner_best_area = 0
        inner_best_rect = None
        fallback_area = 0
        fallback_rect = None

        def enum_child_proc(hwnd, lParam):
            nonlocal inner_best_area, inner_best_rect, fallback_area, fallback_rect
            if user32.IsWindowVisible(hwnd):
                crect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(crect))
                w = crect.right - crect.left
                h = crect.bottom - crect.top
                area = w * h
                if w > 300 and h > 300:
                    if area < main_area * 0.98 and area > inner_best_area:
                        inner_best_area = area
                        inner_best_rect = (crect.left, crect.top, crect.right, crect.bottom)
                    if area > fallback_area:
                        fallback_area = area
                        fallback_rect = (crect.left, crect.top, crect.right, crect.bottom)
            return True

        user32.EnumChildWindows(main_hwnd, WNDENUMPROC(enum_child_proc), 0)
        if inner_best_rect is not None:
            return main_hwnd, inner_best_rect
        if fallback_rect is not None:
            return main_hwnd, fallback_rect

        rect = wintypes.RECT()
        user32.GetClientRect(main_hwnd, ctypes.byref(rect))
        pt_tl = wintypes.POINT(rect.left, rect.top)
        pt_br = wintypes.POINT(rect.right, rect.bottom)
        user32.ClientToScreen(main_hwnd, ctypes.byref(pt_tl))
        user32.ClientToScreen(main_hwnd, ctypes.byref(pt_br))
        return main_hwnd, (pt_tl.x, pt_tl.y, pt_br.x, pt_br.y)

#part04
    @classmethod
    def _capture_hwnd_printwindow(cls, hwnd):
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w <= 0 or h <= 0:
            return None

        hwnd_dc = user32.GetWindowDC(hwnd)
        if not hwnd_dc:
            return None
        mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
        bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
        old_bmp = gdi32.SelectObject(mem_dc, bmp)

        PW_RENDERFULLCONTENT = 0x00000002
        result = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)

        gdi32.SelectObject(mem_dc, old_bmp)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)

        if result == 0:
            return None

        img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
        return img, (rect.left, rect.top, rect.right, rect.bottom)

    @classmethod
    def capture_play_area(cls, preset_name: str = "PC版 / Steam / Store", custom_title: str = ""):
        try:
            main_hwnd, play_bbox = cls.find_target_window(preset_name, custom_title)
            if not main_hwnd or not play_bbox:
                return None

            p_left, p_top, p_right, p_bottom = play_bbox
            res = cls._capture_hwnd_printwindow(main_hwnd)
            if res is not None:
                full_img, (w_left, w_top, w_right, w_bottom) = res
                crop_left = max(0, p_left - w_left)
                crop_top = max(0, p_top - w_top)
                crop_right = min(full_img.width, p_right - w_left)
                crop_bottom = min(full_img.height, p_bottom - w_top)
                if crop_right > crop_left and crop_bottom > crop_top:
                    cropped = full_img.crop((crop_left, crop_top, crop_right, crop_bottom))
                    if np.array(cropped).mean() > 1.0:
                        return cropped

            return ImageGrab.grab(bbox=(p_left, p_top, p_right, p_bottom), all_screens=True)
        except Exception as e:
            messagebox.showerror("キャプチャエラー", f"キャプチャ中にエラーが発生しました:\n{e}")
            return None


def _find_best_vertical_seam(img_upper: np.ndarray, img_lower: np.ndarray):
    """上側画像の下端と下側画像の重なり位置を全高さ探索＋構造比較で高精度検出する"""
    h1, w1 = img_upper.shape[:2]
    h2, _ = img_lower.shape[:2]

    g1 = cv2.GaussianBlur(cv2.cvtColor(img_upper, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    g2 = cv2.GaussianBlur(cv2.cvtColor(img_lower, cv2.COLOR_BGR2GRAY), (3, 3), 0)

    margin_x = int(w1 * 0.10)
    search_area = g2[:, margin_x : w1 - margin_x]

    best_score = -1.0
    best_y1 = 0
    best_y2 = 0

    cand_heights = sorted({32, 50, 76, max(40, int(h1 * 0.14)), max(50, int(h1 * 0.22))})
    for tmpl_h in cand_heights:
        if tmpl_h >= h1 - 12 or search_area.shape[0] <= tmpl_h:
            continue
        for bottom_trim in (0, 6, 14):
            tmpl_y2 = h1 - bottom_trim
            tmpl_y1 = tmpl_y2 - tmpl_h
            if tmpl_y1 < 0:
                continue
            template = g1[tmpl_y1:tmpl_y2, margin_x : w1 - margin_x]
            res = cv2.matchTemplate(search_area, template, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(res)
            matched_y2 = max_loc[1]
            if matched_y2 <= tmpl_y1 and max_val > best_score:
                best_score = max_val
                best_y1 = tmpl_y1
                best_y2 = matched_y2

    return best_score, best_y1, best_y2


def stitch_vertical_images(pil_top: Image.Image, pil_bottom: Image.Image) -> Image.Image:
    """上下にスクロールして撮影した2枚の画像を正確に縦結合する（順方向・逆方向自動判定付き）"""
    try:
        img1 = cv2.cvtColor(np.array(pil_top), cv2.COLOR_RGB2BGR)
        img2 = cv2.cvtColor(np.array(pil_bottom), cv2.COLOR_RGB2BGR)

        h1, w1 = img1.shape[:2]
        h2, w2 = img2.shape[:2]

        if w1 != w2:
            new_h2 = int(h2 * (w1 / w2))
            img2 = cv2.resize(img2, (w1, new_h2))

        score_fwd, y1_fwd, y2_fwd = _find_best_vertical_seam(img1, img2)
        score_rev, y1_rev, y2_rev = _find_best_vertical_seam(img2, img1)
        write_debug_log(f"縦結合スコア: fwd={score_fwd:.3f}({y1_fwd}->{y2_fwd}), rev={score_rev:.3f}({y1_rev}->{y2_rev})")

        if score_rev > score_fwd + 0.05 and score_rev >= 0.35:
            cut_upper = img2[:y1_rev, :]
            cut_lower = img1[y2_rev:, :]
            combined = np.vstack((cut_upper, cut_lower))
        elif score_fwd >= 0.35:
            cut_upper = img1[:y1_fwd, :]
            cut_lower = img2[y2_fwd:, :]
            combined = np.vstack((cut_upper, cut_lower))
        else:
            combined = np.vstack((img1, img2))

        return Image.fromarray(cv2.cvtColor(combined, cv2.COLOR_BGR2RGB))
    except Exception as e:
        messagebox.showerror("結合エラー", f"画像結合中にエラーが発生しました:\n{e}")
        return pil_top

#part05A
ITEM_BAR_HEIGHT = 101     # アプリ下部固定バーの表示枠の高さ(px)
PAUSE_HEADER_HEIGHT = 70  # 基準値(1080p時)の上端カット領域の高さ(px)


class ScreenCompareHelperApp:
    def __init__(self, root: tk.Tk):
        global DEBUG_LOG_ENABLED
        self.root = root
        self.root.title(APP_TITLE)

        # 設定JSONの読み込み
        self.config_data = load_app_config()
        self.debug_log_enabled = bool(self.config_data.get("debug_log_enabled", False))
        DEBUG_LOG_ENABLED = self.debug_log_enabled
        write_debug_log("=== アプリ起動 (Ver 2.1) ===", reset=True)

        self.app_icon_choice = str(self.config_data.get("app_icon_choice", "icon_A"))
        self._apply_window_icon(self.app_icon_choice)

        self.is_maximized_state = bool(self.config_data.get("is_maximized", False))

        try:
            self.root.geometry(self.config_data.get("geometry", "1220x880+100+100"))
        except Exception:
            self.root.geometry("1220x880")

        self.current_mode = tk.StringVar(value="normal")
        self.menu_align = self.config_data.get("menu_align", "right")
        self.top_image = None
        self.bottom_image = None
        self.base_image = None
        self.item_bar_image = None
        self._last_raw_top_img = None
        self._last_raw_bottom_img = None

        # カット位置調整（1080p基準のpx値）とプレイ中調整バー表示フラグ
        self.pause_cut_px = int(self.config_data.get("pause_cut_px", 70))
        self.item_cut_px = int(self.config_data.get("item_cut_px", 101))
        self.show_ingame_cut_adjust = bool(self.config_data.get("show_ingame_cut_adjust", False))

        # ビューア表示状態（60fpsスムーズズーム・パン・高速キャッシュ）
        self.zoom_scale = 1.0
        self.target_zoom_scale = 1.0
        self.zoom_anchor_screen = (0.0, 0.0)
        self.zoom_anchor_img = (0.0, 0.0)
        self.zoom_anim_running = False

        self.offset_x = 0.0
        self.offset_y = 0.0
        self.tk_img = None
        self.cached_source_id = None
        self.cached_scale = None
        self.tk_item_bar_img = None

        self.pressed_keys = set()
        self.pan_loop_running = False

        self.right_drag_start = None
        self.right_drag_moved = False

        # マーカー管理（初期サイズをJSONから復元）
        self.markers = []
        self.selected_marker_idx = None
        self.dragging_marker = False
        self.marker_color = tk.StringVar(value="#FF0000")
        self.default_marker_radius = int(self.config_data.get("default_marker_radius", 35))

        # 鎖リンク連動（アイテム欄更新 ＋ 丸印全消去）＆ キャプチャ対象ウィンドウ設定
        self.link_item_clear = bool(self.config_data.get("link_item_clear", False))
        self.capture_preset = self.config_data.get("capture_preset", "PC版 / Steam / Store")
        self.custom_window_title = self.config_data.get("custom_window_title", "")

        # ボタンサイズ・文字サイズ環境設定
        self.mode_btn_font_size = int(self.config_data.get("mode_btn_font_size", 10))
        self.mode_btn_pad_x = int(self.config_data.get("mode_btn_pad_x", 12))
        self.sub_btn_font_size = int(self.config_data.get("sub_btn_font_size", 9))
        self.sub_btn_pad_x = int(self.config_data.get("sub_btn_pad_x", 8))

        # 設定画面（画面内埋め込み）管理
        self.settings_open = False
        self._settings_snapshot = None

        self.upside_is_game_oriented = False

        # 過去・鏡像モード用状態（初期値・保存値をモード別に個別管理）
        self.compare_raw_image = None
        self.split_offset_x_past = int(
            self.config_data.get("split_offset_x_past", DEFAULT_SPLIT_OFFSET_PAST)
        )
        self.split_offset_x_mirror = int(
            self.config_data.get("split_offset_x_mirror", DEFAULT_SPLIT_OFFSET_MIRROR)
        )
        self.flicker_interval_ms = int(self.config_data.get("flicker_interval_ms", 500))
        self.flicker_running = False
        self.flicker_show_right = False
        self.flicker_after_id = None

        self._build_ui()
        self._bind_events()
        self.switch_mode("normal", clear_images=True)

        if self.is_maximized_state:
            self.root.update_idletasks()
            self.root.after(100, self._restore_maximized_window)

        self.root.protocol("WM_DELETE_WINDOW", self.on_app_close)

#part05B
    def _get_current_split_offset(self) -> int:
        if self.current_mode.get() == "mirror":
            return self.split_offset_x_mirror
        return self.split_offset_x_past

    def _set_current_split_offset(self, val: int):
        if self.current_mode.get() == "mirror":
            self.split_offset_x_mirror = val
        else:
            self.split_offset_x_past = val

    def _get_default_split_offset(self) -> int:
        if self.current_mode.get() == "mirror":
            return DEFAULT_SPLIT_OFFSET_MIRROR
        return DEFAULT_SPLIT_OFFSET_PAST

    def _apply_window_icon(self, icon_key: str):
        """選択されたアイコン(icon_A / icon_B / icon_C)をiconフォルダ等から読み込み適用する"""
        if icon_key not in ("icon_A", "icon_B", "icon_C"):
            icon_key = "icon_A"
        ico_name = f"{icon_key}.ico"
        rel_candidates = (os.path.join("icon", ico_name), ico_name)
        for rel in rel_candidates:
            for p in (os.path.join(get_base_dir(), rel), get_resource_path(rel)):
                if os.path.exists(p):
                    try:
                        self.root.iconbitmap(default=p)
                        return
                    except Exception:
                        pass

    def _restore_maximized_window(self):
        try:
            self.root.state("zoomed")
        except Exception:
            pass

    def _sync_config_fields(self):
        self.config_data["menu_align"] = self.menu_align
        self.config_data["link_item_clear"] = self.link_item_clear
        self.config_data["capture_preset"] = self.capture_preset
        self.config_data["custom_window_title"] = self.custom_window_title
        self.config_data["default_marker_radius"] = self.default_marker_radius
        self.config_data["flicker_interval_ms"] = self.flicker_interval_ms
        self.config_data["split_offset_x_past"] = self.split_offset_x_past
        self.config_data["split_offset_x_mirror"] = self.split_offset_x_mirror
        self.config_data["mode_btn_font_size"] = self.mode_btn_font_size
        self.config_data["mode_btn_pad_x"] = self.mode_btn_pad_x
        self.config_data["sub_btn_font_size"] = self.sub_btn_font_size
        self.config_data["sub_btn_pad_x"] = self.sub_btn_pad_x
        self.config_data["debug_log_enabled"] = self.debug_log_enabled
        self.config_data["app_icon_choice"] = self.app_icon_choice
        self.config_data["pause_cut_px"] = self.pause_cut_px
        self.config_data["item_cut_px"] = self.item_cut_px
        self.config_data["show_ingame_cut_adjust"] = self.show_ingame_cut_adjust

    def save_current_settings(self):
        try:
            is_max = (self.root.state() == "zoomed")
            self.config_data["is_maximized"] = is_max
            if not is_max:
                self.config_data["geometry"] = self.root.geometry()
            self._sync_config_fields()
            save_app_config(self.config_data)
        except Exception:
            pass

    def on_app_close(self):
        self.stop_flicker()
        try:
            is_max = (self.root.state() == "zoomed")
            self.config_data["is_maximized"] = is_max
            if is_max:
                self.root.state("normal")
                self.root.update_idletasks()
            self.config_data["geometry"] = self.root.geometry()
            self._sync_config_fields()
            save_app_config(self.config_data)
        except Exception:
            pass
        self.root.destroy()

    def _build_ui(self):
        self.top_bar = tk.Frame(self.root, bg="#2c3e50", pady=6, padx=10)
        self.top_bar.pack(side=tk.TOP, fill=tk.X)

        self.sub_menu_frame = tk.Frame(
            self.root, bg="#ecf0f1", pady=6, padx=10, relief=tk.GROOVE, bd=1
        )
        self.sub_menu_frame.pack(side=tk.TOP, fill=tk.X)

        self.workspace_container = tk.Frame(self.root, bg="#1e1e1e")
        self.workspace_container.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.canvas_frame = tk.Frame(self.workspace_container, bg="#1e1e1e")
        self.canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(self.canvas_frame, bg="#1e1e1e", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.item_bar_frame = tk.Frame(
            self.workspace_container, bg="#111111", height=ITEM_BAR_HEIGHT
        )
        self.item_bar_frame.pack(side=tk.BOTTOM, fill=tk.X)
        self.item_bar_frame.pack_propagate(False)

        self.item_bar_label = tk.Label(
            self.item_bar_frame,
            text="ここにキャプチャ画面の下部アイテム欄が固定表示されます",
            bg="#111111",
            fg="#888888",
            font=("Meiryo", 9),
        )
        self.item_bar_label.pack(fill=tk.BOTH, expand=True)

        self.settings_container = tk.Frame(self.workspace_container, bg="#f4f6f7")

        self._rebuild_top_bar()

#part06
    def _rebuild_top_bar(self):
        if hasattr(self, "status_label") and self.status_label.winfo_exists():
            current_status = self.status_label.cget("text")
        else:
            current_status = "F1:表示リセット / F2:アイテム欄更新・位置補正リセット"

        for w in self.top_bar.winfo_children():
            w.destroy()

        # 「⚙ 設定」ボタンはメニューの左揃え・右揃えに関係なく常に一番右端に配置
        self.settings_btn = tk.Button(
            self.top_bar,
            text="⚙ 設定",
            font=("Meiryo", 9, "bold"),
            relief=tk.SUNKEN if self.settings_open else tk.RAISED,
            bg="#f39c12" if self.settings_open else "#34495e",
            fg="white",
            bd=2,
            padx=10,
            pady=3,
            command=self.toggle_settings_view,
        )
        self.settings_btn.pack(side=tk.RIGHT, padx=(6, 0))

        align_side = tk.RIGHT if self.menu_align == "right" else tk.LEFT
        opposite_side = tk.LEFT if self.menu_align == "right" else tk.RIGHT

        toggle_text = (
            "メニュー：右揃え ▶"
            if self.menu_align == "left"
            else "◀ メニュー：左揃え"
        )
        tk.Button(
            self.top_bar,
            text=toggle_text,
            bg="#34495e",
            fg="#f1c40f",
            font=("Meiryo", 9, "bold"),
            padx=8,
            pady=3,
            command=self.toggle_menu_alignment,
        ).pack(side=align_side, padx=5)

        self.mode_buttons = {}
        modes = [
            ("normal", "通常モード"),
            ("past", "過去モード"),
            ("mirror", "鏡像モード"),
            ("upside", "上下反転モード"),
        ]
        ordered_modes = list(reversed(modes)) if self.menu_align == "right" else modes

        m_font = ("Meiryo", self.mode_btn_font_size, "bold")
        m_pad = self.mode_btn_pad_x

        for mode_key, label in ordered_modes:
            is_active = (self.current_mode.get() == mode_key) and (not self.settings_open)
            btn = tk.Button(
                self.top_bar,
                text=label,
                font=m_font,
                relief=tk.SUNKEN if is_active else tk.RAISED,
                bg="#3498db" if is_active else "#ecf0f1",
                fg="white" if is_active else "#2c3e50",
                bd=2,
                padx=m_pad,
                pady=4,
                command=lambda m=mode_key: self._on_mode_btn_clicked(m),
            )
            btn.pack(side=align_side, padx=3)
            self.mode_buttons[mode_key] = btn

        self.status_label = tk.Label(
            self.top_bar,
            text=current_status,
            bg="#2c3e50",
            fg="#ecf0f1",
            font=("Meiryo", 9),
        )
        self.status_label.pack(side=opposite_side, padx=8)

    def _on_mode_btn_clicked(self, mode_key: str):
        if self.settings_open:
            self.cancel_settings_and_close()
        self.switch_mode(mode_key, clear_images=True)

    def toggle_menu_alignment(self):
        self.menu_align = "right" if self.menu_align == "left" else "left"
        self.save_current_settings()
        self._rebuild_top_bar()
        self.switch_mode(self.current_mode.get(), clear_images=False)

    def clear_workspace_images(self):
        """モード切替時に前の表示画像・マーカー・比較状態をクリアする"""
        self.top_image = None
        self.bottom_image = None
        self.base_image = None
        self.compare_raw_image = None
        self.item_bar_image = None
        self._last_raw_top_img = None
        self._last_raw_bottom_img = None
        self.tk_img = None
        self.cached_source_id = None
        self.cached_scale = None
        self.tk_item_bar_img = None
        self.markers.clear()
        self.selected_marker_idx = None
        self.upside_is_game_oriented = False
        self.zoom_scale = 1.0
        self.target_zoom_scale = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0
        if hasattr(self, "item_bar_label") and self.item_bar_label.winfo_exists():
            self.item_bar_label.config(
                image="",
                text="ここにキャプチャ画面の下部アイテム欄が固定表示されます",
            )

    def switch_mode(self, mode_key: str, clear_images: bool = True):
        self.stop_flicker()
        if clear_images:
            self.clear_workspace_images()
        self.current_mode.set(mode_key)

        for key, btn in self.mode_buttons.items():
            if key == mode_key and not self.settings_open:
                btn.config(relief=tk.SUNKEN, bg="#3498db", fg="white")
            else:
                btn.config(relief=tk.RAISED, bg="#ecf0f1", fg="#2c3e50")

        for widget in self.sub_menu_frame.winfo_children():
            widget.destroy()

        if mode_key in ("normal", "upside"):
            if not self.settings_open:
                self.item_bar_frame.pack(side=tk.BOTTOM, fill=tk.X)
            self._build_search_submenu(is_upside=(mode_key == "upside"))
        elif mode_key in ("past", "mirror"):
            self.item_bar_frame.pack_forget()
            self._build_compare_submenu(mode_key)

        self.redraw_canvas()

#part07
    def _build_search_submenu(self, is_upside: bool = False):
        """通常モード・上下反転モード共通の3段構成サブメニュー"""
        align_side = tk.RIGHT if self.menu_align == "right" else tk.LEFT
        s_font_bold = ("Meiryo", self.sub_btn_font_size, "bold")
        s_font_norm = ("Meiryo", self.sub_btn_font_size)
        s_pad = self.sub_btn_pad_x

        container = tk.Frame(self.sub_menu_frame, bg="#ecf0f1")
        container.pack(side=tk.TOP, fill=tk.X)

        # --- 1段目：キャプチャ・表示リセット・反転表示（＋チェックON時は反対側にカット微調整） ---
        row1 = tk.Frame(container, bg="#ecf0f1")
        row1.pack(side=tk.TOP, fill=tk.X, pady=(0, 3))

        row1_items = [
            ("① 上画面キャプチャ", "#27ae60", "white", s_font_bold, self.capture_top, "top"),
            ("② 下画面キャプチャ＆結合", "#2980b9", "white", s_font_bold, self.capture_bottom_and_stitch, "bottom"),
            ("表示リセット[F1]", "#ecf0f1", "black", s_font_norm, self.reset_view, "reset"),
        ]
        if is_upside:
            flip_txt = "通常表示" if self.upside_is_game_oriented else "反転表示"
            flip_bg = "#2c3e50" if self.upside_is_game_oriented else "#8e44ad"
            row1_items.append(
                (flip_txt, flip_bg, "white", s_font_bold, self.toggle_flip_scene_and_markers, "flip")
            )

        if self.menu_align == "right":
            row1_items = list(reversed(row1_items))

        for txt, bg_c, fg_c, fnt, cmd, tag in row1_items:
            btn = tk.Button(
                row1, text=txt, bg=bg_c, fg=fg_c, font=fnt,
                padx=s_pad, pady=3, command=cmd
            )
            btn.pack(side=align_side, padx=3)
            if tag == "flip":
                self.flip_toggle_btn = btn

        if self.show_ingame_cut_adjust:
            opp_side = tk.LEFT if self.menu_align == "right" else tk.RIGHT
            adj_box = tk.Frame(row1, bg="#dfe6e9", bd=1, relief=tk.GROOVE, padx=6, pady=1)
            adj_box.pack(side=opp_side, padx=4)

            tk.Label(adj_box, text="上端カット:", bg="#dfe6e9", font=("Meiryo", 8, "bold")).pack(side=tk.LEFT)
            tk.Button(
                adj_box, text="－", font=("Meiryo", 8, "bold"), width=2,
                command=lambda: self._adjust_cut_px("pause", -1)
            ).pack(side=tk.LEFT, padx=1)
            self.lbl_ingame_pause_cut = tk.Label(
                adj_box, text=str(self.pause_cut_px), bg="white", relief=tk.SUNKEN,
                width=4, font=("Meiryo", 8, "bold")
            )
            self.lbl_ingame_pause_cut.pack(side=tk.LEFT, padx=1)
            tk.Button(
                adj_box, text="＋", font=("Meiryo", 8, "bold"), width=2,
                command=lambda: self._adjust_cut_px("pause", 1)
            ).pack(side=tk.LEFT, padx=1)
            tk.Button(
                adj_box, text="ﾘｾｯﾄ", font=("Meiryo", 7), padx=3,
                command=lambda: self._reset_cut_px("pause")
            ).pack(side=tk.LEFT, padx=(1, 8))

            tk.Label(adj_box, text="下部欄:", bg="#dfe6e9", font=("Meiryo", 8, "bold")).pack(side=tk.LEFT)
            tk.Button(
                adj_box, text="－", font=("Meiryo", 8, "bold"), width=2,
                command=lambda: self._adjust_cut_px("item", -1)
            ).pack(side=tk.LEFT, padx=1)
            self.lbl_ingame_item_cut = tk.Label(
                adj_box, text=str(self.item_cut_px), bg="white", relief=tk.SUNKEN,
                width=4, font=("Meiryo", 8, "bold")
            )
            self.lbl_ingame_item_cut.pack(side=tk.LEFT, padx=1)
            tk.Button(
                adj_box, text="＋", font=("Meiryo", 8, "bold"), width=2,
                command=lambda: self._adjust_cut_px("item", 1)
            ).pack(side=tk.LEFT, padx=1)
            tk.Button(
                adj_box, text="ﾘｾｯﾄ", font=("Meiryo", 7), padx=3,
                command=lambda: self._reset_cut_px("item")
            ).pack(side=tk.LEFT, padx=1)

        # --- 2段目：マーカー色・1つ戻す ---
        row2 = tk.Frame(container, bg="#ecf0f1")
        row2.pack(side=tk.TOP, fill=tk.X, pady=3)

        grp_colors = tk.Frame(row2, bg="#ecf0f1")
        grp_undo = tk.Frame(row2, bg="#ecf0f1")

        tk.Label(
            grp_colors, text="マーカー色：", bg="#ecf0f1", font=s_font_bold
        ).pack(side=tk.LEFT, padx=(0, 4))

        colors = [
            ("赤", "#FF0000", "white"),
            ("青", "#0066FF", "white"),
            ("黄", "#FFD700", "black"),
            ("緑", "#00CC44", "white"),
            ("白", "#FFFFFF", "black"),
            ("黒", "#111111", "white"),
        ]
        self.color_buttons = {}
        for name, hex_code, fg_col in colors:
            btn = tk.Button(
                grp_colors, text=name, bg=hex_code, fg=fg_col,
                activebackground=hex_code, font=s_font_bold,
                width=3, relief=tk.RAISED, bd=2,
                command=lambda c=hex_code: self.select_marker_color(c),
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.color_buttons[hex_code] = btn
        self._highlight_active_color_button()

        tk.Button(
            grp_undo, text="1つ戻す", font=s_font_norm, padx=s_pad, pady=2,
            command=self.undo_last_marker
        ).pack(side=tk.LEFT, padx=(8, 3))

        row2_groups = [grp_colors, grp_undo]
        if self.menu_align == "right":
            row2_groups = list(reversed(row2_groups))
        for g in row2_groups:
            g.pack(side=align_side, padx=3)

        # --- 3段目：[丸印全消去] 鎖 [★ アイテム欄更新[F2]] ---
        row3_outer = tk.Frame(container, bg="#ecf0f1")
        row3_outer.pack(side=tk.TOP, fill=tk.X, pady=(3, 0))

        row3 = tk.Frame(row3_outer, bg="#ecf0f1")
        row3.pack(side=align_side, padx=2)

        is_right = (self.menu_align == "right")
        c_clear = 2 if is_right else 0
        c_chain = 1
        c_item = 0 if is_right else 2

        row3.grid_columnconfigure(c_clear, minsize=96)
        row3.grid_columnconfigure(c_chain, minsize=22)
        row3.grid_columnconfigure(c_item, minsize=144)

        self.clear_all_btn = tk.Button(
            row3, text="丸印全消去", bg="#e74c3c", fg="white",
            font=s_font_bold, padx=s_pad, pady=2, command=self.clear_all_markers
        )
        self.clear_all_btn.grid(row=0, column=c_clear, pady=(0, 1))
        self.clear_all_btn.bind("<Button-3>", self.toggle_item_clear_link)

        self.link_icon_label = tk.Label(
            row3, text="", bg="#ecf0f1", fg="#c0392b", font=("Meiryo", 8, "bold"), width=11
        )
        self.link_icon_label.grid(row=1, column=c_clear)
        self.link_icon_label.bind("<Button-1>", self.toggle_item_clear_link)
        self.link_icon_label.bind("<Button-3>", self.toggle_item_clear_link)

        self.chain_btn = tk.Label(
            row3, text="🔗", bg="#ecf0f1", font=("Meiryo", 11, "bold"), width=2, cursor="hand2"
        )
        self.chain_btn.grid(row=0, column=c_chain)
        self.chain_btn.bind("<Button-1>", self.toggle_item_clear_link)
        self.chain_btn.bind("<Button-3>", self.toggle_item_clear_link)

        self.item_update_btn = tk.Button(
            row3, text="★ アイテム欄更新[F2]", bg="#e67e22", fg="white",
            font=s_font_bold, padx=s_pad, pady=2, command=self.update_item_bar_only
        )
        self.item_update_btn.grid(row=0, column=c_item, pady=(0, 1))

        tk.Label(
            row3, text="（鎖クリックで連動）", bg="#ecf0f1", fg="#555555", font=("Meiryo", 8), width=16
        ).grid(row=1, column=c_item)

        self._refresh_link_visual()

#part08A
    def _grab_emulator(self):
        img = WindowCapture.capture_play_area(self.capture_preset, self.custom_window_title)
        if img is None:
            messagebox.showwarning(
                "キャプチャ失敗",
                f"「{self.capture_preset}」の対象ウィンドウが見つかりませんでした。\n対象アプリを起動した状態で再度お試しください。",
            )
            return None
        return img

    def _split_scene_and_item_bar(self, img: Image.Image, cut_top_pause: bool = False):
        w, h = img.size
        bar_ratio = self.item_cut_px / 1080.0
        pause_ratio = self.pause_cut_px / 1080.0
        bar_h = max(20, int(round(h * bar_ratio)))
        top_cut = min(int(round(h * pause_ratio)), h // 4) if cut_top_pause else 0
        if h > bar_h + top_cut + 20:
            scene_img = img.crop((0, top_cut, w, h - bar_h))
            bar_img = img.crop((0, h - bar_h, w, h))
        else:
            scene_img = img
            bar_img = img
        return scene_img, bar_img

    def _adjust_cut_px(self, kind: str, delta: int):
        if kind == "pause":
            self.pause_cut_px = max(0, min(300, self.pause_cut_px + delta))
        else:
            self.item_cut_px = max(20, min(300, self.item_cut_px + delta))
        self._sync_cut_ui_and_reapply()

    def _reset_cut_px(self, kind: str):
        if kind == "pause":
            self.pause_cut_px = 70
        else:
            self.item_cut_px = 101
        self._sync_cut_ui_and_reapply()

    def _sync_cut_ui_and_reapply(self):
        if hasattr(self, "lbl_ingame_pause_cut") and self.lbl_ingame_pause_cut.winfo_exists():
            self.lbl_ingame_pause_cut.config(text=str(self.pause_cut_px))
        if hasattr(self, "lbl_ingame_item_cut") and self.lbl_ingame_item_cut.winfo_exists():
            self.lbl_ingame_item_cut.config(text=str(self.item_cut_px))
        if hasattr(self, "var_pause_cut_px"):
            self.var_pause_cut_px.set(self.pause_cut_px)
        if hasattr(self, "var_item_cut_px"):
            self.var_item_cut_px.set(self.item_cut_px)
        self.save_current_settings()

        is_upside = (self.current_mode.get() == "upside")
        updated = False
        if self._last_raw_top_img is not None:
            sc, bar = self._split_scene_and_item_bar(self._last_raw_top_img, cut_top_pause=False)
            if is_upside:
                sc = ImageOps.flip(sc)
            self.top_image = sc
            if self._last_raw_bottom_img is None:
                self._update_item_bar_display(bar)
            updated = True
        if self._last_raw_bottom_img is not None:
            sc, bar = self._split_scene_and_item_bar(self._last_raw_bottom_img, cut_top_pause=is_upside)
            if is_upside:
                sc = ImageOps.flip(sc)
            self.bottom_image = sc
            self._update_item_bar_display(bar)
            updated = True
        if updated:
            self.upside_is_game_oriented = False
            self._sync_flip_button_ui()
            self._compose_vertical_image()

#part08B
    def _update_item_bar_display(self, bar_img: Image.Image):
        self.item_bar_image = bar_img
        cw = max(200, self.item_bar_frame.winfo_width())
        scale = min(1.0, cw / float(max(1, bar_img.width)))
        nw = max(1, int(round(bar_img.width * scale)))
        nh = max(1, int(round(bar_img.height * scale)))
        resized = bar_img.resize((nw, nh), Image.Resampling.LANCZOS)
        self.tk_item_bar_img = ImageTk.PhotoImage(resized)
        if hasattr(self, "item_bar_label") and self.item_bar_label.winfo_exists():
            self.item_bar_label.config(image=self.tk_item_bar_img, text="")

    def _compose_vertical_image(self):
        is_upside = (self.current_mode.get() == "upside")
        if self.top_image is not None and self.bottom_image is not None:
            if is_upside:
                self.base_image = stitch_vertical_images(self.bottom_image, self.top_image)
            else:
                self.base_image = stitch_vertical_images(self.top_image, self.bottom_image)
        elif self.top_image is not None:
            self.base_image = self.top_image.copy()
        elif self.bottom_image is not None:
            self.base_image = self.bottom_image.copy()
        else:
            return
        self.cached_source_id = None
        self.reset_view()

    def _sync_flip_button_ui(self):
        if hasattr(self, "flip_toggle_btn") and self.flip_toggle_btn.winfo_exists():
            self.flip_toggle_btn.config(
                text="通常表示" if self.upside_is_game_oriented else "反転表示",
                bg="#2c3e50" if self.upside_is_game_oriented else "#8e44ad",
            )

    def select_marker_color(self, hex_color: str):
        self.marker_color.set(hex_color)
        self.selected_marker_idx = None
        self._highlight_active_color_button()
        self.redraw_canvas()

    def _highlight_active_color_button(self):
        cur = self.marker_color.get()
        btns = getattr(self, "color_buttons", {})
        color_names = {
            "#FF0000": "赤",
            "#0066FF": "青",
            "#FFD700": "黄",
            "#00CC44": "緑",
            "#FFFFFF": "白",
            "#111111": "黒",
        }
        if isinstance(btns, dict):
            for hex_c, btn in btns.items():
                if btn.winfo_exists():
                    base_name = color_names.get(hex_c, "")
                    if hex_c == cur:
                        btn.config(text=base_name, width=3, relief=tk.SUNKEN, bd=4)
                    else:
                        btn.config(text=base_name, width=3, relief=tk.RAISED, bd=2)

    def adjust_marker_size(self, delta: float):
        if self.selected_marker_idx is not None and 0 <= self.selected_marker_idx < len(self.markers):
            cur_r = self.markers[self.selected_marker_idx]["r"]
            self.markers[self.selected_marker_idx]["r"] = max(10.0, min(200.0, cur_r + delta))
        else:
            self.default_marker_radius = max(10, min(200, int(self.default_marker_radius + delta)))
        self.redraw_canvas()

    def undo_last_marker(self):
        if self.markers:
            self.markers.pop()
            self.selected_marker_idx = len(self.markers) - 1 if self.markers else None
            self.redraw_canvas()
            self.status_label.config(text="直前の丸印を1つ取り消しました")

    def clear_all_markers(self):
        self.markers.clear()
        self.selected_marker_idx = None
        self.redraw_canvas()
        self.status_label.config(text="配置した丸印をすべて消去しました")

    def toggle_item_clear_link(self, event=None):
        self.link_item_clear = not self.link_item_clear
        self._refresh_link_visual()
        self.save_current_settings()

    def _refresh_link_visual(self):
        if hasattr(self, "chain_btn") and self.chain_btn.winfo_exists():
            self.chain_btn.config(
                text="🔗" if self.link_item_clear else "⛓",
                fg="#27ae60" if self.link_item_clear else "#95a5a6",
            )
        if hasattr(self, "link_icon_label") and self.link_icon_label.winfo_exists():
            self.link_icon_label.config(
                text="連動中" if self.link_item_clear else "独立",
                fg="#27ae60" if self.link_item_clear else "#7f8c8d",
            )

#part09
    def capture_top(self):
        img = self._grab_emulator()
        if not img:
            return
        self.bottom_image = None
        self._last_raw_bottom_img = None
        self.markers.clear()
        self.selected_marker_idx = None

        self._last_raw_top_img = img
        is_upside = (self.current_mode.get() == "upside")
        scene_img, bar_img = self._split_scene_and_item_bar(img, cut_top_pause=False)
        if is_upside:
            scene_img = ImageOps.flip(scene_img)
            self.upside_is_game_oriented = False
            self._sync_flip_button_ui()
        self.top_image = scene_img
        self._update_item_bar_display(bar_img)
        self._compose_vertical_image()
        self.status_label.config(text="上画面を新規キャプチャし、下部アイテム欄を固定表示しました")

    def capture_bottom_and_stitch(self):
        img = self._grab_emulator()
        if not img:
            return
        self._last_raw_bottom_img = img
        is_upside = (self.current_mode.get() == "upside")
        scene_img, bar_img = self._split_scene_and_item_bar(img, cut_top_pause=is_upside)
        if is_upside:
            scene_img = ImageOps.flip(scene_img)
            self.upside_is_game_oriented = False
            self._sync_flip_button_ui()
        self.bottom_image = scene_img
        self._update_item_bar_display(bar_img)
        self._compose_vertical_image()
        msg = (
            "下画面をキャプチャし、通常の一枚絵に結合しました（「反転表示」ボタンで逆さま表示に切替可）"
            if is_upside
            else "下画面をキャプチャし、下部アイテム欄を更新しました"
        )
        self.status_label.config(text=msg)

    def toggle_flip_scene_and_markers(self):
        if self.current_mode.get() != "upside" or self.base_image is None:
            return
        self.base_image = ImageOps.flip(self.base_image)
        _, ih = self.base_image.size
        for m in self.markers:
            m["y"] = ih - m["y"]
        self.upside_is_game_oriented = not self.upside_is_game_oriented
        self._sync_flip_button_ui()
        self.cached_source_id = None
        self.redraw_canvas()
        if self.upside_is_game_oriented:
            self.status_label.config(text="🔄 画面と丸印を上下反転しました（元の逆さま向き）")
        else:
            self.status_label.config(text="🔄 画面と丸印を通常表示に戻しました")

    def update_item_bar_only(self):
        img = self._grab_emulator()
        if not img:
            return
        _, bar_img = self._split_scene_and_item_bar(img, cut_top_pause=False)
        self._update_item_bar_display(bar_img)

        status_parts = ["★ アイテム欄を更新"]
        if self.link_item_clear:
            self.markers.clear()
            self.selected_marker_idx = None
            status_parts.append("丸印全消去")

        if self.base_image is not None and not self.settings_open:
            self.reset_view()
            status_parts.append("表示リセット")
        else:
            self.redraw_canvas()

        self.status_label.config(text="🔗 " + " ＋ ".join(status_parts) + "しました！")

#part10
    def _build_compare_submenu(self, mode_key: str):
        """過去モード・鏡像モードの2段構成サブメニュー"""
        align_side = tk.RIGHT if self.menu_align == "right" else tk.LEFT
        s_font_bold = ("Meiryo", self.sub_btn_font_size, "bold")
        s_font_norm = ("Meiryo", self.sub_btn_font_size)
        s_pad = self.sub_btn_pad_x

        container = tk.Frame(self.sub_menu_frame, bg="#ecf0f1")
        container.pack(side=tk.TOP, fill=tk.X)

        row1 = tk.Frame(container, bg="#ecf0f1")
        row1.pack(side=tk.TOP, fill=tk.X, pady=(0, 3))

        btn_text = (
            "一発キャプチャ＆交互表示開始"
            if mode_key == "past"
            else "一発キャプチャ＆反転交互表示開始"
        )
        # 見た目上で常に「位置補正リセット[F2]」が「表示リセット[F1]」の左横になるよう配置
        row1_items = [
            (btn_text, "#27ae60", "white", s_font_bold, self.capture_and_start_compare),
            ("位置補正リセット[F2]", "#ecf0f1", "black", s_font_norm, self.reset_split_center),
            ("表示リセット[F1]", "#ecf0f1", "black", s_font_norm, self.reset_view),
        ]
        if self.menu_align == "right":
            row1_items = list(reversed(row1_items))

        for txt, bg_c, fg_c, fnt, cmd in row1_items:
            tk.Button(
                row1, text=txt, bg=bg_c, fg=fg_c, font=fnt,
                padx=s_pad, pady=3, command=cmd
            ).pack(side=align_side, padx=3)

        row2 = tk.Frame(container, bg="#ecf0f1")
        row2.pack(side=tk.TOP, fill=tk.X, pady=(3, 0))

        grp_ctl = tk.Frame(row2, bg="#ecf0f1")
        grp_spd = tk.Frame(row2, bg="#ecf0f1")
        grp_pos = tk.Frame(row2, bg="#ecf0f1")

        ctl_txt = "⏸ 停止" if self.flicker_running else "▶ 再生"
        ctl_bg = "#e67e22" if self.flicker_running else "#2980b9"
        self.toggle_flicker_btn = tk.Button(
            grp_ctl, text=ctl_txt, bg=ctl_bg, fg="white",
            font=s_font_bold, padx=s_pad, pady=2, command=self.toggle_flicker
        )
        self.toggle_flicker_btn.pack(side=tk.LEFT, padx=2)

        tk.Label(
            grp_spd, text="切替間隔：", bg="#ecf0f1", font=s_font_bold
        ).pack(side=tk.LEFT)
        tk.Button(
            grp_spd, text="－", font=s_font_bold, width=3,
            command=lambda: self.adjust_flicker_speed(-100)
        ).pack(side=tk.LEFT, padx=2)
        self.speed_label = tk.Label(
            grp_spd, text=f"{self.flicker_interval_ms / 1000:.1f}秒",
            bg="white", relief=tk.SUNKEN, width=6, font=s_font_bold
        )
        self.speed_label.pack(side=tk.LEFT, padx=2)
        tk.Button(
            grp_spd, text="＋", font=s_font_bold, width=3,
            command=lambda: self.adjust_flicker_speed(100)
        ).pack(side=tk.LEFT, padx=2)

        cur_offset = self._get_current_split_offset()
        tk.Label(
            grp_pos, text="重ね位置補正：", bg="#ecf0f1", font=s_font_bold
        ).pack(side=tk.LEFT)
        tk.Button(
            grp_pos, text="－1", font=s_font_bold, width=4,
            command=lambda: self.adjust_split_center(-1)
        ).pack(side=tk.LEFT, padx=2)
        self.split_pos_label = tk.Label(
            grp_pos, text=f"{cur_offset:+d}px",
            bg="white", relief=tk.SUNKEN, width=6, font=s_font_bold
        )
        self.split_pos_label.pack(side=tk.LEFT, padx=2)
        tk.Button(
            grp_pos, text="＋1", font=s_font_bold, width=4,
            command=lambda: self.adjust_split_center(1)
        ).pack(side=tk.LEFT, padx=2)

        row2_groups = [grp_ctl, grp_spd, grp_pos]
        if self.menu_align == "right":
            row2_groups = list(reversed(row2_groups))
        for g in row2_groups:
            g.pack(side=align_side, padx=5)

    # --- 画面内埋め込み型 設定パネル（キャプチャ対象 / 環境設定 / キャプチャ設定） ---
    def toggle_settings_view(self):
        if self.settings_open:
            self.cancel_settings_and_close()
        else:
            self.open_settings_view()

    def open_settings_view(self):
        if self.settings_open:
            return
        self.stop_flicker()
        self.settings_open = True

        self._settings_snapshot = {
            "capture_preset": self.capture_preset,
            "custom_window_title": self.custom_window_title,
            "mode_btn_font_size": self.mode_btn_font_size,
            "mode_btn_pad_x": self.mode_btn_pad_x,
            "sub_btn_font_size": self.sub_btn_font_size,
            "sub_btn_pad_x": self.sub_btn_pad_x,
            "default_marker_radius": self.default_marker_radius,
            "debug_log_enabled": self.debug_log_enabled,
            "pause_cut_px": self.pause_cut_px,
            "item_cut_px": self.item_cut_px,
            "show_ingame_cut_adjust": self.show_ingame_cut_adjust,
        }

        self.canvas_frame.pack_forget()
        self.item_bar_frame.pack_forget()
        self._build_settings_panel()
        self.settings_container.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self._rebuild_top_bar()
        self.switch_mode(self.current_mode.get(), clear_images=False)
        self.status_label.config(text="⚙ 設定画面を表示中（上のボタンで大きさ・文字サイズをリアルタイム確認できます）")

#part11A
    def _build_settings_panel(self):
        for w in self.settings_container.winfo_children():
            w.destroy()

        header = tk.Frame(self.settings_container, bg="#34495e", pady=8, padx=15)
        header.pack(side=tk.TOP, fill=tk.X)
        tk.Label(
            header,
            text="⚙ アプリケーション設定（変更すると上のボタン表示がリアルタイムで変化します）",
            bg="#34495e", fg="white", font=("Meiryo", 10, "bold"),
        ).pack(side=tk.LEFT)

        style = ttk.Style()
        try:
            style.theme_use("vista")
        except Exception:
            pass
        style.configure("TNotebook.Tab", font=("Meiryo", 10, "bold"), padding=(14, 6))

        notebook = ttk.Notebook(self.settings_container)
        notebook.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=15, pady=12)

        tab_target = tk.Frame(notebook, bg="#ffffff", padx=20, pady=16)
        self.tab_env_frame = tk.Frame(notebook, bg="#ffffff", padx=20, pady=16)
        self.tab_cap_frame = tk.Frame(notebook, bg="#ffffff", padx=20, pady=16)
        notebook.add(tab_target, text="  キャプチャ対象設定  ")
        notebook.add(self.tab_env_frame, text="  環境設定（ボタン・マーカー）  ")
        notebook.add(self.tab_cap_frame, text="  キャプチャカット設定  ")

        # === タブ1：キャプチャ対象ウィンドウ設定 ===
        self.var_cap_preset = tk.StringVar(value=self.capture_preset)
        self.var_custom_title = tk.StringVar(value=self.custom_window_title)
        self._scanned_window_items = []

        row_e1 = tk.Frame(tab_target, bg="#ffffff")
        row_e1.pack(side=tk.TOP, fill=tk.X, pady=6)
        tk.Label(
            row_e1, text="対象プラットフォーム：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        preset_combo = ttk.Combobox(
            row_e1,
            textvariable=self.var_cap_preset,
            values=list(CAPTURE_PRESETS.keys()),
            state="readonly",
            width=26,
            font=("Meiryo", 10),
        )
        preset_combo.pack(side=tk.LEFT, padx=5)

        tk.Button(
            row_e1,
            text="🔍 稼働中ウィンドウ一覧を取得",
            bg="#16a085", fg="white", font=("Meiryo", 9, "bold"), padx=12, pady=3,
            command=self._scan_visible_windows_ui,
        ).pack(side=tk.LEFT, padx=10)

        row_list = tk.Frame(tab_target, bg="#ffffff")
        row_list.pack(side=tk.TOP, fill=tk.X, pady=6)
        tk.Label(
            row_list, text="表示中ウィンドウ一覧：\n（クリックで自動入力）",
            bg="#ffffff", font=("Meiryo", 9, "bold"), width=22, anchor="nw", justify=tk.LEFT
        ).pack(side=tk.LEFT, pady=2)

        list_box_wrap = tk.Frame(row_list, bg="#bdc3c7", bd=1, relief=tk.SOLID)
        list_box_wrap.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        self.window_listbox = tk.Listbox(
            list_box_wrap, height=6, width=86, font=("Meiryo", 9, "bold"),
            bg="#fdfefe", fg="#2c3e50", selectbackground="#2980b9", selectforeground="white",
            activestyle="none", bd=0
        )
        self.window_listbox.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4, pady=3)
        self.window_listbox.insert(tk.END, "※上の「🔍 稼働中ウィンドウ一覧を取得」を押すと起動中のウィンドウ一覧が表示されます")
        self.window_listbox.bind("<<ListboxSelect>>", self._on_window_list_selected)

        row_e2 = tk.Frame(tab_target, bg="#ffffff")
        row_e2.pack(side=tk.TOP, fill=tk.X, pady=6)
        tk.Label(
            row_e2, text="ウィンドウタイトル指定：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        tk.Entry(
            row_e2, textvariable=self.var_custom_title, width=48, font=("Meiryo", 10), relief=tk.SOLID, bd=1
        ).pack(side=tk.LEFT, padx=5)

        self.target_scan_status_label = tk.Label(
            tab_target,
            text="※タイトルの一部を入力するとそのウィンドウを優先してキャプチャします（空欄時はプラットフォーム既定値を使用）",
            bg="#ffffff", fg="#555555", font=("Meiryo", 9), anchor="w"
        )
        self.target_scan_status_label.pack(side=tk.TOP, fill=tk.X, pady=4)

        self._build_settings_panel_bottom()

#part11B
    def _build_settings_panel_bottom(self):
        tab_env = self.tab_env_frame
        tab_cap = self.tab_cap_frame

        # === タブ2：環境設定（ボタン・文字サイズ・マーカー・アイコン・ログ） ===
        self.var_mode_font = tk.IntVar(value=self.mode_btn_font_size)
        self.var_mode_pad = tk.IntVar(value=self.mode_btn_pad_x)
        self.var_sub_font = tk.IntVar(value=self.sub_btn_font_size)
        self.var_sub_pad = tk.IntVar(value=self.sub_btn_pad_x)
        self.var_marker_rad = tk.IntVar(value=self.default_marker_radius)

        def add_spin_row(parent, label_text, var, from_v, to_v, unit_text, on_change):
            r = tk.Frame(parent, bg="#ffffff")
            r.pack(side=tk.TOP, fill=tk.X, pady=4)
            tk.Label(
                r, text=label_text, bg="#ffffff", font=("Meiryo", 10, "bold"), width=30, anchor="w"
            ).pack(side=tk.LEFT)
            sp = tk.Spinbox(
                r, from_=from_v, to=to_v, textvariable=var, width=6,
                font=("Meiryo", 10, "bold"), command=on_change
            )
            sp.pack(side=tk.LEFT, padx=5)
            sp.bind("<Return>", lambda e: on_change())
            sp.bind("<FocusOut>", lambda e: on_change())
            tk.Label(r, text=unit_text, bg="#ffffff", fg="#555555", font=("Meiryo", 9)).pack(side=tk.LEFT, padx=4)

        add_spin_row(
            tab_env, "モード切替ボタン 文字サイズ：", self.var_mode_font, 8, 16,
            "pt（通常・過去・鏡像・上下反転 一括）", self._apply_live_ui_preview
        )
        add_spin_row(
            tab_env, "モード切替ボタン 横余白(幅)：", self.var_mode_pad, 4, 30,
            "px（ボタンの横幅調整）", self._apply_live_ui_preview
        )
        add_spin_row(
            tab_env, "各モード内ボタン 文字サイズ：", self.var_sub_font, 7, 15,
            "pt（キャプチャ・操作ボタン 一括）", self._apply_live_ui_preview
        )
        add_spin_row(
            tab_env, "各モード内ボタン 横余白(幅)：", self.var_sub_pad, 2, 24,
            "px（ボタンの横幅調整）", self._apply_live_ui_preview
        )
        add_spin_row(
            tab_env, "マーカー丸印の初期サイズ(半径)：", self.var_marker_rad, 10, 150,
            "px（新しく配置する丸印の大きさ）", self._apply_live_ui_preview
        )

        ttk.Separator(tab_env, orient="horizontal").pack(side=tk.TOP, fill=tk.X, pady=5)
        self.var_app_icon = tk.StringVar(value=self.app_icon_choice)
        self._icon_preview_imgs = []
        row_ico = tk.Frame(tab_env, bg="#ffffff")
        row_ico.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_ico, text="ウィンドウ・タスクバーアイコン：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=30, anchor="w"
        ).pack(side=tk.LEFT)

        for key, label_txt in [("icon_A", "デザインA"), ("icon_B", "デザインB"), ("icon_C", "デザインC")]:
            opt_f = tk.Frame(row_ico, bg="#ffffff")
            opt_f.pack(side=tk.LEFT, padx=10)
            tk.Radiobutton(
                opt_f, text=label_txt, variable=self.var_app_icon, value=key,
                bg="#ffffff", font=("Meiryo", 9, "bold"), command=self._on_icon_choice_changed
            ).pack(side=tk.LEFT)
            for ext in (".ico", ".png"):
                rel_paths = (os.path.join("icon", key + ext), key + ext)
                p = next(
                    (
                        cand
                        for r_p in rel_paths
                        for cand in (os.path.join(get_base_dir(), r_p), get_resource_path(r_p))
                        if os.path.exists(cand)
                    ),
                    None,
                )
                if p:
                    try:
                        im = Image.open(p).convert("RGBA").resize((28, 28), Image.Resampling.LANCZOS)
                        tk_im = ImageTk.PhotoImage(im)
                        self._icon_preview_imgs.append(tk_im)
                        tk.Label(opt_f, image=tk_im, bg="#ffffff").pack(side=tk.LEFT, padx=3)
                        break
                    except Exception:
                        pass

        ttk.Separator(tab_env, orient="horizontal").pack(side=tk.TOP, fill=tk.X, pady=5)
        self.var_debug_log = tk.BooleanVar(value=self.debug_log_enabled)
        row_log = tk.Frame(tab_env, bg="#ffffff")
        row_log.pack(side=tk.TOP, fill=tk.X, pady=3)
        tk.Checkbutton(
            row_log,
            text="デバッグログ（debug_log.txt）を出力する（通常はOFF推奨・トラブル解析用）",
            variable=self.var_debug_log,
            bg="#ffffff",
            font=("Meiryo", 9, "bold"),
        ).pack(side=tk.LEFT)

        # === タブ3：キャプチャカット設定 ===
        self.var_show_ingame_cut = tk.BooleanVar(value=self.show_ingame_cut_adjust)
        self.var_pause_cut_px = tk.IntVar(value=self.pause_cut_px)
        self.var_item_cut_px = tk.IntVar(value=self.item_cut_px)

        r_c1 = tk.Frame(tab_cap, bg="#ffffff")
        r_c1.pack(side=tk.TOP, fill=tk.X, pady=(4, 14))
        tk.Checkbutton(
            r_c1,
            text="プレイ中に上端及び下部欄カットの調整バーを表示する",
            variable=self.var_show_ingame_cut,
            bg="#ffffff",
            font=("Meiryo", 10, "bold"),
        ).pack(side=tk.LEFT)

        def add_cut_adjust_row(parent, label_text, var, default_val):
            r = tk.Frame(parent, bg="#ffffff")
            r.pack(side=tk.TOP, fill=tk.X, pady=6)
            tk.Label(
                r, text=label_text, bg="#ffffff", font=("Meiryo", 10, "bold"), width=26, anchor="w"
            ).pack(side=tk.LEFT)
            tk.Button(
                r, text="－", font=("Meiryo", 10, "bold"), width=3,
                command=lambda: var.set(max(0, int(var.get()) - 1))
            ).pack(side=tk.LEFT, padx=3)
            tk.Label(
                r, textvariable=var, bg="#f8f9f9", relief=tk.SUNKEN, width=6,
                font=("Meiryo", 10, "bold")
            ).pack(side=tk.LEFT, padx=3)
            tk.Button(
                r, text="＋", font=("Meiryo", 10, "bold"), width=3,
                command=lambda: var.set(min(300, int(var.get()) + 1))
            ).pack(side=tk.LEFT, padx=3)
            tk.Button(
                r, text="リセット", font=("Meiryo", 9, "bold"), padx=10, pady=2,
                command=lambda: var.set(default_val)
            ).pack(side=tk.LEFT, padx=10)
            tk.Label(
                r, text=f"（初期値: {default_val} / 1080p基準）", bg="#ffffff", fg="#666666", font=("Meiryo", 9)
            ).pack(side=tk.LEFT, padx=4)

        add_cut_adjust_row(tab_cap, "上端ヘッダーカット位置：", self.var_pause_cut_px, 70)
        add_cut_adjust_row(tab_cap, "下部アイテム欄カット位置：", self.var_item_cut_px, 101)

        # === 下部：保存 / キャンセルボタン ===
        footer = tk.Frame(self.settings_container, bg="#e5e8e8", pady=10, padx=15, relief=tk.RAISED, bd=1)
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        tk.Button(
            footer,
            text="💾 設定を保存して戻る",
            bg="#27ae60", fg="white", font=("Meiryo", 10, "bold"), padx=18, pady=5,
            command=self.save_settings_and_close,
        ).pack(side=tk.RIGHT, padx=6)

        tk.Button(
            footer,
            text="✖ キャンセル（元に戻る）",
            bg="#7f8c8d", fg="white", font=("Meiryo", 10, "bold"), padx=14, pady=5,
            command=self.cancel_settings_and_close,
        ).pack(side=tk.RIGHT, padx=6)

#part12
    def _on_icon_choice_changed(self):
        if hasattr(self, "var_app_icon"):
            choice = self.var_app_icon.get()
            self._apply_window_icon(choice)

    def _scan_visible_windows_ui(self):
        preset = self.var_cap_preset.get()
        self.target_scan_status_label.config(text="対象ウィンドウを検索中...", fg="#d35400")

        def worker():
            items = WindowCapture.scan_visible_windows(preset)

            def on_done():
                self._scanned_window_items = items
                if hasattr(self, "window_listbox") and self.window_listbox.winfo_exists():
                    self.window_listbox.delete(0, tk.END)
                    if not items:
                        self.window_listbox.insert(tk.END, "（対象となるウィンドウが見つかりませんでした）")
                    else:
                        for item in items:
                            self.window_listbox.insert(tk.END, item["display"])
                msg = f"検索完了：{len(items)}件の対象ウィンドウを検出しました（一覧をクリックするとタイトルが自動入力されます）"
                self.target_scan_status_label.config(text=msg, fg="#27ae60")

            self.root.after(0, on_done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_window_list_selected(self, event=None):
        if not hasattr(self, "window_listbox"):
            return
        sel = self.window_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx < 0 or idx >= len(self._scanned_window_items):
            return
        item = self._scanned_window_items[idx]
        if item.get("title"):
            self.var_custom_title.set(item["title"])
            self.custom_window_title = item["title"]
            self.target_scan_status_label.config(
                text=f"選択反映：タイトル=「{item['title']}」",
                fg="#2980b9",
            )

    def _apply_live_ui_preview(self):
        try:
            self.mode_btn_font_size = max(7, min(20, int(self.var_mode_font.get())))
            self.mode_btn_pad_x = max(2, min(40, int(self.var_mode_pad.get())))
            self.sub_btn_font_size = max(7, min(18, int(self.var_sub_font.get())))
            self.sub_btn_pad_x = max(2, min(30, int(self.var_sub_pad.get())))
            self.default_marker_radius = max(10, min(200, int(self.var_marker_rad.get())))
        except Exception:
            return
        self._rebuild_top_bar()
        self.switch_mode(self.current_mode.get(), clear_images=False)

    def _close_settings_ui(self):
        self.settings_container.pack_forget()
        self.settings_open = False
        self.canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self._rebuild_top_bar()
        self.switch_mode(self.current_mode.get(), clear_images=False)

    def save_settings_and_close(self):
        global DEBUG_LOG_ENABLED
        self._apply_live_ui_preview()
        self.capture_preset = self.var_cap_preset.get()
        self.custom_window_title = self.var_custom_title.get().strip()

        if hasattr(self, "var_debug_log"):
            self.debug_log_enabled = bool(self.var_debug_log.get())
            DEBUG_LOG_ENABLED = self.debug_log_enabled
        if hasattr(self, "var_app_icon"):
            self.app_icon_choice = self.var_app_icon.get()
            self._apply_window_icon(self.app_icon_choice)
        if hasattr(self, "var_show_ingame_cut"):
            self.show_ingame_cut_adjust = bool(self.var_show_ingame_cut.get())
        if hasattr(self, "var_pause_cut_px"):
            self.pause_cut_px = max(0, min(300, int(self.var_pause_cut_px.get())))
        if hasattr(self, "var_item_cut_px"):
            self.item_cut_px = max(20, min(300, int(self.var_item_cut_px.get())))

        self._settings_snapshot = None
        self.save_current_settings()
        self._close_settings_ui()
        self.status_label.config(text="💾 設定を保存しました（Ver 2.1）")

    def cancel_settings_and_close(self):
        if self._settings_snapshot:
            snap = self._settings_snapshot
            self.capture_preset = snap["capture_preset"]
            self.custom_window_title = snap["custom_window_title"]
            self.mode_btn_font_size = snap["mode_btn_font_size"]
            self.mode_btn_pad_x = snap["mode_btn_pad_x"]
            self.sub_btn_font_size = snap["sub_btn_font_size"]
            self.sub_btn_pad_x = snap["sub_btn_pad_x"]
            self.default_marker_radius = snap["default_marker_radius"]
            self.debug_log_enabled = snap.get("debug_log_enabled", False)
            self.pause_cut_px = snap.get("pause_cut_px", 70)
            self.item_cut_px = snap.get("item_cut_px", 101)
            self.show_ingame_cut_adjust = snap.get("show_ingame_cut_adjust", False)
            self._apply_window_icon(self.app_icon_choice)
            self._settings_snapshot = None

        self._close_settings_ui()
        self.status_label.config(text="設定の変更をキャンセルして元に戻しました")

#part13
    # --- イベントバインド・60fpsズーム＆WASD操作 ---
    def _bind_events(self):
        self.root.bind("<Tab>", lambda e: self._on_tab_cycle())
        self.root.bind("<KeyPress-F1>", self._on_active_f1)
        self.root.bind("<KeyPress-F2>", self._on_active_f2)

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<ButtonPress-1>", self.on_left_press)
        self.canvas.bind("<B1-Motion>", self.on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_release)
        self.canvas.bind("<ButtonPress-3>", self.on_right_press)
        self.canvas.bind("<B3-Motion>", self.on_right_drag)
        self.canvas.bind("<ButtonRelease-3>", self.on_right_release)

        self.root.bind("<KeyPress>", self.on_key_press)
        self.root.bind("<KeyRelease>", self.on_key_release)

    def _on_canvas_configure(self, event=None):
        """ウィンドウのリサイズ・最大化・元のサイズへの復元時に自動で表示リセット（全体フィット＆アイテム欄再フィット）する"""
        if self.settings_open or not event:
            return
        new_size = (event.width, event.height)
        if new_size[0] <= 10 or new_size[1] <= 10:
            return
        last_size = getattr(self, "_last_canvas_size", None)
        if last_size == new_size:
            return
        self._last_canvas_size = new_size

        prev_after = getattr(self, "_resize_reset_after_id", None)
        if prev_after is not None:
            try:
                self.root.after_cancel(prev_after)
            except Exception:
                pass

        def do_reset():
            self._resize_reset_after_id = None
            if self.settings_open:
                return
            if self.item_bar_image is not None and self.current_mode.get() in ("normal", "upside"):
                self._update_item_bar_display(self.item_bar_image)
            if self.base_image is not None:
                self.reset_view()
            else:
                self.redraw_canvas()

        self._resize_reset_after_id = self.root.after(40, do_reset)

    def _on_tab_cycle(self):
        if self.settings_open:
            return "break"
        order = ["normal", "past", "mirror", "upside"]
        cur = self.current_mode.get()
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "normal"
        self.switch_mode(nxt, clear_images=False)
        return "break"

    def _has_modifier_key(self, event) -> bool:
        """Shift(0x1) / Control(0x4) / Alt(0x20000) のいずれかが同時押しされているか判定"""
        if event is None:
            return False
        return bool(event.state & (0x0001 | 0x0004 | 0x20000))

    def _on_active_f1(self, event=None):
        if self._has_modifier_key(event):
            return
        write_debug_log(f"_on_active_f1呼び出し (state={self.root.state()}, settings_open={self.settings_open})")
        if self.settings_open:
            return "break"
        self.reset_view()
        return "break"

    def _on_active_f2(self, event=None):
        if self._has_modifier_key(event):
            return
        write_debug_log(f"_on_active_f2呼び出し (state={self.root.state()}, settings_open={self.settings_open}, mode={self.current_mode.get()})")
        if self.settings_open:
            return "break"
        mode = self.current_mode.get()
        if mode in ("normal", "upside"):
            self.update_item_bar_only()
        elif mode in ("past", "mirror"):
            self.reset_split_center()
        return "break"

    def reset_view(self):
        if self.base_image is None:
            return
        self.zoom_anim_running = False
        cw = max(100, self.canvas.winfo_width())
        ch = max(100, self.canvas.winfo_height())
        iw, ih = self.base_image.size
        fit_scale = min(cw / iw, ch / ih)
        self.zoom_scale = fit_scale
        self.target_zoom_scale = fit_scale
        self.offset_x = (cw - iw * fit_scale) / 2.0
        self.offset_y = (ch - ih * fit_scale) / 2.0
        self.redraw_canvas()

    def on_mouse_wheel(self, event):
        if self.base_image is None or self.settings_open:
            return
        factor = 1.22 if event.delta > 0 else (1.0 / 1.22)
        new_target = max(0.08, min(15.0, self.target_zoom_scale * factor))
        if abs(new_target - self.target_zoom_scale) < 1e-5:
            return

        self.zoom_anchor_screen = (float(event.x), float(event.y))
        self.zoom_anchor_img = (
            (event.x - self.offset_x) / self.zoom_scale,
            (event.y - self.offset_y) / self.zoom_scale,
        )
        self.target_zoom_scale = new_target
        if not self.zoom_anim_running:
            self.zoom_anim_running = True
            self._animate_zoom_step()

    def _animate_zoom_step(self):
        if self.base_image is None or self.settings_open:
            self.zoom_anim_running = False
            return

        diff = self.target_zoom_scale - self.zoom_scale
        if abs(diff) <= max(1e-4, self.target_zoom_scale * 0.004):
            self.zoom_scale = self.target_zoom_scale
            sx, sy = self.zoom_anchor_screen
            ix, iy = self.zoom_anchor_img
            self.offset_x = sx - ix * self.zoom_scale
            self.offset_y = sy - iy * self.zoom_scale
            self.zoom_anim_running = False
            self.redraw_canvas()
            return

        self.zoom_scale += diff * 0.32
        sx, sy = self.zoom_anchor_screen
        ix, iy = self.zoom_anchor_img
        self.offset_x = sx - ix * self.zoom_scale
        self.offset_y = sy - iy * self.zoom_scale
        self.redraw_canvas()
        self.root.after(16, self._animate_zoom_step)

#part14A
    def on_key_press(self, event):
        if self.settings_open:
            return
        if isinstance(event.widget, (tk.Entry, tk.Spinbox, ttk.Combobox)):
            return
        k = event.keysym.lower()
        if k in ("w", "a", "s", "d", "up", "down", "left", "right"):
            self.pressed_keys.add(k)
            if not self.pan_loop_running:
                self.pan_loop_running = True
                self._pan_loop()

    def on_key_release(self, event):
        k = event.keysym.lower()
        self.pressed_keys.discard(k)

    def _pan_loop(self):
        if not self.pressed_keys or self.base_image is None or self.settings_open:
            self.pan_loop_running = False
            return

        speed = 18.0
        dx = 0.0
        dy = 0.0
        if "a" in self.pressed_keys or "left" in self.pressed_keys:
            dx += speed
        if "d" in self.pressed_keys or "right" in self.pressed_keys:
            dx -= speed
        if "w" in self.pressed_keys or "up" in self.pressed_keys:
            dy += speed
        if "s" in self.pressed_keys or "down" in self.pressed_keys:
            dy -= speed

        if dx != 0.0 or dy != 0.0:
            self.offset_x += dx
            self.offset_y += dy
            self.redraw_canvas()

        self.root.after(16, self._pan_loop)

    def _screen_to_img(self, sx: float, sy: float):
        return (sx - self.offset_x) / self.zoom_scale, (sy - self.offset_y) / self.zoom_scale

    def _img_to_screen(self, ix: float, iy: float):
        return ix * self.zoom_scale + self.offset_x, iy * self.zoom_scale + self.offset_y

    def _find_marker_at(self, sx: float, sy: float):
        for idx in range(len(self.markers) - 1, -1, -1):
            m = self.markers[idx]
            mx, my = self._img_to_screen(m["x"], m["y"])
            sr = m["r"] * self.zoom_scale
            dist = ((sx - mx) ** 2 + (sy - my) ** 2) ** 0.5
            if dist <= max(14.0, sr + 8.0):
                return idx
        return None

    def on_left_press(self, event):
        self.canvas.focus_set()
        if self.base_image is None or self.settings_open:
            return
        if self.current_mode.get() not in ("normal", "upside"):
            return

        hit = self._find_marker_at(event.x, event.y)
        if hit is not None:
            self.selected_marker_idx = hit
            self.dragging_marker = True
        else:
            ix, iy = self._screen_to_img(event.x, event.y)
            iw, ih = self.base_image.size
            if 0 <= ix <= iw and 0 <= iy <= ih:
                self.markers.append(
                    {
                        "x": ix,
                        "y": iy,
                        "r": float(self.default_marker_radius),
                        "color": self.marker_color.get(),
                    }
                )
                self.selected_marker_idx = len(self.markers) - 1
                self.dragging_marker = True
        self.redraw_canvas()

    def on_left_drag(self, event):
        if not self.dragging_marker or self.selected_marker_idx is None:
            return
        ix, iy = self._screen_to_img(event.x, event.y)
        self.markers[self.selected_marker_idx]["x"] = ix
        self.markers[self.selected_marker_idx]["y"] = iy
        self.redraw_canvas()

    def on_left_release(self, event):
        self.dragging_marker = False

    def on_right_press(self, event):
        self.canvas.focus_set()
        if self.base_image is None or self.settings_open:
            return
        self.right_drag_start = (event.x, event.y)
        self.right_drag_moved = False

    def on_right_drag(self, event):
        if self.right_drag_start is None:
            return
        dx = event.x - self.right_drag_start[0]
        dy = event.y - self.right_drag_start[1]
        if abs(dx) > 3 or abs(dy) > 3:
            self.right_drag_moved = True
        self.offset_x += dx
        self.offset_y += dy
        self.right_drag_start = (event.x, event.y)
        self.redraw_canvas()

    def on_right_release(self, event):
        if self.right_drag_start is not None and not self.right_drag_moved:
            if self.current_mode.get() in ("normal", "upside"):
                hit = self._find_marker_at(event.x, event.y)
                if hit is not None:
                    self.markers.pop(hit)
                    self.selected_marker_idx = None
                    self.redraw_canvas()
        self.right_drag_start = None
        self.right_drag_moved = False

#part14B
    def redraw_canvas(self):
        if self.settings_open:
            return
        self.canvas.delete("all")
        if self.base_image is None:
            cw = max(200, self.canvas.winfo_width())
            ch = max(200, self.canvas.winfo_height())
            guide_text = (
                "✅ 準備完了\n"
                "上の各モードのキャプチャボタンを押して開始して下さい。\n"
                "（対象ウィンドウを変更する場合は右上の [⚙ 設定] から選択できます）"
            )
            self.canvas.create_text(
                cw / 2,
                ch / 2,
                text=guide_text,
                fill="#2ecc71",
                font=("Meiryo", 15, "bold"),
                justify=tk.CENTER,
            )
            return

        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        iw, ih = self.base_image.size
        scale = self.zoom_scale

        vis_x1 = max(0.0, -self.offset_x / scale)
        vis_y1 = max(0.0, -self.offset_y / scale)
        vis_x2 = min(float(iw), (cw - self.offset_x) / scale)
        vis_y2 = min(float(ih), (ch - self.offset_y) / scale)

        src_x1 = int(vis_x1)
        src_y1 = int(vis_y1)
        src_x2 = min(iw, int(vis_x2) + 2)
        src_y2 = min(ih, int(vis_y2) + 2)

        if src_x2 > src_x1 and src_y2 > src_y1:
            dst_x = int(round(self.offset_x + src_x1 * scale))
            dst_y = int(round(self.offset_y + src_y1 * scale))
            dst_w = max(1, int(round((src_x2 - src_x1) * scale)))
            dst_h = max(1, int(round((src_y2 - src_y1) * scale)))

            view_key = (id(self.base_image), src_x1, src_y1, src_x2, src_y2, dst_w, dst_h)
            if self.cached_source_id != view_key or self.tk_img is None:
                cropped = self.base_image.crop((src_x1, src_y1, src_x2, src_y2))
                resample_algo = (
                    Image.Resampling.BILINEAR
                    if (self.zoom_anim_running or self.pressed_keys or self.right_drag_start)
                    else Image.Resampling.LANCZOS
                )
                resized = cropped.resize((dst_w, dst_h), resample_algo)
                self.tk_img = ImageTk.PhotoImage(resized)
                self.cached_source_id = view_key

            self.canvas.create_image(dst_x, dst_y, anchor=tk.NW, image=self.tk_img)

        if self.current_mode.get() in ("normal", "upside"):
            for idx, m in enumerate(self.markers):
                sx, sy = self._img_to_screen(m["x"], m["y"])
                sr = m["r"] * scale
                outline_w = 4 if idx == self.selected_marker_idx else 3
                self.canvas.create_oval(
                    sx - sr, sy - sr, sx + sr, sy + sr,
                    outline=m["color"], width=outline_w,
                )
                if idx == self.selected_marker_idx:
                    self.canvas.create_oval(
                        sx - sr - 4, sy - sr - 4, sx + sr + 4, sy + sr + 4,
                        outline="#ffffff", width=1, dash=(3, 3),
                    )

    # --- 過去モード・鏡像モード（右端1pxカット・左反転・交互表示） ---
    def _get_current_split_offset(self) -> int:
        if self.current_mode.get() == "mirror":
            return self.split_offset_x_mirror
        return self.split_offset_x_past

    def _set_current_split_offset(self, val: int):
        if self.current_mode.get() == "mirror":
            self.split_offset_x_mirror = val
        else:
            self.split_offset_x_past = val

    def capture_and_start_compare(self):
        img = self._grab_emulator()
        if img is None:
            return
        bar_h = max(20, int(round(img.height * (self.item_cut_px / 1080.0))))
        if img.height > bar_h + 50:
            img = img.crop((0, 0, img.width, img.height - bar_h))
        if img.width > 10:
            img = img.crop((0, 0, img.width - 1, img.height))

        self.compare_raw_image = img
        cur_offset = self._get_current_split_offset()
        if hasattr(self, "split_pos_label") and self.split_pos_label.winfo_exists():
            self.split_pos_label.config(text=f"{cur_offset:+d}px")

        self._update_compare_frame()
        self.reset_view()
        self.start_flicker()

        mode_name = (
            "過去モード"
            if self.current_mode.get() == "past"
            else "鏡像モード（左反転）"
        )
        self.status_label.config(
            text=f"{mode_name} 開始中（間隔: {self.flicker_interval_ms / 1000:.1f}秒 / 重ね補正: {cur_offset:+d}px）"
        )

    def _get_split_images(self):
        if self.compare_raw_image is None:
            return None, None

        w, h = self.compare_raw_image.size
        center_x = w // 2

        left_img = self.compare_raw_image.crop((0, 0, center_x, h))
        right_img = self.compare_raw_image.crop((center_x, 0, w, h))

        if self.current_mode.get() == "mirror":
            left_img = ImageOps.mirror(left_img)

        return left_img, right_img

    def _update_compare_frame(self):
        left_img, right_img = self._get_split_images()
        if left_img is None or right_img is None:
            return

        shift = self._get_current_split_offset()
        left_x = max(0, shift)
        right_x = max(0, -shift)

        max_w = max(left_img.width + left_x, right_img.width + right_x)
        h = left_img.height
        canvas_img = Image.new("RGB", (max_w, h), (0, 0, 0))

        if self.flicker_show_right:
            canvas_img.paste(right_img, (right_x, 0))
        else:
            canvas_img.paste(left_img, (left_x, 0))

        self.base_image = canvas_img
        self.redraw_canvas()

    def _refresh_flicker_button_state(self):
        if hasattr(self, "toggle_flicker_btn") and self.toggle_flicker_btn.winfo_exists():
            if self.flicker_running:
                self.toggle_flicker_btn.config(text="⏸ 停止", bg="#e67e22")
            else:
                self.toggle_flicker_btn.config(text="▶ 再生", bg="#2980b9")

    def start_flicker(self):
        self.stop_flicker()
        if self.compare_raw_image is None:
            return
        self.flicker_running = True
        self._refresh_flicker_button_state()
        self._flicker_tick()

    def stop_flicker(self):
        self.flicker_running = False
        if self.flicker_after_id is not None:
            try:
                self.root.after_cancel(self.flicker_after_id)
            except Exception:
                pass
            self.flicker_after_id = None
        self._refresh_flicker_button_state()

    def toggle_flicker(self):
        if self.compare_raw_image is None:
            return
        if self.flicker_running:
            self.stop_flicker()
            self.status_label.config(text="交互表示を一時停止しました（▶ 再生ボタンで続行）")
        else:
            self.start_flicker()
            self.status_label.config(text="交互表示を再開しました")

    def _flicker_tick(self):
        if not self.flicker_running:
            return
        self.flicker_show_right = not self.flicker_show_right
        self._update_compare_frame()
        self.flicker_after_id = self.root.after(
            self.flicker_interval_ms, self._flicker_tick
        )

    def adjust_flicker_speed(self, delta_ms: int):
        self.flicker_interval_ms = max(
            100, min(1000, self.flicker_interval_ms + delta_ms)
        )
        self.save_current_settings()
        cur_offset = self._get_current_split_offset()
        if hasattr(self, "speed_label") and self.speed_label.winfo_exists():
            self.speed_label.config(text=f"{self.flicker_interval_ms / 1000:.1f}秒")
        if self.compare_raw_image is not None:
            self.status_label.config(
                text=f"切替間隔: {self.flicker_interval_ms / 1000:.1f}秒 / 重ね補正: {cur_offset:+d}px"
            )

    def adjust_split_center(self, delta_px: int):
        new_val = self._get_current_split_offset() + delta_px
        self._set_current_split_offset(new_val)
        self.save_current_settings()
        if hasattr(self, "split_pos_label") and self.split_pos_label.winfo_exists():
            self.split_pos_label.config(text=f"{new_val:+d}px")
        if self.compare_raw_image is not None:
            self._update_compare_frame()
            self.status_label.config(
                text=f"切替間隔: {self.flicker_interval_ms / 1000:.1f}秒 / 重ね補正: {new_val:+d}px"
            )

    def reset_split_center(self):
        mode = self.current_mode.get()
        if mode not in ("past", "mirror"):
            return
        default_val = 1 if mode == "mirror" else 0
        self._set_current_split_offset(default_val)
        self.save_current_settings()
        if hasattr(self, "split_pos_label") and self.split_pos_label.winfo_exists():
            self.split_pos_label.config(text=f"{default_val:+d}px")
        if self.compare_raw_image is not None:
            self._update_compare_frame()
        self.status_label.config(
            text=f"重ね位置補正を初期値（{default_val:+d}px）にリセットしました"
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = ScreenCompareHelperApp(root)
    root.mainloop()
