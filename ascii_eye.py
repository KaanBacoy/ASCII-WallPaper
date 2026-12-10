"""
ASCII EYE - interaktif canli duvar kagidi (Windows, Python + pygame + numpy)

Davranislar:
  * Kendi haline birakilinca etrafa bakinir
  * Fare hareket edince imleci takip eder
  * Gozun ustune gelince kisilir (pupil dikey yarik olur)
  * Goze tiklayinca irkilir (flinch)
  * Hizli tiklamalar (1 sn icinde 3+) = glitch firtinasi
  * Rastgele kirpar; ses varsa (pyaudiowpatch kuruluysa) sese gore kirpar

Ayarlar settings.json dosyasindan okunur ve calisirken canli uygulanir
(kontrol paneli: python eye_gui.py).

Calistirma:
  python ascii_eye.py            -> masaustu ikonlarinin arkasina duvar kagidi olarak
  python ascii_eye.py --window   -> normal pencerede (test icin, ESC ile cikis)
Cikis (duvar kagidi modunda): Ctrl+Alt+Q, kontrol panelinden "Durdur" veya konsolda Ctrl+C
"""

import argparse
import ctypes
import json
import math
import os
import random
import sys
import threading
import time
from ctypes import wintypes

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

APP_DIR = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, "frozen", False)  # PyInstaller ile derlenmis .exe mi?
# Ayarlar kalici bir klasorde tutulur (exe her acilista gecici klasore acildigi icin)
DATA_DIR = os.path.join(os.environ.get("APPDATA", APP_DIR), "ASCIIWallpaper")
os.makedirs(DATA_DIR, exist_ok=True)
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
STATUS_FILE = os.path.join(DATA_DIR, "status.json")
STOP_FILE = os.path.join(DATA_DIR, "stop.flag")
# eski surumde ayarlar proje klasorundeydi: bir kereligine tasi
_OLD_SETTINGS = os.path.join(APP_DIR, "settings.json")
if not os.path.exists(SETTINGS_FILE) and os.path.exists(_OLD_SETTINGS):
    try:
        import shutil
        shutil.copyfile(_OLD_SETTINGS, SETTINGS_FILE)
    except OSError:
        pass

DEFAULTS = {
    "scene": "eye",          # "eye" | "cat"
    # --- kedi sahnesi
    "cat_fur": "#a0a0aa",
    "cat_eyes": "#3cdc5a",
    "cat_bow": "#e61e32",
    "cat_text": "Merry Christmas",
    "cat_font_size": 9,
    "snow": True,
    "tree_lights": True,
    "meow_sound": True,
    # --- goz sahnesi
    "iris": "#e6141e",
    "sclera": "#d7cdcd",
    "background": "#96121a",
    "blood": "#c80a12",
    "eye_scale": 1.0,
    "font_size": 12,
    "bg_brightness": 1.0,
    "drips": True,
    "bg_veins": True,
    "glitch": True,
    "follow_cursor": True,
    "blink": True,
    "audio_blink": True,
    "fps": 30,
    # "off": hep oynat | "covered": ekran bir pencereyle kaplaninca durdur | "focus": sadece masaustu aktifken oynat
    "perf_mode": "covered",
}


def load_settings():
    cfg = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_settings(cfg):
    tmp = SETTINGS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, SETTINGS_FILE)


def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


# --------------------------------------------------------------------------
# Windows API
# --------------------------------------------------------------------------
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # gercek piksel boyutlari
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetParent.restype = wintypes.HWND
user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM,
                                       ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CHILD, WS_POPUP = 0x40000000, 0x80000000
WS_EX_LAYERED, WS_EX_TOOLWINDOW, WS_EX_TRANSPARENT = 0x00080000, 0x80, 0x20
SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x0010, 0x0040
VK_LBUTTON, VK_CONTROL, VK_MENU, VK_Q = 0x01, 0x11, 0x12, 0x51
DESKTOP_CLASSES = {"Progman", "WorkerW", "SHELLDLL_DefView", "SysListView32"}
IGNORE_CLASSES = DESKTOP_CLASSES | {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "pygame"}


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def cursor_pos():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def wait_for_desktop(timeout=90):
    """Windows acilisinda masaustu (Explorer) hazir olana kadar bekler."""
    end = time.time() + timeout
    while time.time() < end:
        progman = user32.FindWindowW("Progman", None)
        if progman:
            time.sleep(2)  # Explorer'in ikonlari yerlestirmesine firsat ver
            return True
        time.sleep(1)
    return False


def attach_to_desktop(hwnd, width, height):
    """Pencereyi masaustu ikonlarinin arkasina yerlestirir (eski ve Win11 24H2+ duzeni)."""
    progman = user32.FindWindowW("Progman", None)
    res = ctypes.c_size_t()
    # Progman'a WorkerW olusturmasini soyle
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0, 1000, ctypes.byref(res))
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(res))

    # Birincil monitorun sanal ekran icindeki konumu
    ox = -user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    oy = -user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN

    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, (style & ~WS_POPUP) | WS_CHILD)

    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    inner_worker = user32.FindWindowExW(progman, None, "WorkerW", None)

    if defview and inner_worker:
        # Windows 11 24H2+ : ikonlar ve WorkerW dogrudan Progman'in cocuklari.
        # Progman WS_EX_NOREDIRECTIONBITMAP kullaniyor; cocuk pencerenin cizilmesi icin
        # SetParent'TAN SONRA layered yapilmasi gerekiyor (once yapilirsa gorunmez kaliyor).
        user32.SetParent(hwnd, progman)
        ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)  # LWA_ALPHA
        # ikon katmaninin (DefView) hemen altina koy
        user32.SetWindowPos(hwnd, defview, ox, oy, width, height, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        return "progman(24H2)"

    # Eski duzen: DefView'i tasiyan pencereden sonraki WorkerW
    found = {"w": None}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(top, _):
        if user32.FindWindowExW(top, None, "SHELLDLL_DefView", None):
            found["w"] = user32.FindWindowExW(None, top, "WorkerW", None)
        return True

    user32.EnumWindows(enum_proc, 0)
    parent = found["w"] or progman
    user32.SetParent(hwnd, parent)
    user32.SetWindowPos(hwnd, None, ox, oy, width, height, SWP_NOACTIVATE | SWP_SHOWWINDOW)
    return "workerw" if found["w"] else "progman"


def refresh_wallpaper():
    """Cikista eski duvar kagidinin yeniden cizilmesini saglar."""
    try:
        user32.SystemParametersInfoW(0x0014, 0, None, 0x01)  # SPI_SETDESKWALLPAPER
    except Exception:
        pass


# --------------------------------------------------------------------------
# Performans modu: masaustu gorunmuyorsa animasyonu durdur
# --------------------------------------------------------------------------
def _is_cloaked(hwnd):
    val = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        return False
    return val.value != 0


def primary_covered(W, H):
    """Birincil ekranin calisma alani pencerelerle (tek tek ya da birlikte) ~tamamen kapli mi?
    Tam ekran / buyutulmus pencereler ve yan yana dizilmis pencereler bu durumu olusturur."""
    primary = user32.MonitorFromPoint(wintypes.POINT(0, 0), 1)
    own_pid = os.getpid()
    wa = wintypes.RECT()
    if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0):  # SPI_GETWORKAREA
        wa = wintypes.RECT(0, 0, W, H)
    GX, GY = 48, 27  # kaba kaplama izgarasi
    xs = wa.left + (np.arange(GX) + 0.5) * (wa.right - wa.left) / GX
    ys = wa.top + (np.arange(GY) + 0.5) * (wa.bottom - wa.top) / GY
    grid = np.zeros((GY, GX), bool)
    covered = [False]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if ex & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT):
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0 or class_name(hwnd) in IGNORE_CLASSES:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own_pid or _is_cloaked(hwnd):
            return True
        if user32.MonitorFromWindow(hwnd, 2) != primary:
            return True
        if user32.IsZoomed(hwnd):
            covered[0] = True
            return False
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        mx = (xs >= r.left) & (xs < r.right)
        my = (ys >= r.top) & (ys < r.bottom)
        grid[np.ix_(my, mx)] = True
        return True

    user32.EnumWindows(enum_proc, 0)
    return covered[0] or grid.mean() >= 0.97


def desktop_focused():
    fg = user32.GetForegroundWindow()
    return (not fg) or class_name(fg) in DESKTOP_CLASSES


def should_pause(mode, W, H):
    if mode == "focus":
        return not desktop_focused()
    if mode == "covered":
        return primary_covered(W, H)
    return False


# --------------------------------------------------------------------------
# Opsiyonel ses (sistem sesini dinleyip kirpma)
# --------------------------------------------------------------------------
class AudioListener:
    def __init__(self):
        self.level = 0.0
        self.beat = False
        self.ok = False
        self.enabled = True
        try:
            import pyaudiowpatch as pa  # pip install pyaudiowpatch
        except ImportError:
            return
        self.ok = True
        threading.Thread(target=self._run, args=(pa,), daemon=True).start()

    def _run(self, pa):
        try:
            p = pa.PyAudio()
            dev = p.get_default_wasapi_loopback()
            ch = dev["maxInputChannels"]
            stream = p.open(format=pa.paInt16, channels=ch, rate=int(dev["defaultSampleRate"]),
                            input=True, input_device_index=dev["index"], frames_per_buffer=1024)
            avg = 0.0
            while True:
                data = np.frombuffer(stream.read(1024, exception_on_overflow=False), dtype=np.int16)
                if not self.enabled:
                    self.level = 0.0
                    continue
                rms = float(np.sqrt(np.mean((data.astype(np.float32) / 32768) ** 2)))
                avg = avg * 0.95 + rms * 0.05
                self.level = rms
                if rms > 0.02 and rms > avg * 1.8:
                    self.beat = True
        except Exception as e:
            print("Ses dinlenemedi:", e)
            self.ok = False


# --------------------------------------------------------------------------
# Render yardimcilari
# --------------------------------------------------------------------------
RAMP = " .`'-:,;~^\"!i><+?|)(1}[{tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"


def build_atlas(font_size):
    pygame.font.init()
    font = None
    for name in ("consolas", "cascadiamono", "couriernew", "lucidaconsole"):
        path = pygame.font.match_font(name)
        if path:
            font = pygame.font.Font(path, font_size)
            break
    if font is None:
        font = pygame.font.SysFont("monospace", font_size)
    cw, ch = font.size("M")
    atlas = np.zeros((len(RAMP), ch, cw), dtype=np.uint8)
    for i, c in enumerate(RAMP):
        s = font.render(c, True, (255, 255, 255), (0, 0, 0))
        a = pygame.surfarray.array3d(s)[:cw, :ch, 0].T
        atlas[i, :a.shape[0], :a.shape[1]] = a
    return atlas, cw, ch


def smooth_noise_1d(n, passes=6, seed=0):
    rng = np.random.default_rng(seed)
    v = rng.random(n)
    for _ in range(passes):
        v = (np.roll(v, 1) + v * 2 + np.roll(v, -1)) / 4
    v -= v.min()
    return v / v.max()


def vein_mask(rows, cols, n, seed, start_fn):
    """Rastgele yuruyusle dallanan damar cizgileri."""
    rng = np.random.default_rng(seed)
    m = np.zeros((rows, cols), np.float32)
    for _ in range(n):
        y, x = start_fn(rng)
        ang = rng.uniform(0, 2 * math.pi)
        for step in range(rng.integers(20, 90)):
            ang += rng.normal(0, 0.35)
            x += math.cos(ang) * 1.0
            y += math.sin(ang) * 0.5
            if 0 <= int(y) < rows and 0 <= int(x) < cols:
                m[int(y), int(x)] = max(m[int(y), int(x)], 1 - step / 100)
            if rng.random() < 0.02:
                ang += rng.choice([-1, 1]) * 0.9
    return m


# --------------------------------------------------------------------------
# Ortak ASCII sahne tabani: (yogunluk, renk) izgarasini karakterlere cevirir
# --------------------------------------------------------------------------
class AsciiScene:
    FONT_KEY = "font_size"

    def __init__(self, W, H, cfg):
        self.W, self.H = W, H
        self.font_size = int(cfg[self.FONT_KEY])
        self.atlas, self.cw, self.ch = build_atlas(self.font_size)
        self.cols, self.rows = W // self.cw, H // self.ch
        self.make_surfaces()

    def make_surfaces(self):
        size = (self.cols * self.cw, self.rows * self.ch)
        self.mask_surf = pygame.Surface(size, depth=8)
        self.mask_surf.set_palette([(i, i, i) for i in range(256)])
        self.out = pygame.Surface(size).convert()
        self.color_big = pygame.Surface(size).convert()
        self.color_small = pygame.Surface((self.cols, self.rows)).convert()

    def compose(self, inten, col):
        """inten: (rows, cols) 0..1, col: (rows, cols, 3) 0..255 -> ASCII yuzeyi"""
        inten = np.clip(inten, 0, 1)
        idx = (inten * (len(RAMP) - 1)).astype(np.intp)
        bright = (0.35 + 0.65 * inten)[..., None]
        color = np.clip(col * bright, 0, 255).astype(np.uint8)
        # 1) gri glyph maskesi (W, H)  2) kucuk renk haritasi buyutulup carpilir (C tarafinda, hizli)
        mask = self.atlas[idx].transpose(1, 3, 0, 2).reshape(self.cols * self.cw, self.rows * self.ch)
        pygame.surfarray.blit_array(self.mask_surf, mask)
        self.out.blit(self.mask_surf, (0, 0))
        pygame.surfarray.blit_array(self.color_small, color.transpose(1, 0, 2))
        pygame.transform.scale(self.color_small, self.out.get_size(), self.color_big)
        self.out.blit(self.color_big, (0, 0), special_flags=pygame.BLEND_MULT)
        return self.out

    def on_beat(self):
        pass


def make_scene(W, H, cfg):
    if cfg.get("scene") == "cat":
        from cat_scene import CatScene
        return CatScene(W, H, cfg)
    return Eye(W, H, cfg)


# --------------------------------------------------------------------------
# Goz
# --------------------------------------------------------------------------
class Eye(AsciiScene):
    def __init__(self, W, H, cfg):
        super().__init__(W, H, cfg)
        r, c = np.mgrid[0:self.rows, 0:self.cols].astype(np.float32)
        self.px = (c + 0.5) * self.cw  # hucre merkezleri (piksel)
        self.py = (r + 0.5) * self.ch
        self.cx, self.cy = W / 2, H / 2
        self.fibers = smooth_noise_1d(720, 4, seed=3)
        self.bg_veins = vein_mask(self.rows, self.cols, 60, 1,
                                  lambda g: (g.uniform(0, self.rows), g.uniform(0, self.cols)))
        self.drips = [dict(x=random.uniform(-0.4, 0.4), len=0.0, speed=random.uniform(4, 10), life=0.0)
                      for _ in range(3)]
        self.scale = None
        self.apply_config(cfg)

        # durum
        self.gaze = np.array([0.0, 0.0])      # iris ofseti (piksel)
        self.gaze_v = np.array([0.0, 0.0])
        self.target = np.array([0.0, 0.0])
        self.open = 1.0
        self.open_target = 1.0
        self.blink_t = -1.0
        self.next_blink = time.time() + random.uniform(2, 6)
        self.pupil = 0.33
        self.slit = 1.0                        # 1 = yuvarlak, kucuk = dikey yarik
        self.flinch = 0.0
        self.glitch = 0.0
        self.click_times = []
        self.last_move = 0.0
        self.last_mouse = None
        self.wander_t = 0.0
        self.hover = False
        self.lid = 1.0
        self.t0 = time.time()

    def apply_config(self, cfg):
        self.cfg = cfg
        self.c_iris = hex_rgb(cfg["iris"])
        self.c_sclera = hex_rgb(cfg["sclera"])
        self.c_bg = hex_rgb(cfg["background"])
        self.c_blood = hex_rgb(cfg["blood"])
        scale = max(0.4, min(1.6, float(cfg["eye_scale"])))
        if scale != self.scale:
            self.scale = scale
            W, H = self.W, self.H
            self.EW = W * 0.34 * scale                    # gozun yari genisligi
            self.EH = min(W * 0.16, H * 0.34) * scale     # gozun yari yuksekligi
            self.R = self.EH * 0.85                       # iris yaricapi
            ex, ey = self.cx / self.cw, self.cy / self.ch
            ew = self.EW / self.cw
            self.sc_veins = vein_mask(self.rows, self.cols, 40, 2,
                                      lambda g: (ey + g.normal(0, 3),
                                                 ex + g.choice([-1, 1]) * ew * g.uniform(0.7, 1)))

    # ----- olaylar -----
    def inside_eye(self, mx, my):
        dx = (mx - self.cx) / self.EW
        if abs(dx) >= 1:
            return False
        return abs(my - self.cy) < self.EH * (1 - dx * dx) ** 0.8

    def on_mouse(self, mx, my, now):
        if self.last_mouse is None or abs(mx - self.last_mouse[0]) + abs(my - self.last_mouse[1]) > 2:
            self.last_move = now
            self.last_mouse = (mx, my)
        self.hover = self.inside_eye(mx, my)
        if self.cfg["follow_cursor"] and now - self.last_move < 2.5:
            self.target = np.array([mx - self.cx, my - self.cy], dtype=float)

    def on_click(self, mx, my, now):
        self.click_times = [t for t in self.click_times if now - t < 1.0] + [now]
        if len(self.click_times) >= 3 and self.cfg["glitch"]:
            self.glitch = 1.6
        if self.inside_eye(mx, my) or self.glitch > 0:
            self.flinch = 1.0

    def blink(self):
        if self.blink_t < 0:
            self.blink_t = 0.0

    def on_beat(self):
        self.blink()

    # ----- guncelleme -----
    def update(self, dt, now, audio_level=0.0):
        # kendi haline birakilinca (ya da takip kapaliysa) etrafa bak
        idle = now - self.last_move > 2.5 or not self.cfg["follow_cursor"]
        if idle and now > self.wander_t:
            self.target = np.array([random.uniform(-1, 1) * self.W * 0.5,
                                    random.uniform(-1, 1) * self.H * 0.5])
            self.wander_t = now + random.uniform(0.6, 2.2)

        # hedef -> iris ofseti (goz icinde sinirli)
        maxx, maxy = self.EW - self.R * 1.0, self.EH * 0.45
        tx = math.tanh(self.target[0] / (self.W * 0.35)) * maxx
        ty = math.tanh(self.target[1] / (self.H * 0.35)) * maxy
        goal = np.array([tx, ty])
        # yay-sonumleyici (sakkadik hissiyat)
        k, d = 260.0, 26.0
        acc = (goal - self.gaze) * k - self.gaze_v * d
        self.gaze_v += acc * dt
        self.gaze += self.gaze_v * dt

        # kirpma
        if now > self.next_blink:
            if self.cfg["blink"]:
                self.blink()
            self.next_blink = now + random.uniform(2.5, 7)
        blink_f = 0.0
        if self.blink_t >= 0:
            self.blink_t += dt
            p = self.blink_t / 0.22
            blink_f = math.sin(min(p, 1) * math.pi)
            if p >= 1:
                self.blink_t = -1

        # kisilma / irkilme / glitch
        self.open_target = 0.42 if self.hover else 1.0
        self.open += (self.open_target - self.open) * min(1, dt * 8)
        self.flinch = max(0.0, self.flinch - dt * 2.5)
        self.glitch = max(0.0, self.glitch - dt)
        slit_goal = 0.28 if self.hover else 1.0
        self.slit += (slit_goal - self.slit) * min(1, dt * 6)
        pupil_goal = 0.28 - 0.12 * self.flinch - (0.06 if self.hover else 0) + 0.08 * min(1, audio_level * 8)
        pupil_goal += 0.03 * math.sin(now * 0.7)
        self.pupil += (pupil_goal - self.pupil) * min(1, dt * 5)

        self.lid = max(0.0, self.open * (1 - blink_f) * (1 - 0.65 * self.flinch)
                       * (1 - 0.6 * min(1, self.glitch)))

        # kan damlalari
        for dr in self.drips:
            dr["life"] -= dt
            if self.cfg["drips"] and dr["life"] <= 0 and random.random() < dt * 0.3:
                dr.update(x=random.uniform(-0.45, 0.45), len=0.0, speed=random.uniform(3, 9),
                          life=random.uniform(4, 9))
            if dr["life"] > 0:
                dr["len"] += dr["speed"] * dt

    # ----- cizim -----
    def render(self, now):
        px, py = self.px, self.py
        t = now - self.t0
        shake = (random.uniform(-1, 1) * 18 * self.flinch, random.uniform(-1, 1) * 8 * self.flinch)
        dx = px - (self.cx + shake[0])
        dy = py - (self.cy + shake[1])
        u = dx / self.EW
        prof = np.clip(1 - u * u, 0, None) ** 0.8
        h_up = self.EH * prof * self.lid
        h_lo = self.EH * prof * (0.25 + 0.75 * self.lid)
        inside = (np.abs(u) < 1) & (dy > -h_up) & (dy < h_lo)

        # --- arka plan: titresen gurultu + damarlar
        rng = np.random.random((self.rows, self.cols)).astype(np.float32)
        inten = 0.06 + 0.1 * rng
        if self.cfg["bg_veins"]:
            inten = inten + 0.35 * self.bg_veins * (0.7 + 0.3 * math.sin(t * 1.5))
        vign = 1 - np.clip(np.hypot(dx / self.W, dy / self.H) * 1.2, 0, 1)
        inten *= (0.5 + 0.7 * vign) * float(self.cfg["bg_brightness"])
        col = np.broadcast_to(self.c_bg, (self.rows, self.cols, 3))

        # --- sklera (goz aki) + kirmizi damarlar
        edge = np.where(dy < 0, -dy / np.maximum(h_up, 1), dy / np.maximum(h_lo, 1))
        sc = 1.0 - 0.45 * np.clip(edge, 0, 1) ** 3 - 0.3 * np.abs(u) ** 4
        sc += 0.06 * (rng - 0.5)
        vein = (self.sc_veins * 0.8)[..., None]
        sc_col = self.c_sclera * (1 - vein) + np.minimum(self.c_blood * 1.2, 255) * vein
        inten = np.where(inside, sc, inten)
        col = np.where(inside[..., None], sc_col, col)

        # --- iris
        ix, iy = dx - self.gaze[0], dy - self.gaze[1]
        rr = np.hypot(ix, iy) / self.R
        ang = (np.arctan2(iy, ix) + t * 0.05) % (2 * math.pi)
        fib = self.fibers[(ang / (2 * math.pi) * len(self.fibers)).astype(int) % len(self.fibers)]
        iris = inside & (rr < 1)
        ii = 0.65 + 0.35 * fib + 0.25 * np.clip(1 - rr, 0, 1) - 0.4 * np.clip((rr - 0.82) / 0.18, 0, 1)
        ii += 0.08 * (rng - 0.5)
        warm = (0.15 * np.clip(0.6 - rr, 0, 1))[..., None]
        iris_col = np.minimum(self.c_iris * (0.85 + 0.25 * (1 - rr))[..., None], 255)
        iris_col = iris_col + (255 - iris_col) * warm
        inten = np.where(iris, ii, inten)
        col = np.where(iris[..., None], iris_col, col)

        # --- pupil (yuvarlak -> dikey yarik)
        pr = self.pupil * self.R
        pe = np.hypot(ix / (pr * self.slit), iy / pr)
        pupil = iris & (pe < 1)
        ring = iris & (pe >= 1) & (pe < 1.25)
        inten = np.where(pupil, 0.02, np.where(ring, inten * 0.45, inten))
        col = np.where(pupil[..., None], self.c_iris * 0.18, col)

        # --- parlama
        hl = np.hypot(ix + self.R * 0.35, iy + self.R * 0.35) < self.R * 0.09
        hl &= inside
        inten = np.where(hl, 1.0, inten)
        col = np.where(hl[..., None], np.array([255, 240, 240], np.float32), col)

        # --- ust kapak cizgisi
        lidline = (np.abs(u) < 1) & (np.abs(dy + h_up) < self.ch * 0.9) & (h_up > 0)
        inten = np.where(lidline, 0.35 + 0.3 * rng, inten)
        col = np.where(lidline[..., None], self.c_blood * 0.85, col)

        # --- kan damlalari
        for dr in self.drips:
            if dr["life"] <= 0 or not self.cfg["drips"]:
                continue
            x0 = self.cx + dr["x"] * self.EW
            uu = dr["x"]
            y0 = self.cy + self.EH * max(0, 1 - uu * uu) ** 0.8 * (0.25 + 0.75 * self.lid)
            m = (np.abs(px - x0) < self.cw * 0.6) & (py > y0) & (py < y0 + dr["len"] * self.ch)
            fade = min(1.0, dr["life"] / 2)
            inten = np.where(m, 0.7 * fade + 0.2, inten)
            col = np.where(m[..., None], self.c_blood, col)

        # --- glitch: karakter gurultusu
        g = min(1.0, self.glitch)
        if g > 0:
            noise = np.random.random((self.rows, self.cols)) < 0.25 * g
            inten = np.where(noise, np.random.random((self.rows, self.cols)), inten)

        self.compose(inten, col)
        if g > 0:
            self.apply_glitch(g)
        return self.out

    def apply_glitch(self, g):
        img = pygame.surfarray.pixels3d(self.out)
        w, h, _ = img.shape
        # yatay satir kaymalari
        for _ in range(int(14 * g)):
            y = random.randrange(0, h - 1)
            hh = random.randint(self.ch, self.ch * 6)
            img[:, y:y + hh] = np.roll(img[:, y:y + hh], random.randint(-200, 200), axis=0)
        # RGB kanal ayrimi (renk sacaklari)
        s = int(6 + 18 * g * random.random())
        img[..., 0] = np.roll(img[..., 0], s, axis=0)
        img[..., 1] = np.roll(img[..., 1], -s, axis=0)
        del img


# --------------------------------------------------------------------------
# Ana dongu
# --------------------------------------------------------------------------
def write_status(state, fps):
    try:
        tmp = STATUS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "state": state, "fps": round(fps, 1), "time": time.time()}, f)
        os.replace(tmp, STATUS_FILE)
    except OSError:
        pass


def wallpaper_command(*extra):
    """Duvar kagidini baslatan komut (script ya da derlenmis exe icin)."""
    if FROZEN:
        return [sys.executable, "--wallpaper", *extra]
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return [w if os.path.exists(w) else exe, os.path.join(APP_DIR, "ascii_eye.py"), *extra]


def main(argv=None):
    ap = argparse.ArgumentParser(description="ASCII Eye canli duvar kagidi")
    ap.add_argument("--wallpaper", action="store_true", help="duvar kagidi modu (varsayilan)")
    ap.add_argument("--window", action="store_true", help="normal pencerede calistir (test/onizleme)")
    ap.add_argument("--size", default=None, help="pencere boyutu, ornek 1280x720")
    ap.add_argument("--seconds", type=float, default=0, help="N saniye sonra kapan (test)")
    ap.add_argument("--screenshot", default=None, help="kapanirken ekran goruntusu kaydet")
    args = ap.parse_args(argv)

    if not args.window:
        wait_for_desktop()
        # ayni anda tek duvar kagidi
        kernel32.CreateMutexW(None, False, "ASCIIEyeWallpaperMutex")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            print("Duvar kagidi zaten calisiyor.")
            return
        try:
            os.remove(STOP_FILE)
        except OSError:
            pass

    if args.size:
        W, H = map(int, args.size.lower().split("x"))
    else:
        W, H = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    pygame.init()
    flags = 0 if args.window else pygame.NOFRAME
    screen = pygame.display.set_mode((W, H), flags)
    pygame.display.set_caption("ASCII Eye" + (" - onizleme" if args.window else ""))
    hwnd = pygame.display.get_wm_info()["window"]

    if not args.window:
        mode = attach_to_desktop(hwnd, W, H)
        print(f"Duvar kagidi modu ({mode}). Cikis: Ctrl+Alt+Q veya Ctrl+C")

    cfg = load_settings()
    cfg_mtime = os.path.getmtime(SETTINGS_FILE) if os.path.exists(SETTINGS_FILE) else 0
    eye = make_scene(W, H, cfg)
    audio = AudioListener()
    if not audio.ok:
        print("Not: sese duyarli kirpma icin:  pip install pyaudiowpatch")

    clock = pygame.time.Clock()
    was_down = False
    start = time.time()
    fps_show = 0.0
    paused = False
    next_check = 0.0
    next_status = 0.0
    running = True
    try:
        while running:
            now = time.time()
            if args.seconds and now - start > args.seconds:
                break

            # --- ayarlari / durdurma istegini / performans modunu periyodik kontrol et
            if now >= next_check:
                next_check = now + 0.5
                try:
                    m = os.path.getmtime(SETTINGS_FILE)
                except OSError:
                    m = cfg_mtime
                if m != cfg_mtime:
                    cfg_mtime = m
                    cfg = load_settings()
                    if int(cfg[eye.FONT_KEY]) != eye.font_size or (cfg["scene"] == "cat") != (type(eye).__name__ == "CatScene"):
                        eye = make_scene(W, H, cfg)
                    else:
                        eye.apply_config(cfg)
                if not args.window and os.path.exists(STOP_FILE):
                    running = False
                paused = (not args.window) and should_pause(cfg["perf_mode"], W, H)
                audio.enabled = bool(cfg["audio_blink"]) and not paused

            if now >= next_status and not args.window:
                next_status = now + 1.0
                write_status("paused" if paused else "running", fps_show)

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE and args.window:
                    running = False
                elif ev.type == pygame.MOUSEBUTTONDOWN and args.window and ev.button == 1:
                    eye.on_click(ev.pos[0], ev.pos[1], now)

            if not args.window and key_down(VK_CONTROL) and key_down(VK_MENU) and key_down(VK_Q):
                running = False

            if paused:
                # performans modu: hic cizim yapma, neredeyse sifir CPU
                time.sleep(0.25)
                clock.tick()
                fps_show = 0.0
                continue

            dt = min(clock.tick(int(cfg["fps"])) / 1000.0, 0.1)

            # fare konumu (duvar kagidi modunda global olarak okunur)
            if args.window:
                mx, my = pygame.mouse.get_pos()
                if not pygame.mouse.get_focused():
                    mx, my = eye.last_mouse or (W // 2, H // 2)
            else:
                mx, my = cursor_pos()
                down = key_down(VK_LBUTTON)
                if down and not was_down:
                    fg = user32.GetForegroundWindow()
                    if class_name(fg) in DESKTOP_CLASSES:  # sadece masaustune tiklaninca
                        eye.on_click(mx, my, now)
                was_down = down
            eye.on_mouse(mx, my, now)

            if audio.beat:
                audio.beat = False
                if cfg["audio_blink"]:
                    eye.on_beat()

            eye.update(dt, now, audio.level)
            surf = eye.render(now)
            screen.fill((0, 0, 0))
            screen.blit(surf, ((W - surf.get_width()) // 2, (H - surf.get_height()) // 2))
            pygame.display.flip()

            fps_show = fps_show * 0.9 + clock.get_fps() * 0.1
    except KeyboardInterrupt:
        pass
    finally:
        if args.screenshot:
            pygame.image.save(screen, args.screenshot)
            print(f"ortalama fps ~ {fps_show:.1f}")
        pygame.quit()
        if not args.window:
            write_status("stopped", 0)
            try:
                os.remove(STOP_FILE)
            except OSError:
                pass
            refresh_wallpaper()


if __name__ == "__main__":
    main()
