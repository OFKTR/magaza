"""Gerçek ürünlerle önizleme (sadece geliştirme için; site yayınını etkilemez).
python onizleme.py tablo            -> ürün fotoğraflarının açılarını gösteren tablo
python onizleme.py video <tur...>   -> reel_motor/skec formatlarından kare tabloları + mp4
Çıktılar onizleme_cikti/ klasörüne, oradan 'onizleme' dalına gider.
"""
import json
import os
import sys
import urllib.request

from PIL import Image, ImageDraw

KOK = os.path.dirname(os.path.abspath(__file__))
CIKTI = os.path.join(KOK, "onizleme_cikti")
SITE = "https://noverayakkabi.com"
os.makedirs(CIKTI, exist_ok=True)
os.makedirs(os.path.join(KOK, "site"), exist_ok=True)


def canli_veri():
    req = urllib.request.Request(SITE + "/urunler.json", headers={"User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    for u in d["urunler"]:
        u["resim"] = [(SITE + r if r.startswith("/") else r) for r in u.get("resim") or []]
    json.dump(d, open(os.path.join(KOK, "site", "urunler.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return d


def tablo(d):
    import reels as R
    import hikaye as Hk
    ail = {}
    for u in d["urunler"]:
        if u.get("stok", 0) > 0:
            ail.setdefault(Hk.aile(u), []).append(u)
    secim = list(ail.values())[:: max(1, len(ail) // 24)][:24]
    satirlar = []
    for us in secim:
        u = us[0]
        foto = [R.yerel_resim(r) for r in u.get("resim", [])[:6]]
        satirlar.append((u, [f for f in foto if f]))
    hw = 200
    im = Image.new("RGB", (hw * 7, hw * len(satirlar)), "white")
    dr = ImageDraw.Draw(im)
    for i, (u, fs) in enumerate(satirlar):
        dr.text((5, i * hw + 5), (u.get("ad", "")[:30] + f"\n{len(u.get('resim', []))} foto\n{u.get('cins','')}\n{u.get('kat','')}"), fill="black")
        for k, f in enumerate(fs):
            t = Image.open(f).convert("RGB")
            t.thumbnail((hw - 6, hw - 6))
            im.paste(t, ((k + 1) * hw, i * hw))
    im.save(os.path.join(CIKTI, "tablo.jpg"), quality=80)
    sayac = {}
    for u in d["urunler"]:
        n = len(u.get("resim") or [])
        sayac[n] = sayac.get(n, 0) + 1
    open(os.path.join(CIKTI, "ozet.txt"), "w").write(f"ürün: {len(d['urunler'])}\nfoto sayısı dağılımı: {sorted(sayac.items())}\nörnek ürün: {json.dumps(d['urunler'][0], ensure_ascii=False)[:1500]}\n")


def video(d, turler):
    import reel_motor as M
    from datetime import datetime
    ail = M.aileler(d["urunler"])
    ay = datetime.now().month
    kullanilan = set()
    for tur in turler:
        cins = None
        if ":" in tur:
            tur, cins = tur.split(":")
        v = {"tur": tur, "cins": cins, "dosya": tur}
        k, us = M.sec(ail, v, kullanilan)
        kullanilan.update(k)
        if not us:
            continue
        out = os.path.join(CIKTI, f"{tur}-{cins or 'hepsi'}.mp4")
        M.uret(tur, us, "0505 037 47 19", "nover.ayakkabi", out, None, ay)
        import subprocess
        ff = __import__("reels").ffmpeg_yolu()
        subprocess.run([ff, "-v", "error", "-y", "-i", out, "-vf", "fps=1.5,scale=216:384,tile=8x3", "-frames:v", "1",
                        out.replace(".mp4", ".jpg")])


ADAYLAR = [("tr-TR-EmelNeural", "k"), ("en-US-AvaMultilingualNeural", "k"), ("en-US-EmmaMultilingualNeural", "k"),
           ("de-DE-SeraphinaMultilingualNeural", "k"), ("fr-FR-VivienneMultilingualNeural", "k"),
           ("tr-TR-AhmetNeural", "e"), ("en-US-AndrewMultilingualNeural", "e"), ("en-US-BrianMultilingualNeural", "e"),
           ("de-DE-FlorianMultilingualNeural", "e"), ("fr-FR-RemyMultilingualNeural", "e")]
METIN = {"k": "Kış geldi, ayaklar üşümesin. Bu, Nadia bot. Vegan deriden yapılmış, içi pamuk astarlı, tabanı da ortopedik. "
              "Dört farklı rengi var. Fiyatı bin altı yüz kırk dokuz lira. Kapıda ödüyorsun, kargo da bizden.",
         "e": "Hem kotla hem kumaş pantolonla giyebileceğin bir model. Bu, Loafer Pelle. Vegan deriden yapılmış, "
              "içi pamuk astarlı, tabanı da ortopedik. Fiyatı bin beş yüz doksan dokuz lira. Kapıda ödüyorsun, kargo da bizden."}


def sesler():
    import asyncio
    import edge_tts
    for i, (v, c) in enumerate(ADAYLAR, 1):
        yol = os.path.join(CIKTI, f"ses-{i:02d}-{'kadin' if c == 'k' else 'erkek'}-{v.split('-')[2].replace('Neural', '')}.mp3")
        try:
            asyncio.run(edge_tts.Communicate(METIN[c], v).save(yol))
            print("ok", yol)
        except Exception as e:
            print("HATA", v, e)


def gorseller():
    """hikaye.py ve gunluk.py'yi canlı veriyle çalıştır, çıkan görselleri tablolara diz."""
    import glob
    import subprocess
    import hikaye as Hk
    import reels as R
    veri = json.load(open(os.path.join(KOK, "site", "urunler.json"), encoding="utf-8"))
    us = veri["urunler"]
    print("TANI: ürün", len(us), "kat örnekleri", sorted({u.get("kat") for u in us})[:12])
    print("TANI: ilk resim", us[0].get("resim", [])[:1], "->", Hk.foto_bul(us[0]))
    for betik in ("hikaye.py", "gunluk.py"):
        subprocess.run([sys.executable, betik], cwd=KOK, timeout=1200)
    for klasor in ("hikaye", "gunluk"):
        dosyalar = sorted(glob.glob(os.path.join(KOK, "site", klasor, "*.jpg")))[:40]
        if not dosyalar:
            continue
        tw, th = 216, 384
        n = len(dosyalar)
        kol = 8
        im = Image.new("RGB", (kol * tw, ((n + kol - 1) // kol) * th), "white")
        for i, f in enumerate(dosyalar):
            t = Image.open(f).convert("RGB")
            t.thumbnail((tw, th))
            im.paste(t, ((i % kol) * tw, (i // kol) * th))
        im.save(os.path.join(CIKTI, f"{klasor}.jpg"), quality=82)
        open(os.path.join(CIKTI, f"{klasor}.txt"), "w").write("\n".join(os.path.basename(f) for f in dosyalar))


if __name__ == "__main__":
    if sys.argv[1] == "gorseller":
        canli_veri()
        gorseller()
        sys.exit(0)
    if sys.argv[1] == "sesler":
        sesler()
        sys.exit(0)
    d = canli_veri()
    if sys.argv[1] == "tablo":
        tablo(d)
    elif sys.argv[1] == "video":
        video(d, sys.argv[2:])
