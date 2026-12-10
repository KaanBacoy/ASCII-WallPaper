"""
ASCII Wallpaper - kontrol paneli
Duvar kagidini baslatir/durdurur, sahneyi (Goz / Kedi) secer, renkleri ve ayarlari degistirir.
Degisiklikler calisan duvar kagidina aninda uygulanir.

Calistirma:  pythonw eye_gui.py   (ya da python eye_gui.py)
"""

import json
import os
import signal
import subprocess
import sys
import time
import tkinter as tk
import winreg
from tkinter import colorchooser

import ascii_eye as ae

# ---------------------------------------------------------------- tema
BG = "#0c0c0e"
CARD = "#151518"
CARD_EDGE = "#24242a"
TEXT = "#e9e9ec"
MUTED = "#8b8b95"
ACCENT = "#e6141e"
GREEN = "#38d36a"
AMBER = "#f0b429"
BTN = "#1f1f24"
BTN_HOVER = "#2a2a31"
MONO = ("Consolas", 10)
UI = ("Segoe UI", 10)
UI_B = ("Segoe UI Semibold", 10)
SMALL = ("Segoe UI", 9)

SCENES = {
    "eye": {"name": "Göz", "accent": "#e6141e"},
    "cat": {"name": "Kedi", "accent": "#ff6fb5"},
}

EYE_PRESETS = {
    "Kızıl":      {"iris": "#e6141e", "sclera": "#d7cdcd", "background": "#96121a", "blood": "#c80a12"},
    "Buz Mavisi": {"iris": "#1e9bff", "sclera": "#d0dcff", "background": "#0f3c78", "blood": "#3c78ff"},
    "Zehir":      {"iris": "#32ff46", "sclera": "#c8f0c8", "background": "#0f6414", "blood": "#1ec828"},
    "Mor":        {"iris": "#b432ff", "sclera": "#e1d2f0", "background": "#460f78", "blood": "#a01ee6"},
    "Altın":      {"iris": "#ffb414", "sclera": "#f0e6c8", "background": "#644105", "blood": "#e6820a"},
}
CAT_PRESETS = {
    "Gri tekir":  {"cat_fur": "#a0a0aa", "cat_eyes": "#3cdc5a", "cat_bow": "#e61e32"},
    "Turuncu":    {"cat_fur": "#e8913a", "cat_eyes": "#5ac8ff", "cat_bow": "#2a9d4a"},
    "Kara kedi":  {"cat_fur": "#3a3a44", "cat_eyes": "#ffd23c", "cat_bow": "#e61e32"},
    "Kar beyazı": {"cat_fur": "#e6e6ee", "cat_eyes": "#4aa0ff", "cat_bow": "#ff5aa5"},
}
EYE_COLORS = [("iris", "İris"), ("sclera", "Göz akı"), ("background", "Arka plan"), ("blood", "Damar / kan")]
CAT_COLORS = [("cat_fur", "Tüy"), ("cat_eyes", "Gözler"), ("cat_bow", "Papyon")]

PERF_MODES = [
    ("off", "Kapalı", "Animasyon her zaman oynar."),
    ("covered", "Akıllı", "Masaüstü görünmediğinde durur (tam ekran oyun/video, büyütülmüş ya da yan yana pencereler)."),
    ("focus", "Maksimum tasarruf", "Sadece masaüstüne bakarken oynar; başka pencere seçilince durur."),
]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "ASCIIWallpaper"


def startup_command():
    return subprocess.list2cmdline(ae.wallpaper_command())


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_startup(enabled):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


def read_status():
    try:
        with open(ae.STATUS_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    if st.get("state") in ("running", "paused") and time.time() - st.get("time", 0) < 3.5:
        return st
    return None


def has_audio_lib():
    try:
        import pyaudiowpatch  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- widgetlar
class Card(tk.Frame):
    def __init__(self, master, title):
        super().__init__(master, bg=CARD, highlightbackground=CARD_EDGE, highlightthickness=1)
        tk.Label(self, text=title.upper(), bg=CARD, fg=ACCENT, font=("Consolas", 10, "bold"),
                 anchor="w").pack(fill="x", padx=14, pady=(12, 6))
        self.body = tk.Frame(self, bg=CARD)
        self.body.pack(fill="both", expand=True, padx=14, pady=(0, 12))


class FlatButton(tk.Label):
    def __init__(self, master, text, command, primary=False, width=None, bg=BTN):
        self.primary = primary
        self.command = command
        self.base_bg = bg
        super().__init__(master, text=text, font=UI_B, cursor="hand2", padx=14, pady=6, width=width)
        self._paint(False)
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<Button-1>", lambda e: self.command())

    def _paint(self, hover):
        if self.primary:
            self.config(bg="#ff2a35" if hover else ACCENT, fg="white")
        else:
            self.config(bg=BTN_HOVER if hover else self.base_bg, fg=TEXT)

    def set_primary(self, primary):
        self.primary = primary
        self._paint(False)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ASCII Wallpaper — Kontrol Paneli")
        self.configure(bg=BG)
        self.resizable(False, False)
        ico = os.path.join(getattr(sys, "_MEIPASS", ae.APP_DIR), "icon.ico")
        if os.path.exists(ico):
            try:
                self.iconbitmap(default=ico)
            except tk.TclError:
                pass
        self.cfg = ae.load_settings()
        self._save_job = None
        self.vars = {}
        self.swatches = {}
        self.pending = None  # "start" / "stop" isteginin zamani

        self._build_header()
        cols = tk.Frame(self, bg=BG)
        cols.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        self.left = tk.Frame(cols, bg=BG, width=420)
        right = tk.Frame(cols, bg=BG)
        self.left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self._build_behavior(right)
        self._build_perf(right)
        self._build_scene_panel()
        self._build_footer()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.poll_status)
        self._dark_titlebar()

    def _dark_titlebar(self):
        """Windows 10/11 koyu baslik cubugu."""
        try:
            import ctypes
            self.update_idletasks()
            hwnd = ctypes.c_void_p(int(self.wm_frame(), 16))
            val = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

    # ---------------- ust kisim
    def _build_header(self):
        h = tk.Frame(self, bg=BG)
        h.pack(fill="x", padx=18, pady=(16, 12))
        title = tk.Frame(h, bg=BG)
        title.pack(side="left")
        tk.Label(title, text="ASCII WALLPAPER", bg=BG, fg=ACCENT, font=("Consolas", 22, "bold")).pack(anchor="w")
        tk.Label(title, text="interaktif canlı duvar kağıtları", bg=BG, fg=MUTED, font=MONO).pack(anchor="w")

        # sahne secici
        seg = tk.Frame(title, bg=BTN)
        seg.pack(anchor="w", pady=(10, 0))
        self.scene_btns = {}
        for key, sc in SCENES.items():
            b = tk.Label(seg, text=sc["name"], font=UI_B, padx=18, pady=5, cursor="hand2")
            b.pack(side="left", padx=2, pady=2)
            b.bind("<Button-1>", lambda e, k=key: self.set_scene(k))
            self.scene_btns[key] = b
        self._paint_scene_btns()

        right = tk.Frame(h, bg=BG)
        right.pack(side="right", anchor="n")
        st = tk.Frame(right, bg=BG)
        st.pack(anchor="e", pady=(0, 6))
        self.dot = tk.Label(st, text="●", bg=BG, fg=MUTED, font=("Segoe UI", 12))
        self.dot.pack(side="left")
        self.status_lbl = tk.Label(st, text="Kapalı", bg=BG, fg=MUTED, font=UI)
        self.status_lbl.pack(side="left", padx=(4, 0))
        btns = tk.Frame(right, bg=BG)
        btns.pack(anchor="e")
        FlatButton(btns, "Önizle", self.preview).pack(side="left", padx=(0, 8))
        self.run_btn = FlatButton(btns, "Başlat", self.toggle_run, primary=True, width=8)
        self.run_btn.pack(side="left")

    def _paint_scene_btns(self):
        for key, b in self.scene_btns.items():
            on = self.cfg["scene"] == key
            b.config(bg=SCENES[key]["accent"] if on else BTN, fg="white" if on else MUTED)

    def set_scene(self, key):
        if self.cfg["scene"] == key:
            return
        self.cfg["scene"] = key
        self._paint_scene_btns()
        self._build_scene_panel()
        self.changed()

    # ---------------- sahneye ozel sol panel
    def _build_scene_panel(self):
        for w in self.left.winfo_children():
            w.destroy()
        for k in list(self.vars):
            if k not in self.shared_keys:
                del self.vars[k]
        self.swatches = {}
        if self.cfg["scene"] == "cat":
            self._colors_card(self.left, "Kedi renkleri", CAT_PRESETS, CAT_COLORS)
            card = Card(self.left, "Sahne")
            card.pack(fill="x")
            self._slider(card.body, "cat_font_size", "Karakter boyutu", 7, 16, 1,
                         hint="küçük = daha detaylı ama daha ağır")
            row = tk.Frame(card.body, bg=CARD)
            row.pack(fill="x", pady=(4, 6))
            tk.Label(row, text="Yazı", bg=CARD, fg=TEXT, font=UI, width=8, anchor="w").pack(side="left")
            v = tk.StringVar(value=self.cfg["cat_text"])
            self.vars["cat_text"] = v
            e = tk.Entry(row, textvariable=v, bg=BTN, fg=TEXT, insertbackground=TEXT, relief="flat",
                         font=UI, highlightthickness=1, highlightbackground=CARD_EDGE, highlightcolor=ACCENT)
            e.pack(side="left", fill="x", expand=True, ipady=3)
            v.trace_add("write", lambda *_: self.changed())
            self._check(card.body, "snow", "Pencerede kar yağışı")
            self._check(card.body, "tree_lights", "Yılbaşı ışıkları")
            self._check(card.body, "meow_sound", "Miyav sesi (açılışta 'merhaba' der)")
            tk.Label(card.body, text="Tıkla: zıplar · Tekrar tıkla: miyavlar · İmleci başında beklet: mırlar + kalpler",
                     bg=CARD, fg=MUTED, font=SMALL, anchor="w", wraplength=380, justify="left").pack(fill="x", pady=(6, 0))
        else:
            self._colors_card(self.left, "Renk teması", EYE_PRESETS, EYE_COLORS)
            card = Card(self.left, "Görünüm")
            card.pack(fill="x")
            self._slider(card.body, "eye_scale", "Göz boyutu", 0.5, 1.5, 0.05)
            self._slider(card.body, "font_size", "Karakter boyutu", 8, 20, 1,
                         hint="küçük = daha detaylı ama daha ağır")
            self._slider(card.body, "bg_brightness", "Arka plan parlaklığı", 0.0, 2.0, 0.05)
            self._check(card.body, "drips", "Kan damlaları")
            self._check(card.body, "bg_veins", "Arka plan damarları")
            self._check(card.body, "glitch", "Hızlı tıklamada glitch efekti")
            tk.Label(card.body, text="Tıkla: irkilir · Hızlı tıkla: glitch · Üstüne gel: kısılır",
                     bg=CARD, fg=MUTED, font=SMALL, anchor="w").pack(fill="x", pady=(6, 0))

    def _colors_card(self, parent, title, presets, fields):
        card = Card(parent, title)
        card.pack(fill="x", pady=(0, 12))
        chips = tk.Frame(card.body, bg=CARD)
        chips.pack(fill="x", pady=(0, 10))
        chip_key = "cat_eyes" if "cat_eyes" in presets[next(iter(presets))] else fields[0][0]
        for name, p in presets.items():
            b = tk.Label(chips, text=name, bg=BTN, fg=p[chip_key], font=UI_B, padx=8, pady=3, cursor="hand2")
            b.pack(side="left", padx=(0, 6))
            b.bind("<Button-1>", lambda e, p=p: self.apply_preset(p))
        for key, label in fields:
            row = tk.Frame(card.body, bg=CARD)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label, bg=CARD, fg=TEXT, font=UI, width=12, anchor="w").pack(side="left")
            sw = tk.Label(row, bg=self.cfg[key], width=4, cursor="hand2",
                          highlightbackground=CARD_EDGE, highlightthickness=1)
            sw.pack(side="left")
            sw.bind("<Button-1>", lambda e, k=key: self.pick_color(k))
            hexl = tk.Label(row, text=self.cfg[key], bg=CARD, fg=MUTED, font=MONO, cursor="hand2")
            hexl.pack(side="left", padx=10)
            hexl.bind("<Button-1>", lambda e, k=key: self.pick_color(k))
            self.swatches[key] = (sw, hexl)

    # ---------------- ortak sag panel
    shared_keys = {"follow_cursor", "blink", "audio_blink", "perf_mode", "fps"}

    def _build_behavior(self, parent):
        card = Card(parent, "Davranış")
        card.pack(fill="x", pady=(0, 12))
        self._check(card.body, "follow_cursor", "İmleci takip et")
        self._check(card.body, "blink", "Rastgele göz kırp")
        audio = has_audio_lib()
        self._check(card.body, "audio_blink", "Sese tepki ver (müzikte göz kırpar)", enabled=audio)
        if not audio:
            tk.Label(card.body, text="   pip install pyaudiowpatch ile etkinleşir", bg=CARD, fg=MUTED,
                     font=("Consolas", 9), anchor="w").pack(fill="x")

        # Windows acilisinda baslat (ayar dosyasinda degil, kayit defterinde tutulur)
        on = startup_enabled()
        if on:
            try:
                set_startup(True)  # exe tasindiysa yolu guncelle
            except OSError:
                pass
        self.startup_var = tk.BooleanVar(value=on)
        tk.Frame(card.body, bg=CARD_EDGE, height=1).pack(fill="x", pady=8)
        tk.Checkbutton(card.body, text="Windows açılışında otomatik başlat", variable=self.startup_var,
                       command=self.toggle_startup, bg=CARD, fg=TEXT, selectcolor=BTN, activebackground=CARD,
                       activeforeground=TEXT, font=UI_B, highlightthickness=0, bd=0, anchor="w").pack(fill="x")

    def toggle_startup(self):
        try:
            set_startup(self.startup_var.get())
        except OSError as e:
            self.startup_var.set(startup_enabled())
            self._show(f"Başlangıç ayarlanamadı: {e}", ACCENT)

    def _build_perf(self, parent):
        card = Card(parent, "Performans")
        card.pack(fill="x")
        tk.Label(card.body, text="Performans modu", bg=CARD, fg=TEXT, font=UI_B, anchor="w").pack(fill="x")
        tk.Label(card.body, text="Duraklatınca çizim tamamen durur, CPU/GPU kullanımı ~0 olur.",
                 bg=CARD, fg=MUTED, font=SMALL, anchor="w").pack(fill="x", pady=(0, 6))
        v = tk.StringVar(value=self.cfg["perf_mode"])
        self.vars["perf_mode"] = v
        for key, name, desc in PERF_MODES:
            row = tk.Frame(card.body, bg=CARD)
            row.pack(fill="x", pady=2)
            tk.Radiobutton(row, text=name, value=key, variable=v, command=self.changed,
                           bg=CARD, fg=TEXT, selectcolor=BTN, activebackground=CARD,
                           activeforeground=TEXT, font=UI_B, highlightthickness=0, bd=0).pack(anchor="w")
            tk.Label(row, text=desc, bg=CARD, fg=MUTED, font=SMALL, anchor="w",
                     wraplength=330, justify="left").pack(fill="x", padx=(22, 0))
        tk.Frame(card.body, bg=CARD, height=8).pack()
        self._slider(card.body, "fps", "FPS limiti", 10, 60, 5, hint="düşük FPS = daha az CPU")

    def _build_footer(self):
        f = tk.Frame(self, bg=BG)
        f.pack(fill="x", padx=18, pady=(0, 16))
        tk.Label(f, text="Kapatmak: Ctrl+Alt+Q  ·  Panel kapansa da duvar kağıdı çalışmaya devam eder",
                 bg=BG, fg=MUTED, font=SMALL).pack(side="left")
        FlatButton(f, "Varsayılanlar", self.reset).pack(side="right")

    # ---------------- yardimcilar
    def _slider(self, parent, key, label, lo, hi, step, hint=None):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(2, 4))
        top = tk.Frame(row, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text=label, bg=CARD, fg=TEXT, font=UI, anchor="w").pack(side="left")
        is_int = isinstance(step, int)
        v = tk.IntVar(value=int(self.cfg[key])) if is_int else tk.DoubleVar(value=float(self.cfg[key]))
        self.vars[key] = v
        val = tk.Label(top, bg=CARD, fg=ACCENT, font=MONO)
        val.pack(side="right")

        def upd(*_):
            val.config(text=f"{v.get():.0f}" if is_int else f"{v.get():.2f}")
        upd()
        tk.Scale(row, from_=lo, to=hi, resolution=step, orient="horizontal", variable=v, showvalue=False,
                 bg=ACCENT, fg=TEXT, troughcolor="#2a2a31", activebackground="#ff4a55", highlightthickness=0,
                 bd=0, sliderrelief="flat", sliderlength=16, width=10, length=360,
                 command=lambda _=None: (upd(), self.changed())).pack(fill="x")
        if hint:
            tk.Label(row, text=hint, bg=CARD, fg=MUTED, font=SMALL, anchor="w").pack(fill="x")

    def _check(self, parent, key, label, enabled=True):
        v = tk.BooleanVar(value=bool(self.cfg[key]) and enabled)
        self.vars[key] = v
        cb = tk.Checkbutton(parent, text=label, variable=v, command=self.changed, bg=CARD, fg=TEXT,
                            selectcolor=BTN, activebackground=CARD, activeforeground=TEXT,
                            disabledforeground=MUTED, font=UI, highlightthickness=0, bd=0, anchor="w")
        cb.pack(fill="x", pady=2)
        if not enabled:
            cb.config(state="disabled")

    def set_color(self, key, value):
        self.cfg[key] = value
        if key in self.swatches:
            sw, hexl = self.swatches[key]
            sw.config(bg=value)
            hexl.config(text=value)

    def pick_color(self, key):
        _, hx = colorchooser.askcolor(color=self.cfg[key], title="Renk seç", parent=self)
        if hx:
            self.set_color(key, hx)
            self.changed()

    def apply_preset(self, p):
        for k, v in p.items():
            self.set_color(k, v)
        self.changed()

    def reset(self):
        scene = self.cfg["scene"]
        self.cfg = dict(ae.DEFAULTS)
        self.cfg["scene"] = scene
        for k, v in self.vars.items():
            v.set(self.cfg[k])
        self._build_scene_panel()
        self.changed()

    def changed(self):
        for k, v in self.vars.items():
            try:
                self.cfg[k] = v.get()
            except tk.TclError:
                pass
        for k in ("font_size", "cat_font_size", "fps"):
            self.cfg[k] = int(self.cfg[k])
        if self._save_job:
            self.after_cancel(self._save_job)
        self._save_job = self.after(200, self._save)

    def _save(self):
        self._save_job = None
        ae.save_settings(self.cfg)

    # ---------------- duvar kagidi kontrolu
    def toggle_run(self):
        if read_status():
            self.stop_wallpaper()
        else:
            ae.save_settings(self.cfg)
            subprocess.Popen(ae.wallpaper_command(), cwd=ae.DATA_DIR,
                             creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
            self.pending = ("start", time.time())
            self._show("Başlatılıyor…", AMBER)

    def stop_wallpaper(self):
        st = read_status()
        if not st:
            return
        open(ae.STOP_FILE, "w").close()
        self.pending = ("stop", time.time())
        self._show("Durduruluyor…", AMBER)

        def check(tries=0):
            if not read_status():
                return
            if tries > 12:  # cevap vermiyorsa zorla kapat
                try:
                    os.kill(st["pid"], signal.SIGTERM)
                except OSError:
                    pass
                ae.refresh_wallpaper()
                return
            self.after(250, lambda: check(tries + 1))
        self.after(250, check)

    def preview(self):
        ae.save_settings(self.cfg)
        cmd = ae.wallpaper_command("--window", "--size", "1280x720")
        if ae.FROZEN:
            cmd.remove("--wallpaper")
        subprocess.Popen(cmd, cwd=ae.DATA_DIR, creationflags=subprocess.CREATE_NO_WINDOW)

    def _show(self, text, color, fg=TEXT):
        self.dot.config(fg=color)
        self.status_lbl.config(text=text, fg=fg)

    def poll_status(self):
        st = read_status()
        busy = self.pending and time.time() - self.pending[1] < 4
        if st and not (busy and self.pending[0] == "stop"):
            self.pending = None
            if st["state"] == "running":
                self._show(f"Çalışıyor · {st['fps']:.0f} fps", GREEN)
            else:
                self._show("Duraklatıldı (performans modu)", AMBER)
            self.run_btn.config(text="Durdur")
            self.run_btn.set_primary(False)
        elif not st and not (busy and self.pending[0] == "start"):
            self.pending = None
            self._show("Kapalı", MUTED, MUTED)
            self.run_btn.config(text="Başlat")
            self.run_btn.set_primary(True)
        self.after(700, self.poll_status)

    def on_close(self):
        if self._save_job:
            self.after_cancel(self._save_job)
            self._save()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
