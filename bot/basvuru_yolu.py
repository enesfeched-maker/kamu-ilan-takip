"""İlanda başvurunun nereden yapıldığı (23 Aralık 2026): ana düğme "İlan belgesini aç (PDF)" yerine yapılacak işi söyler.

Yalnız ilan metni açıkça söylüyorsa bir yol döner; belirsizse None (düğme eskisi gibi resmî ilana gider). Tahmin yok:
yanlış yere gönderilen aday son günü kaçırabilir."""
import json
import re
from urllib.parse import urlparse

from siniflandir import kucuk

OSYM = 'https://ais.osym.gov.tr/'
KARIYER = 'https://kariyerkapisi.gov.tr/isealim'
ISKUR = 'https://esube.iskur.gov.tr/'
# Yalnız resmî uzantılar: metinde geçen başka bir adrese düğme verilmez.
_ADRES = r'(?<![\w@.])(?:https?://)?((?:[a-z0-9-]+\.)+(?:gov|bel|edu|pol)\.tr)(/[a-z0-9\-/]*[a-z0-9])?/?'
_ONLAR = {'kariyerkapisi.gov.tr', 'www.kariyerkapisi.gov.tr', 'ais.osym.gov.tr', 'esube.iskur.gov.tr'}
# Kısaltma ve adres noktaları cümleyi bölmesin: nokta yalnız boşluk + büyük harf/rakam öncesinde cümle sonudur.
_CUMLE = re.compile(r'(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9“"(])|\n+')
_KABUL_YOK = re.compile(r'kabul edilme|dikkate alınma|işleme alınma|değerlendirmeye alınma|geçersiz|alınmaya')
_ELDEN = (('şahsen', r'şahsen|elden|bizzat'), ('e-posta', r'e-?\s?posta|mail adres|elektronik posta'), ('posta', r'(?<![-\w])(?:iadeli taahhütlü )?posta(?!\s*adres)'))


def _cumleler(item):
    """Başvuruyu anlatan cümleler; kısa özet önce gelir (elle ya da belgeden okunmuş, tek cümlelik)."""
    for alan in ('ozet', 'basvuru_notu', 'duyuru_cumlesi'):
        for c in _CUMLE.split(str(item.get(alan) or '')):
            k = kucuk(c)
            if re.search(r'başvur|müracaat|tercih', k):
                yield k


def _edevlet_adresi(item):
    """Kaydın herhangi bir yerinde yazan e-Devlet hizmet sayfası (turkiye.gov.tr/…); yoksa None."""
    m = re.search(r'\b(?:www\.)?turkiye\.gov\.tr/[a-z0-9\-]{4,}(?:\?islem=[a-z]+)?', json.dumps(item, ensure_ascii=False, default=str))
    return f'https://{m.group()}' if m else None


def basvuru_yolu(item):
    """{'tur', 'yazi', 'url', 'yer'} ya da None. url None ise başvuru internetten değil (şahsen / posta / e-posta).
    kucuk() kesme işaretini atar: 'ÖSYM'den' -> 'ösymden'."""
    cumleler = [c for c in _cumleler(item) if not _KABUL_YOK.search(c) and not re.search(r'sonuç|itiraz', c)]
    link = str(item.get('link') or '')
    kk_ilani = urlparse(link).hostname == 'kariyerkapisi.gov.tr'
    for c in cumleler:
        if re.search(r'tercih[^;]{0,90}(?:ösym(?:den| üzerinden)|ais\.osym\.gov\.tr)', c):
            return {'tur': 'osym', 'yazi': 'ÖSYM\'den tercih yap', 'url': OSYM, 'yer': 'ÖSYM (ais.osym.gov.tr)'}
        if re.search(r'başvur[^;]{0,90}ösym(?:den| üzerinden)|ösym(?:den| üzerinden)[^;]{0,60}başvur', c):
            return {'tur': 'osym', 'yazi': 'ÖSYM\'den başvur', 'url': OSYM, 'yer': 'ÖSYM (ais.osym.gov.tr)'}
        if re.search(r'işkur[^;]{0,60}(?:başvur|müracaat)|(?:başvur|müracaat)[^;]{0,60}(?:işkur|iş kurumu)', c):
            return {'tur': 'iskur', 'yazi': 'İŞKUR\'dan başvur', 'url': ISKUR, 'yer': 'İŞKUR'}
        if re.search(r'kariyer kapısı|kariyerkapisi\.gov\.tr', c):
            return {'tur': 'kariyer', 'yazi': 'Kariyer Kapısı\'ndan başvur', 'yer': 'Kariyer Kapısı', 'url': link if kk_ilani else KARIYER}
        m = re.search(_ADRES + r'(?:den\b|dan\b|\s+(?:internet\s+|web\s+)?(?:adresi|sitesi|üzerinden))', c)
        if m and m.group(1) not in _ONLAR:
            return {'tur': 'site', 'yazi': 'Başvuru sitesine git', 'url': f'https://{m.group(1)}{m.group(2) or ""}', 'yer': m.group(1).removeprefix('www.')}
        if re.search(r'başvur[^;]{0,60}e-devlet(?:ten| üzerinden)|e-devlet(?:ten| üzerinden)[^;]{0,60}başvur', c) and _edevlet_adresi(item):
            return {'tur': 'edevlet', 'yazi': 'e-Devlet\'ten başvur', 'url': _edevlet_adresi(item), 'yer': 'e-Devlet'}
        if kk_ilani or re.search(r'elektronik ortamda|e-devlet|çevrimiçi|online', c) and not re.search(r'mail|e-posta', c):
            continue   # internetten başvuru: metindeki 'şahsen teslim' yalnız belge teslimidir
        elden = [ad for ad, desen in _ELDEN if re.search(desen, c)]
        if elden and re.search(r'(?:başvur|müracaat)[^;]{0,120}(?:yapıl|yapac|teslim)|;', c):
            if any(re.search(r'elektronik ortamda|e-devlet|online', d) and not re.search(r'mail|e-posta', d) for d in cumleler):
                return None
            yer = ', '.join(elden[:-1]) + (' veya ' if len(elden) > 1 else '') + elden[-1]
            return {'tur': 'elden', 'yazi': '', 'url': None, 'yer': yer[:1].upper() + yer[1:]}
    return None