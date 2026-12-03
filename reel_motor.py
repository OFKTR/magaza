"""NOVER Reels motoru v2 - kaydırıp geçilmeyen, yorum/kaydetme/DM getiren satış videoları.

Prensipler:
  * İlk 0,5 sn: büyük, kelime kelime patlayan yazı + ürün "punch" ile girer (kaydırmayı durdurur)
  * Ürünün beyaz arka planı kesilir, canlı renkli zeminde büyük ve süzülerek durur
  * Tempo: 0,4-1,5 sn kesmeler, her kesmede yakınlaşma + flaş; video 6-10 sn, başa sarınca akıcı (tekrar izlenme)
  * Ses efektleri (woosh, pop, tik, kasa "ding") videoya gömülü; Instagram müziği üstüne eklenebilir
  * Her video bir eylem ister: yorum yaz / kaydet / numaranı yaz -> DM -> satış
  * Son 2-3 sn: fiyat damgası + WhatsApp + kapıda ödeme (ayrı kapanış kartı yok, döngü bozulmasın)

Formatlar: numara_yaz, fiyat_tahmin, hediye, renk_dort, karakter, son_cift, pov, anne, geri_sayim, birini_sec
"""
import array
import math
import os
import random
import re
import subprocess
import tempfile
import wave

from PIL import Image, ImageChops, ImageDraw, ImageFilter

import reels as R
import hikaye as Hk

W, H, FPS, SR = R.W, R.H, 30, 44100
BEYAZ, KOYU, KREM = (255, 255, 255), (20, 18, 16), (246, 240, 232)
SARI, KIRMIZI, VURGU, YESIL, GRI = (255, 208, 40), (230, 57, 42), (214, 180, 138), (34, 170, 90), (130, 122, 114)
ACIK = {SARI, KREM, BEYAZ, VURGU}


def F(b, kalin=True):
    return R.font("Poppins-Bold.ttf" if kalin else "Poppins-Medium.ttf", b)


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def pop(t, d=0.25):
    if t <= 0:
        return 0.0
    x = min(1.0, t / d) - 1
    return 1 + 2.70158 * x ** 3 + 1.70158 * x ** 2


def damga_olcek(t, bas, d=0.16, guc=1.5):
    """Yukarıdan 'çarparak' iner: büyükten normale."""
    if t < bas:
        return 0
    return 1 + guc * (1 - ease((t - bas) / d))


def koy(z, im, cx, cy, olcek=1.0, aci=0):
    if olcek <= 0.02:
        return
    if abs(olcek - 1) > 0.003:
        im = im.resize((max(1, int(im.width * olcek)), max(1, int(im.height * olcek))), Image.BILINEAR)
    if aci:
        im = im.rotate(aci, Image.BICUBIC, expand=True)
    z.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def tr_kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").replace("i̇", "i").lower()


def tr_baslik(s):
    return " ".join(w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:] for w in tr_kucuk(s).split())


def renk_yaz(u):
    r = (u.get("renk") or "").strip()
    if not r or len(r) > 22:
        r = R.renk_adi(u) or ""
    return tr_baslik(r)


# ---------------- arka plan ----------------
_ARKA = {}


def arka(renk):
    if renk not in _ARKA:
        z = Image.new("RGB", (W, H), renk)
        koyu = tuple(int(c * 0.84) for c in renk)
        m = Image.radial_gradient("L").resize((W, H)).point(lambda p: int(min(255, max(0, (p - 90) * 1.25))))
        _ARKA[renk] = Image.composite(Image.new("RGB", (W, H), koyu), z, m)
    return _ARKA[renk]


# ---------------- ürün kesme ----------------
_KESIK = {}


def kesik(yol):
    """Açık renkli stüdyo zeminini kenarlardan doldurarak keser. Kesilemiyorsa yuvarlak köşeli kart döner."""
    if yol in _KESIK:
        return _KESIK[yol]
    im = Image.open(yol).convert("RGB")
    im.thumbnail((1100, 1100), Image.LANCZOS)
    w, h = im.size
    kose = [im.getpixel(p) for p in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3))]
    zr = tuple(sum(c[i] for c in kose) // 4 for i in range(3))
    sonuc = None
    if min(zr) > 200:
        fark = ImageChops.difference(im, Image.new("RGB", im.size, zr)).convert("L")
        m = fark.point(lambda p: 255 if p < 26 else 0)
        tohum = [(x, y) for x in (0, w // 4, w // 2, 3 * w // 4, w - 1) for y in (0, h - 1)] + \
                [(x, y) for y in (h // 4, h // 2, 3 * h // 4) for x in (0, w - 1)]
        for p in tohum:
            if m.getpixel(p) == 255:
                ImageDraw.floodfill(m, p, 128)
        zemin = m.point(lambda p: 255 if p == 128 else 0)
        oran = zemin.histogram()[255] / (w * h)
        if 0.12 < oran < 0.93:
            alfa = ImageChops.invert(zemin).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.3))
            rgba = im.convert("RGBA")
            rgba.putalpha(alfa)
            kutu = alfa.point(lambda p: 255 if p > 40 else 0).getbbox()
            if kutu:
                sonuc = (rgba.crop(kutu), True)
    if sonuc is None:
        if min(zr) > 200:
            kutu = ImageChops.difference(im, Image.new("RGB", im.size, zr)).convert("L").point(lambda p: 255 if p > 22 else 0).getbbox()
            if kutu:
                p = int(0.05 * max(w, h))
                im = im.crop((max(0, kutu[0] - p), max(0, kutu[1] - p), min(w, kutu[2] + p), min(h, kutu[3] + p)))
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), int(min(im.size) * 0.06), fill=255)
        rgba = im.convert("RGBA")
        rgba.putalpha(m)
        sonuc = (rgba, False)
    _KESIK[yol] = sonuc
    return sonuc


_KALIP = {}


def kalip(yol, bw, bh):
    """Ürün + yumuşak gölge (RGBA), kutuya sığdırılmış."""
    k = (yol, bw, bh)
    if k in _KALIP:
        return _KALIP[k]
    im, kesildi = kesik(yol)
    o = min(bw / im.width, bh / im.height)
    im = im.resize((max(1, int(im.width * o)), max(1, int(im.height * o))), Image.LANCZOS)
    pad = 70
    tuval = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    g = Image.new("L", tuval.size, 0)
    d = ImageDraw.Draw(g)
    if kesildi:
        d.ellipse((pad + im.width * 0.1, pad + im.height - 26, pad + im.width * 0.9, pad + im.height + 30), fill=150)
    else:
        d.rounded_rectangle((pad + 12, pad + 24, pad + im.width + 12, pad + im.height + 24), 40, fill=120)
    g = g.filter(ImageFilter.GaussianBlur(22))
    tuval.paste(Image.new("RGBA", tuval.size, (0, 0, 0, 255)), (0, 0), g)
    tuval.alpha_composite(im, (pad, pad))
    _KALIP[k] = tuval
    return tuval


def urun(z, yol, cx, cy, t, bw=900, bh=820, punch=True, olcek=1.0, bob=True):
    im = kalip(yol, bw, bh)
    s = olcek * (1 + 0.025 * max(0, t))
    if punch:
        s *= 1 + 0.16 * (1 - ease(t / 0.18))
    yy = cy + (math.sin(t * 3.6) * 9 if bob else 0)
    koy(z, im, cx, yy, s, aci=(math.sin(t * 2.2) * 1.6 if bob else 0))


def flas(z, t, sure=0.09):
    if t < sure:
        return Image.blend(z, Image.new("RGB", z.size, BEYAZ), 0.75 * (1 - t / sure))
    return z


def salla(z, t, bas, guc=16, sure=0.3):
    x = t - bas
    if 0 <= x < sure:
        a = guc * (1 - x / sure)
        dx, dy = int(math.sin(x * 95) * a), int(math.cos(x * 80) * a * 0.6)
        y = Image.new("RGB", z.size, z.getpixel((5, 5)))
        y.paste(z, (dx, dy))
        return y
    return z


# ---------------- kinetik yazı ----------------
class Yazi:
    """Kelime kelime patlayan yazı. *yıldızlı* kelimeler vurgu rengiyle."""

    def __init__(self, metin, boy, zemin, gen=W - 150, kalin=True, ara=1.13):
        acik = zemin in ACIK
        normal = KOYU if acik else BEYAZ
        vurgu = KIRMIZI if acik else SARI
        sw = 0 if acik else max(4, boy // 12)
        f = F(boy, kalin)
        olc = ImageDraw.Draw(Image.new("L", (1, 1)))
        kelimeler, v = [], False
        for k in metin.split():
            bas = k.lstrip("\"'(").startswith("*")
            son = k.rstrip(".,!?:;\"')").endswith("*") and (len(k) > 1)
            temiz = k.replace("*", "")
            kelimeler.append((temiz, v or bas or son))
            if bas and not son:
                v = True
            elif son:
                v = False
        bosluk = olc.textlength(" ", font=f)
        satirlar, s, sg = [], [], 0
        for k, vv in kelimeler:
            kw = olc.textlength(k, font=f)
            if s and sg + bosluk + kw > gen:
                satirlar.append((s, sg))
                s, sg = [], 0
            sg = sg + (bosluk if s else 0) + kw
            s.append((k, vv, kw))
        if s:
            satirlar.append((s, sg))
        lh = int(boy * ara)
        self.h = lh * len(satirlar)
        self.p = []
        for i, (s, sg) in enumerate(satirlar):
            x = -sg / 2
            for k, vv, kw in s:
                im = Image.new("RGBA", (int(kw) + sw * 2 + 8, int(boy * 1.45) + sw * 2), (0, 0, 0, 0))
                ImageDraw.Draw(im).text((sw + 4, sw + boy * 0.05), k, font=f, fill=vurgu if vv else normal,
                                        stroke_width=sw, stroke_fill=KOYU)
                self.p.append((im, x + kw / 2, i * lh + lh / 2))
                x += kw + bosluk

    def ciz(self, z, cx, y, t, ara=0.07, d=0.2):
        for i, (im, dx, dy) in enumerate(self.p):
            koy(z, im, cx + dx, y + dy + im.height * 0.08, pop(t - i * ara, d))


def rozet(metin, boy, renk, zemin, pad=(30, 12), r=None):
    f = F(boy)
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    w = int(olc.textlength(metin, font=f)) + pad[0] * 2
    h = int(boy * 1.3) + pad[1] * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), r if r is not None else h // 2, fill=zemin)
    d.text((w / 2, h / 2), metin, font=f, fill=renk, anchor="mm")
    return im


def buyuk_sayi(metin, boy, zemin):
    return Yazi(metin, boy, zemin).p[0][0]


def fiyat_damga(fiyat, psf=0):
    f = F(108)
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    t = R.tl(fiyat)
    w = int(olc.textlength(t, font=f)) + 100
    ust = 64 if psf and psf > fiyat else 0
    h = 170 + ust
    im = Image.new("RGBA", (w + 30, h + 30), (0, 0, 0, 0))
    g = Image.new("L", im.size, 0)
    ImageDraw.Draw(g).rounded_rectangle((18, 22, w + 18, h + 22), 34, fill=130)
    im.paste(Image.new("RGBA", im.size, (0, 0, 0, 255)), (0, 0), g.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w, h), 34, fill=KIRMIZI)
    if ust:
        e = R.tl(psf)
        fe = F(48, False)
        d.text((w / 2, 46), e, font=fe, fill=(255, 220, 214), anchor="mm")
        ew = d.textlength(e, font=fe)
        d.line((w / 2 - ew / 2 - 6, 50, w / 2 + ew / 2 + 6, 40), fill=BEYAZ, width=6)
    d.text((w / 2, ust + (h - ust) / 2 + 4), t, font=f, fill=BEYAZ, anchor="mm")
    return im


_CTA = {}


def cta(wa):
    if wa not in _CTA:
        a = rozet("WhatsApp: " + wa, 52, KOYU, SARI, pad=(34, 14))
        b = rozet("Kapıda ödeme · Ücretsiz kargo", 40, BEYAZ, KOYU, pad=(28, 10))
        im = Image.new("RGBA", (max(a.width, b.width), a.height + b.height + 14), (0, 0, 0, 0))
        im.alpha_composite(a, ((im.width - a.width) // 2, 0))
        im.alpha_composite(b, ((im.width - b.width) // 2, a.height + 14))
        _CTA[wa] = im
    return _CTA[wa]


def cta_ciz(z, wa, t):
    k = ease(t / 0.3)
    koy(z, cta(wa), W / 2, 1440 + (1 - k) * 260, 1.0)


def kapanis(zr, yazi, p, dm, wa, t, dm_bas=0.35, cta_bas=0.85, bh=700):
    """Ortak son sahne: başlık + ürün + fiyat damgası + WhatsApp."""
    z = arka(zr).copy()
    yazi.ciz(z, W / 2, 230, t)
    urun(z, p, W / 2, 880, t, bh=bh)
    koy(z, dm, 790, 1150, damga_olcek(t, dm_bas), aci=7)
    if t > cta_bas:
        cta_ciz(z, wa, t - cta_bas)
    return salla(flas(z, t), t, dm_bas)


KAPANIS_SES = [(0, "woosh"), (0.35, "bum"), (0.37, "ding")]


# ---------------- ses efektleri ----------------
def _sentez(tur):
    n = {"woosh": 0.28, "pop": 0.07, "tik": 0.03, "ding": 0.6, "bum": 0.35}[tur]
    out = []
    rnd = random.Random(7)
    son = 0.0
    for i in range(int(n * SR)):
        t = i / SR
        if tur == "woosh":
            son = son * 0.86 + rnd.uniform(-1, 1) * 0.14
            v = son * math.sin(math.pi * t / n) ** 2 * 1.6
        elif tur == "pop":
            v = math.sin(2 * math.pi * (500 + 900 * t / n) * t) * math.exp(-t * 55)
        elif tur == "tik":
            v = math.sin(2 * math.pi * 1800 * t) * math.exp(-t * 180)
        elif tur == "ding":
            v = (math.sin(2 * math.pi * 1318 * t) + 0.6 * math.sin(2 * math.pi * 1975 * t)
                 + 0.3 * math.sin(2 * math.pi * 2637 * t)) / 1.9 * math.exp(-t * 6)
        else:  # bum
            v = (math.sin(2 * math.pi * (95 - 50 * t) * t) * 0.9 + rnd.uniform(-1, 1) * 0.25 * math.exp(-t * 30)) * math.exp(-t * 9)
        out.append(v)
    return out


_SES = {}


def ses_dosyasi(olaylar, sure, yol):
    n = int(sure * SR) + SR // 10
    mix = [0.0] * n
    sev = {"woosh": 0.35, "pop": 0.22, "tik": 0.3, "ding": 0.42, "bum": 0.55}
    for t, tur in olaylar:
        if tur not in _SES:
            _SES[tur] = _sentez(tur)
        s = _SES[tur]
        b = int(t * SR)
        for i in range(max(0, min(len(s), n - b))):
            mix[b + i] += s[i] * sev[tur]
    tepe = max(1e-6, max(abs(x) for x in mix))
    k = min(1.0, 0.9 / tepe)
    veri = array.array("h", (int(max(-1, min(1, x * k)) * 32000) for x in mix))
    with wave.open(yol, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(veri.tobytes())


def yazi_sesi(y, bas=0.0, ara=0.07, en_cok=8):
    return [(bas + i * ara, "pop") for i in range(min(len(y.p), en_cok))]


# ---------------- ürün yardımcıları ----------------
def foto(u):
    return Hk.foto_bul(u)


def tur_adi(u):
    m = R.kucuk((u.get("ad", "") + " " + u.get("kat", "")))
    for k, a in (("çizme", "çizme"), ("cizme", "çizme"), ("babet", "babet"), ("terlik", "terlik"), ("sandalet", "sandalet"),
                 ("sneaker", "sneaker"), ("loafer", "loafer")):
        if k in m:
            return a
    if re.search(r"\bbot\b|postal", m):
        return "bot"
    return "ayakkabı"


KARAKTER = [
    (("siyah",), "Gizemli. Mesajı görür, *3 saat sonra* döner."),
    (("lacivert",), "Grubun sırdaşı. *Herkes* derdini ona anlatır."),
    (("kahve", "taba", "tarçın", "kestane", "camel"), "Sabah kahvesini içmeden *kimse* onunla konuşamaz."),
    (("bej", "krem", "ten", "nude", "kum"), "Çantasında her şey var: *şarj, kolonya, yara bandı.*"),
    (("bordo", "şarap", "sarap", "mürdüm"), "Ortama girdiği an *herkes* dönüp bakar."),
    (("gri", "füme", "fume", "antrasit"), "Sakin görünür ama kafasında *47 sekme* açık."),
    (("beyaz",), "Temizlik hastası. Yağmur yağınca *evden çıkmaz.*"),
    (("vizon",), "Zevkine kimse karışamaz, *karışan pişman olur.*"),
    (("haki", "yeşil", "yesil"), "Hafta sonu planı belli: *doğa, kamp, kaçış.*"),
    (("mavi",), "\"Her şey *yoluna girecek*\" diyen o arkadaş."),
    (("kırmızı", "kirmizi"), "Tartışmaya girdi mi *kazanan hep o.*"),
    (("pembe", "pudra", "lila", "mor"), "Kimsenin doğum gününü *unutmaz.*"),
    (("sarı", "sari", "hardal", "turuncu"), "Sabah 7'de bile *enerjisi tavan.*"),
    (("rugan", "gümüş", "gumus", "altın", "altin", "simli"), "Sade giriş yapamaz, *ışıl ışıl* gelir."),
]


def karakter(renk):
    r = R.kucuk(renk or "")
    for anahtar, cumle in KARAKTER:
        if any(a in r for a in anahtar):
            return cumle
    return "Kendi tarzı var, *kimseye benzemez.*"


def hizli_kesitler(us, zeminler, sn=0.45, etiket=True):
    """Hızlı renk/model geçişleri. Her kesme: flaş + punch + woosh."""
    out = []
    for i, u in enumerate(us):
        p = foto(u)
        if not p:
            continue
        zr = zeminler[i % len(zeminler)]
        r = renk_yaz(u) if etiket else ""
        et = rozet(r, 58, BEYAZ if zr in ACIK else KOYU, KOYU if zr in ACIK else SARI) if r else None

        def f(t, d, p=p, zr=zr, et=et):
            z = arka(zr).copy()
            urun(z, p, W / 2, 900, t)
            if et:
                koy(z, et, W / 2, 1400, pop(t, 0.15))
            return flas(z, t)
        out.append((sn, f, [(0, "woosh")]))
    return out


# ---------------- formatlar ----------------
def f_numara_yaz(us, wa, ig, ay):
    u = us[0]
    p = foto(u)
    hook = Yazi("Kaç *numara* giyiyorsun?", 108, SARI)

    def a(t, d):
        z = arka(SARI).copy()
        hook.ciz(z, W / 2, 250, t)
        urun(z, p, W / 2, 1010, t)
        return z
    sahneler = [(1.5, a, [(0, "woosh")] + yazi_sesi(hook))]
    sahneler += hizli_kesitler(us[1:5], [KOYU, KIRMIZI, KREM, KOYU])
    son_y = Yazi("Yorumlara *numaranı* yaz, stokta olanı söyleyelim", 72, KREM)
    dm = fiyat_damga(u.get("fiyat", 0), u.get("psf", 0))
    sahneler.append((3.2, lambda t, d: kapanis(KREM, son_y, p, dm, wa, t, 0.55, 1.0), [(0, "woosh"), (0.55, "bum"), (0.57, "ding")]))
    return sahneler, "Kaç numara giyiyorsun? 👇 Yorumlara yaz, stokta olan renkleri hemen söyleyelim."


def f_fiyat_tahmin(us, wa, ig, ay):
    u = us[0]
    p = foto(u)
    ta = tur_adi(u)
    hook = Yazi(f"Bu {ta} kaç TL? *Tahmin et*", 104, KOYU)
    sayilar = [buyuk_sayi(str(n), 320, KOYU) for n in (3, 2, 1)]

    def a(t, d):
        z = arka(KOYU).copy()
        hook.ciz(z, W / 2, 230, t)
        urun(z, p, W / 2, 1020, t)
        return z

    def b(t, d):
        z = arka(KOYU).copy()
        hook.ciz(z, W / 2, 230, 9)
        urun(z, p, W / 2, 1020, 1.6 + t, punch=False)
        i = min(2, int(t / 0.5))
        koy(z, sayilar[i], W / 2, 780, pop(t - i * 0.5, 0.18))
        return z
    dm = fiyat_damga(u.get("fiyat", 0), u.get("psf", 0))
    son_y = Yazi("Doğru bildin mi? *Yorumlara yaz*", 84, SARI)
    sahneler = [(1.6, a, [(0, "woosh")] + yazi_sesi(hook)),
                (1.5, b, [(0, "tik"), (0.5, "tik"), (1.0, "tik")]),
                (3.0, lambda t, d: kapanis(SARI, son_y, p, dm, wa, t, 0.0, 0.9), [(0, "bum"), (0.03, "ding")])]
    return sahneler, f"Bu {ta} kaç TL? Önce tahmin et, sonra izle 👀 Doğru bilen yorumlara yazsın 👇"


def f_hediye(us, wa, ig, ay):
    gun = {12: "Yılbaşı", 1: "Yılbaşı", 2: "Sevgililer Günü", 5: "Anneler Günü", 6: "Babalar Günü"}.get(ay, "")
    baslik = f"*{gun}* hediyesi bulamayanlar *kaydetsin*" if gun else "Hediye arayanlar *kaydetsin*"
    hook = Yazi(baslik, 96, KIRMIZI)
    secim = us[:4]

    def a(t, d):
        z = arka(KIRMIZI).copy()
        hook.ciz(z, W / 2, 240, t)
        urun(z, foto(secim[0]), W / 2, 1050, t, bh=700)
        return z
    sahneler = [(1.7, a, [(0, "woosh")] + yazi_sesi(hook))]
    for i, u in enumerate(secim):
        zr = [KREM, KOYU, SARI, KREM][i % 4]
        no = buyuk_sayi(str(i + 1), 220, zr)
        ad = Yazi(Hk.kisa_ad(u), 60, zr)
        fy = rozet(R.tl(u.get("fiyat", 0)), 64, BEYAZ, KIRMIZI)

        def f(t, d, u=u, zr=zr, no=no, ad=ad, fy=fy):
            z = arka(zr).copy()
            koy(z, no, 170, 330, pop(t, 0.18), aci=-8)
            urun(z, foto(u), W / 2 + 60, 880, t, bh=700)
            ad.ciz(z, W / 2, 1250, 9)
            koy(z, fy, W / 2, 1440, pop(t - 0.12, 0.18))
            return flas(z, t)
        sahneler.append((1.05, f, [(0, "woosh"), (0.12, "pop")]))
    son_y = Yazi("*Kaydet*, sonra lazım olur", 92, SARI)
    kk = [kalip(foto(u), 380, 330) for u in secim]

    def s(t, d):
        z = arka(SARI).copy()
        son_y.ciz(z, W / 2, 230, t)
        for i, im in enumerate(kk):
            r, k = divmod(i, 2)
            koy(z, im, W / 2 + (k - 0.5) * 460, 700 + r * 400, pop(t - i * 0.08, 0.2))
        if t > 0.8:
            cta_ciz(z, wa, t - 0.8)
        return flas(z, t)
    sahneler.append((2.8, s, [(0, "woosh")] + [(i * 0.08, "pop") for i in range(len(kk))]))
    return sahneler, f"{(gun + ' hediyesi') if gun else 'Hediye'} bulamayanlar için 🎁 Kaydet, sonra lazım olur. Hediye edeceğin kişiyi etiketle 👇"


def f_renk_dort(us, wa, ig, ay):
    secim = us[:4]
    hook = Yazi("Sadece *birini* alabilirsin", 100, KOYU)
    yer = [(W / 2 - 250, 760), (W / 2 + 250, 760), (W / 2 - 250, 1180), (W / 2 + 250, 1180)]
    kk = [kalip(foto(u), 400, 360) for u in secim]
    nos = [rozet(str(i + 1), 64, KOYU, SARI, pad=(26, 6)) for i in range(4)]

    def izgara(z, t, vurgu=None, giris=True):
        for i, (im, (x, y)) in enumerate(zip(kk, yer)):
            s = pop(t - i * 0.1, 0.22) if giris else 1
            if vurgu is not None:
                s *= 1.14 if i == vurgu else 0.88
            koy(z, im, x, y + math.sin(t * 3 + i) * 6, s)
            koy(z, nos[i], x - 160, y - 150, s)

    def a(t, d):
        z = arka(KOYU).copy()
        hook.ciz(z, W / 2, 240, t)
        izgara(z, t)
        return z
    adim = 0.18

    def b(t, d):
        z = arka(KOYU).copy()
        hook.ciz(z, W / 2, 240, 9)
        izgara(z, 2 + t, vurgu=int(t / adim) % 4, giris=False)
        return z
    son_y = Yazi("Hangisi? *Yorumlara 1-2-3-4 yaz*", 84, KOYU)

    def c(t, d):
        z = arka(KOYU).copy()
        son_y.ciz(z, W / 2, 230, t)
        izgara(z, 4 + t, giris=False)
        if t > 0.6:
            cta_ciz(z, wa, t - 0.6)
        return z
    sahneler = [(1.6, a, [(0, "woosh")] + [(i * 0.1, "pop") for i in range(4)]),
                (1.45, b, [(i * adim, "tik") for i in range(int(1.45 / adim))]),
                (2.6, c, [(0, "ding")])]
    return sahneler, "Sadece birini alabilirsin 👀 Hangisi? Yorumlara 1-2-3-4 yaz 👇"


def f_karakter(us, wa, ig, ay):
    secim = us[:4]
    hook = Yazi("Rengini seç, *karakterini* söyleyeyim", 92, SARI)
    kk = [kalip(foto(u), 380, 320) for u in secim]

    def a(t, d):
        z = arka(SARI).copy()
        hook.ciz(z, W / 2, 240, t)
        n = len(kk)
        for i, im in enumerate(kk):
            r, k = divmod(i, 2)
            sat_n = min(2, n - r * 2)
            koy(z, im, W / 2 + (k - (sat_n - 1) / 2) * 440, 820 + r * 400, pop(t - 0.3 - i * 0.08, 0.2))
        return z
    sahneler = [(1.9, a, [(0, "woosh")] + [(0.3 + i * 0.08, "pop") for i in range(len(kk))])]
    for i, u in enumerate(secim):
        zr = [KOYU, KIRMIZI][i % 2]
        r = renk_yaz(u) or "Bu renk"
        b1 = Yazi(f"*{r}* seçtiysen:", 96, zr)
        b2 = Yazi(karakter(r), 68, zr, gen=W - 170)

        def f(t, d, u=u, zr=zr, b1=b1, b2=b2):
            z = arka(zr).copy()
            b1.ciz(z, W / 2, 230, t)
            urun(z, foto(u), W / 2, 800, t, bh=600)
            b2.ciz(z, W / 2, 1160, t - 0.3, ara=0.06)
            return flas(z, t)
        sahneler.append((2.1, f, [(0, "woosh"), (0.3, "pop")]))
    son_y = Yazi("Seninki hangisi? *Arkadaşını etiketle*", 84, KREM)
    dm = fiyat_damga(min(x.get("fiyat", 0) for x in secim))

    def s(t, d):
        z = arka(KREM).copy()
        son_y.ciz(z, W / 2, 230, t)
        for i, im in enumerate(kk):
            koy(z, im, W / 2 + (i - (len(kk) - 1) / 2) * 250, 790, 0.68 * pop(t - i * 0.06, 0.2))
        koy(z, dm, W / 2, 1110, damga_olcek(t, 0.4), aci=-4)
        if t > 0.9:
            cta_ciz(z, wa, t - 0.9)
        return salla(flas(z, t), t, 0.4)
    sahneler.append((3.0, s, [(0, "woosh"), (0.4, "bum")]))
    return sahneler, "Rengini seç, karakterini söyleyelim 😄 Tuttu mu? Arkadaşını etiketle, onunkini bulsun 👇"


def f_son_cift(us, wa, ig, ay):
    u = min(us, key=lambda x: x.get("stok", 99))
    p = foto(u)
    stok = u.get("stok", 0)
    hook = Yazi(f"Bu renkte *son {stok} çift*" if stok <= 6 else "Bu model *tükenmek üzere*", 108, KIRMIZI)

    def a(t, d):
        z = arka(KIRMIZI).copy()
        hook.ciz(z, W / 2, 250, t)
        urun(z, p, W / 2, 1020, t)
        return salla(z, t, 0.35, 14)
    bedenler = [b for b in u.get("beden", []) if b.get("b") != "Standart"][:10]
    cipler = [rozet(b["b"], 56, BEYAZ if b.get("s", 0) > 0 else (95, 90, 84), YESIL if b.get("s", 0) > 0 else (52, 48, 44), pad=(22, 8), r=18)
              for b in bedenler]
    ky = Yazi("Kalan *numaralar*", 88, KOYU)

    def b(t, d):
        z = arka(KOYU).copy()
        ky.ciz(z, W / 2, 230, t)
        urun(z, p, W / 2, 740, t, bh=560)
        n = len(cipler)
        for i, c in enumerate(cipler):
            r, k = divmod(i, 5)
            sat = min(5, n - r * 5)
            koy(z, c, W / 2 + (k - (sat - 1) / 2) * 175, 1140 + r * 120, pop(t - 0.2 - i * 0.06, 0.15))
        return flas(z, t)
    dm = fiyat_damga(u.get("fiyat", 0), u.get("psf", 0))
    sy = Yazi("Kaçırmadan *WhatsApp'tan yaz*", 84, SARI)
    sahneler = [(1.6, a, [(0, "woosh"), (0.35, "bum")]),
                (2.2, b, [(0, "woosh")] + [(0.2 + i * 0.06, "tik") for i in range(len(cipler))]),
                (3.0, lambda t, d: kapanis(SARI, sy, p, dm, wa, t), KAPANIS_SES)]
    return sahneler, f"Bu renk tükenmek üzere ⏳ (Video hazırlanırken {stok} çift vardı; güncel stok sitede.) Kaçırmadan WhatsApp'tan yaz 👇"


_KAR = [(random.Random(i).uniform(0, W), random.Random(i + 99).uniform(0, H), random.Random(i + 7).uniform(3, 9)) for i in range(70)]


def kar(z, t):
    d = ImageDraw.Draw(z)
    for x, y, r in _KAR:
        yy = (y + t * (60 + r * 25)) % H
        xx = x + math.sin(t * 1.5 + y) * 14
        d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(255, 255, 255))


def f_pov(us, wa, ig, ay):
    kis = ay in (10, 11, 12, 1, 2, 3)
    baslik = "POV: İlk kar yağdı ve sen *hazırsın*" if kis else "POV: Hava ısındı ve sen *hazırsın*"
    hook = Yazi(baslik, 96, KOYU)
    p0 = foto(us[0])

    def a(t, d):
        z = arka(KOYU).copy()
        if kis:
            kar(z, t)
        hook.ciz(z, W / 2, 240, t)
        urun(z, p0, W / 2, 1030, t)
        return z
    sahneler = [(1.5, a, [(0, "woosh")] + yazi_sesi(hook))]
    sahneler += hizli_kesitler(us[1:7], [KREM, KIRMIZI, SARI, KOYU, KREM, KIRMIZI], sn=0.4)
    dm = fiyat_damga(min(x.get("fiyat", 0) for x in us))
    sy = Yazi("Sen de *hazır ol*", 100, KOYU)

    def s(t, d):
        z = kapanis(KOYU, sy, p0, dm, wa, t)
        if kis:
            kar(z, t + 3)
        return z
    sahneler.append((2.8, s, KAPANIS_SES))
    return sahneler, baslik.replace("*", "") + (" ❄️" if kis else " ☀️") + " Hangi rengi alırdın? Yorumlara yaz 👇"


def f_anne(us, wa, ig, ay):
    u = us[0]
    p = foto(u)

    def soz(kim, cumle, zr):
        a1 = Yazi(kim, 72, zr)
        a2 = Yazi(cumle, 100, zr, gen=W - 160)

        def f(t, d):
            z = arka(zr).copy()
            a1.ciz(z, W / 2, 560, t)
            a2.ciz(z, W / 2, 700, t - 0.25, ara=0.08)
            return flas(z, t)
        return f, yazi_sesi(a2, 0.25, 0.08)
    f1, s1 = soz("Annem:", "\"Kışın o ayakkabıyla *çıkma, üşürsün!*\"", KOYU)
    y2 = Yazi("Ben ertesi gün:", 100, SARI)

    def b(t, d):
        z = arka(SARI).copy()
        y2.ciz(z, W / 2, 250, t)
        urun(z, p, W / 2, 1000, t, olcek=pop(t - 0.15, 0.25))
        return salla(flas(z, t), t, 0.15, 14)
    f3, s3 = soz("Annem 2 gün sonra:", "\"Nereden aldın? *Bana da al.*\"", KIRMIZI)
    dm = fiyat_damga(u.get("fiyat", 0), u.get("psf", 0))
    sy = Yazi("Anneye de bir çift, *kendine de*", 84, KREM)
    sahneler = [(2.0, f1, [(0, "woosh")] + s1), (1.6, b, [(0, "woosh"), (0.15, "bum")]),
                (2.0, f3, [(0, "woosh")] + s3),
                (3.0, lambda t, d: kapanis(KREM, sy, p, dm, wa, t), KAPANIS_SES)]
    return sahneler, "Her annenin hikâyesi 😅 Anneni etiketle 👇"


def f_geri_sayim(us, wa, ig, ay):
    secim = us[:5]
    ta = tur_adi(secim[0])
    mevsim = "kışın" if ay in (10, 11, 12, 1, 2, 3) else "yazın"
    hook = Yazi(f"Bu {mevsim} en çok yakışacak *{len(secim)} {ta}*", 96, KOYU)

    def a(t, d):
        z = arka(KOYU).copy()
        hook.ciz(z, W / 2, 240, t)
        urun(z, foto(secim[-1]), W / 2, 1030, t, bh=700)
        return z
    sahneler = [(1.4, a, [(0, "woosh")] + yazi_sesi(hook))]
    for k, u in enumerate(reversed(secim)):
        no = len(secim) - k
        zr = [KREM, SARI, KOYU, KIRMIZI, SARI][k % 5]
        ny = buyuk_sayi(str(no), 260, zr)
        fy = rozet(R.tl(u.get("fiyat", 0)), 60, BEYAZ, KIRMIZI if zr != KIRMIZI else KOYU)
        bir = Yazi("*1 numara*", 84, zr) if no == 1 else None

        def f(t, d, u=u, zr=zr, ny=ny, fy=fy, bir=bir):
            z = arka(zr).copy()
            koy(z, ny, 190, 360, pop(t, 0.16), aci=-8)
            if bir:
                bir.ciz(z, W / 2 + 170, 300, t)
            urun(z, foto(u), W / 2 + 40, 900, t, bh=700)
            koy(z, fy, W / 2, 1400, pop(t - 0.12, 0.16))
            return flas(z, t)
        sahneler.append((1.5 if no == 1 else 0.95, f, [(0, "woosh"), (0.02, "pop")] + ([(0.1, "ding")] if no == 1 else [])))
    son = Yazi("Senin favorin *kaç numara?*", 90, KOYU)

    def s(t, d):
        z = arka(KOYU).copy()
        son.ciz(z, W / 2, 230, t)
        for i, u in enumerate(secim[:3]):
            koy(z, kalip(foto(u), 330, 300), W / 2 + (i - 1) * 330, 820, pop(t - i * 0.07, 0.2))
        if t > 0.6:
            cta_ciz(z, wa, t - 0.6)
        return flas(z, t)
    sahneler.append((2.6, s, [(0, "woosh")]))
    return sahneler, f"Bu {mevsim} en çok yakışacak {len(secim)} {ta} 🔥 Senin favorin kaç numara? Yorumlara yaz 👇"


def f_birini_sec(us, wa, ig, ay):
    ciftler = [(us[i], us[i + 1]) for i in range(0, min(len(us), 6) - 1, 2)]
    sahneler = []
    n1, n2 = rozet("1", 80, KOYU, SARI, pad=(30, 4)), rozet("2", 80, KOYU, SARI, pad=(30, 4))
    for ti, (a, b) in enumerate(ciftler, 1):
        zr = [KOYU, KIRMIZI, KOYU][ti - 1]
        bas = Yazi("Sadece *birini* seçebilirsin" if ti == 1 else f"Tur *{ti}/{len(ciftler)}*", 88, zr)
        sure = 2.0 if ti == 1 else 1.6
        cy = 430 if ti == 1 else 340

        def f(t, d, a=a, b=b, zr=zr, bas=bas, ilk=(ti == 1), cy=cy):
            z = arka(zr).copy()
            bas.ciz(z, W / 2, 200, t if ilk else 9)
            urun(z, foto(a), W / 2 - 40, 720, t, bw=760, bh=430)
            urun(z, foto(b), W / 2 + 40, 1230, t - 0.1, bw=760, bh=430)
            koy(z, n1, 140, 590, pop(t, 0.15))
            koy(z, n2, W - 140, 1100, pop(t - 0.1, 0.15))
            c = ImageDraw.Draw(z)
            kalan = max(0.0, 1 - t / d)
            c.rounded_rectangle((90, cy, 990, cy + 16), 8, fill=(255, 255, 255))
            if kalan > 0.01:
                c.rounded_rectangle((90, cy, 90 + 900 * kalan, cy + 16), 8, fill=SARI)
            return flas(z, t)
        sahneler.append((sure, f, [(0, "woosh")] + [(x * 0.4, "tik") for x in range(1, int(sure / 0.4))]))
    sy = Yazi("Seçimini yaz: *1-2-1* gibi", 92, SARI)
    hepsi = [x for c in ciftler for x in c]

    def s(t, d):
        z = arka(SARI).copy()
        sy.ciz(z, W / 2, 230, t)
        for i, u in enumerate(hepsi):
            r, k = divmod(i, 3)
            koy(z, kalip(foto(u), 280, 260), W / 2 + (k - 1) * 320, 660 + r * 330, pop(t - i * 0.05, 0.2))
        if t > 0.7:
            cta_ciz(z, wa, t - 0.7)
        return flas(z, t)
    sahneler.append((2.6, s, [(0, "woosh")]))
    return sahneler, "Sadece birini seçebilirsin 👀 Seçimini yorumlara yaz (1-2-1 gibi) 👇"


FORMAT = {"numara_yaz": f_numara_yaz, "fiyat_tahmin": f_fiyat_tahmin, "hediye": f_hediye, "renk_dort": f_renk_dort,
          "karakter": f_karakter, "son_cift": f_son_cift, "pov": f_pov, "anne": f_anne,
          "geri_sayim": f_geri_sayim, "birini_sec": f_birini_sec}
for _s in ("anne", "baba", "kanka", "maas", "hediye"):
    FORMAT["skec_" + _s] = None  # seslendirmeli mesajlaşma skeçleri (skec.py)
FORMAT["vitrin"] = FORMAT["koleksiyon"] = None  # premium lookbook (vitrin.py)
COK_MODEL = {"koleksiyon": (3, 5), "birini_sec": (4, 6), "geri_sayim": (3, 5), "hediye": (3, 4)}  # en az, en çok model
TEK_AILE_MIN_RENK = {"renk_dort": 4, "karakter": 3}


# ---------------- video yazma ----------------
def kaydet(sahneler, cikti, kapak=None):
    ff = R.ffmpeg_yolu()
    if not ff:
        raise RuntimeError("ffmpeg yok")
    olaylar, bas = [], 0.0
    for d, f, ses in sahneler:
        olaylar += [(bas + t, s) for t, s in ses]
        bas += max(1, round(d * FPS)) / FPS
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "s.wav")
        ses_dosyasi(olaylar, bas, wav)
        p = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                              "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", cikti],
                             stdin=subprocess.PIPE)
        try:
            for d, f, _ in sahneler:
                for i in range(max(1, round(d * FPS))):
                    p.stdin.write(f(i / FPS, d).tobytes())
        finally:
            p.stdin.close()
            p.wait()
    if p.returncode:
        raise RuntimeError("ffmpeg hata kodu %s" % p.returncode)
    if kapak:  # kapak: ilk sahne, yazı tamamen görünürken
        d, f, _ = sahneler[0]
        f(d - 0.05, d).convert("RGB").resize((540, 960)).save(kapak, quality=84)


ETIKET = {
    ("Kadın", "bot"): "#kadınbot #kışlıkbot #botmodelleri #kadınayakkabı",
    ("Erkek", "bot"): "#erkekbot #kışlıkbot #erkekayakkabı #botmodelleri",
    ("Kadın", ""): "#kadınayakkabı #ayakkabımodelleri #kombin",
    ("Erkek", ""): "#erkekayakkabı #erkekmodası #ayakkabımodelleri",
}


def aciklama_yaz(ilk, us, wa, ig):
    """Profesyonel Instagram açıklaması: ilk satır kanca, sonra ürün + özellik, net çağrı, az ama yerinde etiket."""
    u = us[0]
    try:
        import vitrin as V
        ad = V.guzel_ad(u) if len({Hk.aile(x) for x in us}) == 1 else "Videodaki modeller"
        oz = V.ozellikler(u) if len({Hk.aile(x) for x in us}) == 1 else []
    except Exception:
        ad, oz = Hk.kisa_ad(u), []
    fiyatlar = [x.get("fiyat", 0) for x in us if x.get("fiyat")]
    f = min(fiyatlar) if fiyatlar else 0
    fy = R.tl(f) + ("'den başlayan fiyatlarla" if len(set(fiyatlar)) > 1 else "")
    cins = u.get("cins") or ("Kadın" if "kadın" in R.kucuk(u.get("ad", "")) else "Erkek")
    ta = tur_adi(u)
    etiket = {"bot": "bot", "çizme": "çizme", "babet": "babet", "loafer": "loafer", "sneaker": "sneaker"}.get(ta, "ayakkabı")
    et = f"#nover #{R.kucuk(cins).replace('ı', 'ı')}{etiket} #{etiket}modelleri #kombin"
    satir = [ilk, "", f"{ad}" + (f" — {', '.join(oz)}" if oz else ""), f"{fy} · Kapıda ödeme · Ücretsiz kargo · Kolay değişim", "",
             f"Sipariş: profildeki link ya da WhatsApp {wa}", "Beğendiysen kaydet, sonra bakarsın.", "", et]
    return "\n".join(satir)


def uret(tur, us, wa, ig, cikti, kapak, ay):
    if tur in ("vitrin", "koleksiyon"):
        import vitrin
        ilk = vitrin.uret(tur, us, wa, ig, cikti, kapak, ay)
        return aciklama_yaz(ilk, us, wa, ig)
    if tur.startswith("skec_"):
        import skec
        ilk = skec.uret(tur[5:], us, wa, ig, cikti, kapak, ay)
        return aciklama_yaz(ilk, us, wa, ig)
    sahneler, ilk = FORMAT[tur](us, wa, ig, ay)
    kaydet(sahneler, cikti, kapak)
    return aciklama_yaz(ilk, us, wa, ig)


# ---------------- ürün seçimi ----------------
def tek_renkler(us):
    gor, out = set(), []
    for x in us:
        r = R.kucuk(R.renk_adi(x))
        if r not in gor and foto(x):
            gor.add(r)
            out.append(x)
    return out


def aileler(urunler):
    out = {}
    for u in urunler:
        if u.get("stok", 0) <= 0 or not u.get("fiyat") or not foto(u):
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
    tur = v["tur"]
    kat = v.get("kat")
    kat = [kat] if isinstance(kat, str) else (kat or [])
    for gevset, tekrar in ((False, False), (True, False), (False, True), (True, True)):
        aday = [(k, us) for k, us in ail.items() if (tekrar or k not in kullanilan) and uygun(us, v.get("cins"), [] if gevset else kat)]
        if tur in ("vitrin", "koleksiyon") and not kat:  # ayakkabı videolarına tişört/kemer/saat/tabanlık girmesin
            aday = [a for a in aday if not re.search(r"ti[sş][oö]rt|t-?shirt|kemer|saat|tabanl[iı]k", R.kucuk(a[1][0].get("ad", "") + " " + a[1][0].get("kat", "")))]
        aday.sort(key=lambda kv: (-len(tek_renkler(kv[1])), -sum(x.get("stok", 0) for x in kv[1])))
        if tur in COK_MODEL:
            en_az, en_cok = COK_MODEL[tur]
            if tur == "hediye":
                aday = [a for a in aday if "tabanlik" not in R.kucuk(a[1][0].get("ad", "") + a[1][0].get("kat", ""))]
                aday.sort(key=lambda kv: min(x.get("fiyat", 9e9) for x in kv[1]))
            if len(aday) >= en_az:
                secilen = aday[:en_cok]
                if tur == "birini_sec" and len(secilen) % 2:
                    secilen = secilen[:-1]
                return [k for k, _ in secilen], [us[0] for _, us in secilen]
        else:
            if tur == "son_cift":
                aday = [a for a in aday if min(x.get("stok", 99) for x in a[1]) <= 8]
                aday.sort(key=lambda kv: min(x.get("stok", 99) for x in kv[1]))
            aday = [a for a in aday if len(tek_renkler(a[1])) >= TEK_AILE_MIN_RENK.get(tur, 1)]
            if aday:
                k, us = aday[0]
                return [k], tek_renkler(us)
    return [], []


GUNLUK_SIRA = ("numara_yaz", "fiyat_tahmin", "renk_dort", "karakter", "son_cift", "pov", "anne")


def gunluk_video(us, sira, wa, ig, cikti, kapak, ay):
    """Günlük paket: çoğunlukla premium vitrin; her 4. gün bir skeç. Açıklamanın ilk satırını döner."""
    us = tek_renkler(us) or us
    import vitrin as _v
    if sira % 4 == 3 and not _v.SESSIZ:
        import skec
        sen = "baba" if us[0].get("cins") == "Erkek" and sira % 8 == 7 else "anne"
        return skec.uret(sen, us, wa, ig, cikti, kapak, ay)
    import vitrin
    return vitrin.uret("vitrin", us, wa, ig, cikti, kapak, ay)
