"""KPSS puan türlerinin ağırlık tablosu (rehber/kpss-puan-turleri).

Kaynak: ÖSYM 2026-KPSS Lisans Kılavuzu, Tablo-2 "KPSS Puan Türleri" (s. 36–37); P93 ve P94 ağırlıkları önlisans ve ortaöğretim
kılavuzlarından. Her satırın toplamı 1,00 olmalıdır (test eder). Kılavuz değişince yalnız bu dosya güncellenir."""
KILAVUZ = '2026-KPSS Lisans Kılavuzu'
KILAVUZ_ADRESI = 'https://www.osym.gov.tr/2026kpss-lisans-kilavuz-ve-basvuru-bilgileri'
TESTLER = {'gy': 'Genel yetenek', 'gk': 'Genel kültür', 'hu': 'Hukuk', 'ik': 'İktisat', 'is': 'İşletme', 'ma': 'Maliye', 'mu': 'Muhasebe',
           'ce': 'Çalışma ekonomisi ve end. ilişkileri', 'st': 'İstatistik', 'ka': 'Kamu yönetimi', 'ul': 'Uluslararası ilişkiler',
           'd1': 'DHBT-1', 'd2': 'DHBT-2'}
GENEL = (('P1', 'Lisans', 'gy 70 gk 30'), ('P2', 'Lisans', 'gy 60 gk 40'), ('P3', 'Lisans', 'gy 50 gk 50'),
         ('P93', 'Önlisans', 'gy 50 gk 50'), ('P94', 'Ortaöğretim', 'gy 50 gk 50'))
ALAN = (
    ('P4', 'gy 20 gk 20 hu 60'), ('P5', 'gy 15 gk 15 hu 50 ik 20'), ('P6', 'gy 15 gk 15 hu 40 ka 30'), ('P7', 'gy 15 gk 15 hu 40 ul 30'),
    ('P8', 'gy 15 gk 10 hu 35 ik 20 ma 20'), ('P9', 'gy 10 gk 10 hu 35 ik 15 ma 15 ka 15'), ('P11', 'gy 10 gk 10 hu 35 ik 15 ma 15 ul 15'),
    ('P12', 'gy 20 gk 20 st 60'), ('P13', 'gy 20 gk 10 ik 30 st 40'), ('P14', 'gy 20 gk 20 ik 60'), ('P15', 'gy 15 gk 15 hu 20 ik 50'),
    ('P16', 'gy 15 gk 10 hu 15 ik 40 ma 20'), ('P17', 'gy 10 gk 10 hu 15 ik 30 ma 20 mu 15'), ('P18', 'gy 10 gk 10 hu 15 ik 20 is 15 ma 15 mu 15'),
    ('P19', 'gy 20 gk 20 ma 60'), ('P20', 'gy 15 gk 15 hu 20 ma 50'), ('P21', 'gy 15 gk 10 hu 15 ik 20 ma 40'),
    ('P22', 'gy 10 gk 10 hu 15 ik 20 ma 30 mu 15'), ('P23', 'gy 10 gk 10 hu 15 ik 15 is 15 ma 20 mu 15'), ('P24', 'gy 20 gk 20 is 60'),
    ('P25', 'gy 15 gk 15 is 50 mu 20'), ('P26', 'gy 15 gk 10 ik 20 is 40 mu 15'), ('P27', 'gy 10 gk 10 hu 15 ik 20 is 30 mu 15'),
    ('P28', 'gy 10 gk 10 hu 15 ik 15 is 20 ma 15 mu 15'), ('P29', 'gy 20 gk 20 ka 60'), ('P30', 'gy 10 gk 10 hu 30 ka 50'),
    ('P31', 'gy 10 gk 10 hu 25 ik 15 ka 40'), ('P32', 'gy 10 gk 10 hu 20 ik 15 ma 15 ka 30'), ('P33', 'gy 10 gk 10 hu 20 ik 20 ma 15 ka 25'),
    ('P34', 'gy 20 gk 20 ul 60'), ('P35', 'gy 10 gk 10 hu 30 ul 50'), ('P36', 'gy 10 gk 10 hu 25 ik 15 ul 40'),
    ('P37', 'gy 10 gk 10 hu 20 ik 15 ma 15 ul 30'), ('P38', 'gy 10 gk 10 hu 20 ik 20 ma 15 ul 25'), ('P39', 'gy 20 gk 20 ce 60'),
    ('P40', 'gy 10 gk 10 hu 30 ce 50'), ('P41', 'gy 10 gk 10 hu 25 ik 15 ce 40'), ('P42', 'gy 10 gk 10 hu 20 ik 15 ma 15 ce 30'),
    ('P43', 'gy 10 gk 10 hu 20 ik 20 ma 15 ce 25'), ('P44', 'gy 20 gk 20 mu 60'), ('P45', 'gy 15 gk 15 is 20 mu 50'),
    ('P46', 'gy 15 gk 10 ik 20 is 15 mu 40'), ('P47', 'gy 10 gk 10 hu 15 ik 20 ma 15 mu 30'), ('P48', 'gy 10 gk 10 hu 20 ik 20 ma 20 mu 20'),
)
DHBT = (('P122', 'Ortaöğretim', 'gy 15 gk 15 d1 30 d2 40'), ('P123', 'Önlisans', 'gy 15 gk 15 d1 30 d2 40'), ('P124', 'Lisans', 'gy 15 gk 15 d1 30 d2 40'))


def agirlik(metin):
    """'gy 20 gk 20 hu 60' -> [('Genel yetenek', 20), …]"""
    p = metin.split()
    return [(TESTLER[k], int(v)) for k, v in zip(p[::2], p[1::2])]


def _yaz(metin, atla=()):
    return ', '.join(f'{ad} %{v}' for ad, v in agirlik(metin) if ad not in atla)


def bolum(esc):
    """Rehberdeki 'Bütün puan türleri' bölümü: üç tablo."""
    from puan_sayfalari import _tablo
    gk = ('Genel yetenek', 'Genel kültür')
    genel = _tablo(['Puan türü', 'Mezuniyet', 'Ağırlıklar'], [[f'<b>KPSS{esc(p)}</b>', esc(m), f'<span class="kp-uzun">{esc(_yaz(a))}</span>'] for p, m, a in GENEL])
    alan = _tablo(['Puan türü', 'Alan testleri', 'Yetenek + kültür'],
                  [[f'<b>KPSS{esc(p)}</b>', esc(_yaz(a, gk)), esc(' + '.join(f'%{v}' for ad, v in agirlik(a) if ad in gk))] for p, a in ALAN])
    dhbt = _tablo(['Puan türü', 'Mezuniyet', 'Ağırlıklar'], [[f'<b>KPSS{esc(p)}</b>', esc(m), f'<span class="kp-uzun">{esc(_yaz(a))}</span>'] for p, m, a in DHBT])
    return ('<section class="bolum"><h2>Bütün KPSS puan türleri ve ağırlıkları</h2>'
            f'<h3>Memur alımlarında kullanılanlar</h3>{genel}'
            f'<h3>A grubu puan türleri (P4–P48)</h3><p>Müfettiş, uzman ve denetmen yardımcılığı gibi kadrolarda ilan hangi numarayı istiyorsa o puana bakılır. P10 tabloda yoktur.</p>{alan}'
            f'<h3>Din hizmetleri (DHBT)</h3>{dhbt}'
            f'<p class="kp-note">Kaynak: <a href="{esc(KILAVUZ_ADRESI)}" rel="noopener">ÖSYM, {esc(KILAVUZ)}</a>, puan türleri tablosu.</p></section>')


CEVAPLAR = [
    ('KPSS puan türleri nelerdir?',
     'Memur alımlarında beş tür kullanılır: lisans için P1, P2 ve P3, önlisans için P93, ortaöğretim için P94. A grubu kadrolar için alan '
     'testlerinin de katıldığı P4–P48, din hizmetleri kadroları için P122, P123 ve P124 vardır.'),
    ('KPSS P3 nedir?',
     'P3, lisans mezunlarının memur kadrolarında en çok kullanılan puanıdır. Genel yetenek ve genel kültürün ağırlığı eşittir: %50 ve %50. '
     'ÖSYM’nin merkezi yerleştirmesinde lisans kadrolarına P3 ile yerleşilir.'),
    ('P1, P2 ve P3 arasındaki fark ne?',
     'Üçü de aynı sınavdan çıkar, ağırlıkları farklıdır. P1’de genel yetenek %70, P2’de %60, P3’te %50’dir; kalanı genel kültürdür. Genel '
     'yeteneği güçlü olan adayın P1’i P3’ünden yüksek çıkar.'),
    ('KPSS P48 nedir?',
     'A grubu puan türüdür: genel yetenek %10, genel kültür %10, hukuk %20, iktisat %20, maliye %20, muhasebe %20. Alan bilgisi oturumlarına '
     'girmeyen adayın P48 puanı olmaz.'),
]
