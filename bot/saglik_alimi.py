"""Sağlık Bakanlığı KPSS alımı sayfaları (docs/kpss-<dönem>-saglik-bakanligi/): kadro arama, başvuru şartları, nitelik kodları ve meslek meslek sayfalar.

Veri: docs/puanlar/saglik-<dönem>.json (bot/saglik_ayikla.py ve bot/saglik_taban.py, ÖSYM PDF'lerinden üretir). Sayılar bu dosyadan hesaplanır;
şart cevapları kılavuzun metninden yazıldı, dayandığı madde BILGI ve sart_bolumleri içindedir. Tercih günleri rehberler.TERCIH_DONEMLERI'nden gelir.
Merkezi atama kılavuzundan (acilan-*.json) ayrı tutulur: tabloları, şartları ve atama usulü farklıdır.
Yeni Sağlık Bakanlığı dönemi: iki ayıklama betiği çalıştırılır, BILGI'ye kılavuzdan satır eklenir."""
import json
import re
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import acilan_kadrolar as ak
import alim_sayfalari as al
import analiz_sayfalari as an
import puan_sayfalari as ps
from puan_sayfalari import esc, tam, donem_yaz, _crumbs, _tablo

DUZEYLER = ak.DUZEYLER
MEZUN = {'lisans': 'lisans', 'onlisans': 'önlisans', 'ortaogretim': 'lise'}
SART, NITELIK = 'basvuru-sartlari', 'nitelik-kodlari'
HASTANE_N = 20
KAYNAK = 'Kaynak: ÖSYM KPSS-{d} Sağlık Bakanlığı tercih kılavuzu. Geçmiş puanlar: ÖSYM KPSS-{o} en küçük ve en büyük puanlar.'

# Kılavuzdan elle yazılan, tablolarda bulunmayan bilgiler. onceki: ÖSYM sayısal bilgileri (tercih yapan aday) ve sonuç duyurusu.
BILGI = {
    '2026-3': {
        'ucret': 170, 'odeme': '2027-01-08', 'yas': '29 Aralık 1961', 'fesih': '7 Ocak 2026', 'yil': 2026, 'onceki_yil': 2024,
        'onceki': {'son': '6 Ekim 2025', 'sonuc': '14 Ekim 2025', 'gun': 8, 'tercih': {'lisans': 85600, 'onlisans': 134721, 'ortaogretim': 21065}},
    },
}

# (adres, düzey, ünvanlar, ad). Sayfası olan meslekler: 40 ve üstü kişi alınanlar; diğerleri ana sayfadaki tabloda ve arama aracındadır.
MESLEKLER = (
    ('hemsire', 'lisans', ('HEMŞİRE',), 'Hemşire'),
    ('ebe', 'lisans', ('EBE',), 'Ebe'),
    ('buro-personeli', 'lisans', ('BÜRO PERSONELİ',), 'Büro Personeli'),
    ('fizyoterapist', 'lisans', ('FİZYOTERAPİST',), 'Fizyoterapist'),
    ('psikolog', 'lisans', ('KLİNİK PSİKOLOG', 'PSİKOLOG'), 'Psikolog'),
    ('diyetisyen', 'lisans', ('DİYETİSYEN',), 'Diyetisyen'),
    ('sosyal-calismaci', 'lisans', ('SOSYAL ÇALIŞMACI',), 'Sosyal Çalışmacı'),
    ('cocuk-gelisimci', 'lisans', ('ÇOCUK GELİŞİMCİSİ',), 'Çocuk Gelişimci'),
    ('muhendis', 'lisans', ('MÜHENDİS',), 'Mühendis'),
    ('dil-ve-konusma-terapisti', 'lisans', ('DİL VE KONUŞMA TERAPİSTİ',), 'Dil ve Konuşma Terapisti'),
    ('perfuzyonist', 'lisans', ('PERFÜZYONİST',), 'Perfüzyonist'),
    ('odyolog', 'lisans', ('ODYOLOG',), 'Odyolog'),
    ('tibbi-sekreter', 'onlisans', ('SAĞLIK TEKNİKERİ (TIBBİ SEKRETER)',), 'Tıbbi Sekreter'),
    ('paramedik', 'onlisans', ('SAĞLIK TEKNİKERİ (İLK VE ACİL YARDIM)',), 'Paramedik'),
    ('radyoloji-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (RÖNTGEN)',), 'Radyoloji Teknikeri'),
    ('laboratuvar-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (LABORATUVAR)',), 'Laboratuvar Teknikeri'),
    ('agiz-ve-dis-sagligi-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (AĞIZ DİŞ SAĞLIĞI)',), 'Ağız ve Diş Sağlığı Teknikeri'),
    ('anestezi-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (ANESTEZİ)',), 'Anestezi Teknikeri'),
    ('diyaliz-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (DİYALİZ)',), 'Diyaliz Teknikeri'),
    ('tekniker', 'onlisans', ('TEKNİKER',), 'Tekniker'),
    ('eczane-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (ECZANE)',), 'Eczane Teknikeri'),
    ('cevre-sagligi-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (ÇEVRE SAĞLIĞI)',), 'Çevre Sağlığı Teknikeri'),
    ('fizyoterapi-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (FİZİK TEDAVİ)',), 'Fizyoterapi Teknikeri'),
    ('elektronorofizyoloji-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (ELEKTRONÖROFİZYOLOJİ)',), 'Elektronörofizyoloji Teknikeri'),
    ('patoloji-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (PATOLOJİK ANATOMİ)',), 'Patoloji Teknikeri'),
    ('odyometri-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (ODYOMETRİ)',), 'Odyometri Teknikeri'),
    ('ortopedi-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (ORTOPEDİ)',), 'Ortopedi Teknikeri'),
    ('evde-hasta-bakimi-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (EVDE BAKIM)',), 'Evde Hasta Bakımı Teknikeri'),
    ('yasli-bakim-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (YAŞLI BAKIM)',), 'Yaşlı Bakım Teknikeri'),
    ('nukleer-tip-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (NÜKLEER TIP)',), 'Nükleer Tıp Teknikeri'),
    ('ameliyathane-teknikeri', 'onlisans', ('SAĞLIK TEKNİKERİ (AMELİYAT)',), 'Ameliyathane Teknikeri'),
    ('lise-mezunu-hemsire', 'ortaogretim', ('HEMŞİRE',), 'Lise Mezunu Hemşire'),
    ('teknisyen', 'ortaogretim', ('TEKNİSYEN',), 'Teknisyen'),
    ('acil-tip-teknisyeni', 'ortaogretim', ('SAĞLIK TEKNİSYENİ (İLK VE ACİL YARDIM)',), 'Acil Tıp Teknisyeni (ATT)'),
)


# ------------------------------------------------------------------ veri
def klasor(donem):
    return f'kpss-{donem}-saglik-bakanligi'


def dosyalar(docs):
    return sorted(f for f in (Path(docs) / 'puanlar').glob('saglik-*.json') if f.stem[len('saglik-'):] in BILGI)


def son_donem(docs):
    """Verisi olan en yeni Sağlık Bakanlığı dönemi ('2026-3') ya da None."""
    l = [f.stem[len('saglik-'):] for f in dosyalar(docs)]
    return max(l) if l else None


def oku(docs, donem=None):
    donem = donem or son_donem(docs)
    return json.loads((Path(docs) / 'puanlar' / f'saglik-{donem}.json').read_text(encoding='utf-8')) if donem else None


def toplam(veri, duzey=None):
    return sum(ak.kisi(veri['kadrolar'][x]) for x, _, _ in DUZEYLER if duzey in (None, x))


def taban_kayitlari(veri, duzey, unvanlar=None, kodlar=None):
    """Önceki dönemin ünvan+kod kayıtları: [(ünvan, kodlar, kayıt)]"""
    l = []
    for anahtar, v in (veri.get('taban') or {}).get(duzey, {}).items():
        u, _, k = anahtar.partition('|')
        k = tuple(k.split('+'))
        if (unvanlar is None or u in unvanlar) and (kodlar is None or set(k) == set(kodlar)):
            l.append((u, k, v))
    return l


def taban_ozeti(kayitlar):
    """{'n','p','b','il': {il: (en küçük puan, kişi)}} birleşik özet ya da None."""
    kayitlar = [v for _, _, v in kayitlar if v['p'] is not None]
    if not kayitlar:
        return None
    il = {}
    for v in kayitlar:
        for ad, (p, n) in v['il'].items():
            e = il.get(ad, (999, 0))
            il[ad] = (min(p, e[0]), n + e[1])
    return {'n': sum(v['n'] for v in kayitlar), 'p': min(v['p'] for v in kayitlar), 'b': max(v['b'] for v in kayitlar), 'il': il}


def kadrolar(veri, duzey, unvanlar):
    return [k for k in veri['kadrolar'][duzey] if k['u'] in unvanlar]


def kod_gruplari(satirlar):
    """[(ünvan, kodlar, kişi)] çoktan aza."""
    g = defaultdict(int)
    for k in satirlar:
        g[(k['u'], tuple(k['o']))] += k['n']
    return sorted(((u, o, n) for (u, o), n in g.items()), key=lambda x: -x[2])


def _ad(unvan):
    """'SAĞLIK TEKNİKERİ (AĞIZ DİŞ SAĞLIĞI)' -> 'Sağlık Teknikeri (Ağız Diş Sağlığı)'"""
    return re.sub(r'(?<=\()[a-zçğıöşü]', lambda m: {'i': 'İ', 'ı': 'I'}.get(m.group(), m.group().upper()), ps.baslik_hali(unvan))


def _kucuk_ad(ad):
    return ps._kucuk(ad).replace('(att)', '(ATT)')


def _il(ham, kok):
    return 'Merkez teşkilatı' if ham == 'MERKEZ' else ps.il_baglantisi(ham, kok)


def _bolumler(metin):
    """Nitelik metninin bölüm kısmı: 'Psikoloji lisans programından mezun olmak.' -> 'Psikoloji'"""
    m = re.match(r'(.*?) (?:lisans|önlisans) program', metin)
    if m:
        return m.group(1)
    m = re.sub(r'^Ortaöğretim Kurumlarının | (?:birinden )?mezun olmak\.$', '', metin)
    return re.sub(r'(Dal(?:lar)?ı)n(?:dan|ın)\b', r'\1', m)


def _tb(k):
    return ps._p(k['tb'][1]) if k.get('tb') else '—'


# ------------------------------------------------------------------ ortak parçalar
class Baglam:
    """Bir dönemin sayfalarında ortak kullanılan bilgiler."""

    def __init__(self, base, veri, simdi):
        from rehberler import _tarih
        self.base, self.veri, self.simdi, self.donem = base, veri, simdi, veri['donem']
        self.ad, self.bilgi, self.klasor = donem_yaz(self.donem), BILGI[self.donem], klasor(self.donem)
        self.onceki = donem_yaz(veri['taban']['donem'])
        self.durum, self.kayit = ak.donem_bilgisi(self.donem, simdi)
        self.son, self.odeme = _tarih(self.kayit[3]), _tarih(self.bilgi['odeme'])
        self.bitti = self.durum == 'bitti'
        self.sayfalar = {m[0]: m for m in MESLEKLER if kadrolar(veri, m[1], m[2])}

    def meslek_adresi(self, duzey, unvan):
        return next((m[0] for m in self.sayfalar.values() if m[1] == duzey and unvan in m[2]), None)

    def son_cumle(self):
        return f'Tercihler {self.son} günü bitti.' if self.bitti else f'Tercihlerin son günü {self.son}, saat 23.59.'

    def not_satiri(self):
        return (f'<p class="kp-note">{esc(KAYNAK.format(d=self.ad, o=self.onceki))} Hazırlayan: KPSS Tercihi Editörlüğü. '
                f'Güncelleme: {esc(an._tarih_yazi(self.simdi.date()))}</p>')

    def html(self, yol, baslik, aciklama, h1, giris, govde, js=False):
        kok = '../../' if yol else '../'
        ana = f'KPSS {self.ad} Sağlık Bakanlığı'
        kirinti = [('Ana sayfa', self.base), (ana, f'{self.base}{self.klasor}/')] + ([(h1, f'{self.base}{self.klasor}/{yol}')] if yol else [])
        gorunen = [(ana, '../'), (h1, None)] if yol else [(ana, None)]
        betik = (f'<script src="{kok}puanlar/bolum-kutusu.js?v={ak.KUTU_SURUM}" defer></script><script src="{kok}puanlar/acilan.js?v={ak.JS_SURUM}" defer></script>'
                 if js else '')
        icerik = ((f'<link rel="stylesheet" href="{kok}puanlar/puanlar.css?v={ak.CSS_SURUM}">' if js else '')
                  + al.hero(_crumbs(kok, gorunen), ana, h1, giris)
                  + f'<main id="icerik" class="wrap kp-main">{govde}{self.not_satiri()}</main>{betik}')
        return al.sayfa(self.base, self.klasor, yol, baslik, aciklama, kirinti, icerik)


def _sigan(*adaylar):
    """Arama başlığı sınırına sığan ilk aday."""
    import site_uret as su
    return next((b for b in adaylar if len(b) <= su.TITLE_SINIRI), adaylar[-1])


def taban_cumlesi(b, oz, ad):
    """Geçmiş puanın ne olduğu ve neden bu dönemle birebir aynı olmayacağı."""
    iller = [i for i, (p, _) in oz['il'].items() if p == oz['p']]
    yer = f', {ps._duzgun(iller[0])}' if len(iller) == 1 and iller[0] != 'MERKEZ' else ''
    return (f'KPSS {b.onceki} yerleştirmesinde {ad} için en düşük puan {ps._p(oz["p"])}{yer}; en yüksek {ps._p(oz["b"])}. O dönem {b.bilgi["onceki_yil"]} KPSS puanı kullanıldı ve '
            f'{tam(oz["n"])} kişi alındı.')


# ------------------------------------------------------------------ ana sayfa
def ana_sorular(b):
    v, o = b.veri, b.bilgi['onceki']
    t = {x: toplam(v, x) for x, _, _ in DUZEYLER}
    return [
        (f'KPSS {b.ad} tercihleri ne zaman bitiyor?',
         f'Tercihler {b.son} günü ' + ('bitti.' if b.bitti else 'saat 23.59’da biter. ÖSYM kılavuzu sürenin uzatılmayacağını yazar.')),
        (f'KPSS {b.ad} tercih ücreti ne kadar, son ödeme günü ne zaman?',
         f'{b.bilgi["ucret"]} TL. Son ödeme günü {b.odeme}: bankada mesai bitimine, kartla ÖSYM’nin sitesinde 23.59’a kadar. Ödenmezse tercihlerin silinir.'),
        ('Sağlık Bakanlığı kaç personel alacak?',
         f'Toplam {tam(toplam(v))} kişi: lisans {tam(t["lisans"])}, önlisans {tam(t["onlisans"])}, ortaöğretim {tam(t["ortaogretim"])}.'),
        ('Hangi KPSS puanı geçerli?',
         f'Yalnız {b.bilgi["yil"]} KPSS. Lisans mezunları P3, önlisans mezunları P93, lise mezunları P94 puanıyla tercih yapar.'),
        ('Alımlar kadrolu mu, sözleşmeli mi?',
         'Sözleşmeli. Hemşire, ebe ve sağlık teknikeri gibi sağlık personeli 663 sayılı KHK’nın 45/A maddesi ve 657 sayılı Kanunun 4/B maddesiyle; büro personeli, tekniker, '
         'teknisyen, mühendis ve mimar 4/B ile çalışır.'),
        (f'KPSS {b.ad} sonuçları ne zaman açıklanacak?',
         f'Kılavuzda sonuç tarihi yazmıyor. Önceki Sağlık Bakanlığı yerleştirmesinde ({b.onceki}) tercihler {o["son"]} günü bitti, sonuçlar {o["gun"]} gün sonra, '
         f'{o["sonuc"]} günü açıklandı.'),
    ]


def ana_sayfa(b):
    v, kok = b.veri, '../'
    n, t = toplam(v), {x: toplam(v, x) for x, _, _ in DUZEYLER}
    onc = {x: taban_ozeti(taban_kayitlari(v, x)) for x, _, _ in DUZEYLER}
    govde = ak.arac(v, kok, 'saglik', 'ör. hemşire', 'ör. hemşirelik')
    baglar = [(SART, 'Başvuru şartları ve kimler atanamaz?'), (NITELIK, 'Nitelik kodları')]
    govde += '<p>' + ' · '.join(f'<a href="{y}/">{esc(a)} →</a>' for y, a in baglar) + '</p>'
    govde += ps._soru_bolumu(ana_sorular(b))
    for x, ad, _ in DUZEYLER:
        satir = []
        for u, k in ak.topla(v['kadrolar'][x], 'u'):
            adres, oz = b.meslek_adresi(x, u), taban_ozeti(taban_kayitlari(v, x, (u,)))
            g = esc(_ad(u))
            if adres:   # aranan ad önde ('Paramedik'), kılavuzdaki ünvan altında
                m = b.sayfalar[adres]
                g = f'<a href="{adres}/">{esc(m[3])}</a><small>{g}</small>' if m[3] != _ad(u) and len(m[2]) == 1 else f'<a href="{adres}/">{g}</a>'
            satir.append([g, tam(k), tam(oz['n']) if oz else '—', ps._p(oz['p']) if oz else '—'])
        govde += al.bolum(f'{ad} kadroları: {tam(t[x])} kişi', _tablo(['Kadro (ünvan)', f'{b.ad} kişi', f'{b.onceki} kişi', f'{b.onceki} en düşük puan'], satir))
    tercih = b.bilgi['onceki']['tercih']
    satir = [[ad, tam(t[x]), tam(onc[x]['n']), tam(tercih[x]), ps.sayi(tercih[x] / onc[x]['n'], 1)] for x, ad, _ in DUZEYLER]
    satir.append(['Toplam', tam(n), tam(sum(o['n'] for o in onc.values())), tam(sum(tercih.values())), ps.sayi(sum(tercih.values()) / sum(o['n'] for o in onc.values()), 1)])
    govde += al.bolum(f'{b.onceki} ile karşılaştırma', _tablo(['Mezuniyet', f'{b.ad} kişi', f'{b.onceki} kişi', f'{b.onceki} tercih yapan', f'{b.onceki} kişi başına aday'], satir)
                      + f'<p>{b.onceki} yerleştirmesinde kadroların hepsi doldu.</p>')
    il = {x: dict(ak.topla(v['kadrolar'][x], 'il')) for x, _, _ in DUZEYLER}
    hepsi = ak.topla([k for x, _, _ in DUZEYLER for k in v['kadrolar'][x]], 'il')
    govde += al.bolum('İl il kadro sayısı', _tablo(['İl', 'Toplam', 'Lisans', 'Önlisans', 'Ortaöğretim'],
                      [[_il(i, kok), tam(k)] + [tam(il[x].get(i, 0)) for x, _, _ in DUZEYLER] for i, k in hepsi]))
    acilacak = [m for m in v['not'] if 'açılış işlemleri tamamlanıncaya' in m]
    if acilacak:
        satir = []
        for m in acilacak:
            ku = re.search(r'atamaları, (.*?) açılış', m).group(1)
            satir.append([esc(ku), tam(_not_kisi(v, m))])
        govde += al.bolum('Yeni açılacak hastanelere yapılan alım', '<p>Bu kadrolara yerleşenler, tesis açılana kadar listede yazan hastaneye atanır. Açılınca ataması yeni tesise yapılır.</p>'
                          + _tablo(['Yeni tesis', 'Kişi'], sorted(satir, key=lambda s: -int(s[1].replace('.', '')))))
    govde += al.bolum('Tercih yapmadan önce', f'<p><a href="{kok}rehber/kpss-tercih/">KPSS tercihi nasıl yapılır?</a> · '
                      f'<a href="{kok}rehber/sozlesmeli-personel-4b/">4/B sözleşmeli personel nedir?</a> · <a href="{kok}nitelik-kodu/">Bütün KPSS nitelik kodları</a></p>')
    baslik = _sigan(f'Sağlık Bakanlığı {tam(n)} Personel Alımı: KPSS {b.ad} Kadroları')
    aciklama = (f'KPSS {b.ad} tercih robotu: hemşire, ebe, tıbbi sekreter, paramedik ve diğer kadrolar il il, toplam {tam(n)} kişi. {b.onceki} taban puanları ve şartlar.')
    giris = b.son_cumle() + ' Puanını ve bölümünü yaz, sana açık hastane kadrolarını geçmiş taban puanıyla gör.'
    return b.html('', baslik, aciklama, f'Sağlık Bakanlığı {tam(n)} Personel Alımı: KPSS {b.ad} Tercih Robotu', giris, govde, js=True)


def _not_kisi(veri, metin):
    i = veri['not'].index(metin)
    return sum(k['n'] for x, _, _ in DUZEYLER for k in veri['kadrolar'][x] if k.get('a') == i)


# ------------------------------------------------------------------ meslek sayfaları
OZEL = {
    'paramedik': [('Paramedikler ambulans şoförlüğü yapacak mı?',
                   'Evet. Kılavuz, bu kadroya başvuranların ambulans sürücüsü olarak da görev yapacağını yazar.'),
                  ('Paramedik kadrosunda ehliyet şartı var mı?',
                   'Kadro tablosunda ehliyet için ayrı bir nitelik kodu yok. Yine de ambulans kullanacağın yazdığı için ehliyetin yoksa tercihten önce Sağlık Bakanlığına sor.')],
    'acil-tip-teknisyeni': [('ATT’ler ambulans şoförlüğü yapacak mı?',
                             'Evet. Kılavuz, bu kadroya başvuranların ambulans sürücüsü olarak da görev yapacağını yazar.'),
                            ('ATT kadrosunda ehliyet şartı var mı?',
                             'Kadro tablosunda ehliyet için ayrı bir nitelik kodu yok. Yine de ambulans kullanacağın yazdığı için ehliyetin yoksa tercihten önce Sağlık Bakanlığına sor.')],
    'psikolog': [('Klinik psikolog kadrosuna kimler başvurabilir?',
                  'Psikoloji ya da psikolojik danışma ve rehberlik mezunuysan klinik psikoloji yüksek lisansı gerekir. Başka bir lisans bölümünden mezunsan psikoloji ya da klinik psikoloji '
                  'yüksek lisansına ek olarak klinik psikoloji doktorası gerekir. Tercih ekranında yüksek lisans/doktora seçeneğini işaretlemelisin.')],
    'odyolog': [('Odyoloji yüksek lisansıyla başvurulur mu?',
                 'Evet. Odyoloji lisans mezunları ile başka bir lisans bölümünün üzerine odyoloji yüksek lisansı ya da doktorası yapanlar başvurabilir. Yüksek lisansla başvuruyorsan '
                 'tercih ekranında ilgili seçeneği işaretlemelisin.')],
    'perfuzyonist': [('Perfüzyon yüksek lisansıyla başvurulur mu?',
                      'Evet. Perfüzyon lisans mezunları ile başka bir lisans bölümünün üzerine perfüzyon yüksek lisansı yapanlar başvurabilir. Yüksek lisansla başvuruyorsan tercih '
                      'ekranında ilgili seçeneği işaretlemelisin.')],
    'dil-ve-konusma-terapisti': [('Dil ve konuşma terapisi yüksek lisansıyla başvurulur mu?',
                                  'Evet. Bu bölümün lisans mezunları ile başka bir lisans bölümünün üzerine dil ve konuşma terapisi yüksek lisansı ya da doktorası yapanlar başvurabilir. '
                                  'Yüksek lisansla başvuruyorsan tercih ekranında ilgili seçeneği işaretlemelisin.')],
    'hemsire': [('Lise mezunu hemşireler bu kadrolara başvurabilir mi?',
                 'Hayır, bu kadrolar lisans mezunları içindir. Lise mezunları için ayrı hemşire kadroları var.')],
    'lise-mezunu-hemsire': [('Hemşirelik lisans mezunu lise kadrolarına başvurabilir mi?',
                             'Hayır. Herkes sınava girdiği öğrenim düzeyindeki kadroları tercih eder. 13 Temmuz 2026 ya da öncesinde lisanstan mezun olup bunu bildirmeden ortaöğretim '
                             'sınavına girenlerin tercihini sistem engeller.')],
    'buro-personeli': [('İşletme ya da kamu yönetimi mezunu büro personeli olabilir mi?',
                        'Hayır. Bu alımdaki büro personeli kadroları yalnız sağlık yönetimi ve aynı koddaki bölümlere açık.')],
}


def meslek_sorulari(b, m, satirlar, gruplar):
    slug, duzey, unvanlar, ad = m
    nit = b.veri['nit'][duzey]
    sc = []
    if len(gruplar) == 1:
        kodlar = gruplar[0][1]
        ilk = nit[kodlar[0]]['m']
        cevap = f'Aranan nitelik kodu {kodlar[0]}: {ilk}'
        if len(kodlar) > 1:
            cevap += f' {" ve ".join(kodlar[1:])} kodu da kabul edilir; ikisinden birini karşılaman yeterli.'
        sc.append((f'{ad} alımına hangi bölümler başvurabilir?', cevap))
        oz = taban_ozeti(taban_kayitlari(b.veri, duzey, unvanlar))
        if oz:
            sc.append((f'Sağlık Bakanlığı {_kucuk_ad(ad)} taban puanı kaç?',
                       taban_cumlesi(b, oz, 'bu kadro') + f' {b.ad} tabanı ' + ('ÖSYM’nin sonuç tablolarında yazar.' if b.bitti else 'tercihler bitince belli olur.')))
    sc += OZEL.get(slug, [])
    asm = sum(k['n'] for k in satirlar if 'a' in k and 'aile hekimliği biriminde' in b.veri['not'][k['a']])
    if asm:
        sc.append((f'{ad} kadroları hastanede mi, aile sağlığı merkezinde mi?',
                   f'{tam(asm)} kişilik kadro aile hekimliği birimleri için. Atama ilçe sağlık müdürlüğüne ya da toplum sağlığı merkezine yapılır, göreve aile hekimliği biriminde başlanır.'
                   + (f' Kalan {tam(ak.kisi(satirlar) - asm)} kişi hastane ve diğer sağlık tesislerine alınacak.' if ak.kisi(satirlar) > asm else '')))
    return sc


def meslek_sayfasi(b, m):
    slug, duzey, unvanlar, ad = m
    v, kok = b.veri, '../../'
    satirlar = kadrolar(v, duzey, unvanlar)
    n, gruplar = ak.kisi(satirlar), kod_gruplari(satirlar)
    iller = ak.topla(satirlar, 'il')
    il_sayisi = sum(1 for i, _ in iller if i != 'MERKEZ')
    tek = len(gruplar) == 1
    oz = taban_ozeti(taban_kayitlari(v, duzey, unvanlar)) if tek else None
    ara = 'unvan=' + quote(unvanlar[0]) if len(unvanlar) == 1 else 'ara=' + quote(ps._kucuk(unvanlar[-1]))
    govde = f'<p><a class="btn btn-ana" href="../?duzey={duzey}&amp;{ara}#kadrolar">Puanını yaz, {esc(_kucuk_ad(ad))} kadrolarını süz</a></p>'
    govde += ps._soru_bolumu(meslek_sorulari(b, m, satirlar, gruplar))
    if not tek:
        satir = []
        for u, kodlar, k in gruplar:
            o = taban_ozeti(taban_kayitlari(v, duzey, (u,), kodlar))
            metin = '; '.join(_bolumler(v['nit'][duzey][x]['m']) if v['nit'][duzey][x]['m'].endswith('mezun olmak.') else 'Klinik psikoloji yüksek lisansı ya da doktorası (ayrıntısı yukarıda)' for x in kodlar)
            bas = [esc(' veya '.join(kodlar))] + ([esc(_ad(u))] if len(unvanlar) > 1 else [])
            satir.append(bas + [esc(metin), tam(k), tam(o['n']) if o else '—', ps._p(o['p']) if o else '—'])
        govde += al.bolum(f'{ad} kadrolarına hangi bölümler başvurabilir?',
                          _tablo(['Nitelik kodu'] + (['Kadro'] if len(unvanlar) > 1 else []) + ['Bölümler', f'{b.ad} kişi', f'{b.onceki} kişi', f'{b.onceki} en düşük puan'], satir))
    if oz:
        tablo = _tablo(['İl', f'{b.ad} kişi', f'{b.onceki} kişi', f'{b.onceki} en düşük puan'],
                       [[_il(i, kok), tam(k), tam(oz['il'][i][1]) if i in oz['il'] else '—', ps._p(oz['il'][i][0]) if i in oz['il'] else '—'] for i, k in iller])
    else:
        tablo = _tablo(['İl', f'{b.ad} kişi'], [[_il(i, kok), tam(k)] for i, k in iller])
    govde += al.bolum(f'İl il {_kucuk_ad(ad)} kadroları' + (' ve taban puanları' if oz else ''), tablo)
    cok = sorted(satirlar, key=lambda k: (-k['n'], ps._kucuk(k['ku'])))[:HASTANE_N]
    if cok[0]['n'] > 1:
        cok = [k for k in cok if k['n'] > 1]
        govde += al.bolum('En çok alım yapan yerler', _tablo(['Yer', 'İl', 'Kişi', 'ÖSYM kodu', f'{b.onceki} en düşük puan' if tek else 'Nitelik kodu'],
                          [[esc(yer_adi(k['ku'])), esc('Merkez' if k['il'] == 'MERKEZ' else ps._duzgun(k['il'])), tam(k['n']), k['k'], _tb(k) if tek else ' veya '.join(k['o'])] for k in cok]))
    komsu = [x for x in b.sayfalar.values() if x[1] == duzey and x[0] != slug]
    govde += al.bolum(f'Diğer {MEZUN[duzey]} mezunu alımları', '<p>' + ' · '.join(f'<a href="../{x[0]}/">{esc(x[3])}</a>' for x in komsu) + '</p>'
                      + f'<p><a href="../{SART}/">4/B kuralı, yaş ve diğer başvuru şartları →</a></p>')
    baslik = _sigan(f'Sağlık Bakanlığı {ad} Alımı {b.ad}: {tam(n)} Kadro, Taban Puan', f'Sağlık Bakanlığı {ad} Alımı {b.ad}: Taban Puanları',
                    f'{ad} Alımı KPSS {b.ad}: {tam(n)} Kadro, Taban Puan', f'{ad} Alımı KPSS {b.ad}: Taban Puanları', f'{ad} Alımı KPSS {b.ad}')
    kod = ' veya '.join(gruplar[0][1]) if tek else ''
    aciklama = (f'Sağlık Bakanlığı KPSS {b.ad} ile {tam(n)} {_kucuk_ad(ad)} alacak. '
                + (f'{b.onceki} en düşük puan {ps._p(oz["p"])}. ' if oz else '') + 'İl il kadrolar, nitelik kodu' + (f' ({kod})' if kod else '') + ' ve şartlar.')
    yer = f'{il_sayisi} ilde ' if il_sayisi > 1 else ''
    giris = f'{yer}{tam(n)} kişi alınacak. {b.son_cumle()}'
    return b.html(slug + '/', baslik, aciklama, f'Sağlık Bakanlığı {ad} Alımı {b.ad}', giris[0].upper() + giris[1:], govde)


def yer_adi(ku):
    """'T.C. SAĞLIK BAKANLIĞI ANKARA ETLİK ŞEHİR HASTANESİ' -> 'Ankara Etlik Şehir Hastanesi'"""
    return re.sub(r'\bEah\b', 'Eğitim ve Araştırma Hastanesi', ps._kurum(re.sub(r'^T\.C\. ?SAĞLIK BAKANLIĞI ', '', ku)))


# ------------------------------------------------------------------ nitelik kodları
def nitelik_sayfasi(b):
    v, kok = b.veri, '../../'
    govde = ps._soru_bolumu([
        ('Kadroda birden fazla nitelik kodu varsa hepsi mi gerekir?', 'Hayır. Birden fazla bölüm kodu yazan kadroda birini karşılaman yeterli.'),
        ('Bölümüm listede yoksa ne olur?', 'O kadroyu tercih edemezsin: ÖSYM sistemi bölümü uymayan tercihi kaydetmez.'),
        ('Sistemdeki bölüm bilgim yanlışsa ne yapmalıyım?',
         'Lisans ve önlisans için üniversiten YÖKSİS’teki, lise için okulun e-okuldaki kaydı düzeltir. Sonra ais.osym.gov.tr’de bilgini güncelle ve tercihlerini yeniden kaydet. '
         'Hepsi tercih süresi içinde bitmeli.')])
    toplam_kod = 0
    for x, ad, _ in DUZEYLER:
        satir, uzun = [], []
        kisi, unv = defaultdict(int), defaultdict(set)
        for k in v['kadrolar'][x]:
            for o in k['o']:
                kisi[o] += k['n']
                unv[o].add(k['u'])
        for o in sorted(v['nit'][x]):
            metin = v['nit'][x][o]['m']
            toplam_kod += 1
            if not metin.endswith('mezun olmak.'):
                uzun.append((o, metin))
                bolum = 'Yüksek lisans ya da doktora şartı var, aşağıda yazıyor'
            else:
                bolum = _bolumler(metin)
            es = sorted({y for k in v['kadrolar'][x] if o in k['o'] for y in k['o']} - {o})
            adlar = ', '.join(f'<a href="../{b.meslek_adresi(x, u)}/">{esc(_ad(u))}</a>' if b.meslek_adresi(x, u) else esc(_ad(u)) for u in sorted(unv[o]))
            satir.append([f'<strong id="kod-{o}">{o}</strong>' + (f'<small>{esc(" ve ".join(es))} ile birlikte</small>' if es else ''), esc(bolum), adlar, tam(kisi[o])])
        govde += al.bolum(f'{ad} nitelik kodları', _tablo(['Kod', 'Bölümler', 'Kadro', 'Kişi'], satir))
        if uzun:
            govde += al.bolum('Yüksek lisansla başvurulan kadrolar',
                              ''.join(f'<h3>{o} nitelik kodu nedir?</h3><p>{esc(m)}</p>' for o, m in uzun)
                              + '<p>Yüksek lisans ya da doktorayla başvuruyorsan tercih ekranında ilgili seçeneği işaretle. İşaretlemezsen bu kadroları tercih edemezsin.</p>')
    baslik = _sigan(f'KPSS {b.ad} Nitelik Kodları: Sağlık Bakanlığı Bölüm Listesi')
    aciklama = f'KPSS {b.ad} Sağlık Bakanlığı nitelik kodları: 4605, 4603, 4597, 3047, 3005, 2125, 7336 ve diğerleri hangi bölümleri kabul ediyor, kaç kişi alınacak?'
    return b.html(NITELIK + '/', baslik, aciklama, f'KPSS {b.ad} Sağlık Bakanlığı Nitelik Kodları',
                  f'Kılavuzdaki {toplam_kod} kodun hangi bölümleri kabul ettiği ve kaç kişi alınacağı. Aynı kadroda iki kod varsa kişi sayısı iki kodda da yazar.', govde)


# ------------------------------------------------------------------ başvuru şartları
def sart_bolumleri(b):
    """[(başlık, [(soru, cevap)])]; sonundaki yorum kılavuz maddesidir."""
    f, son = b.bilgi, b.son
    return [
        ('4/B’li ve sözleşmeli çalışanlar', [
            ('Şu an 4/B’li çalışıyorum, tercih yapabilir miyim?',   # Açıklamalar 8, 10-c, 10-d
             f'Tercih yapıp yerleşsen bile ataman yapılmaz. {son} günü 663/45-A ya da 4/B sözleşmesiyle çalışıyor görünenler atanmaz. Başka bakanlıklar ve üniversite hastaneleri de buna dahil.'),
            ('İstifa edip tercih yapsam atanır mıyım?',   # 10-a, 10-b
             f'İstisnalardan birine girmiyorsan hayır. {f["fesih"]} tarihinden sonra sözleşmesini fesheden, yenilemeyen ya da sözleşmesi kurumca feshedilen kişi atanmaz. '
             'Kural, fesihten sonra bir yıl beklemektir.'),
            ('Bir yıl bekleme kuralının istisnaları neler?',   # 11-a, b, c, d
             'Dört durumda bir yıl beklenmez: kısmi zamanlı ya da proje süreli çalışırken sözleşmeni feshettiysen; unvan değişikliği için feshettiysen; 29 Kasım 2022’den önce işe alınıp '
             'eş ya da sağlık durumu nedeniyle istediğin yer değişikliği yapılamadığı için feshettiysen; 29 Kasım 2022 ve sonrasında işe alınıp sağlık nedeniyle istediğin yer '
             'değişikliği yapılamadığı için feshettiysen.'),
            ('İstisnaya girdiğimi nasıl kanıtlarım?',   # 11 son
             'Sonuçlardan sonra belgelerini dilekçeyle Sağlık Bakanlığı Genel Evrak Şubesine posta ya da kargoyla gönderirsin. Gönderme tarihleri yhgm.saglik.gov.tr adresinde duyurulur.'),
        ]),
        ('Mezuniyet ve öğrenim düzeyi', [
            ('Mezun olmadan tercih yapabilir miyim?',   # 2.1
             'Hayır. Tercihini gönderdiğin gün mezun olman gerekir. Sonradan mezun olursan yerleşsen bile göreve başlayamazsın.'),
            ('Lisans mezunuyum, önlisans ya da lise kadrosunu tercih edebilir miyim?',   # 1.3 ve DİKKAT
             'Yalnız sınava girdiğin düzeyin kadrolarını tercih edersin. 13 Temmuz 2026 ve öncesinde lisanstan mezun olup bunu bildirmeden önlisans ya da ortaöğretim sınavına girenlerin '
             'tercihi engellendi. 10 Ağustos 2026 ve öncesinde önlisanstan mezun olup bildirmeden ortaöğretim sınavına girenler için de aynı kural geçerli.'),
            ('İki diplomam var, ikisiyle de tercih yapabilir miyim?',   # 3.7
             'Evet, ikisi aynı öğrenim düzeyindeyse. ÖSYM sisteminde kayıtlı bütün bölümlerin için aynı listede tercih yapabilirsin.'),
            ('Sertifika ve belgeler hangi güne kadar alınmış olmalı?',   # 3.7
             f'Diploma tercihi gönderdiğin gün, diğer belgeler tercihin son günü ({son}) elinde olmalı. Tercih yaparken ÖSYM’ye belge gönderilmez.'),
        ]),
        ('Yaş, uyruk ve diğer genel şartlar', [
            ('Sağlık Bakanlığı alımında yaş sınırı var mı?',   # 4.6, 1.5
             f'Üst sınır 65. {f["yas"]} ve öncesinde doğanlar tercih yapamaz. Kılavuzda 35 ya da 40 gibi bir yaş sınırı yok.'),
            ('Emekliler başvurabilir mi?', 'SGK’den emekli aylığı alanlar göreve başlatılmaz.'),   # 1.4
            ('Güvenlik soruşturması var mı?', 'Arşiv araştırması yapılır ve atama sonucuna göre olur.'),   # 1.3
            ('Yabancı uyruklular ve mavi kartlılar başvurabilir mi?',   # 1.2
             'Hayır. Uyruklarından biri T.C. ya da KKTC olanlar ile 2527 sayılı Kanun kapsamındaki Türk soylular tercih yapabilir.'),
        ]),
        ('Tercih ve yerleştirme', [
            ('KPSS 2026/2’de yerleştim, bu alımda tercih yapabilir miyim?',   # 2026/2 kılavuzu 1.5; 2026/3 kılavuzunda karşılığı yok
             'KPSS 2026/2 kılavuzuna göre hayır: merkezi yerleştirmeyle B grubu bir kadroya yerleştirilen aday, aynı puanla sonraki alımlara başvuramaz. Bu kural 2026/3 kılavuzunda '
             'ayrıca yazmıyor; kesin cevap için ÖSYM’ye sor.'),
            ('Kaç tercih yapabilirim?', f'En fazla 30. Listeni {son} günü saat 23.59’a kadar değiştirebilirsin.'),   # 3.3, 3.4
            ('Mülakat var mı?', 'Yerleştirmeyi ÖSYM, KPSS puanına ve tercih sırasına göre yapar. Kılavuzda mülakat ya da ikinci bir sınav yazmıyor.'),   # 4.5
            ('Puanlar eşitse kim yerleşir?', 'Mezuniyet tarihi daha eski olan. O da aynıysa yaşı büyük olan.'),   # 4.2
            ('Tercih ücretini kimler ödemez?',   # 3.6
             'Şehit eşi ve çocukları, gaziler, gazi eşi ve çocukları. Yakınlık bilgini ais.osym.gov.tr’de Profilim bölümünden SGK kaydıyla güncellemen gerekir.'),
            ('Ücreti yatırdım, geri alabilir miyim?', 'Hayır. Yatırılan ücret iade edilmez ve başka döneme aktarılmaz.'),   # 3.6
        ]),
        ('Yerleştikten sonra', [
            ('Atama evrakı nereye, ne zaman teslim edilecek?',   # 5, Açıklamalar 6-7
             'Tarihleri, istenen belgeleri ve teslim yerini Sağlık Bakanlığı yhgm.saglik.gov.tr adresinde duyurur. Sana ayrıca yazı gönderilmez; süresinde teslim etmezsen ataman yapılmaz.'),
            ('Yerleştirme sonucuna nasıl itiraz edilir?',   # 8
             'Sonucun açıklanmasından sonra en geç 10 gün içinde Genel Amaçlı Dilekçe ve ücret dekontuyla ÖSYM’ye başvurulur. Dava süresi de 10 gündür; itiraz bu süreyi durdurmaz.'),
        ]),
    ]


GOREV = {   # Kılavuz, Başvuru Özel Şartları 2.6 ve 2.7
    'Paramedik (sağlık teknikeri, ilk ve acil yardım)': [
        'Hastaneye ulaşana kadar Bakanlığın belirlediği acil ilaç ve sıvıları uygular.',
        'Temel ve ileri hava yolu uygulaması, entübasyon, mekanik ventilasyon ve oksijen uygulaması yapar.',
        'Travma, kırık, çıkık ve burkulmada sabitleme; yara kapatma ve basit kanama kontrolü yapar.',
        'Hastayı nakle hazırlar ve taşır.',
        'EKG ile ritmi değerlendirir; defibrilasyon gibi elektriksel tedavileri uygular.',
        'Acil doğuma yardım eder.',
        'Ambulansı kullanıma hazır tutar ve ambulans sürücüsü olarak görev yapar.'],
    'Acil tıp teknisyeni (sağlık teknisyeni, ilk ve acil yardım)': [
        'Yetkili sağlık çalışanının sorumluluğunda damar yolu gibi girişimleri yapar.',
        'Temel hava yolu uygulaması, entübasyon ve oksijen uygulaması yapar.',
        'Temel yaşam desteği verir, otomatik defibrilatör kullanır.',
        'Travma, kırık, çıkık ve burkulmada sabitleme; yara kapatma ve basit kanama kontrolü yapar.',
        'Hastayı nakle hazırlar ve taşır.',
        'Acil doğuma yardım eder.',
        'Ambulansı kullanıma hazır tutar ve ambulans sürücüsü olarak görev yapar.'],
}


def sart_sayfasi(b):
    bolumler = sart_bolumleri(b)
    veri = {'@context': 'https://schema.org', '@type': 'FAQPage',
            'mainEntity': [{'@type': 'Question', 'name': s, 'acceptedAnswer': {'@type': 'Answer', 'text': c}} for _, l in bolumler for s, c in l]}
    ld = json.dumps(veri, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e')
    govde = ''.join(al.bolum(ad, ''.join(f'<h3>{esc(s)}</h3><p>{esc(c)}</p>' for s, c in l)) for ad, l in bolumler)
    govde += f'<script type="application/ld+json">{ld}</script>'
    ozel = [('Klinik psikolog', 'psikolog'), ('Odyolog', 'odyolog'), ('Perfüzyonist', 'perfuzyonist'), ('Dil ve konuşma terapisti', 'dil-ve-konusma-terapisti')]
    satir = [[f'<a href="../{s}/">{esc(ad)}</a>', esc(OZEL[s][0][1].removeprefix('Evet. '))] for ad, s in ozel if s in b.sayfalar]
    if any(k['u'] == 'SAĞLIK FİZİKÇİSİ' for k in b.veri['kadrolar']['lisans']):
        satir.append(['Sağlık fizikçisi', 'Fizik, fizik mühendisliği ya da nükleer enerji mühendisliği mezunu olup radyoterapi fiziği, diagnostik radyoloji fiziği ya da nükleer tıp '
                      'fiziğinde yüksek lisans yapmış olmak gerekir.'])
    govde += al.bolum('Özel şart isteyen kadrolar', _tablo(['Kadro', 'Şart'], satir))
    govde += al.bolum('Paramedik ve ATT’nin kılavuzda yazan görevleri',
                      ''.join(f'<h3>{esc(ad)}</h3><ul>' + ''.join(f'<li>{esc(g)}</li>' for g in l) + '</ul>' for ad, l in GOREV.items()))
    govde += al.bolum('Devamı', f'<p><a href="../">Puanına göre kadro bul →</a> · <a href="../{NITELIK}/">Nitelik kodları →</a></p>')
    baslik = _sigan(f'Sağlık Bakanlığı {b.ad} Başvuru Şartları: 4/B’liler, Yaş Sınırı')
    aciklama = f'KPSS {b.ad} Sağlık Bakanlığı alımında kimler atanamaz? 4/B’li çalışanlar, bir yıl kuralı, mezuniyet, yaş sınırı, yüksek lisans şartı ve atama evrakı.'
    return b.html(SART + '/', baslik, aciklama, f'Sağlık Bakanlığı {b.ad} Alımı: Başvuru Şartları ve Kimler Atanamaz?',
                  'Yerleşmen atanman için yetmez. Tercihini göndermeden önce kendi durumunun cevabını burada bul.', govde)


# ------------------------------------------------------------------ /nitelik-kodu/ sayfalarına ek
def nitelik_eki(docs, duzey, kod, kok, veri=None):
    """Kodun genel sayfasına (/nitelik-kodu/<kod>/) eklenen Sağlık Bakanlığı bölümü; kod bu alımda yoksa ''. (html, kişi)"""
    veri = veri or oku(docs)
    satirlar = [k for k in (veri['kadrolar'][duzey] if veri else ()) if kod in k['o']]
    if not satirlar:
        return '', 0
    d, onceki = veri['donem'], donem_yaz(veri['taban']['donem'])
    satir = []
    for u, kodlar, n in kod_gruplari(satirlar):
        oz = taban_ozeti(taban_kayitlari(veri, duzey, (u,), kodlar))
        m = next((m for m in MESLEKLER if m[1] == duzey and u in m[2]), None)
        g = f'<a href="{kok}{klasor(d)}/{m[0]}/">{esc(_ad(u))}</a>' if m and al.dosya_var(docs, klasor(d), m[0]) else esc(_ad(u))
        satir.append([g, tam(n), tam(oz['n']) if oz else '—', ps._p(oz['p']) if oz else '—'])
    bag = f'<p><a href="{kok}{klasor(d)}/">Puanına göre hastane kadrolarını ara →</a></p>' if al.dosya_var(docs, klasor(d)) else ''
    return (al.bolum(f'KPSS {donem_yaz(d)} Sağlık Bakanlığı alımında {kod} kodu',
                     _tablo(['Kadro (ünvan)', f'{donem_yaz(d)} kişi', f'{onceki} kişi', f'{onceki} en düşük puan'], satir) + bag), ak.kisi(satirlar))


def yaz(docs, base, simdi=None):
    """Verisi olan her dönemin sayfalarını yazar; site haritasına girecek adresleri döndürür (ana sayfa önce)."""
    docs = Path(docs)
    simdi = (simdi or datetime.now(an.TR)).astimezone(an.TR)
    if not base.endswith('/'):
        base += '/'
    adresler = []
    for f in dosyalar(docs):
        b = Baglam(base, json.loads(f.read_text(encoding='utf-8')), simdi)
        shutil.rmtree(docs / b.klasor, ignore_errors=True)
        sayfalar = [('', ana_sayfa(b)), (SART, sart_sayfasi(b)), (NITELIK, nitelik_sayfasi(b))] + [(s, meslek_sayfasi(b, m)) for s, m in b.sayfalar.items()]
        for yol, (url, html) in sayfalar:
            hedef = docs / b.klasor / yol / 'index.html'
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_text(html, encoding='utf-8')
            adresler.append(url)
    return adresler
