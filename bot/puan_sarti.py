"""İlan metninden KPSS puan türü ve asgari puan şartı (örn. 'KPSS P3 puan türünden en az 60 puan').

Yalnız metinde açıkça yazan şart okunur; puan türü 'Ön Lisans' gibi sözcüklerden tahmin edilmez. Aynı tür için birden çok değer varsa en düşüğü
alınır (en az bir kadroya o puanla başvurulabilir)."""
import re

MIN_PUAN, MAX_PUAN = 50, 100
VARSAYILAN_KODLAR = ('P3', 'P93', 'P94')

# KPSS P3, KPSSP3, KPSS-P48, KPSSP(3), KPSS (P3), P93
_KOD = r'(?<![A-Za-z0-9])(?:KPSS[\s\-]*)?\(?\s*(?-i:P)[\s\-]*\(?\s*(\d{1,3})\s*\)?(?!\d)'
_SAYI = r'(?<![\d.,])(\d{2,3}(?:[.,]\d+)?)(?!\d)'
_TOKEN = re.compile(f'(?P<kod>{_KOD})|(?P<sayi>{_SAYI})', re.IGNORECASE)
_KOD_RE = re.compile(_KOD)
_ONCE = re.compile(r'(?:en\s+az|asgari|en\s+d[üu][şs][üu]k)\s*$', re.IGNORECASE)
_SONRA = re.compile(r'\s*(?:\([^)]*\)\s*)?(?:ve\s+[üu]zeri|puan)', re.IGNORECASE)
_CUMLE = re.compile(r'(?<!\d)\.|\.(?!\d)|[;\n\r•]')


def _kod(rakam):
    return 'P' + str(int(rakam))


# site_uret sayfaları liste.json'daki kısa kayıtlarla üretir; şart metni yalnız ham ilanda (docs/ilanlar.json) var.
_HAM = {}


def ham_kaydet(ilanlar, anahtar=None):
    """Ham ilanları kimliğe ve sayfa anahtarına (anahtar(ilan): ilan/<key>/) göre saklar: kısa kayıt (key, id, ...) verilince metin ham ilandan okunur.
    liste.json'daki kayıtların bir kısmında id yok, yalnız key var."""
    _HAM.clear()
    for k in ilanlar or []:
        if isinstance(k, dict):
            for kimlik in [k.get('id'), *(k.get('kaynak_kimlikleri') or []), anahtar(k) if anahtar else None]:
                if kimlik:
                    _HAM.setdefault(kimlik, k)


def _ham(item):
    """Kısa kayıtsa (şart metni yok) ham ilan, değilse kendisi; önce id, sonra sayfa anahtarı (key) ile aranır."""
    if not isinstance(item, dict) or any(item.get(a) for a in ('ozet', 'sartlar', 'kadro_detay', 'belge_ozeti')):
        return item
    for kimlik in (item.get('id'), item.get('key')):
        if kimlik and kimlik in _HAM:
            return _HAM[kimlik]
    return item


def _metinler(item):
    """[[metin, ...], ...] — her iç liste ardışık cümlelerin geçtiği bir kaynak."""
    kaynaklar = []
    item = _ham(item)

    def ekle(l):
        l = [s for s in l if isinstance(s, str) and s.strip()]
        if l:
            kaynaklar.append(l)

    def duz(x):
        if isinstance(x, str):
            yield x
        elif isinstance(x, (list, tuple)):
            for y in x:
                yield from duz(y)
        elif isinstance(x, dict):
            for y in x.values():
                yield from duz(y)
    if not isinstance(item, dict):
        return kaynaklar
    ekle([item.get('ozet'), item.get('belge_ozeti')])
    for s in item.get('sartlar') or []:
        if isinstance(s, dict):
            ekle([s.get('metin')])
    for d in item.get('kadro_detay') or []:
        if isinstance(d, dict):
            ekle(list(duz(d.get('maddeler'))))
    ekle(list(duz(item.get('kadro_ortak'))))
    return kaynaklar


def _cumleler(metin):
    metin = re.sub(r'\.{2,}|…', ' ', metin)
    return [c for c in _CUMLE.split(metin) if c.strip()]


def _sayi(s):
    try:
        return float(s.replace(',', '.'))
    except ValueError:
        return None


def _oku(cumle, bekleyen):
    """(bulunan [(kod, değer)], tüm kodlar, değeri gelmemiş kodlar). bekleyen: önceki cümleden değeri gelmemiş kodlar."""
    bulunan, tum, birikmis = [], [], []
    ilk_sayi = True
    for m in _TOKEN.finditer(cumle):
        if m.group('kod'):
            k = _kod(m.group(2))
            tum.append(k)
            birikmis.append(k)
            continue
        deger = _sayi(m.group('sayi'))
        if deger is None or not MIN_PUAN <= deger <= MAX_PUAN:
            continue
        once = bool(_ONCE.search(cumle[:m.start()]))
        sonra = bool(_SONRA.match(cumle, m.end()))
        hedef = birikmis
        if not hedef and not tum and bekleyen and ilk_sayi and once:
            hedef = bekleyen        # kodlar bir önceki cümlede sayıldı, 'en az 80' bu cümlede
        if hedef and (once or sonra):
            bulunan += [(k, deger) for k in hedef]
            if hedef is birikmis:
                birikmis = []
            else:
                bekleyen = []
        ilk_sayi = False
    return bulunan, tum, birikmis


def sartlar(item):
    """{kod: asgari puan} — metinde 'KPSS P3 puan türünden en az 60' biçiminde yazanlar; aynı kod için en düşük değer."""
    sonuc = {}
    for kaynak in _metinler(item):
        bekleyen = []
        for metin in kaynak:
            for cumle in _cumleler(metin):
                bulunan, tum, kalan = _oku(cumle, bekleyen)
                for k, v in bulunan:
                    if k not in sonuc or v < sonuc[k]:
                        sonuc[k] = v
                bekleyen = kalan
    return sonuc


def turler(item):
    """İlandaki KPSS puan türü kodları: puan_turleri alanı + metinde geçen kodlar."""
    sonuc = set()
    if isinstance(item, dict):
        for t in item.get('puan_turleri') or []:
            if isinstance(t, str):
                m = _KOD_RE.search(t.strip())
                sonuc.add(_kod(m.group(1)) if m else t.strip().upper())
    for kaynak in _metinler(item):
        for metin in kaynak:
            sonuc.update(_kod(m.group(1)) for m in _KOD_RE.finditer(metin))
    sonuc.discard('')
    return sonuc


def en_az(item, kodlar=VARSAYILAN_KODLAR):
    """Verilen kodlar içinde okunan en düşük asgari puan; hiçbiri okunamadıysa None."""
    s = sartlar(item)
    degerler = [s[k] for k in kodlar if k in s]
    return min(degerler) if degerler else None
