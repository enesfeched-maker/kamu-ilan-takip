"""KPSS merkezi atama kadroları (docs/kpss-<dönem>-merkezi-atama/): yeni çıkan ÖSYM tercih kılavuzundaki kadroların tamamı.

Veri: docs/puanlar/acilan-<dönem>.json (bot/kadro_ayikla.py kılavuz PDF'lerinden üretir). Sayfadaki her sayı bu dosyadan ve
taban puanı dosyalarından hesaplanır. Arama aracı docs/puanlar/acilan.js; görünüm docs/puanlar/puanlar.css.
Yeni dönemde: kadro_ayikla.py çalıştırılır, yeni acilan-*.json depoya girer; sayfa kendiliğinden üretilir."""
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import alim_sayfalari as al
import analiz_sayfalari as an
import puan_sayfalari as ps
from puan_sayfalari import esc, tam, donem_yaz, _crumbs, _tablo

DUZEYLER = (('lisans', 'Lisans', 'P3'), ('onlisans', 'Önlisans', 'P93'), ('ortaogretim', 'Ortaöğretim', 'P94'))
HERKES = {'lisans': ('4001', 'lisans bölümünden mezun olan'), 'onlisans': ('3001', 'önlisans bölümünden mezun olan'),
          'ortaogretim': ('2001', 'lise alanından mezun olan')}
ALAN_N, KURUM_N, IL_N, UNVAN_N = 12, 15, 15, 15
# Tabloda gösterilen, çok aranan bölümler: kılavuzdaki adın " / " öncesi. Kılavuz aynı kadroya onlarca eş anlamlı program adı yazar;
# hepsi listelenirse tablo okunmaz (arama aracı hepsini tanır). Kadrosu olmayan bölüm yazılmaz.
BOLUMLER = {
    'lisans': ('HEMŞİRELİK', 'İŞLETME', 'MALİYE', 'ELEKTRİK VE ELEKTRONİK MÜHENDİSLİĞİ', 'ÇALIŞMA EKONOMİSİ VE ENDÜSTRİ İLİŞKİLERİ', 'ELEKTRİK MÜHENDİSLİĞİ',
               'KAMU YÖNETİMİ', 'İKTİSAT', 'MUHASEBE', 'ULUSLARARASI İLİŞKİLER', 'EKONOMETRİ', 'ULUSLARARASI TİCARET VE LOJİSTİK', 'İNŞAAT MÜHENDİSLİĞİ',
               'HUKUK', 'MAKİNE MÜHENDİSLİĞİ', 'HARİTA MÜHENDİSLİĞİ', 'BANKACILIK VE FİNANS', 'İSTATİSTİK', 'ÇEVRE MÜHENDİSLİĞİ', 'MATEMATİK', 'MİMARLIK',
               'BİLGİSAYAR MÜHENDİSLİĞİ', 'JEOLOJİ MÜHENDİSLİĞİ', 'ŞEHİR VE BÖLGE PLANLAMA', 'MADEN MÜHENDİSLİĞİ', 'ZİRAAT MÜHENDİSLİĞİ', 'EBELİK',
               'ENDÜSTRİ MÜHENDİSLİĞİ', 'KİMYA MÜHENDİSLİĞİ', 'VETERİNER', 'GIDA MÜHENDİSLİĞİ', 'YAZILIM MÜHENDİSLİĞİ', 'FİZYOTERAPİ VE REHABİLİTASYON'),
    'onlisans': ('TAPU VE KADASTRO', 'HARİTA KADASTRO', 'MALİYE', 'İŞLETME YÖNETİMİ', 'EMLAK YÖNETİMİ', 'RAYLI SİSTEMLER İŞLETMECİLİĞİ',
                 'MUHASEBE VE VERGİ UYGULAMALARI', 'ÖZEL GÜVENLİK VE KORUMA', 'MAKİNE', 'TIBBİ GÖRÜNTÜLEME TEKNİKLERİ', 'BÜRO YÖNETİMİ VE YÖNETİCİ ASİSTANLIĞI',
                 'ANESTEZİ', 'AĞIZ VE DİŞ SAĞLIĞI', 'BİLGİSAYAR PROGRAMCILIĞI', 'DİYALİZ', 'ELEKTRİK', 'BANKACILIK VE SİGORTACILIK', 'DIŞ TİCARET', 'LOJİSTİK',
                 'İLK VE ACİL YARDIM', 'İNŞAAT TEKNOLOJİSİ', 'ELEKTRONİK TEKNOLOJİSİ', 'ADALET', 'AŞÇILIK', 'TIBBİ LABORATUVAR', 'İNSAN KAYNAKLARI YÖNETİMİ'),
}
JS_SURUM = 4
KUTU_SURUM = 1
CSS_SURUM = 10
KAYNAK = 'Kaynak: ÖSYM KPSS-{d} tercih kılavuzu kadro tabloları. Geçmiş taban puanları: ÖSYM yerleştirme sayısal bilgileri.'


def klasor(donem):
    return f'kpss-{donem}-merkezi-atama'


def dosyalar(docs):
    return sorted((Path(docs) / 'puanlar').glob('acilan-*.json'))


def son_donem(docs):
    """Verisi olan en yeni dönem ('2026-2') ya da None."""
    l = [m.group(1) for f in dosyalar(docs) for m in [re.match(r'acilan-(\d{4}-\d)\.json$', f.name)] if m]
    return max(l) if l else None


def kisi(satirlar):
    return sum(k['n'] for k in satirlar)


def topla(satirlar, alan):
    """[(ad, kişi)] çoktan aza."""
    g = defaultdict(int)
    for k in satirlar:
        g[k[alan]] += k['n']
    return sorted(g.items(), key=lambda x: (-x[1], ps._kucuk(x[0])))


def bolumlere_gore(veri, duzey):
    """[(bölüm adı, kişi, kadro satırı)] çoktan aza; 'herhangi bir mezun' kadroları bölüme yazılmaz. Aynı adlı program kodları birleşir."""
    adlar, nit = veri['bolum'][duzey], veri['nit'][duzey]
    g = defaultdict(lambda: [0, 0])
    for k in veri['kadrolar'][duzey]:
        kabul = {b for o in k['o'] for b in (nit.get(o) or {}).get('b') or []}
        if '*' in kabul:
            continue
        bolumler = set()
        for b in kabul:
            if b.endswith('-*'):   # lise alanının bütün dalları: alan adı yazılır
                bolumler |= {ad.split(' — ')[0] for kod, ad in adlar.items() if kod.startswith(b[:-1])}
            elif b in adlar:
                bolumler.add(adlar[b].split(' — ')[0])
        for ad in bolumler:
            g[ad][0] += k['n']
            g[ad][1] += 1
    return sorted(((ad, n, s) for ad, (n, s) in g.items()), key=lambda x: (-x[1], ps._kucuk(x[0])))


def bolum_tablosu(veri, duzey):
    """Sayfadaki tablo satırları: lisans ve önlisansta çok aranan bölümler, ortaöğretimde en çok kadro açılan alanlar."""
    l = bolumlere_gore(veri, duzey)
    if duzey not in BOLUMLER:
        return l[:ALAN_N]
    g = {}
    for ad, n, s in l:   # aynı kısa ada düşen iki tam ad varsa kişi sayısı çok olan kalır
        g.setdefault(' '.join(ad.split(' / ')[0].split()).replace('i', 'İ').upper(), (ad, n, s))
    return sorted((g[b] for b in BOLUMLER[duzey] if b in g), key=lambda x: (-x[1], ps._kucuk(x[0])))


def unvan_tablosu(veri):
    """[(ünvan, toplam, {düzey: kişi})] en çok kişi alınan ünvanlar."""
    ayri = {x: dict(topla(veri['kadrolar'][x], 'u')) for x, _, _ in DUZEYLER}
    hepsi = topla([k for x, _, _ in DUZEYLER for k in veri['kadrolar'][x]], 'u')[:UNVAN_N]
    return [(u, n, {x: ayri[x].get(u, 0) for x in ayri}) for u, n in hepsi]


def herkese_acik(veri, duzey):
    """O düzeyin her mezununa açık kadrolar (4001 / 3001 / 2001), kişi sayısı çoktan aza."""
    kod = HERKES[duzey][0]
    return sorted((k for k in veri['kadrolar'][duzey] if kod in k['o']), key=lambda k: (-k['n'], ps._kucuk(k['u']), ps._kucuk(k['ku']), ps._kucuk(k['il'])))


def onceki_donemler(docs, donem, n=2):
    """{dönem: {düzey: kontenjan}}: bu dönemden önceki n merkezi yerleştirmenin kontenjanı (taban puanı dosyalarından)."""
    g = defaultdict(dict)
    for duzey, _, _ in DUZEYLER:
        try:
            v = json.loads((Path(docs) / 'puanlar' / f'{duzey}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for d, satirlar in (v.get('donemler') or {}).items():
            if d < donem and satirlar:
                g[d][duzey] = sum(k.get('kontenjan') or 0 for k in satirlar)
    tamam = [d for d in sorted(g, reverse=True) if len(g[d]) == len(DUZEYLER)]
    return {d: g[d] for d in tamam[:n]}


def donem_bilgisi(donem, simdi):
    """(durum, dönem kaydı): 'yaklasan' | 'suruyor' | 'bitti' | None."""
    from rehberler import TERCIH_DONEMLERI
    d = next((d for d in TERCIH_DONEMLERI if d[0] == 'KPSS-' + donem_yaz(donem)), None)
    if not d:
        return None, None
    bugun = simdi.date().isoformat()
    return ('yaklasan' if bugun < d[2] else 'suruyor' if bugun <= d[3] else 'bitti'), d


def sorular(veri, simdi, docs=None):
    from rehberler import ucret_cevabi, _tarih
    ad, (durum, d) = donem_yaz(veri['donem']), donem_bilgisi(veri['donem'], simdi)
    say = {x: kisi(veri['kadrolar'][x]) for x, _, _ in DUZEYLER}
    sc = []
    if d:
        sc.append((f'KPSS {ad} tercihleri ne zaman bitiyor?',
                   f'Tercihler {_tarih(d[3])} günü ' + ('bitti.' if durum == 'bitti' else 'saat 23.59’da biter. ÖSYM kılavuzu sürenin uzatılmayacağını yazar.')))
        sc.append((f'KPSS {ad} tercih ücreti var mı?', ucret_cevabi(d)))
    yil = veri['donem'][:4]
    if veri['donem'].endswith('-2') and int(yil) % 2 == 0:   # çift yılların ikinci yerleştirmesi yalnız o yılın sınavıyla yapılır
        sc.append((f'KPSS {ad} için hangi yılın puanı geçerli?', f'Yalnız {yil} KPSS puanı. Daha eski sınav sonuçlarıyla bu dönemde tercih yapılamaz.'))
    sc.append((f'KPSS {ad} ile kaç kişi alınacak?',
               f'Toplam {tam(sum(say.values()))} kişi: lisans {tam(say["lisans"])}, önlisans {tam(say["onlisans"])}, ortaöğretim {tam(say["ortaogretim"])}.'))
    h = herkese_acik(veri, 'lisans')
    if h:
        sc.append((f'KPSS {ad}’de 4001 nitelik koduyla kaç kadro var?',
                   f'{tam(kisi(h))} kişilik kadro var. 4001, herhangi bir lisans bölümünden mezun olmanın yettiği kadroları gösterir; bir bölümü ek şart ister.'))
    return sc


def _sartlar(veri, k):
    metinler = [veri['sart'].get(s, s).rstrip('.') for s in k['s']]
    # Birden çok 'Bakınız …' kodu olan kadroda aynı söz bir kez yazılır.
    return '; '.join(dict.fromkeys('Kılavuzdaki özel şartlar' if m.startswith('Bakınız') else m for m in metinler)) or '—'


def _yer(k):
    ic = k.get('ic') or ''
    return ps._duzgun(k['il']) + (f' / {ps._duzgun(ic)}' if ic and ic not in ('TÜM İLÇELER', 'MERKEZ') else '')


def _taban(k):
    return f'{ps._p(k["tb"][1])} ({donem_yaz(k["tb"][0])})' if k.get('tb') else '—'


def arac(veri, kok, on='acilan', ornek='ör. memur', bolum='ör. işletme'):
    """Kadro arama kutusu; `on` veri dosyasının ön eki (saglik_alimi 'saglik' kullanır)."""
    d = veri['donem']
    sekme = ''.join(f'<button class="tab{" secili" if n == 0 else ""}" type="button" data-duzey="{x}" aria-pressed="{"true" if n == 0 else "false"}">{ad} ({p})</button>'
                    for n, (x, ad, p) in enumerate(DUZEYLER))
    return (f'<section class="kutu robot" id="kadrolar" data-veri="{kok}puanlar/{on}-{esc(d)}.json" aria-labelledby="kadro-baslik">'
            f'<h2 id="kadro-baslik">Puanına ve bölümüne göre kadro bul</h2>'
            f'<div class="segment" role="group" aria-label="Mezuniyet" id="ac-duzey">{sekme}</div>'
            '<form id="ac-form" class="robot-form"><label>KPSS puanın<input id="ac-puan" type="text" inputmode="decimal" placeholder="ör. 82,5" autocomplete="off"></label>'
            '<div class="alan"><label for="ac-bolum">Bölümün</label><div class="secim secim-yaz"><input id="ac-bolum" type="text" placeholder="' + esc(bolum) + '" autocomplete="off" '
            'role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="ac-bolumler"><span class="secim-ok" aria-hidden="true"></span>'
            '<ul class="secim-panel secim-liste" id="ac-bolumler" role="listbox" aria-label="Bölümler" hidden></ul></div></div>'
            '<label>İl<select id="ac-il"><option value="">Tüm iller</option></select></label>'
            '<label>Kadro / kurum<input id="ac-ara" type="search" placeholder="' + esc(ornek) + '" autocomplete="off"></label>'
            '<button class="btn btn-ana" type="submit">Kadroları bul</button></form>'
            '<div id="ac-liste" hidden></div><div id="ac-sonuc" aria-live="polite"></div>'
            '<noscript><p>Kadro arama için JavaScript gerekir. Kadroların özeti aşağıda.</p></noscript></section>')


def _bolum_bagi(ad, duzey):
    """Bölüm adı; tıklanınca arama aracında o bölümün kadroları açılır (acilan.js)."""
    gorunen = esc(ps.baslik_hali(ad.split(' / ')[0]))
    return gorunen if duzey == 'ortaogretim' else f'<a href="#kadrolar" data-duzey="{duzey}" data-bolum="{esc(ad)}">{gorunen}</a>'


def _herkes_bolumu(veri):
    b = ''
    for duzey, ad, _ in DUZEYLER:
        l, (kod, kim) = herkese_acik(veri, duzey), HERKES[duzey]
        if not l:
            continue
        baslik = f'{kod} nitelik kodlu kadrolar: {tam(kisi(l))} kişi'
        giris = f'<p>{kod} kodlu kadrolara herhangi bir {kim} başvurabilir; yanında yazan ek şartı da taşıman gerekir.</p>'
        if len(l) > 40:   # uzun liste ünvana göre özetlenir; tek tek kadrolar arama aracında
            tablo = _tablo(['Kadro (ünvan)', 'Kişi'], [[esc(ps.baslik_hali(u)), tam(n)] for u, n in topla(l, 'u')])
        else:
            tablo = _tablo(['Kadro (ünvan)', 'Kurum', 'İl', 'Kişi', 'Ek şart', 'Geçmiş taban'],
                           [[esc(ps.baslik_hali(k['u'])), esc(ps._kurum(k['ku'])), esc(_yer(k)), tam(k['n']), esc(_sartlar(veri, k)), _taban(k)] for k in l])
        b += al.bolum(baslik, giris + tablo)
    return b


def sayfa(base, veri, docs, simdi):
    from rehberler import _tarih
    d, kok = veri['donem'], '../'
    ad, (durum, kayit) = donem_yaz(d), donem_bilgisi(d, simdi)
    toplam = sum(kisi(veri['kadrolar'][x]) for x, _, _ in DUZEYLER)
    baslik = f'KPSS {ad} Merkezi Atama: {tam(toplam)} Kişilik Kadro'
    giris = (f'Tercihler {_tarih(kayit[3])} günü bitti. Kılavuzdaki {tam(toplam)} kişilik kadronun tamamı aşağıda.' if durum == 'bitti' else
             (f'Tercihlerin son günü {_tarih(kayit[3])}, saat 23.59. ' if kayit else '') + 'Puanını ve bölümünü yaz, başvurabileceğin kadroları geçmiş taban puanıyla gör.')
    gecmis = onceki_donemler(docs, d)
    basliklar = ['Mezuniyet', 'Puan türü', f'{ad} kadro'] + [f'{donem_yaz(x)} kadro' for x in gecmis]
    satirlar = [[ad2, p, tam(kisi(veri['kadrolar'][x]))] + [tam(g[x]) for g in gecmis.values()] for x, ad2, p in DUZEYLER]
    satirlar.append(['Toplam', 'P3, P93, P94', tam(toplam)] + [tam(sum(g.values())) for g in gecmis.values()])
    b = arac(veri, kok)
    b += ps._soru_bolumu(sorular(veri, simdi, docs))
    b += al.bolum('Önceki dönemlerle karşılaştırma', _tablo(basliklar, satirlar))
    b += al.bolum('En çok alım yapılan kadrolar', _tablo(['Kadro (ünvan)', 'Mezuniyet', 'Kişi'],
                  [[esc(ps.baslik_hali(u)), ', '.join(ad2 for x, ad2, _ in DUZEYLER if g[x]), tam(n)] for u, n, g in unvan_tablosu(veri)]))
    for duzey, ad2, _ in DUZEYLER:
        l = bolum_tablosu(veri, duzey)
        alan = 'Alan' if duzey == 'ortaogretim' else 'Bölüm'
        b += al.bolum(f'{ad2}: {"alanlara" if duzey == "ortaogretim" else "bölümlere"} göre kadro sayısı',
                      f'<p>{"Bir kadro birden çok bölüme açık olabilir; sayılar toplanmaz. " if duzey == "lisans" else ""}{HERKES[duzey][0]} kodlu kadrolar bu sayılarda yok, aşağıda ayrıca yazıyor.</p>'
                      + _tablo([alan, 'Kişi'], [[_bolum_bagi(x, duzey), tam(n)] for x, n, _ in l]))
    b += _herkes_bolumu(veri)
    hepsi = [k for x, _, _ in DUZEYLER for k in veri['kadrolar'][x]]
    b += al.bolum('En çok kadro açan kurumlar', _tablo(['Kurum', 'Kişi'], [[esc(ps._kurum(x)), tam(n)] for x, n in topla(hepsi, 'ku')[:KURUM_N]]))
    b += al.bolum('En çok kadro açılan iller', _tablo(['İl', 'Kişi'], [[ps.il_baglantisi(x, kok), tam(n)] for x, n in topla(hepsi, 'il')[:IL_N]]))
    b += al.bolum('Tercih yapmadan önce', f'<p><a href="{kok}rehber/kpss-tercih/">KPSS tercihi nasıl yapılır?</a> · '
                  f'<a href="{kok}puanlar/">Önceki dönemlerin tercih robotu</a> · <a href="{kok}nitelik-kodu/">Nitelik kodları</a></p>')
    b += f'<p class="kp-note">{esc(KAYNAK.format(d=ad))} Tercihten önce kadronun şartlarını kılavuzdan kontrol et. Güncelleme: {esc(an._tarih_yazi(simdi.date()))}</p>'
    aciklama = (f'KPSS {ad} tercih robotu: puanını ve bölümünü yaz, {tam(toplam)} kişilik merkezi atama kadrosunu kurum, il, şart ve geçmiş taban puanıyla gör.')
    icerik = (f'<link rel="stylesheet" href="{kok}puanlar/puanlar.css?v={CSS_SURUM}">'
              + al.hero(_crumbs(kok, [(f'KPSS {ad} merkezi atama', None)]), f'KPSS {ad} tercih', baslik, giris)
              + f'<main id="icerik" class="wrap kp-main">{b}</main>'
              f'<script src="{kok}puanlar/bolum-kutusu.js?v={KUTU_SURUM}" defer></script><script src="{kok}puanlar/acilan.js?v={JS_SURUM}" defer></script>')
    return al.sayfa(base, klasor(d), '', baslik, aciklama, [('Ana sayfa', base), (f'KPSS {ad} merkezi atama', f'{base}{klasor(d)}/')], icerik)


def yaz(docs, base, simdi=None):
    """Verisi olan her dönemin sayfasını yazar; site haritasına girecek adresleri döndürür."""
    docs = Path(docs)
    simdi = (simdi or datetime.now(an.TR)).astimezone(an.TR)
    if not base.endswith('/'):
        base += '/'
    adresler = []
    for f in dosyalar(docs):
        veri = json.loads(f.read_text(encoding='utf-8'))
        url, html = sayfa(base, veri, docs, simdi)
        hedef = docs / klasor(veri['donem']) / 'index.html'
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(html, encoding='utf-8')
        adresler.append(url)
    return adresler