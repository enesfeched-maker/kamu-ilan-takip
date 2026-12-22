"""Trend metninin denetçisi (20 Aralık 2026): yazan rutinden ayrı bir Claude rutini metni okur, yayınlar, düzeltir ya da siler.

Kullanıcı onayı yoktur. Akış:
  1. trend-icerik.yml yeni taslağı alınca `istek` komutu bekleyen taslakları GÜNCEL kaynaklarıyla sosyal/trend-denetim-istek.json'a yazar.
     Dosyanın main'e gelmesi denetçi rutinini uyandırır (sosyal/trend-denetci-talimat.md).
  2. Denetçi her soru için karar verir: yayinla, duzelt ya da sil. `kaydet` denetler, sosyal/trend-karar.json olur (trend-karar-* dalı).
  3. trend-icerik.yml kararı main'deki kodla yeniden denetler (`al`), metni yayınlar ya da siler.
Denetçi çalışmazsa taslak yayınlanmaz; sonraki tarama isteği yeniler, 30 saati geçerse bekçi haber verir.

  python bot/trend_denetci.py istek                     # iş akışı
  python bot/trend_denetci.py kaydet trend-is/karar.json # denetçi rutini
  python bot/trend_denetci.py al <karar.json>            # iş akışı"""
import sys
from datetime import datetime
from pathlib import Path

import trend_icerik as ti

ISTEK = ti.ROOT / 'sosyal' / 'trend-denetim-istek.json'
KARAR = ti.ROOT / 'sosyal' / 'trend-karar.json'
KARARLAR = {'yayinla', 'duzelt', 'sil'}


def guncel_ilanlar(simdi):
    """Yazarın kaynağıyla aynı ilanlar: elle girilen kadro ve koşullar uygulanmış, kopyalar birleşmiş, yalnız açık olanlar.
    Ham ilanlar.json okununca bu alanlar boş geliyor, denetçi doğru cevapları 'kaynakta yok' diye siliyordu (20–22 Aralık 2026)."""
    import sosyal_motor as m
    return m.acik_ilanlar(m.ilanlari_yukle(), simdi)


def bekleyenler(kayitlar, simdi):
    """Süresi dolmamış taslaklar."""
    return [k for k in kayitlar if k['durum'] == 'taslak' and k['bitis'] >= simdi.date().isoformat()]


def istek_hazirla(kayitlar, ilanlar, simdi, indir=ti.site_indir):
    """Bekleyen taslaklar + kaynakların şimdiki hâli. Taslak yoksa None. Artık bulunmayan kaynak boş kalır (denetçi siler)."""
    harita, sayfalar = {i.get('id'): i for i in ilanlar}, {}

    def sayfa(yol):
        if yol not in sayfalar:
            try:
                sayfalar[yol] = ti.sayfa_metni(indir(yol))
            except Exception as hata:
                print(f'Sayfa okunamadı ({yol}): {str(hata)[:80]}', file=sys.stderr)
                sayfalar[yol] = None
        return sayfalar[yol]
    metinler = []
    for k in bekleyenler(kayitlar, simdi):
        hedef = sayfa(k['sayfa'])
        if not hedef:      # site o an açılmadı: metin beklesin, sonraki istekte yeniden denenir
            continue
        kaynak = {k['sayfa']: hedef[0]}
        for ad in dict.fromkeys(s['kaynak'] for s in k['sorular']):
            if ad in harita:
                kaynak[ad] = ti.ilan_metni(harita[ad])
            elif '://' not in ad and ad.endswith('/') and sayfa(ad):
                kaynak[ad] = sayfa(ad)[0]
        metinler.append({**{a: k[a] for a in ('istek', 'konu', 'ad', 'sayfa', 'bitis', 'neden', 'sorular')},
                         'mevcut_sorular': hedef[1], 'kaynaklar': kaynak})
    return {'zaman': simdi.isoformat(timespec='seconds'), 'metinler': metinler} if metinler else None


def _metin_karari(m, karar, simdi):
    """Tek metnin kararı: (yeni alanlar, hatalar)."""
    verilen = {s.get('soru'): s for s in karar.get('sorular') or [] if isinstance(s, dict)}
    h, kalan, gunluk = [], [], []
    for s in m['sorular']:
        c = verilen.pop(s['soru'], None)
        if not c or c.get('karar') not in KARARLAR:
            h.append(f"karar yok (yayinla, duzelt ya da sil): {s['soru']}")
            continue
        neden = str(c.get('neden') or '').strip()[:300]
        if not neden:
            h.append(f"neden boş: {s['soru']}")
        gunluk.append({'soru': s['soru'], 'karar': c['karar'], 'neden': neden})
        if c['karar'] == 'yayinla':
            kalan.append(s)
        elif c['karar'] == 'duzelt':
            kalan.append({'soru': c.get('yeni_soru') or s['soru'], 'cevap': c.get('yeni_cevap') or s['cevap'],
                          'kaynak': c.get('yeni_kaynak') or s['kaynak'], 'alinti': c.get('yeni_alinti') or s['alinti']})
    h += [f'bu soru metinde yok: {s}' for s in verilen]
    if h:
        return None, h
    if not kalan:
        return {'durum': 'silindi', 'denetim': gunluk}, []
    # Yayına giren her metin, yazarınkiyle aynı kurallardan güncel kaynakla bir kez daha geçer.
    kayit, h = ti.denetle({'konu': m['konu'], 'neden': m['neden'], 'bitis': karar.get('bitis') or m['bitis'], 'sorular': kalan},
                          {**m, 'zaman': m['istek']}, simdi)
    if h:
        return None, h
    return {'durum': 'yayinda', 'onay': 'denetci', 'sorular': kayit['sorular'], 'bitis': kayit['bitis'], 'denetim': gunluk}, []


def uygula(kayitlar, karar, istek, simdi):
    """Kararları taslaklara işler: (yeni kayıtlar, [(konu, durum)], hatalar). Hatalı metin taslak kalır, diğerleri işlenir."""
    if not isinstance(karar, dict) or not isinstance(karar.get('kararlar'), list):
        return kayitlar, [], ['Karar {"kararlar": [...]} biçiminde olmalı.']
    metinler = {m['istek']: m for m in (istek or {}).get('metinler') or []}
    verilen, yeni, sonuc, hatalar = {}, {}, [], []
    for c in karar['kararlar']:
        if not isinstance(c, dict) or c.get('istek') not in metinler:
            hatalar.append('istek alanı denetim isteğindeki bir metnin istek değeri olmalı.')
        else:
            verilen[c['istek']] = c
    for anahtar, m in metinler.items():
        if anahtar not in verilen:
            hatalar.append(f"{m['konu']}: karar yok.")
            continue
        alan, h = _metin_karari(m, verilen[anahtar], simdi)
        hatalar += [f"{m['konu']}: {x}" for x in h]
        if alan:
            yeni[anahtar] = alan
    cikti = []
    for k in kayitlar:
        if k['durum'] == 'taslak' and k['istek'] in yeni:
            k = {**k, **yeni[k['istek']]}
            sonuc.append((k['konu'], k['durum']))
        cikti.append(k)
    return cikti, sonuc, hatalar


def main(arg):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    from site_uret import TR
    simdi = datetime.now(TR)
    kayitlar = (ti._oku(ti.ICERIK) or {}).get('kayitlar') or []
    if arg == ['istek']:
        istek = istek_hazirla(kayitlar, guncel_ilanlar(simdi), simdi)
        if istek:
            ti._yaz(ISTEK, istek)
        print(f"Denetim bekleyen metin: {len(istek['metinler']) if istek else 0}")
        return 0
    if len(arg) == 2 and arg[0] in ('kaydet', 'al'):
        karar = ti._oku(arg[1])
        kayitlar, sonuc, hatalar = uygula(kayitlar, karar, ti._oku(ISTEK), simdi)
        for h in hatalar:
            print('Hata: ' + h)
        if arg[0] == 'kaydet':
            if hatalar:
                return 1
            ti._yaz(KARAR, karar)
        elif sonuc:
            ti._yaz(ti.ICERIK, {'kayitlar': kayitlar})
        for konu, durum in sonuc:
            print(f'{konu}: {durum}')
        return 1 if hatalar else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
