"""KPSS taban puanı sayfaları (docs/kpss-taban-puanlari/): hub, düzey ve kadro (unvan) sayfaları.

docs/puanlar/*.json içindeki ÖSYM yerleştirme sayısal bilgilerinden, arama motorlarının tarayabileceği statik sayfalar üretir.
Kabuk (üst/alt bilgi, stiller) site_uret.py yardımcılarını kullanır; kadro sayfası en az MIN_SATIR kayıt gerektirir."""
import html
import json
import re
import shutil
import statistics
from pathlib import Path

from kurum_sayfasi import _ascii_slug

DUZEYLER = (('lisans', 'Lisans'), ('onlisans', 'Önlisans'), ('ortaogretim', 'Ortaöğretim'))
MIN_SATIR = 3
MIN_DIZIN_SATIR = 3   # 15 Kasım 2026: 5'ten indi; kadro sayfası artık kısa cevap + kurum tablosu taşıyor, incelik ince_sayfa'da kelimeyle süzülür
ACIK_N = 15   # kadro ve düzey sayfasında gösterilen en çok açık ilan
ARALIK = 5              # 'bu puanla nereye atanılır' sayfalarının puan aralığı genişliği
MIN_ARALIK_SATIR = 10   # daha az kadrolu aralık sayfası açık kalır, dizine ve reklama girmez (15 Kasım 2026: 20'den indi; incelik ince_sayfa'da ayrıca süzülür)
ARALIK_N = 150          # aralık sayfasındaki kadro kadro dökümde en çok satır
ARALIK_IL_N = 15
MIN_BOLUM_SATIR = 10   # bölüm sayfası için son BOLUM_DONEM dönemde bölümü adıyla/koduyla arayan, puanı olan en az bu kadar kadro gerekir; azı için sayfa hiç açılmaz (ince sayfa üretilmez)
BOLUM_DONEM = 4         # bölüm sayfaları yalnız son bu kadar dönemin verisinden üretilir
BOLUM_N = 150          # bölüm sayfasındaki kadro kadro dökümde en çok satır
KLASOR = 'kpss-taban-puanlari'
NOT = 'Veriler ÖSYM\'nin yayımladığı sayısal bilgilerden derlenmiştir; resmî sonuç için ÖSYM\'yi kontrol edin.'


def esc(v):
    return html.escape(str(v if v is not None else ''), quote=True)


def sayi(x, k=2):
    """Türkçe ondalık: 71,23 (binlik ayraç yok)."""
    return f'{x:.{k}f}'.replace('.', ',')


def tam(n):
    return f'{int(n):,}'.replace(',', '.')


def donem_yaz(d):
    return d.replace('-', '/')


def _kucuk(s):
    return s.replace('İ', 'i').replace('I', 'ı').lower()


def baslik_hali(s):
    """'HEMŞİRE YARDIMCISI' -> 'Hemşire Yardımcısı' (Türkçe i/ı doğru)."""
    out = []
    for w in s.split():
        k = _kucuk(w)
        if out and k in ('ve', 'ile', 'veya'):
            out.append(k)
            continue
        ilk = 'İ' if k[0] == 'i' else k[0].upper()
        out.append(ilk + k[1:])
    return ' '.join(out)


def _donem_anahtar(d):
    y, _, n = d.partition('-')
    return (int(y), int(n or 0))


def _puanlar(satirlar, alan):
    return [r[alan] for r in satirlar if isinstance(r.get(alan), (int, float))]


def _ozet(satirlar):
    mins, maks = _puanlar(satirlar, 'min'), _puanlar(satirlar, 'max')
    return {
        'kadro': len(satirlar),
        'kontenjan': sum(r.get('kontenjan') or 0 for r in satirlar),
        'yerlesen': sum(r.get('yerlesen') or 0 for r in satirlar),
        'min': min(mins) if mins else None,
        'ort': sum(mins) / len(mins) if mins else None,
        'med': statistics.median(mins) if mins else None,
        'max': max(maks) if maks else None,
    }


def _p(x, k=2):
    return sayi(x, k) if x is not None else '—'


# ÖSYM tabloları aynı kadroyu iki yazımla veriyor; tek sayfada toplanır, eski adres yönlenir.
UNVAN_ES = {'ANBAR MEMURU': 'AMBAR MEMURU'}


def unvan_birlestir(veri):
    for satirlar in veri['donemler'].values():
        for r in satirlar:
            u = ' '.join(str(r.get('unvan') or '').split())
            if u in UNVAN_ES:
                r['unvan'] = UNVAN_ES[u]
    return veri


def unvanlari_grupla(veri):
    """{unvan: {dönem: [satır, ...]}} — unvan boşlukları sadeleştirilmiş, büyük harfli ad."""
    g = {}
    for d, satirlar in veri['donemler'].items():
        for r in satirlar:
            u = ' '.join(str(r.get('unvan') or '').split())
            if u:
                g.setdefault(u, {}).setdefault(d, []).append(r)
    return g


def benzersiz_sluglar(adlar):
    """Aynı slug çıkan adlara -2, -3 eki; sıra sabit (alfabetik)."""
    gorulen, sonuc = set(), {}
    for ad in sorted(adlar):
        taban = _ascii_slug(ad)[:80].strip('-') or 'kadro'
        s, n = taban, 2
        while s in gorulen:
            s = f'{taban}-{n}'
            n += 1
        gorulen.add(s)
        sonuc[ad] = s
    return sonuc


# ------------------------------------------------------------------ sayfa kabuğu
def _su():
    import site_uret
    return site_uret


def _kurum(k):
    from kurum_sayfasi import kurum_adi
    return kurum_adi(k) if k else ''


def _duzgun(s):
    return _su()._duzgun(s) if s else ''


def _kirinti_json(base, parcalar):
    ogeler = [{'@type': 'ListItem', 'position': i, 'name': ad, 'item': url} for i, (ad, url) in enumerate(parcalar, 1)]
    j = json.dumps({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': ogeler},
                   ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return f'<script type="application/ld+json">{j}</script>'


def _veri_seti_json(base, canonical, aciklama):
    """Taban puanları özgün derleme veri: Dataset işareti asistanların ve Google Veri Kümesi Arama'nın kaynağı tanımasını sağlar."""
    j = json.dumps({'@context': 'https://schema.org', '@type': 'Dataset', 'name': 'KPSS Taban Puanları', 'description': aciklama, 'url': canonical,
                    'inLanguage': 'tr-TR', 'isAccessibleForFree': True, 'isBasedOn': 'https://www.osym.gov.tr/', 'variableMeasured': list(CSV_SUTUNLARI),
                    'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'text/csv', 'contentUrl': canonical + CSV_ADI}],
                    'creator': {'@type': 'Organization', 'name': 'KPSS Tercihi', 'url': base}},
                   ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return f'<script type="application/ld+json">{j}</script>'


# Taban puanı arşivi indirilebilir tablo olarak da verilir (23 Aralık 2026). Noktalı virgül ve virgüllü sayı: Türkçe Excel doğrudan açar.
CSV_ADI = 'kpss-taban-puanlari.csv'
CSV_SUTUNLARI = ('Dönem', 'Mezuniyet', 'Kadro kodu', 'Kurum', 'İl', 'Teşkilat', 'Unvan', 'Kontenjan', 'Yerleşen', 'En düşük puan', 'En yüksek puan', 'Nitelik kodları')


def csv_metni(veriler):
    """veriler: {slug: (düzey adı, veri)}. ÖSYM tablosundaki her kadro bir satır; en yeni dönem üstte. (metin, satır sayısı) döner."""
    import csv
    import io
    d = io.StringIO()
    w = csv.writer(d, delimiter=';', lineterminator='\r\n')
    w.writerow(CSV_SUTUNLARI)
    puan = lambda x: str(x).replace('.', ',') if isinstance(x, (int, float)) else ''
    satirlar = [(_donem_anahtar(donem), i, donem, ad, r) for i, (ad, veri) in enumerate(veriler.values()) for donem, rs in veri['donemler'].items() for r in rs]
    satirlar.sort(key=lambda s: (-s[0][0], -s[0][1], s[1]))
    for _, _, donem, ad, r in satirlar:
        w.writerow([donem.replace('-', '/'), ad, r.get('kod') or '', r.get('kurum') or '', r.get('il') or '', r.get('teskilat') or '', r.get('unvan') or '',
                    r.get('kontenjan') if r.get('kontenjan') is not None else '', r.get('yerlesen') if r.get('yerlesen') is not None else '',
                    puan(r.get('min')), puan(r.get('max')), ' '.join(str(n) for n in r.get('nit') or [])])
    return d.getvalue(), len(satirlar)


def _kes(s, n=160):
    return s if len(s) <= n else s[:n - 1].rstrip(' ,;.') + '…'


def kadro_dizinlenir(donemler):
    """Son iki dönemde en az MIN_DIZIN_SATIR kaydı olmayan kadro sayfası açık kalır, dizine ve reklama girmez (AdSense, 9 Kasım 2026)."""
    son_iki = sorted(donemler, key=_donem_anahtar)[-2:]
    return sum(len(donemler[d]) for d in son_iki) >= MIN_DIZIN_SATIR


def _sayfa(base, yol, derinlik, baslik, aciklama, kirinti, icerik, dizin=True):
    """yol: KLASOR'e göre ('' = hub). derinlik: index.html'in docs'a göre klasör derinliği."""
    su = _su()
    kok = '../' * derinlik
    canonical = base + KLASOR + '/' + yol
    aciklama = _su().kisa_aciklama(aciklama)
    ek = (f'<meta property="og:url" content="{esc(canonical)}">' + _kirinti_json(base, kirinti) + (_veri_seti_json(base, canonical, aciklama) if not yol else '')
          + ('' if dizin else '<meta name="robots" content="noindex,follow">'))
    govde = (su.sayfa_basi(baslik, aciklama, esc(canonical), kok, ek_head=ek)
             + f'<body class="kurum-page"><a class="skip" href="#icerik">İçeriğe geç</a>{su.ust_html(kok, "puanlar")}{icerik}'
             + f'<p class="wrap kp-note" style="margin:24px auto">{esc(NOT)}</p>{su.alt_html(kok)}</body></html>')
    return canonical, govde


def _crumbs(kok, parcalar):
    """parcalar: [(ad, href|None)] — ilk 'Ana sayfa' otomatik."""
    ogeler = [f'<a href="{kok}">Ana sayfa</a>']
    for ad, href in parcalar:
        ogeler.append(f'<a href="{href}">{esc(ad)}</a>' if href else f'<span>{esc(ad)}</span>')
    return '<nav class="crumbs" aria-label="Konum">' + '<span aria-hidden="true">/</span>'.join(ogeler) + '</nav>'


def _tablo(basliklar, satirlar):
    th = ''.join(f'<th scope="col">{esc(b)}</th>' for b in basliklar)
    # mobilde tablo kartlara dönüşür: her hücre başlığını (data-et) yanında gösterir; ilk sütun kartın başlığıdır
    tr = ''.join('<tr>' + ''.join(f'<td>{h}</td>' if n == 0 else f'<td data-et="{esc(basliklar[n])}">{h}</td>' for n, h in enumerate(s)) + '</tr>' for s in satirlar)
    return f'<div class="tablo-kap"><table class="kp-tablo"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def il_baglantisi(ham, kok):
    """İl adı, il sayfasına (/il/<slug>/) bağlantılı; 81 ilden biri değilse düz yazı."""
    import il_sayfalari as ils
    ad = esc(_duzgun(ham))
    il = ils.il_adi(ham)
    return f'<a href="{kok}il/{esc(ils.il_slug(il))}/">{ad}</a>' if il else ad


def _hero(kirinti_html, baslik, giris):
    return (f'<section class="kp-hero"><div class="wrap">{kirinti_html}<span class="eyebrow">KPSS yerleştirme taban puanları</span>'
            f'<h1>{esc(baslik)}</h1><p>{esc(giris)}</p></div></section>')


# ------------------------------------------------------------------ sayfalar
def acik_kadro_ilanlari(adaylar, duzey_slug, unvan=None, en_cok=ACIK_N):
    """adaylar: başvurusu açık liste kayıtları (son tarihe göre sıralı). Düzeyi açıkça `duzey_slug` olan, `unvan` verilmişse
    kadro unvanlarından biri onunla birebir aynı olan ilanlar; benzerlik ya da tahmin yok."""
    sade = lambda s: _kucuk(' '.join(str(s or '').split()))
    es = {_kucuk(e): _kucuk(y) for e, y in UNVAN_ES.items()}
    hedef = sade(unvan) if unvan else None
    return [k for k in adaylar or [] if duzey_slug in (k.get('ogrenim') or [])
            and (hedef is None or hedef in {es.get(sade(u), sade(u)) for u in (k.get('unvanlar') or [])})][:en_cok]


def _acik_bolum(baslik, liste, kok):
    if not liste:
        return ''
    import il_sayfalari
    return (f'<section class="bolum"><div class="bolum-bas"><h2>{esc(baslik)} <span class="sayi">{len(liste)}</span></h2></div>'
            f'{il_sayfalari.acik_satirlari(liste, kok)}</section>')


def kadro_cumleleri(donemler):
    """Hesaplanmış kısa tespitler (sabit dolgu yok): son dönem medyanı önceki dönemle, son dönemde en düşük/en yüksek puanlı il.
    Medyan karşılaştırması için puanı olan en az 2 dönem, il cümlesi için son dönemde il+puan bilen en az 3 satır gerekir."""
    puanli = sorted((d for d in donemler if _puanlar(donemler[d], 'min')), key=_donem_anahtar)
    cumleler = []
    if len(puanli) >= 2:
        son, onceki = puanli[-1], puanli[-2]
        a, b = statistics.fmean(_puanlar(donemler[son], 'min')), statistics.fmean(_puanlar(donemler[onceki], 'min'))
        fark = round(a - b, 2)
        if fark == 0:
            hareket = 'aynı kaldı'
        else:
            hareket = f'{sayi(abs(fark))} puan {"yükseldi" if fark > 0 else "düştü"}'
        cumleler.append(f'{donem_yaz(son)} döneminde ortalama taban puan {sayi(a)}; {donem_yaz(onceki)} dönemine göre {hareket} ({sayi(b)}).')
    if puanli:
        satirlar = [r for r in donemler[puanli[-1]] if isinstance(r.get('min'), (int, float)) and _duzgun(r.get('il'))]
        if len(satirlar) >= 3:
            dusuk, yuksek = min(satirlar, key=lambda r: r['min']), max(satirlar, key=lambda r: r['min'])
            if _duzgun(dusuk['il']) != _duzgun(yuksek['il']):
                cumleler.append(f'{donem_yaz(puanli[-1])} döneminde en düşük puanla {_duzgun(dusuk["il"])} ({sayi(dusuk["min"])}), '
                                f'en yüksek puanla {_duzgun(yuksek["il"])} ({sayi(yuksek["min"])}) yerleşildi.')
    return cumleler


def kadro_sorulari(ad, duzey_ad, donemler, son_yerlestirme=None):
    """Kadro sayfasının kısa cevapları (15 Kasım 2026 SEO denetimi: kadro sayfalarının çoğu ince kalıp dizin dışındaydı).
    Tamamı veriden: son dönemin en düşük puanı ve medyanı, kontenjan/yerleşen, en çok kadro açan kurumlar, dönem dönem kontenjan."""
    sirali = sorted(donemler, key=_donem_anahtar)
    son = sirali[-1]
    d, dz = donem_yaz(son), duzey_ad.lower()
    sc = []
    if son_yerlestirme and _donem_anahtar(son_yerlestirme) > _donem_anahtar(son):   # '2026 hemşire atama puanları' aramasının açık cevabı
        sc.append((f'{donem_yaz(son_yerlestirme)} yerleştirmesinde {dz} {ad} kadrosu açıldı mı?',
                   f'Hayır. ÖSYM’nin {donem_yaz(son_yerlestirme)} {dz} yerleştirmesinde {ad} kadrosu yoktu; bu yüzden o döneme ait atama puanı da yok. '
                   f'En son {d} döneminde kadro açıldı, aşağıdaki puanlar o döneme ait.'))
    rows = [r for r in donemler[son] if isinstance(r.get('min'), (int, float))]
    if rows:
        en = min(rows, key=lambda r: (r['min'], str(r.get('kurum'))))
        yer = ', '.join(p for p in (_kurum(en.get('kurum')), _duzgun(en.get('il'))) if p)
        cevap = f'{d} döneminde {ad} ({dz}) kadrolarında en düşük yerleşme puanı {sayi(en["min"])} oldu' + (f' ({yer})' if yer else '') + '.'
        if len(rows) >= 2:
            cevap += f' Puanı açıklanan {tam(len(rows))} kadronun yarısında taban puan {sayi(statistics.median(r["min"] for r in rows))} ya da altındaydı.'
        sc.append((f'KPSS {ad} ({dz}) kaç puanla atanılır?', cevap + ' Her kadronun nitelik koşulları ayrıca aranır.'))
    oz = _ozet(donemler[son])
    if oz['kontenjan'] and oz['yerlesen']:
        bos = oz['kontenjan'] - oz['yerlesen']
        sc.append((f'{d} döneminde kaç {ad} kontenjanı vardı?',
                   f'{d} KPSS {dz} yerleştirmesinde {tam(oz["kadro"])} {ad} kadrosunda {tam(oz["kontenjan"])} kontenjan vardı; {tam(oz["yerlesen"])} kişi yerleşti'
                   + (f', {tam(bos)} kontenjan boş kaldı.' if bos > 0 else ', kontenjanların hepsi doldu.')))
    kurumlar = {}
    for x in sirali:
        for r in donemler[x]:
            k = _kurum(r.get('kurum'))
            if k:
                kurumlar[k] = kurumlar.get(k, 0) + 1
    if len(kurumlar) >= 2:
        ilk = sorted(kurumlar, key=lambda k: (-kurumlar[k], _kucuk(k)))[:3]
        sc.append((f'{ad} kadrosu en çok hangi kurumlarda açıldı?',
                   f'{donem_yaz(sirali[0])}–{d} arasındaki {len(sirali)} dönemde en çok {ad} kadrosu açan kurumlar: '
                   + ', '.join(f'{k} ({kurumlar[k]} kadro)' for k in ilk) + '.'))
    if len(sirali) >= 2:
        sc.append((f'{ad} kontenjanı dönemden döneme nasıl değişti?',
                   'Dönem dönem toplam kontenjan: ' + ', '.join(f'{donem_yaz(x)}: {tam(_ozet(donemler[x])["kontenjan"])}' for x in sirali) + '.'))
    return sc


def kurum_bolumu(ad, donemler):
    """Kurumlara göre (tüm dönemler): kadro sayısı, toplam kontenjan, en düşük puan; en az iki kurum varsa."""
    g = {}
    for x in donemler:
        for r in donemler[x]:
            k = _kurum(r.get('kurum'))
            if k:
                g.setdefault(k, []).append(r)
    if len(g) < 2:
        return ''
    satir = []
    for k in sorted(g, key=lambda k: (-len(g[k]), _kucuk(k)))[:15]:
        o = _ozet(g[k])
        satir.append([esc(k), tam(o['kadro']), tam(o['kontenjan']), _p(o['min'])])
    return (f'<section class="bolum"><div class="bolum-bas"><h2>{esc(ad)} kadrosu açan kurumlar <span class="sayi">{len(g)}</span></h2></div>'
            + _tablo(['Kurum', 'Kadro sayısı', 'Toplam kontenjan', 'En düşük puan'], satir) + '</section>')


def kadro_basligi(ad, duzey_ad, son, oz, ilk_yil, son_yil, guncel=True):
    """Arama başlığı cevabı taşır: son dönemin en düşük–en yüksek puanı. Sığmazsa önce dönem, sonra 'KPSS' düşer; düzey hiç düşmez.
    guncel=False: kadro son yerleştirmede yoksa puan dönemi yazılmadan verilmez."""
    adaylar = []
    if oz['min'] is not None:
        aralik = _p(oz['min']) + (f'–{_p(oz["max"])}' if oz['max'] is not None and oz['max'] != oz['min'] else '')
        adaylar = [(f'KPSS {ad} Taban Puanları {donem_yaz(son)} ({duzey_ad}): {aralik}', True),
                   (f'KPSS {ad} Taban Puanları ({duzey_ad}): {aralik}', guncel),
                   (f'{ad} Taban Puanları {donem_yaz(son)} ({duzey_ad}): {aralik}', True),
                   (f'{ad} Taban Puanları ({duzey_ad}): {aralik}', guncel),
                   (f'{ad} Taban Puanları ({duzey_ad}): {_p(oz["min"])}', guncel)]
    # Uzun unvanda başlık sondan kesilince '(Lisans)' / '(Önlisans)' düşüyor, iki sayfa aynı başlığı alıyordu.
    adaylar += [(f'KPSS {ad} Taban Puanları ({duzey_ad}) — {ilk_yil}–{son_yil}', True), (f'KPSS {ad} Taban Puanları ({duzey_ad})', True)]
    return next((b for b, uygun in adaylar if uygun and len(b) <= _su().TITLE_SINIRI), f'{ad} Taban Puanları ({duzey_ad})')


def kadro_sayfasi(base, duzey_slug, duzey_ad, unvan, slug, donemler, ilk_yil, son_yil, acik=None, son_yerlestirme=None):
    """donemler: {dönem: [satır]}; acik: bu unvanla başvurusu açık ilan kayıtları; son_yerlestirme: düzeyin verideki en son dönemi."""
    sirali = sorted(donemler, key=_donem_anahtar)
    son = sirali[-1]
    oz = _ozet(donemler[son])
    ad = baslik_hali(unvan)
    baslik = kadro_basligi(ad, duzey_ad, son, oz, ilk_yil, son_yil, son_yerlestirme in (None, son))
    cumle = (f'{donem_yaz(son)} döneminde {tam(oz["kadro"])} kadroya {tam(oz["yerlesen"])} kişi yerleşti')
    if oz['min'] is not None:
        cumle += f'; en düşük puan {_p(oz["min"])}, en yüksek {_p(oz["max"])}'
    cumle += '.'
    toplam_kadro = sum(len(v) for v in donemler.values())
    ozet_p = (f'KPSS ile {duzey_ad.lower()} {ad} atama puanları: {ad} kadrosu için {len(sirali)} dönemde toplam {tam(toplam_kadro)} kadro yer aldı. '
              + cumle + ' Puanlar ÖSYM\'nin yayımladığı yerleştirme sayısal bilgilerindeki en düşük ve en yüksek puanlardır; aşağıda dönem dönem özet ve son iki dönemin kadro kadro dökümü var.')
    diger = next((baslik_hali(e) for e, y in UNVAN_ES.items() if y == unvan), None)
    if diger:
        ozet_p += f' Kadro tablolarında “{diger}” diye de yazılır.'
    aciklama = f'{duzey_ad} {ad} kaç puanla atanır? {cumle}'
    if len(aciklama) + 32 <= 160:
        aciklama += ' Kurum, il ve dönem tablosu.'
    kok = '../../../'
    kir = [('KPSS Taban Puanları', '../../'), (duzey_ad, '../'), (ad, None)]
    ozet_satir = []
    for d in reversed(sirali):
        o = _ozet(donemler[d])
        ozet_satir.append([esc(donem_yaz(d)), tam(o['kadro']), tam(o['kontenjan']), _p(o['min']), _p(o['ort']), _p(o['max'])])
    ozet_tablo = _tablo(['Dönem', 'Kadro sayısı', 'Kontenjan', 'En düşük puan', 'Ortalama taban puan', 'En yüksek puan'], ozet_satir)
    detay = ''
    for d in reversed(sirali[-2:]):
        rows = sorted(donemler[d], key=lambda r: (r.get('min') if isinstance(r.get('min'), (int, float)) else 1e9, str(r.get('kurum'))))
        detay += (f'<section class="bolum"><div class="bolum-bas"><h2>{esc(donem_yaz(d))} dönemi kadro kadro puanlar <span class="sayi">{len(rows)}</span></h2></div>'
                  + _tablo(['Kurum', 'İl', 'Teşkilat', 'Kontenjan', 'Atanan', 'Taban puan', 'En yüksek puan'],
                           [[esc(_kurum(r.get('kurum'))), il_baglantisi(r.get('il'), kok), esc(_duzgun(r.get('teskilat'))), tam(r.get('kontenjan') or 0),
                             tam(r.get('yerlesen') or 0), _p(r.get('min'), 3), _p(r.get('max'), 3)] for r in rows]) + '</section>')
    tespit = ''.join(f'<p>{esc(c)}</p>' for c in kadro_cumleleri(donemler))
    tespit = f'<section class="bolum">{tespit}</section>' if tespit else ''
    icerik = (_hero(_crumbs(kok, kir), f'KPSS {ad} Taban Puanları ({duzey_ad})', ozet_p)
              + f'<main id="icerik" class="wrap kp-main">{_acik_bolum(f"Başvurusu açık {ad} ilanları", acik, kok)}{tespit}<section class="bolum"><div class="bolum-bas"><h2>Dönem dönem özet</h2></div>{ozet_tablo}</section>{detay}'
              f'{kurum_bolumu(ad, donemler)}{_soru_bolumu(kadro_sorulari(ad, duzey_ad, donemler, son_yerlestirme))}'
              f'<section class="bolum"><p><a href="../">← Tüm {esc(duzey_ad.lower())} kadroları</a> · <a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p></section></main>')
    kirinti = [('Ana sayfa', base), ('KPSS Taban Puanları', base + KLASOR + '/'), (duzey_ad, f'{base}{KLASOR}/{duzey_slug}/'),
               (ad, f'{base}{KLASOR}/{duzey_slug}/{slug}/')]
    return _sayfa(base, f'{duzey_slug}/{slug}/', 3, baslik, aciklama, kirinti, icerik, dizin=kadro_dizinlenir(donemler))


def duzey_sayfasi(base, duzey_slug, duzey_ad, grup, sluglar, son_donem, ilk_yil, son_yil, acik=None, araliklar=None, sorular=None, bolum_sayisi=0):
    """grup: {unvan: {dönem: [satır]}}; sluglar: bağlantılı unvanlar; araliklar: {alt: [satır]} — sayfası olan puan aralıkları."""
    aralik_h = (f'<section class="bolum"><div class="bolum-bas"><h2>Puanına göre bak</h2></div><p>{_aralik_baglantilari(araliklar)}</p></section>'
                if araliklar else '')
    bolum_h = (f'<section class="bolum"><div class="bolum-bas"><h2>Bölümüne göre bak</h2></div>'
               f'<p><a href="bolumler/">{tam(bolum_sayisi)} {esc(duzey_ad.lower())} bölümünün mezunları hangi kadrolara atanır? →</a></p></section>' if bolum_sayisi else '')
    kok = '../../'
    satirlar, toplam_kadro = [], 0
    for unvan in sorted(grup, key=lambda u: (_kucuk(u))):
        d = grup[unvan]
        son = max(d, key=_donem_anahtar)
        oz = _ozet(d[son])
        tum_min = [m for rows in d.values() for m in _puanlar(rows, 'min')]
        ad = baslik_hali(unvan)
        ad_h = f'<a href="{esc(sluglar[unvan])}/">{esc(ad)}</a>' if unvan in sluglar else esc(ad)
        toplam_kadro += oz['kontenjan'] if son == son_donem else 0
        satirlar.append([ad_h, esc(donem_yaz(son)), tam(oz['kontenjan']), _p(oz['min']),
                         _p(statistics.fmean(tum_min) if tum_min else None)])
    tablo = _tablo(['Kadro (ünvan)', 'Son dönem', 'Son dönem kontenjan', 'Son dönem en düşük puan', 'Tüm dönemler ortalama taban puan'], satirlar)
    baslik = f'KPSS {duzey_ad} Taban Puanları {donem_yaz(son_donem)} — Kadro Kadro En Düşük Puanlar'
    aciklama = (f'KPSS {duzey_ad.lower()} taban puanları: {tam(len(grup))} kadro ünvanı için {ilk_yil}–{son_yil} dönemlerinde atanan adayların '
                f'en düşük ve en yüksek puanları. Son dönem: {donem_yaz(son_donem)}.')
    giris = (f'{ilk_yil}–{son_yil} arasındaki KPSS merkezi yerleştirme sonuçlarında {tam(len(grup))} farklı {duzey_ad.lower()} kadro ünvanı yer aldı. '
             f'Her ünvanın son göründüğü dönemdeki kontenjanı ve en düşük puanı ile tüm dönemlerin ortalaması aşağıda; ayrıntı için ünvana tıklayın.')
    kir = [('KPSS Taban Puanları', '../'), (duzey_ad, None)]
    icerik = (_hero(_crumbs(kok, kir), f'KPSS {duzey_ad} Taban Puanları ({donem_yaz(son_donem)})', giris)
              + f'<main id="icerik" class="wrap kp-main">{_acik_bolum(f"Başvurusu açık {duzey_ad.lower()} ilanları", acik, kok)}{aralik_h}{bolum_h}<section class="bolum"><div class="bolum-bas"><h2>{esc(duzey_ad)} kadroları <span class="sayi">{len(grup)}</span></h2></div>{tablo}'
              f'<p class="kp-note">Ayrıntı sayfası, en az {MIN_SATIR} kayıt bulunan unvanlar için vardır. Puanlar kadro bazında taban puanların özetidir.</p>'
              f'<p><a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p></section>{_soru_bolumu(sorular)}</main>')
    kirinti = [('Ana sayfa', base), ('KPSS Taban Puanları', base + KLASOR + '/'), (duzey_ad, f'{base}{KLASOR}/{duzey_slug}/')]
    return _sayfa(base, f'{duzey_slug}/', 2, baslik, aciklama, kirinti, icerik)


def aralik_slug(alt):
    return f'{alt}-{alt + ARALIK}-puan'


def araliklari_grupla(satirlar):
    """{alt sınır: [satır]} — en küçük puanı [alt, alt+ARALIK) aralığına düşen kadrolar; 100 puan son aralığa girer."""
    g = {}
    for r in satirlar:
        m = r.get('min')
        if isinstance(m, (int, float)):
            g.setdefault(min(int(m // ARALIK) * ARALIK, 100 - ARALIK), []).append(r)
    return g


def _aralik_baglantilari(araliklar, on=''):
    """araliklar: {alt: [satır]}; `on`: aralık klasörlerine göreli önek ('' düzey sayfası, '../' aralık sayfası)."""
    return ' · '.join(f'<a href="{on}{aralik_slug(a)}/">{a}–{a + ARALIK} puan</a> <span class="sayi">{len(araliklar[a])}</span>' for a in sorted(araliklar))


def aralik_sayfasi(base, duzey_slug, duzey_ad, alt, son, araliklar, sluglar, onceki=None):
    """'Bu puanla nereye atanılır' sayfası: son dönemde en küçük puanı [alt, alt+ARALIK) aralığındaki kadrolar.
    araliklar: araliklari_grupla(son dönem); onceki: (dönem, araliklari_grupla(o dönem)) ya da None. Tamamı veriden; tahmin yok."""
    ust = alt + ARALIK
    rows = sorted(araliklar[alt], key=lambda r: (r['min'], str(r.get('unvan')), str(r.get('kurum'))))
    toplam = sum(len(v) for v in araliklar.values())
    yeten = sum(len(v) for a, v in araliklar.items() if a <= alt)
    yerlesen = sum(r.get('yerlesen') or 0 for r in rows)
    d_yaz = donem_yaz(son)
    giris = (f'{d_yaz} KPSS {duzey_ad.lower()} yerleştirmesinde taban puanı {alt}–{ust} arasında olan {tam(len(rows))} kadro vardı; '
             f'bu kadrolara {tam(yerlesen)} kişi yerleşti. Puanı açıklanan {tam(toplam)} kadronun {tam(yeten)} tanesinde taban puan {ust} puanın altındaydı.')
    if onceki and onceki[1].get(alt):
        giris += f' {donem_yaz(onceki[0])} döneminde aynı aralıkta {tam(len(onceki[1][alt]))} kadro vardı.'
    baslik = f'KPSS {duzey_ad} {alt}–{ust} Puanla Nereye Atanılır? ({d_yaz})'
    aciklama = (f'KPSS {duzey_ad.lower()} {alt}–{ust} puanla nereye atanılır? {d_yaz} döneminde taban puanı bu aralıkta olan '
                f'{tam(len(rows))} kadroya {tam(yerlesen)} kişi yerleşti. Unvan, il ve kurum dökümü.')
    kok = '../../../'
    unvanlar = {}
    for r in rows:
        unvanlar.setdefault(' '.join(str(r.get('unvan') or '').split()), []).append(r)
    unvan_satir = []
    for u in sorted(unvanlar, key=lambda u: (-len(unvanlar[u]), _kucuk(u))):
        ad = baslik_hali(u) if u else '—'
        ad_h = f'<a href="../{esc(sluglar[u])}/">{esc(ad)}</a>' if u in sluglar else esc(ad)
        unvan_satir.append([ad_h, tam(len(unvanlar[u])), tam(sum(r.get('kontenjan') or 0 for r in unvanlar[u])), _p(min(r['min'] for r in unvanlar[u]))])
    iller = {}
    for r in rows:
        il = _duzgun(r.get('il'))
        if il:
            iller.setdefault(il, []).append(r)
    il_satir = [[il_baglantisi(il, kok), tam(len(iller[il])), _p(min(r['min'] for r in iller[il]))]
                for il in sorted(iller, key=lambda i: (-len(iller[i]), _kucuk(i)))[:ARALIK_IL_N]]
    il_bolum = (f'<section class="bolum"><div class="bolum-bas"><h2>İllere göre</h2></div>{_tablo(["İl", "Kadro sayısı", "En düşük puan"], il_satir)}</section>'
                if len(il_satir) >= 3 else '')
    dokum = _tablo(['Kadro (ünvan)', 'Kurum', 'İl', 'Kontenjan', 'Taban puan'],
                   [[esc(baslik_hali(' '.join(str(r.get('unvan') or '').split()))), esc(_kurum(r.get('kurum'))), esc(_duzgun(r.get('il'))),
                     tam(r.get('kontenjan') or 0), _p(r['min'], 3)] for r in rows[:ARALIK_N]])
    kisik = f'<p class="kp-note">En düşük puanlı ilk {ARALIK_N} kadro gösteriliyor.</p>' if len(rows) > ARALIK_N else ''
    diger = {a: v for a, v in araliklar.items() if a != alt}
    diger_h = f'<p>Diğer aralıklar: {_aralik_baglantilari(diger, "../")}</p>' if diger else ''
    kir = [('KPSS Taban Puanları', '../../'), (duzey_ad, '../'), (f'{alt}–{ust} puan', None)]
    icerik = (_hero(_crumbs(kok, kir), f'KPSS {duzey_ad} {alt}–{ust} Puanla Nereye Atanılır?', giris)
              + f'<main id="icerik" class="wrap kp-main"><section class="bolum"><div class="bolum-bas"><h2>Unvana göre <span class="sayi">{len(unvan_satir)}</span></h2></div>'
              + _tablo(['Kadro (ünvan)', 'Kadro sayısı', 'Kontenjan', 'En düşük puan'], unvan_satir) + f'</section>{il_bolum}'
              f'<section class="bolum"><div class="bolum-bas"><h2>{esc(d_yaz)} dönemi kadro kadro puanlar <span class="sayi">{len(rows)}</span></h2></div>{dokum}{kisik}</section>'
              f'<section class="bolum">{diger_h}<p><a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p>'
              f'<p><a href="https://t.me/kpsstercihi" target="_blank" rel="noopener" data-a="telegram" data-a-x="aralik">Tercih kılavuzu çıkınca Telegram kanalında duyuruyoruz →</a></p></section></main>')
    yol = f'{duzey_slug}/{aralik_slug(alt)}/'
    kirinti = [('Ana sayfa', base), ('KPSS Taban Puanları', base + KLASOR + '/'), (duzey_ad, f'{base}{KLASOR}/{duzey_slug}/'),
               (f'{alt}–{ust} puan', f'{base}{KLASOR}/{yol}')]
    return _sayfa(base, yol, 3, baslik, aciklama, kirinti, icerik, dizin=len(rows) >= MIN_ARALIK_SATIR)


SORU_ESIKLERI = (70, 75, 80, 85)


def duzey_sorulari(duzey_ad, son_donem, araliklar):
    """Düzey sayfasının ve llms.txt'nin kısa soru-cevapları (arama motoru ve yapay zekâ asistanı doğrudan alıntılayabilsin).
    araliklar: araliklari_grupla(son dönem). Tamamı veriden hesaplanır; sabit dolgu ve tahmin yok."""
    rows = [r for v in araliklar.values() for r in v]
    if not rows:
        return []
    d, dz, n = donem_yaz(son_donem), duzey_ad.lower(), len(rows)
    en = min(rows, key=lambda r: (r['min'], str(r.get('unvan')), str(r.get('kurum'))))
    yer = ', '.join(p for p in (_kurum(en.get('kurum')), _duzgun(en.get('il'))) if p)
    unvan = baslik_hali(' '.join(str(en.get('unvan') or '').split()))
    sc = [(f'{d} KPSS {dz} en düşük taban puanı kaç?',
           f'{d} merkezi yerleştirmesinde en düşük puanla yerleşilen {dz} kadrosu {unvan}' + (f' ({yer})' if yer else '') + f' oldu: {sayi(en["min"])}.')]
    for esik in SORU_ESIKLERI:
        k = sum(1 for r in rows if r['min'] < esik)
        if 0 < k < n:
            sc.append((f'KPSS {dz} {esik} puanla atanılır mı?',
                       f'{d} döneminde puanı açıklanan {tam(n)} {dz} kadrosunun {tam(k)} tanesinde taban puan {esik} puanın altındaydı. '
                       'Her kadronun nitelik koşulları ayrıca aranır.'))
    dolu = max(araliklar, key=lambda a: (len(araliklar[a]), -a))
    if len(araliklar) > 1:
        sc.append((f'KPSS {dz} kadrolarının çoğu hangi puan aralığında?',
                   f'{d} döneminde en çok kadro {dolu}–{dolu + ARALIK} puan aralığındaydı: {tam(n)} kadronun {tam(len(araliklar[dolu]))} tanesi.'))
    return sc


def _soru_bolumu(sorular):
    if not sorular:
        return ''
    veri = {'@context': 'https://schema.org', '@type': 'FAQPage',
            'mainEntity': [{'@type': 'Question', 'name': s, 'acceptedAnswer': {'@type': 'Answer', 'text': c}} for s, c in sorular]}
    ld = json.dumps(veri, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e')
    return ('<section class="bolum"><div class="bolum-bas"><h2>Kısa cevaplar</h2></div>'
            + ''.join(f'<h3>{esc(s)}</h3><p>{esc(c)}</p>' for s, c in sorular) + f'<script type="application/ld+json">{ld}</script></section>')


def kisa_bilgiler(docs):
    """llms.txt için: [(düzey slug, düzey adı, son dönem, [(soru, cevap)], [dizindeki aralık alt sınırları])]."""
    sonuc = []
    for slug, ad in DUZEYLER:
        try:
            veri = json.loads((Path(docs) / 'puanlar' / f'{slug}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not veri.get('donemler'):
            continue
        son = max(veri['donemler'], key=_donem_anahtar)
        ar = araliklari_grupla(veri['donemler'][son])
        sonuc.append((slug, ad, son, duzey_sorulari(ad, son, ar), sorted(a for a in ar if len(ar[a]) >= MIN_ARALIK_SATIR)))
    return sonuc


HUB_SURUM = 1   # docs/taban.css ve docs/taban.js değişince artır
HUB_SATIR = 12  # tabloda ilk açılışta görünen kadro; kalanı düğmeyle açılır (betik yoksa hepsi görünür)
PUAN_TURU = {'lisans': 'P3', 'onlisans': 'P93', 'ortaogretim': 'P94'}


def _yuzde(x, alt, ust):
    return round(max(0, min(100, (x - alt) / (ust - alt) * 100)), 2)


def _hub_dagilim(p):
    """Son dönemde kadroların taban puana göre dağılımı; her sütun o aralığın 'bu puanla nereye atanılır' sayfasına gider."""
    gruplar = araliklari_grupla(p['donemler'][p['son']])
    if not gruplar:
        return ''
    en_cok = max(len(v) for v in gruplar.values())
    sutun = ''
    for a in range(min(gruplar), max(gruplar) + ARALIK, ARALIK):
        n = len(gruplar.get(a, []))
        ic = f'<b>{tam(n)}</b><i style="--o:{n / en_cok:.4f}"></i><span>{a}–{a + ARALIK}</span>'
        etiket = f'aria-label="{a}–{a + ARALIK} puan: {tam(n)} kadro"'
        sutun += (f'<a class="tp-sutun" data-alt="{a}" href="{p["slug"]}/{aralik_slug(a)}/" {etiket}>{ic}</a>' if a in p['araliklar']
                  else f'<span class="tp-sutun" data-alt="{a}" role="img" {etiket}>{ic}</span>')
    return (f'<div class="tp-grafik"><h3>Kaç kadro hangi puanla doldu?</h3><div class="tp-dagilim">{sutun}</div>'
            '<p class="tp-alt">Sütuna dokun, o puandaki kadroları gör.</p></div>')


def _hub_seyir(p):
    """Dönem dönem ortalama taban puan çizgisi. Yazılar SVG dışında: dar ekranda küçülmez."""
    nokta = [(d, statistics.fmean(m)) for d in sorted(p['donemler'], key=_donem_anahtar) if (m := _puanlar(p['donemler'][d], 'min'))]
    if len(nokta) < 2:
        return ''
    alt, ust = min(v for _, v in nokta), max(v for _, v in nokta)
    ust = ust if ust > alt else alt + 1
    yer = [((i + .5) / len(nokta) * 100, 100 - _yuzde(v, alt, ust)) for i, (_, v) in enumerate(nokta)]
    cizgi = ' '.join(f'{x:.2f},{y:.2f}' for x, y in yer)
    noktalar = ''
    for i, ((x, y), (_, v)) in enumerate(zip(yer, nokta)):   # yazı çizginin üstüne binmesin: çukurda alta, yokuşta sola, inişte sağa
        once, sonra = nokta[i - 1][1] if i else None, nokta[i + 1][1] if i + 1 < len(nokta) else None
        cukur = all(k is None or v < k for k in (once, sonra))
        yon = 'cukur' if cukur else 'yokus' if sonra is not None and sonra > v else 'inis' if once is not None and sonra is not None and once > v else ''
        noktalar += f'<li{f" class={chr(34)}{yon}{chr(34)}" if yon else ""} style="left:{x:.2f}%;top:{y:.2f}%"><b>{sayi(v, 1)}</b></li>'
    eksen = ''.join(f'<span>{esc(donem_yaz(d)[2:])}</span>' for d, _ in nokta)
    return (f'<div class="tp-grafik"><h3>Ortalama taban puan nasıl değişti?</h3><div class="tp-seyir"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
            f'<polyline points="{cizgi}"/></svg><ul>{noktalar}</ul></div><div class="tp-eksen">{eksen}</div></div>')


def _hub_tablo(p):
    son, onceki = p['son'], p['onceki']
    satirlar = [(u, d[son], d.get(onceki) or []) for u, d in p['grup'].items() if d.get(son)]
    satirlar.sort(key=lambda s: (-sum(r.get('kontenjan') or 0 for r in s[1]), _kucuk(s[0])))
    minler = _puanlar(p['donemler'][son], 'min')
    alt = int(min(min(minler), 95) // 5 * 5) if minler else 50
    govde = ''
    for u, rows, eski in satirlar:
        o, e, ad = _ozet(rows), _ozet(eski), baslik_hali(u)
        ad_h = f'<a href="{p["slug"]}/{esc(p["sluglar"][u])}/">{esc(ad)}</a>' if u in p['sluglar'] else esc(ad)
        bar = ''
        if o['min'] is not None and o['max'] is not None:
            sol, sag = _yuzde(o['min'], alt, 100), _yuzde(o['max'], alt, 100)
            bar = f'<span class="tp-bar" aria-hidden="true"><i style="left:{sol:g}%;width:{max(sag - sol, 0):.2f}%"></i></span>'
        m = ' '.join(str(x) for x in sorted(_puanlar(rows, 'min')))
        govde += (f'<tr data-ad="{esc(_kucuk(ad))}" data-k="{o["kontenjan"]}" data-m="{m}"><th scope="row">{ad_h}<small>{tam(o["kadro"])} kadro</small></th>'
                  f'<td class="tp-kont" data-et="Kontenjan">{tam(o["kontenjan"])}</td><td class="tp-min">{_p(o["min"])}</td><td class="tp-ara">{bar}</td>'
                  f'<td class="tp-max">{_p(o["max"])}</td>'
                  + (f'<td class="tp-eski{"" if e["min"] is not None else " bos"}" data-et="{esc(donem_yaz(onceki))} en düşük">{_p(e["min"])}</td>' if onceki else '') + '</tr>')
    bas = ('<th scope="col">Kadro</th><th scope="col" class="tp-kont">Kontenjan</th><th scope="col" class="tp-min">En düşük puan</th><td></td>'
           '<th scope="col" class="tp-max">En yüksek puan</th>' + (f'<th scope="col" class="tp-eski">{esc(donem_yaz(onceki))} en düşük</th>' if onceki else ''))
    return ('<div class="tp-suz"><label><span class="sr-only">Kadro ara</span><input type="search" class="tp-ara-kutu" placeholder="Kadro ara: memur, mühendis…" autocomplete="off"></label>'
            '<label class="tp-sira">Sırala<select><option value="k">Kontenjan: çoktan aza</option><option value="d">En düşük puan: düşükten</option>'
            '<option value="y">En düşük puan: yüksekten</option><option value="a">Kadro adı: A–Z</option></select></label></div>'
            f'<div class="tablo-kap"><table class="tp-tablo" data-alt="{alt}" data-ilk="{HUB_SATIR}"><thead><tr>{bas}</tr></thead><tbody>{govde}</tbody></table></div>'
            f'<p class="tp-yok" hidden>Bu adla kadro yok.</p><button type="button" class="btn btn-ikinci tp-hepsi" hidden>{len(satirlar)} kadro adının hepsini göster</button>')


def _hub_panel(p):
    """Bir mezuniyetin bölümü: dört sayı, iki grafik, kadro tablosu."""
    son, onceki, ad = p['son'], p['onceki'], p['ad']
    o = _ozet(p['donemler'][son])
    eski = _ozet(p['donemler'][onceki])['ort'] if onceki else None
    degisim = ''
    if o['ort'] is not None and eski is not None:
        fark = round(o['ort'] - eski, 2)
        degisim = f'{donem_yaz(onceki)} ile aynı' if fark == 0 else f'{donem_yaz(onceki)} dönemine göre {sayi(abs(fark))} {"yüksek" if fark > 0 else "düşük"}'
    kutular = [('En düşük puan', _p(o['min']), ''), ('Ortalama taban', _p(o['ort']), degisim), ('En yüksek puan', _p(o['max']), ''),
               ('Kontenjan', tam(o['kontenjan']), f'{tam(o["kadro"])} kadroda')]
    sayilar = ''.join(f'<div><dt>{esc(a)}</dt><dd>{b}</dd>' + (f'<dd class="tp-ek">{esc(c)}</dd>' if c else '') + '</div>' for a, b, c in kutular)
    grafik = _hub_dagilim(p) + _hub_seyir(p)
    diger = f'<a href="{p["slug"]}/">Eski dönemlerle birlikte bütün {esc(ad.lower())} kadroları →</a>'
    if p['bolum_n']:
        diger += f'<a href="{p["slug"]}/bolumler/">Bölümüne göre {esc(ad.lower())} taban puanları →</a>'
    return (f'<section class="tp-panel" id="{p["slug"]}" data-duzey="{p["slug"]}" aria-labelledby="tp-{p["slug"]}"><h2 id="tp-{p["slug"]}">KPSS {esc(ad)} Taban Puanları {esc(donem_yaz(son))}</h2>'
            f'<dl class="tp-sayilar">{sayilar}</dl>' + (f'<div class="tp-grafikler">{grafik}</div>' if grafik else '')
            + f'{_hub_tablo(p)}<p class="tp-diger">{diger}</p></section>')


def hub_sayfasi(base, paneller, ilk_yil, son_yil, csv_satir=0):
    """paneller: her mezuniyet için {'slug','ad','son','onceki','donemler','grup','sluglar','araliklar','bolum_n'}."""
    kok = '../'
    son = donem_yaz(max((p['son'] for p in paneller), key=_donem_anahtar))
    baslik = f'KPSS {son} Taban Puanları ve En Düşük Atama Puanları'
    aciklama = (f'KPSS {son} yerleştirme taban puanları: lisans, önlisans ve ortaöğretim kadrolarının en düşük ve en yüksek atama puanları, '
                f'{ilk_yil}–{son_yil} karşılaştırmasıyla.')
    dugme = ''.join(f'<a class="tab" href="#{p["slug"]}" data-duzey="{p["slug"]}">{esc(p["ad"])}<small>({PUAN_TURU[p["slug"]]})</small></a>' for p in paneller)
    hero = (f'<section class="kp-hero tp-hero"><div class="wrap">{_crumbs(kok, [("KPSS Taban Puanları", None)])}<h1>{esc(baslik)}</h1>'
            f'<div class="tp-arac"><nav class="tp-duzey" aria-label="Mezuniyet">{dugme}</nav>'
            '<form class="tp-form" hidden><label for="tp-puan">KPSS puanın</label><input id="tp-puan" type="text" inputmode="decimal" placeholder="ör. 82,5" autocomplete="off" maxlength="9"></form>'
            '<p class="tp-sonuc" aria-live="polite" hidden></p></div></div></section>')
    kart = [('puanlar/', 'Tercih robotu', 'Puanına, bölümüne ve iline göre kadroları listele.'),
            ('analiz/', 'Puan istatistikleri', 'Dönem değişimi ve kadro puan sıralaması.'),
            ('il/', 'İl il taban puanları', 'İlindeki kadrolar ve açık ilanlar.')]
    kartlar = ''.join(f'<a class="tp-kart" href="{kok}{h}"><strong>{a}</strong><span>{b}</span></a>' for h, a, b in kart)
    if csv_satir:
        kartlar += (f'<a class="tp-kart" href="{CSV_ADI}" download data-a="tikla" data-a-x="csv"><strong>Excel tablosunu indir</strong>'
                    f'<span>{ilk_yil}–{son_yil} arasındaki {tam(csv_satir)} kadro (CSV).</span></a>')
    icerik = (f'<link rel="stylesheet" href="{kok}taban.css?v={HUB_SURUM}">{hero}<main id="icerik" class="wrap kp-main tp-main">'
              + ''.join(_hub_panel(p) for p in paneller)
              + f'<nav class="tp-kartlar" aria-label="İlgili sayfalar">{kartlar}</nav></main><script src="{kok}taban.js?v={HUB_SURUM}"></script>')
    kirinti = [('Ana sayfa', base), ('KPSS Taban Puanları', base + KLASOR + '/')]
    return _sayfa(base, '', 1, baslik, aciklama, kirinti, icerik)


# ------------------------------------------------------------------ bölüm (üniversite bölümü) sayfaları
_TR_SIRA = {c: i for i, c in enumerate('abcçdefgğhıijklmnoöprsştuüvyz')}


def _tr_anahtar(s):
    """Türkçe alfabe sırası (ç, ğ, ı, ö, ş, ü doğru yerde)."""
    return [_TR_SIRA.get(c, 100 + ord(c)) for c in _kucuk(s)]


def bolum_gruplari(bolum_veri):
    """{küçük harfli ad: {'ad': büyük harfli ad, 'kodlar': {kod}}} — aynı adı taşıyan kodlar tek bölümde birleşir."""
    g = {}
    for kod, ad in (bolum_veri.get('bolumler') or {}).items():
        sade = ' '.join(str(ad or '').split())
        if not sade:
            continue
        o = g.setdefault(_kucuk(sade), {'ad': sade, 'kodlar': set()})
        o['kodlar'].add(str(kod))
    return g


def _liste_bolumleri(liste, kod_bolum, tum_kodlar):
    """Bir nitelik listesinin özel olarak kabul ettiği bölüm anahtarları. puanlar.js bolumDurumu ile aynı kural:
    tam kod eşleşmesi ya da 'NNNN-*' ön eki (kod, '-*' atılmış ön ekle başlıyorsa); '*' ve '?' özel sayılmaz."""
    bul = set()
    for e in liste:
        if e == '*' or e == '?':
            continue
        if e.endswith('-*'):
            on = e[:-1]
            bul.update(kod_bolum[k] for k in tum_kodlar if k.startswith(on))
        elif e in kod_bolum:
            bul.add(kod_bolum[e])
    return bul


def _liste_kodlari(liste, kod_bolum, tum_kodlar):
    """_liste_bolumleri ile aynı kural; bölüm adı yerine kabul edilen kodları döndürür."""
    bul = set()
    for e in liste:
        if e == '*' or e == '?':
            continue
        if e.endswith('-*'):
            bul.update(k for k in tum_kodlar if k.startswith(e[:-1]))
        elif e in kod_bolum:
            bul.add(e)
    return bul


def bolum_satirlari(veri, bolum_veri):
    """Son BOLUM_DONEM dönemde her bölümü adıyla/koduyla arayan kadrolar.
    Dönüş: ({bölüm anahtarı: [(dönem, satır)]}, tüm bölümlere açık ('*') kadro satırları [(dönem, satır)], kullanılan dönemler)."""
    gruplar = bolum_gruplari(bolum_veri)
    kod_bolum = {k: ad for ad, o in gruplar.items() for k in o['kodlar']}
    tum_kodlar = list(kod_bolum)
    donemler = sorted(veri['donemler'], key=_donem_anahtar)[-BOLUM_DONEM:]
    nit = bolum_veri.get('nitelikler') or {}
    ozel, acik = {}, []
    for d in donemler:
        listeler = nit.get(d) or {}
        onbellek = {}
        for r in veri['donemler'][d]:
            kodlar, hepsi = set(), False
            for n in r.get('nit') or []:
                l = listeler.get(n) or []
                if '*' in l:
                    hepsi = True
                anahtar = tuple(l)
                if anahtar not in onbellek:
                    onbellek[anahtar] = _liste_kodlari(l, kod_bolum, tum_kodlar)
                kodlar |= onbellek[anahtar]
            # bölüm, adını taşıyan BÜTÜN kodlar kabul ediliyorsa sayılır (puanlar.js 'uygun'; yalnız bir kısmı 'kismi'
            # olur ve sayılmaz) — /nereye/ aracının merkezi atama listesiyle aynı sonuç
            bul = {kod_bolum[k] for k in kodlar if gruplar[kod_bolum[k]]['kodlar'] <= kodlar}
            for b in bul:
                ozel.setdefault(b, []).append((d, r))
            if hepsi and not bul:
                acik.append((d, r))
    return ozel, acik, donemler


def bolum_slug_adlari(ozel):
    """Sayfası açılacak bölümler: puanı olan özel kadro sayısı en az MIN_BOLUM_SATIR."""
    return [b for b, l in ozel.items() if sum(1 for _, r in l if isinstance(r.get('min'), (int, float))) >= MIN_BOLUM_SATIR]


def bolum_sayfalari(ozel, gruplar, duzey_slug):
    """{bölüm: (kendi slug'ı, ana bölüm)}. Aynı kadroları kabul eden bölümler tek sayfada toplanır (23 Aralık 2026: 537 sayfanın
    499'u birbirinin kopyasıydı). Ana sayfa Google'da en çok tıklanan adrestir (bolum_oncelik.json: tıklama × 100 + gösterim);
    kayıt yoksa en kısa ad. Diğer adresler oraya yönlenir."""
    secili = bolum_slug_adlari(ozel)
    sl = benzersiz_sluglar([gruplar[b]['ad'] for b in secili])
    slug = {b: sl[gruplar[b]['ad']] for b in secili}
    try:
        oncelik = json.loads((Path(__file__).parent / 'bolum_oncelik.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        oncelik = {}
    kume = {}
    for b in secili:
        kume.setdefault(frozenset(id(r) for _, r in ozel[b]), []).append(b)
    ana = {}
    for uyeler in kume.values():
        ilk = min(uyeler, key=lambda b: (-oncelik.get(f'{duzey_slug}/{slug[b]}', 0), len(b), _tr_anahtar(b)))
        ana.update(dict.fromkeys(uyeler, ilk))
    return {b: (slug[b], ana[b]) for b in secili}


def _ad_listesi(adlar):
    """'Tarım — Seracılık', 'Tarım — Bağcılık' -> 'Tarım (Bağcılık, Seracılık)': lise alanının adı her dalda tekrarlanmaz."""
    alan = {}
    for ad in sorted(adlar, key=_tr_anahtar):
        a, _, dal = ad.partition(' — ')
        alan.setdefault(a, []).append(dal)
    return ', '.join(a + (f' ({", ".join(d for d in dallar if d)})' if any(dallar) else '') for a, dallar in alan.items())


def _bolum_cta(kok, duzey_slug, ad):
    from urllib.parse import quote
    href = f'{kok}nereye/?d={duzey_slug}&b={quote(ad, safe="")}'
    return f'<p><a href="{esc(href)}">Puanınla şu an hangi ilanlara başvurabileceğini gör →</a></p>'


def bolum_basligi(ad, duzey_ad, kullanilan=()):
    """Arama başlığı: sınıra sığan ve daha önce verilmemiş ilk kalıp.
    Aynı bölüm iki düzeyde varsa (Lojistik Yönetimi: lisans + önlisans) ikincisi düzey adıyla ayrılır. Hiçbiri sığmayan uzun adda
    'Alan — Dal' için dal, 'Ad / Eski ad' için ilk ad kullanılır; başlık ad ortasından kesilip iki sayfada aynı olmaz."""
    sinir = _su().TITLE_SINIRI
    soru = f'{ad} mezunları KPSS ile hangi kadrolara atanır?'
    adaylar = [f'{soru} ({duzey_ad})', soru]
    kisa = ad.split(' — ', 1)[1] if ' — ' in ad else ad.split(' / ', 1)[0]
    for a in dict.fromkeys((ad, kisa)):
        adaylar += [f'{a} mezunları KPSS kadroları ({duzey_ad})', f'{a} mezunları KPSS kadroları', f'{a} KPSS kadroları ({duzey_ad})', f'{a} KPSS kadroları']
    return next((b for b in adaylar if len(b) <= sinir and b not in kullanilan), f'{ad} KPSS kadroları')


def bolum_sayfasi(base, duzey_slug, duzey_ad, bolum_ad, slug, satirlar, acik_sayi, donemler, dizin=True, baslik=None, ortak=()):
    """satirlar: [(dönem, satır)] — bu bölümü özel olarak kabul eden kadrolar; acik_sayi: aynı dönemlerde tüm bölümlere açık kadro sayısı;
    ortak: aynı kadroları kabul ettiği için bu sayfada toplanan diğer bölümler."""
    ad = baslik_hali(bolum_ad)
    dz = duzey_ad.lower()
    puanli = [(d, r) for d, r in satirlar if isinstance(r.get('min'), (int, float))]
    bos = len(satirlar) - len(puanli)
    kont = sum(r.get('kontenjan') or 0 for _, r in satirlar)
    mins = [r['min'] for _, r in puanli]
    unvanlar = {}
    for _, r in satirlar:
        unvanlar.setdefault(' '.join(str(r.get('unvan') or '').split()) or '—', []).append(r)
    en_unvan = sorted(unvanlar, key=lambda u: (-len(unvanlar[u]), _kucuk(u)))
    ilk_d, son_d = donem_yaz(donemler[0]), donem_yaz(donemler[-1])
    baslik_h1 = f'{ad} mezunları KPSS ile hangi kadrolara atanır?'
    baslik = baslik or bolum_basligi(ad, duzey_ad)
    kisa = (f'{ilk_d}–{son_d} KPSS {dz} yerleştirmelerinde {ad} mezunlarının başvurabildiği {tam(len(satirlar))} kadro vardı; toplam kontenjan {tam(kont)}. '
            f'Yerleşilen kadrolarda en düşük taban puan {_p(min(mins))}, en yüksek {_p(max(mins))} oldu. '
            f'En çok kadro açılan unvan {baslik_hali(en_unvan[0])} ({tam(len(unvanlar[en_unvan[0]]))} kadro).')
    aciklama = (f'{ad} mezunları KPSS ile hangi kadrolara atanır? {ilk_d}–{son_d} dönemlerinde {tam(len(satirlar))} kadro, '
                f'taban puanlar {_p(min(mins), 0)}–{_p(max(mins), 0)}. Unvan, kurum ve il dökümü.')
    kok = '../../../../'
    # unvan özeti
    unvan_satir = []
    for u in en_unvan:
        rs = unvanlar[u]
        m = [r['min'] for r in rs if isinstance(r.get('min'), (int, float))]
        unvan_satir.append([esc(baslik_hali(u) if u != '—' else u), tam(len(rs)), tam(sum(r.get('kontenjan') or 0 for r in rs)),
                            _p(min(m)) if m else '—', _p(max(m)) if m else '—'])
    unvan_tablo = _tablo(['Kadro (ünvan)', 'Kadro sayısı', 'Kontenjan', 'En düşük puan', 'En yüksek puan'], unvan_satir)
    # hesaplanmış kısa tespitler
    kurumlar, iller, donem_n = {}, {}, {}
    for d, r in satirlar:
        k = _kurum(r.get('kurum'))
        if k:
            kurumlar[k] = kurumlar.get(k, 0) + 1
        il = _duzgun(r.get('il'))
        if il:
            iller[il] = iller.get(il, 0) + 1
        donem_n[d] = donem_n.get(d, 0) + 1
    tespit = []
    if kurumlar:
        ilk = sorted(kurumlar, key=lambda k: (-kurumlar[k], _kucuk(k)))[:3]
        tespit.append(f'{ad} mezunlarına en çok kadro açan kurumlar: ' + ', '.join(f'{k} ({tam(kurumlar[k])} kadro)' for k in ilk) + '.')
    if iller:
        ilk = sorted(iller, key=lambda i: (-iller[i], _kucuk(i)))[:3]
        tespit.append('En çok kadro bulunan iller: ' + ', '.join(f'{i} ({tam(iller[i])} kadro)' for i in ilk) + '.')
    tespit.append('Dönem dönem kadro sayısı: ' + ', '.join(f'{donem_yaz(d)}: {tam(donem_n[d])}' for d in donemler if d in donem_n) + '.')
    if bos:
        tespit.append(f'Bu kadroların {tam(bos)} tanesine ilgili dönemde yerleşen olmadı; bunların puanı yoktur ve aşağıdaki dökümde yer almaz.')
    if acik_sayi:
        tespit.append(f'Ayrıca bu dönemlerde {tam(acik_sayi)} kadro tüm {dz} bölümlerine açıktı.')
    ortak_h = (f'<section class="bolum"><h2>Aynı kadrolara başvurabilen diğer bölümler</h2><p>{esc(_ad_listesi(baslik_hali(o) for o in ortak))}</p></section>'
               if ortak else '')
    tespit_h = ortak_h + '<section class="bolum">' + ''.join(f'<p>{esc(c)}</p>' for c in tespit) + '</section>'
    # kadro kadro döküm
    rows = sorted(puanli, key=lambda x: (-_donem_anahtar(x[0])[0], -_donem_anahtar(x[0])[1], -x[1]['min'], str(x[1].get('kurum'))))
    dokum = _tablo(['Dönem', 'Kurum', 'İl', 'Kadro', 'Kontenjan', 'Taban puan'],
                   [[esc(donem_yaz(d)), esc(_kurum(r.get('kurum'))), esc(_duzgun(r.get('il'))),
                     esc(baslik_hali(' '.join(str(r.get('unvan') or '').split())) or '—'), tam(r.get('kontenjan') or 0), _p(r['min'], 3)]
                    for d, r in rows[:BOLUM_N]])
    kisik = f'<p class="kp-note">En yeni dönemden başlayarak ilk {BOLUM_N} kadro gösteriliyor.</p>' if len(rows) > BOLUM_N else ''
    kir = [('KPSS Taban Puanları', '../../../'), (duzey_ad, '../../'), ('Bölümler', '../'), (ad, None)]
    icerik = (_hero(_crumbs(kok, kir), baslik_h1, kisa)
              + f'<main id="icerik" class="wrap kp-main">{tespit_h}'
              f'<section class="bolum"><div class="bolum-bas"><h2>Kadro (ünvan) özeti <span class="sayi">{len(unvan_satir)}</span></h2></div>{unvan_tablo}</section>'
              f'<section class="bolum"><div class="bolum-bas"><h2>Kadro kadro taban puanlar <span class="sayi">{len(rows)}</span></h2></div>{dokum}{kisik}</section>'
              f'<section class="bolum">{_bolum_cta(kok, duzey_slug, ad)}'
              f'<p><a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p>'
              f'<p><a href="../">← Tüm {esc(dz)} bölümleri</a></p></section></main>')
    yol = f'{duzey_slug}/bolumler/{slug}/'
    kirinti = [('Ana sayfa', base), ('KPSS Taban Puanları', base + KLASOR + '/'), (duzey_ad, f'{base}{KLASOR}/{duzey_slug}/'),
               ('Bölümler', f'{base}{KLASOR}/{duzey_slug}/bolumler/'), (ad, f'{base}{KLASOR}/{yol}')]
    return _sayfa(base, yol, 4, baslik, aciklama, kirinti, icerik, dizin=dizin)


def bolum_dizin_sayfasi(base, duzey_slug, duzey_ad, liste, donemler):
    """liste: [(bölüm adı, slug, kadro sayısı, en düşük puan)] — Türkçe alfabe sırasında."""
    dz = duzey_ad.lower()
    kok = '../../../'
    ilk_d, son_d = donem_yaz(donemler[0]), donem_yaz(donemler[-1])
    baslik = f'KPSS {duzey_ad} Bölümlerine Göre Atanabilecek Kadrolar'
    giris = (f'{ilk_d}–{son_d} KPSS {dz} yerleştirmelerinde {tam(len(liste))} bölümün mezunları için ayrı kadro ve taban puan dökümü var. '
             f'Bölümünüzü seçin; o bölümü özel olarak arayan kadroları, kurumları ve taban puanlarını görün.')
    aciklama = f'{tam(len(liste))} {dz} bölümü için KPSS ile atanılabilecek kadroların taban puanları ({ilk_d}–{son_d}). Bölümüne göre kadro, kurum ve il dökümü.'
    satir = [[f'<a href="{esc(s)}/">{esc(baslik_hali(a))}</a>', tam(n), _p(m)] for a, s, n, m in liste]
    kir = [('KPSS Taban Puanları', '../../'), (duzey_ad, '../'), ('Bölümler', None)]
    icerik = (_hero(_crumbs(kok, kir), baslik, giris)
              + f'<main id="icerik" class="wrap kp-main"><section class="bolum"><div class="bolum-bas"><h2>{esc(duzey_ad)} bölümleri <span class="sayi">{len(liste)}</span></h2></div>'
              + _tablo(['Bölüm', 'Kadro sayısı', 'En düşük taban puan'], satir)
              + f'<p class="kp-note">Bölüm sayfası, son {BOLUM_DONEM} dönemde puanı olan en az {MIN_BOLUM_SATIR} kadro bulunan bölümler için vardır.</p>'
              f'<p><a href="../">← KPSS {esc(dz)} taban puanları</a> · <a href="{kok}puanlar/">Puanını gir, tercih robotunu dene →</a></p></section></main>')
    yol = f'{duzey_slug}/bolumler/'
    kirinti = [('Ana sayfa', base), ('KPSS Taban Puanları', base + KLASOR + '/'), (duzey_ad, f'{base}{KLASOR}/{duzey_slug}/'),
               ('Bölümler', f'{base}{KLASOR}/{yol}')]
    return _sayfa(base, yol, 3, baslik, aciklama, kirinti, icerik)


def _bolum_uret(docs, base, slug, ad, veri, adresler, basliklar=None):
    """Bir düzey için bölüm sayfalarını ve dizinini yazar; adresleri ekler, sayfa sayısını döndürür.
    basliklar: önceki düzeylerde verilmiş arama başlıkları (iki sayfa aynı başlığı almasın)."""
    basliklar = set() if basliklar is None else basliklar
    try:
        bv = json.loads((docs / 'puanlar' / f'{slug}-bolum.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return 0
    ozel, acik, donemler = bolum_satirlari(veri, bv)
    gruplar = bolum_gruplari(bv)
    secili = bolum_slug_adlari(ozel)
    if not secili:
        return 0
    import ince_sayfa
    from site_uret import yonlendirme_sayfasi
    sayfalar = bolum_sayfalari(ozel, gruplar, slug)
    liste, yeni = [], []
    for b in sorted(secili, key=_tr_anahtar):
        bolum_ad, (s, ana) = gruplar[b]['ad'], sayfalar[b]
        satirlar = ozel[b]
        puanli = [r['min'] for _, r in satirlar if isinstance(r.get('min'), (int, float))]
        liste.append((bolum_ad, sayfalar[ana][0], len(satirlar), min(puanli)))
        if ana != b:
            _yaz(docs, f'{slug}/bolumler/{s}', yonlendirme_sayfasi(f'{base}{KLASOR}/{slug}/bolumler/{sayfalar[ana][0]}/', 'Bu sayfa'))
            continue
        uyeler = [o for o in sayfalar if sayfalar[o][1] == b]
        # dalların hepsi buradaysa başlıkta tek dal değil alanın adı yazar ('İnşaat Teknolojisi'); adres değişmez
        goster = next((o for o in uyeler if o == b.split(' — ')[0]), b)
        bolum_ad, ortak = gruplar[goster]['ad'], [gruplar[o]['ad'] for o in uyeler if o != goster]
        ozel_idler = {id(r) for _, r in satirlar}
        acik_n = sum(1 for _, r in acik if id(r) not in ozel_idler)
        baslik = bolum_basligi(baslik_hali(bolum_ad), ad, basliklar)
        basliklar.add(baslik)
        url, h = bolum_sayfasi(base, slug, ad, bolum_ad, s, satirlar, acik_n, donemler, baslik=baslik, ortak=ortak)
        # ince sayfa kalkanıyla aynı kelime ölçüsü: eşiğin altındaysa noindex yazılır ve site haritasına girmez
        dizin = ince_sayfa.ana_kelime_sayisi(h) >= ince_sayfa.MIN_KELIME
        if not dizin:
            url, h = bolum_sayfasi(base, slug, ad, bolum_ad, s, satirlar, acik_n, donemler, dizin=False, baslik=baslik, ortak=ortak)
        _yaz(docs, f'{slug}/bolumler/{s}', h)
        if dizin:
            yeni.append(url)
    url, h = bolum_dizin_sayfasi(base, slug, ad, liste, donemler)
    _yaz(docs, f'{slug}/bolumler', h)
    adresler.extend([url] + yeni)
    return len(liste)


def _yaz(docs, goreli, html_metin):
    p = docs / KLASOR / goreli / 'index.html'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html_metin, encoding='utf-8')


def _degisim_yaz(url, acik):
    """Sayfadaki açık ilan listesinin son değiştiği gün site haritasına (lastmod) geçsin; açık ilan yoksa tarih yazılmaz."""
    try:
        import kurum_sayfasi as ks
        gun = ks.son_ilan_gunu(acik)
        if gun:
            ks.SON_DEGISIM[url] = gun
    except Exception:
        pass


def puan_sayfalarini_uret(docs, base, ilanlar=None, sayfali=None, noindex=None, simdi=None):
    """docs/kpss-taban-puanlari/ altını baştan yazar; üretilen mutlak adresleri döndürür.
    `ilanlar` (liste.json kayıtları) verilirse kadro ve düzey sayfalarına başvurusu açık ilanlar eklenir."""
    adaylar = []
    if ilanlar:
        from datetime import datetime
        import statik_icerik as si
        adaylar = si.sec(ilanlar, {k.get('key') for k in ilanlar} if sayfali is None else sayfali, noindex or set(),
                         simdi or datetime.now(si.TR), en_cok=len(ilanlar))
    docs = Path(docs)
    if not base.endswith('/'):
        base += '/'
    veriler = {}
    for slug, ad in DUZEYLER:
        try:
            veriler[slug] = (ad, json.loads((docs / 'puanlar' / f'{slug}.json').read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    veriler = {s: v for s, v in veriler.items() if v[1].get('donemler')}
    csv_ham, csv_satir = csv_metni(veriler)   # unvanlar ÖSYM'nin yazdığı gibi kalsın diye birleştirmeden önce
    for _, veri in veriler.values():
        unvan_birlestir(veri)
    shutil.rmtree(docs / KLASOR, ignore_errors=True)
    if not veriler:
        return []
    yillar = [_donem_anahtar(d)[0] for _, v in veriler.values() for d in v['donemler']]
    ilk_yil, son_yil = min(yillar), max(yillar)
    adresler, paneller, bolum_basliklari = [], [], set()
    kok_url = base + KLASOR + '/'
    for slug, (ad, veri) in veriler.items():
        grup = unvanlari_grupla(veri)
        if not grup:
            continue
        son_donem = max(veri['donemler'], key=_donem_anahtar)
        sluglar = benzersiz_sluglar([u for u, d in grup.items() if sum(len(r) for r in d.values()) >= MIN_SATIR])
        for unvan, s in sluglar.items():
            acik_k = acik_kadro_ilanlari(adaylar, slug, unvan)
            url, h = kadro_sayfasi(base, slug, ad, unvan, s, grup[unvan], ilk_yil, son_yil, acik_k, son_donem)
            _yaz(docs, f'{slug}/{s}', h)
            if kadro_dizinlenir(grup[unvan]):
                adresler.append(url)
                _degisim_yaz(url, acik_k)
        for eski, yeni in UNVAN_ES.items():
            es = _ascii_slug(eski)
            if yeni in sluglar and es not in sluglar.values():
                _yaz(docs, f'{slug}/{es}', _su().yonlendirme_sayfasi(f'{kok_url}{slug}/{sluglar[yeni]}/', 'Bu sayfa'))
        sirali_d = sorted(veri['donemler'], key=_donem_anahtar)
        araliklar = {a: v for a, v in araliklari_grupla(veri['donemler'][son_donem]).items() if aralik_slug(a) not in sluglar.values()}
        onceki = (sirali_d[-2], araliklari_grupla(veri['donemler'][sirali_d[-2]])) if len(sirali_d) >= 2 else None
        for alt in sorted(araliklar):
            url, h = aralik_sayfasi(base, slug, ad, alt, son_donem, araliklar, sluglar, onceki)
            _yaz(docs, f'{slug}/{aralik_slug(alt)}', h)
            if len(araliklar[alt]) >= MIN_ARALIK_SATIR:
                adresler.append(url)
        bolum_adresleri = []
        bolum_n = _bolum_uret(docs, base, slug, ad, veri, bolum_adresleri, bolum_basliklari)
        adresler.extend(bolum_adresleri)
        acik_d = acik_kadro_ilanlari(adaylar, slug)
        url, h = duzey_sayfasi(base, slug, ad, grup, sluglar, son_donem, ilk_yil, son_yil, acik_d, araliklar,
                               duzey_sorulari(ad, son_donem, araliklar), bolum_n)
        _degisim_yaz(url, acik_d)
        _yaz(docs, slug, h)
        adresler.insert(0, url)
        paneller.append({'slug': slug, 'ad': ad, 'son': son_donem, 'onceki': sirali_d[-2] if len(sirali_d) >= 2 else None, 'donemler': veri['donemler'],
                         'grup': grup, 'sluglar': sluglar, 'araliklar': araliklar, 'bolum_n': bolum_n})
    if not paneller:
        return []
    url, h = hub_sayfasi(base, paneller, ilk_yil, son_yil, csv_satir)
    _yaz(docs, '', h)
    (docs / KLASOR / CSV_ADI).write_bytes(csv_ham.encode('utf-8-sig'))
    return [url] + adresler
