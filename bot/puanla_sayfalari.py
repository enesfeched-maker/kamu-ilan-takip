"""'KPSS 60 puanla nereye girilir' sayfaları (docs/kpss-puanla/): her puan için merkezi yerleştirmede o puana ya da altına yerleşilen kadrolar.

Açık ilanlarda asgari puan çoğu zaman yazmadığı için bu sayfalar ÖSYM merkezi yerleştirme geçmişine dayanır: her düzeyin son SON_DONEM_SAYISI
dönemindeki kadro satırlarından taban puanı (min) verilen puana eşit ya da düşük olanlar sayılır ve listelenir. Tahmin ya da şablon cümle yok.
Asgari puanı ilan metninde yazan açık ilanlar (puan_sarti) ayrıca 'bu puanla başvurulabilecek açık ilanlar' bölümünde listelenir.
Kadro satırı olan ya da en az ALIM_MIN_ILAN açık ilanı olan puan sayfası dizine girer; ikisi de yoksa açık kalır ama noindex olur. Hub her zaman dizindedir."""
import shutil
from datetime import datetime
from pathlib import Path

import analiz_sayfalari as an
import il_sayfalari
import puan_sarti
import puan_sayfalari as ps
import alim_sayfalari as al
from puan_sayfalari import esc, tam, donem_yaz, _crumbs, _tablo, _donem_anahtar

KLASOR = 'kpss-puanla'
PUANLAR = (50, 55, 60, 65, 70, 75, 80)
SON_DONEM_SAYISI = 4      # her düzeyde bakılan son dönem sayısı
KADRO_N = 30              # düzey başına tabloda en çok satır
KAYNAK = 'Kaynak: ÖSYM KPSS merkezi yerleştirme sayısal bilgileri.'
ACIK_N = 50               # puana göre açık ilan bölümünde en çok satır
SARTSIZ_N = 5             # puan şartı olmayan açık ilanlardan sayfada gösterilen
DUZEYLER = (('lisans', 'Lisans'), ('onlisans', 'Önlisans'), ('ortaogretim', 'Ortaöğretim'))


def puan_slug(p):
    return f'{p}-puan'


def son_donem_satirlari(veriler, n=SON_DONEM_SAYISI):
    """{düzey: ([dönemler eski->yeni], [(dönem, satır)])} — düzeyin satırı olan son n dönemi; yalnız sayısal en küçük puanı olan satırlar."""
    sonuc = {}
    for duzey, (_, veri) in veriler.items():
        donemler = sorted((d for d, rows in (veri.get('donemler') or {}).items() if rows), key=_donem_anahtar)[-n:]
        rows = [(d, r) for d in donemler for r in veri['donemler'][d] if isinstance(r.get('min'), (int, float))]
        if rows:
            sonuc[duzey] = (donemler, rows)
    return sonuc


def _aralik(donemler):
    return donem_yaz(donemler[0]) if len(donemler) == 1 else f'{donem_yaz(donemler[0])}–{donem_yaz(donemler[-1])}'


def altindakiler(rows, p):
    """[(dönem, satır)] içinden en küçük puanı p ya da altında olanlar: puan azalan (p'ye en yakın önce), dönem yeni önce, kurum."""
    sec = [(d, r) for d, r in rows if r['min'] <= p]
    return sorted(sec, key=lambda x: (-x[1]['min'], tuple(-v for v in _donem_anahtar(x[0])), str(x[1].get('kurum')), str(x[1].get('unvan'))))


def sayim(son, p):
    """{düzey: (satır sayısı, kontenjan toplamı)}."""
    return {d: (len(a), sum(r.get('kontenjan') or 0 for _, r in a)) for d, (_, rows) in son.items() for a in [altindakiler(rows, p)]}


def toplam_kadro(son, p):
    return sum(n for n, _ in sayim(son, p).values())


def _donem_metni(son):
    """Düzeylerin dönem aralığı aynıysa tek aralık, değilse 'lisans 2025/1–2026/1, önlisans …' biçiminde."""
    araliklar = {_aralik(dn) for dn, _ in son.values()}
    if len(araliklar) == 1:
        return next(iter(araliklar))
    return ', '.join(f'{ad.lower()} {_aralik(son[d][0])}' for d, ad in DUZEYLER if d in son)


def sorular(son, p):
    n = toplam_kadro(son, p)
    donem = _donem_metni(son)
    if not n:
        # 'Hayır' yazılmaz: aynı sayfadaki puan şartı olmayan ilanlara puansız da başvurulur; yalnız merkezi yerleştirme sonucu söylenir
        return [(f'KPSS {p} puanla atama olur mu?', f'Merkezi yerleştirmede olmadı: {donem} yerleştirmelerinde {p} ve altı puanla yerleşen yok.')]
    if n == 1:   # tek satır: temkinli cevap; sayı yalnız burada yazar, düzey bölümü özet cümlesi vermez
        return [(f'KPSS {p} puanla atama olur mu?',
                 f'Merkezi yerleştirmede çok nadir: {donem} yerleştirmelerinde {p} ve altı puanla yalnız 1 kadroya yerleşen oldu.')]
    # tek düzeyde satır varsa toplam, o düzeyin bölümündeki sayıyla aynıdır: sayı tekrarlanmaz
    tek = sum(1 for a, _ in sayim(son, p).values() if a) == 1
    sc = [(f'KPSS {p} puanla atama olur mu?', f'Evet. {donem} yerleştirmelerinde {p} ve altı puanla '
           + ('yerleşen oldu.' if tek else f'toplam {tam(n)} kadroya yerleşen oldu.'))]
    unvanlar = {}
    for d, (_, rows) in son.items():
        for _, r in altindakiler(rows, p):
            u = ' '.join(str(r.get('unvan') or '').split())
            if u:
                o = unvanlar.setdefault((d, u), [0, 0])
                o[0] += 1
                o[1] += r.get('kontenjan') or 0
    if len(unvanlar) > 1:   # tek unvan varsa cevabı düzey bölümündeki kadro/kontenjan cümlesiyle aynı olur
        (d, u), (k, kont) = sorted(unvanlar.items(), key=lambda x: (-x[1][1], -x[1][0], ps._kucuk(x[0][1])))[0]
        sc.append((f'KPSS {p} puanla en çok hangi kadro alımı yapıldı?',
                   f'{ps.baslik_hali(u)} ({dict(DUZEYLER)[d].lower()}): {tam(k)} kadro, {tam(kont)} kontenjan.'))
    return sc


def _aralik_baglantilari(docs, duzey, p, kok):
    """p'nin altındaki, sayfası olan puan aralıkları (kpss-taban-puanlari/<düzey>/<a>-<a+5>-puan/)."""
    return [f'<a href="{kok}{ps.KLASOR}/{duzey}/{ps.aralik_slug(alt)}/">{alt}–{alt + ps.ARALIK} puan</a>'
            for alt in range(0, p, ps.ARALIK) if al.dosya_var(docs, ps.KLASOR, duzey, ps.aralik_slug(alt))]


def puana_uygun(puanli, p):
    """puanli: [(ilan, asgari puan)] (en yakın son tarih önce) -> asgari puanı p'ye eşit ya da düşük ilanlar."""
    return [k for k, m in puanli if m <= p]


def puan_sayfasi(base, p, son, sluglar, docs, sartsiz, guncelleme, yil, dizinli, puanli=(), alim_dizinli=()):
    """(canonical, html). son: son_donem_satirlari; sluglar: an._slug_haritasi; sartsiz: puan şartı olmayan açık ilanlar;
    puanli: [(açık ilan, okunan asgari puan)]; alim_dizinli: dizine giren /kamu-personel-alimi/ grup slugları."""
    kok = '../../'
    h1 = f'KPSS {p} Puanla Nereye Girilir? ({yil})'
    n = toplam_kadro(son, p)
    ortak = len({_aralik(dn) for dn, _ in son.values()}) == 1   # dönem aralığı kısa cevapta yazar; düzeylerde farklıysa girişte
    uygun = puana_uygun(puanli, p)
    yerlesme = 'ÖSYM merkezi yerleştirme' + ('' if ortak else f', {_donem_metni(son)}')
    giris = (f'Şu an {tam(len(uygun))} açık ilana {p} puanla başvurulabiliyor; aşağıda ayrıca {p} ve altı taban puanla yerleşilen kadrolar ({yerlesme}).'
             if uygun else f'{p} ve altı taban puanla yerleşilen kadrolar: {yerlesme}.')
    bolumler = ''
    if uygun:
        govde = al.sartli_satirlari(uygun[:ACIK_N], kok)
        if len(uygun) > ACIK_N:
            govde += f'<p class="kp-note">En yakın son başvurulu ilk {ACIK_N} ilan gösteriliyor.</p>'
        bolumler += al.bolum(f'KPSS {p} puanla başvurulabilecek açık ilanlar', govde)
    sy = sayim(son, p)
    for duzey, ad in DUZEYLER if n else ():
        if duzey not in son:
            continue
        donemler, rows = son[duzey]
        baslik = f'{ad} ({al.PUAN_TURU[duzey]})'
        a = altindakiler(rows, p)
        if not a:
            bolumler += al.bolum(baslik, f'<p>{esc(ad)} kadrolarında {p} ve altı puanla yerleşen olmadı.</p>')
            continue

        def kadro_html(r, duzey=duzey):
            u = ' '.join(str(r.get('unvan') or '').split())
            gorunen = esc(ps.baslik_hali(u)) if u else '—'
            s = (sluglar.get(duzey) or {}).get(u) if u else None
            return f'<a href="{kok}{ps.KLASOR}/{duzey}/{esc(s)}/">{gorunen}</a>' if s and al.dosya_var(docs, ps.KLASOR, duzey, s) else gorunen
        tablo = _tablo(['Kadro (ünvan)', 'Kurum', 'İl', 'Dönem', 'Kontenjan', 'Taban puan'],
                       [[kadro_html(r), esc(ps._kurum(r.get('kurum'))), esc(ps._duzgun(r.get('il'))), esc(donem_yaz(d)),
                         tam(r.get('kontenjan') or 0), ps._p(r['min'])] for d, r in a[:KADRO_N]])
        ozet = '' if n == 1 else (f'<p>{p} ve altı puanla {tam(sy[duzey][0])} kadroya yerleşildi; '   # tek satırda sayı kısa cevapta
                                  f'toplam kontenjan {tam(sy[duzey][1])}.</p>')
        not_ = ''
        if len(a) > KADRO_N:
            bag = _aralik_baglantilari(docs, duzey, p, kok)
            not_ = (f'<p class="kp-note">{p} puana en yakın ilk {KADRO_N} kadro gösteriliyor.'
                    + (f' {donem_yaz(donemler[-1])} yerleştirmesinin puan aralıkları: ' + ' · '.join(bag) if bag else '') + '</p>')   # aralık sayfaları yalnız son dönemi gösterir
        bolumler += al.bolum(baslik, ozet + tablo + not_)
    if sartsiz:
        govde = il_sayfalari.acik_satirlari(sartsiz[:SARTSIZ_N], kok)
        if len(sartsiz) > SARTSIZ_N:
            govde += f'<p><a href="{kok}{al.KLASOR}/kpss-sartsiz/">{tam(len(sartsiz))} KPSS şartsız ilanın tamamı →</a></p>'
        bolumler += al.bolum('Puan şartı olmayan açık ilanlar', govde)
    bolumler += ps._soru_bolumu(sorular(son, p))
    diger = ' · '.join(f'<a href="../{puan_slug(q)}/">{q} puan</a>' for q in PUANLAR if q != p and q in dizinli)
    grup = ' · '.join(f'<a href="{kok}{al.KLASOR}/{slug}/">KPSS {kod} ile alım yapan kurumlar</a>'
                      for slug, kod in al.PUAN_GRUPLARI.items() if slug in alim_dizinli and al.dosya_var(docs, al.KLASOR, slug))
    bolumler += al.bolum('Başka puanlar', (f'<p>{diger}</p>' if diger else '') + (f'<p>{grup}</p>' if grup else '')
                         + f'<p><a href="../">KPSS puanla nereye girilir: tüm puanlar</a> · <a href="{kok}nereye/">Puanına ve bölümüne uygun ilanları gör →</a></p>')
    alt = f'<p class="kp-note">{esc(KAYNAK)} Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: {esc(guncelleme)}</p>'
    acik_on = f'KPSS {p} puanla {tam(len(uygun))} açık ilana başvurulabiliyor. ' if uygun else ''
    aciklama = (acik_on + (f'KPSS {p} puanla nereye girilir? {_donem_metni(son)} yerleştirmelerinde {p} ve altı puanla {tam(n)} kadroya yerleşildi: kadro, kurum, il ve taban puanlar.'
                           if n else f'KPSS {p} puanla nereye girilir? {_donem_metni(son)} yerleştirmelerinde {p} ve altı puanla yerleşen olmadı.'))
    kirinti = [('Ana sayfa', base), ('KPSS puanla nereye girilir', base + KLASOR + '/'), (f'{p} puan', f'{base}{KLASOR}/{puan_slug(p)}/')]
    icerik = (al.hero(_crumbs(kok, [('KPSS puanla nereye girilir', '../'), (f'{p} puan', None)]), 'KPSS puanla nereye girilir', h1, giris)
              + f'<main id="icerik" class="wrap kp-main">{bolumler}{alt}</main>')
    return al.sayfa(base, KLASOR, puan_slug(p) + '/', h1, aciklama, kirinti, icerik, dizin=p in dizinli)


def hub_sayfasi(base, son, dizinli, guncelleme, puanli=()):
    kok = '../'
    baslik = 'KPSS Puanla Nereye Girilir? 50–80 Puan Tablosu'
    giris = f'Puanına göre ÖSYM merkezi yerleştirmede girilebilen kadro sayısı ({_donem_metni(son)}) ve şu an başvurulabilen açık ilan sayısı.'
    basliklar = ['Puan'] + [f'{ad} ({al.PUAN_TURU[d]})' for d, ad in DUZEYLER if d in son] + ['Açık ilan']
    satirlar = []
    for p in PUANLAR:
        sy = sayim(son, p)
        ad = f'<a href="{puan_slug(p)}/">{p} puan</a>' if p in dizinli else f'{p} puan'
        satirlar.append([ad] + [tam(sy[d][0]) for d, _ in DUZEYLER if d in son] + [tam(len(puana_uygun(puanli, p)))])
    icerik = (al.hero(_crumbs(kok, [('KPSS puanla nereye girilir', None)]), 'KPSS puanla nereye girilir', baslik, giris)
              + f'<main id="icerik" class="wrap kp-main">{al.bolum("Puana göre kadro sayısı", _tablo(basliklar, satirlar))}'
              f'<section class="bolum"><p>Kadro sayıları, taban puanı o puana ya da altına eşit kadro satırlarıdır; açık ilan sayısı, en az puan şartı o puana eşit ya da düşük olan ilanlardır. '
              f'<a href="{kok}nereye/">Puanına ve bölümüne uygun ilanları gör →</a></p></section>'
              f'<p class="kp-note">{esc(KAYNAK)} Hazırlayan: KPSS Tercihi Editörlüğü. Güncelleme: {esc(guncelleme)}</p></main>')
    aciklama = f'KPSS 50, 55, 60, 65, 70, 75 ve 80 puanla hangi kadrolara girildi? {_donem_metni(son)} merkezi yerleştirmelerine göre kadro sayıları.'
    return al.sayfa(base, KLASOR, '', baslik, aciklama, [('Ana sayfa', base), ('KPSS puanla nereye girilir', base + KLASOR + '/')], icerik)


def yaz(docs, base, ilanlar=None, sayfali=None, noindex=None, simdi=None):
    """docs/kpss-puanla/ altını baştan yazar; site haritasına girecek adresleri döndürür (hub önce)."""
    docs = Path(docs)
    simdi = (simdi or datetime.now(an.TR)).astimezone(an.TR)
    if not base.endswith('/'):
        base += '/'
    shutil.rmtree(docs / KLASOR, ignore_errors=True)
    veriler = an._veriler(docs)
    son = son_donem_satirlari(veriler)
    if not son:
        return []
    sluglar = an._slug_haritasi(veriler)
    acik = al.acik_hepsi(ilanlar, sayfali, noindex, simdi)
    sartsiz = al.kpssiz_ilanlar(acik)
    puanli = [(k, m) for k in acik for m in [puan_sarti.en_az(k)] if m is not None]
    alim_dizinli = al.dizinli_gruplar(al.gruplara_ayir(acik))   # alim_sayfalari bu sayfalardan önce yazılır: aynı girdiyle aynı dizin kararı
    guncelleme = an._tarih_yazi(simdi.date())
    dizinli = {p for p in PUANLAR if toplam_kadro(son, p) >= 1 or len(puana_uygun(puanli, p)) >= al.ALIM_MIN_ILAN}
    adresler = []
    for p in PUANLAR:
        url, html = puan_sayfasi(base, p, son, sluglar, docs, sartsiz, guncelleme, simdi.year, dizinli, puanli, alim_dizinli)
        hedef = docs / KLASOR / puan_slug(p) / 'index.html'
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(html, encoding='utf-8')
        if p in dizinli:
            adresler.append(url)
    url, html = hub_sayfasi(base, son, dizinli, guncelleme, puanli)
    (docs / KLASOR / 'index.html').write_text(html, encoding='utf-8')
    return [url] + adresler
