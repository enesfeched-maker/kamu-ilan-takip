"""Önceki Sağlık Bakanlığı yerleştirmesinin taban puanlarını yeni dönemin kadrolarına ekler; yerelde elle, saglik_ayikla.py'den sonra çalıştırılır.

    python bot/saglik_taban.py 2026-3 2025-5 "C:/.../kılavuz PDF klasörü"     (pymupdf gerekir)

Klasörde önceki dönemin ÖSYM PDF'leri durur: mm-<düzey>.pdf (en küçük ve en büyük puanlar) ve e-<düzey>.pdf (kadro tabloları; nitelik kodu buradadır).
Yazdıkları (docs/puanlar/saglik-<dönem>.json): kadroda 'tb' = [dönem, en küçük puan] (kurum, il, ünvan ve nitelik kodu aynıysa) ve
'taban' = {donem, düzey: {'ünvan|kodlar': {n: kişi, p: en küçük puan, b: en büyük puan, il: {il: [en küçük puan, kişi]}}}}."""
import json
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
DUZEYLER = ('lisans', 'onlisans', 'ortaogretim')
KOD, DORT, PUAN = re.compile(r'^\d{9}$'), re.compile(r'^\d{4}$'), re.compile(r'\d{2,3},\d{5}')


def satirlar(yol):
    import pymupdf
    with pymupdf.open(yol) as belge:
        return [s.strip() for sayfa in belge for s in sayfa.get_text().split('\n') if s.strip()]


def bloklar(l):
    """[(ÖSYM kodu, sonraki koda kadarki satırlar)]"""
    b = []
    for s in l:
        if KOD.match(s):
            b.append((s, []))
        elif b:
            b[-1][1].append(s)
    return b


def anahtar(s):
    return re.sub(r'[^A-ZÇĞİÖŞÜ0-9]', '', re.sub(r'^T\.C\. ?SAĞLIK BAKANLIĞI', '', ' '.join(s.split())))


def puanlar(yol):
    """{ÖSYM kodu: kadro}. Satır: 'KURUM / İL / TAŞRA', ünvan, kontenjan, yerleşen, boş, en küçük, en büyük."""
    sonuc = {}
    for kod, l in bloklar(satirlar(yol)):
        m = re.match(r'(.*) / ([^/]+) / (TAŞRA|MERKEZ) (.*?) (\d+) (\d+) (\d+)\b(.*)', ' '.join(l))
        if not m:
            raise SystemExit(f'{Path(yol).name}: okunamayan satır {kod} {l}')
        p = [float(x.replace(',', '.')) for x in PUAN.findall(m.group(8))]
        sonuc[kod] = {'ku': m.group(1), 'il': m.group(2).strip(), 'u': m.group(4), 'n': int(m.group(5)), 'y': int(m.group(6)),
                      'p': p[0] if p else None, 'b': p[1] if len(p) > 1 else None}
    return sonuc


def kodlar(yol):
    """{ÖSYM kodu: nitelik kodları}: teşkilat ve sayıdan sonraki dört haneliler."""
    sonuc = {}
    for kod, l in bloklar(satirlar(yol)):
        yer = next((i for i, s in enumerate(l) if re.search(r'\b(TAŞRA|MERKEZ)(\s+\d+)?$', s)), None)
        if yer is not None:
            kalan = [p for s in l[yer:] for p in s.split()][:8]
            sonuc[kod] = tuple(sorted(p for p in kalan if DORT.match(p) and p[0] in '2347'))
    return sonuc


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    donem, onceki, klasor = argv[0], argv[1], Path(argv[2])
    hedef = KOK / 'docs' / 'puanlar' / f'saglik-{donem}.json'
    veri = json.loads(hedef.read_text(encoding='utf-8'))
    with ProcessPoolExecutor(6) as havuz:
        mm = [havuz.submit(puanlar, str(klasor / f'mm-{d}.pdf')) for d in DUZEYLER]
        nit = [havuz.submit(kodlar, str(klasor / f'e-{d}.pdf')) for d in DUZEYLER]
        mm, nit = {d: f.result() for d, f in zip(DUZEYLER, mm)}, {d: f.result() for d, f in zip(DUZEYLER, nit)}
    veri['taban'] = {'donem': onceki}
    for d in DUZEYLER:
        eksik = [k for k in mm[d] if not nit[d].get(k)]
        for k in eksik:   # ünvanın bütün kadroları aynı kodu istiyorsa eksik satırın kodu da odur
            olasi = {nit[d][x] for x, r in mm[d].items() if r['u'] == mm[d][k]['u'] and nit[d].get(x)}
            if len(olasi) != 1:
                raise SystemExit(f'{d}: nitelik kodu okunamadı {k}')
            nit[d][k] = olasi.pop()
        kadro, unvan = {}, defaultdict(lambda: {'n': 0, 'p': None, 'b': None, 'il': {}})
        for k, r in mm[d].items():
            v = unvan[r['u'] + '|' + '+'.join(nit[d].get(k) or ('?',))]
            v['n'] += r['n']
            if r['p'] is None:
                continue
            a = (anahtar(r['ku']), r['il'], anahtar(r['u']), nit[d].get(k))
            kadro[a] = min(r['p'], kadro.get(a, 999))
            v['p'], v['b'] = min(r['p'], v['p'] or 999), max(r['b'] or r['p'], v['b'] or 0)
            il = v['il'].setdefault(r['il'], [999, 0])
            il[0], il[1] = min(il[0], r['p']), il[1] + r['n']
        var = 0
        for r in veri['kadrolar'][d]:
            r.pop('tb', None)
            p = kadro.get((anahtar(r['ku']), r['il'], anahtar(r['u']), tuple(sorted(r['o']))))
            if p:
                r['tb'], var = [onceki, p], var + 1
        veri['taban'][d] = dict(sorted(unvan.items(), key=lambda x: -x[1]['n']))
        print(f'{d}: {len(mm[d])} kadro, {sum(r["n"] for r in mm[d].values())} kontenjan, {sum(r["y"] for r in mm[d].values())} yerleşen, '
              f'nitelik kodu bulunamayan {len(eksik)}; tabanı eklenen {var}/{len(veri["kadrolar"][d])}')
    hedef.write_text(json.dumps(veri, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
