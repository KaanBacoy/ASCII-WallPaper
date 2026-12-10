"""icon.ico uretir: siyah zemin uzerinde kirmizi goz."""
import math
import os

from PIL import Image, ImageDraw

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, S - 8, S - 8), radius=48, fill=(12, 10, 12, 255), outline=(60, 10, 14, 255), width=6)

# badem seklinde goz
pts_top, pts_bot = [], []
for i in range(61):
    u = -1 + 2 * i / 60
    h = 62 * (1 - u * u) ** 0.8
    x = S / 2 + u * 108
    pts_top.append((x, S / 2 - h))
    pts_bot.append((x, S / 2 + h * 0.9))
d.polygon(pts_top + pts_bot[::-1], fill=(220, 210, 210, 255))
d.ellipse((S / 2 - 58, S / 2 - 58, S / 2 + 58, S / 2 + 58), fill=(215, 22, 32, 255))
for a in range(0, 360, 15):  # iris lifleri
    r = math.radians(a)
    d.line((S / 2 + 26 * math.cos(r), S / 2 + 26 * math.sin(r), S / 2 + 55 * math.cos(r), S / 2 + 55 * math.sin(r)),
           fill=(150, 10, 20, 255), width=3)
d.ellipse((S / 2 - 22, S / 2 - 34, S / 2 + 22, S / 2 + 34), fill=(8, 0, 0, 255))
d.ellipse((S / 2 - 40, S / 2 - 40, S / 2 - 22, S / 2 - 22), fill=(255, 240, 240, 255))
# goz kapagi kesimi (bademin disini temizle)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).polygon(pts_top + pts_bot[::-1], fill=255)
bg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
bd = ImageDraw.Draw(bg)
bd.rounded_rectangle((8, 8, S - 8, S - 8), radius=48, fill=(12, 10, 12, 255), outline=(60, 10, 14, 255), width=6)
bg.paste(img, (0, 0), mask)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
bg.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
bg.save(out.replace(".ico", ".png"))
print("yazildi:", out)
