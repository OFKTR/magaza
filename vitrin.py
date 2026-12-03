"""NOVER - premium "lookbook" Reels: gerçek, giyilmiş ürün fotoğrafları tam ekran, yavaş kamera hareketi,
sade yazılar, ürünün gerçek özellikleri (açıklamadan), sakin profesyonel seslendirme, zarif fiyat kartı.

Formatlar:
  vitrin      tek model: tüm açılar + diğer renkler, özellikler, fiyat kartı
  koleksiyon  4-5 model art arda: ad + fiyat, sonda "Hangisi senin tarzın?"
"""
import math
import os
import re

from PIL import Image, ImageDraw, ImageFilter

import reels as R
import hikaye as Hk
import reel_motor as M
import skec as S

W, H, FPS = M.W, M.H, 30
BEYAZ, KOYU = (255, 255, 255), (18, 16, 14)
ALTIN = (222, 196, 156)

SESSIZ = bool(S.SES_AYAR.get("kapali"))  # ayarlar.json > seslendirme > kapali: true -> video sessiz, müzik Instagram'dan


def konus(metin, ses):
    return (None, 0.0) if SESSIZ else S.konus(metin, ses)


S.SESLER.setdefault("sunucu_k", ("tr-TR-EmelNeural", "+0%", "+0Hz"))
S.SESLER.setdefault("sunucu_e", ("tr-TR-AhmetNeural", "+0%", "-2Hz"))


def fotolar(u, en_cok=6):
    out = []
    for r in (u.get("resim") or [])[:en_cok + 2]:
        p = R.yerel_resim(r)
        if p:
            try:
                im = Image.open(p)
                if min(im.size) >= 300:
                    out.append(p)
            except Exception:
                pass
        if len(out) >= en_cok:
            break
    return out


# ---------- görüntü ----------
_KAP = {}
BUYUK = 1.16


def kaplama(yol):
    """Ekranı dolduracak büyüklükte (W*BUYUK x H*BUYUK) kırpılmış görsel; ayakkabı genelde altta olduğu için aşağı odaklı."""
    if yol in _KAP:
        return _KAP[yol]
    im = Image.open(yol).convert("RGB")
    bw, bh = int(W * BUYUK), int(H * BUYUK)
    o = max(bw / im.width, bh / im.height)
    im = im.resize((int(im.width * o) + 1, int(im.height * o) + 1), Image.LANCZOS)
    x0 = (im.width - bw) // 2
    y0 = int((im.height - bh) * 0.62)
    im = im.crop((x0, y0, x0 + bw, y0 + bh))
    _KAP[yol] = im
    return im


def kamera(yol, p, yon):
    """Ken Burns: p 0->1; yon 0 yakınlaş, 1 uzaklaş, 2 sola kay, 3 sağa kay."""
    big = kaplama(yol)
    bw, bh = big.size
    if yon in (0, 1):
        q = p if yon == 0 else 1 - p
        k = 1 + (BUYUK - 1) * q            # 1 -> BUYUK
        cw, ch = bw / k, bh / k
        cx, cy = bw / 2, bh / 2 + (bh - ch) * 0.15
    else:
        k = 1 + (BUYUK - 1) * 0.6
        cw, ch = bw / k, bh / k
        kay = (bw - cw) / 2 * (p * 2 - 1) * (1 if yon == 2 else -1)
        cx, cy = bw / 2 + kay, bh / 2
    kutu = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
    return big.resize((W, H), Image.BILINEAR, box=kutu)


_GRAD = {}


def gradyan(ust=True, yukseklik=620, guc=170):
    k = (ust, yukseklik, guc)
    if k not in _GRAD:
        g = Image.new("L", (1, yukseklik))
        for y in range(yukseklik):
            x = y / yukseklik
            a = (1 - x) if ust else x
            g.putpixel((0, y), int(guc * a ** 1.6))
        _GRAD[k] = g.resize((W, yukseklik))
    return _GRAD[k]


def karart(z):
    z.paste((0, 0, 0), (0, 0), gradyan(True, 560, 150))
    z.paste((0, 0, 0), (0, H - 900), gradyan(False, 900, 200))
    return z


def yazi(metin, boy, renk=BEYAZ, kalin=True, gen=W - 180, ara=1.18, golge=True, harf=0):
    f = M.F(boy, kalin)
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    satir = R.satir_bol(olc, metin, f, gen)
    lh = int(boy * ara)

    def gen_(s):
        return olc.textlength(s, font=f) + harf * max(0, len(s) - 1)
    ww = int(max(gen_(s) for s in satir)) + 80
    hh = lh * len(satir) + 60
    im = Image.new("RGBA", (ww, hh), (0, 0, 0, 0))
    if golge:
        g = Image.new("L", (ww, hh), 0)
        dg = ImageDraw.Draw(g)
    d = ImageDraw.Draw(im)
    for i, s in enumerate(satir):
        y = 30 + i * lh
        x = (ww - gen_(s)) / 2
        if harf:
            for ch in s:
                if golge:
                    dg.text((x, y + 4), ch, font=f, fill=200)
                d.text((x, y), ch, font=f, fill=renk)
                x += olc.textlength(ch, font=f) + harf
        else:
            if golge:
                dg.text((x, y + 4), s, font=f, fill=200)
            d.text((x, y), s, font=f, fill=renk)
    if golge:
        alt = Image.new("RGBA", (ww, hh), (0, 0, 0, 0))
        alt.paste((0, 0, 0, 255), (0, 0), g.filter(ImageFilter.GaussianBlur(9)))
        alt.alpha_composite(im)
        im = alt
    return im


def belir(z, im, cx, cy, t, d=0.45, kay=40):
    """Yumuşak belirme + hafif yukarı kayma."""
    if t <= 0:
        return
    k = M.ease(t / d)
    if k < 1:
        a = im.copy()
        a.putalpha(a.getchannel("A").point(lambda v: int(v * k)))
        im = a
    z.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2 + (1 - k) * kay)), im)


def sonsuz(z, im, cx, cy, t, d1, d=0.35):
    """t<d1 iken görünür; sonda söner."""
    if t < 0:
        return
    if t > d1:
        k = 1 - M.ease((t - d1) / d)
        if k <= 0:
            return
        a = im.copy()
        a.putalpha(a.getchannel("A").point(lambda v: int(v * k)))
        im = a
        z.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)
        return
    belir(z, im, cx, cy, t)


# ---------- metin içeriği ----------
def soz_ozellik(x):
    """Ekrandaki kısa özelliği konuşma diline çevirir."""
    k = R.kucuk(x)
    if "iç astar" in k:
        return "içi " + M.tr_kucuk(x.replace(" iç astar", "")) + " astarlı"
    if k.endswith(" topuk"):
        return "topuğu " + x[:-6].replace("cm", " santim").replace("  ", " ")
    if "ortopedik" in k:
        return "tabanı da ortopedik"
    if k.endswith(" taban"):
        return "tabanı " + M.tr_kucuk(x[:-6])
    if "deri" in k or "süet" in k or "triko" in k or "kumaş" in k:
        kk = M.tr_kucuk(x)
        sesli = [c for c in kk if c in "aıoueiöü"]
        u_ = "a" if sesli and sesli[-1] in "aıou" else "e"
        d_ = "t" if kk[-1] in "fstkçşhp" else "d"
        return f"{kk}{d_}{u_}n yapılmış"
    return M.tr_kucuk(x)


def soz_giris(u, ay):
    ta = M.tur_adi(u)
    kis = ay in (10, 11, 12, 1, 2, 3)
    m = R.kucuk(u.get("ad", "") + " " + u.get("kat", ""))
    if ta in ("bot", "çizme"):
        return "Kış geldi, ayaklar üşümesin." if kis else "Yeni sezonun favorisi."
    if ta == "loafer":
        return "Hem kotla hem kumaş pantolonla giyebileceğin bir model."
    if ta == "babet":
        return "Bütün gün ayağında unutacağın bir babet."
    if "topuklu" in m:
        return "Şık ama yormayan bir topuklu arıyorsan, bak."
    return "Bunu bir görmen lazım."


def ozellikler(u, en_cok=3):
    acik = u.get("acik") or ""
    out = []
    for satir in acik.splitlines():
        if ":" not in satir:
            continue
        k, v = [x.strip() for x in satir.split(":", 1)]
        kk, v2 = R.kucuk(k), re.sub(r"%\s*\d+\s*", "", v).strip().rstrip(".")
        if not v2 or len(v2) > 28:
            continue
        v2 = M.tr_baslik(v2) if v2.isupper() else v2[:1].upper() + v2[1:]
        if "malzeme" in kk or kk in ("materyal", "malzeme"):
            out.append(v2)
        elif "astar" in kk:
            out.append(f"{v2} iç astar")
        elif "topuk" in kk:
            out.append(f"{M.tr_kucuk(v2)} topuk")
        elif "taban" in kk:
            out.append(f"{v2} taban")
        elif "bilek" in kk or "konç" in kk:
            out.append(f"{M.tr_kucuk(v2)} {M.tr_kucuk(k)}")
    if "ortopedi" in R.kucuk(acik) and not any("ortopedi" in R.kucuk(x) for x in out):
        out.append("Ortopedik taban")
    temiz = []
    for x in out:
        if R.kucuk(x) not in {R.kucuk(y) for y in temiz}:
            temiz.append(x)
    return temiz[:en_cok]


def guzel_ad(u):
    """Ekranda ve seslendirmede kullanılacak okunur model adı."""
    k = re.sub(r"^(?:[A-ZÇĞİÖŞÜ]{2,4}\s+)+", "", Hk.kisa_ad(u)).strip()
    if len(k) >= 12 and len(k.split()) >= 2:
        return k
    ad = re.sub(r"^\s*[A-Za-z0-9]{3,}[A-Za-z0-9\-]*\s*-\s*", "", u.get("ad", ""))
    if " - " in ad:
        ad = ad.rsplit(" - ", 1)[0]
    renk_k = {R.kucuk(w) for w in re.split(r"[\s/]+", R.renk_adi(u) or "") if len(w) > 2}
    kel = [w for w in ad.split() if not re.fullmatch(r"[A-ZÇĞİÖŞÜ]{2,4}", w) and R.kucuk(w) not in renk_k]
    ad = " ".join(kel)
    ad = M.tr_baslik(ad) if ad.isupper() else ad
    s = ""
    for w in ad.split():
        if len(s) + len(w) + 1 > 34:
            break
        s = (s + " " + w).strip()
    return s or k


def kanca(u, ay):
    ta = M.tur_adi(u)
    kis = ay in (10, 11, 12, 1, 2, 3)
    m = R.kucuk(u.get("ad", "") + " " + u.get("kat", ""))
    if ta in ("bot", "çizme"):
        return "Kışa hazır" if kis else "Yeni sezon"
    if ta == "loafer":
        return "Her kombine uyan loafer"
    if ta == "babet":
        return "Gün boyu şık"
    if "topuklu" in m:
        return "Zarif ve rahat"
    if ta == "terlik":
        return "Evde de şık"
    return "Yeni sezon"


RENK_KOD = {"siyah": (20, 20, 20), "beyaz": (245, 245, 245), "taba": (165, 98, 48), "kahve": (100, 62, 38), "bej": (214, 192, 160),
            "krem": (236, 226, 204), "gri": (140, 140, 140), "füme": (90, 90, 95), "antrasit": (60, 62, 66), "lacivert": (28, 38, 80),
            "bordo": (110, 22, 36), "vizon": (152, 132, 112), "haki": (110, 112, 72), "yeşil": (40, 110, 60), "mavi": (50, 100, 190),
            "kırmızı": (200, 30, 40), "pembe": (230, 160, 180), "nude": (222, 190, 165), "ten": (222, 190, 165), "rugan": (10, 10, 10),
            "kum": (200, 180, 140), "camel": (190, 140, 90), "pudra": (235, 200, 200), "gümüş": (190, 190, 196), "altın": (205, 170, 90)}


def renk_rgb(u):
    r = R.kucuk(M.renk_yaz(u))
    for k, v in RENK_KOD.items():
        if k in r:
            return v
    return (150, 140, 130)


# ---------- sahneler ----------
def son_kart(bg_yol, ust, ad, alt, fiyat_yazi, us, wa, ig, kucukler=None):
    """Bulanık arka plan üstünde sade kapanış (statik katmanlar + zamanla belirme)."""
    bg = kaplama(bg_yol).resize((W // 6, H // 6)).filter(ImageFilter.GaussianBlur(6)).resize((W, H), Image.BILINEAR)
    bg = Image.blend(bg, Image.new("RGB", (W, H), KOYU), 0.62)
    parcalar = []
    y = 330
    parcalar.append((yazi("NOVER", 46, ALTIN, harf=16, golge=False), y)); y += 100
    if ust:
        parcalar.append((yazi(ust, 50, (230, 224, 214), kalin=False, golge=False), y)); y += 100
    a = yazi(ad, 88, BEYAZ, golge=False)
    parcalar.append((a, y + a.height / 2 - 40)); y += a.height + 10
    if kucukler:
        n = len(kucukler)
        tw = 210
        sat = Image.new("RGBA", (n * tw + (n - 1) * 20, 280), (0, 0, 0, 0))
        for i, p in enumerate(kucukler):
            t = kaplama(p).resize((tw, 280), Image.LANCZOS, box=(kaplama(p).width * 0.12, kaplama(p).height * 0.25,
                                                                   kaplama(p).width * 0.88, kaplama(p).height * 0.95))
            m = Image.new("L", (tw, 280), 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, tw - 1, 279), 22, fill=255)
            sat.paste(t, (i * (tw + 20), 0), m)
        parcalar.append((sat, y + 160)); y += 330
    else:
        renkler = []
        for u in us[:7]:
            c = renk_rgb(u)
            if c not in renkler:
                renkler.append(c)
        if len(renkler) > 1:
            n = len(renkler)
            sat = Image.new("RGBA", (n * 70, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(sat)
            for i, c in enumerate(renkler):
                d.ellipse((i * 70 + 6, 6, i * 70 + 58, 58), fill=c, outline=(255, 255, 255), width=3)
            parcalar.append((sat, y + 40)); y += 110
            parcalar.append((yazi(f"{len(renkler)} renk seçeneği", 46, (220, 214, 204), kalin=False, golge=False), y)); y += 90
    y += 20
    parcalar.append((yazi(fiyat_yazi, 124, BEYAZ, golge=False), y + 50)); y += 190
    cizgi = Image.new("RGBA", (420, 3), ALTIN + (255,))
    parcalar.append((cizgi, y)); y += 50
    for s in alt:
        parcalar.append((yazi(s, 48, (236, 230, 220), kalin=False, golge=False), y)); y += 74
    y += 30
    pill = M.rozet("WhatsApp " + wa, 52, KOYU, ALTIN, pad=(38, 16))
    parcalar.append((pill, y + 20)); y += 110
    if ig:
        parcalar.append((yazi("@" + ig, 44, (210, 202, 190), kalin=False, golge=False), y + 10))

    def f(t, d):
        z = bg.copy()
        for i, (im, yy) in enumerate(parcalar):
            belir(z, im, W / 2, yy, t - 0.1 - i * 0.07, 0.5, 30)
        return z
    return f


def foto_sahnesi(yol, yon, katmanlar):
    """katmanlar: [(rgba, cx, cy, baslangic, bitis)] - zaman sahnenin kendi zamanı."""
    def f(t, d):
        z = karart(kamera(yol, min(1.0, t / max(d, 0.01)), yon))
        for im, cx, cy, b, s in katmanlar:
            if s is None:
                belir(z, im, cx, cy, t - b)
            else:
                sonsuz(z, im, cx, cy, t - b, s - b)
        return z
    return f


def birlestir(sahneler, gecis=0.22):
    """[(sure, f)] -> tek çizim fonksiyonu; sahneler arası yumuşak geçiş."""
    bas, t = [], 0.0
    for d, f in sahneler:
        bas.append(t)
        t += d
    toplam = t

    def ciz(t):
        i = max(k for k, b in enumerate(bas) if b <= t) if t >= 0 else 0
        d, f = sahneler[i]
        z = f(t - bas[i], d)
        if i + 1 < len(sahneler) and t > bas[i] + d - gecis:
            k = (t - (bas[i] + d - gecis)) / gecis
            d2, f2 = sahneler[i + 1]
            z = Image.blend(z, f2(0.0, d2), M.ease(k))
        return z
    return ciz, toplam


def vitrin(us, wa, ig, ay):
    u = us[0]
    ana = fotolar(u, 6)
    diger = []
    for x in us[1:5]:
        fx = fotolar(x, 1)
        if fx:
            diger.append((x, fx[0]))
    ses = "sunucu_k" if u.get("cins") == "Kadın" else "sunucu_e"
    ad = guzel_ad(u)
    oz = ozellikler(u)
    renk_n = len({R.kucuk(M.renk_yaz(x)) for x in us})
    bedenler = [b["b"] for b in (u.get("beden") or []) if b.get("s", 0) > 0 and b.get("b", "").isdigit()]
    sozler = [soz_ozellik(x) for x in oz]
    oz_cumle = ""
    if sozler:
        oz_cumle = (", ".join(sozler[:-1]) + ", " + sozler[-1] if len(sozler) > 1 else sozler[0]) + "."
        oz_cumle = oz_cumle[:1].upper() + oz_cumle[1:]
    konusma_a = f"{soz_giris(u, ay)} Bu, {ad}. {oz_cumle} " + (f"{renk_n} farklı rengi var." if renk_n > 1 else "")
    fiyat = min(x.get("fiyat", 0) for x in us)
    konusma_b = f"Fiyatı {int(fiyat)} lira. Kapıda ödüyorsun, kargo da bizden."
    a1, d1 = konus(konusma_a, ses)
    a2, d2 = konus(konusma_b, ses)

    plan = [(p, None) for p in ana] + [(p, x) for x, p in diger]
    foto_sure = max(8.5 if SESSIZ else 7.0, d1 + 1.4)
    n = min(len(plan), max(4, int(foto_sure / 1.0)))
    plan = plan[:n]
    her = foto_sure / len(plan)
    k_im = yazi(kanca(u, ay), 104)
    ad_im = yazi(ad, 58, (244, 238, 228), kalin=False)
    oz_im = [yazi(x, 58) for x in oz]
    sahneler, t0 = [], 0.0
    oz_bas = 2.0
    for i, (p, renkli) in enumerate(plan):
        kat = []
        if i == 0:
            kat += [(k_im, W / 2, 560, 0.15, 2.0 if len(plan) > 1 else None), (ad_im, W / 2, 680, 0.45, 2.0)]
        # özellikler alt üçte birde, sırayla
        for j, im in enumerate(oz_im):
            b = oz_bas + j * 1.6 - t0
            s = b + 1.4
            if s > 0 and b < her:
                kat.append((im, W / 2, 1380, b, s))
        if renkli is not None:
            kat.append((M.rozet(M.renk_yaz(renkli), 46, KOYU, ALTIN, pad=(28, 10)), W / 2, 1520, 0.1, her + 1))
        sahneler.append((her, foto_sahnesi(p, i % 4, kat)))
        t0 += her
    alt = ["Kapıda ödeme · Ücretsiz kargo", "Numara olmazsa değişim"]
    if bedenler:
        alt.insert(0, f"Numara {bedenler[0]}–{bedenler[-1]}" if len(bedenler) > 1 else f"Numara {bedenler[0]}")
    son_d = max(3.4, d2 + 1.0)
    sahneler.append((son_d, son_kart(ana[-1], kanca(u, ay), ad, alt, R.tl(fiyat), us, wa, ig)))
    ciz, toplam = birlestir(sahneler)
    sesler = []
    if a1 is not None:
        sesler.append((0.5, a1))
    if a2 is not None:
        sesler.append((foto_sure + 0.45, a2))
    ilk = f"{kanca(u, ay)} ✨ {ad}" + (" — " + ", ".join(oz) if oz else "") + ". Hangi rengi seçerdin? Yorumlara yaz 👇"
    return ciz, toplam, sesler, ilk


def koleksiyon(us, wa, ig, ay):
    secim = [u for u in us if fotolar(u, 1)][:5]
    ses = "sunucu_k" if secim[0].get("cins") == "Kadın" else "sunucu_e"
    kis = ay in (10, 11, 12, 1, 2, 3)
    ta = M.tur_adi(secim[0])
    baslik = ("Kış koleksiyonu" if kis else "Yeni sezon")
    konusma_a = (f"Kış için {len(secim)} model seçtik." if kis else f"Yeni sezondan {len(secim)} model seçtik.") + " Hepsi kapıda ödemeli, kargosu da bizden."
    konusma_b = "Sence hangisi? Numarasını yorumlara yaz."
    a1, d1 = konus(konusma_a, ses)
    a2, d2 = konus(konusma_b, ses)
    sahneler = []
    b_im = yazi(baslik, 100)
    alt_im = yazi(f"{len(secim)} model · Kapıda ödeme", 48, (240, 234, 224), kalin=False)
    for i, u in enumerate(secim):
        fs = fotolar(u, 2)
        ad_im = yazi(guzel_ad(u), 64)
        fy_im = M.rozet(R.tl(u.get("fiyat", 0)), 50, KOYU, ALTIN, pad=(30, 10))
        no_im = yazi(f"{i + 1}/{len(secim)}", 40, ALTIN, kalin=False)
        for k, p in enumerate(fs):
            kat = [(no_im, W / 2, 300, 0.05, None)] if not (i == 0 and k == 0) else []
            if i == 0 and k == 0:
                kat += [(b_im, W / 2, 560, 0.15, 1.9), (alt_im, W / 2, 680, 0.4, 1.9)]
            if k == len(fs) - 1 or len(fs) == 1:
                kat += [(ad_im, W / 2, 1330, 0.1, None), (fy_im, W / 2, 1450, 0.25, None)]
            sahneler.append((2.2 if (i == 0 and k == 0) else 1.15, foto_sahnesi(p, (i + k) % 4, kat)))
    son_d = max(3.4, d2 + 1.0)
    kk = [fotolar(u, 1)[0] for u in secim[:4]]
    sahneler.append((son_d, son_kart(kk[0], baslik, "Hangisi senin tarzın?", ["Kapıda ödeme · Ücretsiz kargo", "Numara olmazsa değişim"],
                                     R.tl(min(u.get("fiyat", 0) for u in secim)) + "'den", secim, wa, ig, kucukler=kk)))
    ciz, toplam = birlestir(sahneler)
    sesler = []
    if a1 is not None:
        sesler.append((0.4, a1))
    if a2 is not None:
        sesler.append((toplam - son_d + 0.45, a2))
    return ciz, toplam, sesler, f"{baslik} ✨ {len(secim)} model, hepsi kapıda ödemeli. Hangisi senin tarzın? Yorumlara numarasını yaz 👇"


FORMAT = {"vitrin": vitrin, "koleksiyon": koleksiyon}


def uret(tur, us, wa, ig, cikti, kapak, ay):
    once = dict(S.DURUM)
    ciz, toplam, sesler, ilk = FORMAT[tur](us, wa, ig, ay)
    S.kaydet(lambda t: ciz(min(t, toplam - 0.001)), toplam, sesler, [], cikti, None)
    if kapak:
        ciz(1.2).convert("RGB").resize((540, 960)).save(kapak, quality=85)
    print(f"vitrin: {tur} {os.path.basename(cikti)} {toplam:.1f} sn, ses {S.DURUM['ses_ok'] - once['ses_ok']}/{S.DURUM['ses_yok'] - once['ses_yok']} (yeni/sessiz)")
    return ilk
