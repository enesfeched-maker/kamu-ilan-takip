"""Tercih bittikten sonraki dönem: 'sonuçlar ne zaman?' sayfası ve ana sayfadaki kutunun durumu (15 Aralık 2026).

Sonuç tarihi tahmin edilmez: ÖSYM açıklamadıysa 'duyurulmadı' yazılır, yalnız geçmiş dönemlerin gerçek tarihleri verilir.
Durum üç veriden çıkar: rehberler.TERCIH_DONEMLERI (takvim), bot/sonuc_tarihleri.json (açıklanan sonuç; bot/yeni_donem.py yazar),
docs/puanlar/lisans.json (dönemin taban puanları yüklendi mi)."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

SLUG = 'kpss-yerlestirme-sonuclari'
KUTU_GUN = 45        # tercih bitiminden bu kadar gün sonra ana sayfa kutusu kalkar …
SONUC_GUN = 30       # … ama sonuç açıklandıysa en az bu kadar gün kalır
TARIH_DOSYASI = Path(__file__).resolve().parent / 'sonuc_tarihleri.json'


def gecmis():
    """Açıklanan dönemler, en yeni önce: [{'donem','bas','son','sonuc','tercih','kontenjan','yerlesen','kaynak'}]."""
    try:
        v = json.loads(TARIH_DOSYASI.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return sorted(v, key=lambda d: d['son'], reverse=True)


def _kod(donem):
    """'KPSS-2026/2' -> '2026-2' (puan dosyasındaki dönem adı)"""
    return donem.split('-', 1)[1].replace('/', '-')


def puan_var(docs, donem):
    if docs is None:
        return False
    try:
        return f'"{_kod(donem)}":[' in (Path(docs) / 'puanlar' / 'lisans.json').read_text(encoding='utf-8').replace('": [', '":[')
    except OSError:
        return False


def durum(simdi, docs=None):
    """('bekleniyor' | 'aciklandi' | 'puanlar' | None, dönem): tercihi biten son dönem için."""
    import rehberler
    d_durum, d = rehberler.tercih_donemi(simdi)
    if d_durum != 'bitti':
        return None, None
    bugun = simdi.date()
    sonuc = next((g for g in gecmis() if g['donem'] == d[0]), None)
    bitis = date.fromisoformat(d[3]) + timedelta(days=KUTU_GUN)
    if sonuc:
        bitis = max(bitis, date.fromisoformat(sonuc['sonuc']) + timedelta(days=SONUC_GUN))
    if bugun > bitis:
        return None, None
    if puan_var(docs, d[0]):
        return 'puanlar', d
    return ('aciklandi' if sonuc else 'bekleniyor'), d


def ilgili_donem(simdi):
    """Sayfanın anlattığı dönem adı: yaklaşan, süren ya da son biten ('2026/2')."""
    import rehberler
    _, d = rehberler.tercih_donemi(simdi)
    if d:
        return d[0].split('-', 1)[1]
    g = gecmis()
    return g[0]['donem'].split('-', 1)[1] if g else str(simdi.year)


def _gun(g):
    return (date.fromisoformat(g['sonuc']) - date.fromisoformat(g['son'])).days


def _gecen():
    g = gecmis()
    if not g:
        return ''
    from rehberler import _tarih
    return ' '.join(f'{x["donem"]} sonuçları tercihler bittikten {_gun(x)} gün sonra, {_tarih(x["sonuc"])} günü açıklandı.' for x in g[:2])


def cevaplar(simdi):
    import rehberler
    from rehberler import _tarih
    ad = 'KPSS ' + ilgili_donem(simdi)
    d_durum, d = rehberler.tercih_donemi(simdi)
    sonuc = next((g for g in gecmis() if d and g['donem'] == d[0]), None)
    if sonuc:
        ilk = f'{ad} yerleştirme sonuçları {_tarih(sonuc["sonuc"])} günü açıklandı. Sonucunu sonuc.osym.gov.tr adresinden öğrenebilirsin.'
    elif d:
        fiil = 'bitti' if d_durum == 'bitti' else 'bitecek'
        ilk = f'ÖSYM sonuç tarihini henüz duyurmadı. Tercihler {_tarih(d[3])} günü {fiil}. Önceki dönemlere bakarsak: {_gecen()}'
    else:
        ilk = _gecen()
    return [
        (f'{ad} tercih sonuçları ne zaman açıklanacak?' if not sonuc else f'{ad} tercih sonuçları açıklandı mı?', ilk.strip()),
        ('KPSS yerleştirme sonucu nereden öğrenilir?',
         'Yalnız ÖSYM’den: sonuc.osym.gov.tr adresine T.C. kimlik numaran ve ÖSYM aday şifrenle girersin. Sonuç belgesi postayla gönderilmez.'),
        ('Yerleştim, şimdi ne yapmalıyım?',
         'Atanmak için doğrudan yerleştiğin kuruma başvurursun. Hangi evrakın hangi tarihe kadar nereye teslim edileceğini kurum belirler; '
         'kurumun internet sitesindeki duyuruyu ilk günden izle.'),
        ('Yerleştirme sonucuna nasıl itiraz edilir?',
         'ÖSYM’nin tercih kılavuzuna göre sonuçların açıklanmasından itibaren en geç 10 gün içinde Genel Amaçlı Dilekçe ile ÖSYM’ye başvurulur. '
         'Dava açma süresi de 10 gündür ve itiraz bu süreyi durdurmaz.'),
    ]


def bolum(esc):
    """Geçmiş dönemler tablosu: tercih tarihi, sonuç tarihi ve ÖSYM'nin sayısal bilgileri."""
    from puan_sayfalari import _tablo, tam
    from rehberler import _tarih
    from statik_icerik import _aralik
    g = gecmis()
    if not g:
        return ''
    satir = [[esc(x['donem']), esc(f'{_aralik(x["bas"], x["son"])} {x["son"][:4]}'), esc(f'{_tarih(x["sonuc"])} ({_gun(x)} gün sonra)'),
              tam(x['tercih']), tam(x['kontenjan']), tam(x['yerlesen'])] for x in g]
    cum = f'{g[0]["donem"]} yerleştirmesinde {tam(g[0]["tercih"])} aday tercih yaptı, {tam(g[0]["yerlesen"])} aday yerleşti.'
    return ('<section class="bolum"><h2>Önceki dönemlerde sonuçlar ne zaman açıklandı?</h2>'
            + _tablo(['Dönem', 'Tercih tarihleri', 'Sonuç', 'Tercih yapan', 'Kontenjan', 'Yerleşen'], satir)
            + f'<p>{esc(cum)} Her dönemin kadro sayısı ve tercih yapan aday sayısı değiştiği için süre de değişir.</p>'
            '<p class="kp-note">Kaynak: ÖSYM sonuç duyuruları ve yerleştirme sonuçlarına ilişkin sayısal bilgiler.</p></section>')
