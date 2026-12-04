"""KPSS nitelik kodu sayfaları (docs/nitelik-kodu/): her kod için hangi bölümler başvurabilir, hangi kurumlar kadro açtı, taban puanlar.

Kod -> bölüm anlamı docs/puanlar/<düzey>-bolum.json'un en yeni dönem listesinden, kullanım ve puanlar docs/puanlar/<düzey>.json'dan gelir.
Bölüm adı bağlantıları puan_sayfalari'ndaki bölüm sayfalarıyla aynı slug kuralını kullanır; hedef dosya yoksa düz metin kalır.
Kod son NITELIK_DONEM dönemde en az NITELIK_MIN_SATIR kadro satırında geçiyorsa ya da her bölüme açıksa ('*') ve ana içeriği ince_sayfa.MIN_KELIME
kelimeye ulaşıyorsa dizine girer; diğerleri açık kalır ama noindex olur, ana sayfada listelenmez. Eski dönemin kadro satırı, kodun o dönemki
bölüm adları bugünküyle aynıysa sayılır. Tamamı veriden hesaplanır; tahmin ya da sabit dolgu cümlesi yok."""
import json
import shutil
from datetime import datetime
from pathlib import Path

import analiz_sayfalari as an
import alim_sayfalari as al
import ince_sayfa
import puan_sayfalari as ps
from puan_sayfalari import esc, sayi, tam, donem_yaz, _crumbs, _tablo, _donem_anahtar

KLASOR = 'nitelik-kodu'
NITELIK_MIN_SATIR = 3     # kod son NITELIK_DONEM dönemde bu kadar kadro satırında geçmiyorsa ('*' hariç) sayfa noindex
NITELIK_DONEM = 3
TABLO_DONEM = 4           # kadro tablosu son bu kadar yerleştirme dönemini kapsar
SATIR_N = 150             # kadro tablosunda en çok satır
KAYNAK = 'Kaynak: ÖSYM KPSS tercih kılavuzu nitelik kodları ve yerleştirme sayısal bilgileri ({donem}). Yeni kılavuzda kodlar değişebilir.'
KAYNAK_HUB = 'Kaynak: ÖSYM KPSS tercih kılavuzu nitelik kodları ve yerleştirme sayısal bilgileri.'
REHBER ='rehber/kpss-nitelik-kodu-nasil-okunur/'
DUZEYLER = (('lisans', 'Lisans', '4xxx'), ('onlisans', 'Önlisans', '3xxx'), ('ortaogretim', 'Ortaöğretim', '2xxx'))


def _json(yol):
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def duzey_baglami(docs, duzey, veri):
    """Bir düzeyin nitelik bilgileri: {'harita': {kod: liste}, 'donem': kılavuz dönemi, 'kullanim': {kod: {dönem: [satır]}},
    'son': son puan dönemi, 'son_n': dizin için bakılan dönemler, 'adlar': kod -> sıralı bölüm anahtarları, 'gorunen': anahtar -> ad, 'slug': anahtar -> bölüm sayfası slug'ı}.
    bolum.json yoksa ya da nitelik listesi boşsa None."""
    bv = _json(Path(docs) / 'puanlar' / f'{duzey}-bolum.json')
    if not bv or not bv.get('nitelikler'):
        return None
    donem = max(bv['nitelikler'], key=_donem_anahtar)
    harita = bv['nitelikler'][donem] or {}
    if not harita:
        return None
    gruplar = ps.bolum_gruplari(bv)
    kod_bolum = {k: ad for ad, o in gruplar.items() for k in o['kodlar']}
    tum = list(kod_bolum)
    tum_nit = bv['nitelikler']
    adlar_onbellek, uyum = {}, {}

    def bolum_adlari(liste):
        anahtar = tuple(liste)
        if anahtar not in adlar_onbellek:
            adlar_onbellek[anahtar] = ('*' in liste, frozenset(ps._liste_bolumleri(liste, kod_bolum, tum)))
        return adlar_onbellek[anahtar]

    def ayni_anlam(d, kod):
        """Kod, d döneminde de bugünkü bölüm adlarını kabul ediyorsa (ya da ikisinde de '*') True; d'de kaydı yoksa False.
        Eski dönemin satırı, kodun o dönemki anlamı bugünkünden farklıysa bu sayfaya girmez."""
        if (d, kod) not in uyum:
            eski = (tum_nit.get(d) or {}).get(kod)
            if eski is None:
                uyum[(d, kod)] = False
            else:
                (y1, a1), (y2, a2) = bolum_adlari(eski), bolum_adlari(harita[kod])
                uyum[(d, kod)] = (y1 and y2) or (y1 == y2 and a1 == a2)
        return uyum[(d, kod)]

    kullanim = {}
    for d, satirlar in veri['donemler'].items():
        for r in satirlar:
            for n in r.get('nit') or []:
                n = str(n)
                if n in harita and ayni_anlam(d, n):
                    kullanim.setdefault(n, {}).setdefault(d, []).append(r)
    puan_donemleri = sorted((d for d, rows in veri['donemler'].items() if rows), key=_donem_anahtar)
    ozel, _, _ = ps.bolum_satirlari(veri, bv)
    secili = ps.bolum_slug_adlari(ozel)
    sl = ps.benzersiz_sluglar([gruplar[b]['ad'] for b in secili])
    return {'harita': harita, 'donem': donem, 'kullanim': kullanim,
            'son': puan_donemleri[-1] if puan_donemleri else None, 'son_n': puan_donemleri[-NITELIK_DONEM:], 'tablo_n': puan_donemleri[-TABLO_DONEM:],
            'adlar': lambda liste: sorted(ps._liste_bolumleri(liste, kod_bolum, tum), key=ps._tr_anahtar),
            'gorunen': {b: ps.baslik_hali(g['ad']) for b, g in gruplar.items()},
            'slug': {b: sl[gruplar[b]['ad']] for b in secili}}


def kod_bilgisi(kod, ctx):
    liste = ctx['harita'][kod]
    yildiz = '*' in liste
    kul = ctx['kullanim'].get(kod, {})
    son = kul.get(ctx['son'], []) if ctx['son'] else []
    tablo = [(d, r) for d in sorted(ctx['tablo_n'], key=_donem_anahtar, reverse=True) for r in kul.get(d, [])]
    tablo.sort(key=lambda x: (tuple(-v for v in _donem_anahtar(x[0])), x[1]['min'] if isinstance(x[1].get('min'), (int, float)) else 1e9,
                              str(x[1].get('kurum')), str(x[1].get('unvan'))))
    return {'yildiz': yildiz, 'adlar': [] if yildiz else ctx['adlar'](liste), 'kul': kul, 'son': son, 'tablo': tablo, 'tablo_n': ctx['tablo_n'],
            'dizin': yildiz or sum(len(kul.get(d, [])) for d in ctx['son_n']) >= NITELIK_MIN_SATIR}


def _aralik(donemler):
    return donem_yaz(donemler[0]) if len(donemler) == 1 else f'{donem_yaz(donemler[0])}–{donem_yaz(donemler[-1])}'


def sorular(kod, ad, bilgi):
    """Kısa cevaplar. Sayılar son TABLO_DONEM dönemin toplamıdır: dönem dönem tablosundaki tek dönemlik satırları tekrarlamaz."""
    sc = [(f'{kod} nitelik kodu nedir?',
           f'{ad} kadroları için ÖSYM kılavuzunda tanımlı nitelik kodudur; kadroya hangi bölüm mezunlarının başvurabileceğini belirler.')]
    rows = [r for _, r in bilgi['tablo']]
    if len({d for d, _ in bilgi['tablo']}) > 1:   # satırlar tek dönemdeyse sayılar 'Dönem dönem' tablosundaki o dönemin satırıyla aynı: tekrarlanmaz
        aralik = _aralik(bilgi['tablo_n'])
        kont, yer = sum(r.get('kontenjan') or 0 for r in rows), sum(r.get('yerlesen') or 0 for r in rows)
        sc.append((f'{kod} nitelik kodu ile kaç kadro alındı?',
                   f'{aralik} yerleştirmelerinde {kod} kodlu toplam {tam(len(rows))} kadroda {tam(kont)} kontenjan vardı'
                   + (f'; {tam(yer)} kişi yerleşti.' if yer else '.')))
        mins = ps._puanlar(rows, 'min')
        if mins:
            sc.append((f'{kod} nitelik kodunun taban puanı kaç?',
                       f'{aralik} yerleştirmelerinde ortalama taban puan {sayi(an.medyan(rows))}, en düşük {sayi(min(mins))}.'))
    return sc


def nitelik_sayfasi(base, kod, duzey, ad, ctx, bilgi, docs, sluglar, guncelleme):
    """(canonical, html)."""
    import kurum_sayfasi as ks
    kok = '../../'
    adlar = bilgi['adlar']
    if bilgi['yildiz']:
        giris = f'{kod}, {ad.lower()} programlarının herhangi birinden mezun olanların başvurabildiği nitelik kodudur.'
    elif len(adlar) == 1:
        giris = f'{kod} nitelik kodlu kadrolara şu bölümden mezun olanlar başvurabilir.'
    elif adlar:
        giris = f'{kod} nitelik kodlu kadrolara şu {tam(len(adlar))} bölümden mezun olanlar başvurabilir.'
    else:
        giris = f'{kod} nitelik kodu için kılavuzda bölüm kaydı yok.'
    bolumler = ''
    if adlar:
        def bolum_html(b):
            s = ctx['slug'].get(b)
            g = esc(ctx['gorunen'][b])
            return f'<a href="{kok}{ps.KLASOR}/{duzey}/bolumler/{esc(s)}/">{g}</a>' if s and al.dosya_var(docs, ps.KLASOR, duzey, 'bolumler', s) else g
        bolumler += al.bolum('Başvurabilen bölümler', '<ul>' + ''.join(f'<li>{bolum_html(b)}</li>' for b in adlar) + '</ul>')
    tablo_rows, donem = bilgi['tablo'], ctx['son']
    if donem:
        baslik = 'Bu kodlu kadrolar'   # dönem aralığı kısa cevapta ve tablonun Dönem sütununda
        if tablo_rows:
            def kadro_html(r):
                u = ' '.join(str(r.get('unvan') or '').split())
                g = esc(ps.baslik_hali(u)) if u else '—'
                s = (sluglar.get(duzey) or {}).get(u) if u else None
                return f'<a href="{kok}{ps.KLASOR}/{duzey}/{esc(s)}/">{g}</a>' if s and al.dosya_var(docs, ps.KLASOR, duzey, s) else g

            def kurum_html(r):
                g = esc(ps._kurum(r.get('kurum')))
                s = ks.kurum_slug(r['kurum']) if r.get('kurum') else ''
                return f'<a href="{kok}kurum/{esc(s)}/">{g}</a>' if s and al.dosya_var(docs, 'kurum', s) else g
            tablo = _tablo(['Kadro (ünvan)', 'Kurum', 'İl', 'Dönem', 'Kontenjan', 'Taban puan'],
                           [[kadro_html(r), kurum_html(r), esc(ps._duzgun(r.get('il'))), esc(donem_yaz(d)), tam(r.get('kontenjan') or 0), ps._p(r.get('min'))]
                            for d, r in tablo_rows[:SATIR_N]])
            kisik = f'<p class="kp-note">En yeni dönemden başlayarak ilk {SATIR_N} kadro gösteriliyor.</p>' if len(tablo_rows) > SATIR_N else ''
            bolumler += al.bolum(baslik, tablo + kisik)
        else:
            bolumler += al.bolum(baslik, f'<p>{esc(_aralik(bilgi["tablo_n"]))} yerleştirmelerinde {esc(kod)} kodlu kadro yok.</p>')
    if bilgi['kul']:
        satirlar = []
        for d in sorted(bilgi['kul'], key=_donem_anahtar, reverse=True):
            o = ps._ozet(bilgi['kul'][d])
            satirlar.append([esc(donem_yaz(d)), tam(o['kadro']), tam(o['kontenjan']), ps._p(o['ort']), ps._p(o['min'])])
        bolumler += al.bolum('Dönem dönem', _tablo(['Dönem', 'Kadro satırı', 'Kontenjan', 'Ortalama taban puan', 'En düşük puan'], satirlar))
    bolumler += ps._soru_bolumu(sorular(kod, ad, bilgi))
    bolumler += al.bolum('Devamı', f'<p><a href="{kok}{REHBER}">Nitelik kodu nasıl okunur? →</a> · <a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p>')
    kaynak = KAYNAK.format(donem=donem_yaz(donem or ctx['donem']))
    alt = f'<p class="kp-note">{esc(kaynak)} Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: {esc(guncelleme)}</p>'
    h1 = f'{kod} Nitelik Kodu ile Alım Yapan Kurumlar'
    # dönem ifadesi kısa cevaplarla aynı: son TABLO_DONEM yerleştirmenin aralığı
    zaman = (f'{_aralik(bilgi["tablo_n"])} yerleştirmelerinde' if len(bilgi['tablo_n']) > 1
             else f'{donem_yaz(donem or ctx["donem"])} yerleştirmesinde')
    aciklama = f'{kod} nitelik kodu: hangi bölümler başvurabilir, {zaman} kaç kadro ve taban puanları.'
    kirinti = [('Ana sayfa', base), ('Nitelik kodları', base + KLASOR + '/'), (kod, f'{base}{KLASOR}/{ks_slug(kod)}/')]
    icerik = (al.hero(_crumbs(kok, [('Nitelik kodları', '../'), (kod, None)]), 'Nitelik kodu', h1, giris)
              + f'<main id="icerik" class="wrap kp-main">{bolumler}{alt}</main>')
    return al.sayfa(base, KLASOR, ks_slug(kod) + '/', h1, aciklama, kirinti, icerik, dizin=bilgi['dizin'])


def ks_slug(kod):
    from kurum_sayfasi import _ascii_slug
    return _ascii_slug(str(kod)) or 'kod'


def hub_sayfasi(base, tablolar, guncelleme):
    """tablolar: [(düzey adı, ön ek, dönem, [(kod, kapsam, kadro sayısı)])] — yalnız dizindeki kodlar."""
    kok = '../'
    baslik = 'KPSS Nitelik Kodları ve Alım Yapan Kurumlar'
    toplam = ', '.join(f'{ad.lower()} {tam(len(satirlar))}' for ad, _, _, satirlar in tablolar if satirlar)
    giris = f'Kadroların aradığı nitelik kodları ve hangi bölümlere açık olduğu: {toplam} kod.' if toplam else 'Nitelik kodları ve hangi bölümlere açık olduğu.'
    govde = ''
    for ad, on, donem, satirlar in tablolar:
        if not satirlar:
            continue
        govde += al.bolum(f'{ad} nitelik kodları ({on})', _tablo(['Kod', 'Kapsam', f'{donem_yaz(donem)} kadro sayısı'],
                                                               [[f'<a href="{esc(ks_slug(k))}/">{esc(k)}</a>', esc(kap), tam(n)] for k, kap, n in satirlar]))
    govde += f'<section class="bolum"><p><a href="{kok}{REHBER}">Nitelik kodu nasıl okunur? →</a></p></section>'
    alt = f'<p class="kp-note">{esc(KAYNAK_HUB)} Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: {esc(guncelleme)}</p>'
    aciklama = f'KPSS nitelik kodları: her kodun hangi bölümlere açık olduğu, kaç kadro açıldığı ve taban puanları. {toplam[0].upper() + toplam[1:]} kod.' if toplam else baslik
    icerik = (al.hero(_crumbs(kok, [('Nitelik kodları', None)]), 'Nitelik kodu', baslik, giris)
              + f'<main id="icerik" class="wrap kp-main">{govde}{alt}</main>')
    return al.sayfa(base, KLASOR, '', baslik, aciklama, [('Ana sayfa', base), ('Nitelik kodları', base + KLASOR + '/')], icerik)


def yaz(docs, base, simdi=None, kodlar=None):
    """docs/nitelik-kodu/ altını baştan yazar; site haritasına girecek adresleri döndürür (hub önce).
    `kodlar` verilirse yalnız bu kodların sayfaları yazılır (testler için hızlı yol)."""
    docs = Path(docs)
    simdi = (simdi or datetime.now(an.TR)).astimezone(an.TR)
    if not base.endswith('/'):
        base += '/'
    shutil.rmtree(docs / KLASOR, ignore_errors=True)
    veriler = an._veriler(docs)
    sluglar = an._slug_haritasi(veriler)
    guncelleme = an._tarih_yazi(simdi.date())
    yazilan, tablolar, adresler = set(), [], []
    for duzey, ad, on in DUZEYLER:
        if duzey not in veriler:
            continue
        ctx = duzey_baglami(docs, duzey, veriler[duzey][1])
        if not ctx:
            continue
        satirlar = []
        for kod in sorted(ctx['harita'], key=lambda k: (len(k), k)):
            if kod in yazilan or (kodlar is not None and kod not in kodlar):
                continue
            yazilan.add(kod)
            bilgi = kod_bilgisi(kod, ctx)
            url, html = nitelik_sayfasi(base, kod, duzey, ad, ctx, bilgi, docs, sluglar, guncelleme)
            if bilgi['dizin'] and ince_sayfa.ana_kelime_sayisi(html) < ince_sayfa.MIN_KELIME:
                # ince sayfa kalkanı bunu zaten haritadan çıkarırdı: baştan noindex yazılır, ana sayfa listesine ve sayısına girmez
                bilgi['dizin'] = False
                url, html = nitelik_sayfasi(base, kod, duzey, ad, ctx, bilgi, docs, sluglar, guncelleme)
            hedef = docs / KLASOR / ks_slug(kod) / 'index.html'
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_text(html, encoding='utf-8')
            if bilgi['dizin']:
                adresler.append(url)
                if bilgi['yildiz']:
                    kapsam = f'Tüm {ad.lower()} bölümleri'
                elif len(bilgi['adlar']) == 1:
                    kapsam = ctx['gorunen'][bilgi['adlar'][0]]
                else:
                    kapsam = f'{tam(len(bilgi["adlar"]))} bölüm' if bilgi['adlar'] else '—'
                satirlar.append((kod, kapsam, len(bilgi['son'])))
        tablolar.append((ad, on, ctx['son'] or ctx['donem'], satirlar))
    if not tablolar:
        return []
    url, html = hub_sayfasi(base, tablolar, guncelleme)
    (docs / KLASOR / 'index.html').write_text(html, encoding='utf-8')
    return [url] + adresler
