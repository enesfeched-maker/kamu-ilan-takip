"""Trend taraması (16 Aralık 2026): günde iki kez insanların ne aradığına bakar ve üretime değer en çok bir konu seçer.

Ücretsiz ve yapay zekâsızdır; plan sosyal/trend-ajani.md. Kaynaklar:
  - Google ve YouTube arama önerileri (TOHUMLAR + açık ilanı olan kurumlar)
  - Google Trends Türkiye (sosyal_motor.trendler)
  - rakip YouTube kanallarının son videoları (herkese açık RSS; sosyal/rakipler.json)

Bir konu ancak üç soruya da "evet" çıkarsa seçilir:
  1. Aranması artıyor mu?   Trends'te var, son 72 saatte en az iki rakip işledi, öneri listesine yeni girdi ya da belirgin
                            yükseldi, veya ÖSYM tercih takvimi o konuyu öne çıkarıyor.
  2. Resmî verimiz var mı?  Açık ilan, tercih takvimi ya da taban puanı verisi. Ders notu, puan hesaplama vb. elenir.
  3. Son 7 günde işlemedik mi?
Öneri listesindeki sıra arama sayısı DEĞİLDİR; yalnız gün gün kendisiyle karşılaştırılır. Geçmiş GECMIS_GUN günü
doldurmadan "yeni girdi/yükseldi" denmez, çünkü ilk gün her sorgu yenidir.

Kullanım: python bot/trend_tara.py [--yaz] [--sec]     (--yaz olmadan yalnız ekrana basar)"""
import argparse
import json
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

from siniflandir import kucuk

ROOT = Path(__file__).resolve().parent.parent
DURUM_YOLU = ROOT / 'sosyal' / 'trend.json'
RAKIP_YOLU = ROOT / 'sosyal' / 'rakipler.json'
ONERI = 'https://suggestqueries.google.com/complete/search?client=firefox&hl=tr&gl=tr&ie=utf8&oe=utf8&q='
TOHUMLAR = ('kpss', 'kpss tercih', 'kpss tercih kılavuzu', 'kpss taban puanları', 'kpss puan', 'kpss ile',
            'memur alımı', 'personel alımı', 'işçi alımı', 'sözleşmeli personel alımı', 'zabıta alımı',
            'kpss şartsız alım', 'lise mezunu memur alımı', 'önlisans memur alımı')
KURUM_TOHUM = 10          # açık ilanı olan en yeni kaç kurumun adı da sorulur
GECMIS_GUN = 3            # bu kadar farklı günün taraması birikmeden "yeni/yükseldi" işareti kullanılmaz
SAKLA_GUN = 21            # bu kadar gündür görülmeyen sorgu geçmişten düşer
YUKSELME = 3              # önceki günlerin ortancasına göre en az bu kadar sıra
YENI_GUN = 2
RAKIP_SAAT, RAKIP_EN_AZ = 72, 2
TEKRAR_GUN = 7
TAKVIM_ONCE, TAKVIM_SONRA = 7, 21   # tercih başlangıcından önce / bitişinden sonra (sonuç beklentisi) kaç gün
GUCLU = {'trends': 30, 'takvim': 25, 'rakip': 20, 'yukseldi': 15, 'yeni': 12}

# Kurum adında ayırt edici olmayan sözcükler (aramada çoğu kez yazılmaz).
DOLGU = {'tc', 'işletmesi', 'başkanlığı', 'genel', 'müdürlüğü', 'rektörlüğü', 'belediye', 'belediyesi', 'büyükşehir', 've',
         'kurumu', 'bakanlığı', 'üniversitesi', 'a.ş.', 'il', 'özel', 'idaresi', 'türkiye', 'il özel'}
TUR_SOZU = ('belediye', 'üniversite', 'bakanlığı', 'özel idare', 'valili')
KISALTMA = {'sgk': 'sosyal güvenlik', 'ptt': 'posta ve telgraf', 'tcdd': 'devlet demiryolları', 'gib': 'gelir idaresi',
            'gsb': 'gençlik ve spor', 'msb': 'milli savunma', 'ogm': 'orman genel', 'dsi': 'devlet su işleri',
            'meb': 'milli eğitim', 'çşb': 'çevre şehircilik', 'tarım bakanlığı': 'tarım ve orman', 'diyanet': 'diyanet işleri',
            'ttk': 'taşkömürü', 'tpao': 'petrolleri anonim ortaklığı'}
UNVANLAR = (('zabıta', r'zab[ıi]ta'), ('itfaiye eri', r'itfaiye'), ('güvenlik görevlisi', r'güvenlik görevli|koruma ve güvenlik'),
            ('zabıt katibi', r'zab[ıi]t k[aâ]tib'), ('infaz koruma memuru', r'infaz'), ('hemşire', r'hemşire'),
            ('büro personeli', r'büro personel'), ('kaymakam adayı', r'kaymakam'), ('mühendis', r'mühendis'),
            ('tekniker', r'tekniker'), ('avukat', r'avukat'), ('şoför', r'şoför'))
# Ders, soru, deneme, hesaplama: bizde resmî verisi olmayan konular.
KONU_DISI = re.compile(r'\b(tarih (genel|konu|ders|soru)|co[ğg]rafya|matematik|vatanda[şs]l[ıi]k|t[üu]rk[çc]e|paragraf|geometri|deneme|'
                       r'soru(lar[ıi]?)?|ders|konu(lar[ıi]?)?|pdf|kitap|genel tekrar|g[üu]ncel bilgi\w*|hesapla\w*|geri say[ıi]m|robotu indir|nas[ıi]l [çc]al[ıi][şs])', re.I)
ESKI_YIL = re.compile(r'\b20(1\d|2[0-4])\b')
ALIM = re.compile(r'al[ıi]m|al[ıi]yor|alacak|atama|ilan[ıi]?\b|ba[şs]vuru')
# Bitmiş alımın sonucu, kurası ya da borsa araması açık ilana bağlanmaz.
ILAN_DEGIL = re.compile(r'sonu[çc]|\bkura|hisse|itiraz|yedek')
ALIM_SAYISI = re.compile(r'(?<![\d.,])(\d{1,3}(?:[ .]\d{3})+|\d+)\s*(bin)?\s+(?:(?!puan)[^\W\d]+\s+){0,3}?(?:personel|memur|kişi|atama|işçi|görevli|alım|kadro)')


# ---------------------------------------------------------------- konu eşleme (saf, test edilir)
def kurum_adi(ad):
    """Küçük harf, baştaki 'T.C.' atılır (kaynakta 'T.C.DEVLET' diye bitişik de geliyor)."""
    return re.sub(r'\s+', ' ', re.sub(r'^t\.\s*c\.?\s*', '', kucuk(ad).strip()))


def kurum_cekirdek(ad):
    """'SOSYAL GÜVENLİK KURUMU BAŞKANLIĞI' -> ('sosyal', 'güvenlik'); ayırt edici sözcük kalmazsa ()."""
    return tuple(s for s in re.findall(r"[a-zçğıöşüâî.]+", kurum_adi(ad)) if s not in DOLGU and len(s) > 2)


def _tur(metin):
    return next((t for t in TUR_SOZU if t in metin), None)


def ilan_bul(sorgu, acik):
    """Sorgudaki kurumun açık ilanları: kurum adının ayırt edici sözcüklerinin HEPSİ sorguda geçmeli."""
    s = kucuk(sorgu)
    for kisa, uzun in KISALTMA.items():
        if re.search(rf'\b{re.escape(kisa)}\b', s):
            s += ' ' + uzun
    sozcukler, sonuc = set(re.findall(r"[a-zçğıöşüâî.]+", s)), []
    for i in acik:
        ad = kucuk(i.get('kurum') or '')
        cekirdek = kurum_cekirdek(ad)
        if not cekirdek or not set(cekirdek) <= sozcukler:
            continue
        # "Van Belediyesi" ile "Van Yüzüncü Yıl Üniversitesi" karışmasın: sorguda kurum türü yazıyorsa aynı olmalı.
        if _tur(s) and _tur(ad) and _tur(s) != _tur(ad):
            continue
        # Tek sözcüklü çekirdek ("konya", "sağlık") ancak kurum türü de yazılıysa o kurumdur; türsüz adlar (karayolları) yeter.
        if len(cekirdek) == 1 and _tur(ad) != _tur(s):
            continue
        sonuc.append(i)
    return sonuc


def sayi_tutuyor(sorgu, ilanlar):
    """Başlıkta alım sayısı yazıyorsa ('38 000 personel') o sayı ilanlarımızdan birinde geçmeli; yoksa haber başka ilanındır."""
    sayilar = {int(re.sub(r'\D', '', a)) * (1000 if bin_ else 1) for a, bin_ in ALIM_SAYISI.findall(kucuk(sorgu))}
    sayilar -= set(range(2000, 2100))
    if not sayilar:
        return True
    return any(n in sayilar for i in ilanlar for n in map(int, re.findall(r'\d+', f"{i.get('baslik')} {i.get('kadro')}".replace('.', ''))))


def konu_bul(sorgu, acik):
    """Sorgu -> {'konu', 'ad', 'sayfa', 'veri', 'ilanlar'}; KPSS/alım dışıysa ya da veri yoksa 'veri' None."""
    s = kucuk(sorgu)
    bos = {'konu': 'disi:' + s, 'ad': sorgu, 'sayfa': None, 'veri': None, 'ilanlar': []}
    if KONU_DISI.search(s) or ESKI_YIL.search(s):
        return bos

    def k(konu, ad, sayfa, veri, ilanlar=()):
        return {'konu': konu, 'ad': ad, 'sayfa': sayfa, 'veri': veri, 'ilanlar': [i.get('id') for i in ilanlar]}
    if 'tercih' in s or ('yerleştirme' in s and 'kpss' in s):
        if 'sonuç' in s:
            return k('tercih:sonuc', 'KPSS tercih sonuçları', 'rehber/kpss-yerlestirme-sonuclari/', 'ÖSYM takvimi')
        if 'robot' in s:
            return k('tercih:robot', 'KPSS tercih robotu', 'puanlar/', 'taban puanları')
        if 'ücret' in s:
            return k('tercih:ucret', 'KPSS tercih ücreti', 'rehber/kpss-tercih/', 'ÖSYM kılavuzu')
        if 'kılavuz' in s or 'kadro' in s:
            return k('tercih:kilavuz', 'KPSS tercih kılavuzu', 'rehber/kpss-tercih/', 'ÖSYM kılavuzu')
        if 'nasıl' in s or 'dikkat' in s or 'sırala' in s:
            return k('tercih:nasil', 'KPSS tercihi nasıl yapılır', 'rehber/kpss-tercih/', 'ÖSYM kılavuzu')
        return k('tercih:zaman', 'KPSS tercihleri ne zaman', 'rehber/kpss-tercih/', 'ÖSYM takvimi')
    if ALIM.search(s) and not ILAN_DEGIL.search(s):
        eslesen = ilan_bul(sorgu, acik)
        if eslesen:
            if not sayi_tutuyor(sorgu, eslesen):
                return bos
            ad = eslesen[0]['kurum']
            return k('kurum:' + ' '.join(kurum_cekirdek(ad) + ((_tur(kucuk(ad)),) if _tur(kucuk(ad)) else ())), ad, None, f'{len(eslesen)} açık ilan', eslesen)
        for ad, desen in UNVANLAR:
            if re.search(desen, s):
                es = [i for i in acik if re.search(desen, kucuk(f"{i.get('baslik')} {i.get('kadro')}"))]
                return k('unvan:' + ad, ad + ' alımı', None, f'{len(es)} açık ilan', es) if es and sayi_tutuyor(sorgu, es) else bos
        if re.search(r'kpss\s*(şartsız|siz|şartı olmayan|olmadan)', s):
            es = [i for i in acik if i.get('kpss') == 'kpsssiz']
            return k('liste:kpss-sartsiz', 'KPSS şartsız alımlar', 'kamu-personel-alimi/kpss-sartsiz/', f'{len(es)} açık ilan', es) if es else bos
        for duzey, slug, desen in (('ortaogretim', 'lise', r'lise|ortaöğretim'), ('onlisans', 'onlisans', r'ön ?lisans'), ('lisans', 'lisans', r'\blisans')):
            if re.search(desen, s):
                es = [i for i in acik if duzey in (i.get('ogrenim') or [])]
                return k('liste:' + duzey, f'{sorgu}', f'kamu-personel-alimi/{slug}-mezunu/', f'{len(es)} açık ilan', es) if es else bos
    if 'kpss' in s and (re.search(r'taban puan|atama puan|en düşük puan', s) or re.search(r'\b[5-9]\d\s*puan', s)):
        return k('puan:taban', 'KPSS taban puanları', 'kpss-taban-puanlari/', 'taban puanları')
    if 'kpss' in s and re.search(r'ne olunur|nereler?e|hangi (kurum|meslek|bölüm)|olunacak meslek|alım yapan', s):
        return k('puan:nereye', 'KPSS ile nereye atanılır', 'nereye/', 'taban puanları')
    return bos


# ---------------------------------------------------------------- geçmiş ve yükselme (saf)
def gecmise_isle(sorgular, olcum, simdi):
    """olcum: {sorgu: en iyi sıra (1 = ilk)}. Günde iki taramanın iyi olanı kalır; eski sorgular düşer."""
    gun = simdi.date().isoformat()
    for s, sira in olcum.items():
        kayit = sorgular.setdefault(s, {'ilk': gun, 'sira': {}})
        kayit['sira'][gun] = min(sira, kayit['sira'].get(gun, 99))
    esik = (simdi.date() - timedelta(days=SAKLA_GUN)).isoformat()
    for s in list(sorgular):
        sorgular[s]['sira'] = {g: v for g, v in sorgular[s]['sira'].items() if g >= esik}
        if not sorgular[s]['sira']:
            del sorgular[s]
    return sorgular


def hareket(kayit, tarama_gunleri, simdi):
    """'yeni' | 'yukseldi' | None. Önceki tarama günleri GECMIS_GUN'den azsa hep None."""
    gun = simdi.date().isoformat()
    onceki_gunler = sorted(g for g in tarama_gunleri if g < gun)
    if len(onceki_gunler) < GECMIS_GUN or gun not in kayit['sira']:
        return None
    onceki = [v for g, v in kayit['sira'].items() if g < gun]
    if not onceki or kayit['ilk'] >= (simdi.date() - timedelta(days=YENI_GUN - 1)).isoformat():
        return 'yeni'
    return 'yukseldi' if statistics.median(onceki) - kayit['sira'][gun] >= YUKSELME else None


def takvim_isareti(konu, simdi, donemler):
    """Tercih konuları yalnız dönem yakınken; sonuç konusu dönem bitince öne çıkar."""
    if not konu.startswith('tercih:'):
        return None
    for ad, _, bas, bit in donemler:
        b1, b2 = (datetime.fromisoformat(x).date() for x in (bas, bit))
        if konu == 'tercih:sonuc':
            if b2 < simdi.date() <= b2 + timedelta(days=TAKVIM_SONRA):
                return f'{ad} sonuçları bekleniyor'
        elif b1 - timedelta(days=TAKVIM_ONCE) <= simdi.date() <= b2:
            return f'{ad} tercih dönemi'
    return None


def son_islenen(secilen, gecmis, simdi):
    """Son TEKRAR_GUN günde seçilen konular ve sosyal medyada tek başına paylaşılan ilanlar."""
    esik = (simdi - timedelta(days=TEKRAR_GUN)).isoformat()
    konular = {s['konu'] for s in secilen if s['zaman'] > esik}
    ilanlar = {i for g in gecmis if str(g.get('zaman', '')) > esik and len(g.get('ilanlar') or []) == 1 for i in g['ilanlar']}
    return konular, ilanlar


def degerlendir(sorgular, tarama_gunleri, olcum, trendler, rakip, acik, secilen, gecmis, donemler, simdi):
    """Konuları puanlar. Her konu için üç sorunun yanıtı ve gerekçesi; seçilebilir olanlar önce, güçlüden zayıfa."""
    konular, gun = {}, simdi.date().isoformat()
    for s in olcum:
        k = konu_bul(s, acik)
        o = konular.setdefault(k['konu'], dict(k, sorgular=[], isaretler={}, puan=0.0))
        o['sorgular'].append(s)
        o['puan'] += max(0, 11 - olcum[s]) / 10
        h = hareket(sorgular[s], tarama_gunleri, simdi)
        if h:
            o['isaretler'].setdefault(h, s)
    for t in trendler:
        k = konu_bul(t, acik)
        if k['veri']:
            o = konular.setdefault(k['konu'], dict(k, sorgular=[t], isaretler={}, puan=0.0))
            o['isaretler']['trends'] = t
    for konu, videolar in rakip.items():
        kanallar = {v['kanal'] for v in videolar}
        if konu in konular and len(kanallar) >= RAKIP_EN_AZ:
            konular[konu]['isaretler']['rakip'] = ', '.join(sorted(kanallar))
    eski_konu, eski_ilan = son_islenen(secilen, gecmis, simdi)
    sonuc = []
    for o in konular.values():
        if not o['veri']:
            continue
        t = takvim_isareti(o['konu'], simdi, donemler)
        if t:
            o['isaretler']['takvim'] = t
        o['puan'] = round(o['puan'] + sum(GUCLU[i] for i in o['isaretler']), 1)
        o['sorgular'] = sorted(o['sorgular'], key=lambda s: olcum.get(s, 99))[:6]
        o['tekrar'] = o['konu'] in eski_konu or bool(o['ilanlar'] and o['konu'].startswith('kurum:') and set(o['ilanlar']) <= eski_ilan)
        o['uygun'] = bool(o['isaretler']) and not o['tekrar']
        sonuc.append(o)
    return sorted(sonuc, key=lambda o: (not o['uygun'], -o['puan'], o['konu']))


def sec(adaylar, secilen, simdi, istek=None):
    """(konu, istek). Günde en çok bir konu; bugün seçildiyse (None, None).
    `istek` verilirse konunun metni girecek sayfası ve kanıtı da olmalı; olmayan konu atlanır, sıradakine bakılır."""
    if any(s['zaman'][:10] == simdi.date().isoformat() for s in secilen):
        return None, None
    for a in adaylar:
        if a['uygun']:
            i = istek(a) if istek else None
            if i or not istek:
                return a, i
    return None, None


# ---------------------------------------------------------------- ağ
def _indir(url, zaman_asimi=15):
    istek = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(istek, timeout=zaman_asimi) as r:
        return r.read()


def oneriler(tohum, youtube=False, indir=_indir):
    return json.loads(indir(ONERI + urllib.parse.quote(tohum) + ('&ds=yt' if youtube else '')).decode('utf-8'))[1]


def kurum_tohumlari(acik):
    """En son görülen açık ilanların kurumları: 'karşıyaka belediyesi personel alımı'."""
    sonuc = []
    for i in sorted(acik, key=lambda i: i.get('ilk_gorulme') or '', reverse=True):
        ad = re.sub(r'\b(başkanlığı|rektörlüğü)(?=\s|$)', '', kurum_adi(i.get('kurum') or '')).strip()
        ad = re.sub(r'\s+', ' ', ad)
        if ad and ad + ' personel alımı' not in sonuc:
            sonuc.append(ad + ' personel alımı')
    return sonuc[:KURUM_TOHUM]


def ara(tohumlar, indir=_indir, bekle=0.4):
    """{sorgu: en iyi sıra}; okunamayan istek sayılır, tarama durmaz."""
    olcum, hata = {}, 0
    for t in tohumlar:
        for yt in (False, True):
            try:
                liste = oneriler(t, yt, indir)
            except Exception as h:
                hata += 1
                print(f'Öneri okunamadı ({t}, {"YouTube" if yt else "Google"}): {str(h)[:80]}', file=sys.stderr)
                continue
            for n, s in enumerate(liste, 1):
                s = re.sub(r'\s+', ' ', kucuk(s)).strip()
                olcum[s] = min(n, olcum.get(s, 99))
            time.sleep(bekle)
    return olcum, hata


def rakip_videolari(acik, simdi, yol=RAKIP_YOLU, indir=_indir):
    """Son RAKIP_SAAT saatte rakip YouTube kanallarının işlediği konular: {konu: [{kanal, baslik, adres}]}."""
    ad_alani = {'a': 'http://www.w3.org/2005/Atom'}
    konular, hata = {}, 0
    for r in json.loads(Path(yol).read_text(encoding='utf-8'))['hesaplar']:
        if not r['kaynak'].startswith('UC'):
            continue
        try:
            kok = ElementTree.fromstring(indir('https://www.youtube.com/feeds/videos.xml?channel_id=' + r['kaynak']))
        except Exception as h:
            hata += 1
            print(f"Rakip okunamadı ({r['ad']}): {str(h)[:80]}", file=sys.stderr)
            continue
        for e in kok.findall('a:entry', ad_alani):
            zaman = datetime.fromisoformat(e.findtext('a:published', '', ad_alani).replace('Z', '+00:00'))
            if simdi - zaman > timedelta(hours=RAKIP_SAAT):
                continue
            baslik = e.findtext('a:title', '', ad_alani)
            k = konu_bul(baslik, acik)
            if k['veri']:
                konular.setdefault(k['konu'], []).append({'kanal': r['ad'], 'baslik': baslik[:120], 'adres': e.find('a:link', ad_alani).get('href')})
    return konular, hata


# ---------------------------------------------------------------- çalıştırma
def durum_oku(yol=DURUM_YOLU):
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {'taramalar': [], 'sorgular': {}, 'secilen': []}
    # Bozuk dosya sessizce sıfırlanmaz: geçmiş kaybolursa aynı konu yeniden seçilir.


def calistir(durum, acik, gecmis, donemler, simdi, indir=_indir, trend_oku=None, rakip_yolu=RAKIP_YOLU, bekle=0.4, kaydet=False, istek=None):
    """(durum, seçim, içerik isteği). kaydet=False: konu yalnız önerilir; seçim ancak --sec ile geçmişe yazılır."""
    from sosyal_motor import ilgili_trendler, trendler
    tohumlar = list(TOHUMLAR) + kurum_tohumlari(acik)
    olcum, hata = ara(tohumlar, indir, bekle)
    if not olcum:
        raise SystemExit('Hiçbir arama önerisi okunamadı; tarama geçersiz, hiçbir şey yazılmadı.')
    tl = ilgili_trendler((trend_oku or trendler)())
    rakip, rakip_hata = rakip_videolari(acik, simdi, rakip_yolu, indir)
    gun = simdi.date().isoformat()
    durum['taramalar'] = sorted(set(durum['taramalar']) | {gun})[-SAKLA_GUN:]
    gecmise_isle(durum['sorgular'], olcum, simdi)
    adaylar = degerlendir(durum['sorgular'], durum['taramalar'], olcum, tl, rakip, acik, durum['secilen'], gecmis, donemler, simdi)
    secim, istenen = sec(adaylar, durum['secilen'], simdi, istek)
    if secim and kaydet:
        durum['secilen'] = (durum['secilen'] + [{'zaman': simdi.isoformat(timespec='seconds'),
                                                 **{a: secim[a] for a in ('konu', 'ad', 'sayfa', 'veri', 'ilanlar', 'sorgular', 'isaretler')}}])[-60:]
    durum['son'] = {'zaman': simdi.isoformat(timespec='seconds'), 'sorgu': len(olcum), 'okunamayan': hata + rakip_hata,
                    'trends': tl[:10], 'secim': secim['konu'] if secim else None,
                    'adaylar': [{a: o[a] for a in ('konu', 'ad', 'sayfa', 'veri', 'puan', 'isaretler', 'uygun', 'tekrar', 'sorgular')} for o in adaylar[:12]]}
    return durum, secim, istenen


ISARET_ADI = {'trends': "Google Trends'te", 'takvim': 'Takvim', 'rakip': 'Rakipler', 'yukseldi': 'Yükseldi', 'yeni': 'Yeni arama'}


def ozet(durum):
    """Actions özeti ve ekran için kısa liste (Markdown)."""
    s = durum['son']
    satir = [f"## Trend taraması {s['zaman'][:16].replace('T', ' ')}", '',
             f"{s['sorgu']} arama okundu, {s['okunamayan']} istek okunamadı. Seçilen konu: **{s['secim'] or 'yok'}**", '',
             '| Konu | Veri | Neden şimdi | Durum |', '|---|---|---|---|']
    for a in s['adaylar']:
        neden = '; '.join(f'{ISARET_ADI[i]}: {v}' for i, v in a['isaretler'].items()) or 'artış işareti yok'
        satir.append(f"| {a['ad']} | {a['veri']} | {neden} | {'uygun' if a['uygun'] else 'son 7 günde işlendi' if a['tekrar'] else 'bekliyor'} |")
    return '\n'.join(satir)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--yaz', action='store_true', help='sosyal/trend.json dosyasını günceller')
    p.add_argument('--sec', action='store_true', help='seçilen konuyu işlendi sayar; --yaz ile içerik isteğini de yazar (Claude rutini uyanır)')
    a = p.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    import sosyal_motor as m
    from rehberler import TERCIH_DONEMLERI
    simdi = datetime.now(m.TR)
    acik = m.acik_ilanlar(m.ilanlari_yukle(), simdi)
    import trend_icerik as ti
    durum, _, istek = calistir(durum_oku(), acik, m.gecmis_oku(), TERCIH_DONEMLERI, simdi, kaydet=a.sec,
                               istek=(lambda aday: ti.istek_kur(aday, acik, simdi)) if a.sec else None)
    print(ozet(durum))
    if a.yaz:
        DURUM_YOLU.write_text(json.dumps(durum, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        if istek:
            ti.ISTEK.write_text(json.dumps(istek, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
