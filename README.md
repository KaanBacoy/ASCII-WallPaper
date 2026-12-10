# ASCII Wallpaper

Windows için interaktif, ASCII karakterlerden oluşan canlı duvar kağıtları. Duvar kağıdı masaüstü ikonlarının **arkasında** çalışır; fareye, tıklamalara ve sese tepki verir. Renkler ve ayarlar bir kontrol panelinden canlı olarak değiştirilir.

![ikon](icon.png)

## Sahneler

### 👁 Göz
Ekranın ortasında kızıl bir göz.

| Etkileşim | Tepki |
|---|---|
| Kendi haline bırakınca | Etrafa bakınır |
| Fareyi hareket ettirince | İmleci takip eder |
| İmleç gözün üstündeyken | Kısılır, göz bebeği dikey yarık olur |
| Göze tıklayınca | İrkilir |
| Hızlı tıklama (1 sn'de 3+) | Glitch fırtınası |
| Ses / müzik çalarken | Ritme göre göz kırpar |

### 🐱 Kedi
Noel odasında oturan sevimli bir tekir kedi: yılbaşı ağacı, şömine, karlı pencere, çelenk.

| Etkileşim | Tepki |
|---|---|
| Kendi haline bırakınca | Etrafa bakınır |
| Fareyi hareket ettirince | Gözleri imleci takip eder |
| Kediye tıklayınca | Mutlu bir zıplama yapar |
| Hemen tekrar tıklayınca | Miyavlar |
| İmleci başında bekletince | Mırlar, kalpler çıkar |
| Açılışta (miyav sesi açıksa) | "Merhaba" diye miyavlar |

## Kurulum

### Hazır exe ile (önerilen)
1. `dist\ASCIIWallpaper.exe` dosyasını istediğin bir klasöre koy.
2. Çift tıkla, kontrol paneli açılır.
3. **Başlat**'a bas.

Python kurulu olması gerekmez.

### Kaynak koddan
Python 3.10+ gerekir.

```powershell
pip install -r requirements.txt
```

Ardından `Panel.pyw` dosyasına çift tıkla ya da:

```powershell
python app.py
```

## Kontrol paneli

- **Sahne:** Göz / Kedi.
- **Renkler:** Hazır temalar ve tek tek renk seçimi.
  - Göz temaları: Kızıl, Buz Mavisi, Zehir, Mor, Altın.
  - Kedi renkleri: Gri tekir, Turuncu, Kara kedi, Kar beyazı.
- **Görünüm:** Göz boyutu, karakter boyutu (küçük = daha detaylı ama daha ağır), arka plan parlaklığı, kan damlaları, damarlar, glitch, kar yağışı, yılbaşı ışıkları, kedi sahnesindeki yazı.
- **Davranış:** İmleci takip etme, rastgele göz kırpma, sese tepki verme.
- **Windows açılışında otomatik başlat:** Bilgisayar açılınca duvar kağıdı panel açılmadan doğrudan başlar.
- **Önizle:** Duvar kağıdını normal bir pencerede gösterir.

Panelde yapılan her değişiklik çalışan duvar kağıdına anında uygulanır, yeniden başlatmak gerekmez. Paneli kapatınca duvar kağıdı çalışmaya devam eder.

### Performans modu

Duraklatıldığında hiç çizim yapılmaz, işlemci/ekran kartı kullanımı neredeyse sıfıra iner.

| Mod | Ne zaman oynar |
|---|---|
| **Kapalı** | Her zaman |
| **Akıllı** (varsayılan) | Masaüstü görünürken. Tam ekran oyun/video, büyütülmüş ya da ekranı kaplayan yan yana pencereler varken durur. |
| **Maksimum tasarruf** | Sadece masaüstü seçiliyken. Başka bir pencereye geçince durur. |

FPS sınırı 10–60 arasında ayarlanabilir; düşük FPS daha az işlemci kullanır.

## Kapatma

- Kontrol panelinde **Durdur**, ya da
- Her yerden **Ctrl + Alt + Q**

Kapanınca normal duvar kağıdın geri gelir.

## Komut satırı

| Komut | Ne yapar |
|---|---|
| `ASCIIWallpaper.exe` | Kontrol panelini açar |
| `ASCIIWallpaper.exe --wallpaper` | Duvar kağıdını doğrudan başlatır (açılışta bu çalışır) |
| `ASCIIWallpaper.exe --window --size 1280x720` | Pencerede önizleme (ESC ile çıkış) |

Kaynak koddan çalıştırırken aynı seçenekler `python ascii_eye.py` ile kullanılabilir (`--wallpaper` varsayılandır).

## Exe'yi yeniden derleme

Kodu değiştirdikten sonra:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

Bu komut gerekli paketleri kurar, ikonu üretir ve PyInstaller ile tek dosyalık `dist\ASCIIWallpaper.exe` oluşturur.

## Dosyalar

| Dosya | Açıklama |
|---|---|
| `app.py` | Giriş noktası: argümansız paneli, `--wallpaper` / `--window` ile duvar kağıdını açar |
| `ascii_eye.py` | Duvar kağıdı motoru: masaüstüne yerleşme, ASCII çizim, performans modu, göz sahnesi |
| `cat_scene.py` | Kedi sahnesi (miyav sesi kod içinde üretilir) |
| `eye_gui.py` | Kontrol paneli (tkinter) |
| `Panel.pyw` | Kaynak koddan paneli konsolsuz açar |
| `make_icon.py` | `icon.ico` / `icon.png` üretir |
| `build.ps1` | Exe derleme betiği |
| `requirements.txt` | Python bağımlılıkları |

Ayarlar `%APPDATA%\ASCIIWallpaper\settings.json` içinde tutulur. Panelde **Varsayılanlar** butonu ayarları sıfırlar.

## Sorun giderme

- **Başlat'a basıyorum ama bir şey olmuyor:** Aynı anda yalnızca bir duvar kağıdı çalışabilir. Arkada eski bir kopya açık kalmış olabilir; Ctrl+Alt+Q ile kapatıp tekrar dene. Görev Yöneticisi'nde `ASCIIWallpaper.exe` ya da `pythonw.exe` kalmışsa onu sonlandır.
- **"Sese tepki ver" gri görünüyor:** Kaynak koddan çalıştırıyorsan `pip install pyaudiowpatch` ile kur. Exe'de bu paket zaten içinde.
- **Duvar kağıdı kasıyor:** Karakter boyutunu büyüt, FPS sınırını düşür ya da performans modunu "Akıllı" yap.
- **Birden fazla monitör:** Duvar kağıdı ana monitörde görünür; diğer monitörlerde normal duvar kağıdın kalır.
- **Açılışta gelmiyor:** Exe'yi taşıdıysan paneli bir kez aç; başlangıç kaydındaki yol kendiliğinden güncellenir. Kayıt `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` altında `ASCIIWallpaper` adıyla tutulur.

## Gereksinimler

- Windows 10 / 11 (Windows 11 24H2 ve sonrasının yeni masaüstü yapısı dahil)
- Kaynak koddan çalıştırmak için: Python 3.10+, `pygame`, `numpy`, isteğe bağlı `pyaudiowpatch`; derlemek için ayrıca `pyinstaller` ve `pillow`
