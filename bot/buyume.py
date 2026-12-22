"""Büyüme takibi (22 Aralık 2026): kanal ve sosyal hesapların üye/takipçi sayısını her gün kaydeder, haftalık rapora yazar.

Neden: sayılar hiçbir yerde tutulmadığı için artışın yavaşladığı aylarca görülmedi; haftalık rapor da yalnız Instagram'a
bakıyordu ve Instagram anahtarı 1 Aralık'ta geçersiz olunca üç hafta "ölçüm yok" yazdı.

  topla  bugünün sayılarını sosyal/buyume.json'a işler (sosyal-ajan.yml, her gün)
  rapor  yöneticiye gidecek büyüme bölümünü yazdırır (haftalık rapora sosyal_ajan.py ekler)

Okunamayan sayı boş kalır; eski değer bugünün değeri gibi yazılmaz."""
import json
import re
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YOL = ROOT / 'sosyal' / 'buyume.json'
KANAL, GRUP, TIKTOK = 'kpsstercihi', 'kpsstercihisohbet', 'kpsstercihi'
GUN_EN_COK = 400
ADLAR = (('telegram', 'Telegram kanalı', 'üye'), ('grup', 'Sohbet grubu', 'üye'), ('youtube', 'YouTube', 'abone'),
         ('instagram', 'Instagram', 'takipçi'), ('tiktok', 'TikTok', 'takipçi'))
VIDEO_OTURMA_GUN = 2     # yeni videonun izlenmesi iki günde oturur; daha yenisi ortancaya girmez
ZAYIF_IZLENME = 150      # aralık ayında tekrar edilen başlıkların ortancası 123'tü


def _sayfa(adres):
    istek = urllib.request.Request(adres, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'en'})
    with urllib.request.urlopen(istek, timeout=20) as r:
        return r.read().decode('utf-8', 'replace')


def telegram_sayisi(html):
    """t.me tanıtım sayfası: '1 466 subscribers' / '48 members, 3 online'."""
    m = re.search(r'tgme_page_extra">\s*([\d\s\u00a0]+)\s*(?:subscriber|member)', html)
    return int(re.sub(r'\D', '', m.group(1))) if m else None


def tiktok_sayisi(html):
    m = re.search(r'"followerCount":(\d+)', html)
    return int(m.group(1)) if m else None


def youtube_abone(istek):
    from sosyal_yayinla import _env
    kimlik = _env('YT_ISTEMCI_KIMLIGI', 'YT_ISTEMCI_SIRRI', 'YT_YENILEME_ANAHTARI')
    if not kimlik:
        return None
    erisim = istek('https://oauth2.googleapis.com/token', veri={'client_id': kimlik[0], 'client_secret': kimlik[1],
                   'refresh_token': kimlik[2], 'grant_type': 'refresh_token'})['access_token']
    y = istek('https://www.googleapis.com/youtube/v3/channels?part=statistics&mine=true',
              basliklar={'Authorization': f'Bearer {erisim}'})
    sayi = ((y.get('items') or [{}])[0].get('statistics') or {}).get('subscriberCount')
    return int(sayi) if sayi is not None else None


def instagram_takipci(istek):
    from sosyal_yayinla import IG_SURUM, _env
    kimlik = _env('IG_KULLANICI_ID', 'IG_ERISIM_ANAHTARI')
    if not kimlik:
        return None
    return istek(f'https://graph.instagram.com/{IG_SURUM}/me?fields=followers_count&access_token='
                 + urllib.parse.quote(kimlik[1])).get('followers_count')


def video_ozeti(videolar, simdi):
    """Son 7 günün ve önceki 7 günün YouTube videoları: adet, ortanca izlenme, ZAYIF_IZLENME altında kalan."""
    def aralik(bas, son):
        izlenme = []
        for v in videolar:
            try:
                z = datetime.fromisoformat(str(v.get('yayin')).replace('Z', '+00:00'))
                if simdi - timedelta(days=son) <= z < simdi - timedelta(days=bas):
                    izlenme.append(int(v['views']))
            except (KeyError, TypeError, ValueError):
                continue
        return {'adet': len(izlenme), 'ortanca': round(statistics.median(izlenme)) if izlenme else None,
                'zayif': sum(1 for i in izlenme if i < ZAYIF_IZLENME)}
    o = VIDEO_OTURMA_GUN
    return {'hafta': aralik(o, o + 7), 'onceki': aralik(o + 7, o + 14)}


def oku(yol=None):
    try:
        veri = json.loads(Path(yol or YOL).read_text(encoding='utf-8'))
        return veri if isinstance(veri, dict) else {}
    except (OSError, ValueError):
        return {}


def topla(simdi, yol=None, sayfa=_sayfa, istek=None):
    from sosyal_panel_topla import youtube
    from sosyal_yayinla import _istek
    istek = istek or _istek
    okuyucular = {'telegram': lambda: telegram_sayisi(sayfa(f'https://t.me/{KANAL}')),
                  'grup': lambda: telegram_sayisi(sayfa(f'https://t.me/{GRUP}')),
                  'youtube': lambda: youtube_abone(istek), 'instagram': lambda: instagram_takipci(istek),
                  'tiktok': lambda: tiktok_sayisi(sayfa(f'https://www.tiktok.com/@{TIKTOK}'))}
    bugun, okunamayan = {}, []
    for ad, oku_ in okuyucular.items():
        try:
            sayi = oku_()
        except Exception as hata:   # bir hesabın okunamaması diğerlerini durdurmaz; anahtar sızmasın diye yalnız türü yazılır
            print(f'::warning::{ad} sayısı okunamadı: {type(hata).__name__}')
            sayi = None
        if isinstance(sayi, int) and not isinstance(sayi, bool) and sayi > 0:
            bugun[ad] = sayi
        else:
            okunamayan.append(ad)
    veri = oku(yol)
    gunler = veri.get('gunler') or {}
    gun = simdi.date().isoformat()
    gunler[gun] = {**(gunler.get(gun) or {}), **bugun}
    yt = youtube(istek=istek)
    if yt.get('durum') == 'hazir':
        veri['video'] = {'gun': gun, **video_ozeti(yt['videolar'], simdi)}
    veri['okunamayan'] = [a for a in okunamayan if a not in gunler[gun]]
    veri['gunler'] = dict(sorted(gunler.items())[-GUN_EN_COK:])
    Path(yol or YOL).write_text(json.dumps(veri, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(gun, gunler[gun], 'okunamayan:', veri['okunamayan'])
    return veri


def artis(gunler, ad, bugun, gun=7):
    """(son sayı, `gun` günlük artış ya da None): karşılaştırma en az `gun`, en çok `gun`+3 gün önceki kayıtla yapılır;
    aradaki gün sayısı farklıysa artış `gun` güne oranlanır."""
    kayit = sorted((date.fromisoformat(g), v[ad]) for g, v in gunler.items() if ad in v)
    if not kayit or (bugun - kayit[-1][0]).days > 3:
        return None, None
    son_gun, son = kayit[-1]
    eski = [(g, s) for g, s in kayit if gun <= (son_gun - g).days <= gun + 3]
    if not eski:
        return son, None
    g, s = eski[-1]
    return son, round((son - s) * gun / (son_gun - g).days)


def _isaret(n):
    return f'+{n}' if n > 0 else str(n)


def rapor_satirlari(simdi, veri=None):
    """Haftalık raporun büyüme bölümü: sayı, bu haftaki artış, geçen haftanın artışı ve bakılması gereken işaretler."""
    veri = oku() if veri is None else veri
    gunler = veri.get('gunler') or {}
    if not gunler:
        return []
    bugun = simdi.date()
    s, uyari = ['Üye ve takipçi:'], []
    for ad, yazi, birim in ADLAR:
        son, bu = artis(gunler, ad, bugun)
        if son is None:
            continue
        eskiler = {g: v for g, v in gunler.items() if date.fromisoformat(g) <= bugun - timedelta(days=7)}
        _, gecen = artis(eskiler, ad, bugun - timedelta(days=7))
        s.append(f'• {yazi}: {son} {birim}' + (f', bu hafta {_isaret(bu)}' if bu is not None else '')
                 + (f' (geçen hafta {_isaret(gecen)})' if gecen is not None else ''))
        if ad == 'telegram' and bu is not None and gecen is not None and gecen > 0 and bu < gecen / 2:
            uyari.append('Telegram kanalına gelen üye geçen haftanın yarısının altında.')
    v = veri.get('video') or {}
    h, o = v.get('hafta') or {}, v.get('onceki') or {}
    if h.get('ortanca') is not None:
        s.append(f'• YouTube videosu: ortanca {h["ortanca"]} izlenme, {h["adet"]} video'
                 + (f' (önceki hafta {o["ortanca"]})' if o.get('ortanca') is not None else ''))
        if h['zayif'] * 2 > h['adet']:
            uyari.append(f'Videoların yarısından çoğu {ZAYIF_IZLENME} izlenmenin altında: konular tekrar ediyor olabilir.')
    if 'instagram' in (veri.get('okunamayan') or []):
        uyari.append('Instagram anahtarı çalışmıyor: ölçüm, ilk yorum ve yorum yanıtı durdu. Anahtarı yenilemek gerekiyor.')
    if 'youtube' in (veri.get('okunamayan') or []):
        uyari.append('YouTube abone sayısı okunamadı.')
    return s + (['', 'Dikkat:'] + ['• ' + u for u in uyari] if uyari else [])


if __name__ == '__main__':
    from site_uret import TR
    simdi_ = datetime.now(TR)
    if sys.argv[1:] == ['topla']:
        topla(simdi_)
    elif sys.argv[1:] == ['rapor']:
        print('\n'.join(rapor_satirlari(simdi_)))
    else:
        sys.exit('Kullanım: buyume.py topla|rapor')
