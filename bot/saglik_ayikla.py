"""Sağlık Bakanlığı sözleşmeli personel tercih kılavuzunu (KPSS-2026/3 gibi) siteye hazırlar; yerelde elle çalıştırılır.

    python bot/saglik_ayikla.py 2026-3 "C:/.../kılavuz PDF klasörü"     (pymupdf gerekir)

Klasörde TABLO_1.pdf (ortaöğretim), TABLO_2.pdf (önlisans), TABLO_3.pdf (lisans) ve nitelikler.pdf durur. Bu kılavuzun tabloları
merkezi atama kılavuzundan farklıdır (SB kodu ve açıklama sütunu var, ilçe yok); bu yüzden kadro_ayikla.py okuyamaz.
Çıktı docs/puanlar/saglik-<dönem>.json, saglik_alimi.py okur. Satır atlanırsa ÖSYM kodları ardışık çıkmaz ve betik durur."""
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
TABLO = {'lisans': 'TABLO_3.pdf', 'onlisans': 'TABLO_2.pdf', 'ortaogretim': 'TABLO_1.pdf'}
KOD, DORT = re.compile(r'\d{9}'), re.compile(r'\d{4}')
PARCA = 25
# Arama aracında yazılan yaygın adlar -> kılavuzdaki ünvanda geçen söz (acilan.js)
ES = {'paramedik': 'tekniker ilk ve acil yardım', 'acil tıp teknisyeni': 'teknisyen ilk ve acil yardım', 'att': 'teknisyen ilk ve acil yardım', 'radyoloji': 'röntgen',
      'ameliyathane': 'ameliyat', 'patoloji': 'patolojik', 'fizyoterapi teknikeri': 'fizik tedavi', 'sekreterlik': 'sekreter', 'ergoterapi': 'ergoterapist'}


# Bölümünün üzerine yüksek lisans isteyen kodlar: nitelikler.pdf'te bölüm kodu yok, bölümler kodun metninden elle yazıldı.
YUKSEK = {'7335': ['3182', '3184', '3274'], '7336': ['3286', '3290', '9312']}


def _duz(s):
    """Tek satır; satır sonunda bölünen tireli sözler birleşir ('Ek- 1' -> 'Ek-1')."""
    return re.sub(r'(?<=\w)- (?=\w)', '-', ' '.join((s or '').split()))


def sayfalar(is_):
    """Bir sayfa aralığının kadro satırları. Sütunlar: kod, SB kodu, kurum, ünvan, il, teşkilat, sayı, nitelikler…, açıklama."""
    import pymupdf
    yol, bas, son = is_
    satirlar = []
    with pymupdf.open(yol) as belge:
        for n in range(bas, min(son, len(belge))):
            for tablo in belge[n].find_tables().tables:
                for r in tablo.extract():
                    r = [_duz(c) for c in r]
                    if not KOD.fullmatch(r[0]):
                        continue
                    satirlar.append({'k': r[0], 'ku': r[2], 'u': r[3], 'il': r[4], 't': r[5], 'n': int(r[6]),
                                     'nit': [c for c in r[7:-1] if c], 'a': r[-1]})
    return satirlar


def tablo_oku(havuz, yol):
    import pymupdf
    with pymupdf.open(yol) as belge:
        toplam = len(belge)
    return [r for parca in havuz.map(sayfalar, [(str(yol), b, b + PARCA) for b in range(0, toplam, PARCA)]) for r in parca]


def nitelikler(yol):
    """{kod: {'m': resmî metin, 'b': [bölüm kodları]}}; ortaöğretimde bölüm 'alan-dal' anahtarıdır ('6006-*' bütün dallar)."""
    import pymupdf
    sonuc = {}
    with pymupdf.open(yol) as belge:
        for sayfa in belge:
            for tablo in sayfa.find_tables().tables:
                for r in tablo.extract():
                    r = [_duz(c) for c in r]
                    if len(r) < 2 or not DORT.fullmatch(r[0]):
                        continue
                    v = sonuc.setdefault(r[0], {'m': r[1], 'b': []})
                    hucre = [c for c in r[2:] if c]
                    if r[0][0] == '2':
                        v['b'].append(f'{hucre[0]}-{hucre[1]}')
                    else:
                        v['b'] += [c for c in hucre if DORT.fullmatch(c)]
    for kod, bolumler in YUKSEK.items():
        if kod in sonuc and not sonuc[kod]['b']:
            sonuc[kod].update(b=bolumler, yl=1)
    return sonuc


def dogrula(duzey, satirlar, tanimli):
    kodlar = [int(r['k']) for r in satirlar]
    if not kodlar or any(b - a != 7 for a, b in zip(kodlar, kodlar[1:])):
        raise SystemExit(f'{duzey}: ÖSYM kodları ardışık değil; okunamayan satır var')
    for r in satirlar:
        if r['n'] < 1 or not (r['nit'] and r['ku'] and r['u'] and r['il'] and r['t']) or set(r['nit']) - set(tanimli):
            raise SystemExit(f'{duzey}: eksik ya da tanımsız alan {r}')


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    donem, klasor = argv[0], Path(argv[1])
    tanim = nitelikler(klasor / 'nitelikler.pdf')
    cikti = {'donem': donem, 'es': ES, 'sart': {}, 'not': [], 'kadrolar': {}, 'nit': {}, 'bolum': {}}
    with ProcessPoolExecutor(6) as havuz:
        for duzey, dosya in TABLO.items():
            satirlar = tablo_oku(havuz, klasor / dosya)
            dogrula(duzey, satirlar, tanim)
            adlar = json.loads((KOK / 'docs' / 'puanlar' / f'{duzey}-bolum.json').read_text(encoding='utf-8'))['bolumler']
            nit, bolum = {}, {}
            for r in satirlar:
                r['o'], r['s'], aciklama = r.pop('nit'), [], r.pop('a')
                if aciklama:
                    if aciklama not in cikti['not']:
                        cikti['not'].append(aciklama)
                    r['a'] = cikti['not'].index(aciklama)
                nit.update({o: tanim[o] for o in r['o']})
            for v in nit.values():
                for b in v['b']:
                    if b.endswith('-*'):
                        bolum.update({k: a for k, a in adlar.items() if k.startswith(b[:-1])})
                    elif b in adlar:
                        bolum[b] = adlar[b]
                    else:
                        print(f'{duzey}: bölüm adı yok {b}')
            cikti['kadrolar'][duzey], cikti['nit'][duzey] = satirlar, dict(sorted(nit.items()))
            cikti['bolum'][duzey] = dict(sorted(bolum.items(), key=lambda x: x[1]))
            print(f'{duzey}: {len(satirlar)} satır, {sum(r["n"] for r in satirlar)} kişi')
    hedef = KOK / 'docs' / 'puanlar' / f'saglik-{donem}.json'
    hedef.write_text(json.dumps(cikti, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{hedef.name}: {hedef.stat().st_size // 1024} KB; açıklama metni {len(cikti["not"])}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
