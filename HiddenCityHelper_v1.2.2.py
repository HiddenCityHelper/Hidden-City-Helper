#part01
import ctypes
from ctypes import wintypes
import json
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import winreg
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
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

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
EMULATOR_PRESETS = {
    "BlueStacks 5": {"default_port": 5555, "window_titles": ["Hidden City", "BlueStacks App Player"]},
    "LDPlayer": {"default_port": 5555, "window_titles": ["LDPlayer"]},
    "NoxPlayer": {"default_port": 62001, "window_titles": ["NoxPlayer"]},
    "MEmu": {"default_port": 21503, "window_titles": ["MEmu"]},
    "MuMu Player 12": {"default_port": 16384, "window_titles": ["MuMu", "MuMuPlayer"]},
    "カスタム": {"default_port": 5555, "window_titles": []},
}

DEBUG_LOG_ENABLED = False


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
    return os.path.join(get_base_dir(), "hidden_city_config.json")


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
        "link_auto_pause": False,
        "pause_overlay_enabled": True,
        "pause_rel_x": None,
        "pause_rel_y": None,
        "emulator_preset": "BlueStacks 5",
        "adb_port": 5555,
        "custom_window_title": "",
        "default_marker_radius": 35,
        "flicker_interval_ms": 500,
        "split_offset_x": 0,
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
class EmulatorCapture:
    """64bit対応のWin32 APIで各種エミュレーターの画面取得＆ADBタップを行うクラス"""

    _adb_exe_cache = None
    _adb_target_cache = None
    _adb_wm_size_cache = None
    _adb_display_id_cache = None
    _last_adb_error = ""

    @classmethod
    def reset_adb_cache(cls):
        cls._adb_exe_cache = None
        cls._adb_target_cache = None
        cls._adb_wm_size_cache = None
        cls._adb_display_id_cache = None
        cls._last_adb_error = ""

    @staticmethod
    def find_emulator_windows(preset_name: str = "BlueStacks 5", custom_title: str = ""):
        preset = EMULATOR_PRESETS.get(preset_name, EMULATOR_PRESETS["BlueStacks 5"])
        target_titles = list(preset.get("window_titles", []))
        if custom_title and custom_title.strip():
            target_titles.insert(0, custom_title.strip())
        if "Hidden City" not in target_titles and preset_name != "カスタム":
            target_titles.insert(0, "Hidden City")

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
                if "HIDDEN CITY プレイ補助アプリ" in title:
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

    @classmethod
    def _find_bundled_adb(cls):
        for rel in (os.path.join("adb", "adb.exe"), "adb.exe"):
            for resolver in (get_base_dir, lambda: getattr(sys, "_MEIPASS", get_base_dir())):
                p = os.path.join(resolver(), rel)
                if os.path.exists(p):
                    return p
        return None

    @classmethod
    def _find_adb_candidates(cls, preset_name: str = "BlueStacks 5"):
        """Windowsファイアウォール警告を防ぐため、許可済みのエミュレーター純正ADBを最優先する"""
        write_debug_log(f"ADB候補探索開始 (preset={preset_name})")
        native_candidates = []

        if preset_name == "BlueStacks 5":
            for reg_path in (r"SOFTWARE\BlueStacks_nxt", r"SOFTWARE\WOW6432Node\BlueStacks_nxt"):
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path) as k:
                        install_dir, _ = winreg.QueryValueEx(k, "InstallDir")
                        if install_dir:
                            p = os.path.join(install_dir, "HD-Adb.exe")
                            if os.path.exists(p) and p not in native_candidates:
                                native_candidates.append(p)
                except Exception:
                    pass
            for default_bs in (
                r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
                r"C:\Program Files (x86)\BlueStacks_nxt\HD-Adb.exe",
                r"D:\Program Files\BlueStacks_nxt\HD-Adb.exe",
                r"D:\BlueStacks_nxt\HD-Adb.exe",
            ):
                if os.path.exists(default_bs) and default_bs not in native_candidates:
                    native_candidates.append(default_bs)

        elif preset_name == "LDPlayer":
            for default_ld in (
                r"C:\LDPlayer\LDPlayer9\adb.exe",
                r"C:\LDPlayer\LDPlayer4.0\adb.exe",
                r"D:\LDPlayer\LDPlayer9\adb.exe",
            ):
                if os.path.exists(default_ld) and default_ld not in native_candidates:
                    native_candidates.append(default_ld)

        elif preset_name == "NoxPlayer":
            for default_nox in (
                r"C:\Program Files (x86)\Nox\bin\nox_adb.exe",
                r"C:\Program Files\Nox\bin\nox_adb.exe",
                r"D:\Program Files (x86)\Nox\bin\nox_adb.exe",
            ):
                if os.path.exists(default_nox) and default_nox not in native_candidates:
                    native_candidates.append(default_nox)

        elif preset_name == "MEmu":
            for default_memu in (
                r"C:\Program Files\Microvirt\MEmu\adb.exe",
                r"D:\Program Files\Microvirt\MEmu\adb.exe",
            ):
                if os.path.exists(default_memu) and default_memu not in native_candidates:
                    native_candidates.append(default_memu)

        elif preset_name == "MuMu Player 12":
            for default_mumu in (
                r"C:\Program Files\Netease\MuMuPlayerGlobal-12.0\shell\adb.exe",
                r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
                r"D:\Program Files\Netease\MuMuPlayerGlobal-12.0\shell\adb.exe",
            ):
                if os.path.exists(default_mumu) and default_mumu not in native_candidates:
                    native_candidates.append(default_mumu)

        if native_candidates:
            write_debug_log(f"純正ADB検出完了（同梱adb.exeスキップ）: {native_candidates}")
            return native_candidates

        bundled = cls._find_bundled_adb()
        candidates = [bundled] if bundled else []
        write_debug_log(f"ADB候補探索完了（フォールバック）: {candidates}")
        return candidates

#part04A
    @classmethod
    def _detect_adb_ports(cls, preset_name: str = "BlueStacks 5", preferred_port=None):
        ports = []
        if preferred_port:
            try:
                p_int = int(preferred_port)
                if p_int > 0 and p_int not in ports:
                    ports.append(p_int)
            except Exception:
                pass

        preset = EMULATOR_PRESETS.get(preset_name, EMULATOR_PRESETS["BlueStacks 5"])
        def_p = preset.get("default_port", 5555)
        if def_p and def_p not in ports:
            ports.append(def_p)

        if preset_name == "BlueStacks 5":
            conf_candidates = [
                r"C:\ProgramData\BlueStacks_nxt\bluestacks.conf",
                r"D:\ProgramData\BlueStacks_nxt\bluestacks.conf",
            ]
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\BlueStacks_nxt") as k:
                    data_dir, _ = winreg.QueryValueEx(k, "DataDir")
                    if data_dir:
                        conf_candidates.insert(0, os.path.join(os.path.dirname(data_dir.rstrip("\\/")), "bluestacks.conf"))
            except Exception:
                pass

            for conf_path in conf_candidates:
                if os.path.exists(conf_path):
                    try:
                        with open(conf_path, "r", encoding="utf-8", errors="ignore") as f:
                            txt = f.read()
                        for m in re.finditer(r'adb_port="(\d+)"', txt):
                            p = int(m.group(1))
                            if p not in ports:
                                ports.append(p)
                    except Exception:
                        pass

        return ports

    @classmethod
    def _run_adb_with_exe(cls, adb_exe: str, args, timeout=3.0):
        if not adb_exe or not os.path.exists(adb_exe):
            return None
        CREATE_NO_WINDOW = 0x08000000
        try:
            res = subprocess.run(
                [adb_exe] + args,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
            return (res.stdout or "") + "\n" + (res.stderr or "")
        except Exception as e:
            return f"ERR:{e}"

    @classmethod
    def _detect_active_display_id(cls, adb_exe: str, target: str):
        """Android側のアクティブな描画ディスプレイIDを取得（マルチディスプレイ環境対策）"""
        out = cls._run_adb_with_exe(adb_exe, ["-s", target, "shell", "dumpsys", "display"], timeout=2.5)
        if not out:
            return None
        ids = re.findall(r"mDisplayId=(\d+)", out)
        for did in ids:
            if did != "0":
                return did
        return "0" if "0" in ids else None

    @classmethod
    def _try_bind_target(cls, adb_exe: str, target: str) -> bool:
        size_out = cls._run_adb_with_exe(adb_exe, ["-s", target, "shell", "wm", "size"], timeout=2.5)
        if size_out:
            m = re.search(r"(\d+)\s*x\s*(\d+)", size_out)
            if m:
                cls._adb_exe_cache = adb_exe
                cls._adb_target_cache = target
                cls._adb_wm_size_cache = (int(m.group(1)), int(m.group(2)))
                cls._adb_display_id_cache = cls._detect_active_display_id(adb_exe, target)
                cls._last_adb_error = ""
                return True
        return False

    @classmethod
    def ensure_adb_connected(cls, preset_name: str = "BlueStacks 5", preferred_port=None):
        """マルチインスタンス誤爆を防ぐため指定ポートを厳密優先し、高速に接続する"""
        if cls._adb_exe_cache and cls._adb_target_cache and cls._adb_wm_size_cache:
            write_debug_log(f"ADBキャッシュ利用: {cls._adb_target_cache}")
            return cls._adb_target_cache

        candidates = cls._find_adb_candidates(preset_name)
        if not candidates:
            cls._last_adb_error = "ADB実行ファイルが見つかりません。アプリフォルダ内の adb\\adb.exe を確認してください。"
            write_debug_log(f"ADBエラー: {cls._last_adb_error}")
            return None

        strict_port = None
        if preferred_port is not None and str(preferred_port).strip().isdigit():
            p_val = int(str(preferred_port).strip())
            if p_val > 0:
                strict_port = p_val

        ports = [strict_port] if strict_port else cls._detect_adb_ports(preset_name, None)
        write_debug_log(f"ADB試行ポート一覧 (strict={strict_port}): {ports}")
        last_msg = ""

        for adb_exe in candidates:
            dev_out = cls._run_adb_with_exe(adb_exe, ["devices"], timeout=2.5)
            write_debug_log(f"devices応答: {(dev_out or '').strip()!r}")
            if dev_out:
                active_devs = []
                for line in dev_out.splitlines():
                    parts = line.strip().split()
                    if len(parts) >= 2 and parts[1] == "device":
                        active_devs.append(parts[0])

                if strict_port:
                    target_strict = f"127.0.0.1:{strict_port}"
                    if target_strict in active_devs and cls._try_bind_target(adb_exe, target_strict):
                        write_debug_log(f"指定ポート既存接続成功: {target_strict} size={cls._adb_wm_size_cache}")
                        return cls._adb_target_cache
                else:
                    for dev_id in active_devs:
                        if dev_id.startswith("127.0.0.1:") and cls._try_bind_target(adb_exe, dev_id):
                            write_debug_log(f"既存device接続成功: {dev_id} size={cls._adb_wm_size_cache}")
                            return cls._adb_target_cache

            for port in ports:
                target = f"127.0.0.1:{port}"
                write_debug_log(f"connect試行: {adb_exe} connect {target}")
                out = cls._run_adb_with_exe(adb_exe, ["connect", target], timeout=2.5)
                last_msg = (out or "").strip()
                write_debug_log(f"connect応答: {last_msg!r}")
                if cls._try_bind_target(adb_exe, target):
                    write_debug_log(f"connect後バインド成功: {target} size={cls._adb_wm_size_cache}")
                    return cls._adb_target_cache

        cls._last_adb_error = (
            f"ADB接続失敗（プリセット: {preset_name} / 試行ポート: {ports[:4]} / 応答: {last_msg or 'なし'}）\n"
            "エミュレーター側の「ADBデバッグ」とポート番号を確認してください。"
        )
        write_debug_log(f"ADB全試行失敗: {cls._last_adb_error}")
        return None

#part04B
    @classmethod
    def test_adb_connection(cls, preset_name: str, preferred_port):
        write_debug_log(f"ADB接続テスト実行: preset={preset_name}, port={preferred_port}")
        cls.reset_adb_cache()
        target = cls.ensure_adb_connected(preset_name, preferred_port)
        if target and cls._adb_wm_size_cache:
            w, h = cls._adb_wm_size_cache
            exe_name = os.path.basename(cls._adb_exe_cache or "adb.exe")
            res_msg = f"接続成功！ 接続先: {target} / 解像度: {w}x{h} / 使用ADB: {exe_name}"
            write_debug_log(f"ADB接続テスト結果: {res_msg}")
            return True, res_msg
        write_debug_log(f"ADB接続テスト失敗: {cls._last_adb_error}")
        return False, cls._last_adb_error or "ADB接続に失敗しました。"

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
    def _map_bluestacks_title_to_port(cls) -> dict:
        """bluestacks.conf から display_name（ウィンドウタイトル）と adb_port の対応辞書を作る"""
        mapping = {}
        conf_candidates = [
            r"C:\ProgramData\BlueStacks_nxt\bluestacks.conf",
            r"D:\ProgramData\BlueStacks_nxt\bluestacks.conf",
        ]
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\BlueStacks_nxt") as k:
                data_dir, _ = winreg.QueryValueEx(k, "DataDir")
                if data_dir:
                    conf_candidates.insert(0, os.path.join(os.path.dirname(data_dir.rstrip("\\/")), "bluestacks.conf"))
        except Exception:
            pass

        for conf_path in conf_candidates:
            if not os.path.exists(conf_path):
                continue
            try:
                with open(conf_path, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                names = {}
                ports = {}
                for m in re.finditer(r'bst\.instance\.([^.]+)\.display_name="([^"]*)"', txt):
                    names[m.group(1)] = m.group(2)
                for m in re.finditer(r'bst\.instance\.([^.]+)\.status\.adb_port="(\d+)"', txt):
                    ports[m.group(1)] = int(m.group(2))
                for inst_id, disp_name in names.items():
                    if disp_name and inst_id in ports:
                        mapping[disp_name] = ports[inst_id]
            except Exception:
                pass
        return mapping

    @classmethod
    def scan_running_instances(cls, preset_name: str = "BlueStacks 5"):
        """エミュレータープロセスのみ抽出し、ウィンドウタイトル・ポート・起動中アプリを1セットで返す"""
        write_debug_log(f"稼働中インスタンス検索開始 (preset={preset_name})")
        emu_exes = {
            "hd-player.exe", "dnplayer.exe", "nox.exe", "memu.exe",
            "mumuplayer.exe", "mumunxdevice.exe", "nemudplayer.exe",
        }
        win_titles = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enum_proc(hwnd, lParam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                t = buff.value.strip()
                if not t or "HIDDEN CITY プレイ補助アプリ" in t:
                    return True
                exe_name = cls._get_hwnd_exe_name(hwnd)
                if preset_name == "カスタム" or exe_name in emu_exes:
                    if t not in win_titles:
                        win_titles.append(t)
            return True

        user32.EnumWindows(WNDENUMPROC(enum_proc), 0)

        port_status = {}
        candidates = cls._find_adb_candidates(preset_name)
        ports = cls._detect_adb_ports(preset_name, None)
        if candidates:
            adb_exe = candidates[0]
            dev_out = cls._run_adb_with_exe(adb_exe, ["devices"], timeout=2.0) or ""
            for m in re.finditer(r"127\.0\.0\.1:(\d+)\s+device", dev_out):
                p = int(m.group(1))
                if p not in ports:
                    ports.insert(0, p)

            for p in ports:
                target = f"127.0.0.1:{p}"
                cls._run_adb_with_exe(adb_exe, ["connect", target], timeout=1.5)
                focus_out = cls._run_adb_with_exe(
                    adb_exe, ["-s", target, "shell", "dumpsys", "window", "windows"], timeout=2.0
                ) or ""
                if "mCurrentFocus" in focus_out or "mFocusedApp" in focus_out:
                    is_hc = ("hiddencity" in focus_out.lower()) or ("g5e" in focus_out.lower())
                    port_status[p] = "★Hidden City起動中" if is_hc else "別アプリ/ホーム"

        bs_map = cls._map_bluestacks_title_to_port() if preset_name == "BlueStacks 5" else {}
        matched_ports = set()
        paired_items = []

        for t in win_titles:
            p = bs_map.get(t)
            if p:
                matched_ports.add(p)
                st = port_status.get(p, "待機中")
                disp = f"[{st}]  ポート: {p}  ｜  タイトル: {t}"
                paired_items.append({"title": t, "port": p, "display": disp})
            else:
                disp = f"[ポート未特定]  タイトル: {t}"
                paired_items.append({"title": t, "port": None, "display": disp})

        for p, st in port_status.items():
            if p not in matched_ports:
                fallback_t = win_titles[0] if len(win_titles) == 1 else ""
                disp = f"[{st}]  ポート: {p}  ｜  タイトル: {fallback_t or '(下の欄で選択可)'}"
                paired_items.append({"title": fallback_t, "port": p, "display": disp})

        write_debug_log(f"稼働中インスタンス検索完了: {paired_items}")
        return paired_items

#part05
    @classmethod
    def get_cursor_relative_in_play_area(cls, preset_name: str = "BlueStacks 5", custom_title: str = ""):
        """現在のマウスカーソル位置をエミュレータープレイ領域内の相対比率(0.0〜1.0)で返す"""
        main_hwnd, play_bbox = cls.find_emulator_windows(preset_name, custom_title)
        if not main_hwnd or not play_bbox:
            return None
        p_left, p_top, p_right, p_bottom = play_bbox
        pw = p_right - p_left
        ph = p_bottom - p_top
        if pw <= 0 or ph <= 0:
            return None

        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        rel_x = (pt.x - p_left) / float(pw)
        rel_y = (pt.y - p_top) / float(ph)
        if not (0.0 <= rel_x <= 1.0 and 0.0 <= rel_y <= 1.0):
            return None
        return (rel_x, rel_y)

    @classmethod
    def tap_relative_via_adb(
        cls,
        rel_x: float,
        rel_y: float,
        preset_name: str = "BlueStacks 5",
        preferred_port=None,
        custom_title: str = "",
    ):
        """ADB(input tap + 実ディスプレイID指定)を使って確実にゲーム画面をタップする"""
        write_debug_log(f"タップ要求: rel=({rel_x:.4f}, {rel_y:.4f}), preset={preset_name}, port={preferred_port}")
        try:
            target = cls.ensure_adb_connected(preset_name, preferred_port)
            if not target or not cls._adb_wm_size_cache or not cls._adb_exe_cache:
                write_debug_log(f"タップ中止(接続失敗): {cls._last_adb_error}")
                return False, cls._last_adb_error or "ADB接続失敗"

            wm_w, wm_h = cls._adb_wm_size_cache
            _, play_bbox = cls.find_emulator_windows(preset_name, custom_title)
            if play_bbox:
                p_left, p_top, p_right, p_bottom = play_bbox
                pw = p_right - p_left
                ph = p_bottom - p_top
                if (pw > ph) != (wm_w > wm_h):
                    wm_w, wm_h = wm_h, wm_w

            tap_x = int(round(wm_w * rel_x))
            tap_y = int(round(wm_h * rel_y))
            disp_id = getattr(cls, "_adb_display_id_cache", None)

            if disp_id and disp_id != "0":
                cmd = ["-s", target, "shell", "input", "-d", str(disp_id), "tap", str(tap_x), str(tap_y)]
            else:
                cmd = ["-s", target, "shell", "input", "tap", str(tap_x), str(tap_y)]

            write_debug_log(f"タップコマンド実行: {cls._adb_exe_cache} {' '.join(cmd)}")
            out = cls._run_adb_with_exe(cls._adb_exe_cache, cmd, timeout=2.5)
            write_debug_log(f"タップコマンド応答: {(out or '').strip()!r}")

            if out is None or "error:" in out.lower() or "closed" in out.lower():
                cls.reset_adb_cache()
                return False, f"ADBタップ送信エラー ({(out or '').strip()})"
            return True, f"ADBタップ完了 ({target} [d:{disp_id or '0'}] -> {tap_x}, {tap_y} / 解像度:{wm_w}x{wm_h})"
        except Exception as e:
            write_debug_log(f"タップ処理例外: {e}")
            return False, f"タップ処理内部エラー: {e}"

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
    def capture_play_area(cls, preset_name: str = "BlueStacks 5", custom_title: str = ""):
        try:
            main_hwnd, play_bbox = cls.find_emulator_windows(preset_name, custom_title)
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
    # 重なりが大きい(スクロール量が少ない)場合にも対応するためg2の全体を探索対象にする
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
            # 上側画像の方が上にずれている(matched_y2 <= tmpl_y1)ケースのみ有効とする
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

#part06A
ITEM_BAR_HEIGHT = 101     # アプリ下部固定バーの表示枠の高さ(px)
PAUSE_HEADER_HEIGHT = 70  # 基準値(1080p時)の上端一時停止ボタン領域の高さ(px)


class HiddenCityHelperApp:
    def __init__(self, root: tk.Tk):
        global DEBUG_LOG_ENABLED
        self.root = root
        self.root.title("HIDDEN CITY プレイ補助アプリ Ver 1.2.2")

        # 設定JSONの読み込み
        self.config_data = load_app_config()
        self.debug_log_enabled = bool(self.config_data.get("debug_log_enabled", False))
        DEBUG_LOG_ENABLED = self.debug_log_enabled
        write_debug_log("=== アプリ起動 (Ver 1.2.2) ===", reset=True)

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

        # 鎖リンク連動・一時停止自動タップ（ADB）・オーバーレイ・マルチエミュレーター設定
        self.link_item_clear = bool(self.config_data.get("link_item_clear", False))
        self.link_auto_pause = bool(self.config_data.get("link_auto_pause", False))
        self.pause_overlay_enabled = bool(self.config_data.get("pause_overlay_enabled", True))
        self.pause_rel_x = self.config_data.get("pause_rel_x", None)
        self.pause_rel_y = self.config_data.get("pause_rel_y", None)
        self.emulator_preset = self.config_data.get("emulator_preset", "BlueStacks 5")
        self.adb_port = self.config_data.get("adb_port", 5555)
        self.custom_window_title = self.config_data.get("custom_window_title", "")
        self._pause_capture_after_id = None
        self._pause_overlay_win = None
        self._pause_overlay_lbl_win = None
        self._pause_overlay_lbl_update = None
        self._pause_overlay_lbl_clear = None
        self._pause_overlay_last_geom = None

        # ボタンサイズ・文字サイズ環境設定
        self.mode_btn_font_size = int(self.config_data.get("mode_btn_font_size", 10))
        self.mode_btn_pad_x = int(self.config_data.get("mode_btn_pad_x", 12))
        self.sub_btn_font_size = int(self.config_data.get("sub_btn_font_size", 9))
        self.sub_btn_pad_x = int(self.config_data.get("sub_btn_pad_x", 8))

        # 設定画面（画面内埋め込み）管理
        self.settings_open = False
        self._settings_snapshot = None

        self.upside_is_game_oriented = False

        # 過去・鏡像モード用状態
        self.compare_raw_image = None
        self.split_offset_x = int(self.config_data.get("split_offset_x", 0))
        self.flicker_interval_ms = int(self.config_data.get("flicker_interval_ms", 500))
        self.flicker_running = False
        self.flicker_show_right = False
        self.flicker_after_id = None

        # 非アクティブ対応グローバルショートカット監視用フラグ
        self._hotkey_stop_event = threading.Event()

        self._build_ui()
        self._bind_events()
        self.switch_mode("normal", clear_images=True)

        if self.is_maximized_state:
            self.root.update_idletasks()
            self.root.after(100, self._restore_maximized_window)

        self.root.protocol("WM_DELETE_WINDOW", self.on_app_close)
        self._start_global_hotkey_thread()
        threading.Thread(target=self._prewarm_adb_connection, daemon=True).start()
        self._start_overlay_sync_loop()

#part06B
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

    def _prewarm_adb_connection(self):
        target = EmulatorCapture.ensure_adb_connected(self.emulator_preset, self.adb_port)
        if target and ":" in target:
            try:
                self.adb_port = int(target.split(":")[1])
            except Exception:
                pass

    def _start_overlay_sync_loop(self):
        try:
            self._update_pause_overlay()
        except Exception:
            pass
        if not self._hotkey_stop_event.is_set():
            self.root.after(250, self._start_overlay_sync_loop)

    def _restore_maximized_window(self):
        try:
            self.root.state("zoomed")
        except Exception:
            pass

    def _sync_config_fields(self):
        self.config_data["menu_align"] = self.menu_align
        self.config_data["link_item_clear"] = self.link_item_clear
        self.config_data["link_auto_pause"] = self.link_auto_pause
        self.config_data["pause_overlay_enabled"] = self.pause_overlay_enabled
        self.config_data["pause_rel_x"] = self.pause_rel_x
        self.config_data["pause_rel_y"] = self.pause_rel_y
        self.config_data["emulator_preset"] = self.emulator_preset
        self.config_data["adb_port"] = self.adb_port
        self.config_data["custom_window_title"] = self.custom_window_title
        self.config_data["default_marker_radius"] = self.default_marker_radius
        self.config_data["flicker_interval_ms"] = self.flicker_interval_ms
        self.config_data["split_offset_x"] = self.split_offset_x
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
        self._hotkey_stop_event.set()
        self._destroy_pause_overlay()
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

#part07
    def _rebuild_top_bar(self):
        if hasattr(self, "status_label") and self.status_label.winfo_exists():
            current_status = self.status_label.cget("text")
        else:
            current_status = "F1:表示リセット / F2:アイテム欄更新（非アクティブ時も有効）"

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

#part08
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
            flip_txt = "正立表示" if self.upside_is_game_oriented else "反転表示"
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

            tk.Label(adj_box, text="一時停止:", bg="#dfe6e9", font=("Meiryo", 8, "bold")).pack(side=tk.LEFT)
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

            tk.Label(adj_box, text="ｱｲﾃﾑ欄:", bg="#dfe6e9", font=("Meiryo", 8, "bold")).pack(side=tk.LEFT)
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

        # --- 3段目：[丸印全消去] 鎖 [★ アイテム欄更新[F2]] 鎖 [⏸ 一時停止]（近接固定グリッド） ---
        row3_outer = tk.Frame(container, bg="#ecf0f1")
        row3_outer.pack(side=tk.TOP, fill=tk.X, pady=(3, 0))

        row3 = tk.Frame(row3_outer, bg="#ecf0f1")
        row3.pack(side=align_side, padx=2)

        is_right = (self.menu_align == "right")
        c_clear = 4 if is_right else 0
        c_chain_l = 3 if is_right else 1
        c_item = 2
        c_chain_r = 1 if is_right else 3
        c_pause = 0 if is_right else 4

        row3.grid_columnconfigure(c_clear, minsize=96)
        row3.grid_columnconfigure(c_chain_l, minsize=22)
        row3.grid_columnconfigure(c_item, minsize=136)
        row3.grid_columnconfigure(c_chain_r, minsize=22)
        row3.grid_columnconfigure(c_pause, minsize=96)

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

        self.chain_btn_left = tk.Label(
            row3, text="🔗", bg="#ecf0f1", font=("Meiryo", 11, "bold"), width=2, cursor="hand2"
        )
        self.chain_btn_left.grid(row=0, column=c_chain_l)
        self.chain_btn_left.bind("<Button-1>", self.toggle_item_clear_link)
        self.chain_btn_left.bind("<Button-3>", self.toggle_item_clear_link)

        self.item_update_btn = tk.Button(
            row3, text="★ アイテム欄更新[F2]", bg="#e67e22", fg="white",
            font=s_font_bold, padx=s_pad, pady=2, command=self.update_item_bar_only
        )
        self.item_update_btn.grid(row=0, column=c_item, pady=(0, 1))

        tk.Label(
            row3, text="（鎖クリックで連動）", bg="#ecf0f1", fg="#555555", font=("Meiryo", 8), width=16
        ).grid(row=1, column=c_item)

        self.chain_btn_right = tk.Label(
            row3, text="🔗", bg="#ecf0f1", font=("Meiryo", 11, "bold"), width=2, cursor="hand2"
        )
        self.chain_btn_right.grid(row=0, column=c_chain_r)
        self.chain_btn_right.bind("<Button-1>", self.toggle_auto_pause_link)
        self.chain_btn_right.bind("<Button-3>", self.toggle_auto_pause_link)

        self.pause_exec_btn = tk.Button(
            row3, text="⏸ 一時停止", bg="#34495e", fg="white",
            font=s_font_bold, padx=s_pad, pady=2, command=self.execute_game_pause_click
        )
        self.pause_exec_btn.grid(row=0, column=c_pause, pady=(0, 1))
        self.pause_exec_btn.bind("<Button-3>", self.toggle_auto_pause_link)

        self.pause_link_label = tk.Label(
            row3, text="", bg="#ecf0f1", fg="#7f8c8d", font=("Meiryo", 8, "bold"), width=11
        )
        self.pause_link_label.grid(row=1, column=c_pause)
        self.pause_link_label.bind("<Button-1>", self.toggle_auto_pause_link)
        self.pause_link_label.bind("<Button-3>", self.toggle_auto_pause_link)

        self._refresh_link_visual()
        self._refresh_pause_link_visual()

#part09A
    def _grab_emulator(self):
        # 1. キャプチャにオーバーレイ（更新・全消ラベル窓等）が映り込まないよう一時非表示にする
        ov_tap = getattr(self, "_pause_overlay_win", None)
        ov_lbl = getattr(self, "_pause_overlay_lbl_win", None)
        was_shown = False
        for w in (ov_tap, ov_lbl):
            if w is not None and w.winfo_exists():
                try:
                    w.withdraw()
                    was_shown = True
                except Exception:
                    pass
        if was_shown:
            try:
                self.root.update_idletasks()
            except Exception:
                pass

        try:
            img = EmulatorCapture.capture_play_area(self.emulator_preset, self.custom_window_title)
        finally:
            if was_shown:
                for w in (ov_tap, ov_lbl):
                    if w is not None and w.winfo_exists():
                        try:
                            w.deiconify()
                        except Exception:
                            pass

        if img is None:
            messagebox.showwarning(
                "キャプチャ失敗",
                f"{self.emulator_preset} の画面が見つかりませんでした。\nエミュレーターを起動した状態で再度お試しください。",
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

#part09B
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
                text="正立表示" if self.upside_is_game_oriented else "反転表示",
                bg="#2c3e50" if self.upside_is_game_oriented else "#8e44ad",
            )

    def select_marker_color(self, hex_color: str):
        self.marker_color.set(hex_color)
        # 3. 既存マーカーの色は変えず、フォーカス（選択枠）を外して次のマーカーから新色を適用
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

    def toggle_auto_pause_link(self, event=None):
        self.link_auto_pause = not self.link_auto_pause
        self._refresh_pause_link_visual()
        self.save_current_settings()

    def _refresh_link_visual(self):
        if hasattr(self, "chain_btn_left") and self.chain_btn_left.winfo_exists():
            self.chain_btn_left.config(
                text="🔗" if self.link_item_clear else "⛓",
                fg="#27ae60" if self.link_item_clear else "#95a5a6",
            )
        if hasattr(self, "link_icon_label") and self.link_icon_label.winfo_exists():
            self.link_icon_label.config(
                text="連動中" if self.link_item_clear else "独立",
                fg="#27ae60" if self.link_item_clear else "#7f8c8d",
            )
        self._update_pause_overlay()

    def _refresh_pause_link_visual(self):
        if hasattr(self, "chain_btn_right") and self.chain_btn_right.winfo_exists():
            self.chain_btn_right.config(
                text="🔗" if self.link_auto_pause else "⛓",
                fg="#27ae60" if self.link_auto_pause else "#95a5a6",
            )
        if hasattr(self, "pause_link_label") and self.pause_link_label.winfo_exists():
            self.pause_link_label.config(
                text="自動停止ON" if self.link_auto_pause else "独立",
                fg="#27ae60" if self.link_auto_pause else "#7f8c8d",
            )
        if hasattr(self, "settings_pause_info_label") and self.settings_pause_info_label.winfo_exists():
            if self.pause_rel_x is not None and self.pause_rel_y is not None:
                self.settings_pause_info_label.config(
                    text=f"登録済 ({self.pause_rel_x*100:.1f}%, {self.pause_rel_y*100:.1f}%)",
                    fg="#2e7d32",
                )
            else:
                self.settings_pause_info_label.config(
                    text="未登録（下のボタンから取得してください）",
                    fg="#c0392b",
                )
        self._update_pause_overlay()

#part10
    def capture_top(self):
        img = self._grab_emulator()
        if not img:
            return
        # 2. 連続プレイ時に前の下画面や丸印と混ざるのを防ぐため、以前の下画面・マーカーを破棄して新規開始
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
            "下画面をキャプチャし、正立の一枚絵に結合しました（「反転表示」ボタンで逆さま表示に切替可）"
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
            self.status_label.config(text="🔄 画面と丸印を上下反転しました（ゲーム画面と同じ逆さま向き）")
        else:
            self.status_label.config(text="🔄 画面と丸印を正立表示に戻しました")

    def _get_pause_pixel_coords(self):
        if self.pause_rel_x is None or self.pause_rel_y is None:
            return None
        wm_w, wm_h = EmulatorCapture._adb_wm_size_cache or (1920, 1080)
        return int(round(self.pause_rel_x * wm_w)), int(round(self.pause_rel_y * wm_h))

    def start_pause_position_capture(self):
        if self._pause_capture_after_id is not None:
            try:
                self.root.after_cancel(self._pause_capture_after_id)
            except Exception:
                pass
            self._pause_capture_after_id = None
        self._countdown_pause_capture(3)

    def _countdown_pause_capture(self, sec_left: int):
        if sec_left > 0:
            self.status_label.config(
                text=f"⏳ {sec_left}秒後にマウス位置を取得します！エミュレーター内の『一時停止ボタン(⏸)』の上にカーソルを置いてください..."
            )
            self._pause_capture_after_id = self.root.after(
                1000, lambda: self._countdown_pause_capture(sec_left - 1)
            )
        else:
            self._pause_capture_after_id = None
            self._finish_pause_position_capture()

    def _finish_pause_position_capture(self):
        main_hwnd, play_bbox = EmulatorCapture.find_emulator_windows(
            self.emulator_preset, self.custom_window_title
        )
        if not main_hwnd or not play_bbox:
            messagebox.showwarning("エミュレーター未検出", "エミュレーターのウィンドウが見つかりませんでした。")
            return

        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        p_left, p_top, p_right, p_bottom = play_bbox
        pw = max(1, p_right - p_left)
        ph = max(1, p_bottom - p_top)

        if not (p_left <= pt.x <= p_right and p_top <= pt.y <= p_bottom):
            messagebox.showwarning(
                "位置取得エラー",
                "マウスカーソルがエミュレーターのゲーム画面の外にあります。\nもう一度押して、3秒以内にゲーム画面内の『⏸』ボタン上にカーソルを置いてください。",
            )
            self.status_label.config(text="一時停止位置の取得をキャンセルしました（画面外）")
            return

        self.pause_rel_x = (pt.x - p_left) / float(pw)
        self.pause_rel_y = (pt.y - p_top) / float(ph)
        self._refresh_pause_link_visual()
        if hasattr(self, "var_pause_px") and hasattr(self, "var_pause_py"):
            px_py = self._get_pause_pixel_coords()
            if px_py:
                self.var_pause_px.set(px_py[0])
                self.var_pause_py.set(px_py[1])
        self.save_current_settings()
        self.status_label.config(
            text=f"✅ 一時停止ボタン位置を登録しました（相対座標: {self.pause_rel_x*100:.1f}%, {self.pause_rel_y*100:.1f}%）"
        )

    def execute_game_pause_click(self, is_auto: bool = False):
        if self.pause_rel_x is None or self.pause_rel_y is None:
            if not is_auto:
                messagebox.showinfo(
                    "一時停止位置が未登録です",
                    "先に「⚙ 設定 ＞ エミュレーター設定」から一時停止位置を登録してください。",
                )
            return

        if getattr(self, "_pause_tap_busy", False):
            return
        self._pause_tap_busy = True

        rel_x, rel_y = self.pause_rel_x, self.pause_rel_y
        preset = self.emulator_preset
        port = self.adb_port
        c_title = self.custom_window_title

        def worker():
            try:
                ok, msg = EmulatorCapture.tap_relative_via_adb(rel_x, rel_y, preset, port, c_title)
                if ok and EmulatorCapture._adb_target_cache and ":" in EmulatorCapture._adb_target_cache:
                    try:
                        detected_p = int(EmulatorCapture._adb_target_cache.split(":")[1])
                        self.adb_port = detected_p
                    except Exception:
                        pass

                def on_done():
                    if ok and hasattr(self, "var_adb_port") and self.settings_open:
                        try:
                            self.var_adb_port.set(str(self.adb_port))
                        except Exception:
                            pass
                    if not ok:
                        if not is_auto:
                            messagebox.showwarning("ADBタップ失敗", msg)
                        else:
                            self.status_label.config(text=f"⚠ {msg}")
                    elif not is_auto:
                        self.status_label.config(text=f"⏸ 一時停止タップを送信しました（{msg}）")

                self.root.after(0, on_done)
            finally:
                self._pause_tap_busy = False

        threading.Thread(target=worker, daemon=True).start()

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

        if self.link_auto_pause and self.pause_rel_x is not None and self.pause_rel_y is not None:
            self.root.after(60, lambda: self.execute_game_pause_click(is_auto=True))
            status_parts.append("自動一時停止を送信")

        self.status_label.config(text="🔗 " + " ＋ ".join(status_parts) + "しました！")

#part11A
    def _destroy_pause_overlay(self):
        ov_tap = getattr(self, "_pause_overlay_win", None)
        ov_lbl = getattr(self, "_pause_overlay_lbl_win", None)
        self._pause_overlay_win = None
        self._pause_overlay_lbl_win = None
        self._pause_overlay_lbl_update = None
        self._pause_overlay_lbl_clear = None
        self._pause_overlay_last_geom = None
        for w in (ov_lbl, ov_tap):
            if w is not None:
                try:
                    w.withdraw()
                    w.destroy()
                except Exception:
                    pass

    def _on_pause_overlay_clicked(self, event=None):
        """オーバーレイタップ時：ゲーム一時停止・ON連動処理・キャプチャ表示リセットを同時実行"""
        write_debug_log("一時停止オーバーレイがクリックされました")
        if self.pause_rel_x is not None and self.pause_rel_y is not None:
            self.execute_game_pause_click(is_auto=True)

        status_parts = ["⏸ 一時停止を送信"]
        if self.link_auto_pause and self.current_mode.get() in ("normal", "upside"):
            img = self._grab_emulator()
            if img:
                _, bar_img = self._split_scene_and_item_bar(img, cut_top_pause=False)
                self._update_item_bar_display(bar_img)
                status_parts.append("★アイテム欄更新")

        if self.link_item_clear and self.current_mode.get() in ("normal", "upside"):
            self.markers.clear()
            self.selected_marker_idx = None
            status_parts.append("丸印全消去")

        if self.base_image is not None and not self.settings_open:
            self.reset_view()
            status_parts.append("表示リセット")
        else:
            self.redraw_canvas()

        self.status_label.config(text="🔗 オーバーレイ操作：" + " ＋ ".join(status_parts))

    def _load_pause_template_bgr(self):
        if getattr(self, "_pause_tmpl_loaded", False):
            return getattr(self, "_pause_tmpl_bgr", None)
        self._pause_tmpl_loaded = True
        self._pause_tmpl_bgr = None
        candidates = []
        for rel in (
            os.path.join("icon", "pause_icon.png"),
            "pause_icon.png",
            os.path.join("images", "pause_icon.png"),
        ):
            candidates.append(os.path.join(get_base_dir(), rel))
            candidates.append(get_resource_path(rel))
        for p in candidates:
            if os.path.exists(p):
                try:
                    pil_ic = Image.open(p).convert("RGBA")
                    bg = Image.new("RGBA", pil_ic.size, (35, 30, 25, 255))
                    comp = Image.alpha_composite(bg, pil_ic).convert("RGB")
                    self._pause_tmpl_bgr = cv2.cvtColor(np.array(comp), cv2.COLOR_RGB2BGR)
                    write_debug_log(f"一時停止テンプレート読込成功: {p} shape={self._pause_tmpl_bgr.shape}")
                    break
                except Exception as e:
                    write_debug_log(f"一時停止テンプレート読込失敗: {e}")
        return self._pause_tmpl_bgr

    def _is_pause_button_visible_from_image(self, img: Image.Image) -> bool:
        """取得済みPIL画像から一時停止アイコン(||)の有無を厳密判定する"""
        if img is None or img.width < 100 or img.height < 100:
            return False

        cx = int(round(img.width * self.pause_rel_x))
        cy = int(round(img.height * self.pause_rel_y))
        base_scale = img.height / 1080.0

        tmpl_bgr = self._load_pause_template_bgr()
        if tmpl_bgr is not None:
            t_h, t_w = tmpl_bgr.shape[:2]
            max_tw = max(16, int(round(t_w * base_scale * 1.15)))
            max_th = max(16, int(round(t_h * base_scale * 1.15)))
            r_x = int(round(max_tw * 0.95))
            r_y = int(round(max_th * 0.95))
            x1, y1 = max(0, cx - r_x), max(0, cy - r_y)
            x2, y2 = min(img.width, cx + r_x), min(img.height, cy + r_y)
            if x2 - x1 >= max_tw and y2 - y1 >= max_th:
                crop_rgb = img.crop((x1, y1, x2, y2))
                roi_gray = cv2.cvtColor(np.array(crop_rgb), cv2.COLOR_RGB2GRAY)
                tmpl_gray = cv2.cvtColor(tmpl_bgr, cv2.COLOR_BGR2GRAY)

                best_val = -1.0
                for mul in (0.94, 0.98, 1.0, 1.02, 1.06):
                    tw = max(12, int(round(t_w * base_scale * mul)))
                    th = max(12, int(round(t_h * base_scale * mul)))
                    if tw >= roi_gray.shape[1] or th >= roi_gray.shape[0]:
                        continue
                    resized_tmpl = cv2.resize(tmpl_gray, (tw, th), interpolation=cv2.INTER_AREA)
                    res = cv2.matchTemplate(roi_gray, resized_tmpl, cv2.TM_CCOEFF_NORMED)
                    _, max_val, _, _ = cv2.minMaxLoc(res)
                    if max_val > best_val:
                        best_val = max_val
                return bool(best_val >= 0.58)
            return False

        r = max(22, int(round(26 * base_scale)))
        x1, y1 = max(0, cx - r), max(0, cy - r)
        x2, y2 = min(img.width, cx + r), min(img.height, cy + r)
        if x2 - x1 < 20 or y2 - y1 < 20:
            return False
        roi = np.array(img.crop((x1, y1, x2, y2)), dtype=np.float32)
        mean_b = float(roi.mean())
        if mean_b < 45.0 or mean_b > 220.0:
            return False
        r_ch, g_ch, b_ch = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]
        gold_ratio = float(np.mean((r_ch > 125) & (g_ch > 90) & (r_ch > b_ch + 60)))
        white_ratio = float(np.mean((r_ch > 200) & (g_ch > 190) & (b_ch > 165)))
        return (0.20 <= gold_ratio <= 0.68) and (0.06 <= white_ratio <= 0.26)

#part11B
    def _update_pause_overlay(self):
        """連動状態とエミュレーター画面内容に応じて97%透過タップ窓＋連動ラベル窓を制御する"""
        has_any_link = bool(self.link_auto_pause or self.link_item_clear)
        should_show = (
            self.pause_overlay_enabled
            and has_any_link
            and (self.pause_rel_x is not None)
            and (self.pause_rel_y is not None)
            and (not self.settings_open)
            and (self.current_mode.get() in ("normal", "upside"))
        )

        if not should_show:
            self._overlay_last_visible = False
            self._overlay_miss_count = 0
            self._destroy_pause_overlay()
            return

        main_hwnd, play_bbox = EmulatorCapture.find_emulator_windows(
            self.emulator_preset, self.custom_window_title
        )
        if not main_hwnd or not play_bbox:
            self._destroy_pause_overlay()
            return

        p_left, p_top, p_right, p_bottom = play_bbox
        pw, ph = p_right - p_left, p_bottom - p_top
        if pw <= 100 or ph <= 100:
            self._destroy_pause_overlay()
            return

        now = time.monotonic()
        last_check = getattr(self, "_overlay_last_check_ts", 0.0)
        if not getattr(self, "_overlay_check_running", False) and (now - last_check >= 0.30):
            self._overlay_last_check_ts = now
            img = EmulatorCapture.capture_play_area(self.emulator_preset, self.custom_window_title)
            if img is not None:
                self._overlay_check_running = True

                def _bg_match(captured_img):
                    try:
                        vis = self._is_pause_button_visible_from_image(captured_img)
                        self._overlay_last_visible = vis
                        if vis:
                            self._overlay_miss_count = 0
                        else:
                            self._overlay_miss_count = getattr(self, "_overlay_miss_count", 0) + 1
                    except Exception:
                        pass
                    finally:
                        self._overlay_check_running = False

                threading.Thread(target=_bg_match, args=(img,), daemon=True).start()

        # 一時停止アイコンが明確に検出(True)された場合のみ表示し、非プレイ画面では一切表示しない
        if not getattr(self, "_overlay_last_visible", False):
            if getattr(self, "_overlay_miss_count", 0) >= 2:
                self._destroy_pause_overlay()
            return

        cx = int(round(p_left + pw * self.pause_rel_x))
        cy = int(round(p_top + ph * self.pause_rel_y))

        tap_w, tap_h = 58, 60
        tap_x = max(0, cx - (tap_w // 2))
        tap_y = max(0, cy - 37)
        tap_geom = f"{tap_w}x{tap_h}+{tap_x}+{tap_y}"

        lbl_w, lbl_h = 82, 22
        lbl_x = max(0, cx - (lbl_w // 2))
        lbl_y = tap_y + tap_h + 1
        lbl_geom = f"{lbl_w}x{lbl_h}+{lbl_x}+{lbl_y}"

        lbl_win = getattr(self, "_pause_overlay_lbl_win", None)
        if (
            self._pause_overlay_win is None
            or not self._pause_overlay_win.winfo_exists()
            or lbl_win is None
            or not lbl_win.winfo_exists()
        ):
            self._destroy_pause_overlay()
            ov_tap = tk.Toplevel(self.root)
            ov_tap.overrideredirect(True)
            ov_tap.attributes("-topmost", True)
            ov_tap.attributes("-alpha", 0.03)
            ov_tap.config(bg="#000000", cursor="hand2")
            ov_tap.bind("<Button-1>", self._on_pause_overlay_clicked)

            ov_lbl = tk.Toplevel(self.root)
            ov_lbl.overrideredirect(True)
            ov_lbl.attributes("-topmost", True)
            ov_lbl.attributes("-alpha", 0.62)
            ov_lbl.config(bg="#0a0a0a", cursor="hand2")
            ov_lbl.grid_columnconfigure(0, minsize=36)
            ov_lbl.grid_columnconfigure(1, minsize=46)

            lbl_upd = tk.Label(
                ov_lbl, text="", bg="#0a0a0a", fg="#ffffff",
                font=("Meiryo", 8, "bold"), anchor="e"
            )
            lbl_upd.grid(row=0, column=0, sticky="e")

            lbl_clr = tk.Label(
                ov_lbl, text="", bg="#0a0a0a", fg="#ffeb3b",
                font=("Meiryo", 8, "bold"), anchor="w"
            )
            lbl_clr.grid(row=0, column=1, sticky="w")

            for w in (ov_lbl, lbl_upd, lbl_clr):
                w.bind("<Button-1>", self._on_pause_overlay_clicked)

            self._pause_overlay_win = ov_tap
            self._pause_overlay_lbl_win = ov_lbl
            self._pause_overlay_lbl_update = lbl_upd
            self._pause_overlay_lbl_clear = lbl_clr
            self._pause_overlay_last_geom = None
            lbl_win = ov_lbl

        if self._pause_overlay_last_geom != (tap_geom, lbl_geom):
            self._pause_overlay_win.geometry(tap_geom)
            lbl_win.geometry(lbl_geom)
            self._pause_overlay_last_geom = (tap_geom, lbl_geom)

        try:
            HWND_TOPMOST = wintypes.HWND(-1)
            for w_obj in (self._pause_overlay_win, lbl_win):
                if w_obj and w_obj.winfo_exists():
                    w_obj.lift()
                    h = user32.GetParent(w_obj.winfo_id()) or w_obj.winfo_id()
                    user32.SetWindowPos(w_obj.winfo_id(), HWND_TOPMOST, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010)
                    if h:
                        user32.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010)
        except Exception:
            pass

        upd_txt = "更新" if self.link_auto_pause else ""
        clr_txt = "・全消" if self.link_item_clear else ""
        if self._pause_overlay_lbl_update and self._pause_overlay_lbl_update.winfo_exists():
            self._pause_overlay_lbl_update.config(text=upd_txt)
        if self._pause_overlay_lbl_clear and self._pause_overlay_lbl_clear.winfo_exists():
            self._pause_overlay_lbl_clear.config(text=clr_txt)

#part12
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
        row1_items = [
            (btn_text, "#27ae60", "white", s_font_bold, self.capture_and_start_compare),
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

        tk.Label(
            grp_pos, text="重ね位置補正：", bg="#ecf0f1", font=s_font_bold
        ).pack(side=tk.LEFT)
        tk.Button(
            grp_pos, text="－1", font=s_font_bold, width=4,
            command=lambda: self.adjust_split_center(-1)
        ).pack(side=tk.LEFT, padx=2)
        self.split_pos_label = tk.Label(
            grp_pos, text=f"{self.split_offset_x:+d}px",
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

    # --- 画面内埋め込み型 設定パネル（エミュレーター設定 / 環境設定 / キャプチャ設定） ---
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
            "emulator_preset": self.emulator_preset,
            "adb_port": self.adb_port,
            "custom_window_title": self.custom_window_title,
            "pause_rel_x": self.pause_rel_x,
            "pause_rel_y": self.pause_rel_y,
            "pause_overlay_enabled": self.pause_overlay_enabled,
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

#part13A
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

        tab_emu = tk.Frame(notebook, bg="#ffffff", padx=20, pady=16)
        self.tab_env_frame = tk.Frame(notebook, bg="#ffffff", padx=20, pady=16)
        self.tab_cap_frame = tk.Frame(notebook, bg="#ffffff", padx=20, pady=16)
        notebook.add(tab_emu, text="  エミュレーター設定  ")
        notebook.add(self.tab_env_frame, text="  環境設定（ボタン・マーカー）  ")
        notebook.add(self.tab_cap_frame, text="  キャプチャ設定  ")

        # === タブ1：エミュレーター設定 ===
        self.var_emu_preset = tk.StringVar(value=self.emulator_preset)
        self.var_adb_port = tk.StringVar(value=str(self.adb_port or ""))
        self.var_custom_title = tk.StringVar(value=self.custom_window_title)
        self._scanned_instance_items = []

        row_e1 = tk.Frame(tab_emu, bg="#ffffff")
        row_e1.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_e1, text="使用エミュレーター：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        preset_combo = ttk.Combobox(
            row_e1,
            textvariable=self.var_emu_preset,
            values=list(EMULATOR_PRESETS.keys()),
            state="readonly",
            width=22,
            font=("Meiryo", 10),
        )
        preset_combo.pack(side=tk.LEFT, padx=5)
        preset_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        tk.Button(
            row_e1,
            text="🔍 稼働中インスタンス一覧を取得",
            bg="#16a085", fg="white", font=("Meiryo", 9, "bold"), padx=12, pady=3,
            command=self._scan_running_instances_ui,
        ).pack(side=tk.LEFT, padx=10)

        row_list = tk.Frame(tab_emu, bg="#ffffff")
        row_list.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_list, text="稼働中インスタンス一覧：\n（クリックで自動入力）",
            bg="#ffffff", font=("Meiryo", 9, "bold"), width=22, anchor="nw", justify=tk.LEFT
        ).pack(side=tk.LEFT, pady=2)

        list_box_wrap = tk.Frame(row_list, bg="#bdc3c7", bd=1, relief=tk.SOLID)
        list_box_wrap.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        self.instance_listbox = tk.Listbox(
            list_box_wrap, height=4, width=86, font=("Meiryo", 9, "bold"),
            bg="#fdfefe", fg="#2c3e50", selectbackground="#2980b9", selectforeground="white",
            activestyle="none", bd=0
        )
        self.instance_listbox.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4, pady=3)
        self.instance_listbox.insert(tk.END, "※右上の「🔍 稼働中インスタンス一覧を取得」を押すと起動中のエミュレーター一覧が表示されます")
        self.instance_listbox.bind("<<ListboxSelect>>", self._on_instance_list_selected)

        row_e2 = tk.Frame(tab_emu, bg="#ffffff")
        row_e2.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_e2, text="ADB接続ポート番号：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        tk.Entry(
            row_e2, textvariable=self.var_adb_port, width=14, font=("Meiryo", 10, "bold"), relief=tk.SOLID, bd=1
        ).pack(side=tk.LEFT, padx=5)
        tk.Label(
            row_e2, text="ウィンドウタイトル指定：", bg="#ffffff", font=("Meiryo", 10, "bold")
        ).pack(side=tk.LEFT, padx=(16, 4))
        tk.Entry(
            row_e2, textvariable=self.var_custom_title, width=38, font=("Meiryo", 10), relief=tk.SOLID, bd=1
        ).pack(side=tk.LEFT, padx=4)

        row_e4 = tk.Frame(tab_emu, bg="#ffffff")
        row_e4.pack(side=tk.TOP, fill=tk.X, pady=6)
        tk.Button(
            row_e4,
            text="🔌 ADB接続テスト実行",
            bg="#2980b9", fg="white", font=("Meiryo", 10, "bold"), padx=14, pady=3,
            command=self._run_adb_connection_test,
        ).pack(side=tk.LEFT)
        self.adb_test_result_label = tk.Label(
            row_e4, text="※エミュレーターを起動した状態でテストしてください", bg="#ffffff", fg="#555555", font=("Meiryo", 9)
        )
        self.adb_test_result_label.pack(side=tk.LEFT, padx=12)

        ttk.Separator(tab_emu, orient="horizontal").pack(side=tk.TOP, fill=tk.X, pady=6)

        row_e5 = tk.Frame(tab_emu, bg="#ffffff")
        row_e5.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_e5, text="ゲーム内一時停止ボタン：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        tk.Button(
            row_e5,
            text="⏸ 一時停止位置設定（3秒後取得）",
            bg="#5d6d7e", fg="white", font=("Meiryo", 9, "bold"), padx=12, pady=3,
            command=self._start_pause_capture_from_settings,
        ).pack(side=tk.LEFT, padx=5)
        self.settings_pause_info_label = tk.Label(
            row_e5, text="", bg="#ffffff", font=("Meiryo", 10, "bold")
        )
        self.settings_pause_info_label.pack(side=tk.LEFT, padx=10)

        self._build_settings_panel_bottom()

#part13B
    def _build_settings_panel_bottom(self):
        tab_emu = self.settings_pause_info_label.master.master
        tab_env = self.tab_env_frame
        tab_cap = self.tab_cap_frame

        # X / Y ピクセル微調整＆その場でテストタップ行
        init_px, init_py = self._get_pause_pixel_coords() or (46, 48)
        self.var_pause_px = tk.IntVar(value=init_px)
        self.var_pause_py = tk.IntVar(value=init_py)

        row_e6 = tk.Frame(tab_emu, bg="#ffffff")
        row_e6.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_e6, text="タップ座標微調整(px)：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        tk.Label(row_e6, text="X:", bg="#ffffff", font=("Meiryo", 10, "bold")).pack(side=tk.LEFT, padx=(5, 2))
        sp_px = tk.Spinbox(
            row_e6, from_=0, to=3840, textvariable=self.var_pause_px, width=6,
            font=("Meiryo", 10, "bold"), command=self._on_pause_pixel_changed
        )
        sp_px.pack(side=tk.LEFT, padx=2)
        sp_px.bind("<Return>", lambda e: self._on_pause_pixel_changed())
        sp_px.bind("<FocusOut>", lambda e: self._on_pause_pixel_changed())

        tk.Label(row_e6, text="Y:", bg="#ffffff", font=("Meiryo", 10, "bold")).pack(side=tk.LEFT, padx=(10, 2))
        sp_py = tk.Spinbox(
            row_e6, from_=0, to=2160, textvariable=self.var_pause_py, width=6,
            font=("Meiryo", 10, "bold"), command=self._on_pause_pixel_changed
        )
        sp_py.pack(side=tk.LEFT, padx=2)
        sp_py.bind("<Return>", lambda e: self._on_pause_pixel_changed())
        sp_py.bind("<FocusOut>", lambda e: self._on_pause_pixel_changed())

        tk.Button(
            row_e6,
            text="▶ 今すぐテストタップ",
            bg="#e67e22", fg="white", font=("Meiryo", 9, "bold"), padx=12, pady=3,
            command=self._test_pause_tap_from_settings,
        ).pack(side=tk.LEFT, padx=12)

        # ゲーム画面上の一時停止重ねオーバーレイ ON/OFF 切替行
        self.var_pause_overlay = tk.BooleanVar(value=self.pause_overlay_enabled)
        row_e7 = tk.Frame(tab_emu, bg="#ffffff")
        row_e7.pack(side=tk.TOP, fill=tk.X, pady=4)
        tk.Label(
            row_e7, text="画面上オーバーレイ：", bg="#ffffff", font=("Meiryo", 10, "bold"), width=22, anchor="w"
        ).pack(side=tk.LEFT)
        tk.Checkbutton(
            row_e7,
            text="連動中（更新・全消）にゲーム画面の一時停止ボタン上へ重ね表示する（非アクティブ操作用）",
            variable=self.var_pause_overlay,
            bg="#ffffff",
            font=("Meiryo", 9, "bold"),
        ).pack(side=tk.LEFT, padx=4)

        self._refresh_pause_link_visual()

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

        # === タブ3：キャプチャ設定 ===
        self.var_show_ingame_cut = tk.BooleanVar(value=self.show_ingame_cut_adjust)
        self.var_pause_cut_px = tk.IntVar(value=self.pause_cut_px)
        self.var_item_cut_px = tk.IntVar(value=self.item_cut_px)

        r_c1 = tk.Frame(tab_cap, bg="#ffffff")
        r_c1.pack(side=tk.TOP, fill=tk.X, pady=(4, 14))
        tk.Checkbutton(
            r_c1,
            text="プレイ中に一時停止マーク及びアイテム欄カットの調整をする",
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

        add_cut_adjust_row(tab_cap, "一時停止マークカット位置：", self.var_pause_cut_px, 70)
        add_cut_adjust_row(tab_cap, "アイテム欄カット位置：", self.var_item_cut_px, 101)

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
            text="✖ キャンセル（元に戻す）",
            bg="#7f8c8d", fg="white", font=("Meiryo", 10, "bold"), padx=14, pady=5,
            command=self.cancel_settings_and_close,
        ).pack(side=tk.RIGHT, padx=6)

#part14
    def _on_icon_choice_changed(self):
        if hasattr(self, "var_app_icon"):
            choice = self.var_app_icon.get()
            self._apply_window_icon(choice)

    def _scan_running_instances_ui(self):
        preset = self.var_emu_preset.get()
        self.adb_test_result_label.config(text="稼働中のエミュレーターを検索中...", fg="#d35400")

        def worker():
            paired_items = EmulatorCapture.scan_running_instances(preset)

            def on_done():
                self._scanned_instance_items = paired_items
                if hasattr(self, "instance_listbox") and self.instance_listbox.winfo_exists():
                    self.instance_listbox.delete(0, tk.END)
                    if not paired_items:
                        self.instance_listbox.insert(tk.END, "（稼働中の対象エミュレーターが見つかりませんでした）")
                    else:
                        for idx, item in enumerate(paired_items):
                            self.instance_listbox.insert(tk.END, item["display"])
                            if "★Hidden City" in item["display"]:
                                self.instance_listbox.itemconfig(idx, fg="#c0392b")
                msg = f"検索完了：{len(paired_items)}件のインスタンスを検出しました（一覧をクリックすると自動入力されます）"
                self.adb_test_result_label.config(text=msg, fg="#27ae60")

            self.root.after(0, on_done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_instance_list_selected(self, event=None):
        if not hasattr(self, "instance_listbox"):
            return
        sel = self.instance_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx < 0 or idx >= len(self._scanned_instance_items):
            return
        item = self._scanned_instance_items[idx]
        if item.get("port"):
            p_val = int(item["port"])
            self.var_adb_port.set(str(p_val))
            self.adb_port = p_val
            EmulatorCapture.reset_adb_cache()
        if item.get("title"):
            self.var_custom_title.set(item["title"])
            self.custom_window_title = item["title"]
        self.adb_test_result_label.config(
            text=f"選択反映：ポート={item.get('port') or '未指定'} / タイトル={item.get('title') or '未指定'}",
            fg="#2980b9",
        )

    def _on_preset_selected(self, event=None):
        sel = self.var_emu_preset.get()
        preset = EMULATOR_PRESETS.get(sel, {})
        def_port = preset.get("default_port", 5555)
        self.var_adb_port.set(str(def_port))
        self.emulator_preset = sel
        self.adb_port = def_port
        EmulatorCapture.reset_adb_cache()

    def _run_adb_connection_test(self):
        preset = self.var_emu_preset.get()
        port_str = self.var_adb_port.get().strip()
        port_val = int(port_str) if port_str.isdigit() else None
        self.adb_test_result_label.config(text="接続テスト中...", fg="#d35400")

        def worker():
            ok, msg = EmulatorCapture.test_adb_connection(preset, port_val)
            detected_port = None
            if ok and EmulatorCapture._adb_target_cache and ":" in EmulatorCapture._adb_target_cache:
                try:
                    detected_port = int(EmulatorCapture._adb_target_cache.split(":")[1])
                except Exception:
                    pass

            def on_done():
                if detected_port and hasattr(self, "var_adb_port"):
                    self.var_adb_port.set(str(detected_port))
                    self.adb_port = detected_port
                if hasattr(self, "adb_test_result_label") and self.adb_test_result_label.winfo_exists():
                    self.adb_test_result_label.config(
                        text=msg.replace("\n", " "),
                        fg="#27ae60" if ok else "#c0392b",
                    )
            self.root.after(0, on_done)

        threading.Thread(target=worker, daemon=True).start()

    def _start_pause_capture_from_settings(self):
        self.emulator_preset = self.var_emu_preset.get()
        self.custom_window_title = self.var_custom_title.get().strip()
        self.start_pause_position_capture()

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
        self._on_pause_pixel_changed()
        self.emulator_preset = self.var_emu_preset.get()

        raw_port = self.var_adb_port.get().strip()
        m = re.match(r"^(\d+)", raw_port)
        self.adb_port = int(m.group(1)) if m else None
        self.custom_window_title = self.var_custom_title.get().strip()

        if hasattr(self, "var_debug_log"):
            self.debug_log_enabled = bool(self.var_debug_log.get())
            DEBUG_LOG_ENABLED = self.debug_log_enabled
        if hasattr(self, "var_pause_overlay"):
            self.pause_overlay_enabled = bool(self.var_pause_overlay.get())
        if hasattr(self, "var_app_icon"):
            self.app_icon_choice = self.var_app_icon.get()
            self._apply_window_icon(self.app_icon_choice)
        if hasattr(self, "var_show_ingame_cut"):
            self.show_ingame_cut_adjust = bool(self.var_show_ingame_cut.get())
        if hasattr(self, "var_pause_cut_px"):
            self.pause_cut_px = max(0, min(300, int(self.var_pause_cut_px.get())))
        if hasattr(self, "var_item_cut_px"):
            self.item_cut_px = max(20, min(300, int(self.var_item_cut_px.get())))

        EmulatorCapture.reset_adb_cache()
        self._settings_snapshot = None
        self.save_current_settings()
        self._close_settings_ui()
        self.status_label.config(text="💾 設定を保存しました（Ver 1.1.0）")

    def cancel_settings_and_close(self):
        if self._settings_snapshot:
            snap = self._settings_snapshot
            self.emulator_preset = snap["emulator_preset"]
            self.adb_port = snap["adb_port"]
            self.custom_window_title = snap["custom_window_title"]
            self.pause_rel_x = snap["pause_rel_x"]
            self.pause_rel_y = snap["pause_rel_y"]
            self.pause_overlay_enabled = snap.get("pause_overlay_enabled", True)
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

    def _on_pause_pixel_changed(self):
        try:
            px = int(self.var_pause_px.get())
            py = int(self.var_pause_py.get())
        except Exception:
            return
        wm_w, wm_h = EmulatorCapture._adb_wm_size_cache or (1920, 1080)
        self.pause_rel_x = max(0.0, min(1.0, px / float(wm_w)))
        self.pause_rel_y = max(0.0, min(1.0, py / float(wm_h)))
        if hasattr(self, "settings_pause_info_label") and self.settings_pause_info_label.winfo_exists():
            self.settings_pause_info_label.config(
                text=f"登録済 ({self.pause_rel_x*100:.1f}%, {self.pause_rel_y*100:.1f}%)",
                fg="#2e7d32",
            )

    def _test_pause_tap_from_settings(self):
        self._on_pause_pixel_changed()
        self.emulator_preset = self.var_emu_preset.get()
        port_str = self.var_adb_port.get().strip()
        self.adb_port = int(port_str) if port_str.isdigit() else None
        self.custom_window_title = self.var_custom_title.get().strip()
        self.execute_game_pause_click(is_auto=False)

#part15
    # --- イベントバインド・60fpsズーム＆WASD操作 ---
    def _bind_events(self):
        self.root.bind("<Tab>", lambda e: self._on_tab_cycle())
        self.root.bind("<F1>", lambda e: self._on_global_f1())
        self.root.bind("<F2>", lambda e: self._on_global_f2())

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
        """ウィンドウのリサイズ・最大化・元のサイズへの復元時に自動で表示リセット（全体フィット）する"""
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
            if not self.settings_open and self.base_image is not None:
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

    def _start_global_hotkey_thread(self):
        """GetAsyncKeyStateで別ウィンドウ操作中もF1/F2を監視するスレッド"""
        VK_F1 = 0x70
        VK_F2 = 0x71
        write_debug_log(f"ホットキー監視スレッド開始 (VK_F1=0x{VK_F1:X}, VK_F2=0x{VK_F2:X})")

        def loop():
            prev_f1 = False
            prev_f2 = False
            while not self._hotkey_stop_event.is_set():
                try:
                    st1 = user32.GetAsyncKeyState(VK_F1)
                    st2 = user32.GetAsyncKeyState(VK_F2)
                    f1_now = bool(st1 & 0x8000)
                    f2_now = bool(st2 & 0x8000)

                    if f1_now and not prev_f1:
                        write_debug_log(f"F1キー検知 (state=0x{st1 & 0xFFFF:04X})")
                        self.root.after(0, self._on_global_f1)
                    if f2_now and not prev_f2:
                        write_debug_log(f"F2キー検知 (state=0x{st2 & 0xFFFF:04X})")
                        self.root.after(0, self._on_global_f2)

                    prev_f1 = f1_now
                    prev_f2 = f2_now
                except Exception as e:
                    write_debug_log(f"ホットキー監視例外: {e}")
                time.sleep(0.025)

        threading.Thread(target=loop, daemon=True).start()

    def _on_global_f1(self):
        write_debug_log(f"_on_global_f1呼び出し (state={self.root.state()}, settings_open={self.settings_open})")
        if self.settings_open:
            return
        if self.root.state() == "iconic":
            self.root.deiconify()
        self.reset_view()

    def _on_global_f2(self):
        write_debug_log(f"_on_global_f2呼び出し (state={self.root.state()}, settings_open={self.settings_open}, mode={self.current_mode.get()})")
        if self.settings_open:
            return
        if self.root.state() == "iconic":
            self.root.deiconify()
        if self.current_mode.get() in ("normal", "upside"):
            self.update_item_bar_only()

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

#part16A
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

#part16B
    def redraw_canvas(self):
        if self.settings_open:
            return
        self.canvas.delete("all")
        if self.base_image is None:
            cw = max(200, self.canvas.winfo_width())
            ch = max(200, self.canvas.winfo_height())
            if self.pause_rel_x is None or self.pause_rel_y is None:
                guide_text = (
                    "[⚙ 設定] - [エミュレーター設定] - [一時停止位置設定]\n"
                    "をしてから各モードを始めて下さい。"
                )
                text_color = "#f1c40f"
            else:
                guide_text = (
                    "✅ 準備完了\n"
                    "上の各モードのキャプチャボタンを押して開始して下さい。"
                )
                text_color = "#2ecc71"

            self.canvas.create_text(
                cw / 2,
                ch / 2,
                text=guide_text,
                fill=text_color,
                font=("Meiryo", 16, "bold"),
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
        if hasattr(self, "split_pos_label") and self.split_pos_label.winfo_exists():
            self.split_pos_label.config(text=f"{self.split_offset_x:+d}px")

        self._update_compare_frame()
        self.reset_view()
        self.start_flicker()

        mode_name = (
            "過去モード"
            if self.current_mode.get() == "past"
            else "鏡像モード（左反転）"
        )
        self.status_label.config(
            text=f"{mode_name} 開始中（間隔: {self.flicker_interval_ms / 1000:.1f}秒 / 重ね補正: {self.split_offset_x:+d}px）"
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

        shift = self.split_offset_x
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
        if hasattr(self, "speed_label") and self.speed_label.winfo_exists():
            self.speed_label.config(text=f"{self.flicker_interval_ms / 1000:.1f}秒")
        if self.compare_raw_image is not None:
            self.status_label.config(
                text=f"切替間隔: {self.flicker_interval_ms / 1000:.1f}秒 / 重ね補正: {self.split_offset_x:+d}px"
            )

    def adjust_split_center(self, delta_px: int):
        self.split_offset_x += delta_px
        self.save_current_settings()
        if hasattr(self, "split_pos_label") and self.split_pos_label.winfo_exists():
            self.split_pos_label.config(text=f"{self.split_offset_x:+d}px")
        if self.compare_raw_image is not None:
            self._update_compare_frame()
            self.status_label.config(
                text=f"切替間隔: {self.flicker_interval_ms / 1000:.1f}秒 / 重ね補正: {self.split_offset_x:+d}px"
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = HiddenCityHelperApp(root)
    root.mainloop()
