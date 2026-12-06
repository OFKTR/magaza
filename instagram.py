"""NOVER - Instagram otomatik paylaşım ve yorum yanıtlama (ücretsiz, Instagram'ın resmi API'si).

Her gün gunluk.py'nin hazırladığı paketi (noverayakkabi.com/gunluk/paket.json) okur ve
ayarlar.json > instagram_otomatik > saatler'deki saatlerde (İstanbul) paylaşır:
    hikaye1  ürün hikâyesi          gonderi  kaydırmalı gönderi (3-4 model)
    hikaye2  anket/renkler/vitrin    reels    günün Reels videosu (fon müzikli)
    hikaye3  kampanya veya bilgi kartı
Yorumlar: "fiyat", "link", "kaç", "numara", "2" gibi yorumlara otomatik DM (özel yanıt) + kısa herkese açık yanıt.

GitHub Actions her 30 dakikada bir çalıştırır (.github/workflows/instagram.yml). Her turda en fazla 1 paylaşım
yapar; GitHub gecikse bile sıradaki iş bir sonraki turda yapılır. Aynı şey iki kez paylaşılmaz (kayit.json).

Komutlar:
    python instagram.py otomatik        zamanı gelen paylaşımı yap + yorumları yanıtla (Actions bunu çalıştırır)
    python instagram.py kontrol         token ve hesabı kontrol et, bugünün planını yaz (hiçbir şey paylaşmaz)
    python instagram.py reels|gonderi|hikaye1|hikaye2|hikaye3   o işi hemen paylaş (bugün paylaşılmadıysa)
    python instagram.py yorumlar        sadece yorumları yanıtla
    python instagram.py token           erişim anahtarının süresini uzat

Gizli bilgiler (GitHub > Settings > Secrets and variables > Actions):
    IG_TOKEN   Instagram erişim anahtarı (Meta geliştirici panelinden, "Instagram API with Instagram Login")
    GH_PAT     (isteğe bağlı) yenilenen anahtarı IG_TOKEN'a kendisi yazabilsin diye, sadece Secrets yazma izinli token
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KOK = os.path.dirname(os.path.abspath(__file__))
TR = timezone(timedelta(hours=3))
KAYIT_YOLU = os.path.join(KOK, "kayit.json")
ISLER = ("hikaye1", "gonderi", "hikaye2", "reels", "hikaye3")
VARSAYILAN = {
    "acik": True,
    "saatler": {"hikaye1": "10:00", "gonderi": "12:30", "hikaye2": "15:30", "reels": "20:00", "hikaye3": "21:30"},
    "son_saat": "23:30",
    "gecikme_dk": 180,
    "reels": True, "gonderi": True, "hikaye": True,
    "deneme_reels": False,
    "yorum_yanit": True,
    "api_surumu": "v26.0",
    # "unified": Meta'nın yeni uygulamalar için kurulumu (iş portföyü + süresiz sistem kullanıcısı anahtarı, graph.facebook.com)
    # "instagram": eski "Instagram girişi" kurulumu (60 günlük anahtar, graph.instagram.com)
    "giris": "unified",
}


class ApiHata(Exception):
    def __init__(self, mesaj, kod=None, alt_kod=None):
        super().__init__(mesaj)
        self.kod, self.alt_kod = kod, alt_kod


# ---------------------------------------------------------------- ayarlar ve kayıt
def ayarlar():
    a = json.load(open(os.path.join(KOK, "ayarlar.json"), encoding="utf-8"))
    ig = dict(VARSAYILAN)
    ig.update({k: v for k, v in (a.get("instagram_otomatik") or {}).items() if not k.startswith("_")})
    ig["saatler"] = {**VARSAYILAN["saatler"], **(ig.get("saatler") or {})}
    ig["site"] = (a.get("site_adresi") or "https://noverayakkabi.com").rstrip("/")
    ig["kullanici"] = (a.get("instagram") or "").lstrip("@").lower()
    ig["wa_ham"] = a.get("whatsapp") or ""
    ig["telefon"] = a.get("telefon_yazisi") or ""
    return ig


def kayit_oku():
    try:
        k = json.load(open(KAYIT_YOLU, encoding="utf-8"))
        if isinstance(k, dict):
            k.setdefault("paylasilan", {})
            k.setdefault("medya", {})
            k.setdefault("yanitlanan", [])
            k.setdefault("hata", {})
            return k
    except Exception:
        pass
    return {"paylasilan": {}, "medya": {}, "yanitlanan": [], "hata": {}}


def kayit_yaz(k):
    # kayıt küçük kalsın: son 40 günün paylaşımları, son 3000 yanıt
    sinir = (datetime.now(TR) - timedelta(days=40)).date().isoformat()
    k["paylasilan"] = {a: v for a, v in k["paylasilan"].items() if a[:10] >= sinir}
    k["medya"] = {a: v for a, v in k["medya"].items() if (v.get("gun") or "9999") >= sinir}
    k["hata"] = {a: v for a, v in k["hata"].items() if a[:10] >= sinir}
    k["yanitlanan"] = k["yanitlanan"][-3000:]
    ist = k.get("istatistik") or {}
    if ist:
        sinir90 = (datetime.now(TR) - timedelta(days=90)).date().isoformat()
        ist["gunluk"] = {g: v for g, v in (ist.get("gunluk") or {}).items() if g >= sinir90}
    tmp = KAYIT_YOLU + ".tmp"
    json.dump(k, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, KAYIT_YOLU)


# ---------------------------------------------------------------- API
class Api:
    def __init__(self, token, surum, giris="unified", hesap_id=None):
        self.token = token
        self.giris = giris
        self.hesap_id = (hesap_id or "").strip() or None
        host = "graph.instagram.com" if giris == "instagram" else "graph.facebook.com"
        self.taban = os.environ.get("NOVER_API_TABAN") or f"https://{host}/{surum}"
        self.surum = surum
        self._ben = None

    def istek(self, yontem, yol, veri=None, json_govde=None, sorgu=None, deneme=3):
        url = yol if yol.startswith("http") else f"{self.taban}/{yol.lstrip('/')}"
        if sorgu:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(sorgu)
        basliklar = {"Authorization": f"Bearer {self.token}", "User-Agent": "nover-bot/1.0"}
        govde = None
        if json_govde is not None:
            govde = json.dumps(json_govde).encode()
            basliklar["Content-Type"] = "application/json"
        elif veri is not None:
            govde = urllib.parse.urlencode({k: v for k, v in veri.items() if v is not None}).encode()
            basliklar["Content-Type"] = "application/x-www-form-urlencoded"
        for i in range(deneme):
            try:
                req = urllib.request.Request(url, data=govde, headers=basliklar, method=yontem)
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.loads(r.read().decode() or "{}")
            except urllib.error.HTTPError as e:
                try:
                    h = json.loads(e.read().decode()).get("error", {})
                except Exception:
                    h = {}
                mesaj = h.get("error_user_msg") or h.get("message") or str(e)
                gecici = e.code >= 500 or h.get("is_transient") or h.get("code") in (1, 2, 4, 17, 32, 613)
                if gecici and i < deneme - 1:
                    time.sleep(10 * (i + 1))
                    continue
                raise ApiHata(f"{mesaj} (HTTP {e.code}, kod {h.get('code')}/{h.get('error_subcode')})",
                              h.get("code"), h.get("error_subcode"))
            except (urllib.error.URLError, TimeoutError) as e:
                if i < deneme - 1:
                    time.sleep(10 * (i + 1))
                    continue
                raise ApiHata(f"Bağlantı hatası: {e}")

    def ben(self):
        if not self._ben:
            if self.giris == "instagram":
                self._ben = self.istek("GET", "me", sorgu={"fields": "user_id,username,account_type,media_count"})
            else:
                hid = self.hesap_id or self.hesap_bul()
                d = self.istek("GET", hid, sorgu={"fields": "id,username,media_count"})
                self._ben = {"user_id": d.get("id", hid), "username": d.get("username"),
                             "account_type": "BUSINESS", "media_count": d.get("media_count")}
        return self._ben

    def hesap_bul(self):
        """Sistem kullanıcısı anahtarının yetkili olduğu Instagram hesabının kimliğini bulur (IG_USER_ID verilmediyse)."""
        try:
            d = self.istek("GET", "debug_token", sorgu={"input_token": self.token}).get("data", {})
            for sc in d.get("granular_scopes") or []:
                if sc.get("scope", "").startswith("instagram") and sc.get("target_ids"):
                    return sc["target_ids"][0]
        except ApiHata as e:
            print("Hesap kimliği anahtardan okunamadı:", e)
        raise ApiHata("Instagram hesap kimliği bulunamadı. GitHub'a IG_USER_ID adında secret ekle.")

    @property
    def ig_id(self):
        b = self.ben()
        return b.get("user_id") or b.get("id")

    def kap_bekle(self, kap_id, en_cok_sn=600):
        """Konteyner hazır olana kadar bekler (video işlemesi birkaç dakika sürebilir)."""
        bas = time.time()
        while True:
            d = self.istek("GET", kap_id, sorgu={"fields": "status_code,status"})
            durum = d.get("status_code")
            if durum in ("FINISHED", "PUBLISHED"):
                return
            if durum in ("ERROR", "EXPIRED"):
                raise ApiHata(f"Instagram medyayı işleyemedi: {d.get('status') or durum}")
            if time.time() - bas > en_cok_sn:
                raise ApiHata("Instagram medyayı 10 dakikada işleyemedi, sonraki turda tekrar denenecek")
            time.sleep(10)

    def yayinla(self, kap_id):
        for i in range(4):
            try:
                return self.istek("POST", f"{self.ig_id}/media_publish", veri={"creation_id": kap_id})["id"]
            except ApiHata as e:
                # 9007 / 2207027: medya henüz hazır değil
                if e.alt_kod in (2207027,) or e.kod == 9007:
                    time.sleep(15)
                    continue
                raise
        raise ApiHata("Medya yayınlanamadı (hazır değil)")


# ---------------------------------------------------------------- paket (site)
def adres_acik_mi(url):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "nover-bot/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def paket_al(site):
    yerel = os.path.join(KOK, "site", "gunluk", "paket.json")
    url = f"{site}/gunluk/paket.json?t={int(time.time())}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "nover-bot/1.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        if os.environ.get("NOVER_YEREL_PAKET") and os.path.exists(yerel):
            return json.load(open(yerel, encoding="utf-8"))
        raise SystemExit(f"Paket indirilemedi ({url}): {e}. Site güncelleme işi çalıştı mı?")


def dk(saat):
    h, m = saat.split(":")
    return int(h) * 60 + int(m)


# ---------------------------------------------------------------- paylaşım işleri
def is_bilgisi(is_adi, kart, site):
    """(tür, medya adresleri, açıklama, ek bilgi) ya da None (o gün o iş yoksa)."""
    taban = f"{site}/gunluk/"
    if is_adi == "reels":
        if not kart.get("video"):
            return None
        return ("REELS", [taban + kart["video"]], kart.get("aciklama", ""),
                {"kapak": taban + kart["kapak"] if kart.get("kapak") else None})
    if is_adi == "gonderi":
        g = kart.get("gonderi") or {}
        if len(g.get("dosyalar") or []) < 2:
            return None
        return ("CAROUSEL", [taban + d for d in g["dosyalar"][:10]], g.get("aciklama", ""), {})
    if is_adi.startswith("hikaye"):
        n = int(is_adi[-1])
        hk = kart.get("hikaye") or []
        if len(hk) < n:
            return None
        return ("STORIES", [taban + hk[n - 1]["dosya"]], "", {"tur": hk[n - 1].get("tur")})
    return None


def paylas(api, is_adi, kart, ig):
    bilgi = is_bilgisi(is_adi, kart, ig["site"])
    if not bilgi:
        return None
    tur, adresler, aciklama, ek = bilgi
    for a in adresler:
        if not adres_acik_mi(a):
            raise ApiHata(f"Dosya sitede henüz yok: {a}")
    aciklama = aciklama[:2150]
    if tur == "STORIES":
        kap = api.istek("POST", f"{api.ig_id}/media", veri={"media_type": "STORIES", "image_url": adresler[0]})["id"]
        api.kap_bekle(kap, 120)
    elif tur == "CAROUSEL":
        cocuklar = []
        for a in adresler:
            cocuklar.append(api.istek("POST", f"{api.ig_id}/media", veri={"image_url": a, "is_carousel_item": "true"})["id"])
        for c in cocuklar:
            api.kap_bekle(c, 180)
        kap = api.istek("POST", f"{api.ig_id}/media", veri={"media_type": "CAROUSEL", "children": ",".join(cocuklar),
                                                            "caption": aciklama})["id"]
        api.kap_bekle(kap, 180)
    else:  # REELS
        veri = {"media_type": "REELS", "video_url": adresler[0], "caption": aciklama, "share_to_feed": "true"}
        if ek.get("kapak"):
            veri["cover_url"] = ek["kapak"]
        if ig.get("deneme_reels"):
            veri["trial_params"] = json.dumps({"graduation_strategy": "SS_PERFORMANCE"})
        try:
            kap = api.istek("POST", f"{api.ig_id}/media", veri=veri)["id"]
        except ApiHata as e:
            if "trial_params" not in veri:
                raise
            print("Deneme (trial) Reels kabul edilmedi, normal Reels paylaşılıyor:", e)
            veri.pop("trial_params")
            kap = api.istek("POST", f"{api.ig_id}/media", veri=veri)["id"]
        api.kap_bekle(kap, 600)
    return api.yayinla(kap)


def medya_bilgisi(is_adi, kart):
    """Yorum botunun DM'de göndereceği bilgiler."""
    if is_adi == "gonderi":
        return {"tur": "gonderi", "modeller": (kart.get("gonderi") or {}).get("modeller", [])}
    return {"tur": is_adi, "ad": kart.get("model_adi") or kart.get("ad"), "fiyat": kart.get("fiyat"), "link": kart.get("link")}


def is_yap(api, ig, k, gun, kart, is_adi, zorla=False):
    anahtar = f"{gun}:{is_adi}"
    if anahtar in k["paylasilan"]:
        print(f"{is_adi}: bugün zaten paylaşıldı")
        return False
    h = k["hata"].get(anahtar, {})
    if h.get("deneme", 0) >= 3 and not zorla:
        print(f"{is_adi}: 3 kez başarısız oldu, bugün atlanıyor. Son hata: {h.get('mesaj')}")
        return False
    try:
        mid = paylas(api, is_adi, kart, ig)
    except ApiHata as e:
        k["hata"][anahtar] = {"deneme": h.get("deneme", 0) + 1, "mesaj": str(e)[:300]}
        kayit_yaz(k)
        print(f"HATA {is_adi}: {e}")
        return "hata"
    if mid is None:
        k["paylasilan"][anahtar] = {"atlandi": "bugün bu içerik yok"}
        kayit_yaz(k)
        print(f"{is_adi}: bugünün paketinde yok, atlandı")
        return False
    k["paylasilan"][anahtar] = {"medya": mid, "zaman": datetime.now(TR).isoformat(timespec="minutes")}
    k["medya"][mid] = {**medya_bilgisi(is_adi, kart), "gun": gun}
    k["hata"].pop(anahtar, None)
    kayit_yaz(k)
    print(f"PAYLAŞILDI {is_adi}: medya {mid}")
    return True


def bekleyen_isler(ig, k, gun, simdi_dk):
    out = []
    for is_adi in ISLER:
        if is_adi.startswith("hikaye") and not ig.get("hikaye"):
            continue
        if is_adi in ("reels", "gonderi") and not ig.get(is_adi):
            continue
        saat = ig["saatler"].get(is_adi)
        if not saat or f"{gun}:{is_adi}" in k["paylasilan"]:
            continue
        if k["hata"].get(f"{gun}:{is_adi}", {}).get("deneme", 0) >= 3:
            continue  # bugün 3 kez denendi, sıradakileri tıkamasın
        if dk(saat) <= simdi_dk <= dk(ig["son_saat"]):
            if simdi_dk - dk(saat) > int(ig.get("gecikme_dk", 180)) and is_adi != "reels":
                k["paylasilan"][f"{gun}:{is_adi}"] = {"atlandi": "saati çok geçti"}
                print(f"{is_adi}: saati {ig['gecikme_dk']} dakikadan fazla geçti, bugün atlandı")
                continue
            out.append(is_adi)
    return sorted(out, key=lambda a: dk(ig["saatler"][a]))


# ---------------------------------------------------------------- yorumlar
def norm(t):
    t = (t or "").replace("İ", "i").replace("I", "ı").lower()
    return t.translate(str.maketrans("çğıöşü", "cgiosu"))


SORU = re.compile(r"(fiyat|\bkac\b|kac para|ne kadar|\bkaca\b|ucret|link|nereden|nasil al|siparis|numara|beden|olcu|kalip|stok|var mi|"
                  r"renk|kapida|kargo|bilgi|\bdm\b|detay|iade|degisim|indirim|\?)")
ILTIFAT = re.compile(r"(guzel|harika|super|cok iyi|bayildim|efsane|mukemmel|tatli|❤|😍|🔥|👏|💯|🥰|😻|🤍|💕)")
# Şikâyet/olumsuz yorumlara bot dokunmaz, sen elle yanıtlarsın
OLUMSUZ = re.compile(r"(dolandirici|sahte|kotu|berbat|rezalet|\bcop\b|gelmedi|bozuk|yirtil|iade etmedi|sikayet|yalan|👎|😡|🤬|😠)")
TESEKKUR = ["Çok teşekkür ederiz 🙏", "Teşekkürler, ne güzel 🤍", "Beğenmene çok sevindik 🙏"]
DM_YANIT = ["Merhaba! Detayları DM'den gönderdik 📩", "Selam! Bilgileri mesaj kutuna bıraktık 📩",
            "Merhaba, DM'den yazdık, bakabilir misin? 📩"]


def dm_metni(bilgi, yorum_metni, ig):
    wa = re.sub(r"\D", "", ig["wa_ham"])
    wa_link = f"https://wa.me/{wa}" if wa else ""
    tel = ig["telefon"]
    son = ("\n\nKapıda ödeme var, kargo ücretsiz, numara olmazsa değişim yapılır."
           f"\nSipariş için WhatsApp'tan yazman yeterli: {tel}" + (f"\n{wa_link}" if wa_link else ""))
    if bilgi and bilgi.get("tur") == "gonderi" and bilgi.get("modeller"):
        modeller = bilgi["modeller"]
        m = re.search(r"\b([1-9])\b", yorum_metni or "")
        secili = next((x for x in modeller if m and x.get("no") == int(m.group(1))), None)
        if secili:
            return (f"Merhaba 👋 {secili['no']} numaralı model: {secili['ad']}, {fmt_tl(secili.get('fiyat'))}.\n"
                    f"Numaranı ve rengini buradan seçebilirsin: {secili['link']}" + son)
        liste = "\n".join(f"{x['no']}) {x['ad']} · {fmt_tl(x.get('fiyat'))}: {x['link']}" for x in modeller)
        return "Merhaba 👋 Gönderideki modeller:\n" + liste + son
    if bilgi and bilgi.get("link"):
        return (f"Merhaba 👋 {bilgi.get('ad') or 'Bu model'}: {fmt_tl(bilgi.get('fiyat'))}.\n"
                f"Numaranı ve rengini buradan seçebilirsin: {bilgi['link']}" + son)
    return f"Merhaba 👋 Tüm modeller, fiyatlar ve numaralar: {ig['site']}" + son


def fmt_tl(n):
    try:
        return f"{int(n):,}".replace(",", ".") + " TL"
    except Exception:
        return ""


def yorumlari_yanitla(api, ig, k, en_cok=15):
    if not ig.get("yorum_yanit"):
        return
    ben = api.ben()
    benim_ad = (ben.get("username") or ig["kullanici"]).lower()
    simdi = datetime.now(timezone.utc)
    # İlk çalışmada eski yorumlara yanıt verme (yalnızca bundan sonrakilere)
    if not k.get("yorum_baslangic"):
        k["yorum_baslangic"] = simdi.isoformat(timespec="seconds")
        kayit_yaz(k)
    baslangic = datetime.fromisoformat(k["yorum_baslangic"])
    yanitlanan = set(k["yanitlanan"])
    try:
        medyalar = api.istek("GET", f"{api.ig_id}/media", sorgu={"fields": "id,timestamp,media_product_type", "limit": 15}).get("data", [])
    except ApiHata as e:
        print("Yorumlar: medya listesi alınamadı:", e)
        return
    sayi = 0
    for m in medyalar:
        try:
            zaman = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        except Exception:
            continue
        if simdi - zaman > timedelta(days=7):  # özel yanıt sadece 7 gün içinde gönderilebilir
            continue
        try:
            yorumlar = api.istek("GET", f"{m['id']}/comments",
                                 sorgu={"fields": "id,text,timestamp,username,replies{username}", "limit": 50}).get("data", [])
        except ApiHata as e:
            print("Yorumlar alınamadı:", e)
            continue
        for y in yorumlar:
            if sayi >= en_cok:
                break
            yid = y.get("id")
            if not yid or yid in yanitlanan or (y.get("username") or "").lower() == benim_ad:
                continue
            try:
                yz = datetime.strptime(y["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            except Exception:
                continue
            if yz < baslangic:
                continue
            cevaplar = [(r.get("username") or "").lower() for r in ((y.get("replies") or {}).get("data") or [])]
            if benim_ad in cevaplar:  # elle yanıtlanmış
                yanitlanan.add(yid)
                k["yanitlanan"].append(yid)
                continue
            metin = norm(y.get("text"))
            bilgi = k["medya"].get(m["id"])
            if OLUMSUZ.search(metin):
                print(f"Olumsuz yorum, elle yanıtla: @{y.get('username')}: {y.get('text')!r}")
                yanitlanan.add(yid)
                k["yanitlanan"].append(yid)
                continue
            soru = bool(SORU.search(metin)) or (bilgi and bilgi.get("tur") == "gonderi" and re.fullmatch(r"\s*[1-9]\s*\W*", metin or ""))
            try:
                if soru:
                    try:
                        api.istek("POST", f"{api.ig_id}/messages",
                                  json_govde={"recipient": {"comment_id": yid}, "message": {"text": dm_metni(bilgi, y.get("text"), ig)}})
                        api.istek("POST", f"{yid}/replies", veri={"message": DM_YANIT[sayi % len(DM_YANIT)]})
                    except ApiHata as e:
                        print("Özel yanıt gönderilemedi, herkese açık yanıt yazılıyor:", e)
                        api.istek("POST", f"{yid}/replies",
                                  veri={"message": f"Merhaba! Sipariş ve bilgi için WhatsApp: {ig['telefon']} 📲 Link profilde."})
                    print(f"Yorum yanıtlandı (DM): @{y.get('username')}: {y.get('text')!r}")
                elif ILTIFAT.search(metin):
                    api.istek("POST", f"{yid}/replies", veri={"message": TESEKKUR[sayi % len(TESEKKUR)]})
                    print(f"Yorum yanıtlandı (teşekkür): @{y.get('username')}")
                else:
                    yanitlanan.add(yid)  # anlaşılmayan yorumlar (ör. "tamam") elle yanıtlansın
                    k["yanitlanan"].append(yid)
                    continue
            except ApiHata as e:
                print("Yorum yanıtlanamadı:", e)
                continue
            yanitlanan.add(yid)
            k["yanitlanan"].append(yid)
            sayi += 1
            kayit_yaz(k)
    if sayi:
        print(f"Yorumlar: {sayi} yanıt")


# ---------------------------------------------------------------- istatistik (haftalık analiz için)
METRIKLER = {"REELS": "views,reach,saved,shares,total_interactions",
             "FEED": "views,reach,saved,shares,total_interactions",
             "STORY": "views,reach,replies,navigation"}


def _icgoru(api, mid, tur, ist):
    if ist.get("icgoru_izni_yok"):
        return None
    try:
        d = api.istek("GET", f"{mid}/insights", sorgu={"metric": METRIKLER.get(tur, METRIKLER["FEED"])}, deneme=1)
    except ApiHata as e:
        if e.kod in (10, 200) or "permission" in str(e).lower():
            ist["icgoru_izni_yok"] = True  # instagram_manage_insights izni yok: sadece beğeni/yorum toplanır
            print("İstatistik: izlenme/erişim izni yok (instagram_manage_insights). Beğeni ve yorumlar toplanıyor.")
        return None
    return {m["name"]: (m.get("values") or [{}])[0].get("value", m.get("total_value", {}).get("value"))
            for m in d.get("data", [])}


def istatistik_topla(api, k, gun):
    """Günde bir (gece) takipçi sayısı, son 14 günün paylaşımları ve bugünün hikâyelerinin verileri."""
    ist = k.setdefault("istatistik", {})
    ist.pop("icgoru_izni_yok", None)  # izin sonradan eklenmiş olabilir, her gün yeniden dene
    kayit = {"zaman": datetime.now(TR).isoformat(timespec="minutes")}
    try:
        h = api.istek("GET", api.ig_id, sorgu={"fields": "followers_count,follows_count,media_count"})
        kayit.update({"takipci": h.get("followers_count"), "takip": h.get("follows_count"), "gonderi_sayisi": h.get("media_count")})
    except ApiHata as e:
        print("İstatistik: hesap bilgisi alınamadı:", e)
    medya = []
    try:
        liste = api.istek("GET", f"{api.ig_id}/media", sorgu={
            "fields": "id,caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink",
            "limit": 30}).get("data", [])
    except ApiHata as e:
        print("İstatistik: paylaşımlar alınamadı:", e)
        liste = []
    sinir = datetime.now(timezone.utc) - timedelta(days=14)
    for m in liste:
        try:
            if datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") < sinir:
                continue
        except Exception:
            continue
        tur = m.get("media_product_type") or "FEED"
        bot = k["medya"].get(m["id"]) or {}
        medya.append({"id": m["id"], "tur": tur, "bot_turu": bot.get("tur"), "zaman": m["timestamp"],
                      "begeni": m.get("like_count"), "yorum": m.get("comments_count"),
                      "aciklama": (m.get("caption") or "")[:80], "link": m.get("permalink"),
                      "icgoru": _icgoru(api, m["id"], tur, ist)})
    hikayeler = []
    try:
        for s_ in api.istek("GET", f"{api.ig_id}/stories", sorgu={"fields": "id,timestamp"}).get("data", []):
            bot = k["medya"].get(s_["id"]) or {}
            hikayeler.append({"id": s_["id"], "zaman": s_.get("timestamp"), "bot_turu": bot.get("tur"),
                              "icgoru": _icgoru(api, s_["id"], "STORY", ist)})
    except ApiHata as e:
        print("İstatistik: hikâyeler alınamadı:", e)
    kayit["medya"], kayit["hikayeler"] = medya, hikayeler
    ist.setdefault("gunluk", {})[gun] = kayit
    ist["son"] = gun
    kayit_yaz(k)
    print(f"İstatistik kaydedildi: takipçi {kayit.get('takipci')}, {len(medya)} paylaşım, {len(hikayeler)} hikâye")


# ---------------------------------------------------------------- token
def token_yenile(api, k):
    """Uzun süreli anahtar 60 gün geçerli; en az 24 saatlik anahtar yenilenince 60 gün daha uzar."""
    try:
        kok = (os.environ.get("NOVER_API_TABAN") or "https://graph.instagram.com/x").rsplit("/", 1)[0]
        d = api.istek("GET", f"{kok}/refresh_access_token",
                      sorgu={"grant_type": "ig_refresh_token", "access_token": api.token})
    except ApiHata as e:
        print("Token yenilenemedi:", e)
        return False
    yeni = d.get("access_token")
    gun = int(d.get("expires_in", 0)) // 86400
    k["token_bitis"] = (datetime.now(TR) + timedelta(seconds=int(d.get("expires_in", 0)))).date().isoformat()
    k["token_yenileme"] = datetime.now(TR).isoformat(timespec="minutes")
    kayit_yaz(k)
    print(f"Token yenilendi, {gun} gün geçerli (bitiş {k['token_bitis']}).")
    if yeni and yeni != api.token:
        if os.environ.get("GH_PAT") and os.environ.get("GITHUB_REPOSITORY"):
            r = subprocess.run(["gh", "secret", "set", "IG_TOKEN", "-R", os.environ["GITHUB_REPOSITORY"]],
                               input=yeni, text=True, capture_output=True, env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]})
            if r.returncode == 0:
                print("Yeni anahtar IG_TOKEN'a kaydedildi.")
                api.token = yeni
                return True
            print("IG_TOKEN güncellenemedi:", r.stderr[-300:])
        print("UYARI: Instagram yeni bir anahtar verdi ama kaydedilemedi. GH_PAT ekle ya da IG_TOKEN'ı elle yenile.")
        return False
    return True


# ---------------------------------------------------------------- ana akış
def main():
    komut = (sys.argv[1] if len(sys.argv) > 1 else "otomatik").strip().lower()
    ig = ayarlar()
    if not ig.get("acik") and komut == "otomatik":
        print("Instagram otomatik paylaşım kapalı (ayarlar.json > instagram_otomatik > acik).")
        return 0
    token = (os.environ.get("IG_TOKEN") or "").strip()
    if not token:
        print("IG_TOKEN yok: GitHub > Settings > Secrets and variables > Actions > New repository secret > IG_TOKEN")
        # Kurulum bitene kadar her 30 dakikada kırmızı hata ve e-posta gelmesin
        return 0 if komut == "otomatik" else 1
    giris = ig.get("giris", "unified")
    if token.startswith("IG"):
        giris = "instagram"  # Instagram girişi anahtarı (IGAA...) graph.instagram.com'da çalışır
    api = Api(token, ig["api_surumu"], giris, os.environ.get("IG_USER_ID") or str(ig.get("hesap_id") or ""))
    k = kayit_oku()
    try:
        ben = api.ben()
    except ApiHata as e:
        print("Instagram'a bağlanılamadı (anahtar geçersiz veya süresi dolmuş olabilir):", e)
        return 1
    print(f"Hesap: @{ben.get('username')} ({ben.get('account_type')}), {ben.get('media_count')} paylaşım")
    simdi = datetime.fromisoformat(os.environ["NOVER_SIMDI"]) if os.environ.get("NOVER_SIMDI") else datetime.now(TR)
    gun = simdi.date().isoformat()

    # Haftada bir token süresini uzat
    son = k.get("token_yenileme")
    son_deneme = k.get("token_deneme")
    gerek = not son or datetime.fromisoformat(son) < simdi - timedelta(days=7)
    if api.giris != "instagram":
        gerek = False  # Unified login sistem kullanıcısı anahtarı süresiz: yenileme gerekmez
    if komut == "token" or (gerek and (not son_deneme or datetime.fromisoformat(son_deneme) < simdi - timedelta(days=1))):
        k["token_deneme"] = simdi.isoformat(timespec="minutes")
        token_yenile(api, k)
    if k.get("token_bitis") and k["token_bitis"] < (simdi + timedelta(days=10)).date().isoformat():
        print(f"UYARI: Instagram anahtarının süresi {k['token_bitis']} tarihinde doluyor!")
    if komut == "token":
        return 0

    if komut == "yorumlar":
        yorumlari_yanitla(api, ig, k)
        return 0
    if komut == "istatistik":
        istatistik_topla(api, k, gun)
        return 0

    paket = paket_al(ig["site"])
    kart = (paket.get("gunler") or {}).get(gun)
    if komut == "kontrol":
        print(f"Paket güncelleme: {paket.get('guncelleme')}")
        if not kart:
            print(f"Bugünün ({gun}) paketi henüz yok.")
        for is_adi in ISLER:
            b = is_bilgisi(is_adi, kart or {}, ig["site"]) if kart else None
            durum = "PAYLAŞILDI" if f"{gun}:{is_adi}" in k["paylasilan"] else ("hazır" if b else "yok")
            erisim = ""
            if b and durum == "hazır":
                erisim = "  (dosya erişilebilir)" if all(adres_acik_mi(a) for a in b[1]) else "  (DOSYAYA ERİŞİLEMİYOR)"
            print(f"  {ig['saatler'].get(is_adi)}  {is_adi:8} {durum}{erisim}")
        return 0

    sonuc = 0
    if komut in ISLER:
        if not kart:
            print(f"Bugünün ({gun}) paketi yok.")
            return 1
        r = is_yap(api, ig, k, gun, kart, komut, zorla=True)
        sonuc = 1 if r == "hata" else 0
    elif komut == "otomatik":
        if kart:
            bekleyen = bekleyen_isler(ig, k, gun, simdi.hour * 60 + simdi.minute)
            if bekleyen:
                r = is_yap(api, ig, k, gun, kart, bekleyen[0])
                if r == "hata" and k["hata"].get(f"{gun}:{bekleyen[0]}", {}).get("deneme", 0) >= 3:
                    sonuc = 1  # 3. başarısızlıkta Actions kırmızı olsun, GitHub e-posta göndersin
            else:
                print("Şu an zamanı gelen paylaşım yok.")
        else:
            print(f"Bugünün ({gun}) paketi henüz hazır değil.")
        yorumlari_yanitla(api, ig, k)
        # Gece 23:00'ten sonra günde bir istatistik (hikâyeler 24 saat sonra kaybolduğu için gün bitmeden)
        bugun_kayit = ((k.get("istatistik") or {}).get("gunluk") or {}).get(gun) or {}
        if simdi.hour >= 23 and not (bugun_kayit.get("zaman") or "")[11:13] >= "23":
            istatistik_topla(api, k, gun)
    else:
        print("Bilinmeyen komut:", komut)
        return 1
    kayit_yaz(k)
    return sonuc


if __name__ == "__main__":
    sys.exit(main())
