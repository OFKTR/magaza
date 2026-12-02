"""NOVER - dikkat çeken / komik / yorum yazdıran Reels videoları (satış odaklı).

Formatlar (reels.json -> "tur"):
  fiyat_tahmin   "Bu botun fiyatını tahmin et" -> 3-2-1 -> fiyat damgası          (yorum yazdırır)
  renk_karakter  "Rengini seç, karakterini söyleyeyim" -> her renge komik yorum     (yorum + paylaşım)
  birini_sec     "Sadece birini seçebilirsin" 3 tur, 1 mi 2 mi?                      (yorum yazdırır)
  geri_sayim     "Bu kış dolabında olması gereken 5 bot" 5 -> 1                        (izlenme süresi)
  anne           Annem: "O ayakkabıyla çıkma" -> 2 gün sonra: "Nereden aldın?"         (paylaşım/etiket)
  pov            "POV: İlk kar yağdı ve sen hazırsın" hızlı kesitler                   (izlenme süresi)
Her video satış kartıyla biter: fiyat, kapıda ödeme, ücretsiz kargo, WhatsApp, takip et.
Müzik eklenmez: Instagram'da paylaşırken uygulamadan popüler bir ses eklenir.
"""
import json
import math
import os
import re
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw

import reels as R
import hikaye as Hk

W, H, FPS = R.W, R.H, 25
BEYAZ, KOYU, KREM, VURGU = (255, 255, 255), (20, 18, 16), (243, 237, 229), (214, 180, 138)
KIRMIZI, SARI, GRI = (226, 62, 45), (255, 214, 64), (120, 112, 104)
# Instagram arayüzü: üstte ~180 px, altta ~420 px açıklama, sağda butonlar -> önemli her şey bu kutuda
UST, ALT = 190, 1500


def F(b, kalin=True):
    return R.font("Poppins-Bold.ttf" if kalin else "Poppins-Medium.ttf", b)


# ---------- küçük yardımcılar ----------
def pop(t, d=0.32):
    """0 -> 1, hafif taşarak (easeOutBack)."""
    if t <= 0:
        return 0.0
    x = min(1.0, t / d) - 1
    return 1 + 2.70158 * x ** 3 + 1.70158 * x ** 2


def yazi(metin, boy, renk, zemin=None, gen=W - 160, kalin=True, ara=1.2, pad=(26, 10)):
    """Ortalanmış çok satırlı yazı (RGBA). zemin verilirse her satırın arkasına renkli kutu."""
    f = F(boy, kalin)
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    satirlar = R.satir_bol(olc, metin, f, gen)
    lh = int(boy * ara)
    gl = [olc.textlength(s, font=f) for s in satirlar]
    gw = int(max(gl)) + pad[0] * 2
    im = Image.new("RGBA", (gw, lh * len(satirlar) + pad[1] * 2), (0, 0, 0, 0))
    c = ImageDraw.Draw(im)
    if zemin:
        for i, w in enumerate(gl):
            y = pad[1] + i * lh
            c.rounded_rectangle(((gw - w) / 2 - pad[0], y - 2, (gw + w) / 2 + pad[0], y + lh + 2), 16, fill=zemin)
    for i, s in enumerate(satirlar):
        c.text((gw / 2, pad[1] + i * lh + lh / 2), s, font=f, fill=renk, anchor="mm")
    return im


def koy(zemin, im, cx, y=None, cy=None, olcek=1.0, aci=0):
    """RGBA'yı yapıştır: y = üst kenar ya da cy = merkez."""
    if olcek <= 0.02:
        return
    if olcek != 1:
        im = im.resize((max(1, int(im.width * olcek)), max(1, int(im.height * olcek))), Image.BILINEAR)
    if aci:
        im = im.rotate(aci, Image.BICUBIC, expand=True)
    if cy is None:
        cy = y + im.height / 2
    zemin.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


_FOTO = {}


def urun_foto(yol, bw, bh):
    """Beyaz kenarları kırpılmış, kutuya sığdırılmış ürün fotoğrafı (RGB, beyaz zemin)."""
    k = (yol, bw, bh)
    if k in _FOTO:
        return _FOTO[k]
    im = Image.open(yol).convert("RGB")
    fark = ImageChops.difference(im, Image.new("RGB", im.size, BEYAZ)).convert("L").point(lambda p: 255 if p > 22 else 0)
    kutu = fark.getbbox()
    if kutu:
        p = int(0.04 * max(im.size))
        im = im.crop((max(0, kutu[0] - p), max(0, kutu[1] - p), min(im.width, kutu[2] + p), min(im.height, kutu[3] + p)))
    o = min(bw / im.width, bh / im.height)
    im = im.resize((max(1, int(im.width * o)), max(1, int(im.height * o))), Image.LANCZOS)
    _FOTO[k] = im
    return im


def urun_koy(zemin, yol, kutu, t=0.0, d=1.0, zoom=0.06, olcek=1.0):
    x0, y0, x1, y1 = kutu
    im = urun_foto(yol, int((x1 - x0) * 0.94), int((y1 - y0) * 0.94))
    s = (1 + zoom * min(1.0, t / max(d, 0.01))) * olcek
    if s <= 0.02:
        return
    if abs(s - 1) > 0.002:
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BILINEAR)
    zemin.paste(im, (int((x0 + x1) / 2 - im.width / 2), int((y0 + y1) / 2 - im.height / 2)))


def kart_foto(yol, w, h):
    """Koyu zemin için beyaz yuvarlak köşeli kart içinde ürün (RGBA)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 26, fill=255)
    im.paste(Image.new("RGBA", (w, h), BEYAZ + (255,)), (0, 0), m)
    f = urun_foto(yol, int(w * 0.88), int(h * 0.88))
    im.paste(f, ((w - f.width) // 2, (h - f.height) // 2))
    return im


def fiyat_etiketi(fiyat, psf=0):
    f = F(92)
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    t = R.tl(fiyat)
    w = int(olc.textlength(t, font=f)) + 90
    ust = 58 if psf and psf > fiyat else 0
    im = Image.new("RGBA", (w, 150 + ust), (0, 0, 0, 0))
    c = ImageDraw.Draw(im)
    c.rounded_rectangle((0, 0, w - 1, 150 + ust - 1), 30, fill=KIRMIZI)
    if ust:
        e = R.tl(psf)
        fe = F(42, False)
        c.text((w / 2, 40), e, font=fe, fill=(255, 225, 220), anchor="mm")
        ew = c.textlength(e, font=fe)
        c.line((w / 2 - ew / 2 - 6, 44, w / 2 + ew / 2 + 6, 36), fill=BEYAZ, width=5)
    c.text((w / 2, ust + 75), t, font=f, fill=BEYAZ, anchor="mm")
    return im


def guven_cipi(koyu_zemin=False):
    return yazi("Kapıda ödeme · Ücretsiz kargo", 44, KOYU if koyu_zemin else KREM, zemin=VURGU if koyu_zemin else KOYU, pad=(30, 14))


def tur_adi(u):
    m = R.kucuk((u.get("ad", "") + " " + u.get("kat", "")))
    for k, a in (("çizme", "çizme"), ("cizme", "çizme"), ("babet", "babet"), ("terlik", "terlik"), ("sandalet", "sandalet")):
        if k in m:
            return a
    if re.search(r"\bbot\b|postal", m):
        return "bot"
    return "ayakkabı"


IYELIK = {"bot": "botun", "çizme": "çizmenin", "babet": "babetin", "terlik": "terliğin", "sandalet": "sandaletin", "ayakkabı": "ayakkabının"}

KARAKTER = [
    (("siyah",), "Gizemli. Mesajı görür, 3 saat sonra döner."),
    (("lacivert",), "Grubun sırdaşı. Herkes derdini ona anlatır."),
    (("kahve", "taba", "tarçın", "kestane", "camel"), "Sabah kahvesini içmeden kimse onunla konuşamaz."),
    (("bej", "krem", "ten", "nude", "kum"), "Çantasında her şey var: şarj, kolonya, yara bandı."),
    (("bordo", "şarap", "sarap", "mürdüm"), "Ortama girdiği an herkes dönüp bakar."),
    (("gri", "füme", "fume", "antrasit"), "Sakin görünür ama kafasında 47 sekme açık."),
    (("beyaz",), "Temizlik hastası. Yağmur yağınca evden çıkmaz."),
    (("vizon",), "Zevkine kimse karışamaz, karışan pişman olur."),
    (("haki", "yeşil", "yesil"), "Hafta sonu planı belli: doğa, kamp, şehirden kaç."),
    (("mavi",), "\"Her şey yoluna girecek\" diyen o arkadaş."),
    (("kırmızı", "kirmizi"), "Tartışmaya girdi mi, kazanan hep o."),
    (("pembe", "pudra", "lila", "mor"), "Kimsenin doğum gününü unutmaz."),
    (("sarı", "sari", "hardal", "turuncu"), "Sabah 7'de bile enerjisi tavan."),
    (("rugan", "gümüş", "gumus", "altın", "altin", "simli"), "Sade bir giriş yapamaz, ışıl ışıl gelir."),
]


def karakter(renk):
    r = R.kucuk(renk or "")
    for anahtar, cumle in KARAKTER:
        if any(a in r for a in anahtar):
            return cumle
    return "Kendi tarzı var, kimseye benzemez."


def tr_kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").replace("i̇", "i").lower()


def renk_yaz(u):
    """'SİYAH' / 'Si̇yah' -> 'Siyah' (Türkçe büyük/küçük harf)."""
    r = (u.get("renk") or R.renk_adi(u) or "").strip()
    if len(r) > 22:
        r = R.renk_adi(u) or ""
    r = tr_kucuk(r)
    return " ".join((w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:]) for w in r.split())


# ---------- sahne kalıpları ----------
def beyaz_sahne(baslik=None, alt=None, vurgulu=False):
    z = Image.new("RGB", (W, H), BEYAZ)
    y = UST + 20
    if baslik:
        im = yazi(baslik, 78, KOYU, zemin=SARI if vurgulu else None)
        koy(z, im, W / 2, y=y)
        y += im.height + 6
    if alt:
        im = yazi(alt, 46, GRI, kalin=False)
        koy(z, im, W / 2, y=y)
        y += im.height
    return z, y


def satis_karti(us, wa, ig, baslik="Beğendiysen sipariş 1 dakika"):
    taban = Image.new("RGB", (W, H), KOYU)
    oge = []  # (rgba, cx, y)
    oge.append((yazi(baslik, 66, KREM), W / 2, 230))
    fotolar = [p for p in (Hk.foto_bul(u) for u in us[:3]) if p]
    if fotolar:
        n = len(fotolar)
        kw = 300 if n == 3 else 360
        top = n * kw + (n - 1) * 24
        for i, p in enumerate(fotolar):
            oge.append((kart_foto(p, kw, kw), W / 2 - top / 2 + kw / 2 + i * (kw + 24), 400))
    fiyatlar = [u.get("fiyat", 0) for u in us if u.get("fiyat")]
    if fiyatlar:
        f = min(fiyatlar)
        oge.append((yazi(R.tl(f) + ("'den başlayan" if len(set(fiyatlar)) > 1 else ""), 64, VURGU), W / 2, 790))
    oge.append((yazi("WhatsApp'tan yaz", 52, KREM, kalin=False), W / 2, 900))
    oge.append((yazi(wa, 86, KOYU, zemin=VURGU, pad=(34, 12)), W / 2, 975))
    for i, s in enumerate(("Kapıda ödeme", "Ücretsiz kargo", "Numara olmazsa değişim")):
        oge.append((yazi("•  " + s, 50, KREM, kalin=False), W / 2, 1120 + i * 72))
    if ig:
        oge.append((yazi("Takip et: @" + ig, 50, VURGU), W / 2, 1360))
        oge.append((yazi("Her gün yeni model", 40, GRI, kalin=False), W / 2, 1430))

    def f(t, d):
        z = taban.copy()
        for i, (im, cx, y) in enumerate(oge):
            s = pop(t - i * 0.07)
            if s > 0.02:
                koy(z, im, cx, cy=y + im.height / 2, olcek=s)
        return z
    return (3.2, f)


KUTU = (70, 560, 1010, 1380)  # ürün alanı


# ---------- formatlar ----------
def fiyat_tahmin(us, wa, ig):
    u = us[0]
    foto = Hk.foto_bul(u)
    ta = tur_adi(u)
    s1, _ = beyaz_sahne(f"Bu {IYELIK[ta]} fiyatını tahmin et", "Tahminini yorumlara yaz, sonra izle", vurgulu=True)
    s2, _ = beyaz_sahne("Cevap geliyor...")
    s3, _ = beyaz_sahne("Doğru tahmin eden var mı?")
    etiket = fiyat_etiketi(u.get("fiyat", 0), u.get("psf", 0))
    cip = guven_cipi()
    sahneler = []

    def a(t, d):
        z = s1.copy()
        urun_koy(z, foto, KUTU, t, 5.0)
        return z
    sahneler.append((2.4, a))
    rak = {i: yazi(str(3 - i), 260, BEYAZ) for i in range(3)}
    daire = Image.new("RGBA", (330, 330), (0, 0, 0, 0))
    ImageDraw.Draw(daire).ellipse((0, 0, 329, 329), fill=KIRMIZI)

    def b(t, d):
        z = s2.copy()
        urun_koy(z, foto, KUTU, 2.4 + t, 5.0)
        i = min(2, int(t / 0.8))
        s = pop(t - i * 0.8, 0.25)
        koy(z, daire, 780, cy=700, olcek=s)
        koy(z, rak[i], 780, cy=690, olcek=s)
        return z
    sahneler.append((2.4, b))

    def c(t, d):
        z = s3.copy()
        urun_koy(z, foto, KUTU, 4.8 + t, 5.0, zoom=0.03)
        koy(z, etiket, 640, cy=1250, olcek=pop(t, 0.3) * 1.0, aci=6)
        koy(z, cip, W / 2, cy=1450, olcek=pop(t - 0.5))
        return z
    sahneler.append((2.8, c))
    sahneler += renk_kesitleri(us[1:5], "Diğer renkleri de var")
    sahneler.append(satis_karti(us, wa, ig))
    return sahneler, (f"Bu {IYELIK[ta]} fiyatını tahmin edebildin mi? Tahminini yorumlara yaz 👇")


def renk_kesitleri(us, baslik, sn=0.75):
    """Hızlı renk geçişleri (izlenme süresini artırır)."""
    out = []
    for u in us:
        p = Hk.foto_bul(u)
        if not p:
            continue
        z0, _ = beyaz_sahne(baslik)
        r = renk_yaz(u)
        etk = yazi(r, 64, BEYAZ, zemin=KOYU, pad=(30, 12)) if r else None

        def f(t, d, z0=z0, p=p, etk=etk):
            z = z0.copy()
            urun_koy(z, p, KUTU, t, d, zoom=0.08)
            if etk:
                koy(z, etk, W / 2, cy=1440, olcek=pop(t, 0.2))
            return z
        out.append((sn, f))
    return out


def renk_karakter(us, wa, ig):
    renkler = [u for u in us if Hk.foto_bul(u)][:5]
    sahneler = []
    z0, y = beyaz_sahne("Rengini seç, karakterini söyleyeyim", "Sonra yorumlara yaz, tuttu mu?", vurgulu=True)
    # açılış: renklerin küçük ızgarası
    n = len(renkler)
    kw = 300 if n > 4 else 360
    kol = 3 if n > 4 else 2
    hucre = []
    for i, u in enumerate(renkler):
        r, k = divmod(i, kol)
        satir_say = math.ceil(n / kol)
        x = W / 2 + (k - (min(kol, n - r * kol) - 1) / 2) * (kw + 24)
        yy = 560 + r * (kw + 24) + (1 if satir_say == 1 else 0) * 200
        hucre.append((Image.new("RGBA", (1, 1)), x, yy, u))
    kartlar = [(kart_foto(Hk.foto_bul(u), kw, kw), x, yy) for _, x, yy, u in hucre]
    koyu_cer = Image.new("RGB", (W, H), BEYAZ)
    koyu_cer.paste(z0.crop((0, 0, W, 520)), (0, 0))

    def ac(t, d):
        z = koyu_cer.copy()
        for i, (im, x, yy) in enumerate(kartlar):
            koy(z, im, x, cy=yy + kw / 2, olcek=pop(t - i * 0.1))
        return z
    sahneler.append((2.0, ac))
    for u in renkler:
        p = Hk.foto_bul(u)
        r = renk_yaz(u) or "Bu renk"
        zz, _ = beyaz_sahne()
        baslik_im = yazi(r + " seçtiysen", 70, BEYAZ, zemin=KOYU, pad=(30, 12))
        cumle = yazi(karakter(r), 60, KOYU, zemin=SARI, gen=W - 200)

        def f(t, d, zz=zz, p=p, b=baslik_im, c=cumle):
            z = zz.copy()
            urun_koy(z, p, (70, 470, 1010, 1180), t, d)
            koy(z, b, W / 2, cy=UST + 70, olcek=pop(t, 0.2))
            koy(z, c, W / 2, cy=1330, olcek=pop(t - 0.35, 0.25))
            return z
        sahneler.append((2.3, f))
    u = renkler[0]
    zs, _ = beyaz_sahne("Seninki hangisi? Yorumlara yaz", "Arkadaşını etiketle, onunkini bulsun", vurgulu=True)
    etiket = fiyat_etiketi(u.get("fiyat", 0), u.get("psf", 0))
    cip = guven_cipi()
    kucukler = [(kart_foto(Hk.foto_bul(x), 230, 230)) for x in renkler[:4]]

    def son(t, d):
        z = zs.copy()
        top = len(kucukler) * 230 + (len(kucukler) - 1) * 18
        for i, im in enumerate(kucukler):
            koy(z, im, W / 2 - top / 2 + 115 + i * 248, cy=820, olcek=pop(t - i * 0.06))
        koy(z, etiket, W / 2, cy=1130, olcek=pop(t - 0.3), aci=4)
        koy(z, cip, W / 2, cy=1400, olcek=pop(t - 0.6))
        return z
    sahneler.append((2.6, son))
    sahneler.append(satis_karti(renkler, wa, ig))
    return sahneler, "Rengini seç, karakterini söyleyelim 😄 Tuttu mu? Yorumlara yaz, arkadaşını etiketle 👇"


def birini_sec(us, wa, ig):
    """us: farklı modeller (en az 4). 2-3 tur 1 mi 2 mi."""
    ciftler = [(us[i], us[i + 1]) for i in range(0, min(len(us), 6) - 1, 2)]
    sahneler = []
    UST_K, ALT_K = (90, 470, 990, 960), (90, 1000, 990, 1490)
    rozet = {}
    for no in ("1", "2"):
        r = Image.new("RGBA", (130, 130), (0, 0, 0, 0))
        ImageDraw.Draw(r).ellipse((0, 0, 129, 129), fill=KOYU)
        koy(r, yazi(no, 80, BEYAZ, pad=(0, 0)), 65, cy=62)
        rozet[no] = r
    for ti, (a, b) in enumerate(ciftler, 1):
        z0 = Image.new("RGB", (W, H), BEYAZ)
        baslik = "Sadece birini seçebilirsin" if ti == 1 else f"Tur {ti}/{len(ciftler)}"
        koy(z0, yazi(baslik, 72, KOYU, zemin=SARI if ti == 1 else None), W / 2, y=UST + 10)
        ImageDraw.Draw(z0).line((90, 980, 990, 980), fill=(225, 220, 214), width=4)
        pa, pb = Hk.foto_bul(a), Hk.foto_bul(b)
        fa = yazi(R.tl(a.get("fiyat", 0)), 40, KOYU, zemin=(240, 236, 230), pad=(18, 6))
        fb = yazi(R.tl(b.get("fiyat", 0)), 40, KOYU, zemin=(240, 236, 230), pad=(18, 6))
        sure = 3.0 if ti == 1 else 2.6

        def f(t, d, z0=z0, pa=pa, pb=pb, fa=fa, fb=fb):
            z = z0.copy()
            urun_koy(z, pa, UST_K, t, d, zoom=0.04)
            urun_koy(z, pb, ALT_K, t, d, zoom=0.04)
            koy(z, rozet["1"], 170, cy=560, olcek=pop(t, 0.25))
            koy(z, rozet["2"], 170, cy=1090, olcek=pop(t - 0.15, 0.25))
            koy(z, fa, 860, cy=920)
            koy(z, fb, 860, cy=1455)
            c = ImageDraw.Draw(z)
            kalan = max(0.0, 1 - t / d)
            c.rounded_rectangle((90, 430, 990, 446), 8, fill=(235, 230, 224))
            if kalan > 0.01:
                c.rounded_rectangle((90, 430, 90 + 900 * kalan, 446), 8, fill=KIRMIZI)
            return z
        sahneler.append((sure, f))
    zs, _ = beyaz_sahne("Seçimlerini yorumlara yaz", "Örnek: 1-2-1", vurgulu=True)
    hepsi = [x for c in ciftler for x in c]
    kk = [kart_foto(Hk.foto_bul(x), 280, 280) for x in hepsi]

    def son(t, d):
        z = zs.copy()
        for i, im in enumerate(kk):
            r, k = divmod(i, 3)
            koy(z, im, W / 2 + (k - 1) * 300, cy=640 + r * 300, olcek=pop(t - i * 0.06))
        koy(z, guven_cipi(), W / 2, cy=1400, olcek=pop(t - 0.5))
        return z
    sahneler.append((2.4, son))
    sahneler.append(satis_karti(hepsi, wa, ig))
    return sahneler, "Sadece birini seçebilirsin 👀 Seçimlerini yorumlara yaz (örnek: 1-2-1) 👇"


def geri_sayim(us, wa, ig, mevsim="kış"):
    secim = us[:5]
    ta = tur_adi(secim[0])
    baslik = f"Bu {mevsim} dolabında olması gereken {len(secim)} {ta}"
    sahneler = []
    for sira, u in enumerate(reversed(secim)):
        no = len(secim) - sira
        p = Hk.foto_bul(u)
        z0 = Image.new("RGB", (W, H), BEYAZ)
        koy(z0, yazi(baslik, 62, KOYU, zemin=SARI), W / 2, y=UST + 10)
        if no == len(secim):
            koy(z0, yazi("1 numarayı kaçırma", 42, GRI, kalin=False), W / 2, y=UST + 175)
        sayi = yazi(str(no), 230, KIRMIZI, pad=(0, 0))
        ad = yazi(Hk.kisa_ad(u), 50, KOYU, gen=W - 220)
        fy = yazi(R.tl(u.get("fiyat", 0)), 56, BEYAZ, zemin=KOYU, pad=(26, 10))
        sure = 2.6 if no == 1 else (2.2 if no == len(secim) else 1.7)

        def f(t, d, z0=z0, p=p, sayi=sayi, ad=ad, fy=fy, no=no):
            z = z0.copy()
            urun_koy(z, p, (180, 470, 1010, 1240), t, d, zoom=0.07)
            koy(z, sayi, 150, cy=560, olcek=pop(t, 0.22), aci=-6)
            koy(z, ad, W / 2, cy=1320, olcek=pop(t - 0.15, 0.2))
            koy(z, fy, W / 2, cy=1440, olcek=pop(t - 0.3, 0.2))
            if no == 1:
                koy(z, yazi("1 numara", 54, KOYU, zemin=SARI), 820, cy=520, olcek=pop(t - 0.1), aci=8)
            return z
        sahneler.append((sure, f))
    sahneler.append(satis_karti(list(reversed(secim))[-3:][::-1], wa, ig, "Senin favorin kaç numara? Yorumlara yaz"))
    return sahneler, f"Bu {mevsim} dolabında olması gereken {len(secim)} {ta} 🔥 Senin favorin kaç numara? Yorumlara yaz 👇"


def anne(us, wa, ig):
    u = us[0]
    p = Hk.foto_bul(u)
    ta = tur_adi(u)
    sahneler = []

    def soz(kim, cumle):
        z = Image.new("RGB", (W, H), KOYU)
        a = yazi(kim, 60, VURGU)
        b = yazi(cumle, 82, KREM, gen=W - 180)

        def f(t, d):
            zz = z.copy()
            koy(zz, a, W / 2, cy=720, olcek=pop(t, 0.2))
            koy(zz, b, W / 2, cy=930, olcek=pop(t - 0.25, 0.3))
            return zz
        return f
    sahneler.append((2.4, soz("Annem:", "\"Kışın o ayakkabıyla çıkma, üşürsün!\"")))
    z1, _ = beyaz_sahne(f"Ben ertesi gün bu {ta}la:" if ta == "bot" else "Ben ertesi gün:", vurgulu=True)

    def b(t, d):
        z = z1.copy()
        urun_koy(z, p, KUTU, t, d, zoom=0.05, olcek=pop(t, 0.35))
        return z
    sahneler.append((2.2, b))
    sahneler.append((2.6, soz("Annem 2 gün sonra:", "\"Nereden aldın? Bana da al.\"")))
    z2, _ = beyaz_sahne("Kapıda ödemeli, kargo bedava", "Anneye de bir çift, kendine de")
    etiket = fiyat_etiketi(u.get("fiyat", 0), u.get("psf", 0))

    def c(t, d):
        z = z2.copy()
        urun_koy(z, p, KUTU, t, d, zoom=0.04)
        koy(z, etiket, 740, cy=1300, olcek=pop(t - 0.2), aci=6)
        return z
    sahneler.append((2.4, c))
    sahneler += renk_kesitleri(us[1:4], "Renkleri")
    sahneler.append(satis_karti(us, wa, ig))
    return sahneler, "Her annenin hikâyesi 😅 Anneni etiketle 👇"


def pov(us, wa, ig, mevsim="kış"):
    baslik = "POV: İlk kar yağdı ve sen hazırsın" if mevsim == "kış" else "POV: Hava ısındı ve sen hazırsın"
    sahneler = []
    z0, _ = beyaz_sahne(baslik, vurgulu=True)
    p0 = Hk.foto_bul(us[0])

    def a(t, d):
        z = z0.copy()
        urun_koy(z, p0, KUTU, t, d, zoom=0.08, olcek=pop(t, 0.3))
        return z
    sahneler.append((1.6, a))
    sahneler += renk_kesitleri(us[1:7], baslik, sn=0.55)
    u = us[0]
    zs, _ = beyaz_sahne("Sen de hazır ol", "Siparişte numaranı birlikte seçelim")
    etiket = fiyat_etiketi(min(x.get("fiyat", 0) for x in us), 0)
    cip = guven_cipi()

    def son(t, d):
        z = zs.copy()
        urun_koy(z, p0, KUTU, t, d, zoom=0.03)
        koy(z, etiket, 740, cy=1280, olcek=pop(t - 0.2), aci=6)
        koy(z, cip, W / 2, cy=1450, olcek=pop(t - 0.5))
        return z
    sahneler.append((2.4, son))
    sahneler.append(satis_karti(us, wa, ig))
    return sahneler, baslik + " ❄️ Hangi rengi alırdın? Yorumlara yaz 👇"


FORMAT = {"fiyat_tahmin": fiyat_tahmin, "renk_karakter": renk_karakter, "birini_sec": birini_sec,
          "geri_sayim": geri_sayim, "anne": anne, "pov": pov}
TEK_AILE = ("fiyat_tahmin", "renk_karakter", "anne", "pov")   # renkleri aynı model
COK_MODEL = ("birini_sec", "geri_sayim")                       # farklı modeller


# ---------- video yazma ----------
def kaydet(sahneler, cikti, kapak=None):
    ff = R.ffmpeg_yolu()
    if not ff:
        raise RuntimeError("ffmpeg yok")
    p = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", cikti], stdin=subprocess.PIPE)
    try:
        for d, f in sahneler:
            for i in range(max(1, round(d * FPS))):
                p.stdin.write(f(i / FPS, d).tobytes())
    finally:
        p.stdin.close()
        p.wait()
    if p.returncode:
        raise RuntimeError("ffmpeg hata kodu %s" % p.returncode)
    if kapak:  # kapak: ilk sahnenin 1. saniyesi (yazı ve ürün görünür)
        d, f = sahneler[0]
        f(min(1.0, d - 0.04), d).resize((540, 960)).save(kapak, quality=82)


def mevsim_adi(ay):
    return "kış" if ay in (10, 11, 12, 1, 2, 3) else "yaz"


ETIKET = {
    ("Kadın", "bot"): "#kadınbot #kışlıkbot #botmodelleri #kadınayakkabı",
    ("Erkek", "bot"): "#erkekbot #kışlıkbot #erkekayakkabı #botmodelleri",
    ("Kadın", ""): "#kadınayakkabı #ayakkabımodelleri #kombin",
    ("Erkek", ""): "#erkekayakkabı #erkekmodası #ayakkabımodelleri",
}


def aciklama_yaz(ilk, us, wa, ig):
    u = us[0]
    fiyatlar = [x.get("fiyat", 0) for x in us if x.get("fiyat")]
    f = min(fiyatlar) if fiyatlar else 0
    fy = R.tl(f) + ("'den başlayan fiyatlarla" if len(set(fiyatlar)) > 1 else "")
    ad = Hk.kisa_ad(u) if len({Hk.aile(x) for x in us}) == 1 else "Bu videodaki modeller"
    cins = u.get("cins") or ("Kadın" if "kadın" in R.kucuk(u.get("ad", "")) else "Erkek")
    et = ETIKET.get((cins, "bot" if tur_adi(u) == "bot" else ""), "")
    return (f"{ilk}\n\n{ad} · {fy}\n✅ Kapıda ödeme ✅ Ücretsiz kargo ✅ Numara olmazsa değişim\n"
            f"📲 Sipariş: WhatsApp {wa} — mesaja \"REELS\" yazman yeterli, numaranı birlikte seçelim.\n"
            f"🔗 Link profilde{(' · Takip et @' + ig) if ig else ''}\n\n#nover {et} #kapıdaödeme #ücretsizkargo #reels")


def uret(tur, us, wa, ig, cikti, kapak, ay):
    fn = FORMAT[tur]
    if tur in ("geri_sayim", "pov"):
        sahneler, ilk = fn(us, wa, ig, mevsim_adi(ay))
    else:
        sahneler, ilk = fn(us, wa, ig)
    kaydet(sahneler, cikti, kapak)
    return aciklama_yaz(ilk, us, wa, ig)


# ---------- ürün seçimi ----------
def aileler(urunler):
    out = {}
    for u in urunler:
        if u.get("stok", 0) <= 0 or not u.get("fiyat") or not Hk.foto_bul(u):
            continue
        out.setdefault(Hk.aile(u), []).append(u)
    for k in out:
        out[k].sort(key=lambda x: -x.get("stok", 0))
    return out


def uygun(us, cins, kat):
    u = us[0]
    if cins and (u.get("cins") or "") != cins:
        return False
    if kat:
        m = R.kucuk(u.get("ad", "") + " " + u.get("kat", ""))
        if not any(re.search(r"(^|[^a-z])" + re.escape(R.kucuk(k)) + r"($|[^a-z])", m) for k in kat):
            return False
    return True


def sec(ail, v, kullanilan):
    kat = v.get("kat")
    kat = [kat] if isinstance(kat, str) else (kat or [])
    for gevset, tekrar in ((False, False), (True, False), (False, True), (True, True)):
        aday = [(k, us) for k, us in ail.items() if (tekrar or k not in kullanilan) and uygun(us, v.get("cins"), [] if gevset else kat)]
        aday.sort(key=lambda kv: (-len({R.kucuk(R.renk_adi(x)) for x in kv[1]}), -sum(x.get("stok", 0) for x in kv[1])))
        tur = v["tur"]
        if tur in COK_MODEL:
            gerek = 6 if tur == "birini_sec" else 5
            if len(aday) >= (4 if tur == "birini_sec" else 3):
                secilen = aday[:gerek]
                if tur == "birini_sec" and len(secilen) % 2:
                    secilen = secilen[:-1]
                return [k for k, _ in secilen], [us[0] for _, us in secilen]
        else:
            if tur == "renk_karakter":
                aday = [a for a in aday if len({R.kucuk(R.renk_adi(x)) for x in a[1]}) >= 3]
            if aday:
                k, us = aday[0]
                # aynı renk iki kez gelmesin
                gor, tek = set(), []
                for x in us:
                    r = R.kucuk(R.renk_adi(x))
                    if r not in gor:
                        gor.add(r)
                        tek.append(x)
                return [k], tek
    return [], []


GUNLUK_SIRA = ("fiyat_tahmin", "renk_karakter", "anne", "pov")


def gunluk_video(us, sira, wa, ig, cikti, kapak, ay):
    """Günlük paket: aynı modelin renkleri; format her gün değişir. Açıklamanın ilk satırını döner."""
    renk_say = len({R.kucuk(R.renk_adi(x)) for x in us})
    turler = [t for t in GUNLUK_SIRA if t != "renk_karakter" or renk_say >= 3]
    tur = turler[sira % len(turler)]
    fn = FORMAT[tur]
    sahneler, ilk = fn(us, wa, ig, mevsim_adi(ay)) if tur == "pov" else fn(us, wa, ig)
    kaydet(sahneler, cikti, kapak)
    return ilk
