"""Small Windows notification icon. Callbacks are delivered by Tk's message loop."""

import uuid

from language import tr


class Tray:
    def __init__(self, app, icon):
        self.app = app
        self.icon = icon
        self.hwnd = None
        self.visible = False
        self.class_name = "PyReader." + uuid.uuid4().hex

    def _init(self):
        import win32api
        import win32con as c
        import win32gui as gui

        self.gui = gui
        self.c = c
        self.instance = win32api.GetModuleHandle(None)
        cls = gui.WNDCLASS()
        cls.hInstance = self.instance
        cls.lpszClassName = self.class_name
        self.message = c.WM_USER + 27
        cls.lpfnWndProc = {
            self.message: self._callback,
            gui.RegisterWindowMessage("TaskbarCreated"): self._refresh,
        }
        gui.RegisterClass(cls)
        self.hwnd = gui.CreateWindow(
            self.class_name, "PyReader", 0, 0, 0, 0, 0, 0, 0, self.instance, None
        )
        self.image = gui.LoadImage(0, str(self.icon), c.IMAGE_ICON, 24, 24, c.LR_LOADFROMFILE)
        self.payload = (
            self.hwnd,
            1,
            gui.NIF_ICON | gui.NIF_MESSAGE | gui.NIF_TIP,
            self.message,
            self.image,
            "PyReader",
        )

    def _refresh(self, *_):
        if self.visible:
            try:
                self.gui.Shell_NotifyIcon(self.gui.NIM_ADD, self.payload)
            except Exception:
                self.app.after_idle(self.restore)
        return 0

    def _callback(self, h, m, w, l):
        g, c = self.gui, self.c
        if l in (c.WM_LBUTTONUP, c.WM_LBUTTONDBLCLK):
            self.app.after_idle(self.restore)
        elif l == c.WM_RBUTTONUP:
            menu = g.CreatePopupMenu()
            try:
                for i, title in enumerate(
                    (
                        tr("Show PyReader", "PyReader'ı göster"),
                        tr("Bot center", "Bot merkezi"),
                        tr("Quit", "Çıkış"),
                    ),
                    1,
                ):
                    g.AppendMenu(menu, c.MF_STRING, i, title)
                try:
                    g.SetForegroundWindow(h)
                except Exception:
                    pass
                x, y = g.GetCursorPos()
                choice = g.TrackPopupMenu(menu, c.TPM_RETURNCMD | c.TPM_RIGHTBUTTON, x, y, 0, h, None)
                if choice == 1:
                    self.app.after_idle(self.restore)
                if choice == 2:
                    self.app.after_idle(self._center)
                if choice == 3:
                    self.app.after_idle(self._quit)
            finally:
                g.DestroyMenu(menu)
        return 0

    def _center(self):
        self.restore()
        self.app.open_hub()

    def _quit(self):
        self.restore()
        self.app._on_close()

    def hide(self):
        try:
            if not self.hwnd:
                self._init()
            if not self.visible:
                self.gui.Shell_NotifyIcon(self.gui.NIM_ADD, self.payload)
            self.visible = True
            if self.app.hub and self.app.hub.winfo_exists():
                self.app.hub.withdraw()
            self.app.withdraw()
        except Exception:
            self.app.deiconify()
            self.app._show_toast(
                tr("Notification area unavailable.", "Bildirim alanı kullanılamıyor."), level="warning"
            )

    def alert(self):
        if self.visible:
            g = self.gui
            try:
                g.Shell_NotifyIcon(
                    g.NIM_MODIFY,
                    (
                        self.hwnd,
                        1,
                        g.NIF_INFO,
                        0,
                        0,
                        "",
                        tr("New alert in the bot center.", "Bot merkezinde yeni uyarı var."),
                        4500,
                        "PyReader",
                        2,
                    ),
                )
            except Exception:
                pass

    def restore(self):
        if self.visible:
            try:
                self.gui.Shell_NotifyIcon(self.gui.NIM_DELETE, (self.hwnd, 1))
            except Exception:
                pass
        self.visible = False
        self.app.deiconify()
        self.app.lift()

    def close(self):
        if self.hwnd:
            g = self.gui
            if self.visible:
                g.Shell_NotifyIcon(g.NIM_DELETE, (self.hwnd, 1))
            g.DestroyWindow(self.hwnd)
            g.DestroyIcon(self.image)
            g.UnregisterClass(self.class_name, self.instance)
            self.hwnd = None
            self.visible = False
