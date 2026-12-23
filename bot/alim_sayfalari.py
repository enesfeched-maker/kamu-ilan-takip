"""Kamu personel alımı sayfaları (docs/kamu-personel-alimi/): başvurusu açık ilanlar öğrenim düzeyine, KPSS şartına ve ilan türüne göre.

Rakip site 'lise mezunu kamu personel alımı', 'KPSS şartsız alım' gibi sorgularda bu tür liste sayfalarıyla çıkıyor; bizde yoktu.
Her cümle ve satır açık ilan listesinden (statik_icerik.sec: ana sayfayla aynı dışlamalar) ve docs/puanlar/*.json'dan hesaplanır.
Açık ilanı ALIM_MIN_ILAN'dan az olan grup sayfası açık kalır ama dizine girmez; ana sayfa (hub) her zaman dizindedir.
Ortak sayfa kabuğu yardımcıları (sayfa, hero, bolum) puanla_sayfalari ve nitelik_sayfalari tarafından da kullanılır."""
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

import analiz_sayfalari as an
import il_sayfalari
import puan_sarti
import puan_sayfalari as ps
from puan_sayfalari import esc, tam, donem_yaz, _crumbs, _kirinti_json

KLASOR = 'kamu-personel-alimi'
ALIM_MIN_ILAN = 3         # bundan az açık ilanı olan grup sayfası dizine girmez
ACIK_N = 100              # sayfadaki en çok ilan satırı
KAYNAK = 'Kaynak: KPSS Tercihi\'nin derlediği ilanlar.'
KAYNAK_PUAN = 'Taban puanlar: ÖSYM KPSS merkezi yerleştirme sayısal bilgileri.'
DUZEYLER = (('ortaogretim', 'Lise (ortaöğretim)'), ('onlisans', 'Önlisans'), ('lisans', 'Lisans'))   # sırayla: düşük öğrenimden yükseğe
PUAN_TURU = {'lisans': 'P3', 'onlisans': 'P93', 'ortaogretim': 'P94'}


# ------------------------------------------------------------------ ortak sayfa kabuğu (3 yeni sayfa ailesi kullanır)
def sayfa(base, klasor, yol, baslik, aciklama, kirinti, icerik, dizin=True):
    """Başlığa ' | KPSS Tercihi' eklenir; kok: klasör bir, alt sayfa iki derinlikte. (canonical, html)"""
    import site_uret as su
    kok = '../' * (2 if yol else 1)
    canonical = base + klasor + '/' + yol
    ek = (f'<meta property="og:url" content="{esc(canonical)}">' + _kirinti_json(base, kirinti)
          + ('' if dizin else '<meta name="robots" content="noindex,follow">'))
    html = (su.sayfa_basi(baslik + ' | KPSS Tercihi', aciklama, esc(canonical), kok, ek_head=ek)
            + f'<body class="kurum-page"><a class="skip" href="#icerik">İçeriğe geç</a>{su.ust_html(kok)}{icerik}{su.alt_html(kok)}</body></html>')
    return canonical, html


def hero(kirinti_html, eyebrow, baslik, giris):
    return (f'<section class="kp-hero"><div class="wrap">{kirinti_html}<span class="eyebrow">{esc(eyebrow)}</span>'
            f'<h1>{esc(baslik)}</h1><p>{esc(giris)}</p></div></section>')


def bolum(baslik, govde):
    return f'<section class="bolum"><div class="bolum-bas"><h2>{esc(baslik)}</h2></div>{govde}</section>'


def dosya_var(docs, *parcalar):
    return (Path(docs).joinpath(*parcalar, 'index.html')).is_file()


# ------------------------------------------------------------------ gruplar
def _sozlesmeli(k):
    return 'sözleşmeli' in ps._kucuk(str(k.get('ilan_turu') or ''))


def _isci(k):
    return k.get('ilan_turu') == 'İşçi' or k.get('kategori') == 'isci'


# (slug, kısa ad, başlık şablonu, süzgeç, düzey)
GRUPLAR = (
    ('', 'Tüm açık ilanlar', 'Kamu Personel Alımı {yil}: Açık İlanlar', lambda k: True, None),
    ('lise-mezunu', 'Lise mezunu', 'Lise Mezunu Kamu Personel Alımı {yil}', lambda k: 'ortaogretim' in (k.get('ogrenim') or []), 'ortaogretim'),
    ('onlisans-mezunu', 'Önlisans mezunu', 'Önlisans Mezunu Kamu Personel Alımı {yil}', lambda k: 'onlisans' in (k.get('ogrenim') or []), 'onlisans'),
    ('lisans-mezunu', 'Lisans mezunu', 'Lisans Mezunu Kamu Personel Alımı {yil}', lambda k: 'lisans' in (k.get('ogrenim') or []), 'lisans'),
    ('kpss-sartsiz', 'KPSS şartsız', 'KPSS Şartsız Kamu Personel Alımı {yil}', lambda k: k.get('kpss') == 'kpsssiz', None),
    ('kpss-p3', 'KPSS P3', 'KPSS P3 ile Alım Yapan Kurumlar {yil}', lambda k: 'P3' in puan_sarti.turler(k), 'lisans'),
    ('kpss-p93', 'KPSS P93', 'KPSS P93 ile Alım Yapan Kurumlar {yil}', lambda k: 'P93' in puan_sarti.turler(k), 'onlisans'),
    ('kpss-p94', 'KPSS P94', 'KPSS P94 ile Alım Yapan Kurumlar {yil}', lambda k: 'P94' in puan_sarti.turler(k), 'ortaogretim'),
    ('sozlesmeli-personel', 'Sözleşmeli personel', 'Sözleşmeli Personel Alımı {yil}', _sozlesmeli, None),
    ('belediye', 'Belediye', 'Belediye Personel Alımı {yil}', lambda k: k.get('kategori') == 'belediye', None),
    ('isci', 'Kamu işçi', 'Kamu İşçi Alımı {yil}', _isci, None),
)


# puan türü grubunun sluğu -> puan türü kodu
PUAN_GRUPLARI = {'kpss-p3': 'P3', 'kpss-p93': 'P93', 'kpss-p94': 'P94'}


def puan_yaz(v):
    """60 -> '60', 70.5 -> '70,5'."""
    return tam(v) if float(v).is_integer() else ps.sayi(v).rstrip('0').rstrip(',')


def sart_metni(k, kodlar=puan_sarti.VARSAYILAN_KODLAR):
    """'En az 60 (P3), 60 (P93)' — kodlardan metinde okunanlar; hiçbiri yoksa boş."""
    s = puan_sarti.sartlar(k)
    parcalar = [f'{puan_yaz(s[c])} ({c})' for c in kodlar if c in s]
    return 'En az ' + ', '.join(parcalar) if parcalar else ''


def sartli_satirlari(liste, kok, kodlar=puan_sarti.VARSAYILAN_KODLAR):
    """il_sayfalari.acik_satirlari ile aynı satırlar; her satırın sonuna okunan asgari puan eklenir."""
    govde = ''
    for k in liste:
        li = il_sayfalari.acik_satirlari([k], kok)[len('<ul>'):-len('</ul>')]
        ek = sart_metni(k, kodlar)
        if ek:
            ilk, _, son = li.rpartition('</span></li>')
            li = f'{ilk} · {esc(ek)}</span></li>{son}'
        govde += li
    return f'<ul>{govde}</ul>' if govde else ''


def acik_hepsi(ilanlar, sayfali=None, noindex=None, simdi=None):
    """Başvurusu açık, sayfası olan, dizinlenen ilanlar (en yakın son tarih önce); dışlamalar ana sayfayla aynı (statik_icerik.sec)."""
    if not ilanlar:
        return []
    import statik_icerik as si
    if sayfali is None:
        sayfali = {k.get('key') for k in ilanlar}
    return si.sec(ilanlar, sayfali, noindex or set(), simdi or datetime.now(si.TR), en_cok=len(ilanlar))


def gruplara_ayir(hepsi):
    """{slug: [ilan]} — her grup için süzülmüş açık ilanlar (sıra korunur)."""
    return {g[0]: [k for k in hepsi if g[3](k)] for g in GRUPLAR}


def dizinli_gruplar(gruplar):
    """Dizine girecek grup sluglarının kümesi: hub her zaman, diğerleri ALIM_MIN_ILAN ve üstü."""
    return {s for s, l in gruplar.items() if s == '' or len(l) >= ALIM_MIN_ILAN}


def kpssiz_ilanlar(hepsi):
    return [k for k in hepsi if k.get('kpss') == 'kpsssiz']


def taban_ozeti(veriler, duzey):
    """(dönem, ortalama taban puan, en düşük puan) — düzeyin en son puanlı dönemi; veri yoksa None."""
    if duzey not in veriler:
        return None
    donemler = veriler[duzey][1].get('donemler') or {}
    for d in sorted(donemler, key=ps._donem_anahtar, reverse=True):
        mins = ps._puanlar(donemler[d], 'min')
        if mins:
            return d, an.medyan(donemler[d]), min(mins)
    return None


def _duzey_sayilari(liste):
    return [(ad, sum(1 for k in liste if d in (k.get('ogrenim') or []))) for d, ad in DUZEYLER]


def tur_sayilari(liste):
    """[(ilan türü, sayı)] — tümü, çoktan aza. 'Sözleşmeli Personel İlanları', 'SÖZLEŞMELİ PERSONEL' ve 'Sözleşmeli Personel' tek tür sayılır
    (sondaki ' İlanları' atılır, büyük/küçük harf yok sayılır); görünen ad büyük harfle yazılmamış biçim (varsa) olur."""
    sayi, bicimler = Counter(), {}
    for k in liste:
        t = ' '.join(str(k.get('ilan_turu') or '').split())
        if ps._kucuk(t).endswith(' ilanları'):
            t = t[:-len(' ilanları')].rstrip()
        if not t:
            continue
        anahtar = ps._kucuk(t)
        sayi[anahtar] += 1
        bicimler.setdefault(anahtar, Counter())[t] += 1

    def ad(a):
        return sorted(bicimler[a].items(), key=lambda x: (x[0].isupper(), -x[1], x[0]))[0][0]
    return sorted(((ad(a), c) for a, c in sayi.items()), key=lambda x: (-x[1], ps._kucuk(x[0])))


def sorular(slug, liste, veriler, duzey):
    """Kısa cevaplar (en çok 3). Girişte ve tabloda zaten görünen sayılar tekrarlanmaz: yalnız taban puan, düzey ya da ilan türü dağılımı, en çok ilan veren kurum."""
    if not liste:
        return []
    sc = []
    kod = PUAN_GRUPLARI.get(slug)
    if kod:
        dagilim = Counter(puan_sarti.sartlar(k).get(kod) for k in liste)
        yok = dagilim.pop(None, 0)
        if dagilim:
            cevap = ', '.join(f'{puan_yaz(v)} puan: {tam(c)} ilan' for v, c in sorted(dagilim.items())) + '.'
            if yok:
                cevap += f' {tam(yok)} ilan için en az puanı ilan metninde kontrol edin.'
            sc.append((f'KPSS {kod} ile başvuruda en az kaç puan isteniyor?', cevap))
    if slug == 'kpss-sartsiz':
        turler = tur_sayilari(liste)
        if turler:
            sc.append(('KPSS şartsız ilanlar hangi ilan türlerinde?', ', '.join(f'{t} {tam(c)}' for t, c in turler) + '.'))
    if duzey:
        ozet = taban_ozeti(veriler, duzey)
        if ozet:
            d, ort, en = ozet
            ad = 'lise (ortaöğretim)' if duzey == 'ortaogretim' else dict(DUZEYLER)[duzey].lower()
            sc.append((f'KPSS ile atamada {ad} taban puanı kaç?',
                       f'{donem_yaz(d)} yerleştirmesinde ortalama taban puan {ps.sayi(ort)}, en düşük {ps.sayi(en)}.'))
    else:
        parcalar = [f'{ad.lower()} {tam(c)}' for ad, c in _duzey_sayilari(liste) if c]
        if parcalar:
            sc.append(('Hangi öğrenim düzeylerine ilan var?', ', '.join(parcalar) + ' ilan; bir ilan birden çok düzeye açık olabilir.'))
    kurumlar, adlar = Counter(), {}
    for k in liste:
        anahtar = k.get('kurum_slug') or k.get('kurum')
        if anahtar and k.get('kurum'):
            kurumlar[anahtar] += 1
            adlar.setdefault(anahtar, ps._kurum(k['kurum']))
    if kurumlar:
        en_cok = sorted(kurumlar.items(), key=lambda x: (-x[1], adlar[x[0]]))[0]
        if en_cok[1] >= 2:
            sc.append(('En çok açık ilanı olan kurum hangisi?', f'{adlar[en_cok[0]]} ({tam(en_cok[1])} ilan).'))
    return sc[:3]


def alim_sayfasi(base, grup, liste, veriler, dizinli, guncelleme, yil):
    """grup: GRUPLAR satırı; liste: o grubun açık ilanları; dizinli: dizine giren grup slugları. (canonical, html)"""
    import statik_icerik as si
    slug, etiket, sablon, _, duzey = grup
    hub = slug == ''
    kok = '../' if hub else '../../'
    on = '' if hub else '../'
    h1 = sablon.format(yil=yil)
    if liste:
        sartsiz = sum(1 for k in liste if k.get('kpss') == 'kpsssiz')
        kpss = f', {tam(sartsiz)} tanesi KPSS şartsız' if sartsiz and slug != 'kpss-sartsiz' else ''
        giris = f'Şu an başvurusu açık {tam(len(liste))} ilan var{kpss}; en yakın son başvuru {si._tarih_yazi(liste[0]["son_tarih"])}.'
        kod = PUAN_GRUPLARI.get(slug)
        govde = sartli_satirlari(liste[:ACIK_N], kok, (kod,)) if kod else il_sayfalari.acik_satirlari(liste[:ACIK_N], kok)
        if len(liste) > ACIK_N:
            govde += f'<p class="kp-note">En yakın son başvurulu ilk {ACIK_N} ilan gösteriliyor.</p>'
    else:
        giris = 'Şu an bu gruba uygun açık ilan yok.'
        govde = ''
    bolumler = bolum('Başvurusu açık ilanlar', govde) if liste else ''
    bolumler += ps._soru_bolumu(sorular(slug, liste, veriler, duzey))
    kardesler = [g for g in GRUPLAR if g[0] != slug and g[0] in dizinli]
    link_satiri = ' · '.join(f'<a href="{on}{g[0] + "/" if g[0] else ""}">{esc(g[1])}</a>' for g in kardesler)
    ekler = f'<p><a href="{kok}#ilanlar">Ana sayfadaki tüm açık ilanlar →</a></p>' if hub and not liste else ''
    if duzey and duzey in veriler:
        ekler += f'<p><a href="{kok}{ps.KLASOR}/{duzey}/">KPSS {esc(veriler[duzey][0].lower())} taban puanları →</a></p>'
    ekler += f'<p><a href="{kok}nereye/">Puanına ve bölümüne uygun ilanları gör →</a></p>'
    bolumler += bolum('Diğer ilan grupları', (f'<p>{link_satiri}</p>' if link_satiri else '') + ekler)
    kaynak = KAYNAK + (' ' + KAYNAK_PUAN if duzey and duzey in veriler else '')
    alt = f'<p class="kp-note">{esc(kaynak)} Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: {esc(guncelleme)}</p>'
    konu = h1.split(':')[0]
    aciklama = (f'{konu}: şu an {tam(len(liste))} açık ilan var, en yakın son başvuru {si._tarih_yazi(liste[0]["son_tarih"])}. Kadrolar, şartlar ve başvuru bağlantıları.'
                if liste else f'{konu}: şu an bu gruba uygun açık ilan yok.')
    kirinti = [('Ana sayfa', base), ('Kamu personel alımı', base + KLASOR + '/')] + ([] if hub else [(etiket, f'{base}{KLASOR}/{slug}/')])
    kir_html = _crumbs(kok, [('Kamu personel alımı', None)] if hub else [('Kamu personel alımı', '../'), (etiket, None)])
    icerik = hero(kir_html, 'Kamu personel alımı', h1, giris) + f'<main id="icerik" class="wrap kp-main">{bolumler}{alt}</main>'
    return sayfa(base, KLASOR, f'{slug}/' if slug else '', h1, aciklama, kirinti, icerik, dizin=slug in dizinli)


def yaz(docs, base, ilanlar=None, sayfali=None, noindex=None, simdi=None):
    """docs/kamu-personel-alimi/ altını baştan yazar; site haritasına girecek adresleri döndürür (hub önce)."""
    docs = Path(docs)
    simdi = (simdi or datetime.now(an.TR)).astimezone(an.TR)
    if not base.endswith('/'):
        base += '/'
    shutil.rmtree(docs / KLASOR, ignore_errors=True)
    gruplar = gruplara_ayir(acik_hepsi(ilanlar, sayfali, noindex, simdi))
    dizinli = dizinli_gruplar(gruplar)
    veriler = an._veriler(docs)
    guncelleme = an._tarih_yazi(simdi.date())
    import kurum_sayfasi as ks
    adresler = []
    for grup in GRUPLAR:
        slug = grup[0]
        url, html = alim_sayfasi(base, grup, gruplar[slug], veriler, dizinli, guncelleme, simdi.year)
        hedef = docs / KLASOR / slug / 'index.html'
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(html, encoding='utf-8')
        if slug in dizinli:
            adresler.append(url)
            gun = ks.son_ilan_gunu(gruplar[slug])
            if gun:
                ks.SON_DEGISIM[url] = gun   # sayfadaki açık ilan listesinin son değiştiği gün
    return adresler
