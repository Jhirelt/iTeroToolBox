"""
iTero Hotkeys — standalone companion app
Entry point. A small, separate PyWebView window holding just the Hotkeys
and CMD Snippets panels, meant to sit minimized in the system tray while
the main iTero Toolbox isn't open. Shares backend.py (and its on-disk
hotkeys.json under %APPDATA%) with the main app, so hotkeys configured in
either one show up in both.

Usage:
    python itero_hotkeys.py
    OR double-click iTero_Hotkeys.exe (built with build_hotkeys.bat)
"""

import sys
import os
import json
from pathlib import Path

# Same reasoning as itero_toolbox.py: a --windowed/onefile build has no
# console, so sys.stdout/sys.stderr are genuinely unset and any print()
# (the hotkey listener logs plenty) would raise and silently kill its
# thread. Redirect to our own log file instead of swallowing it.
if getattr(sys, 'stdout', None) is None or getattr(sys, 'stderr', None) is None:
    try:
        _log_dir = Path(os.environ.get('APPDATA', '.')) / 'iTeroToolBox'
        _log_dir.mkdir(parents=True, exist_ok=True)
        _log_file = open(_log_dir / 'hotkeys_app.log', 'a', encoding='utf-8', buffering=1)
        if getattr(sys, 'stdout', None) is None:
            sys.stdout = _log_file
        if getattr(sys, 'stderr', None) is None:
            sys.stderr = _log_file
    except Exception:
        class _NullStream:
            def write(self, *a, **k): pass
            def flush(self, *a, **k): pass
        if getattr(sys, 'stdout', None) is None:
            sys.stdout = _NullStream()
        if getattr(sys, 'stderr', None) is None:
            sys.stderr = _NullStream()

os.environ["PYWEBVIEW_GUI"] = "edgechromium"

import webview
import backend

_window = None


# ─────────────────────────────────────────────
# PYWEBVIEW API
# ─────────────────────────────────────────────

class HotkeysAPI:
    # ── Hotkeys ──────────────────────────────
    def get_hotkeys(self):
        return backend.get_hotkeys()

    def save_hotkeys(self, data):
        return backend.save_hotkeys(data)

    def get_hotkey_status(self):
        return backend.get_hotkey_status()

    def test_type_text(self, delay_sec=2):
        return backend.test_type_text(delay_sec)

    # ── CMD Snippets ─────────────────────────
    def run_cmd(self, cmd):
        return backend.run_arbitrary_cmd(cmd)

    # ── Window chrome ────────────────────────
    def win_minimize(self):
        global _window
        try:
            if _window:
                _window.minimize()
        except Exception:
            pass
        return json.dumps({"status": "ok"})

    def win_close(self):
        global _window
        try:
            if _window:
                _window.destroy()
        except Exception:
            pass
        return json.dumps({"status": "ok"})

    def win_tray(self):
        """Hide the window and drop to a tray icon. The hotkey listener
        thread is independent of the window and keeps running — only the
        UI goes away. Restore via the tray icon's 'Open' item or a
        double-click; 'Exit' there fully quits, hotkeys included."""
        global _window
        try:
            _show_tray_icon()
            if _window:
                _window.hide()
        except Exception as e:
            return json.dumps({"status": "error", "msg": str(e)})
        return json.dumps({"status": "ok"})

    def win_start_drag(self):
        """Manual cursor-polling drag loop — see itero_toolbox.py's
        win_start_drag for why this replaces the native SC_MOVE trick."""
        global _window

        def _do_drag():
            try:
                import time
                import win32gui, win32con, win32api
                hwnd = win32gui.FindWindow(None, _window.title)
                if not hwnd:
                    return
                start_x, start_y = win32api.GetCursorPos()
                left, top, _, _ = win32gui.GetWindowRect(hwnd)
                while win32api.GetAsyncKeyState(0x01) & 0x8000:  # VK_LBUTTON held
                    cx, cy = win32api.GetCursorPos()
                    win32gui.SetWindowPos(hwnd, None,
                        left + (cx - start_x), top + (cy - start_y), 0, 0,
                        win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
                    time.sleep(0.01)
            except Exception:
                pass

        import threading
        threading.Thread(target=_do_drag, daemon=True).start()
        return json.dumps({"status": "ok"})


# ─────────────────────────────────────────────
# HTML / ICON PATHS
# ─────────────────────────────────────────────

def get_html_path():
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "itero_hotkeys.html")


def get_icon_path():
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "Reference", "iterologo2.ico")


def _versioned_html_path(html_path):
    """Same cache-busting trick as itero_toolbox.py's own copy, with its
    own filename prefix so the two apps' versioned copies (if ever run
    from the same source folder) never collide or clean up each other's."""
    try:
        import glob
        import hashlib
        base_dir = os.path.dirname(html_path)
        with open(html_path, "rb") as f:
            content = f.read()
        digest = hashlib.sha1(content).hexdigest()[:12]
        versioned = os.path.join(base_dir, f".itero_hotkeys_{digest}.html")
        if not os.path.exists(versioned):
            for stale in glob.glob(os.path.join(base_dir, ".itero_hotkeys_*.html")):
                try:
                    os.remove(stale)
                except OSError:
                    pass
            tmp = versioned + f".tmp{os.getpid()}"
            with open(tmp, "wb") as f:
                f.write(content)
            os.replace(tmp, versioned)
        return versioned
    except Exception:
        return html_path


# ─────────────────────────────────────────────
# WINDOW CHROME
# ─────────────────────────────────────────────

def _enable_context_menu():
    """See itero_toolbox.py's copy of this for the full explanation —
    re-enables WebView2's native right-click context menu, which pywebview
    otherwise suppresses whenever debug=False."""
    import time
    for attempt in range(5):
        try:
            from webview.platforms.winforms import BrowserView
            inst = BrowserView.instances.get(_window.uid)
            browser = getattr(inst, "browser", None)
            web_view = getattr(browser, "web_view", None)
            core = web_view.CoreWebView2 if web_view else None
            if core and web_view:
                def _apply():
                    core.Settings.AreDefaultContextMenusEnabled = True
                if web_view.InvokeRequired:
                    from System.Windows.Forms import MethodInvoker
                    web_view.Invoke(MethodInvoker(_apply))
                else:
                    _apply()
                return
        except Exception as e:
            print(f'[CTXMENU] attempt {attempt + 1} failed: {e}', flush=True)
        time.sleep(0.5)


def _set_window_icon(hwnd):
    try:
        import win32gui, win32con
        icon_path = get_icon_path()
        if not os.path.exists(icon_path):
            return
        flags = win32con.LR_LOADFROMFILE
        hicon_big   = win32gui.LoadImage(0, icon_path, win32con.IMAGE_ICON, 32, 32, flags)
        hicon_small = win32gui.LoadImage(0, icon_path, win32con.IMAGE_ICON, 16, 16, flags)
        win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, hicon_big)
        win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, hicon_small)
    except Exception:
        pass


def _strip_caption():
    """Remove native title bar; keep WS_THICKFRAME for resize."""
    import time
    time.sleep(0.6)
    _enable_context_menu()
    try:
        import ctypes
        import win32gui, win32con

        hwnd = win32gui.FindWindow(None, _window.title)
        if not hwnd:
            return

        _set_window_icon(hwnd)

        style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        win32gui.SetWindowLong(
            hwnd, win32con.GWL_STYLE,
            (style & ~win32con.WS_CAPTION) | win32con.WS_THICKFRAME,
        )

        try:
            DWMWA_CAPTION_COLOR = 35
            color = ctypes.c_int(0x00100b08)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(color), 4)
        except Exception:
            pass

        try:
            DWMWA_BORDER_COLOR = 34
            DWMWA_COLOR_NONE = ctypes.c_int(0xFFFFFFFE - 0x100000000)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_BORDER_COLOR, ctypes.byref(DWMWA_COLOR_NONE), 4)
        except Exception:
            pass

        win32gui.SetWindowPos(hwnd, None, 0, 0, 0, 0,
            win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_FRAMECHANGED)

        time.sleep(0.15)
        rect = win32gui.GetWindowRect(hwnd)
        x, y, r, b = rect
        w, h = r - x, b - y
        win32gui.MoveWindow(hwnd, x, y, w + 1, h, True)
        time.sleep(0.05)
        win32gui.MoveWindow(hwnd, x, y, w, h, True)

    except Exception:
        pass


# ─────────────────────────────────────────────
# SYSTEM TRAY
# ─────────────────────────────────────────────

_tray_icon = None


def _get_ui_control():
    try:
        from webview.platforms.winforms import BrowserView
        inst = BrowserView.instances.get(_window.uid) if _window else None
        browser = getattr(inst, "browser", None)
        return getattr(browser, "web_view", None)
    except Exception:
        return None


def _run_on_ui_thread(fn):
    import time
    for attempt in range(5):
        web_view = _get_ui_control()
        if web_view is not None:
            try:
                if web_view.InvokeRequired:
                    from System.Windows.Forms import MethodInvoker
                    web_view.Invoke(MethodInvoker(fn))
                else:
                    fn()
                return
            except Exception:
                pass
        time.sleep(0.5)
    fn()


def _show_tray_icon():
    def _build():
        global _tray_icon
        if _tray_icon is not None:
            _tray_icon.Visible = True
            return
        from webview.platforms.winforms import BrowserView  # noqa: F401 — CLR assembly load
        from System.Windows.Forms import NotifyIcon, ContextMenuStrip, ToolStripMenuItem
        from System.Drawing import Icon

        ni = NotifyIcon()
        try:
            icon_path = get_icon_path()
            if os.path.exists(icon_path):
                ni.Icon = Icon(icon_path)
        except Exception:
            pass
        ni.Text = "iTero Hotkeys — running"

        menu = ContextMenuStrip()
        open_item = ToolStripMenuItem("Open iTero Hotkeys")
        open_item.Click += lambda s, e: _tray_restore()
        exit_item = ToolStripMenuItem("Exit (stops hotkeys)")
        exit_item.Click += lambda s, e: _tray_exit()
        menu.Items.Add(open_item)
        menu.Items.Add(exit_item)
        ni.ContextMenuStrip = menu
        ni.DoubleClick += lambda s, e: _tray_restore()

        ni.Visible = True
        _tray_icon = ni

    _run_on_ui_thread(_build)


def _tray_restore():
    global _tray_icon
    try:
        if _window:
            _window.show()
            _window.restore()
    except Exception:
        pass
    try:
        if _tray_icon is not None:
            _tray_icon.Visible = False
    except Exception:
        pass


def _tray_exit():
    try:
        if _window:
            _window.destroy()
    except Exception:
        pass


def _dispose_tray_icon():
    global _tray_icon
    try:
        if _tray_icon is not None:
            _tray_icon.Visible = False
            _tray_icon.Dispose()
    except Exception:
        pass
    _tray_icon = None


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    html_path = get_html_path()
    if not os.path.exists(html_path):
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "iTero Hotkeys",
            f"UI file not found:\n{html_path}\n\n"
            "Make sure itero_hotkeys.html is in the same folder."
        )
        sys.exit(1)

    global _window
    api = HotkeysAPI()

    backend.start_hotkey_listener()

    serve_path = _versioned_html_path(html_path)

    import time
    backoff_schedule = [2, 4, 6, 10, 15]
    max_attempts = len(backoff_schedule) + 1
    load_failed = {"flag": False}

    for attempt in range(max_attempts):
        _window = webview.create_window(
            title="iTero Hotkeys" + (" [DEV]" if backend.IS_DEV else ""),
            url=Path(serve_path).as_uri(),
            js_api=api,
            width=380,
            height=560,
            min_size=(340, 420),
            resizable=True,
            text_select=False,
            background_color="#0d0f12",
        )

        load_failed["flag"] = False

        def _on_start():
            if not _window.events.loaded.wait(8):
                load_failed["flag"] = True
                try:
                    import win32gui, win32con
                    hwnd = win32gui.FindWindow(None, _window.title)
                    if hwnd:
                        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                except Exception:
                    pass
                return
            _strip_caption()

        webview.start(
            func=_on_start,
            gui="edgechromium",
            debug=False,
            private_mode=False,
            storage_path=os.path.join(os.environ.get("TEMP", "C:\\Temp"),
                                      "itero_hotkeys_cache" + backend.DEV_SUFFIX),
        )

        if not load_failed["flag"]:
            break
        if attempt < max_attempts - 1:
            print(f'[MAIN] Browser component busy, retrying ({attempt+1}/{max_attempts})...', flush=True)
            time.sleep(backoff_schedule[attempt])

    backend.stop_hotkey_listener()
    _dispose_tray_icon()

    if load_failed["flag"]:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "iTero Hotkeys",
            "Could not start the app's browser component — it's still busy from "
            "a previous run or being scanned by antivirus.\n\n"
            "Wait about a minute and try again."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
