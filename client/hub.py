"""Profile editor, live terminal and history viewer. UI work stays on Tk's thread."""

from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from fleet import Profile, path_key
from language import tr

BG = "#0a101c"
PANEL = "#111a29"
INSET = "#17253a"
BORDER = "#283952"
INK = "#edf4ff"
SOFT = "#a0b3cd"
ACCENT = "#3876ed"
GREEN = "#65e3b3"
RED = "#ff96a2"
VIOLET = "#bfabff"


def font(n=13, b=False):
    return ctk.CTkFont("Segoe UI", n, "bold" if b else "normal")


def label(parent, txt, n=13, b=False, color=INK, **kw):
    return ctk.CTkLabel(parent, text=txt, font=font(n, b), text_color=color, anchor="w", **kw)


def button(parent, txt, cmd, width=96, primary=False, danger=False):
    return ctk.CTkButton(
        parent,
        text=txt,
        command=cmd,
        font=font(12, True),
        height=33,
        width=width,
        corner_radius=8,
        fg_color="#38202e" if danger else ACCENT if primary else INSET,
        hover_color="#523047" if danger else "#4683fd" if primary else "#223655",
        text_color=RED if danger else INK,
        text_color_disabled="#a5bcdf",
    )


def stamp(when):
    return (
        datetime.fromtimestamp(when).strftime("%d.%m %H:%M:%S") if when else tr("None yet", "Henüz yok")
    )


class Tabs(ctk.CTkTabview):
    # The delayed CTk cleanup can run after a second selection. Keep the active pane.
    def _grid_forget_all_tabs(self, exclude_name=None):
        super()._grid_forget_all_tabs(self.get() if exclude_name is not None else None)


class Hub(ctk.CTkToplevel):
    def __init__(self, app, record=None):
        super().__init__(app)
        self.app = app
        self.fleet = app.fleet
        self.configure(fg_color=BG)
        self.title(tr("PyReader · Bot center", "PyReader · Bot merkezi"))
        self.iconbitmap(str(app.art / "PyReader.ico"))
        self.minsize(830, 555)
        scale = self._get_window_scaling()
        self.geometry(f"990x{min(740, max(555, int(self.winfo_screenheight() / scale) - 104))}")
        self.protocol("WM_DELETE_WINDOW", self.withdraw)
        self.bind("<Escape>", lambda e: self.withdraw())
        self.uid = None
        self.active = None
        self.new = False
        self.fields = {}
        self.buttons = {}
        self.signed = None
        self.last_lines = None
        self.last_alerts = None
        self.last_history = None
        self.points = []
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)
        title = ctk.CTkFrame(self, fg_color="transparent")
        title.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(14, 10))
        label(title, tr("Bot center", "Bot merkezi"), 23, True).pack(side="left")
        self.notice = label(title, "", 12, False, GREEN, wraplength=415)
        self.notice.pack(side="left", padx=18)
        button(
            title, tr("+  New profile", "+  Yeni profil"), lambda: self.choose(new=True), 126, True
        ).pack(side="right")
        self.left = ctk.CTkScrollableFrame(
            self, width=195, corner_radius=12, fg_color=PANEL, scrollbar_button_color=BORDER
        )
        self.left.grid(row=1, column=0, sticky="nsew", padx=(18, 6), pady=(0, 16))
        right = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=13, border_width=1, border_color=BORDER)
        right.grid(row=1, column=1, sticky="nsew", padx=(6, 18), pady=(0, 16))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        self.summary = ctk.CTkFrame(right, fg_color="transparent")
        self.summary.grid(row=0, column=0, padx=18, pady=(15, 0), sticky="ew")
        self.heading = label(self.summary, "", 18, True, wraplength=290)
        self.heading.grid(row=0, column=0, sticky="w")
        self.summary.grid_columnconfigure(0, weight=1)
        self.actions = {}
        for i, (text, op) in enumerate(
            (
                (tr("Start", "Başlat"), "start"),
                (tr("Restart", "Yeniden başlat"), "restart"),
                (tr("Stop", "Durdur"), "stop"),
            ),
            1,
        ):
            btn = button(
                self.summary,
                text,
                lambda action=op: self.run(action),
                108 if i == 2 else 77,
                op == "start",
                op == "stop",
            )
            btn.grid(row=0, column=i, padx=(4, 0))
            self.actions[op] = btn
        self.status = label(self.summary, "", 12, False, SOFT, wraplength=522, justify="left")
        self.status.grid(row=1, column=0, columnspan=4, sticky="w")
        self.tabs = Tabs(
            right,
            fg_color=PANEL,
            segmented_button_fg_color=INSET,
            segmented_button_unselected_color=INSET,
            segmented_button_selected_color=ACCENT,
            segmented_button_selected_hover_color="#467ff3",
            text_color=INK,
            command=self.tab_changed,
        )
        self.tabs.grid(row=1, column=0, padx=8, pady=(0, 6), sticky="nsew")
        for text in (
            tr("Profile", "Profil"),
            tr("Console", "Konsol"),
            tr("History", "Geçmiş"),
            tr("Alerts", "Uyarılar"),
        ):
            self.tabs.add(text)
        self.form()
        self.terminal()
        self.charts()
        self.alert_view()
        self.choose(record=record)
        self.after(200, self.update_view)

    def message(self, text, kind="success"):
        self.notice.configure(text=text[:132], text_color=GREEN if kind in ("info", "success") else RED)

    def form(self):
        tab = self.tabs.tab(tr("Profile", "Profil"))
        footer = ctk.CTkFrame(tab, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=12, pady=(8, 6))
        self.delete_btn = button(
            footer, tr("Delete profile", "Profili sil"), self.remove, 88, danger=True
        )
        self.delete_btn.pack(side="left")
        button(footer, tr("Save", "Kaydet"), self.save, 115, True).pack(side="right")
        box = ctk.CTkScrollableFrame(tab, fg_color=PANEL, scrollbar_button_color=BORDER)
        box.pack(fill="both", expand=True)
        self.form_box = box

        def row():
            r = ctk.CTkFrame(box, fg_color="transparent")
            r.pack(fill="x", padx=5, pady=(0, 6))
            return r

        def field(r, key, title, hint="", picker=None, weight=1):
            group = ctk.CTkFrame(r, fg_color="transparent", width=1)
            group.pack(side="left", expand=True, fill="x", padx=4)
            label(group, title, 12, True, SOFT, height=22).pack(anchor="w")
            if picker:
                button(group, tr("Browse", "Gözat"), lambda: self.browse(key, picker), 70).pack(
                    side="right", padx=(6, 0)
                )
            entry = ctk.CTkEntry(
                group,
                width=125 * weight,
                height=33,
                font=font(13),
                text_color=INK,
                fg_color=INSET,
                border_width=1,
                border_color=BORDER,
                placeholder_text=hint,
            )
            entry.pack(side="left", fill="x", expand=True)
            self.fields[key] = entry

        r = row()
        field(r, "name", tr("Bot name", "Bot adı"), tr("e.g. Inventory", "Örn. Envanter"))
        field(r, "group", tr("Project group", "Proje grubu"), tr("General", "Genel"))
        field(
            row(),
            "script",
            tr("Python script", "Python betiği"),
            tr("Select a .py or .pyw file", "Bir .py veya .pyw seçin"),
            "script",
        )
        field(
            row(),
            "python",
            tr("Python interpreter", "Python yorumlayıcısı"),
            tr("Detect project environment", "Proje ortamını otomatik bul"),
            "exe",
        )
        field(
            row(),
            "cwd",
            tr("Working directory", "Çalışma klasörü"),
            tr("Script directory", "Betiğin bulunduğu klasör"),
            "dir",
        )
        r = row()
        field(r, "cpu", tr("CPU limit (%)", "CPU sınırı (%)"), "0")
        field(r, "ram", tr("RAM limit (MB)", "RAM sınırı (MB)"), "0")
        field(r, "timeout", tr("Heartbeat timeout (s)", "Sinyal süresi (sn)"), "0")
        label(
            box,
            tr(
                "0 disables a check. Resource alerts require two consecutive readings.",
                "0 denetimi kapatır. Kaynak uyarısı için iki ardışık ölçüm gerekir.",
            ),
            11,
            False,
            SOFT,
            height=18,
        ).pack(anchor="w", padx=10)
        field(
            row(),
            "pulse",
            tr("Last successful run file", "Son başarılı işlemi gösteren dosya"),
            tr("Optional · monitors last modified time", "İsteğe bağlı · değişiklik zamanı izlenir"),
            "pulse",
        )
        label(
            box,
            tr(
                "The bot can print PYREADER_OK after every successful cycle.",
                "Başarı sinyali için bot her başarılı çevrimde PYREADER_OK yazabilir.",
            ),
            11,
            False,
            SOFT,
            height=18,
        ).pack(anchor="w", padx=10)
        self.restart = tk.BooleanVar()
        self.recover = tk.BooleanVar()
        for title, var in (
            (
                tr(
                    "Restart on error · up to 3 attempts in 10 minutes",
                    "Hata koduyla kapanırsa yeniden başlat · 10 dakikada en çok 3 deneme",
                ),
                self.restart,
            ),
            (
                tr(
                    "Restart if a previously active heartbeat stops",
                    "Başarı sinyali başladıktan sonra kesilirse yeniden başlat",
                ),
                self.recover,
            ),
        ):
            ctk.CTkCheckBox(
                box,
                text=title,
                variable=var,
                font=font(12),
                text_color=INK,
                fg_color=ACCENT,
                checkbox_width=18,
                checkbox_height=18,
            ).pack(anchor="w", padx=10, pady=4)
        r = row()
        field(r, "start", tr("Daily start", "Her gün başlat"), "09:00")
        field(r, "stop", tr("Daily stop", "Her gün durdur"), "18:00")
        label(
            box,
            tr(
                "Leave times blank to disable. Schedules use local time. Keep PyReader running.\nDisable schedules and recovery if another manager controls this bot.",
                "Boş saatler devre dışıdır. Planlar yerel saati kullanır. PyReader açık kalmalıdır.\nBir başka yöneticinin denetlediği botta saatleri ve kurtarmayı kapalı bırakın.",
            ),
            12,
            False,
            SOFT,
            justify="left",
            wraplength=485,
        ).pack(anchor="w", padx=10, pady=6)

    def browse(self, key, kind):
        if key == "script" and self.uid:
            self.message(
                tr(
                    "Add a new profile for a different script.",
                    "Farklı bir betik için yeni profil ekleyin.",
                ),
                "warning",
            )
            return
        if kind == "dir":
            path = filedialog.askdirectory(parent=self)
        else:
            patterns = {"script": "*.py *.pyw", "exe": "*.exe", "pulse": "*.*"}
            path = filedialog.askopenfilename(
                parent=self, filetypes=[(tr("File", "Dosya"), patterns[kind])]
            )
        if path:
            self.fill(key, path)
            if kind == "script" and not self.fields["name"].get():
                self.fill("name", Path(path).stem)

    def fill(self, key, value):
        e = self.fields[key]
        e.delete(0, "end")
        if value != "":
            e.insert(0, str(value))
        else:
            e.configure(placeholder_text=e.cget("placeholder_text"))

    def choose(self, uid=None, record=None, new=False):
        if record and record.script_path:
            p = self.fleet.index.get(path_key(record.script_path))
            uid = p.uid if p else None
            new = p is None
        self.uid = uid
        self.new = new
        active = self.fleet.profiles.get(uid)
        self.active = active
        self.signed = None
        self.last_lines = self.last_history = None
        self.points = []
        self.plot()
        self.notice.configure(text="")
        self.fields["script"].configure(state="normal")
        for key in self.fields:
            self.fill(key, getattr(active, key, ""))
        if not active:
            self.fill("group", tr("General", "Genel"))
            if record and record.script_path:
                self.fill("script", record.script_path)
                self.fill("name", Path(record.script_path).stem)
                self.fill("python", record.exe)
                self.fill("cwd", record.cwd)
        else:
            self.fields["script"].configure(state="disabled")
        self.restart.set(active.restart if active else False)
        self.recover.set(active.recover_stall if active else False)
        self.delete_btn.configure(state="normal" if active else "disabled")
        self.tabs.set(tr("Profile", "Profil") if active or new else tr("History", "Geçmiş"))
        self.form_box._parent_canvas.yview_moveto(0)
        self.sync()

    def save(self):
        try:
            data = {k: e.get().strip() for k, e in self.fields.items()}
            if not data["script"]:
                raise ValueError(tr("Select a Python script.", "Python betiği seçin."))
            for key in ("script", "python", "cwd", "pulse"):
                if data[key]:
                    data[key] = str(Path(data[key]).absolute())
            data["group"] = data["group"] or tr("General", "Genel")
            data["name"] = data["name"] or Path(data["script"]).stem
            try:
                data["cpu"] = float((data["cpu"] or "0").replace(",", "."))
                for key in ("timeout", "ram"):
                    data[key] = int(data[key] or 0)
            except ValueError:
                raise ValueError(
                    tr(
                        "Enter numbers for CPU, RAM and timeout.",
                        "CPU, RAM ve sinyal süresine sayı yazın.",
                    )
                )
            if self.uid:
                data["uid"] = self.uid
            p = Profile(**data, restart=self.restart.get(), recover_stall=self.recover.get())
            p.validate(files=False)
            if (p.restart or p.start or p.stop) and p != self.active:
                if not messagebox.askokcancel(
                    tr("Enable automation", "Otomasyonu etkinleştir"),
                    tr(
                        "Automation will run for this script. Another manager could conflict with it. Save anyway?",
                        "Bu betik için otomatik işlem yapılacak. Başka bir yönetici aynı betiği çalıştırıyorsa çakışma olabilir. Kaydetmek istiyor musunuz?",
                    ),
                    parent=self,
                ):
                    return
            self.app.fleet_action("save", p)
        except ValueError as exc:
            self.message(str(exc), "warning")

    def remove(self):
        if self.uid and messagebox.askyesno(
            tr("Remove profile", "Profili kaldır"),
            tr(
                "Delete the profile and history? The script will be kept.",
                "Profil ve ölçüm geçmişi silinsin mi? Betik dosyası korunur.",
            ),
            parent=self,
        ):
            self.app.fleet_action("remove", self.uid)

    def run(self, action):
        if not self.uid:
            return
        if action != "start" and not messagebox.askyesno(
            tr("Bot management", "Bot yönetimi"),
            tr(
                "The bot and its child processes will stop. Continue?",
                "Bot ve ona bağlı alt süreçler durdurulacak. Devam edilsin mi?",
            ),
            parent=self,
        ):
            return
        self.app.fleet_action(action, self.uid)

    def textbox(self, tab):
        box = ctk.CTkTextbox(
            tab,
            fg_color=BG,
            text_color=INK,
            corner_radius=9,
            font=ctk.CTkFont("Consolas", 12),
            wrap="word",
            border_width=1,
            border_color=BORDER,
        )
        box.pack(fill="both", expand=True, padx=10, pady=5)
        box.configure(state="disabled")
        return box

    def terminal(self):
        tab = self.tabs.tab(tr("Console", "Konsol"))
        label(
            tab,
            tr(
                "Last 300 lines from bots started here during this session · held in memory",
                "Bu oturumda merkezden başlatılan botun son 300 satırı · bellekte tutulur",
            ),
            12,
            False,
            SOFT,
        ).pack(anchor="w", padx=12)
        r = ctk.CTkFrame(tab, fg_color="transparent")
        r.pack(side="bottom", fill="x", padx=10, pady=6)
        self.channel = ctk.CTkSegmentedButton(
            r,
            values=[tr("All", "Tümü"), tr("Output", "Çıktı"), tr("Errors", "Hatalar")],
            selected_color=ACCENT,
        )
        self.channel.set(tr("All", "Tümü"))
        self.channel.pack(side="left")
        self.freeze = tk.BooleanVar()
        ctk.CTkCheckBox(
            r,
            text=tr("Freeze", "Dondur"),
            variable=self.freeze,
            checkbox_width=18,
            checkbox_height=18,
            width=82,
            font=font(12),
        ).pack(side="left", padx=10)
        button(r, tr("Clear", "Temizle"), self.clear_console, 78).pack(side="right")
        self.output = self.textbox(tab)
        self.output.tag_config("ERR", foreground=RED)
        self.output.tag_config("SYS", foreground="#83b5ff")

    def clear_console(self):
        if self.uid in self.fleet.live:
            self.fleet.live[self.uid].lines.clear()
        self.last_lines = None
        self.app._set_textbox(self.output, "")

    def refresh_console(self):
        rt = self.fleet.live.get(self.uid)
        if self.freeze.get() and self.last_lines and self.last_lines[2] == self.channel.get():
            return
        key = (self.uid, rt.seq if rt else 0, self.channel.get())
        if key == self.last_lines:
            return
        self.last_lines = key
        allowed = {
            tr("All", "Tümü"): {"SYS", "OUT", "ERR"},
            tr("Output", "Çıktı"): {"OUT"},
            tr("Errors", "Hatalar"): {"ERR"},
        }[self.channel.get()]
        rows = [r for r in rt.lines.copy() if r[2] in allowed] if rt else []
        box = self.output
        box.configure(state="normal")
        box.delete("1.0", "end")
        if not rows:
            box.insert(
                "end",
                tr(
                    "No matching entries. Select a profile and start it here to see live output.",
                    "Bu filtrede kayıt yok. Canlı çıktı için bir profil seçip merkezden başlatın.",
                ),
            )
        for _, t, tag, text in rows:
            box.insert("end", f"{t}  {tag:<3}  {text}\n", tag)
        box.see("end")
        box.configure(state="disabled")

    def alert_view(self):
        tab = self.tabs.tab(tr("Alerts", "Uyarılar"))
        label(
            tab, tr("All profiles · newest first", "Tüm profiller · en yeni olay üstte"), 12, False, SOFT
        ).pack(anchor="w", padx=12)
        self.alerts = self.textbox(tab)

    def charts(self):
        tab = self.tabs.tab(tr("History", "Geçmiş"))
        head = ctk.CTkFrame(tab, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=7)
        self.range = ctk.CTkSegmentedButton(
            head,
            fg_color=INSET,
            unselected_color=INSET,
            values=[tr("1 hour", "1 saat"), tr("6 hours", "6 saat"), tr("24 hours", "24 saat")],
            selected_color=ACCENT,
            command=lambda _: self.tab_changed(),
        )
        self.range.set(tr("1 hour", "1 saat"))
        self.range.pack(side="left")
        button(head, tr("Clear history", "Geçmişi sil"), self.clear_graph, 100).pack(side="right")
        self.caption = label(tab, "", 12, False, SOFT)
        self.caption.pack(anchor="w", padx=12)
        self.graph = tk.Canvas(tab, bg=BG, bd=0, highlightthickness=0, height=100, width=100)
        self.graph.pack(fill="both", expand=True, padx=10, pady=(8, 12))
        self.graph.bind("<Configure>", lambda e: self.plot())

    def clear_graph(self):
        if messagebox.askyesno(
            tr("Clear history", "Geçmişi sil"),
            tr("Delete measurements for the selected series?", "Seçili serinin ölçümleri silinsin mi?"),
            parent=self,
        ):
            self.app.fleet_action("clear_history", self.uid or "all")

    def plot(self):
        canvas = self.graph
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 100 or h < 100:
            return
        q = self._get_window_scaling()
        data = self.points
        mins = int(self.range.get().split()[0]) * 60
        end = int(time.time() // 60)
        start = end - mins
        left, right = round(18 * q), w - round(18 * q)

        def text(x, y, s, anchor="w", color=SOFT, bold=False):
            canvas.create_text(
                x,
                y,
                text=s,
                anchor=anchor,
                fill=color,
                font=("Segoe UI", -round(12 * q), "bold" if bold else "normal"),
            )

        for idx, title, unit, color in (
            (1, tr("CPU", "İşlemci"), "%", "#52e3dd"),
            (2, tr("Memory", "Bellek"), " MB", VIOLET),
        ):
            row = (h - 28 * q) / 2
            y = (idx - 1) * row + 16 * q
            top = y + 22 * q
            bottom = idx * row - 7 * q
            values = [pt[idx] for pt in data]
            peak = max(values, default=0)
            floor = min(values) * 0.94 if idx == 2 and values else 0
            scale = max(1, (peak - floor) * 1.13)
            text(left, y, title, color=color, bold=True)
            if values:
                text(
                    right,
                    y,
                    f"Min {min(values):.1f}{tr('    Avg. ', '    Ort. ')}{sum(values) / len(values):.1f}{tr('    Max ', '    Maks. ')}{peak:.1f}{tr('    Last ', '    Son ')}{values[-1]:.1f}{unit}",
                    "e",
                    color,
                    True,
                )
            for r in range(4):
                z = top + (bottom - top) * r / 3
                canvas.create_line(left, z, right, z, fill=BORDER, dash=(2, 4))
            prev = None
            for t, cpu, ram in data:
                x = left + (right - left) * (t - start) / mins
                z = bottom - (bottom - top) * ((cpu if idx == 1 else ram) - floor) / scale
                if prev and t - prev[0] == 1:
                    canvas.create_line(prev[1], prev[2], x, z, fill=color, width=2)
                else:
                    canvas.create_oval(x - 2, z - 2, x + 2, z + 2, fill=color, outline="")
                prev = t, x, z
            if prev:
                canvas.create_oval(x - 3, z - 3, x + 3, z + 3, fill=color, outline="")
            if not values:
                text(w / 2, (top + bottom) / 2, tr("No samples yet", "Henüz ölçüm yok"), "center")
        for k in range(5):
            t = start + mins * k / 4
            text(
                left + (right - left) * k / 4,
                h - 15 * q,
                datetime.fromtimestamp(t * 60).strftime("%H:%M"),
                "w" if k == 0 else "e" if k == 4 else "center",
            )

    def tab_changed(self):
        self.last_history = None
        self.sync()

    def sync(self):
        profiles = tuple(self.fleet.profiles.values())
        if getattr(self, "_profile_list", None) != profiles:
            self._profile_list = profiles
            self.signed = None
            self.buttons.clear()
            for child in self.left.winfo_children():
                child.destroy()
            label(self.left, tr("RESOURCES", "KAYNAKLAR"), 11, True, SOFT).pack(
                anchor="w", padx=8, pady=(8, 2)
            )
            self.buttons[None] = button(self.left, tr("All processes", "Tüm süreçler"), self.choose, 150)
            self.buttons[None].pack(fill="x", padx=5, pady=4)
            group = None
            for p in sorted(profiles, key=lambda v: (v.group.casefold(), v.name.casefold())):
                if p.group != group:
                    group = p.group
                    label(self.left, group, 12, True, SOFT, wraplength=165).pack(
                        anchor="w", padx=8, pady=(7, 0)
                    )
                btn = button(self.left, p.name[:22], lambda uid=p.uid: self.choose(uid), 140)
                btn.pack(fill="x", padx=5, pady=3)
                self.buttons[p.uid] = btn
        if self.signed != (self.uid, self.new):
            self.signed = (self.uid, self.new)
            for uid, btn in self.buttons.items():
                active = uid == self.uid and not self.new
                btn.configure(
                    fg_color=ACCENT if active else INSET, hover_color="#4683fd" if active else "#223655"
                )
        status, last, retry, pid, external, stale, alarms = self.fleet.state.get(
            self.uid, ("", 0, 0, 0, 0, False, ())
        )
        live = self.fleet.profiles.get(self.uid)
        self.heading.configure(
            text=live.name
            if live
            else tr("New profile", "Yeni profil")
            if self.new
            else tr("All processes", "Tüm süreçler")
        )
        if live:
            tag = (
                f"PID {pid}"
                if pid
                else f"{tr('External · PID ', 'Harici · PID ')}{external}"
                if external
                else tr("Local profile", "Yerel profil")
            )
            detail = (
                f"{status}   ·   {tag}{tr('   ·   Last success ', '   ·   Son başarı ')}{stamp(last)}"
            )
            if retry:
                detail += f"   ·   {max(0, int(retry - time.time()))}{tr(' s', ' sn')}"
            if alarms:
                detail += "   ·   " + ", ".join(alarms)
        else:
            detail = tr(
                "Add a profile to enable monitoring, console output and scheduling.",
                "Profil ekleyerek izleme, konsol ve zamanlamayı açın.",
            )
        self.status.configure(
            text=detail,
            text_color=RED
            if stale or alarms or status in (tr("Crashed", "Çöktü"), tr("Retry limit", "Deneme sınırı"))
            else GREEN
            if pid
            else SOFT,
        )
        for action, btn in self.actions.items():
            ok = bool(live) and (
                not (pid or external or retry)
                if action == "start"
                else pid or (action == "stop" and retry)
            )
            mode = "normal" if ok else "disabled"
            if btn.cget("state") != mode:
                btn.configure(state=mode)
                if action == "start":
                    btn.configure(fg_color=ACCENT if ok else INSET)
        tab = self.tabs.get()
        if tab == tr("Console", "Konsol"):
            self.refresh_console()
        if tab == tr("Alerts", "Uyarılar"):
            rows = tuple(self.app.notices)
            if rows != self.last_alerts:
                self.last_alerts = rows
                self.app._set_textbox(
                    self.alerts, "\n\n".join(rows) or tr("No alerts yet.", "Henüz uyarı yok.")
                )
        if tab == tr("History", "Geçmiş"):
            key = (self.uid or "all", int(self.range.get().split()[0]) * 60, int(time.time() // 10))
            if self.last_history != key:
                self.last_history = key
                self.app.fleet_action("read_history", key)

    def update_view(self):
        if self.app._closing:
            return
        try:
            if self.winfo_viewable():
                self.sync()
        finally:
            self.after(650, self.update_view)
