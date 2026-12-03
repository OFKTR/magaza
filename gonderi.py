"""NOVER - Günlük kaydırmalı gönderi (carousel), 1080x1350 (4:5, akışta en çok yer kaplayan boy).

Kapak + her model için tam ekran fotoğraf (numaralı) + sonda "hangisi?" kartı.
Numaralar yorum botuyla eşleşir: biri yoruma "2" yazınca 2 numaralı modelin linki DM'den gider.

gunluk.py çağırır:  gonderi.uret(modeller, baslik, wa, hedef_klasor, "2026-12-04")
"""
import re

from PIL import Image, ImageDraw

import hikaye as Hk
import reels as R

GW, GH = 1080, 1350
KOYU, KREM, ALTIN = (18, 16, 14), (246, 240, 232), (222, 196, 156)


def F(boy, kalin=True):
    return R.font("Poppins-Bold.ttf" if kalin else "Poppins-Medium.ttf", boy)


def _gradyan(yukseklik, guc, ust=True):
    g = Image.new("L", (1, yukseklik))
    for y in range(yukseklik):
        x = y / yukseklik
        g.putpixel((0, y), int(guc * ((1 - x) if ust else x) ** 1.5))
    return g.resize((GW, yukseklik))


def _yaz(c, xy, metin, f, renk, anchor="mm", golge=True):
    if golge:
        c.text((xy[0] + 2, xy[1] + 3), metin, font=f, fill=(0, 0, 0), anchor=anchor)
    c.text(xy, metin, font=f, fill=renk, anchor=anchor)


def _aralikli(c, xy, metin, f, renk, harf=14):
    """Harf aralıklı logo yazısı (ortalı)."""
    gen = sum(c.textlength(ch, font=f) for ch in metin) + harf * (len(metin) - 1)
    x = xy[0] - gen / 2
    for ch in metin:
        c.text((x, xy[1]), ch, font=f, fill=renk, anchor="lm")
        x += c.textlength(ch, font=f) + harf


def _satirlar(c, metin, f, gen, en_cok=2):
    return R.satir_bol(c, metin, f, gen)[:en_cok]


def numara_araligi(u):
    b = []
    for x in u.get("beden") or []:
        if x.get("s", 0) > 0:
            m = re.match(r"\d+", str(x.get("b", "")))
            if m:
                b.append(int(m.group()))
    if not b:
        return ""
    return f"{min(b)} numara" if min(b) == max(b) else f"{min(b)}–{max(b)} numara"


def fiyat_ciz(c, cx, y, fiyat, eski, boy=84):
    fp = F(boy)
    if eski and eski > fiyat:
        fe = F(int(boy * 0.5), False)
        ew, pw = c.textlength(R.tl(eski), font=fe), c.textlength(R.tl(fiyat), font=fp)
        x = cx - (ew + 28 + pw) / 2
        _yaz(c, (x, y), R.tl(eski), fe, (215, 205, 192), "lm")
        c.line((x - 4, y + 4, x + ew + 4, y - 4), fill=(235, 90, 75), width=5)
        _yaz(c, (x + ew + 28, y), R.tl(fiyat), fp, (255, 255, 255), "lm")
    else:
        _yaz(c, (cx, y), R.tl(fiyat), fp, (255, 255, 255))


def kapak(u, baslik, alt):
    im = Hk.kirp(Hk.foto_bul(u), GW, GH, 0.62)
    im.paste((10, 9, 8), (0, 0), _gradyan(760, 225))
    im.paste((0, 0, 0), (0, GH - 300), _gradyan(300, 120, ust=False))
    c = ImageDraw.Draw(im)
    _aralikli(c, (GW // 2, 120), "NOVER", F(40), ALTIN, 16)
    y = 225
    for s in _satirlar(c, baslik, F(92), GW - 150):
        _yaz(c, (GW // 2, y), s, F(92), (255, 255, 255))
        y += 108
    _yaz(c, (GW // 2, y + 6), alt, F(42, False), (238, 230, 218))
    # Kaydır çipi
    f = F(36)
    t = "Kaydır"
    tw = c.textlength(t, font=f)
    x1, y1 = GW - 60, GH - 70
    c.rounded_rectangle((x1 - tw - 110, y1 - 38, x1, y1 + 38), 38, fill=KREM)
    c.text((x1 - 82 - tw, y1), t, font=f, fill=KOYU, anchor="lm")
    ax = x1 - 34  # ok (fontta ok işareti olmayabilir, elle çizilir)
    c.line((ax - 30, y1, ax, y1), fill=KOYU, width=5)
    c.line((ax - 12, y1 - 13, ax + 1, y1), fill=KOYU, width=5)
    c.line((ax - 12, y1 + 13, ax + 1, y1), fill=KOYU, width=5)
    return im


def model_slayt(u, no, toplam, renk_sayisi):
    im = Hk.kirp(Hk.foto_bul(u), GW, GH, 0.62)
    im.paste((10, 9, 8), (0, 0), _gradyan(620, 215))
    im.paste((0, 0, 0), (0, GH - 260), _gradyan(260, 140, ust=False))
    c = ImageDraw.Draw(im)
    # numara rozeti
    c.ellipse((52, 52, 152, 152), fill=ALTIN)
    c.text((102, 101), str(no), font=F(58), fill=KOYU, anchor="mm")
    c.text((GW - 60, 102), f"{no}/{toplam}", font=F(34, False), fill=(235, 228, 218), anchor="rm")
    y = 235
    ad = Hk.ad_goster(u)
    for s in _satirlar(c, ad, F(70), GW - 140):
        _yaz(c, (GW // 2, y), s, F(70), (255, 255, 255))
        y += 84
    fiyat_ciz(c, GW // 2, y + 46, u.get("fiyat", 0), u.get("psf", 0))
    alt = [x for x in (f"{renk_sayisi} renk" if renk_sayisi > 1 else R.renk_adi(u), numara_araligi(u)) if x]
    if alt:
        _yaz(c, (GW // 2, GH - 80), "  ·  ".join(alt), F(38, False), (245, 240, 232))
    return im


def son_kart(modeller, wa):
    im = Image.new("RGB", (GW, GH), KOYU)
    c = ImageDraw.Draw(im)
    _aralikli(c, (GW // 2, 100), "NOVER", F(40), ALTIN, 16)
    _yaz(c, (GW // 2, 200), "Hangisi senin tarzın?", F(70), KREM, golge=False)
    _yaz(c, (GW // 2, 272), "Numarasını yorumlara yaz,", F(40, False), (214, 206, 196), golge=False)
    _yaz(c, (GW // 2, 322), "linkini DM'den gönderelim.", F(40, False), (214, 206, 196), golge=False)
    n = min(len(modeller), 4)
    sut = 2 if n > 1 else 1
    sat = (n + sut - 1) // sut
    bos, ust, alt = 18, 390, GH - 250
    hw = (GW - 120 - bos * (sut - 1)) // sut
    hh = (alt - ust - bos * (sat - 1)) // sat
    for i, u in enumerate(modeller[:n]):
        x = 60 + (i % sut) * (hw + bos)
        y = ust + (i // sut) * (hh + bos)
        Hk.yuvarlak_yapistir(im, Hk.kirp(Hk.foto_bul(u), hw, hh, 0.62), x, y, 22)
        c.ellipse((x + 16, y + 16, x + 82, y + 82), fill=ALTIN)
        c.text((x + 49, y + 49), str(i + 1), font=F(40), fill=KOYU, anchor="mm")
        f = F(32)
        t = R.tl(u.get("fiyat", 0))
        tw = c.textlength(t, font=f)
        c.rounded_rectangle((x + hw / 2 - tw / 2 - 18, y + hh - 66, x + hw / 2 + tw / 2 + 18, y + hh - 18), 24, fill=KREM)
        c.text((x + hw / 2, y + hh - 42), t, font=f, fill=KOYU, anchor="mm")
    _yaz(c, (GW // 2, GH - 185), "Kapıda ödeme  ·  Ücretsiz kargo  ·  Kolay değişim", F(34, False), KREM, golge=False)
    _yaz(c, (GW // 2, GH - 118), f"WhatsApp  {wa}", F(46), ALTIN, golge=False)
    _yaz(c, (GW // 2, GH - 60), "noverayakkabi.com", F(34, False), (180, 172, 162), golge=False)
    return im


def uret(gruplar, baslik, alt, wa, hedef, on):
    """gruplar: [[aynı modelin renkleri], ...] (en fazla 5 model). Dosya adlarını döner."""
    gruplar = [g for g in gruplar if g and Hk.foto_bul(g[0])][:5]
    if len(gruplar) < 2:
        return []
    modeller = [g[0] for g in gruplar]
    dosyalar = []

    def kaydet(im, ad):
        Hk.kaydet_jpg(im, hedef, ad)
        dosyalar.append(ad)

    kaydet(kapak(modeller[0], baslik, alt), f"{on}-g0.jpg")
    for i, g in enumerate(gruplar, 1):
        kaydet(model_slayt(g[0], i, len(gruplar), len(g)), f"{on}-g{i}.jpg")
    kaydet(son_kart(modeller, wa), f"{on}-g{len(gruplar) + 1}.jpg")
    return dosyalar
