"""KPSS nitelik kodu sayfaları (docs/nitelik-kodu/): her kod için hangi bölümler başvurabilir, hangi kurumlar kadro açtı, taban puanlar.

Kod -> bölüm anlamı docs/puanlar/<düzey>-bolum.json'un en yeni dönem listesinden, kullanım ve puanlar docs/puanlar/<düzey>.json'dan gelir.
Bölüm adı bağlantıları puan_sayfalari'ndaki bölüm sayfalarıyla aynı slug kuralını kullanır; hedef dosya yoksa düz metin kalır.
Kod son NITELIK_DONEM dönemde en az NITELIK_MIN_SATIR kadro satırında geçiyorsa ya da her bölüme açıksa ('*') ve ana içeriği ince_sayfa.MIN_KELIME
kelimeye ulaşıyorsa dizine girer; incelenen kodlarda iki farklı puanlı kadro karşılaştırması da satır koşulunu karşılar. Diğerleri açık kalır ama noindex olur, ana sayfada listelenmez. Eski dönemin kadro satırı, kodun o dönemki
bölüm adları bugünküyle aynıysa sayılır. Yeni çıkan tercih kılavuzunun kadroları ve kodun resmî anlamı docs/puanlar/acilan-<dönem>.json'dan gelir;
o dönemin taban puanları açıklanınca kadro tablosu kalkar, anlam kalır. Tamamı veriden hesaplanır; tahmin ya da sabit dolgu cümlesi yok."""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import acilan_kadrolar as ak
import analiz_sayfalari as an
import alim_sayfalari as al
import ince_sayfa
import puan_sayfalari as ps
import saglik_alimi
from puan_sayfalari import esc, sayi, tam, donem_yaz, _crumbs, _tablo, _donem_anahtar

KLASOR = 'nitelik-kodu'
NITELIK_MIN_SATIR = 3     # kod son NITELIK_DONEM dönemde bu kadar kadro satırında geçmiyorsa ('*' hariç) sayfa noindex
NITELIK_DONEM = 3
TABLO_DONEM = 4           # kadro tablosu son bu kadar yerleştirme dönemini kapsar
SATIR_N = 150             # kadro tablosunda en çok satır
ACILAN_N = 100            # yeni kılavuzun kadro tablosunda en çok satır; tamamı merkezi atama sayfasında
ANLAM_SINIRI = 220        # resmî anlam bundan uzunsa girişte değil kısa cevapta yazılır
BOLUM_ONCE = 20           # bu kadar bölüme kadar liste kadro tablosunun üstünde: telefonda tablo satırları karta dönüşür, altta kalan liste görülmez
KAYNAK = 'Kaynak: ÖSYM KPSS tercih kılavuzu nitelik kodları ve yerleştirme sayısal bilgileri ({donem}). Yeni kılavuzda kodlar değişebilir.'
KAYNAK_HUB = 'Kaynak: ÖSYM KPSS tercih kılavuzu nitelik kodları ve yerleştirme sayısal bilgileri.'
REHBER ='rehber/kpss-nitelik-kodu-nasil-okunur/'
DUZEYLER = (('lisans', 'Lisans', '4xxx'), ('onlisans', 'Önlisans', '3xxx'), ('ortaogretim', 'Ortaöğretim', '2xxx'))


def _json(yol):
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def acilan_verisi(docs):
    """En yeni tercih kılavuzunun kadroları (acilan-<dönem>.json) ya da None."""
    donem = ak.son_donem(docs)
    return _json(Path(docs) / 'puanlar' / f'acilan-{donem}.json') if donem else None


def _ara_buyuk(ad):
    """'Mütercim-tercümanlık (almanca)' -> 'Mütercim-Tercümanlık (Almanca)'."""
    return re.sub(r'(?<=[-(])[a-zçğıöşü]', lambda m: {'i': 'İ', 'ı': 'I'}.get(m.group(), m.group().upper()), ad).replace('(Dkk)', '(DKK)')


def duzey_baglami(docs, duzey, veri, acilan=None):
    """Bir düzeyin nitelik bilgileri: {'harita': {kod: liste}, 'donem': kılavuz dönemi, 'kullanim': {kod: {dönem: [satır]}},
    'son': son puan dönemi, 'son_n': dizin için bakılan dönemler, 'adlar': kod -> sıralı bölüm anahtarları, 'gorunen': anahtar -> ad, 'slug': anahtar -> bölüm sayfası slug'ı,
    'anlam': kod -> resmî anlam, 'yeni': puanı henüz açıklanmamış kılavuz dönemi {'donem', 'nit', 'kadro': {kod: [kadro]}, 'veri'} ya da None}.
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
    sayfalar = ps.bolum_sayfalari(ozel, gruplar, duzey)
    son = puan_donemleri[-1] if puan_donemleri else None
    anlam, yeni = {}, None
    if acilan:
        nit, d_ac = (acilan.get('nit') or {}).get(duzey) or {}, _donem_anahtar(acilan['donem'])
        # kılavuz listesi acilan dosyasından yeniyse eski anlam yalnız bölümler aynı kaldıysa geçerlidir
        anlam = {k: v['m'] for k, v in nit.items() if v.get('m') and k in harita
                 and (d_ac > _donem_anahtar(donem) or bolum_adlari(v.get('b') or []) == bolum_adlari(harita[k]))}
        if not son or d_ac > _donem_anahtar(son):
            kadro = {}
            for k in (acilan.get('kadrolar') or {}).get(duzey) or []:
                for o in dict.fromkeys(k['o']):
                    kadro.setdefault(o, []).append(k)
            yeni = {'donem': acilan['donem'], 'nit': nit, 'kadro': kadro, 'veri': acilan}
    return {'harita': harita, 'donem': donem, 'kullanim': kullanim, 'anlam': anlam, 'yeni': yeni,
            'son': son, 'son_n': puan_donemleri[-NITELIK_DONEM:], 'tablo_n': puan_donemleri[-TABLO_DONEM:],
            'adlar': lambda liste: sorted(ps._liste_bolumleri(liste, kod_bolum, tum), key=ps._tr_anahtar),
            'gorunen': {b: _ara_buyuk(ps.baslik_hali(g['ad'])) for b, g in gruplar.items()},
            'slug': {b: sayfalar[ana][0] for b, (_, ana) in sayfalar.items()}}


def kod_bilgisi(kod, ctx, saglik=''):
    """saglik: Sağlık Bakanlığı alımındaki kadroların hazır bölümü (saglik_alimi.nitelik_eki) ya da ''."""
    liste, yeni = ctx['harita'][kod], ctx['yeni']
    acilan, degisti = [], False
    if yeni:
        acilan = sorted(yeni['kadro'].get(kod, []), key=lambda k: (-k['n'], ps._kucuk(k['u']), ps._kucuk(k['ku']), ps._kucuk(k['il'])))
        yeni_liste = (yeni['nit'].get(kod) or {}).get('b') or []
        # yeni kılavuz kodun kapsamını değiştirdiyse sayfa güncel bölümleri gösterir, eski kadroların önceki kapsama ait olduğunu yazar
        degisti = bool(yeni_liste) and ('*' in yeni_liste, ctx['adlar'](yeni_liste)) != ('*' in liste, ctx['adlar'](liste))
        if degisti:
            liste = yeni_liste
    yildiz = '*' in liste
    kul = ctx['kullanim'].get(kod, {})
    son = kul.get(ctx['son'], []) if ctx['son'] else []
    tablo = [(d, r) for d in sorted(ctx['tablo_n'], key=_donem_anahtar, reverse=True) for r in kul.get(d, [])]
    tablo.sort(key=lambda x: (tuple(-v for v in _donem_anahtar(x[0])), x[1]['min'] if isinstance(x[1].get('min'), (int, float)) else 1e9,
                              str(x[1].get('kurum')), str(x[1].get('unvan'))))
    return {'yildiz': yildiz, 'adlar': [] if yildiz else ctx['adlar'](liste), 'kul': kul, 'son': son, 'tablo': tablo, 'tablo_n': ctx['tablo_n'],
            'anlam': ctx['anlam'].get(kod), 'yeni': yeni, 'acilan': acilan, 'degisti': degisti, 'saglik': saglik,
            'dizin': yildiz or sum(len(kul.get(d, [])) for d in ctx['son_n']) + len(acilan) >= NITELIK_MIN_SATIR or bool(saglik)}


# Aralık 2026'da aranan, kapsamı incelenen kodlar. Boş veya anlamı değişen kayıtlar açılmaz.
KARSILASTIRMA_KODLARI = frozenset('''
2043 2049 3219 3235 3246 3261 3291 3315 4063 4482 4505 4515 4528 4529
4532 4537 4538 4541 4571 4577 4587 4596 4631 4777 4831 4849 4871
'''.split())


def yerlesim_ozeti(kod, bilgi, son):
    '''Yalnız aynı anlamdaki son dört dönemden doğrulanabilir iki ayrı tercih örneği.'''
    if kod not in KARSILASTIRMA_KODLARI or bilgi['degisti'] or not bilgi['adlar']:
        return ''
    kayit = {}
    for d, r in bilgi['tablo']:
        if (all(r.get(k) for k in ('kod', 'kurum', 'il', 'unvan', 'kontenjan', 'yerlesen'))
                and isinstance(r.get('min'), (int, float)) and r['min'] > 0):
            kayit[d, r['kod']] = r
    if len(kayit) < 2:
        return ''
    donem = next(iter(kayit))[0]
    sonuclar = [(d, r) for (d, _), r in kayit.items() if d == donem]
    if len(sonuclar) < 2:
        sonuclar = [(d, r) for (d, _), r in kayit.items()]
    sonuclar.sort(key=lambda x: x[1]['min'])
    ilk, sonuncu = sonuclar[0], sonuclar[-1]
    fark = sonuncu[1]['min'] - ilk[1]['min']
    donemler = sorted({d for d, _ in sonuclar}, key=_donem_anahtar)
    iller = {r['il'] for _, r in sonuclar}
    toplam = sum(r['yerlesen'] for _, r in sonuclar)
    yer = sum(r['kontenjan'] for _, r in sonuclar)
    metin = ''
    if not bilgi['son']:
        metin += (f'<p>{donem_yaz(son)} merkezi yerleştirme sonuçlarında bu kodla eşleşen kadro bulunmuyor. '
                  f'Aşağıdaki örnekler geçmiş yerleştirmelerden alınmıştır.</p>')
    metin += (f'<p>{esc(_aralik(donemler))} için taban puanı açıklanan {len(sonuclar)} ayrı tercih satırında '
              f'{len(iller)} ilde toplam {yer} kişilik kontenjana {toplam} aday yerleşti. '
              f'En yüksek ve en düşük taban puan arasındaki fark {sayi(fark, 5)} puandı.</p><ul>')
    for d, r in (ilk, sonuncu):
        metin += (f'<li><strong>{esc(ps.baslik_hali(r["il"]))} · KPSS {donem_yaz(d)}</strong> '
                  f'({esc(str(r["kod"]))} tercih kodu). {esc(ps._kurum(r["kurum"]))}, '
                  f'{esc(ps.baslik_hali(r["unvan"]))} kadrosu için {r["kontenjan"]} kişilik kontenjan ayırdı. '
                  f'Yerleşen aday sayısı {r["yerlesen"]}, taban puan {sayi(r["min"], 5)} oldu.</li>')
    metin += (f'</ul><p>ÖSYM sonuç tablosunda bu iki satırı bulmak için {esc(kod)} yerine '
              f'{esc(str(ilk[1]["kod"]))} ve {esc(str(sonuncu[1]["kod"]))} tercih kodlarını kendi dönemlerinde arayın. '
              f'{esc(kod)} mezuniyet koşulunu gösterir. Aynı koşulla açılan kadroların puanları kurum, il ve kontenjana göre değişebilir. '
              'Geçmiş taban puanlar yeni tercih döneminde başvuru barajı değildir. '
              'Tercih yapmadan önce güncel kılavuzda kadronun karşısındaki diğer özel koşulları da kontrol edin.</p>')
    return al.bolum(f'{kod} koduyla kaç puanla yerleşildi?', metin)


def _aralik(donemler):
    return donem_yaz(donemler[0]) if len(donemler) == 1 else f'{donem_yaz(donemler[0])}–{donem_yaz(donemler[-1])}'


def sorular(kod, ad, bilgi):
    """Kısa cevaplar. Sayılar son TABLO_DONEM dönemin toplamıdır: dönem dönem tablosundaki tek dönemlik satırları tekrarlamaz."""
    if not bilgi['anlam']:
        sc = [(f'{kod} nitelik kodu nedir?',
               f'{ad} kadroları için ÖSYM kılavuzunda tanımlı nitelik kodudur; kadroya hangi bölüm mezunlarının başvurabileceğini belirler.')]
    elif len(bilgi['anlam']) > ANLAM_SINIRI:
        sc = [(f'{kod} nitelik kodu nedir?', f'ÖSYM kılavuzunda {kod} kodunun karşılığı: {bilgi["anlam"]}')]
    else:
        sc = []   # kısa anlam girişte yazıyor: tekrarlanmaz
    if len(bilgi['acilan']) > 1:
        kurumlar = ak.topla(bilgi['acilan'], 'ku')
        if len(kurumlar) > 1 and kurumlar[0][1] > kurumlar[1][1]:   # eşitlikte tek kurum öne çıkarılmaz
            sc.append((f'{kod} nitelik kodu ile en çok hangi kurum alım yapıyor?',
                       f'KPSS {donem_yaz(bilgi["yeni"]["donem"])} kılavuzunda bu kodla en çok kişi alan kurum: {ps._kurum(kurumlar[0][0])} ({tam(kurumlar[0][1])} kişi).'))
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


def _acilan_girisi(bilgi, simdi):
    """Girişin ikinci cümlesi: yeni kılavuzda bu kodla kaç kişilik kadro var, tercih sürüyorsa son gün."""
    if not bilgi['yeni']:
        return ''
    donem = bilgi['yeni']['donem']
    if not bilgi['acilan']:
        return f' KPSS {donem_yaz(donem)}’de bu kodla kadro açılmadı.'
    from rehberler import _tarih
    durum, kayit = ak.donem_bilgisi(donem, simdi)
    son = f' Tercihlerin son günü {_tarih(kayit[3])}.' if durum in ('yaklasan', 'suruyor') else ''
    return f' KPSS {donem_yaz(donem)}’de bu kodla {tam(ak.kisi(bilgi["acilan"]))} kişilik kadro açıldı.{son}'


HERKES = {'lisans': 'Herhangi Bir Lisans Mezunu', 'onlisans': 'Herhangi Bir Önlisans Mezunu', 'ortaogretim': 'Herhangi Bir Lise Mezunu'}


def bolum_ozeti(bilgi, ctx):
    """Aramada yazılacak bölüm adları, en tanınanı önce: resmî anlamdaki sıra, yoksa en kısa ad. Lise alanının dalları tek ad sayılır."""
    adlar = [ctx['gorunen'][b].split(' / ')[0] for b in bilgi['adlar']]
    alanlar = {a for a in adlar if ' — ' not in a}
    adlar = list(dict.fromkeys(a if ' — ' not in a else a.split(' — ')[0] if a.split(' — ')[0] in alanlar else a.split(' — ')[1] for a in adlar))
    anlam = ps._kucuk(bilgi['anlam'] or '')

    def sira(a):
        yer = anlam.find(ps._kucuk(a))
        return (yer if yer >= 0 else len(anlam), len(a), ps._tr_anahtar(a))
    return sorted(adlar, key=sira)


def _sigan(adlar, sinir, ek, toplam):
    """Sınıra sığdığı kadar ad ve kalanların sayısı; ilk ad sığmıyorsa ''."""
    ek = ek or ' ve diğer {} bölümün'
    for n in range(len(adlar), 0, -1):
        metin = ', '.join(adlar[:n]) + (ek.format(toplam - n).replace('diğer 1 ', 'bir diğer ') if n < toplam else '')
        if len(metin) <= sinir:
            return metin
    return ''


def arama_metni(kod, duzey, bilgi, ctx):
    """(başlık, açıklama): aramada kodun anlamı, açılan kadro ve son taban puan doğrudan görünsün (23 Aralık 2026:
    'Nedir?' başlığı 8. sırada 25.600 gösterimde yalnız 149 tıklama almıştı)."""
    import site_uret as su
    adlar = [] if bilgi['yildiz'] else bolum_ozeti(bilgi, ctx)
    on = f'{kod} Nitelik Kodu: '
    puan = ps._puanlar(bilgi['son'], 'min')
    # Anlamı Google kendi özetinde veriyor; tıklatan, orada olmayan bilgidir: açılan kontenjan ya da taban puan (Search Console, 23 Aralık 2026)
    kisi = ak.kisi(bilgi['acilan']) if bilgi['acilan'] else 0
    fazla = f', {tam(kisi)} Kontenjan' if kisi else f', Taban Puanı {sayi(min(puan))}' if puan else ''
    baslik = f'{kod} Nitelik Kodu Nedir? Bölümler ve Kadrolar'
    for kuyruk, ek in ((fazla, ' +{} Bölüm'), (fazla, ' +{}'), ('', ' +{} Bölüm')):
        yer = su.TITLE_SINIRI - len(on) - len(kuyruk)
        cevap = HERKES[duzey] if bilgi['yildiz'] else _sigan(adlar, yer, ek, len(adlar))
        if cevap and len(cevap) <= yer:
            baslik = on + cevap + kuyruk
            break
    son = []
    if bilgi['acilan']:
        son.append(f' KPSS {donem_yaz(bilgi["yeni"]["donem"])}’de {tam(ak.kisi(bilgi["acilan"]))} kişilik kadro açıldı.')
    if puan:
        son.append(f' {donem_yaz(ctx["son"])} en düşük taban puanı {sayi(min(puan))}.')
    if bilgi['yildiz']:
        return baslik, f'{kod} nitelik kodu nedir? {HERKES[duzey].capitalize()} başvurabilir.{"".join(son)}'
    for bas, ek in ((f'{kod} nitelik kodu nedir? ', son), (f'{kod} nitelik kodu: ', son), (f'{kod} nitelik kodu: ', son[:1])):
        sinir = su.ACIKLAMA_SINIRI - len(bas) - len(' mezunları başvurabilir.') - len(''.join(ek))
        tum = ' veya '.join([', '.join(adlar[:-1]), adlar[-1]] if len(adlar) > 1 else adlar)
        kim = tum if adlar and len(tum) <= sinir else _sigan(adlar[:-1], sinir, '', len(adlar))
        if kim:
            return baslik, f'{bas}{kim} mezunları başvurabilir.{"".join(ek)}'
    return baslik, f'{kod} nitelik kodu nedir, hangi bölümler başvurabilir?{"".join(son)}'


def nitelik_sayfasi(base, kod, duzey, ad, ctx, bilgi, docs, sluglar, guncelleme, simdi):
    """(canonical, html)."""
    import kurum_sayfasi as ks
    kok = '../../'
    adlar = bilgi['adlar']

    def kadro_html(unvan):
        u = ' '.join(str(unvan or '').split())
        g = esc(ps.baslik_hali(u)) if u else '—'
        s = (sluglar.get(duzey) or {}).get(u) if u else None
        return f'<a href="{kok}{ps.KLASOR}/{duzey}/{esc(s)}/">{g}</a>' if s and al.dosya_var(docs, ps.KLASOR, duzey, s) else g

    def kurum_html(kurum):
        g = esc(ps._kurum(kurum))
        s = ks.kurum_slug(kurum) if kurum else ''
        return f'<a href="{kok}kurum/{esc(s)}/">{g}</a>' if s and al.dosya_var(docs, 'kurum', s) else g

    if bilgi['anlam'] and len(bilgi['anlam']) <= ANLAM_SINIRI:
        giris = f'{kod} nitelik kodunun anlamı: {bilgi["anlam"]}'
    elif bilgi['anlam'] and len(adlar) > 1:
        giris = f'{kod} nitelik kodlu kadrolara {tam(len(adlar))} bölümden mezun olanlar başvurabilir; bölümlerin listesi aşağıda.'
    elif bilgi['yildiz']:
        giris = f'{kod}, {ad.lower()} programlarının herhangi birinden mezun olanların başvurabildiği nitelik kodudur.'
    elif len(adlar) == 1:
        giris = f'{kod} nitelik kodlu kadrolara şu bölümden mezun olanlar başvurabilir.'
    elif adlar:
        giris = f'{kod} nitelik kodlu kadrolara şu {tam(len(adlar))} bölümden mezun olanlar başvurabilir.'
    else:
        giris = f'{kod} nitelik kodu için kılavuzda bölüm kaydı yok.'
    giris += _acilan_girisi(bilgi, simdi)
    acilan_html = bolum_listesi = ''
    if bilgi['acilan']:
        yd, veri = bilgi['yeni']['donem'], bilgi['yeni']['veri']
        atama = (f'<a href="{kok}{ak.klasor(yd)}/">KPSS {donem_yaz(yd)} kadrolarını puanına göre ara →</a>'
                 if al.dosya_var(docs, ak.klasor(yd)) else '')
        kisik = f'En çok kişi alınan ilk {ACILAN_N} kadro gösteriliyor. ' if len(bilgi['acilan']) > ACILAN_N else ''
        acilan_html = al.bolum(f'KPSS {donem_yaz(yd)}: {kod} nitelik koduyla açılan kadrolar',
                               _tablo(['Kadro (ünvan)', 'Kurum', 'İl', 'Kişi', 'Ek şart', 'Geçmiş taban'],
                                      [[kadro_html(k['u']), kurum_html(k['ku']), esc(ak._yer(k)), tam(k['n']), esc(ak._sartlar(veri, k)), ak._taban(k)]
                                       for k in bilgi['acilan'][:ACILAN_N]])
                               + (f'<p class="kp-note">{kisik}{atama}</p>' if kisik or atama else ''))
    if adlar:
        def bolum_html(b):
            s = ctx['slug'].get(b)
            g = esc(ctx['gorunen'][b])
            return f'<a href="{kok}{ps.KLASOR}/{duzey}/bolumler/{esc(s)}/">{g}</a>' if s and al.dosya_var(docs, ps.KLASOR, duzey, 'bolumler', s) else g
        bolum_listesi = al.bolum('Başvurabilen bölümler', '<ul>' + ''.join(f'<li>{bolum_html(b)}</li>' for b in adlar) + '</ul>')
    acilan_html = bilgi['saglik'] + acilan_html
    bolumler = bolum_listesi + acilan_html if len(adlar) <= BOLUM_ONCE else acilan_html + bolum_listesi
    tablo_rows, donem = bilgi['tablo'], ctx['son']
    if donem:
        baslik = f'{kod} nitelik kodu ile alım yapan kurumlar'   # dönem aralığı kısa cevapta ve tablonun Dönem sütununda
        if tablo_rows:
            tablo = _tablo(['Kadro (ünvan)', 'Kurum', 'İl', 'Dönem', 'Kontenjan', 'Taban puan'],
                           [[kadro_html(r.get('unvan')), kurum_html(r.get('kurum')), esc(ps._duzgun(r.get('il'))), esc(donem_yaz(d)), tam(r.get('kontenjan') or 0), ps._p(r.get('min'))]
                            for d, r in tablo_rows[:SATIR_N]])
            kisik = f'<p class="kp-note">En yeni dönemden başlayarak ilk {SATIR_N} kadro gösteriliyor.</p>' if len(tablo_rows) > SATIR_N else ''
            eski = (f'<p>KPSS {donem_yaz(bilgi["yeni"]["donem"])} kılavuzunda bu kodun kapsamı değişti. Aşağıdaki kadrolar önceki kapsama göre açıldı.</p>'
                    if bilgi['degisti'] else '')
            bolumler += al.bolum(baslik, eski + tablo + kisik)
        else:
            bolumler += al.bolum(baslik, f'<p>{esc(_aralik(bilgi["tablo_n"]))} yerleştirmelerinde {esc(kod)} kodlu kadro yok.</p>')
    if bilgi['kul']:
        satirlar = []
        for d in sorted(bilgi['kul'], key=_donem_anahtar, reverse=True):
            o = ps._ozet(bilgi['kul'][d])
            satirlar.append([esc(donem_yaz(d)), tam(o['kadro']), tam(o['kontenjan']), ps._p(o['ort']), ps._p(o['min'])])
        bolumler += al.bolum('Dönem dönem', _tablo(['Dönem', 'Kadro satırı', 'Kontenjan', 'Ortalama taban puan', 'En düşük puan'], satirlar))
    bolumler += bilgi.get('karsilastirma', '')
    bolumler += ps._soru_bolumu(sorular(kod, ad, bilgi))
    bolumler += al.bolum('Devamı', f'<p><a href="{kok}{REHBER}">Nitelik kodu nasıl okunur? →</a> · <a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p>')
    kaynak = KAYNAK.format(donem=donem_yaz(donem or ctx['donem']))
    if bilgi['acilan']:
        kaynak = f'{donem_yaz(bilgi["yeni"]["donem"])} kadroları ve kodun anlamı: ÖSYM KPSS-{donem_yaz(bilgi["yeni"]["donem"])} tercih kılavuzu. {kaynak}'
    alt = f'<p class="kp-note">{esc(kaynak)} Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: {esc(guncelleme)}</p>'
    h1 = f'{kod} Nitelik Kodu Nedir? Bölümler ve Kadrolar'   # aramaların çoğu kodun anlamını soruyor (Search Console, Aralık 2026)
    baslik, aciklama = arama_metni(kod, duzey, bilgi, ctx)
    kirinti = [('Ana sayfa', base), ('Nitelik kodları', base + KLASOR + '/'), (kod, f'{base}{KLASOR}/{ks_slug(kod)}/')]
    icerik = (al.hero(_crumbs(kok, [('Nitelik kodları', '../'), (kod, None)]), 'Nitelik kodu', h1, giris)
              + f'<main id="icerik" class="wrap kp-main">{bolumler}{alt}</main>')
    return al.sayfa(base, KLASOR, ks_slug(kod) + '/', baslik, aciklama, kirinti, icerik, dizin=bilgi['dizin'])


def ks_slug(kod):
    from kurum_sayfasi import _ascii_slug
    return _ascii_slug(str(kod)) or 'kod'


def hub_sayfasi(base, tablolar, guncelleme, yeni_donem=None):
    """tablolar: [(düzey adı, ön ek, dönem, [(kod, kapsam, kadro sayısı, yeni kılavuzda kişi)])] — yalnız dizindeki kodlar.
    `yeni_donem` puanı henüz açıklanmamış kılavuz dönemi; yoksa o sütun yazılmaz."""
    kok = '../'
    baslik = 'KPSS Nitelik Kodları ve Alım Yapan Kurumlar'
    toplam = ', '.join(f'{ad.lower()} {tam(len(satirlar))}' for ad, _, _, satirlar in tablolar if satirlar)
    giris = f'Kadroların aradığı nitelik kodları ve hangi bölümlere açık olduğu: {toplam} kod.' if toplam else 'Nitelik kodları ve hangi bölümlere açık olduğu.'
    govde = ''
    for ad, on, donem, satirlar in tablolar:
        if not satirlar:
            continue
        govde += al.bolum(f'{ad} nitelik kodları ({on})', _tablo(['Kod', 'Kapsam', f'{donem_yaz(donem)} kadro sayısı'] + ([f'{donem_yaz(yeni_donem)} kişi sayısı'] if yeni_donem else []),
                                                               [[f'<a href="{esc(ks_slug(k))}/">{esc(k)}</a>', esc(kap), tam(n)] + ([tam(y)] if yeni_donem else [])
                                                                for k, kap, n, y in satirlar]))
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
    acilan, saglik = acilan_verisi(docs), saglik_alimi.oku(docs)
    yazilan, tablolar, adresler, yeni_donem = set(), [], [], None
    for duzey, ad, on in DUZEYLER:
        if duzey not in veriler:
            continue
        ctx = duzey_baglami(docs, duzey, veriler[duzey][1], acilan)
        if not ctx:
            continue
        if ctx['yeni']:
            yeni_donem = ctx['yeni']['donem']
        satirlar = []
        for kod in sorted(ctx['harita'], key=lambda k: (len(k), k)):
            if kod in yazilan or (kodlar is not None and kod not in kodlar):
                continue
            yazilan.add(kod)
            bilgi = kod_bilgisi(kod, ctx, saglik_alimi.nitelik_eki(docs, duzey, kod, '../../', saglik)[0] if saglik else '')
            bilgi['karsilastirma'] = yerlesim_ozeti(kod, bilgi, ctx['son'])
            if bilgi['karsilastirma']:
                bilgi['dizin'] = True
            url, html = nitelik_sayfasi(base, kod, duzey, ad, ctx, bilgi, docs, sluglar, guncelleme, simdi)
            if bilgi['dizin'] and ince_sayfa.ana_kelime_sayisi(html) < ince_sayfa.MIN_KELIME:
                # ince sayfa kalkanı bunu zaten haritadan çıkarırdı: baştan noindex yazılır, ana sayfa listesine ve sayısına girmez
                bilgi['dizin'] = False
                url, html = nitelik_sayfasi(base, kod, duzey, ad, ctx, bilgi, docs, sluglar, guncelleme, simdi)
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
                satirlar.append((kod, kapsam, len(bilgi['son']), ak.kisi(bilgi['acilan'])))
        tablolar.append((ad, on, ctx['son'] or ctx['donem'], satirlar))
    if not tablolar:
        return []
    url, html = hub_sayfasi(base, tablolar, guncelleme, yeni_donem)
    (docs / KLASOR / 'index.html').write_text(html, encoding='utf-8')
    return [url] + adresler
