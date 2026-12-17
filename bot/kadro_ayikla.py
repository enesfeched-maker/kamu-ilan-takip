"""ÖSYM tercih kılavuzundaki açılan kadroları siteye hazırlar (yerelde elle çalıştırılır; ÖSYM, GitHub sunucularını engeller).

    python bot/kadro_ayikla.py 2026-2 "C:/.../kılavuz PDF klasörü"

Klasörde yeni_donem.KILAVUZ adlarıyla kılavuz belgeleri durur. Çıktı: docs/puanlar/acilan-<dönem>.json (acilan_kadrolar.py okur).
Her satır kılavuz tablosundan birebir gelir. 'tb' (geçmiş taban) yalnız aynı kurum + il + teşkilat + ünvan için ve kabul edilen
bölümler ortak, cinsiyet / belge şartları (1xxx, 6xxx kodları) aynıysa yazılır; benzeri yoksa boş kalır, tahmin yapılmaz.
Eski dönemlerin şartları yeni_donem.HAM altındaki eski kılavuz tablolarından okunur. Satır sayısı, ardışık ÖSYM kodu ve nitelik kodları doğrulanır."""
import json
import re
import sys
from pathlib import Path

import nitelik_ayikla as na
from puan_ayikla import KOK, pdf_metni

TABLO = {'lisans': 'TABLO_3', 'onlisans': 'TABLO_2', 'ortaogretim': 'TABLO_1'}
KOD = re.compile(r'\d{9}')
BELGE_KODLARI = {str(n) for a in (1000, 6000) for n in range(a, a + 1000)}   # cinsiyet, sertifika, sürücü belgesi, güvenlik kimliği, temizlik


def kucuk(s):
    return ' '.join(str(s or '').replace('I', 'ı').replace('İ', 'i').lower().split())


def tablo_satirlari(yol):
    """Kılavuz tablosunun satırları (sözlük listesi); sütun adları ilk sayfadaki başlıktan okunur."""
    import fitz
    satirlar, bas = [], None
    for sayfa in fitz.open(yol):
        for tablo in sayfa.find_tables().tables:
            for r in tablo.extract():
                r = [' '.join((c or '').split()) for c in r]
                if any('SBB' in c for c in r):
                    bas = {ad: n for n, ad in enumerate(r)}
                elif KOD.fullmatch(r[0] or '') and bas:
                    al = lambda ad: r[bas[ad]] if ad in bas else ''
                    satirlar.append({'k': r[0], 'ku': al('KURUM ADI'), 'is': al('İSTİHDAM ŞEKLİ'), 'u': al('KADRO-ÜNVANI'), 'il': al('İL'),
                                     'ic': al('İLÇE'), 't': al('TEŞKİLAT'), 'n': int(al('ADET')), 'nit': [c for c in r[bas['Nit1']:] if c]})
    return satirlar


def ozel_kosullar(sayfalar):
    """{kod: metin}; sayfa başlığı ve numarası atılır."""
    sonuc, kod = {}, None
    for sayfa in sayfalar:
        for satir in sayfa.splitlines():
            satir = ' '.join(satir.split())
            if re.fullmatch(r'\d{4}', satir):
                kod = satir
                sonuc[kod] = ''
            elif kod and satir and not re.fullmatch(r'\d{1,2}|Kodu( Nitelik Adı)?|Nitelik (Adı|Kodları.*)|.*Özel Koşullar', satir):
                sonuc[kod] = (sonuc[kod] + ' ' + satir).strip()
    return sonuc


def dogrula(duzey, satirlar, tanimli):
    kodlar = [int(r['k']) for r in satirlar]
    if not kodlar or any(b - a != 7 for a, b in zip(kodlar, kodlar[1:])):
        raise SystemExit(f'{duzey}: ÖSYM kodları ardışık değil; tabloda okunamayan satır var')
    for r in satirlar:
        if r['n'] < 1 or not r['nit'] or not (r['ku'] and r['u'] and r['il']):
            raise SystemExit(f'{duzey} {r["k"]}: eksik alan {r}')
        if [c for c in r['nit'] if c not in tanimli]:
            raise SystemExit(f'{duzey} {r["k"]}: tanımı bulunmayan nitelik kodu {r["nit"]}')


def gecmis_taban(r, gecmis, tanim):
    """(dönem, taban): en yeni dönemdeki en yakın kadro. Önce aynı nitelik kümesi, yoksa ortak nitelik; ikisi de yoksa None."""
    benim, sartim = set(r['o']), {c for c in r['s'] if c in BELGE_KODLARI}
    for donem in sorted(gecmis, reverse=True):
        adaylar, eski = [], gecmis[donem][1]
        for e in gecmis[donem][0].get((kucuk(r['ku']), kucuk(r['il']), kucuk(r['t']), kucuk(r['u'])), []):
            ortak = [c for c in benim & set(e.get('nit') or []) if set(tanim[c]['b'] or ['*']) & set(eski.get(c) or [])]
            if ortak and e['belge'] == sartim:
                adaylar.append((set(e['nit']) != benim, e['min']))
        if adaylar:
            return [donem, min(adaylar)[1]]
    return None


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    donem, klasor = argv[0], Path(argv[1])
    sart = ozel_kosullar(pdf_metni(klasor / 'Ozel_Kosullar.pdf'))
    from yeni_donem import DUZEYLER, HAM
    cikti = {'donem': donem, 'sart': {}, 'kadrolar': {}, 'nit': {}, 'bolum': {}}
    for duzey, (nit_adi, prog_adi) in na.BELGELER.items():
        orta = duzey == 'ortaogretim'
        tanim = (na.orta_nitelik_tanimlari if orta else na.nitelik_tanimlari)(pdf_metni(klasor / nit_adi))
        program = (na.orta_alan_listesi if orta else na.program_listesi)(pdf_metni(klasor / prog_adi))
        satirlar = tablo_satirlari(next(klasor.glob(TABLO[duzey] + '_*.pdf')))
        dogrula(duzey, satirlar, set(tanim) | set(sart))
        puan = json.loads((KOK / 'docs' / 'puanlar' / f'{duzey}.json').read_text(encoding='utf-8'))['donemler']
        eski_nit = json.loads((KOK / 'docs' / 'puanlar' / f'{duzey}-bolum.json').read_text(encoding='utf-8'))['nitelikler']
        gecmis = {}
        for d, kayitlar in puan.items():
            g = gecmis.setdefault(d, ({}, eski_nit.get(d) or {}))[0]
            belge = na.kilavuz_nitelikleri(pdf_metni(HAM / DUZEYLER[duzey] / 'kılavuz' / f'{d}.pdf'), BELGE_KODLARI)
            for e in kayitlar:
                if e.get('min') is not None and e['kod'] in belge:
                    e['belge'] = set(belge[e['kod']])
                    g.setdefault(tuple(kucuk(e[a]) for a in ('kurum', 'il', 'teskilat', 'unvan')), []).append(e)
        kullanilan = {}
        for r in satirlar:
            r['o'] = [c for c in r['nit'] if c in tanim]
            r['s'] = [c for c in r.pop('nit') if c not in tanim]
            for c in r['o']:
                kullanilan[c] = {'m': tanim[c]['m'], 'b': tanim[c]['b'] or (['*'] if tanim[c]['h'] else ['?'])}
            cikti['sart'].update({c: sart[c] for c in r['s']})
            tb = gecmis_taban(r, gecmis, tanim)
            if tb:
                r['tb'] = tb
        adlar = {}
        for c, v in kullanilan.items():
            for b in v['b']:
                if b.endswith('-*'):   # ortaöğretim: alanın tüm dalları
                    adlar.update({p: a for p, a in program.items() if p.startswith(b[:-1])})
                elif b in program:
                    adlar[b] = program[b]
        cikti['kadrolar'][duzey], cikti['nit'][duzey] = satirlar, dict(sorted(kullanilan.items()))
        cikti['bolum'][duzey] = dict(sorted(adlar.items(), key=lambda x: x[1]))
        print(f'{duzey}: {len(satirlar)} satır, {sum(r["n"] for r in satirlar)} kişi, geçmiş tabanı olan {sum("tb" in r for r in satirlar)}, '
              f'bölüm kodu olmayan {[r["k"] for r in satirlar if not r["o"]]}')
    hedef = KOK / 'docs' / 'puanlar' / f'acilan-{donem}.json'
    hedef.write_text(json.dumps(cikti, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{hedef.name}: {hedef.stat().st_size // 1024} KB')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))