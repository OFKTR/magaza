"""NOVER - Instagram hikâye görselleri ve öne çıkan kapakları.

hikaye.json'daki her öne çıkan (Kadın Bot, Babet...) için her modelden bir 1080x1920 hikâye görseli,
her öne çıkan için bir kapak ve bir 'Nasıl sipariş verilir' bilgi seti üretir.
Çıktı: site/hikaye/  (index.html = telefondan indir / linki kopyala / Paylaştım işaretle)

Çalıştırma: guncelle.py'den sonra  ->  python3 hikaye.py
"""
import html
import json
import os
import re
import sys

from PIL import Image, ImageDraw

import reels as R

W, H, KOYU, KREM, VURGU = R.W, R.H, R.KOYU, R.KREM, R.VURGU
SITE_URL = "https://noverayakkabi.com"


def ad_goster(u):
    """Görsellerde gösterilecek temiz model adı (tek kelimeye düşmez, renk/kod içermez)."""
    import vitrin as V
    return V.guzel_ad(u)


def tedarikci_kodu_sil(ad):
    """Baştaki CST/GABT/GSST gibi tedarikçi kısaltmalarını siler (LUNA, AMBER gibi model adlarına dokunmaz)."""
    kel = ad.split()
    while len(kel) > 1 and re.fullmatch(r"[A-ZÇĞİÖŞÜ]{2,4}", kel[0]) and sum(c in "AEIİOÖUÜ" for c in kel[0]) <= 1:
        kel.pop(0)
    return " ".join(kel)


def kisa_ad(u):
    ad = u.get("ad", "")
    ad = re.sub(r"^\s*[A-Z0-9]{3,}[A-Z0-9\-]*\s*-\s*", "", ad)  # baştaki ürün kodu
    ad = tedarikci_kodu_sil(ad)
    if " - " in ad:
        ad = ad.rsplit(" - ", 1)[0]  # sondaki renk
    if not ad.isupper():  # sondaki tedarikçi kısaltması (CKT, KRT...); tamamı büyük harfli adlarda BOT gibi kelimeleri silmesin
        ad = re.sub(r"\b[A-Z]{2,4}\b(?=\s*$)", "", ad).strip()
    renk_k = {R.kucuk(w) for w in re.split(r"[\s/]+", R.renk_adi(u) or "") if len(w) > 2}
    if renk_k:
        ad = " ".join(w for w in ad.split() if R.kucuk(w) not in renk_k) or ad
    if ad.isupper():
        # ilk kelime genelde yabancı model adı (FIORA -> Fiora), gerisi Türkçe (KIŞLIK -> Kışlık)
        ad = " ".join(w[:1] + (w[1:].lower() if i == 0 else w[1:].replace("I", "ı").replace("İ", "i").lower())
                      for i, w in enumerate(ad.split()))
    dolgu = {"kadın", "erkek", "ortopedik", "bağcıksız", "rahat", "taban", "tabanlı", "ayakkabı", "ayakkabısı", "günlük", "unisex"}
    kel = [k for k in ad.split() if R.kucuk(k).replace("i", "ı") not in dolgu and R.kucuk(k) not in {R.kucuk(x) for x in dolgu}]
    s = ""
    for k in kel:
        if len(s) + len(k) + 1 > 30:
            break
        s = (s + " " + k).strip()
    return s or ad[:30]


def yaz_ortali(c, y, metin, f, renk, golge=True):
    if golge:
        c.text((W // 2 + 3, y + 3), metin, font=f, fill=(0, 0, 0), anchor="mt")
    c.text((W // 2, y), metin, font=f, fill=renk, anchor="mt")


def hikaye_gorseli(foto, ust, ad, renk_sayisi, fiyat, eski, u=None, renkler=None):
    """Premium ürün hikâyesi: fotoğraf tam ekran, üstte sade bilgi bloğu, ayakkabının olduğu alt kısım temiz."""
    import vitrin as V
    from PIL import ImageFilter
    bg = V.kaplama(foto).resize((W, H), Image.LANCZOS, box=(V.kaplama(foto).width * 0.07, V.kaplama(foto).height * 0.07,
                                                            V.kaplama(foto).width * 0.93, V.kaplama(foto).height * 0.93))
    bg.paste((12, 11, 10), (0, 0), V.gradyan(True, 1000, 235))
    bg.paste((0, 0, 0), (0, H - 420), V.gradyan(False, 420, 120))
    c = ImageDraw.Draw(bg)
    y = 235
    logo = V.yazi("NOVER", 40, (226, 200, 160), harf=16, golge=False)
    bg.paste(logo, (W // 2 - logo.width // 2, y - logo.height // 2), logo)
    y += 62
    if ust:
        t = V.yazi(ust.upper(), 30, (230, 224, 214), kalin=False, harf=6, golge=False)
        bg.paste(t, (W // 2 - t.width // 2, y - t.height // 2), t)
        y += 70
    a = V.yazi(ad, 76, (255, 255, 255), gen=W - 160, golge=False)
    bg.paste(a, (W // 2 - a.width // 2, y - 30), a)
    y += a.height - 30
    oz = V.ozellikler(u) if u else []
    if oz:
        t = V.yazi("  ·  ".join(oz), 38, (236, 230, 220), kalin=False, gen=W - 140, golge=False)
        bg.paste(t, (W // 2 - t.width // 2, y - 24), t)
        y += t.height - 10
    if renkler and len(renkler) > 1:
        n = min(len(renkler), 7)
        x0 = W // 2 - (n * 56) // 2
        for i, rgb in enumerate(renkler[:n]):
            c.ellipse((x0 + i * 56 + 6, y + 6, x0 + i * 56 + 50, y + 50), fill=rgb, outline=(255, 255, 255), width=3)
        c.text((W // 2, y + 82), f"{renk_sayisi} renk", font=R.font("Poppins-Medium.ttf", 34), fill=(230, 224, 214), anchor="mm")
        y += 120
    elif renk_sayisi > 1:
        c.text((W // 2, y + 20), f"{renk_sayisi} renk seçeneği", font=R.font("Poppins-Medium.ttf", 38), fill=(230, 224, 214), anchor="mm")
        y += 70
    y += 20
    fp = R.font("Poppins-Bold.ttf", 104)
    if eski and eski > fiyat:
        fe = R.font("Poppins-Medium.ttf", 50)
        ew, pw = c.textlength(R.tl(eski), font=fe), c.textlength(R.tl(fiyat), font=fp)
        x = W // 2 - (ew + 34 + pw) / 2
        c.text((x, y + 56), R.tl(eski), font=fe, fill=(200, 190, 178), anchor="lm")
        c.line((x - 4, y + 60, x + ew + 4, y + 52), fill=(235, 90, 75), width=6)
        c.text((x + ew + 34, y + 56), R.tl(fiyat), font=fp, fill=(255, 255, 255), anchor="lm")
    else:
        c.text((W // 2, y + 56), R.tl(fiyat), font=fp, fill=(255, 255, 255), anchor="mm")
    y += 140
    c.line((W // 2 - 170, y, W // 2 + 170, y), fill=(214, 180, 138), width=3)
    y += 44
    c.text((W // 2, y), "Kapıda ödeme  ·  Ücretsiz kargo  ·  Kolay değişim", font=R.font("Poppins-Medium.ttf", 36),
           fill=(240, 234, 224), anchor="mm")
    return bg


def renk_listesi(us):
    import vitrin as V
    out = []
    for x in us:
        c = V.renk_rgb(x)
        if c not in out:
            out.append(c)
    return out


def kapak(buyuk, kucuk_yazi):
    """Öne çıkan kapağı: Instagram ortadaki daireyi gösterir, yazılar ortada."""
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    r = 430
    c.ellipse((W // 2 - r, H // 2 - r, W // 2 + r, H // 2 + r), fill=VURGU)
    boy = 190
    while boy > 60 and c.textlength(buyuk, font=R.font("Poppins-Bold.ttf", boy)) > 2 * r - 150:
        boy -= 6
    c.text((W // 2, H // 2 - 10), buyuk, font=R.font("Poppins-Bold.ttf", boy), fill=KOYU, anchor="mm")
    if kucuk_yazi:
        c.text((W // 2, H // 2 + boy // 2 + 60), kucuk_yazi, font=R.font("Poppins-Medium.ttf", 70), fill=KOYU, anchor="mm")
    return im


def bilgi_kartlari(wa):
    kartlar = [
        ("Nasıl sipariş verilir?", ["1. Sitede modeli ve", "numaranı seç", "2. WhatsApp'tan tek mesajla", "siparişini ver", "3. Kargon kapına gelsin"]),
        ("Kapıda ödeme", ["Ürünü kargocudan", "teslim alırken ödersin.", "Önceden para göndermezsin,", "risk yok."]),
        ("Ücretsiz kargo", ["Tüm siparişlerde", "kargo ücretsiz.", "Siparişin hızla", "kargoya verilir."]),
        ("Numara olmazsa?", ["Numara uymazsa değişim,", "14 gün içinde iade hakkı.", "WhatsApp'tan yazman yeterli."]),
        ("Sipariş için", ["WhatsApp", wa, "", "noverayakkabi.com"]),
    ]
    out = []
    for i, (baslik, satirlar) in enumerate(kartlar, 1):
        im = Image.new("RGB", (W, H), KOYU)
        c = ImageDraw.Draw(im)
        c.text((60, 150), "NOVER", font=R.font("Poppins-Bold.ttf", 44), fill=VURGU, anchor="lm")
        c.text((W - 60, 150), f"{i}/{len(kartlar)}", font=R.font("Poppins-Medium.ttf", 40), fill=KREM, anchor="rm")
        fb = R.font("Poppins-Bold.ttf", 92)
        y = 560
        for s in R.satir_bol(c, baslik, fb, W - 140):
            yaz_ortali(c, y, s, fb, VURGU, golge=False)
            y += 110
        y += 70
        for s in satirlar:
            boy = 80 if s == wa else 60
            if s:
                yaz_ortali(c, y, s, R.font("Poppins-Bold.ttf" if s == wa else "Poppins-Medium.ttf", boy), KREM, golge=False)
            y += boy + 34
        out.append(im)
    return out


TR_HARF = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")


def slug(s):
    s = (s or "").translate(TR_HARF).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:80].strip("-") or "urun"


def aile(u):
    """Aynı modelin renkleri tek aile sayılsın: ad - kod - renk."""
    ad = re.sub(r"^\s*[A-Z0-9]{3,}[A-Z0-9\-]*\s*-\s*", "", u.get("ad", ""))
    if " - " in ad:
        ad = ad.rsplit(" - ", 1)[0]
    ad = R.kucuk(ad)
    for w in re.split(r"[\s/]+", R.kucuk(R.renk_adi(u))):
        if len(w) > 2:
            ad = re.sub(r"(^|\s)" + re.escape(w) + r"(?=\s|$)", " ", ad)
    return re.sub(r"\s+", " ", ad).strip() or str(u.get("model") or u.get("id"))


def foto_bul(u):
    return next((p for p in map(R.yerel_resim, u.get("resim") or []) if p), None)


def kirp(foto, w, h, dikey=0.6):
    """Hücreyi doldur; ayakkabılar genelde fotoğrafın altında olduğundan dikeyde aşağıya yakın kırp."""
    im = Image.open(foto).convert("RGB")
    olc = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * olc) + 1, int(im.height * olc) + 1), Image.LANCZOS)
    x0 = (im.width - w) // 2
    y0 = int((im.height - h) * dikey)
    return im.crop((x0, y0, x0 + w, y0 + h))


def yuvarlak_yapistir(im, hucre, x, y, r=22):
    m = Image.new("L", hucre.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, hucre.width, hucre.height), r, fill=255)
    im.paste(hucre, (x, y), m)


def ust_baslik(c, baslik, alt, fiyat_yazi=None, y=150):
    c.text((60, 100), "NOVER", font=R.font("Poppins-Bold.ttf", 44), fill=VURGU, anchor="lm")
    fb = R.font("Poppins-Bold.ttf", 78)
    for s in R.satir_bol(c, baslik, fb, W - 140)[:2]:
        yaz_ortali(c, y, s, fb, KREM, golge=False)
        y += 92
    if alt:
        yaz_ortali(c, y + 4, alt, R.font("Poppins-Medium.ttf", 46), KREM, golge=False)
        y += 66
    if fiyat_yazi:
        yaz_ortali(c, y + 8, fiyat_yazi, R.font("Poppins-Bold.ttf", 62), VURGU, golge=False)
        y += 86
    return y


def etiket(c, x, y, metin, boy=36, zemin=KOYU, renk=KREM):
    f = R.font("Poppins-Bold.ttf", boy)
    tw = c.textlength(metin, font=f)
    c.rounded_rectangle((x - tw / 2 - 18, y - boy * 0.75, x + tw / 2 + 18, y + boy * 0.75), boy, fill=zemin)
    c.text((x, y), metin, font=f, fill=renk, anchor="mm")


def yaz_x(c, x, y, metin, f, renk, cizik=False):
    c.text((x, y), metin, font=f, fill=renk, anchor="mt")
    if cizik:
        tw = c.textlength(metin, font=f)
        c.line((x - tw / 2 - 3, y + 22, x + tw / 2 + 3, y + 18), fill=(220, 80, 70), width=5)


def renk_izgara(us, ad):
    """Bir modelin renkleri 2 sütunlu ızgarada (en fazla 6)."""
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    y = ust_baslik(c, "Hangi renk senin?", ad, R.tl(min(u.get("fiyat", 0) for u in us)))
    us = us[:6]
    sat, bosluk, ust, alt = (len(us) + 1) // 2, 16, y + 30, H - 140
    hw = (W - 80 - bosluk) // 2
    hh = min(560, (alt - ust - bosluk * (sat - 1)) // sat)
    ust += ((alt - ust) - (hh * sat + bosluk * (sat - 1))) // 2
    for i, u in enumerate(us):
        x = 40 + (i % 2) * (hw + bosluk)
        yy = ust + (i // 2) * (hh + bosluk)
        yuvarlak_yapistir(im, kirp(foto_bul(u), hw, hh), x, yy)
        r = R.renk_adi(u)
        if r:
            etiket(c, x + hw // 2, yy + hh - 40, r[:18], 34, KREM, KOYU)
    etiket(c, W // 2, H - 80, "Kapıda ödeme · Ücretsiz kargo", 40, VURGU, KOYU)
    return im


def anket(u1, u2):
    """Bu mu, bu mu? Ortada anket çıkartması için boşluk."""
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    c.text((60, 100), "NOVER", font=R.font("Poppins-Bold.ttf", 44), fill=VURGU, anchor="lm")
    yaz_ortali(c, 150, "Hangisi?", R.font("Poppins-Bold.ttf", 86), KREM, golge=False)
    ust, orta = 290, 230
    hh = (H - ust - 60 - orta) // 2
    for i, u in enumerate((u1, u2)):
        y = ust if i == 0 else ust + hh + orta
        yuvarlak_yapistir(im, kirp(foto_bul(u), W - 80, hh), 40, y, 26)
        etiket(c, 120, y + 70, "AB"[i], 52, VURGU, KOYU)
        etiket(c, W // 2, y + hh - 50, f"{ad_goster(u)} · {R.tl(u.get('fiyat', 0))}", 34, KOYU, KREM)
    yaz_ortali(c, ust + hh + orta // 2 - 22, "A mı, B mi? Mesajla yaz", R.font("Poppins-Medium.ttf", 40), (150, 142, 134), golge=False)
    return im


def vitrin(baslik, us):
    """Kategori vitrini: 2x2 kolaj."""
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    y = ust_baslik(c, baslik, "Yeni modeller sitede", R.tl(min(u.get("fiyat", 0) for u in us)) + "'den başlayan")
    bosluk, ust, alt = 16, y + 30, H - 140
    hw, hh = (W - 80 - bosluk) // 2, (alt - y - 30 - bosluk) // 2
    for i, u in enumerate(us[:4]):
        x = 40 + (i % 2) * (hw + bosluk)
        yy = ust + (i // 2) * (hh + bosluk)
        yuvarlak_yapistir(im, kirp(foto_bul(u), hw, hh), x, yy)
        etiket(c, x + hw // 2, yy + hh - 40, R.tl(u.get("fiyat", 0)), 34, KREM, KOYU)
    etiket(c, W // 2, H - 80, "Kapıda ödeme · Ücretsiz kargo", 40, VURGU, KOYU)
    return im


def kampanya_karti(baslik, alt, us, eski_goster):
    im = Image.new("RGB", (W, H), KOYU)
    c = ImageDraw.Draw(im)
    c.text((60, 100), "NOVER", font=R.font("Poppins-Bold.ttf", 44), fill=VURGU, anchor="lm")
    y, fb, fa = 190, R.font("Poppins-Bold.ttf", 104), R.font("Poppins-Medium.ttf", 50)
    for s in R.satir_bol(c, baslik, fb, W - 120)[:3]:
        yaz_ortali(c, y, s, fb, VURGU, golge=False)
        y += 120
    for s in R.satir_bol(c, alt, fa, W - 160)[:3]:
        yaz_ortali(c, y + 10, s, fa, KREM, golge=False)
        y += 66
    ust, hw, hh = y + 60, (W - 80 - 32) // 3, 520
    for i, u in enumerate(us[:3]):
        x = 40 + i * (hw + 16)
        yuvarlak_yapistir(im, kirp(foto_bul(u), hw, hh), x, ust, 20)
        f = u.get("fiyat", 0)
        if eski_goster and u.get("psf", 0) > f:
            yaz_x(c, x + hw // 2, ust + hh + 30, R.tl(u["psf"]), R.font("Poppins-Medium.ttf", 34), (160, 150, 140), cizik=True)
            yaz_x(c, x + hw // 2, ust + hh + 78, R.tl(f), R.font("Poppins-Bold.ttf", 44), VURGU)
        else:
            yaz_x(c, x + hw // 2, ust + hh + 40, R.tl(f), R.font("Poppins-Bold.ttf", 44), KREM)
    etiket(c, W // 2, H - 330, "Kapıda ödeme · Ücretsiz kargo", 40, VURGU, KOYU)
    return im


def kaydet_jpg(im, hedef, dosya):
    im.convert("RGB").save(os.path.join(hedef, dosya), quality=84, optimize=True)


def main():
    from datetime import date, datetime, timedelta, timezone
    ayar_yolu = os.path.join(R.KOK, "hikaye.json")
    veri_yolu = os.path.join(R.SITE, "urunler.json")
    if not (os.path.exists(ayar_yolu) and os.path.exists(veri_yolu)):
        print("hikaye: hikaye.json veya site/urunler.json yok, atlanıyor")
        return
    ayar = json.load(open(ayar_yolu, encoding="utf-8"))
    veri = json.load(open(veri_yolu, encoding="utf-8"))
    urunler = [u for u in veri.get("urunler", []) if u.get("resim")]
    wa = R.wa_goster((veri.get("meta") or {}).get("wa") or "0505 037 47 19")
    hedef = os.path.join(R.SITE, "hikaye")
    os.makedirs(hedef, exist_ok=True)
    gruplar = []  # (ad, kapak dosyası|None, [kartlar], ipucu)

    def kart(dosya, kimlik, ad, link):
        return {"dosya": dosya, "id": kimlik, "ad": ad, "link": link}

    def uret(fn, dosya, *args):
        try:
            kaydet_jpg(fn(*args), hedef, dosya)
            return True
        except Exception as e:
            print("hikaye:", dosya, "üretilemedi:", e)
            return False

    aileler_kat = []  # (öne çıkan adı, {aile: [renkler]}, kategori linki)
    for gi, oc in enumerate(ayar.get("one_cikanlar", []), 1):
        katlar = [R.kucuk(k) for k in oc.get("kat", [])]
        uygun = [u for u in urunler if any(k in R.kucuk(u.get("kat", "")) for k in katlar)]
        temiz = {}
        for u in uygun:
            liste = temiz.setdefault(aile(u), [])
            r = R.kucuk(R.renk_adi(u))
            if any(R.kucuk(R.renk_adi(x)) == r for x in liste) or not foto_bul(u):
                continue
            liste.append(u)
        temiz = {a: us for a, us in temiz.items() if us}
        if not temiz:
            print(f"hikaye: '{oc['ad']}' için ürün yok, atlanıyor")
            continue
        aileler_kat.append((oc["ad"], temiz, f"{SITE_URL}/{slug(uygun[0].get('kat', ''))}.html"))
        kartlar = []
        for us in list(temiz.values())[: oc.get("adet", 12)]:
            u = us[0]
            dosya = f"{gi:02d}-{len(kartlar) + 1:02d}.jpg"
            if uret(hikaye_gorseli, dosya, foto_bul(u), oc["ad"], ad_goster(u), len(us), u.get("fiyat", 0), u.get("psf", 0), u, renk_listesi(us)):
                kartlar.append(kart(dosya, str(u.get("id")), f"{kisa_ad(u)} · {R.tl(u.get('fiyat', 0))}", f"{SITE_URL}/#u-{u.get('id')}"))
        kp = f"kapak-{gi:02d}.jpg"
        kaydet_jpg(kapak(oc.get("kapak", oc["ad"]).upper(), oc.get("alt", "")), hedef, kp)
        gruplar.append((oc["ad"], kp, kartlar, ""))
        print(f"hikaye: {oc['ad']}: {len(kartlar)} görsel")

    gunluk = []
    # Kampanya
    kmp = json.load(open(os.path.join(R.KOK, "ayarlar.json"), encoding="utf-8")).get("kampanya") or {}
    bugun = datetime.now(timezone(timedelta(hours=3))).date()
    try:
        bas = date.fromisoformat(kmp.get("baslangic", ""))
        bit = date.fromisoformat(kmp["bitis"]) if kmp.get("bitis") else None
    except (ValueError, KeyError):
        bas = bit = None
    ornek = [list(temiz.values())[k][0] for _, temiz, _ in aileler_kat for k in range(min(2, len(temiz)))]
    AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    if bas and len(ornek) >= 3 and (not bit or bugun <= bit):
        tarih = f"{bas.day} {AY[bas.month - 1]}"
        if bugun < bas:
            gun = (bas - bugun).days
            setler = [(f"{tarih}'ta indirim başlıyor", f"{gun} gün kaldı. Favorini şimdiden seç, ilk gün kaçırma.", ornek[:3], False),
                      ("Büyük indirim yaklaşıyor", f"{tarih}'tan itibaren seçili modellerde indirim. Hatırlatma için takipte kal.", ornek[3:6] or ornek[:3], False)]
            ipucu = ("İndirim öncesi merak uyandır. Hikâyeye çıkartma → <b>Geri sayım</b> ekle, bitişi "
                     f"{tarih} 00:00 yap. Takipçiler hatırlatmayı açarsa indirim başlayınca Instagram onlara bildirim gönderir.")
            anahtar = bas.isoformat() + "-once"
        else:
            bitis = f" {bit.day} {AY[bit.month - 1]}'a kadar." if bit else ""
            indirimli = [u for u in urunler if u.get("psf", 0) > u.get("fiyat", 0) and foto_bul(u)]
            secim = (indirimli or ornek)[:6]
            setler = [("İndirim başladı!", "Seçili modellerde fiyatlar düştü." + bitis, secim[:3], True),
                      ("Kaçırma", "İndirimli fiyatlar sınırlı süre." + bitis, secim[3:6] or secim[:3], True)]
            ipucu = "İndirim sürerken her gün bir kampanya hikâyesi at. Bağlantı çıkartmasına site linkini koy."
            anahtar = bugun.isoformat()
        kartlar = []
        for b_, a_, us_, eski in setler:
            dosya = f"kampanya-{len(kartlar) + 1}.jpg"
            if uret(kampanya_karti, dosya, b_, a_, us_, eski):
                kartlar.append(kart(dosya, f"kampanya-{anahtar}-{len(kartlar) + 1}", b_, SITE_URL))
        if kartlar:
            gunluk.append(("Kampanya", None, kartlar, ipucu))
    # Vitrin: her öne çıkandan 4 model
    kartlar = []
    for oa, temiz, kat_link in aileler_kat:
        ilk = [us[0] for us in temiz.values()][:4]
        if len(ilk) == 4:
            dosya = f"vitrin-{len(kartlar) + 1:02d}.jpg"
            if uret(vitrin, dosya, oa, ilk):
                kartlar.append(kart(dosya, "vitrin-" + slug(oa) + "-" + "-".join(str(u.get("id")) for u in ilk), oa + " vitrini", kat_link))
    if kartlar:
        gunluk.append(("Vitrin", None, kartlar,
                       "4 model tek görselde. <b>Linki kopyala</b> kategori sayfasının linkini verir; bağlantı çıkartmasına yapıştır, müşteri o kategorinin bütün modellerini görsün."))
    # Anket: aynı öne çıkandan iki farklı model
    kartlar = []
    for oa, temiz, _ in aileler_kat:
        ilk = [us[0] for us in temiz.values()]
        for k in range(0, min(len(ilk) - 1, 4), 2):
            u1, u2 = ilk[k], ilk[k + 1]
            dosya = f"anket-{len(kartlar) + 1:02d}.jpg"
            if uret(anket, dosya, u1, u2):
                kartlar.append(kart(dosya, f"anket-{u1.get('id')}-{u2.get('id')}", f"{kisa_ad(u1)} / {kisa_ad(u2)}", SITE_URL))
    if kartlar:
        gunluk.append(("Anket", None, kartlar[:16],
                       "Hikâyede çıkartma → <b>Anket</b> seç, ortadaki boşluğa koy, seçenekleri <b>A</b> ve <b>B</b> yap. "
                       "Oy verenler etkileşim demek, Instagram hesabını daha çok kişiye gösterir. Oy verenlere DM'den fiyat yazabilirsin."))
    # Renk seçenekleri: en çok rengi olan modeller
    tum = sorted(((len(us), us) for _, temiz, _ in aileler_kat for us in temiz.values() if len(us) >= 3), key=lambda t: -t[0])
    kartlar = []
    for n, us in tum[:12]:
        dosya = f"renk-{len(kartlar) + 1:02d}.jpg"
        if uret(renk_izgara, dosya, us, kisa_ad(us[0])):
            kartlar.append(kart(dosya, "renk-" + str(us[0].get("id")), f"{kisa_ad(us[0])} ({n} renk)", f"{SITE_URL}/#u-{us[0].get('id')}"))
    if kartlar:
        gunluk.append(("Renkler", None, kartlar,
                       "Bir modelin bütün renkleri tek görselde. Hikâyeye <b>Soru</b> çıkartması ekleyebilirsin: \"Hangi rengi alırdın?\" "
                       "Bağlantı çıkartmasına <b>Linki kopyala</b> ile aldığın ürün linkini koy."))
    gruplar = gunluk + gruplar
    # bilgi seti
    b = ayar.get("bilgi") or {}
    if b:
        kartlar = []
        for i, im in enumerate(bilgi_kartlari(wa), 1):
            dosya = f"bilgi-{i}.jpg"
            kaydet_jpg(im, hedef, dosya)
            kartlar.append(kart(dosya, "bilgi-" + str(i), "Bilgi kartı " + str(i), SITE_URL))
        kaydet_jpg(kapak(b.get("kapak", "NASIL?"), b.get("alt", "")), hedef, "kapak-bilgi.jpg")
        gruplar.append((b.get("ad", "Nasıl?"), "kapak-bilgi.jpg", kartlar, ""))
    sayfa_yaz(hedef, gruplar)
    open(os.path.join(hedef, "rapor.txt"), "w", encoding="utf-8").write(
        "\n".join(f"{ad}: {len(k)} görsel | " + "; ".join(x["ad"] for x in k[:4]) for ad, _, k, _ in gruplar) + "\n")


def sayfa_yaz(hedef, gruplar):
    e = html.escape
    sekmeler = "".join(f'<button type="button" data-g="{i}" aria-pressed="{str(i == 0).lower()}">{e(ad)}<small></small></button>'
                       for i, (ad, _, _, _) in enumerate(gruplar))
    bolumler = ""
    for i, (ad, kp, kartlar, ipucu) in enumerate(gruplar):
        k = "".join(
            f'<div class="k" data-id="{e(x["id"])}"><img src="{e(x["dosya"])}" loading="lazy" alt="{e(x["ad"])}">'
            f'<span class="tar"></span>'
            f'<div class="b"><a class="ind" href="{e(x["dosya"])}" download>İndir</a>'
            f'<button type="button" class="kop" data-l="{e(x["link"])}">Linki kopyala</button>'
            f'<button type="button" class="pay">Paylaştım</button></div></div>'
            for x in kartlar)
        ust = (f'<div class="kap"><img src="{e(kp)}" alt="{e(ad)} kapağı"><div><b>"{e(ad)}" öne çıkanı</b>'
               f'<p>Önce kapağı indir. Öne çıkanı oluştururken "Kapağı düzenle"den bu görseli seç.</p>'
               f'<a class="ind" href="{e(kp)}" download>Kapağı indir</a></div></div>') if kp else f'<div class="kap ip"><p>{ipucu}</p></div>'
        bolumler += (f'<section data-g="{i}"{"" if i == 0 else " hidden"}>' + ust +
                     f'<div class="g">{k}</div><p class="bos" hidden>Bu öne çıkanda paylaşmadığın görsel kalmadı.</p></section>')
    sayfa = f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>NOVER hikâye görselleri</title>
<style>body{{font-family:system-ui,sans-serif;background:#141210;color:#f3ede5;margin:0 auto;padding:16px;max-width:1100px}}h1{{font-size:22px;margin:4px 0}}
p,li{{color:#bdb2a5;font-size:15px}}ol{{padding-left:20px;margin:6px 0 12px}}
.t{{display:flex;gap:8px;overflow-x:auto;padding-bottom:6px;margin:10px 0;scrollbar-width:none}}.t::-webkit-scrollbar{{display:none}}
.t button,.f button{{flex:none;font:600 15px system-ui;min-height:42px;padding:0 16px;border-radius:21px;border:1.5px solid #f3ede5;background:none;color:#f3ede5}}
.t button[aria-pressed=true],.f button[aria-pressed=true]{{background:#f3ede5;color:#141210}}.t small{{margin-left:6px;opacity:.7}}
.f{{display:flex;gap:8px;margin:0 0 14px;flex-wrap:wrap}}
.kap{{display:flex;gap:14px;align-items:center;background:#211e1b;border-radius:14px;padding:12px;margin-bottom:14px}}.kap img{{width:84px;height:84px;object-fit:cover;border-radius:50%}}
.kap p{{margin:4px 0 8px;font-size:14px}}.kap.ip p{{margin:0;font-size:15px;color:#f3ede5;line-height:1.5}}.kap .ind{{display:inline-block;padding:10px 16px}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px}}.k{{background:#211e1b;border-radius:12px;padding:8px;display:flex;flex-direction:column;gap:6px}}
.k[hidden]{{display:none}}.k.ok{{opacity:.5}}.k img{{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px}}.tar{{font-size:13px;color:#7fd39a;font-weight:700;min-height:1em}}
.b{{display:grid;gap:6px}}.b a,.b button,.kap .ind{{font:700 14px system-ui;min-height:42px;border-radius:9px;border:0;display:grid;place-items:center;text-decoration:none;cursor:pointer}}
.ind{{background:#d6b48a;color:#141210}}.kop{{background:#3a342e;color:#f3ede5}}.pay{{background:#1a9e4b;color:#fff}}.k.ok .pay{{background:#3a342e}}</style></head><body>
<div style="display:flex;gap:8px;margin:8px 0 14px;flex-wrap:wrap"><a href="../gunluk/" style="color:#f3ede5;background:none;border:1.5px solid #3a342e;border-radius:20px;padding:8px 14px;text-decoration:none;font-weight:600;font-size:14px">Bugün paylaş</a><a href="../reels/" style="color:#f3ede5;background:none;border:1.5px solid #3a342e;border-radius:20px;padding:8px 14px;text-decoration:none;font-weight:600;font-size:14px">Reels arşivi</a><a href="../hikaye/" style="color:#141210;background:#f3ede5;border:1.5px solid #3a342e;border-radius:20px;padding:8px 14px;text-decoration:none;font-weight:600;font-size:14px">Hikâye arşivi</a></div><h1>Hikâye görselleri</h1>
<ol><li><b>İndir</b>'e bas, görseli telefonuna kaydet.</li><li>Instagram'da hikâye oluştur, görseli seç.</li>
<li><b>Linki kopyala</b>'ya bas. Hikâyede çıkartma → <b>Bağlantı</b> seç, linki yapıştır. Ürün sayfası açılır.</li>
<li>Paylaştıktan sonra hikâyedeki <b>Öne çıkar</b>'a bas, ilgili öne çıkana ekle. Sonra burada <b>Paylaştım</b>'a bas.</li></ol>
<div class="t" role="group" aria-label="Öne çıkanlar">{sekmeler}</div>
<div class="f" role="group" aria-label="Filtre"><button type="button" data-f="0" aria-pressed="true">Paylaşmadıklarım</button><button type="button" data-f="1" aria-pressed="false">Paylaştıklarım</button><button type="button" data-f="" aria-pressed="false">Hepsi</button></div>
{bolumler or '<p>Henüz görsel yok.</p>'}
<script>
const PK='nover_hikaye_v1';let P={{}};try{{P=JSON.parse(localStorage.getItem(PK)||'{{}}')||{{}}}}catch(e){{}}
const kaydet=()=>{{try{{localStorage.setItem(PK,JSON.stringify(P))}}catch(e){{}}}};let F='0',G='0';
const ciz=()=>{{document.querySelectorAll('section').forEach(s=>{{let gor=0,kalan=0;s.hidden=s.dataset.g!==G;
s.querySelectorAll('.k').forEach(k=>{{const d=P[k.dataset.id];k.classList.toggle('ok',!!d);if(!d)kalan++;
k.querySelector('.tar').textContent=d?'✓ '+new Date(d).toLocaleDateString('tr-TR'):'';k.querySelector('.pay').textContent=d?'Geri al':'Paylaştım';
const g=F===''||(F==='1')===!!d;k.hidden=!g;if(g)gor++}});s.querySelector('.bos').hidden=gor>0;
const b=document.querySelector('.t button[data-g="'+s.dataset.g+'"]');b.querySelector('small').textContent=kalan;b.setAttribute('aria-pressed',s.dataset.g===G)}});
document.querySelectorAll('.f button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.f===F))}};
const kopya=(t,yazi,btn,eski)=>{{const ok=()=>{{btn.textContent='Kopyalandı ✓';setTimeout(()=>btn.textContent=eski,1500)}};
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(yazi).then(ok,()=>prompt('Linki kopyala:',yazi));else prompt('Linki kopyala:',yazi)}};
document.addEventListener('click',e=>{{const t=e.target.closest('button');if(!t)return;
if(t.dataset.g!==undefined){{G=t.dataset.g;ciz();return}}if(t.dataset.f!==undefined){{F=t.dataset.f;ciz();return}}
const k=t.closest('.k');if(!k)return;
if(t.classList.contains('pay')){{const d=k.dataset.id;if(P[d])delete P[d];else P[d]=Date.now();kaydet();ciz();return}}
if(t.classList.contains('kop'))kopya(t,t.dataset.l,t,'Linki kopyala')}});
ciz();
</script></body></html>"""
    open(os.path.join(hedef, "index.html"), "w", encoding="utf-8").write(sayfa)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # görseller yüzünden site yayını asla durmasın
        print("hikaye: hata, atlanıyor:", e)
        sys.exit(0)
