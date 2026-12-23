"""Yeni ya da değişen açık ilan sayfalarını Google Indexing API ile bildirir (23 Aralık 2026).

Google bu yolu yalnız iş ilanı (JobPosting) etiketi taşıyan sayfalara açar; bu yüzden etiketi olmayan sayfa gönderilmez.
Anahtar: GOOGLE_INDEX_ANAHTARI ortam değişkeni (servis hesabının JSON anahtarı, GitHub gizli değeri). Yoksa sessizce atlanır.
Kullanım: python bot/google_bildir.py <eski-sitemap.xml>   → yeni ve tarihi değişen ilanlar
          python bot/google_bildir.py --hepsi              → başvurusu açık bütün ilanlar (ilk kurulum)
          python bot/google_bildir.py --canli              → aynısı, yayındaki siteden okur; taramayı beklemez (google-sahiplik.yml, elle)
          python bot/google_bildir.py --dosya | --sahiplik → servis hesabını sitenin sahibi yapar (google-sahiplik.yml, elle)
İlk iki kullanım işi asla düşürmez. Sahiplik neden böyle: Search Console servis hesabını 'E-posta bulunamadı' diye eklemiyor
(Google'ın Nisan 2026'dan beri bilinen hatası); hesap kendini docs/google….html dosyasıyla doğrular. O dosya silinirse sahiplik düşer.
"""
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parents[1] / 'docs'
ILAN = 'https://kpsstercihi.com/ilan/'
BELIRTEC = 'https://oauth2.googleapis.com/token'
UC = 'https://indexing.googleapis.com/v3/urlNotifications:publish'
KAPSAM = 'https://www.googleapis.com/auth/indexing'
DOGRULAMA = 'https://www.googleapis.com/siteVerification/v1/'
DOGRULAMA_KAPSAMI = 'https://www.googleapis.com/auth/siteverification'
SITE = {'type': 'SITE', 'identifier': 'https://kpsstercihi.com/'}
EN_COK = 100   # günlük kota 200: tek çalışma hepsini bitirmesin


def ilan_tarihleri(harita):
    """{ilan adresi: lastmod} — site haritasındaki ilan sayfaları."""
    sonuc = {}
    for blok in re.findall(r'<url>(.*?)</url>', harita or '', re.S):
        adres = re.search(r'<loc>([^<]+)</loc>', blok)
        if adres and adres.group(1).startswith(ILAN):
            tarih = re.search(r'<lastmod>([^<]+)</lastmod>', blok)
            sonuc[adres.group(1)] = tarih.group(1) if tarih else ''
    return sonuc


def is_ilani_mi(adres, docs=KOK):
    yol = Path(docs) / 'ilan' / adres[len(ILAN):].strip('/') / 'index.html'
    return yol.is_file() and '"@type":"JobPosting"' in yol.read_text(encoding='utf-8')


def bildirilecek(yeni_harita, eski_harita=None, docs=KOK):
    """eski_harita None ise açık ilanların hepsi; değilse yeni ya da tarihi değişen açık ilanlar (en yenisi önce)."""
    yeni, eski = ilan_tarihleri(yeni_harita), ilan_tarihleri(eski_harita)
    fark = [u for u in yeni if eski_harita is None or eski.get(u) != yeni[u]]
    return [u for u in sorted(fark, key=lambda u: yeni[u], reverse=True) if is_ilani_mi(u, docs)][:EN_COK]


def canli_ilanlar(ac=urllib.request.urlopen):
    """Yayındaki site haritasından iş ilanı etiketi taşıyan ilan sayfaları (en yenisi önce)."""
    from concurrent.futures import ThreadPoolExecutor

    def oku(adres):
        with ac(urllib.request.Request(adres, headers={'User-Agent': 'kpsstercihi-bildirim'}), timeout=30) as yanit:
            return yanit.read().decode('utf-8', 'replace')
    tarih = ilan_tarihleri(oku(SITE['identifier'] + 'sitemap.xml'))
    adresler = sorted(tarih, key=lambda u: tarih[u], reverse=True)
    with ThreadPoolExecutor(6) as havuz:
        return [u for u, h in zip(adresler, havuz.map(oku, adresler)) if '"@type":"JobPosting"' in h][:EN_COK]


def _b64(veri):
    return base64.urlsafe_b64encode(veri).rstrip(b'=').decode()


def imzali_istek(hesap, simdi=None, kapsam=KAPSAM):
    """Servis hesabı anahtarıyla imzalanmış kısa ömürlü JWT."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    simdi = int(simdi or time.time())
    govde = '.'.join(_b64(json.dumps(p, separators=(',', ':')).encode()) for p in (
        {'alg': 'RS256', 'typ': 'JWT'},
        {'iss': hesap['client_email'], 'scope': kapsam, 'aud': BELIRTEC, 'iat': simdi, 'exp': simdi + 3600}))
    anahtar = serialization.load_pem_private_key(hesap['private_key'].encode(), password=None)
    return govde + '.' + _b64(anahtar.sign(govde.encode(), padding.PKCS1v15(), hashes.SHA256()))


def belirtec_al(hesap, ac=urllib.request.urlopen, kapsam=KAPSAM):
    veri = urllib.parse.urlencode({'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': imzali_istek(hesap, kapsam=kapsam)}).encode()
    with ac(urllib.request.Request(BELIRTEC, data=veri), timeout=30) as yanit:
        return json.load(yanit)['access_token']


def gonder(liste, belirtec, ac=urllib.request.urlopen):
    """Bildirilen adres sayısı; kota dolunca (429) ya da yetki yoksa (403) kalanı denenmez."""
    tamam = 0
    for adres in liste:
        istek = urllib.request.Request(UC, data=json.dumps({'url': adres, 'type': 'URL_UPDATED'}).encode(),
                                       headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + belirtec})
        try:
            with ac(istek, timeout=30):
                tamam += 1
        except urllib.error.HTTPError as hata:
            print(f'Google bildirimi reddedildi (HTTP {hata.code}).')
            if hata.code in (401, 403, 429):
                break
    return tamam


def _dogrulama(yol, govde, belirtec, ac):
    istek = urllib.request.Request(DOGRULAMA + yol, data=json.dumps(govde).encode(),
                                   headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + belirtec})
    with ac(istek, timeout=30) as yanit:
        return json.load(yanit)


def dogrulama_dosyasi(belirtec, ac=urllib.request.urlopen):
    """Siteye konacak dosyanın adı (google….html). Gizli değildir, herkese açık yayımlanır."""
    return _dogrulama('token', {'site': SITE, 'verificationMethod': 'FILE'}, belirtec, ac)['token']


def sahip_ol(belirtec, ac=urllib.request.urlopen):
    """Google yayındaki dosyayı okur ve servis hesabını sahip yapar; sahip sayısı döner."""
    return len(_dogrulama('webResource?verificationMethod=FILE', {'site': SITE}, belirtec, ac).get('owners') or [])


def sahiplik(adim):
    """Elle çalışan kurulum adımı: hata gizlenmez, iş kırmızı biter. Anahtar içeriği yazılmaz."""
    ham = os.environ.get('GOOGLE_INDEX_ANAHTARI')
    if not ham:
        sys.exit('GOOGLE_INDEX_ANAHTARI tanımlı değil.')
    try:
        belirtec = belirtec_al(json.loads(ham), kapsam=DOGRULAMA_KAPSAMI)
        if adim == '--dosya':
            print('Doğrulama dosyası:', dogrulama_dosyasi(belirtec))
        else:
            print('Servis hesabı sitenin sahibi. Toplam sahip:', sahip_ol(belirtec))
    except urllib.error.HTTPError as hata:
        try:
            neden = json.load(hata)['error']['message']
        except Exception:  # noqa: BLE001
            neden = ''
        sys.exit(f'Google reddetti (HTTP {hata.code}): {neden}')
    except Exception as hata:  # noqa: BLE001
        sys.exit(f'Sahiplik adımı yapılamadı ({type(hata).__name__}). Gizli değere JSON dosyasının tamamı yapıştırılmış olmalı.')


def canli():
    """Elle çalışır; ilan taraması uzun sürüp araya giren yenisiyle iptal olabildiği için ondan bağımsızdır (23 Aralık 2026)."""
    ham = os.environ.get('GOOGLE_INDEX_ANAHTARI')
    if not ham:
        sys.exit('GOOGLE_INDEX_ANAHTARI tanımlı değil.')
    try:
        liste = canli_ilanlar()
        tamam = gonder(liste, belirtec_al(json.loads(ham)))
    except Exception as hata:  # noqa: BLE001
        sys.exit(f'Google bildirimi yapılamadı ({type(hata).__name__}).')
    print(f'Google: {tamam}/{len(liste)} açık ilan bildirildi.')
    if tamam < len(liste):
        sys.exit(1)


def main(argv):
    if argv and argv[0] == '--canli':
        return canli()
    if argv and argv[0] in ('--dosya', '--sahiplik'):
        return sahiplik(argv[0])
    try:
        ham = os.environ.get('GOOGLE_INDEX_ANAHTARI')
        if not ham:
            print('GOOGLE_INDEX_ANAHTARI tanımlı değil; Google bildirimi atlandı.')
            return
        eski = None
        if not argv or argv[0] != '--hepsi':
            yol = Path(argv[0]) if argv else None
            eski = yol.read_text(encoding='utf-8', errors='replace') if yol and yol.is_file() else ''
            if not ilan_tarihleri(eski):
                print('Eski site haritası yok; Google bildirimi atlandı.')
                return
        liste = bildirilecek((KOK / 'sitemap.xml').read_text(encoding='utf-8'), eski)
        if not liste:
            print('Yeni ilan yok; Google bildirimi gerekmedi.')
            return
        print(f'Google: {gonder(liste, belirtec_al(json.loads(ham)))}/{len(liste)} ilan bildirildi.')
    except Exception as hata:  # noqa: BLE001 - bildirim hatası yayını durdurmaz; anahtar içeriği yazılmaz
        print(f'Google bildirimi yapılamadı ({type(hata).__name__}); devam ediliyor.')


if __name__ == '__main__':
    main(sys.argv[1:])
