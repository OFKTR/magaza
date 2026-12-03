"""NOVER - Günlük otomatik paylaşım paketi.

Her gün (İstanbul saatiyle) daha önce hiç kullanılmamış bir model seçer ve onun için:
  - 1 Reels videosu (reels.py tarzında) + hazır Instagram açıklaması (muzik/ klasöründe parça varsa fon müziğiyle)
  - 3 hikâye görseli (ürün, anket/renk/vitrin sırayla, kampanya ya da bilgi kartı)
  - 1 kaydırmalı gönderi (aynı kategoriden 3-4 başka model, numaralı) + açıklaması
üretir. site/gunluk/paket.json instagram.py'nin otomatik paylaşım için okuduğu listedir. Seçimler site/gunluk/gecmis.json'a yazılır; iş akışı her çalışmada bu dosyayı canlı siteden
indirip (onceki_gunluk.json) aynı modelin bir daha seçilmesini engeller. Aynı gün içindeki her
güncellemede o günün seçimi değişmez. Son 7 gün sayfada durur.

Sayfa: noverayakkabi.com/gunluk/
Çalıştırma: reels.py ve hikaye.py'den sonra -> python3 gunluk.py
"""
import html
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone

import gonderi as G
import hikaye as Hk
import muzik
import reels as R

SITE_URL = "https://noverayakkabi.com"
GUN_SAYISI = 7
TR = timezone(timedelta(hours=3))

KANCALAR_KIS = ["Bu kış hangi renk?", "Kışın en rahat hali", "Soğuklara hazır mısın?", "{n} renk, tek favori seç"]
KANCALAR = ["Yeni sezon geldi", "Senin rengin hangisi?", "Kapına kadar ücretsiz", "Bu fiyata kaçmaz", "Her kombine uyar",
            "Gün boyu rahat", "{n} renk, tek favori seç", "Favorini yorumlara yaz"]


def norm(t):
    return R.kucuk(t or "")


KIS = re.compile(r"(?<!\w)(bot(u|lar)?|çizme\w*|kişlik|kislik|kürk\w*|postal|polar|kar botu)(?!\w)")
YAZ = re.compile(r"(?<!\w)(sandalet\w*|terlik\w*|tişört|tisort|t-shirt|tshirt|şort|espadril\w*|topuklu|stiletto)(?!\w)")


def mevsim_puani(u, ay):
    t = norm(u.get("kat", "")) + " " + norm(u.get("ad", ""))
    kis, yaz = bool(KIS.search(t)), bool(YAZ.search(t))
    if ay in (10, 11, 12, 1, 2, 3):
        return 0 if kis else (2 if yaz else 1)
    return 0 if yaz else (2 if kis else 1)


def etiketler(u):
    k = norm(u.get("kat", ""))
    kadin = (u.get("cins") == "Kadın") or "kadin" in k
    t = ["#nover"]
    if "bot" in k:
        t += ["#kadınbot" if kadin else "#erkekbot", "#kışlıkbot"]
    elif "babet" in k:
        t += ["#babet", "#kadınayakkabı"]
    elif "topuklu" in k:
        t += ["#topukluayakkabı", "#kadınayakkabı"]
    elif "spor" in k:
        t += ["#sporayakkabı", "#kadınayakkabı" if kadin else "#erkekayakkabı"]
    elif "terlik" in k or "sandalet" in k:
        t += ["#terlik", "#kadınterlik"]
    elif "t-shirt" in k or "tişört" in k or "tisort" in k:
        t += ["#oversize", "#tshirt"]
    else:
        t += ["#kadınayakkabı" if kadin else "#erkekayakkabı"]
    return " ".join(t + ["#kapıdaödeme", "#ücretsizkargo", "#ayakkabı"])


def aciklama(us, wa):
    u = us[0]
    n = len(us)
    fiyatlar = sorted({x.get("fiyat", 0) for x in us})
    fy = R.tl(fiyatlar[0]) + ("'den başlayan fiyatlarla" if len(fiyatlar) > 1 else "")
    renk = f" {n} renk seçeneği." if n > 1 else ""
    eski = max((x.get("psf", 0) for x in us), default=0)
    indirim = f" İndirimde: {R.tl(eski)} yerine {fy}." if eski and eski > fiyatlar[0] else f" {fy}."
    return (f"{Hk.kisa_ad(u)}{renk}{indirim}\n"
            "Kapıda ödeme · Ücretsiz kargo · Numara olmazsa değişim\n"
            f"Sipariş için WhatsApp: {wa} · Link profilde\n\n{etiketler(u)}")


def grup_adi(u):
    k = (u.get("kat") or "Yeni modeller").strip()
    c = u.get("cins") or ""
    return k if (not c or R.kucuk(c) in R.kucuk(k)) else f"{c} {k}"


def gonderi_sec(aileler, kullanilan_g, haric, sira, ay):
    """Aynı kategoriden, gönderide daha önce kullanılmamış 3-4 model. Mevsimine uyan kategoriler önce."""
    gruplar = {}
    for a, us in aileler.items():
        if a == haric or a in kullanilan_g:
            continue
        gruplar.setdefault(grup_adi(us[0]), []).append(a)
    reel_grup = grup_adi(aileler[haric][0]) if haric in aileler else None
    # Reels'teki modelle aynı kategori gelmesin (başka seçenek varsa): akış daha çeşitli görünür
    uygun = [(mevsim_puani(aileler[v[0]][0], ay) + (0.5 if g == reel_grup else 0), g) for g, v in gruplar.items() if len(v) >= 3]
    if not uygun:
        return None, []
    en_iyi = min(p for p, _ in uygun)
    adaylar = sorted(g for p, g in uygun if p == en_iyi)
    g = adaylar[sira % len(adaylar)]
    secim = sorted(gruplar[g], key=lambda a: (min((x.get("yeni") or 999) for x in aileler[a]),
                                             -sum(x.get("stok", 0) for x in aileler[a])))[:4]
    return g, secim


def gonderi_aciklama(baslik, modeller, wa):
    satirlar = [f"{i}) {Hk.ad_goster(u)} · {R.tl(u.get('fiyat', 0))}" for i, u in enumerate(modeller, 1)]
    return (f"{baslik}: {len(modeller)} model, hepsi kapıda ödemeli 👇\n" + "\n".join(satirlar) +
            "\n\nHangisi senin tarzın? Numarasını yorumlara yaz, linkini DM'den gönderelim.\n"
            "Kapıda ödeme · Ücretsiz kargo · Numara olmazsa değişim\n"
            f"Sipariş için WhatsApp: {wa} · Link profilde\n\n{etiketler(modeller[0])}")


def gecmis_oku():
    for yol in ("onceki_gunluk.json", os.path.join(R.SITE, "gunluk", "gecmis.json")):
        p = os.path.join(R.KOK, yol)
        if os.path.exists(p):
            try:
                g = json.load(open(p, encoding="utf-8"))
                if isinstance(g, dict) and "gunler" in g:
                    return g
            except Exception:
                pass
    return {"gunler": {}, "kullanilan": []}


def aileler_hazirla(urunler):
    """aile anahtarı -> fotoğrafı olan, renkleri tekrarsız ürün listesi"""
    out = {}
    for u in urunler:
        if not u.get("resim") or u.get("stok", 1) <= 0:
            continue
        liste = out.setdefault(Hk.aile(u), [])
        r = norm(R.renk_adi(u))
        if any(norm(R.renk_adi(x)) == r for x in liste):
            continue
        if not Hk.foto_bul(u):
            continue
        liste.append(u)
    return {a: us for a, us in out.items() if us}


def elle_yapilanlar(urunler):
    """reels.json'daki (elle hazırlanmış) videoların modelleri: günlükte tekrar gelmesin."""
    try:
        ayar = json.load(open(os.path.join(R.KOK, "reels.json"), encoding="utf-8"))
    except Exception:
        return set()
    out = set()
    for v in ayar.get("videolar", []):
        if not v.get("ara"):  # yeni formatlı videolar ürünleri kendisi seçer
            continue
        ara = [R.kucuk(a) for a in v.get("ara", [])]
        kat = R.kucuk(v.get("kat", ""))
        for u in urunler:
            if all(a in R.kucuk(u.get("ad", "")) for a in ara) and (not kat or kat in R.kucuk(u.get("kat", ""))):
                out.add(Hk.aile(u))
    return out


def sec(aileler, kullanilan, dun_cins, ay):
    adaylar = []
    for a, us in aileler.items():
        if a in kullanilan:
            continue
        u = us[0]
        yeni = min((x.get("yeni") or 999) for x in us)
        adaylar.append((mevsim_puani(u, ay), 1 if (dun_cins and u.get("cins") == dun_cins) else 0,
                        -min(len(us), 6), yeni, -sum(x.get("stok", 0) for x in us), a))
    if not adaylar:
        return None
    adaylar.sort()
    return adaylar[0][-1]


def gun_uret(hedef, gun, kayit, aileler, tum_aileler_kat, wa, kampanya, sira):
    """Bir günün dosyalarını üretir; kart sözlüğü döner (yoksa None)."""
    us = aileler.get(kayit["aile"])
    if not us:
        return None
    u = us[0]
    on = gun.isoformat()
    ff = R.ffmpeg_yolu()
    kanca_listesi = KANCALAR_KIS if mevsim_puani(u, gun.month) == 0 and gun.month in (10, 11, 12, 1, 2, 3) else KANCALAR
    kanca = kanca_listesi[sira % len(kanca_listesi)].replace("{n}", str(len(us)))
    if "{n}" in kanca_listesi[sira % len(kanca_listesi)] and len(us) < 3:
        kanca = "Yeni sezon geldi"
    kart = {"gun": on, "ad": Hk.kisa_ad(u), "aciklama": aciklama(us, wa), "link": f"{SITE_URL}/#u-{u.get('id')}", "video": None, "hikaye": [],
            "fiyat": u.get("fiyat", 0), "model_adi": Hk.ad_goster(u)}
    # Reels: dikkat çeken formatlar (fiyat tahmini, renk-karakter, anne, POV) her gün sırayla
    if ff:
        import reel_motor as RM
        try:
            ig = (json.load(open(os.path.join(R.KOK, "ayarlar.json"), encoding="utf-8")).get("instagram") or "").strip().lstrip("@")
            tek, gor = [], set()
            for x in us:
                r = R.kucuk(R.renk_adi(x))
                if r not in gor and Hk.foto_bul(x):
                    gor.add(r)
                    tek.append(x)
            ilk = RM.gunluk_video(tek, sira, wa, ig, os.path.join(hedef, f"{on}.mp4"), os.path.join(hedef, f"{on}.jpg"), gun.month)
            kart["video"] = f"{on}.mp4"
            kart["kapak"] = f"{on}.jpg"
            parca = muzik.ekle(os.path.join(hedef, f"{on}.mp4"), sira)
            if parca:
                kart["muzik"] = parca
            kart["aciklama"] = ilk + "\n\n" + kart["aciklama"]
        except Exception as e:
            print("gunluk: video üretilemedi:", e)
    # Hikâyeler
    hk = []
    try:
        Hk.kaydet_jpg(Hk.hikaye_gorseli(Hk.foto_bul(u), "Günün modeli", Hk.ad_goster(u), len(us), u.get("fiyat", 0), u.get("psf", 0), u, Hk.renk_listesi(us)), hedef, f"{on}-h1.jpg")
        hk.append({"dosya": f"{on}-h1.jpg", "tur": "Ürün", "link": kart["link"],
                   "ipucu": "Bağlantı çıkartması ekle, linki yapıştır."})
    except Exception as e:
        print("gunluk: hikâye 1:", e)
    ayni_kat = [a for a, v in tum_aileler_kat.items() if a != kayit["aile"] and v[0].get("kat") == u.get("kat")]
    tur = sira % 3
    try:
        if tur == 0 and ayni_kat:
            Hk.kaydet_jpg(Hk.anket(u, tum_aileler_kat[ayni_kat[0]][0]), hedef, f"{on}-h2.jpg")
            hk.append({"dosya": f"{on}-h2.jpg", "tur": "Anket", "link": SITE_URL,
                       "ipucu": "Elle paylaşırsan: Çıkartma → Anket ekle, seçenekler A ve B."})
        elif tur == 1 and len(us) >= 3:
            Hk.kaydet_jpg(Hk.renk_izgara(us, Hk.kisa_ad(u)), hedef, f"{on}-h2.jpg")
            hk.append({"dosya": f"{on}-h2.jpg", "tur": "Renkler", "link": kart["link"],
                       "ipucu": "Soru çıkartması ekle: \"Hangi rengi alırdın?\""})
        elif len(ayni_kat) >= 3:
            secim = [u] + [tum_aileler_kat[a][0] for a in ayni_kat[:3]]
            Hk.kaydet_jpg(Hk.vitrin(u.get("kat", "Yeni modeller"), secim), hedef, f"{on}-h2.jpg")
            hk.append({"dosya": f"{on}-h2.jpg", "tur": "Vitrin", "link": f"{SITE_URL}/{Hk.slug(u.get('kat', ''))}.html",
                       "ipucu": "Bağlantı çıkartmasına kategori linkini yapıştır."})
        elif ayni_kat:
            Hk.kaydet_jpg(Hk.anket(u, tum_aileler_kat[ayni_kat[0]][0]), hedef, f"{on}-h2.jpg")
            hk.append({"dosya": f"{on}-h2.jpg", "tur": "Anket", "link": SITE_URL,
                       "ipucu": "Elle paylaşırsan: Çıkartma → Anket ekle, seçenekler A ve B."})
    except Exception as e:
        print("gunluk: hikâye 2:", e)
    try:
        if kampanya:
            baslik, alt, eski = kampanya
            ornek = [u] + [tum_aileler_kat[a][0] for a in ayni_kat[:2]]
            if len(ornek) < 3:
                ornek = (ornek + [v[0] for v in list(tum_aileler_kat.values())[:3]])[:3]
            Hk.kaydet_jpg(Hk.kampanya_karti(baslik, alt, ornek, eski), hedef, f"{on}-h3.jpg")
            hk.append({"dosya": f"{on}-h3.jpg", "tur": "Kampanya", "link": SITE_URL,
                       "ipucu": "Geri sayım çıkartması ekle." if not eski else "Bağlantı çıkartmasına site linkini koy."})
        else:
            kartlar = Hk.bilgi_kartlari(wa)
            Hk.kaydet_jpg(kartlar[sira % len(kartlar)], hedef, f"{on}-h3.jpg")
            hk.append({"dosya": f"{on}-h3.jpg", "tur": "Bilgi", "link": SITE_URL, "ipucu": "Güven için: bilgi kartı."})
    except Exception as e:
        print("gunluk: hikâye 3:", e)
    kart["hikaye"] = hk
    gsec = kayit.get("gonderi") or []
    gruplar = [aileler[a] for a in gsec if a in aileler]
    if len(gruplar) >= 2:
        try:
            baslik = kayit.get("gonderi_baslik") or grup_adi(gruplar[0][0])
            dosyalar = G.uret(gruplar, baslik, f"{len(gruplar)} model  ·  Kapıda ödeme", wa, hedef, on)
            if dosyalar:
                modeller = [g[0] for g in gruplar]
                kart["gonderi"] = {
                    "dosyalar": dosyalar,
                    "aciklama": gonderi_aciklama(baslik, modeller, wa),
                    "modeller": [{"no": i, "ad": Hk.ad_goster(m), "fiyat": m.get("fiyat", 0),
                                  "link": f"{SITE_URL}/#u-{m.get('id')}"} for i, m in enumerate(modeller, 1)],
                }
        except Exception as e:
            print("gunluk: gönderi:", e)
    return kart


def kampanya_bilgisi(bugun):
    kmp = json.load(open(os.path.join(R.KOK, "ayarlar.json"), encoding="utf-8")).get("kampanya") or {}
    try:
        bas = date.fromisoformat(kmp.get("baslangic", ""))
        bit = date.fromisoformat(kmp["bitis"]) if kmp.get("bitis") else None
    except (ValueError, KeyError):
        return None
    if bit and bugun > bit:
        return None
    AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    tarih = f"{bas.day} {AY[bas.month - 1]}"
    if bugun < bas:
        gun = (bas - bugun).days
        if gun > 14:
            return None
        return (f"{tarih}'ta indirim başlıyor", f"{gun} gün kaldı. Favorini şimdiden seç.", False)
    bitis = f" {bit.day} {AY[bit.month - 1]}'a kadar." if bit else ""
    return ("İndirim başladı!", "Seçili modellerde fiyatlar düştü." + bitis, True)


def main():
    veri_yolu = os.path.join(R.SITE, "urunler.json")
    if not os.path.exists(veri_yolu):
        print("gunluk: site/urunler.json yok, atlanıyor")
        return
    veri = json.load(open(veri_yolu, encoding="utf-8"))
    urunler = veri.get("urunler", [])
    wa = R.wa_goster((veri.get("meta") or {}).get("wa") or "0505 037 47 19")
    hedef = os.path.join(R.SITE, "gunluk")
    os.makedirs(hedef, exist_ok=True)
    bugun = datetime.now(TR).date()
    gecmis = gecmis_oku()
    gunler = gecmis.setdefault("gunler", {})
    kullanilan = set(gecmis.get("kullanilan", []))
    aileler = aileler_hazirla(urunler)
    if not gecmis.get("elle_eklendi"):
        kullanilan |= elle_yapilanlar(urunler)
        gecmis["elle_eklendi"] = True
    if bugun.isoformat() not in gunler:
        dun = gunler.get((bugun - timedelta(days=1)).isoformat())
        dun_cins = None
        if dun and dun.get("aile") in aileler:
            dun_cins = aileler[dun["aile"]][0].get("cins")
        secim = sec(aileler, kullanilan, dun_cins, bugun.month)
        if secim is None:  # hepsi kullanıldıysa baştan başla (en eski kullanılanlar tekrar açılır)
            kullanilan = set()
            secim = sec(aileler, kullanilan, dun_cins, bugun.month)
        if secim:
            gunler[bugun.isoformat()] = {"aile": secim}
            kullanilan.add(secim)
            print("gunluk: bugünün modeli:", secim)
    bk = gunler.get(bugun.isoformat())
    if bk is not None and "gonderi" not in bk:
        kullanilan_g = set(gecmis.get("kullanilan_gonderi", []))
        sira_g = len([g for g in gunler.values() if g.get("gonderi")])
        g_ad, g_sec = gonderi_sec(aileler, kullanilan_g, bk.get("aile"), sira_g, bugun.month)
        if not g_sec:  # hepsi kullanıldıysa gönderi havuzu baştan başlar
            kullanilan_g = set()
            g_ad, g_sec = gonderi_sec(aileler, kullanilan_g, bk.get("aile"), sira_g, bugun.month)
        bk["gonderi"], bk["gonderi_baslik"] = g_sec, g_ad
        gecmis["kullanilan_gonderi"] = sorted(kullanilan_g | set(g_sec))
        print("gunluk: bugünün gönderisi:", g_ad, g_sec)
    gecmis["kullanilan"] = sorted(kullanilan)
    # son 7 gün (geçmiş kayıtların hepsi saklanır, sayfada 7 gün)
    kmp = kampanya_bilgisi(bugun)
    kartlar = []
    tum_gunler = sorted(gunler.keys())
    for on in sorted(tum_gunler, reverse=True)[:GUN_SAYISI]:
        g = date.fromisoformat(on)
        sira = tum_gunler.index(on)
        k = gun_uret(hedef, g, gunler[on], aileler, aileler, wa, kmp if g == bugun else kampanya_bilgisi(g), sira)
        if k:
            kartlar.append(k)
        else:
            print("gunluk:", on, "modeli artık stokta yok, atlandı")
    json.dump(gecmis, open(os.path.join(hedef, "gecmis.json"), "w", encoding="utf-8"), ensure_ascii=False)
    paket = {"guncelleme": datetime.now(TR).isoformat(timespec="minutes"), "site": SITE_URL, "wa": wa,
             "gunler": {k["gun"]: k for k in kartlar}}
    json.dump(paket, open(os.path.join(hedef, "paket.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sayfa_yaz(hedef, kartlar, bugun)
    print(f"gunluk: {len(kartlar)} gün yazıldı")


def sayfa_yaz(hedef, kartlar, bugun):
    e = html.escape
    AYK = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]

    def gun_adi(on):
        g = date.fromisoformat(on)
        if g == bugun:
            return "Bugün"
        if g == bugun - timedelta(days=1):
            return "Dün"
        return f"{g.day} {AYK[g.month - 1]}"

    bolumler = ""
    for i, k in enumerate(kartlar):
        vid = (f'<div class="it" data-id="{e(k["gun"])}-reels"><b class="tt">Reels</b><span class="tar"></span>'
               f'<video src="{e(k["video"])}" poster="{e(k["video"][:-4])}.jpg" controls playsinline preload="none"></video>'
               f'<textarea readonly rows="5">{e(k["aciklama"])}</textarea>'
               f'<div class="b"><a class="ind" href="{e(k["video"])}" download>Videoyu indir</a>'
               f'<button type="button" class="kop" data-t="1">Açıklamayı kopyala</button>'
               f'<button type="button" class="pay">Paylaştım</button></div></div>') if k.get("video") else ""
        hks = "".join(
            f'<div class="it" data-id="{e(k["gun"])}-{e(h["dosya"])}"><b class="tt">Hikâye · {e(h["tur"])}</b><span class="tar"></span>'
            f'<img src="{e(h["dosya"])}" loading="lazy" alt="">'
            f'<p class="ip">{e(h["ipucu"])}</p>'
            f'<div class="b"><a class="ind" href="{e(h["dosya"])}" download>İndir</a>'
            f'<button type="button" class="kop" data-l="{e(h["link"])}">Linki kopyala</button>'
            f'<button type="button" class="pay">Paylaştım</button></div></div>'
            for h in k["hikaye"])
        gn = k.get("gonderi") or {}
        gon = (f'<div class="it" data-id="{e(k["gun"])}-gonderi"><b class="tt">Gönderi · {len(gn["dosyalar"])} kare</b><span class="tar"></span>'
               f'<img src="{e(gn["dosyalar"][0])}" loading="lazy" alt="">'
               f'<textarea readonly rows="5">{e(gn["aciklama"])}</textarea>'
               '<div class="b">' + "".join(f'<a class="ind" href="{e(d)}" download>{j + 1}. kare</a>' for j, d in enumerate(gn["dosyalar"])) +
               '<button type="button" class="kop" data-t="1">Açıklamayı kopyala</button>'
               '<button type="button" class="pay">Paylaştım</button></div></div>') if gn.get("dosyalar") else ""
        bolumler += (f'<details class="gun"{" open" if i == 0 else ""}><summary><span>{gun_adi(k["gun"])}</span><b>{e(k["ad"])}</b><i class="dur"></i></summary>'
                     f'<div class="g">{vid}{gon}{hks}</div></details>')
    sayfa = f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>NOVER · Bugün paylaş</title>
<style>body{{font-family:system-ui,sans-serif;background:#141210;color:#f3ede5;margin:0 auto;padding:16px;max-width:1100px}}h1{{font-size:24px;margin:4px 0}}
p{{color:#bdb2a5;font-size:15px}}.nv{{display:flex;gap:8px;margin:8px 0 14px;flex-wrap:wrap}}.nv a{{color:#f3ede5;border:1.5px solid #3a342e;border-radius:20px;padding:8px 14px;text-decoration:none;font-weight:600;font-size:14px}}.nv a.on{{background:#f3ede5;color:#141210}}
.gun{{background:#1b1816;border-radius:14px;margin:0 0 12px;padding:4px 12px 12px}}summary{{cursor:pointer;list-style:none;display:flex;gap:10px;align-items:baseline;padding:12px 0;flex-wrap:wrap}}summary::-webkit-details-marker{{display:none}}
summary span{{font-weight:800;color:#d6b48a;font-size:17px}}summary b{{font-size:16px}}.dur{{margin-left:auto;font-style:normal;font-size:13px;color:#7fd39a;font-weight:700}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}}.it{{background:#211e1b;border-radius:12px;padding:10px;display:flex;flex-direction:column;gap:8px}}
.it.ok{{opacity:.5}}.tt{{font-size:15px}}.tar{{font-size:13px;color:#7fd39a;font-weight:700;min-height:1em;margin-top:-6px}}
video,.it img{{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px;background:#000}}.ip{{margin:0;font-size:13px}}
textarea{{width:100%;box-sizing:border-box;background:#141210;color:#f3ede5;border:1px solid #3a342e;border-radius:8px;padding:8px;font:14px system-ui;resize:vertical}}
.b{{display:grid;grid-template-columns:1fr 1fr;gap:6px}}.b a,.b button{{font:700 14px system-ui;min-height:44px;border-radius:9px;border:0;display:grid;place-items:center;text-decoration:none;cursor:pointer}}
.ind{{background:#d6b48a;color:#141210}}.kop{{background:#3a342e;color:#f3ede5}}.pay{{grid-column:1/-1;background:#1a9e4b;color:#fff}}.it.ok .pay{{background:#3a342e}}</style></head><body>
<div class="nv"><a class="on" href="./">Bugün paylaş</a><a href="../reels/">Reels arşivi</a><a href="../hikaye/">Hikâye arşivi</a></div>
<h1>Bugün paylaş</h1>
<p>Her sabah yeni bir model otomatik hazırlanır: 1 Reels + 1 gönderi + 3 hikâye. Daha önce seçilen modeller bir daha gelmez. Instagram otomatik paylaşımı açıksa bunlar kendiliğinden paylaşılır; bu sayfa yedek ve önizleme içindir. Elle paylaşırsan Reels'i akşam 20.00–22.00 arası, hikâyeleri gün içine yayarak paylaş.</p>
{bolumler or '<p>Henüz hazır içerik yok.</p>'}
<script>
const PK='nover_gunluk_v1';let P={{}};try{{P=JSON.parse(localStorage.getItem(PK)||'{{}}')||{{}}}}catch(e){{}}
const kaydet=()=>{{try{{localStorage.setItem(PK,JSON.stringify(P))}}catch(e){{}}}};
const ciz=()=>{{document.querySelectorAll('.gun').forEach(g=>{{let t=0,y=0;g.querySelectorAll('.it').forEach(k=>{{t++;const d=P[k.dataset.id];if(d)y++;k.classList.toggle('ok',!!d);
k.querySelector('.tar').textContent=d?'✓ Paylaşıldı · '+new Date(d).toLocaleDateString('tr-TR'):'';k.querySelector('.pay').textContent=d?'Geri al':'Paylaştım'}});
g.querySelector('.dur').textContent=y+'/'+t+' paylaşıldı'}})}};
const kopya=(btn,yazi,eski)=>{{const ok=()=>{{btn.textContent='Kopyalandı ✓';setTimeout(()=>btn.textContent=eski,1500)}};
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(yazi).then(ok,()=>prompt('Kopyala:',yazi));else prompt('Kopyala:',yazi)}};
document.addEventListener('click',e=>{{const t=e.target.closest('button');if(!t)return;const k=t.closest('.it');if(!k)return;
if(t.classList.contains('pay')){{const d=k.dataset.id;if(P[d])delete P[d];else P[d]=Date.now();kaydet();ciz();return}}
if(t.classList.contains('kop')){{if(t.dataset.t)kopya(t,k.querySelector('textarea').value,'Açıklamayı kopyala');else kopya(t,t.dataset.l,'Linki kopyala')}}}});
ciz();
</script></body></html>"""
    open(os.path.join(hedef, "index.html"), "w", encoding="utf-8").write(sayfa)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # içerik yüzünden site yayını asla durmasın
        import traceback
        traceback.print_exc()
        print("gunluk: hata, atlanıyor:", e)
        sys.exit(0)
