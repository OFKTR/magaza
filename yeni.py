"""NOVER - yeni gelen ürünleri bulma.

İki kaynak birleştirilir:
 1) Bayinin "Yeni Ürünler" sayfası (bayichekich.com/yeni-urunler, en yeniler önce). Sayfadaki
    ürün listesi okunup XML'deki ürünlerle adından eşleştirilir. Bayi sırası = yenilik sırası.
 2) Her ürünün sitemizde İLK görüldüğü gün (site/ilk_gorulme.json, turdan tura taşınır).
    Bayi sayfası okunamazsa ya da başka tedarikçiden gelen ürünlerde bu tarih kullanılır.

Her ürüne şu alanlar eklenir:
  u["ilk"]  : ilk görüldüğü gün (YYYY-AA-GG)
  u["yeni"] : yenilik sırası (1 = en yeni); yeni değilse alan yok
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

BAYI_YENI_URL = "https://www.bayichekich.com/yeni-urunler/?o=15"


def _oku_json(yol, varsayilan):
    try:
        return json.load(open(yol, encoding="utf-8"))
    except Exception:
        return varsayilan


def bayi_yeni_listesi(url=BAYI_YENI_URL):
    """Bayinin yeni ürünler sayfasındaki ürün adlarını sırasıyla döndürür."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NOVER katalog)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf-8", "replace")
    adlar = []
    for blok in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            veri = json.loads(blok)
        except Exception:
            continue
        for g in veri.get("@graph", [veri]):
            if g.get("@type") == "ItemList":
                for it in sorted(g.get("itemListElement", []), key=lambda x: x.get("position", 0)):
                    if it.get("name"):
                        adlar.append(it["name"])
    return adlar


def isaretle(urunler, kok, site_klasoru, sade, marka_temizle, gun=21, bayi_en_fazla=96):
    tr = timezone(timedelta(hours=3))
    bugun = datetime.now(tr).date()
    b = bugun.isoformat()

    # --- 1) İlk görülme tarihleri ---
    ilk = _oku_json(os.path.join(kok, "onceki_ilk_gorulme.json"), {})
    if not ilk:
        # İlk kurulum: bugün sitede olanlar "eski" sayılır (gerçek yenileri bayi listesi söyler);
        # bundan sonra XML'e ilk kez giren her ürün o günün tarihini alır.
        ilk = {u["id"]: "2000-01-01" for u in urunler}
        print(f"Yeni ürün takibi başlatıldı ({len(ilk)} mevcut ürün)")
    for u in urunler:
        ilk.setdefault(u["id"], b)
        u["ilk"] = ilk[u["id"]]
    with open(os.path.join(site_klasoru, "ilk_gorulme.json"), "w", encoding="utf-8") as f:
        json.dump(ilk, f, separators=(",", ":"))

    # --- 2) Bayinin yeni ürünler sayfası ---
    bayi = []
    try:
        bayi = bayi_yeni_listesi()[:bayi_en_fazla]
        print(f"Bayi yeni ürünler sayfası: {len(bayi)} ürün okundu")
    except Exception as e:
        print("UYARI: bayinin yeni ürünler sayfası okunamadı, son kayıtlı liste kullanılıyor:", e)
    if not bayi:
        bayi = _oku_json(os.path.join(kok, "onceki_bayi_yeni.json"), [])
    with open(os.path.join(site_klasoru, "bayi_yeni.json"), "w", encoding="utf-8") as f:
        json.dump(bayi, f, ensure_ascii=False, separators=(",", ":"))

    def anahtar(ad):
        ad = re.sub(r"\s*-\s*kopya\s*$", "", ad or "", flags=re.I)
        return sade(marka_temizle(ad))

    sira = {}
    for i, ad in enumerate(bayi):
        sira.setdefault(anahtar(ad), i + 1)

    sinir = (bugun - timedelta(days=gun)).isoformat()
    bayiden, tarihten = 0, 0
    yeniler = []
    for u in urunler:
        s = sira.get(sade(u["ad"]))
        if s:
            yeniler.append((0, s, u))
            bayiden += 1
        elif u["ilk"] >= sinir:
            # Bayi listesinde olmayan ama son günlerde eklenen ürün: en yeni tarih önce
            yeniler.append((1, -int(u["ilk"].replace("-", "")), u))
            tarihten += 1
    # Mevsime uygun olanlar öne: kışın bot/kışlık, yazın sandalet/terlik/tişört (vitrin ve "Önerilen" sırası bundan etkilenir)
    def norm(t):
        return (t or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    import re as _re
    KIS = _re.compile(r"(?<!\w)(bot(u|lar)?|çizme\w*|kişlik|kislik|kürk\w*|postal|polar|kar botu)(?!\w)")
    YAZ = _re.compile(r"(?<!\w)(sandalet\w*|terlik\w*|tişört|tisort|t-shirt|tshirt|şort|espadril\w*|topuklu|stiletto)(?!\w)")
    ay = bugun.month
    kis_mevsimi = ay in (10, 11, 12, 1, 2, 3)

    def mevsim(u):
        t = norm(u.get("kat", "")) + " " + norm(u.get("ad", ""))
        kis = bool(KIS.search(t))
        yaz = bool(YAZ.search(t))
        if kis_mevsimi:
            return 0 if kis else (2 if yaz else 1)
        return 0 if yaz else (2 if kis else 1)

    yeniler.sort(key=lambda x: (mevsim(x[2]), x[0], x[1]))
    # Mevsim dışı ürünler (kışın tişört/sandalet/terlik/topuklu, yazın bot) "yeni sezon" sayılmaz;
    # bayinin yeni listesi mevsime uymuyorsa vitrini stoktaki mevsimlik ürünlerle (en yeni eklenen, en çok stoklu) doldur.
    cikan = sum(1 for x in yeniler if mevsim(x[2]) == 2)
    yeniler = [x for x in yeniler if mevsim(x[2]) < 2]
    hedef_sayi = 40
    if len(yeniler) < hedef_sayi:
        var = {id(x[2]) for x in yeniler}
        spor = _re.compile(r"(?<!\w)(spor|sneaker|triko|file|mesh)(?!\w)")
        mevsimlik = [u for u in urunler if id(u) not in var and mevsim(u) == 0 and u.get("stok", 0) > 0 and u.get("resim")
                     and not spor.search(norm(u.get("kat", "")) + " " + norm(u.get("ad", "")))]
        mevsimlik.sort(key=lambda u: (u.get("ilk", "2000-01-01"), u.get("stok", 0)), reverse=True)
        ekle = mevsimlik[: hedef_sayi - len(yeniler)]
        yeniler += [(2, i, u) for i, u in enumerate(ekle)]
        print(f"Yeni sezon: {cikan} mevsim dışı ürün çıkarıldı, {len(ekle)} mevsimlik ürün eklendi")
    for n, (_, _, u) in enumerate(yeniler, 1):
        u["yeni"] = n
    print(f"Yeni ürün: {len(yeniler)} (bayi listesinden {bayiden}, son {gun} günde eklenen {tarihten})")
    return len(yeniler)
