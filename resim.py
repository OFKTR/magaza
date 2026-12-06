"""NOVER - ürün fotoğraflarını hızlandırma.

Bayinin fotoğrafları 2000x3000 piksel ve yüzlerce KB. Bu modül her fotoğrafı bir kez indirir,
WebP'ye çevirip küçültür ve site/r/ klasörüne koyar:
  r/<kod>.webp    : ürün detayında gösterilen, en fazla 1000 px genişlik
  r/<kod>-k.webp  : vitrin kartı için 480 px genişlik (sadece ilk fotoğraf)
İndirilenler .resim_onbellek/ içinde saklanır (GitHub Actions cache ile turdan tura taşınır),
böylece her 3 saatte bir sadece yeni fotoğraflar indirilir.
Bir fotoğraf indirilemezse ürünün orijinal adresi (https'e çevrilerek) kullanılır.
"""
import hashlib
import io
import os
import shutil
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BUYUK_GEN, KUCUK_GEN = 1000, 480
KALITE_BUYUK, KALITE_KUCUK = 76, 72


def _kod(url):
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def _https(url):
    return "https://" + url[7:] if url.startswith("http://") else url


def _indir(url):
    son_hata = None
    for u in (_https(url), url):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 NOVER-katalog"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as e:
            son_hata = e
    raise son_hata


def _kucult(veri, gen, kalite):
    from PIL import Image
    im = Image.open(io.BytesIO(veri))
    im = im.convert("RGBA") if im.mode in ("P", "LA") else im
    if im.mode == "RGBA":  # şeffaf arka planı beyaza çevir
        zemin = Image.new("RGB", im.size, (255, 255, 255))
        zemin.paste(im, mask=im.split()[-1])
        im = zemin
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if im.width > gen:
        im = im.resize((gen, round(im.height * gen / im.width)), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "WEBP", quality=kalite, method=5)
    return out.getvalue()


def _isle(is_):
    url, kod, kucuk_da, onbellek = is_
    b = os.path.join(onbellek, kod + ".webp")
    k = os.path.join(onbellek, kod + "-k.webp")
    if os.path.exists(b) and (not kucuk_da or os.path.exists(k)):
        return url, True, False
    try:
        veri = _indir(url)
        if not os.path.exists(b):
            with open(b, "wb") as f:
                f.write(_kucult(veri, BUYUK_GEN, KALITE_BUYUK))
        if kucuk_da and not os.path.exists(k):
            with open(k, "wb") as f:
                f.write(_kucult(veri, KUCUK_GEN, KALITE_KUCUK))
        return url, True, True
    except Exception as e:
        return url, False, str(e)[:120]


def hizlandir(urunler, kok, site_klasoru, en_fazla_yeni=4000):
    onbellek = os.path.join(kok, ".resim_onbellek")
    os.makedirs(onbellek, exist_ok=True)
    hedef = os.path.join(site_klasoru, "r")
    shutil.rmtree(hedef, ignore_errors=True)
    os.makedirs(hedef, exist_ok=True)

    isler, gorulen = [], {}
    for u in urunler:
        for i, url in enumerate(u.get("resim") or []):
            kucuk = i == 0
            if url in gorulen:
                gorulen[url] = gorulen[url] or kucuk
            else:
                gorulen[url] = kucuk
    for url, kucuk in gorulen.items():
        isler.append((url, _kod(url), kucuk, onbellek))

    basarili, yeni, hata = set(), 0, []
    with ThreadPoolExecutor(max_workers=16) as ex:
        for url, ok, bilgi in ex.map(_isle, isler[:en_fazla_yeni * 3]):
            if ok:
                basarili.add(url)
                yeni += 1 if bilgi else 0
            else:
                hata.append((url, bilgi))

    toplam_kb = 0
    for u in urunler:
        yeni_liste = []
        for i, url in enumerate(u.get("resim") or []):
            kod = _kod(url)
            if url in basarili:
                for son in (".webp", "-k.webp"):
                    kaynak = os.path.join(onbellek, kod + son)
                    hedef_dosya = os.path.join(hedef, kod + son)
                    if os.path.exists(kaynak) and not os.path.exists(hedef_dosya):
                        shutil.copyfile(kaynak, hedef_dosya)
                        toplam_kb += os.path.getsize(kaynak) // 1024
                yeni_liste.append(f"/r/{kod}.webp")
                if i == 0:
                    u["kucuk"] = f"/r/{kod}-k.webp"
            else:
                yeni_liste.append(_https(url))
        u["resim"] = yeni_liste

    # Önbellekte artık kullanılmayan dosyaları temizle (önbellek şişmesin)
    kullanilan = {_kod(x) for x in gorulen}
    for ad in os.listdir(onbellek):
        yol = os.path.join(onbellek, ad)
        if os.path.isdir(yol):  # ör. skec.py'nin ses/ klasörü: resim değil, dokunma
            continue
        if ad.split("-")[0].split(".")[0] not in kullanilan:
            os.remove(yol)

    print(f"Resimler: {len(basarili)}/{len(isler)} hazır ({yeni} yeni indirildi), site/r toplam ~{toplam_kb // 1024} MB")
    for url, bilgi in hata[:5]:
        print(f"  indirilemedi: {url} ({bilgi})")
