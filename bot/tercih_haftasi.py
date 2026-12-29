"""Tercih haftasında reklam düzeni (15 Aralık 2026).

Telefonda ölçüldü: otomatik reklamlar ana sayfanın ilk ekranının tamamını kaplıyordu (üstte sabit 427 px, manşetin içinde 416 px);
tercih robotuna giden kutu ancak 1.300. pikselde başlıyordu. Tercih dönemi yılda iki kez, bir hafta sürer; o günlerde:
  - ana sayfada reklam betiği hiç yüklenmez,
  - tercih yolundaki sayfalarda sabit reklam üstte açılmaz, yalnız altta ince şerit kalır
    (AdSense belgesi: data-overlays="collapsed-bottom", support.google.com/adsense/answer/7478225).
Dönem bitince ilk derlemede her şey kendiliğinden eski hâline döner. Tarihler rehberler.TERCIH_DONEMLERI'nden gelir."""
import re
from datetime import date, timedelta
from pathlib import Path

ONCE_GUN = 3   # kılavuz tercihlerden birkaç gün önce yayımlanır; aramalar o gün yükselir
REKLAM_ISARET = re.compile(r'<!--reklam-->.*?<!--/reklam-->', re.S)
BETIK = re.compile(r'(<script async src="https://pagead2\.googlesyndication\.com/pagead/js/adsbygoogle\.js[^"]*" crossorigin="anonymous")(?: data-overlays="[^"]*")?(></script>)')
TERCIH_YOLU = ('puanlar', 'kpss-taban-puanlari', 'rehber/kpss-tercih',
               'rehber/kpss-nitelik-kodu-nasil-okunur', 'rehber/kpss-yerlestirme-sonuclari', 'nitelik-kodu')
KADRO_DESENI = ('kpss-*-merkezi-atama', 'kpss-*-saglik-bakanligi', 'kpss-*-saglik-bakanligi/*')   # yeni kılavuzun kadro sayfaları (acilan_kadrolar, saglik_alimi)


ANA_BASLIK = 'KPSS Tercihi: Tercih Robotu, Taban Puanları, Kamu İlanları'


def donem(simdi):
    """Bugün bir tercih döneminin (başlangıçtan ONCE_GUN gün önce – son gün) içindeyse adı ('KPSS 2026/2'), değilse None."""
    from rehberler import TERCIH_DONEMLERI
    bugun = simdi.date()
    return next((d[0].replace('-', ' ', 1) for d in TERCIH_DONEMLERI
                 if date.fromisoformat(d[2]) - timedelta(days=ONCE_GUN) <= bugun <= date.fromisoformat(d[3])), None)


def aktif(simdi):
    return donem(simdi) is not None


def ana_baslik(metin, ad):
    """Dönem içinde ana sayfanın arama başlığı dönemin adıyla başlar; bitince eski başlık döner."""
    yeni = f'{ad} Tercih: Kadrolar, Tercih Robotu, Taban Puanları' if ad else ANA_BASLIK
    return re.sub(r'<title>[^<]*</title>', lambda m: f'<title>{yeni}</title>', metin, count=1)


def ana_sayfa(metin, acik):
    """Ana sayfadaki reklam betiğini dönem içinde kaldırır, dışında geri koyar; işaret yoksa metin değişmez."""
    from site_uret import REKLAM_BETIGI
    return REKLAM_ISARET.sub(lambda m: '<!--reklam-->' + ('' if acik else REKLAM_BETIGI) + '<!--/reklam-->', metin, count=1)


def sabit_reklam_alta(metin, acik):
    return BETIK.sub(lambda m: m.group(1) + (' data-overlays="collapsed-bottom"' if acik else '') + m.group(2), metin)


def uygula(docs, simdi):
    """Derlemenin sonunda çalışır; değişen dosya sayısını döndürür."""
    docs, acik, n = Path(docs), aktif(simdi), 0
    for yol in ('',) + TERCIH_YOLU + tuple(p.relative_to(docs).as_posix() for desen in KADRO_DESENI for p in sorted(docs.glob(desen)) if p.is_dir()):
        dosya = docs / yol / 'index.html'
        if not dosya.is_file():
            continue
        eski = dosya.read_text(encoding='utf-8')
        yeni = sabit_reklam_alta(eski, acik) if yol else ana_baslik(ana_sayfa(eski, acik), donem(simdi))
        if yeni != eski:
            dosya.write_text(yeni, encoding='utf-8')
            n += 1
    return n
