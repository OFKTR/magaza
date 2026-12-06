"""NOVER - IndexNow: yeni ve değişen sayfaları Bing'e (ve IndexNow kullanan diğer arama motorlarına) anında bildirir.

Bing'in verisi ChatGPT gibi yapay zekâ aramalarında da kullanıldığı için yeni ürünlerin
hızlı görünmesine yardım eder. Ücretsizdir, hesap gerektirmez.

Actions'ta iki adımda çalışır (.github/workflows/guncelle.yml):
    python indexnow.py hazirla   site/ üretildikten sonra: anahtar dosyası + hangi sayfalar değişti
    python indexnow.py gonder    site yayınlandıktan sonra: değişen sayfaları bildir

Değişiklik tespiti: her sayfanın özeti site/indexnow.json'a yazılır; bir sonraki turda canlı sitedeki
önceki liste (onceki_indexnow.json) ile karşılaştırılır. İlk turda bütün sayfalar gönderilir.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

KOK = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(KOK, "site")
GONDERILECEK = os.path.join(KOK, "indexnow_gonder.json")
UC_NOKTA = "https://api.indexnow.org/indexnow"


def ayarlar():
    a = json.load(open(os.path.join(KOK, "ayarlar.json"), encoding="utf-8"))
    site = (a.get("site_adresi") or "https://noverayakkabi.com").rstrip("/")
    return site, (a.get("indexnow_anahtari") or "").strip(), bool(a.get("arama_motorundan_gizle"))


def hepsini_gonder_isareti():
    """ayarlar.json > indexnow_hepsini_gonder: değeri değiştirilince bir sonraki turda bütün sayfalar yeniden gönderilir."""
    a = json.load(open(os.path.join(KOK, "ayarlar.json"), encoding="utf-8"))
    return str(a.get("indexnow_hepsini_gonder") or "")


def url_dosya(site, url):
    yol = url[len(site):] if url.startswith(site) else url
    yol = yol.split("#")[0].split("?")[0] or "/"
    if yol.endswith("/"):
        yol += "index.html"
    return os.path.join(SITE, yol.lstrip("/"))


def _ozet(yol):
    veri = open(yol, "rb").read()
    # Her turda değişen ama içerik sayılmayan kısımları (tarih damgaları) hesaba katma
    veri = re.sub(rb"20\d\d-\d\d-\d\d(T[\d:+.]+)?", b"", veri)
    return hashlib.sha1(veri).hexdigest()[:16]


def hazirla():
    site, anahtar, gizle = ayarlar()
    if not anahtar or gizle:
        print("IndexNow: kapalı (anahtar yok veya site arama motorlarından gizli).")
        return 0
    # Arama motoru anahtarın gerçekten bize ait olduğunu bu dosyadan doğrular
    with open(os.path.join(SITE, f"{anahtar}.txt"), "w", encoding="utf-8") as f:
        f.write(anahtar)
    try:
        sitemap = open(os.path.join(SITE, "sitemap.xml"), encoding="utf-8").read()
    except OSError:
        print("IndexNow: sitemap.xml yok, atlandı.")
        return 0
    urller = re.findall(r"<loc>(.*?)</loc>", sitemap)
    yeni = {}
    for u in urller:
        d = url_dosya(site, u)
        if os.path.exists(d):
            yeni[u] = _ozet(d)
    json.dump(yeni, open(os.path.join(SITE, "indexnow.json"), "w", encoding="utf-8"))
    try:
        onceki = json.load(open(os.path.join(KOK, "onceki_indexnow.json"), encoding="utf-8"))
    except Exception:
        onceki = {}
    isaret = hepsini_gonder_isareti()
    if isaret and onceki.get("_hepsi") != isaret:
        degisen = list(yeni)
        print(f"IndexNow: bütün sayfalar yeniden gönderilecek (işaret {isaret})")
    else:
        degisen = [u for u, h in yeni.items() if onceki.get(u) != h]
    if isaret:
        yeni["_hepsi"] = isaret
    json.dump(yeni, open(os.path.join(SITE, "indexnow.json"), "w", encoding="utf-8"))
    json.dump(degisen, open(GONDERILECEK, "w", encoding="utf-8"))
    print(f"IndexNow: {len(yeni)} sayfa, {len(degisen)} yeni/değişmiş" + (" (ilk tur)" if not onceki else ""))
    return 0


def gonder():
    site, anahtar, gizle = ayarlar()
    if not anahtar or gizle or not os.path.exists(GONDERILECEK):
        print("IndexNow: gönderilecek bir şey yok.")
        return 0
    liste = json.load(open(GONDERILECEK, encoding="utf-8"))
    if not liste:
        print("IndexNow: değişen sayfa yok.")
        return 0
    host = re.sub(r"^https?://", "", site).split("/")[0]
    for i in range(0, len(liste), 10000):
        parca = liste[i:i + 10000]
        govde = json.dumps({"host": host, "key": anahtar, "keyLocation": f"{site}/{anahtar}.txt",
                            "urlList": parca}).encode()
        for deneme in range(5):
            req = urllib.request.Request(UC_NOKTA, data=govde, method="POST",
                                         headers={"Content-Type": "application/json; charset=utf-8"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    print(f"IndexNow: {len(parca)} adres bildirildi (HTTP {r.status}).")
                break
            except urllib.error.HTTPError as e:
                metin = e.read()[:200]
                # 403 SiteVerificationNotCompleted / 422: yeni yayınlanan anahtar dosyası henüz doğrulanmadı -> bekle, tekrar dene
                if e.code in (403, 422, 429) and deneme < 4:
                    print(f"IndexNow: HTTP {e.code}, 60 sn sonra tekrar denenecek ({deneme + 1}/4)")
                    time.sleep(60)
                    continue
                print(f"IndexNow: HTTP {e.code} {e.reason}: {metin!r}")
                break
            except Exception as e:
                print("IndexNow: gönderilemedi:", e)
                break
    return 0


if __name__ == "__main__":
    komut = sys.argv[1] if len(sys.argv) > 1 else "hazirla"
    sys.exit(gonder() if komut == "gonder" else hazirla())
