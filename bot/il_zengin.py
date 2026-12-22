"""İl sayfalarının o ile özgü bölümleri (15 Aralık 2026).

Search Console'da 81 il sayfasının 64'ü dizine girmemişti: sayfalar aynı iki tablodan oluşuyor, birbirine benziyordu. Buradaki
bölümlerin hepsi ÖSYM yerleştirme verisinden ve sitedeki ilanlardan o il için hesaplanır; verisi olmayan bölüm yazılmaz:
  konum (81 il içindeki sıra), puan basamakları, en çok açılan kadrolar, kadro açılan bölümler, biten ilanlar, bölgedeki iller."""
import json
from pathlib import Path

import analiz_sayfalari as an
import puan_sayfalari as ps
from puan_sayfalari import esc, sayi, tam, donem_yaz, _tablo

KADRO_N = 12
BOLUM_N = 12
GECMIS_N = 12
SIRA_ESIK = 5            # ortalaması bu kadar lisans kadrosundan azıyla hesaplanan il sıralamaya girmez
BASAMAKLAR = (60, 65, 70, 75, 80, 85, 90)
BOLGELER = {
    'Marmara': 'Balıkesir Bilecik Bursa Çanakkale Edirne İstanbul Kırklareli Kocaeli Sakarya Tekirdağ Yalova',
    'Ege': 'Afyonkarahisar Aydın Denizli İzmir Kütahya Manisa Muğla Uşak',
    'Akdeniz': 'Adana Antalya Burdur Hatay Isparta Kahramanmaraş Mersin Osmaniye',
    'İç Anadolu': 'Aksaray Ankara Çankırı Eskişehir Karaman Kayseri Kırıkkale Kırşehir Konya Nevşehir Niğde Sivas Yozgat',
    'Karadeniz': 'Amasya Artvin Bartın Bayburt Bolu Çorum Düzce Giresun Gümüşhane Karabük Kastamonu Ordu Rize Samsun Sinop Tokat Trabzon Zonguldak',
    'Doğu Anadolu': 'Ağrı Ardahan Bingöl Bitlis Elazığ Erzincan Erzurum Hakkari Iğdır Kars Malatya Muş Tunceli Van',
    'Güneydoğu Anadolu': 'Adıyaman Batman Diyarbakır Gaziantep Kilis Mardin Siirt Şanlıurfa Şırnak',
}


def bolge(il):
    return next((b for b, iller in BOLGELER.items() if il in iller.split()), None)


def _satir(il_duzeyleri, secili, duzey=None):
    return [r for dz, donemler in il_duzeyleri.items() if duzey in (None, dz) for d in secili for r in donemler.get(d, [])]


def hazirla(iller, veriler, secili, docs):
    """Bütün iller için bir kez hesaplanan ortak veri: sıralar, il özetleri ve bölüm eşleşmeleri."""
    oz = {}
    for il, dz in iller.items():
        hepsi, lisans = _satir(dz, secili), _satir(dz, secili, 'lisans')
        puanli = [r for r in lisans if isinstance(r.get('min'), (int, float))]
        oz[il] = {'kontenjan': sum(r.get('kontenjan') or 0 for r in hepsi), 'satir': len(hepsi),
                  'lisans': an.medyan(puanli) if len(puanli) >= SIRA_ESIK else None}
    kont = sorted(oz, key=lambda i: (-oz[i]['kontenjan'], i))
    puan = sorted((i for i in oz if oz[i]['lisans'] is not None), key=lambda i: (oz[i]['lisans'], i))
    bolumler = {}
    for duzey, (ad, veri) in veriler.items():
        try:
            bv = json.loads((Path(docs) / 'puanlar' / f'{duzey}-bolum.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        ozel, acik, donemler = ps.bolum_satirlari(veri, bv)
        gruplar = ps.bolum_gruplari(bv)
        secilen = ps.bolum_slug_adlari(ozel)
        sluglar = ps.benzersiz_sluglar([gruplar[b]['ad'] for b in secilen])
        bolumler[duzey] = {'ad': ad, 'donemler': donemler, 'acik': {id(r) for _, r in acik},
                           'ozel': {b: {id(r) for _, r in l} for b, l in ozel.items()},
                           'adlar': {b: gruplar[b]['ad'] for b in ozel}, 'slug': {b: sluglar[gruplar[b]['ad']] for b in secilen}}
    return {'oz': oz, 'kont_sira': {i: n for n, i in enumerate(kont, 1)}, 'puan_sira': {i: n for n, i in enumerate(puan, 1)},
            'bolum': bolumler, 'secili': secili}


def konum_cumleleri(il, ortak):
    oz, secili = ortak['oz'].get(il), ortak['secili']
    if not oz or not secili:
        return []
    aralik = an.donem_araligi(secili)
    c = [f'{aralik} dönemlerinde açılan {tam(oz["kontenjan"])} kontenjanla {il}, {len(ortak["oz"])} il arasında {ortak["kont_sira"][il]}. sırada.']
    if il in ortak['puan_sira']:
        n, toplam = ortak['puan_sira'][il], len(ortak['puan_sira'])
        yer = (f'lisans kadrolarında ortalaması en düşük {n}. il' if n <= toplam / 2
               else f'lisans kadrolarında ortalaması en yüksek {toplam - n + 1}. il')
        c.append(f'{il}, aynı dönemlerde {yer} (ortalama taban puan {sayi(oz["lisans"])}; en az {SIRA_ESIK} kadrosu olan {toplam} il içinde).')
    return c


def sorular(il, il_duzeyleri, veriler, acik_sayi, bugun):
    """Kısa cevaplar: hepsi son dönemin verisinden; veri yoksa soru yok."""
    sc = [(f'{il} için açık kamu ilanı var mı?',
           f'{bugun} itibarıyla ili {il} olarak belirtilmiş {tam(acik_sayi)} açık ilan var. Ülke geneli alımlar ayrıca ana sayfada listelenir.' if acik_sayi else
           f'{bugun} itibarıyla ili {il} olarak belirtilmiş açık ilan yok. Ülke geneli alımlar ana sayfada listelenir; {il} adayları onlara da başvurabilir.')]
    for duzey, (ad, _) in veriler.items():
        donemler = il_duzeyleri.get(duzey) or {}
        puanli = [(d, [r for r in rows if isinstance(r.get('min'), (int, float))]) for d, rows in donemler.items()]
        puanli = [p for p in puanli if p[1]]
        if not puanli:
            continue
        d, rows = max(puanli, key=lambda p: ps._donem_anahtar(p[0]))
        dusuk = min(rows, key=lambda r: r['min'])
        yuksek = max(rows, key=lambda r: r['min'])
        unvan = lambda r: ps.baslik_hali(' '.join(str(r.get('unvan') or '').split()))
        cevap = f'{donem_yaz(d)} döneminde {il} için en düşük {ad.lower()} taban puanı {sayi(dusuk["min"])} ({unvan(dusuk)}, {ps._kurum(dusuk.get("kurum"))})'
        cevap += f', en yüksek taban puan {sayi(yuksek["min"])} ({unvan(yuksek)}).' if len(rows) > 1 else ' oldu.'
        sc.append((f'{il} KPSS {ad.lower()} taban puanı kaç?', cevap))
    return sc


def basamak_tablosu(il, il_duzeyleri, veriler):
    """Son dönemde taban puanı X ve altında kalan kadro satırı sayısı (düzey düzey). Puanlı satır yoksa ''."""
    sutun = []
    for duzey, (ad, _) in veriler.items():
        donemler = {d: [r['min'] for r in rows if isinstance(r.get('min'), (int, float))] for d, rows in (il_duzeyleri.get(duzey) or {}).items()}
        donemler = {d: v for d, v in donemler.items() if v}
        if donemler:
            d = max(donemler, key=ps._donem_anahtar)
            sutun.append((ad, d, donemler[d]))
    if not sutun:
        return ''
    satir = []
    for p in BASAMAKLAR:
        n = [sum(1 for x in v if x <= p) for _, _, v in sutun]
        if any(n):
            satir.append([f'<b>{p}</b> puan'] + [f'{tam(k)} / {tam(len(v))}' for k, (_, _, v) in zip(n, sutun)])
    if len(satir) < 2:
        return ''
    ayni = len({d for _, d, _ in sutun}) == 1
    basliklar = ['Puanın'] + [ad if ayni else f'{ad} ({donem_yaz(d)})' for ad, d, _ in sutun]
    return (f'<p>{esc(donem_yaz(sutun[0][1]) if ayni else "Son")} yerleştirmesinde taban puanı bu sınırda ya da altında kalan {esc(il)} kadroları / puanı belli bütün kadrolar. '
            'Kadronun bölüm ve belge şartını ayrıca taşıman gerekir.</p>' + _tablo(basliklar, satir))


def kadro_tablosu(il_duzeyleri, veriler, secili, kok, kadro_slug=None):
    gruplar = {}
    for duzey, (ad, _) in veriler.items():
        for r in _satir(il_duzeyleri, secili, duzey):
            u = ' '.join(str(r.get('unvan') or '').split())
            if u:
                gruplar.setdefault((duzey, ad, u), []).append(r)
    sirali = sorted(gruplar.items(), key=lambda o: (-sum(r.get('kontenjan') or 0 for r in o[1]), o[0][2]))[:KADRO_N]
    if len(sirali) < 3:
        return ''
    satir = []
    for (duzey, ad, u), rows in sirali:
        s = kadro_slug(duzey, u) if kadro_slug else None
        ad_ = esc(ps.baslik_hali(u))
        puan = ps._puanlar(rows, 'min')
        satir.append([f'<a href="{kok}{ps.KLASOR}/{duzey}/{esc(s)}/">{ad_}</a>' if s else ad_, esc(ad), tam(sum(r.get('kontenjan') or 0 for r in rows)),
                      ps._p(min(puan) if puan else None), ps._p(max(puan) if puan else None)])
    return _tablo(['Kadro (ünvan)', 'Mezuniyet', 'Kontenjan', 'En düşük taban puan', 'En yüksek taban puan'], satir)


def bolum_tablosu(il, il_duzeyleri, ortak, kok, docs):
    """İlde en çok kadrosu açılan bölümler (bölümü adıyla arayan kadrolar) + bölüm şartı aramayan kadro sayısı."""
    satir, acik_n, toplam, donemler = [], 0, 0, None
    for duzey, b in ortak['bolum'].items():
        rows = {id(r): r for r in _satir(il_duzeyleri, b['donemler'], duzey)}
        donemler = donemler or b['donemler']
        toplam += len(rows)
        acik_n += sum(1 for i in rows if i in b['acik'])
        for anahtar, idler in b['ozel'].items():
            benim = [rows[i] for i in idler if i in rows]
            if benim:
                puan = ps._puanlar(benim, 'min')
                satir.append((len(benim), sum(r.get('kontenjan') or 0 for r in benim), b['adlar'][anahtar], duzey, b['ad'], min(puan) if puan else None, b['slug'].get(anahtar)))
    if len(satir) < 3 or not donemler:
        return '', ''
    satir.sort(key=lambda s: (-s[0], -s[1], s[2]))
    html = []
    for n, kont, ad, duzey, dad, dusuk, slug in satir[:BOLUM_N]:
        yol = f'{ps.KLASOR}/{duzey}/bolumler/{slug}/'
        ad_ = esc(ps.baslik_hali(ad))
        html.append([f'<a href="{kok}{esc(yol)}">{ad_}</a>' if slug and (Path(docs) / yol / 'index.html').is_file() else ad_, esc(dad), tam(n), tam(kont), ps._p(dusuk)])
    giris = (f'<p>{esc(an.donem_araligi(donemler))} dönemlerinde {esc(il)} için açılan {tam(toplam)} kadro satırının {tam(acik_n)} tanesi bölüm şartı aramadı; '
             'kalanlar belirli bölümlerin mezunlarını istedi. En çok kadrosu açılan bölümler:</p>')
    return 'Hangi bölümlere kadro açıldı?', giris + _tablo(['Bölüm', 'Mezuniyet', 'Kadro satırı', 'Kontenjan', 'En düşük taban puan'], html)


def gecmis_listesi(il, gecmis, sayfali, kok):
    """Başvurusu biten ilanlar (meslek_sayfalari.gecmis_kayitlari): il birebir eşleşir."""
    import meslek_sayfalari as ms
    import site_uret as su
    benim = [k for k in gecmis or [] if k.get('il') == il]
    satir = []
    for k in benim[:GECMIS_N]:
        ad = esc(k['kurum'])
        if sayfali is not None and k['key'] in sayfali:
            ad = f'<a href="{kok}ilan/{esc(k["key"])}/">{ad}</a>'
        unvan = ', '.join(dict.fromkeys(ps.baslik_hali(u.split(' — ')[0]) for u in k.get('unvanlar') or [] if u))
        unvan = su._YAZIM_RE.sub(lambda m: su.YAZIM[m.group()], unvan)   # 'Tüba Uzmanı' -> 'TÜBA Uzmanı'
        satir.append([ad, esc(ps._kes(unvan, 90) if unvan else '—'), esc(ms._tarih(k['son_tarih']))])
    return (_tablo(['Kurum', 'Kadrolar', 'Son başvuru'], satir), len(benim)) if satir else ('', 0)


def bolge_tablosu(il, ortak, slug):
    b = bolge(il)
    diger = [i for i in (BOLGELER[b].split() if b else []) if i != il and i in ortak['oz']]
    if not diger:
        return '', ''
    diger.sort(key=lambda i: (-ortak['oz'][i]['kontenjan'], i))
    satir = [[f'<a href="../{esc(slug(i))}/">{esc(i)}</a>', tam(ortak['oz'][i]['kontenjan']), ps._p(ortak['oz'][i]['lisans'])] for i in diger]
    return (f'{b} bölgesindeki diğer iller ({an.donem_araligi(ortak["secili"])})',
            _tablo(['İl', 'Kontenjan', 'Lisans ortalama taban puan'], satir))
