"""
ASCII Wallpaper - tek giris noktasi (exe bunu calistirir)

  ASCIIWallpaper.exe               -> kontrol paneli
  ASCIIWallpaper.exe --wallpaper   -> duvar kagidi (Windows acilisinda bu calisir)
  ASCIIWallpaper.exe --window      -> pencerede onizleme
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run():
    args = sys.argv[1:]
    if "--wallpaper" in args or "--window" in args:
        import ascii_eye
        ascii_eye.main(args)
    else:
        from eye_gui import App
        App().mainloop()


if __name__ == "__main__":
    run()
