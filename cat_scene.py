"""
Kedi sahnesi: Noel odasinda oturan sevimli tekir kedi (ASCII).

  * Kendi haline birakilinca etrafa bakinir
  * Gozleri imleci takip eder
  * Tiklayinca mutlu bir ziplama yapar, tekrar tiklayinca miyavlar
  * Imleci basinda bekletince mirlar + kalpler cikar
  * Miyav sesi acikken acilista "merhaba" diye miyavlar
"""

import math
import random
import time

import numpy as np
import pygame

from ascii_eye import AsciiScene, hex_rgb


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _mul(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def make_meow_sound():
    """Basit formant sentezi ile 'miyav' sesi uretir."""
    init = pygame.mixer.get_init()
    if not init:
        return None
    sr, _, channels = init
    T = 0.75
    t = np.linspace(0, T, int(sr * T), endpoint=False)
    p = t / T
    f0 = 470 + 430 * np.sin(np.pi * np.clip(p * 1.1, 0, 1)) ** 1.3
    f0 *= 1 + 0.012 * np.sin(2 * np.pi * 6 * t)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    # "mi-ya-v": formantlar hareket eder
    F1 = 350 + 500 * np.sin(np.pi * np.clip(p * 1.3, 0, 1))
    F2 = 2300 - 1400 * p
    wave = np.zeros_like(t)
    for k in range(1, 10):
        fk = k * f0
        g = np.exp(-((fk - F1) / 350) ** 2) + 0.6 * np.exp(-((fk - F2) / 600) ** 2) + 0.05
        wave += g * np.sin(k * phase) / k
    env = np.clip(p / 0.08, 0, 1) * np.clip((1 - p) / 0.35, 0, 1) ** 1.5
    wave *= env
    wave = wave / (np.abs(wave).max() + 1e-6) * 0.45
    data = (wave * 32767).astype(np.int16)
    if channels == 2:
        data = np.column_stack([data, data])
    return pygame.sndarray.make_sound(np.ascontiguousarray(data))


class CatScene(AsciiScene):
    FONT_KEY = "cat_font_size"

    def __init__(self, W, H, cfg):
        super().__init__(W, H, cfg)
        self.VW, self.VH = max(320, W // 2), max(180, H // 2)
        self.k = self.VW / 960.0
        self.canvas = pygame.Surface((self.VW, self.VH))
        self.small = pygame.Surface((self.cols, self.rows))
        self.rnd = random.Random(7)
        self.text_cache = None

        # kedi konumu (960x540 tasarim koordinatlari)
        self.cx, self.hy, self.by = 440, 250, 445

        # durum
        self.t0 = time.time()
        self.gaze = np.array([0.0, 0.0])
        self.gaze_v = np.array([0.0, 0.0])
        self.target = np.array([0.0, 0.0])
        self.last_move = 0.0
        self.last_mouse = None
        self.mouse_v = (0, 0)
        self.wander_t = 0.0
        self.blink_t = -1.0
        self.next_blink = time.time() + random.uniform(2, 5)
        self.hop_t = -1.0
        self.meow_t = -1.0
        self.last_cat_click = -10.0
        self.on_head = False
        self.purr = 0.0
        self.hearts = []
        self.heart_timer = 0.0
        self.ear_twitch = 0.0
        self.flakes = [[self.rnd.uniform(0, 1), self.rnd.uniform(0, 1), self.rnd.uniform(0.04, 0.12)]
                       for _ in range(40)]
        self._make_lights()

        self.meow_snd = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1)
            self.meow_snd = make_meow_sound()
        except Exception:
            self.meow_snd = None
        self.hello_at = time.time() + 1.5

        self.apply_config(cfg)

    # ------------------------------------------------------------ yardimci
    def S(self, v):
        return int(round(v * self.k))

    def P(self, x, y):
        return (self.S(x), self.S(y))

    def to_design(self, mx, my):
        return mx * 960.0 / self.W, my * 540.0 / self.H

    def apply_config(self, cfg):
        self.cfg = cfg
        self.fur = tuple(int(v) for v in hex_rgb(cfg["cat_fur"]))
        self.eyes = tuple(int(v) for v in hex_rgb(cfg["cat_eyes"]))
        self.bow = tuple(int(v) for v in hex_rgb(cfg["cat_bow"]))
        self.bg = self._draw_background(cfg.get("cat_text", ""))

    def _make_lights(self):
        r = self.rnd
        palette = [(255, 60, 60), (255, 200, 60), (80, 255, 120), (90, 160, 255), (255, 120, 220)]
        self.tree_lights = []
        tiers = [((640, 100), 70, 215), ((640, 165), 95, 315), ((640, 245), 115, 430)]
        for (tx, ty), half, base in tiers:
            for _ in range(18):
                v = r.uniform(0.15, 1.0)
                y = ty + (base - ty) * v
                x = tx + r.uniform(-1, 1) * half * v * 0.9
                self.tree_lights.append((x, y, r.choice(palette), r.uniform(0, 6.28), r.uniform(1.5, 4)))
        self.garland = []
        for i in range(32):
            t = i / 31
            x = 15 + 930 * t
            y = 14 + 26 * math.sin(math.pi * ((t * 3) % 1))
            self.garland.append((x, y, palette[i % len(palette)], r.uniform(0, 6.28)))

    # ------------------------------------------------------------ arka plan
    def _font(self, names, size, bold=False):
        for n in names:
            path = pygame.font.match_font(n, bold=bold)
            if path:
                return pygame.font.Font(path, size)
        return pygame.font.SysFont(None, size, bold=bold)

    def _draw_background(self, text):
        s = pygame.Surface((self.VW, self.VH))
        S, P = self.S, self.P
        for y in range(self.VH):
            s.fill(_mix((16, 9, 13), (30, 15, 14), y / self.VH), (0, y, self.VW, 1))
        for x in range(0, 960, 60):  # duvar panelleri
            pygame.draw.line(s, (27, 15, 19), P(x, 0), P(x, 470), max(1, S(2)))
        # zemin
        pygame.draw.rect(s, (48, 27, 16), (0, S(470), self.VW, self.VH - S(470)))
        for y in (485, 505, 528):
            pygame.draw.line(s, (36, 20, 12), P(0, y), P(960, y), max(1, S(2)))

        # pencere
        pygame.draw.rect(s, (8, 14, 36), (*P(735, 50), S(160), S(135)))
        pygame.draw.circle(s, (225, 225, 200), P(860, 80), S(13))
        pygame.draw.circle(s, (8, 14, 36), P(866, 76), S(11))
        pygame.draw.rect(s, (75, 46, 30), (*P(735, 50), S(160), S(135)), S(7))
        pygame.draw.line(s, (75, 46, 30), P(815, 50), P(815, 185), S(5))
        pygame.draw.line(s, (75, 46, 30), P(735, 118), P(895, 118), S(5))
        pygame.draw.rect(s, (220, 225, 235), (*P(738, 175), S(154), S(7)))

        # celenk
        for i in range(28):
            a = i / 28 * 2 * math.pi
            pygame.draw.circle(s, (30, 110, 50) if i % 2 else (20, 85, 40),
                               P(110 + 45 * math.cos(a), 180 + 45 * math.sin(a)), S(13))
        for i in range(9):
            a = i / 9 * 2 * math.pi + 0.3
            pygame.draw.circle(s, (210, 30, 40), P(110 + 47 * math.cos(a), 180 + 47 * math.sin(a)), S(5))
        pygame.draw.polygon(s, (200, 25, 35), [P(110, 225), P(88, 212), P(88, 240)])
        pygame.draw.polygon(s, (200, 25, 35), [P(110, 225), P(132, 212), P(132, 240)])

        # agac
        tiers = [((640, 95), 75, 215), ((640, 160), 100, 315), ((640, 240), 122, 432)]
        pygame.draw.rect(s, (70, 40, 22), (*P(626, 425), S(28), S(40)))
        for (tx, ty), half, base in tiers:
            pygame.draw.polygon(s, (22, 92, 44), [P(tx, ty), P(tx - half, base), P(tx + half, base)])
            pygame.draw.polygon(s, (30, 115, 55), [P(tx, ty + 8), P(tx - half * 0.35, base - 6), P(tx + half * 0.2, base - 6)])
        # hediyeler
        for x, y, w, h, c, rib in ((548, 432, 50, 38, (200, 30, 40), (240, 200, 80)),
                                   (705, 438, 44, 32, (30, 130, 60), (220, 40, 50)),
                                   (605, 448, 34, 24, (50, 90, 200), (240, 240, 240))):
            pygame.draw.rect(s, c, (*P(x, y), S(w), S(h)))
            pygame.draw.rect(s, rib, (*P(x + w / 2 - 3, y), S(6), S(h)))
            pygame.draw.rect(s, rib, (*P(x, y + h / 2 - 3), S(w), S(6)))

        # somine + corap
        pygame.draw.rect(s, (82, 30, 26), (*P(795, 300), S(145), S(170)))
        for yy in range(310, 470, 16):
            pygame.draw.line(s, (60, 20, 18), P(795, yy), P(940, yy), max(1, S(2)))
        pygame.draw.rect(s, (10, 5, 5), (*P(825, 365), S(85), S(105)))
        pygame.draw.rect(s, (95, 58, 36), (*P(782, 288), S(172), S(14)))
        for x, c in ((808, (205, 30, 40)), (862, (30, 140, 60)), (912, (205, 30, 40))):
            pygame.draw.rect(s, c, (*P(x, 302), S(20), S(40)))
            pygame.draw.ellipse(s, c, (*P(x - 2, 330), S(34), S(18)))
            pygame.draw.rect(s, (235, 235, 235), (*P(x - 2, 300), S(24), S(9)))

        # fener
        pygame.draw.rect(s, (60, 48, 36), (*P(58, 390), S(36), S(55)), S(4))
        pygame.draw.polygon(s, (60, 48, 36), [P(52, 392), P(76, 372), P(100, 392)])

        # yazi
        if text:
            f = self._font(["segoescript", "gabriola", "inkfree", "segoeprint", "georgia"], S(48), bold=True)
            img = f.render(text, True, (240, 220, 170))
            s.blit(img, img.get_rect(center=P(self.cx, 62)))
        return s

    # ------------------------------------------------------------ olaylar
    def _cat_hit(self, x, y):
        cx, hy, by = self.cx, self.hy, self.by
        head = ((x - cx) / 125) ** 2 + ((y - hy) / 110) ** 2 < 1 or (abs(x - cx) < 100 and hy - 130 < y < hy - 40)
        body = ((x - cx) / 130) ** 2 + ((y - by) / 130) ** 2 < 1
        return head, head or body

    def on_mouse(self, mx, my, now):
        if self.last_mouse is None or abs(mx - self.last_mouse[0]) + abs(my - self.last_mouse[1]) > 2:
            self.last_move = now
            self.last_mouse = (mx, my)
        x, y = self.to_design(mx, my)
        head, _ = self._cat_hit(x, y)
        self.on_head = head and y < self.hy - 20
        if self.cfg["follow_cursor"] and now - self.last_move < 2.5:
            self.target = np.array([x - self.cx, y - (self.hy - 5)], dtype=float)

    def on_click(self, mx, my, now):
        x, y = self.to_design(mx, my)
        _, cat = self._cat_hit(x, y)
        if not cat:
            return
        if now - self.last_cat_click < 1.6 and self.meow_t < 0:
            self.meow(now)
        elif self.hop_t < 0:
            self.hop_t = 0.0
        self.last_cat_click = now

    def meow(self, now=None):
        self.meow_t = 0.0
        if self.cfg.get("meow_sound") and self.meow_snd is not None:
            try:
                self.meow_snd.play()
            except Exception:
                pass

    def on_beat(self):
        if self.blink_t < 0:
            self.blink_t = 0.0
        self.ear_twitch = 1.0

    # ------------------------------------------------------------ guncelleme
    def update(self, dt, now, audio_level=0.0):
        if self.hello_at and now > self.hello_at:
            self.hello_at = 0
            if self.cfg.get("meow_sound"):
                self.meow(now)

        idle = now - self.last_move > 2.5 or not self.cfg["follow_cursor"]
        if idle and now > self.wander_t:
            self.target = np.array([random.uniform(-500, 500), random.uniform(-250, 250)])
            self.wander_t = now + random.uniform(0.8, 2.5)

        tx = math.tanh(self.target[0] / 300) * 11
        ty = math.tanh(self.target[1] / 200) * 9
        acc = (np.array([tx, ty]) - self.gaze) * 220 - self.gaze_v * 24
        self.gaze_v += acc * dt
        self.gaze += self.gaze_v * dt

        if now > self.next_blink:
            if self.cfg["blink"] and self.blink_t < 0:
                self.blink_t = 0.0
            self.next_blink = now + random.uniform(2.5, 6)
        if self.blink_t >= 0:
            self.blink_t += dt
            if self.blink_t > 0.2:
                self.blink_t = -1
        if self.hop_t >= 0:
            self.hop_t += dt
            if self.hop_t > 0.55:
                self.hop_t = -1
        if self.meow_t >= 0:
            self.meow_t += dt
            if self.meow_t > 1.1:
                self.meow_t = -1
        self.ear_twitch = max(0.0, self.ear_twitch - dt * 4)

        # basinda bekletme -> mirlama + kalpler
        resting = self.on_head and now - self.last_move > 0.4
        self.purr += ((1.0 if resting else 0.0) - self.purr) * min(1, dt * 6)
        if self.purr > 0.6:
            self.heart_timer -= dt
            if self.heart_timer <= 0:
                self.heart_timer = random.uniform(0.25, 0.5)
                self.hearts.append([self.cx + random.uniform(-70, 70), self.hy - 110,
                                    random.uniform(-15, 15), random.uniform(7, 12), 1.0])
        for h in self.hearts:
            h[0] += h[2] * dt + math.sin(now * 3 + h[3]) * 0.3
            h[1] -= 45 * dt
            h[4] -= dt * 0.55
        self.hearts = [h for h in self.hearts if h[4] > 0]

        if self.cfg.get("snow", True):
            for f in self.flakes:
                f[1] += f[2] * dt
                f[0] += math.sin(now + f[2] * 50) * 0.02 * dt
                if f[1] > 1:
                    f[0], f[1] = random.uniform(0, 1), 0.0

    # ------------------------------------------------------------ cizim
    def _heart(self, s, x, y, size, color):
        P, S = self.P, self.S
        pygame.draw.circle(s, color, P(x - size * 0.5, y), max(1, S(size * 0.6)))
        pygame.draw.circle(s, color, P(x + size * 0.5, y), max(1, S(size * 0.6)))
        pygame.draw.polygon(s, color, [P(x - size * 1.08, y + size * 0.2), P(x + size * 1.08, y + size * 0.2),
                                       P(x, y + size * 1.4)])

    def _draw_dynamic_bg(self, s, t):
        P, S = self.P, self.S
        lights_on = self.cfg.get("tree_lights", True)
        # pencerede kar
        if self.cfg.get("snow", True):
            for fx, fy, sp in self.flakes:
                pygame.draw.circle(s, (230, 235, 255), P(742 + fx * 146, 56 + fy * 118), max(1, S(2 if sp > 0.08 else 1.3)))
            pygame.draw.rect(s, (75, 46, 30), (*P(735, 50), S(160), S(135)), S(7))
            pygame.draw.line(s, (75, 46, 30), P(815, 50), P(815, 185), S(5))
            pygame.draw.line(s, (75, 46, 30), P(735, 118), P(895, 118), S(5))
        # somine atesi
        for i in range(7):
            fx = 835 + i * 10 + math.sin(t * 7 + i) * 3
            h = 30 + 18 * (0.5 + 0.5 * math.sin(t * 9 + i * 1.7))
            pygame.draw.polygon(s, (255, 120 + 40 * (i % 2), 20), [P(fx - 8, 470), P(fx + 8, 470), P(fx, 470 - h)])
            pygame.draw.polygon(s, (255, 220, 90), [P(fx - 4, 470), P(fx + 4, 470), P(fx, 470 - h * 0.5)])
        # fener isigi
        g = 0.75 + 0.25 * math.sin(t * 5) * math.sin(t * 2.3)
        pygame.draw.rect(s, _mul((255, 190, 90), g), (*P(63, 395), S(26), S(45)))
        pygame.draw.circle(s, _mul((255, 230, 150), g), P(76, 420), S(7))
        # agac isiklari, yildiz, girlanda
        if lights_on:
            for x, y, c, ph, sp in self.tree_lights:
                b = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * sp + ph))
                pygame.draw.circle(s, _mul(c, b), P(x, y), max(1, S(4)))
            for x, y, c, ph in self.garland:
                b = 0.3 + 0.7 * (0.5 + 0.5 * math.sin(t * 2.5 + ph))
                pygame.draw.circle(s, _mul(c, b), P(x, y), max(1, S(4)))
        star = 0.7 + 0.3 * math.sin(t * 3)
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 18 if i % 2 == 0 else 8
            pts.append(P(640 + r * math.cos(a), 92 + r * math.sin(a)))
        pygame.draw.polygon(s, _mul((255, 215, 80), star), pts)

    def _draw_cat(self, s, now):
        P, S = self.P, self.S
        F = self.fur
        dark = _mul(F, 0.55)
        light = _mix(F, (255, 255, 255), 0.45)
        pink = (240, 150, 170)

        hop = math.sin(math.pi * self.hop_t / 0.55) if self.hop_t >= 0 else 0.0
        oy = -hop * 45
        ox = math.sin(now * 55) * 1.2 * self.purr
        cx, hy, by = self.cx + ox, self.hy + oy, self.by + oy * 0.85
        hx = cx + self.gaze[0] * 0.5
        hyy = hy + self.gaze[1] * 0.4

        # kuyruk
        sway = math.sin(now * 1.6) * 0.6
        pts = []
        for i in range(16):
            u = i / 15
            pts.append((cx + 95 + 95 * u + 25 * math.sin(u * 2.5 + sway), by + 70 - 170 * u * u))
        for i, (x, y) in enumerate(pts):
            pygame.draw.circle(s, dark if (i // 3) % 2 else F, P(x, y), S(13 - i * 0.25))

        # govde
        pygame.draw.ellipse(s, F, (*P(cx - 128, by - 115), S(256), S(250)))
        for i in (-1, 1):
            for j in range(3):
                pygame.draw.arc(s, dark, (*P(cx - 128 + (0 if i < 0 else 196) - 10 * i, by - 60 + j * 38), S(70), S(40)),
                                0.3 if i < 0 else 2.0, 1.2 if i < 0 else 2.9, max(1, S(5)))
        pygame.draw.ellipse(s, light, (*P(cx - 58, by - 70), S(116), S(170)))
        # patiler
        for px in (cx - 72, cx + 12):
            pygame.draw.ellipse(s, light, (*P(px, by + 98), S(60), S(36)))
            for k in range(1, 3):
                pygame.draw.line(s, dark, P(px + k * 20, by + 104), P(px + k * 20, by + 118), max(1, S(2)))

        # kulaklar
        tw = self.ear_twitch * 8
        for side in (-1, 1):
            outer = [P(hx + side * 108, hyy - 35), P(hx + side * (98 + tw), hyy - 132), P(hx + side * 34, hyy - 82)]
            inner = [P(hx + side * 95, hyy - 45), P(hx + side * (91 + tw), hyy - 112), P(hx + side * 52, hyy - 78)]
            pygame.draw.polygon(s, F, outer)
            pygame.draw.polygon(s, pink, inner)

        # bas
        pygame.draw.ellipse(s, F, (*P(hx - 122, hyy - 100), S(244), S(195)))
        for side in (-1, 1):
            pygame.draw.ellipse(s, F, (*P(hx + side * 95 - 38, hyy - 5), S(76), S(62)))
        for dx, top in ((0, 100), (-28, 94), (28, 94)):
            pygame.draw.line(s, dark, P(hx + dx, hyy - top), P(hx + dx * 0.8, hyy - 58), max(1, S(6)))
        for side in (-1, 1):
            for j in range(3):
                pygame.draw.line(s, dark, P(hx + side * 128, hyy + j * 13 - 2), P(hx + side * 92, hyy + j * 10 + 4), max(1, S(4)))
        pygame.draw.ellipse(s, light, (*P(hx - 48, hyy + 12), S(96), S(58)))

        # gozler
        happy = max(self.purr, hop)
        blink = self.blink_t >= 0
        for side in (-1, 1):
            ex, ey = hx + side * 50, hyy - 8
            if happy > 0.5:
                pygame.draw.lines(s, (25, 15, 20), False, [P(ex - 27, ey + 8), P(ex, ey - 14), P(ex + 27, ey + 8)], max(2, S(9)))
                pygame.draw.ellipse(s, (240, 120, 150), (*P(ex - 22, ey + 18), S(44), S(16)))
            elif blink:
                pygame.draw.arc(s, (35, 25, 30), (*P(ex - 28, ey - 14), S(56), S(28)), math.pi, 2 * math.pi, max(1, S(5)))
            else:
                pygame.draw.ellipse(s, _mul(self.eyes, 0.45), (*P(ex - 32, ey - 35), S(64), S(70)))
                pygame.draw.ellipse(s, self.eyes, (*P(ex - 29, ey - 32), S(58), S(64)))
                gx, gy = self.gaze
                pw = 12 if self.meow_t < 0 else 16
                pygame.draw.ellipse(s, (8, 8, 10), (*P(ex + gx - pw, ey + gy - 22), S(pw * 2), S(44)))
                pygame.draw.circle(s, (255, 255, 255), P(ex + gx - 9, ey + gy - 12), S(8))
                pygame.draw.circle(s, (255, 255, 255), P(ex + gx + 9, ey + gy + 11), S(4))

        # burun + agiz
        pygame.draw.polygon(s, pink, [P(hx - 11, hyy + 22), P(hx + 11, hyy + 22), P(hx, hyy + 33)])
        m = math.sin(math.pi * min(1, self.meow_t / 0.8)) if self.meow_t >= 0 else 0.0
        if m > 0.05:
            pygame.draw.ellipse(s, (70, 12, 25), (*P(hx - 15, hyy + 34), S(30), S(10 + 26 * m)))
            pygame.draw.ellipse(s, (240, 120, 150), (*P(hx - 9, hyy + 34 + 16 * m), S(18), S(8 + 6 * m)))
        else:
            pygame.draw.lines(s, (40, 25, 30), False, [P(hx - 18, hyy + 37), P(hx - 8, hyy + 42), P(hx, hyy + 33),
                                                       P(hx + 8, hyy + 42), P(hx + 18, hyy + 37)], max(1, S(3)))
        # biyiklar
        for side in (-1, 1):
            for j in range(3):
                pygame.draw.line(s, (215, 215, 220), P(hx + side * 42, hyy + 27 + j * 7),
                                 P(hx + side * 135, hyy + 12 + j * 16), max(1, S(2)))

        # papyon
        nb = hyy + 95
        pygame.draw.polygon(s, self.bow, [P(hx, nb), P(hx - 48, nb - 22), P(hx - 48, nb + 22)])
        pygame.draw.polygon(s, self.bow, [P(hx, nb), P(hx + 48, nb - 22), P(hx + 48, nb + 22)])
        pygame.draw.polygon(s, _mul(self.bow, 0.75), [P(hx - 6, nb), P(hx - 22, nb + 40), P(hx - 8, nb + 36)])
        pygame.draw.polygon(s, _mul(self.bow, 0.75), [P(hx + 6, nb), P(hx + 22, nb + 40), P(hx + 8, nb + 36)])
        pygame.draw.circle(s, _mul(self.bow, 1.2), P(hx, nb), S(11))

        # kalpler
        for x, y, _, size, life in self.hearts:
            self._heart(s, x, y, size, _mul((255, 105, 170), min(1, life * 1.5)))

        # miyav balonu
        if m > 0.05:
            if self.text_cache is None:
                f = self._font(["consolas", "couriernew"], self.S(34), bold=True)
                self.text_cache = f.render("meow!", True, (255, 160, 210))
            img = self.text_cache
            s.blit(img, img.get_rect(center=P(hx + 150, hyy - 135 - 10 * m)))

    def render(self, now):
        t = now - self.t0
        s = self.canvas
        s.blit(self.bg, (0, 0))
        self._draw_dynamic_bg(s, t)
        self._draw_cat(s, now)

        pygame.transform.smoothscale(s, (self.cols, self.rows), self.small)
        arr = pygame.surfarray.pixels3d(self.small).transpose(1, 0, 2).astype(np.float32)
        lum = arr.max(-1) / 255.0
        # koyu alanlari daha koyu (temiz arka plan), parlak alanlari yogun karakter yap
        inten = lum ** 1.35 + 0.03 * (np.random.random(lum.shape).astype(np.float32) - 0.5)
        inten = np.clip(inten, 0, 1)
        # compose() rengi (0.35 + 0.65*yogunluk) ile karartiyor; bunu telafi edip doygunlugu artir
        col = arr * (1.5 / (0.35 + 0.65 * inten))[..., None]
        return self.compose(inten, col)
