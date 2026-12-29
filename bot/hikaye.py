"""Günlük kanca videolarının hikâyesi (kullanıcı, 29 Aralık 2026: "artık böyle paylaş").

Düzen: 1. ilk karede çelişkili bir olay, 2. üç adımda gerilim, 3. sırrı anlatıcı değil bir eşya (liste, tablo, ilan) açar,
4. yanlış bilinen tek cümleyle düzelir, 5. son mesaj ilk mesajı sorar, video başa döner.
Kişiler kurgudur; her puan, kurum ve il kanca.py'nin verisinden gelir. Hiçbir kişiye "atandı" denmez, yalnız puanın tabana yetip yetmediği
söylenir. Veri uygun değilse None döner, video eski liste biçiminde çıkar."""
from math import ceil

KISILER = ('Derya', 'Emre', 'Selin', 'Kaan', 'Zeynep', 'Burak', 'Elif')
RENKLER = ('zift', 'kobalt', 'gece', 'lacivert')
SORAN = ('Kuzenim de tercih yapacak, ona yazıyorum', 'Kardeşim de sınava girmişti, ona yazıyorum', 'Ev arkadaşıma da soruyorum')
SON = '“Kaç aldın?”'   # ilk mesaj "91 aldım, ..." diye cevap verir


def _puan(x):
    from kanca import puan_yaz
    return puan_yaz(x)


def _ad(x):
    import haftalik
    return haftalik.basliga(x)


def _kurum(r):
    import haftalik
    return haftalik._kisa(r.get('kurum'))


def ara_puan(alt, ust):
    """İki taban arasında kalan, ortaya en yakın tam puan; yoksa None."""
    orta = [p for p in range(int(alt) + 1, ceil(ust)) if alt < p < ust]
    return min(orta, key=lambda p: abs(p - (alt + ust) / 2)) if orta else None


def ustu(p):
    """Tabanı geçen en yakın tam puan."""
    return int(p) + 1


def _iki_kisi(h, tohum):
    f, il_mi = h['fark'], h['il_mi']
    a, u = f['alt'], f['ust']
    p = ara_puan(a['min'], u['min'])
    if not p:
        return None
    yer = _kurum if il_mi else lambda r: _ad(r['il'])
    ayni = f'Değil, il de aynı: {_ad(a["il"])}' if il_mi else f'Değil, kurum da aynı: {_kurum(a)}'
    ne = 'Kurum' if il_mi else 'İl'
    return dict(
        kanca=(f'İkisi de {p} aldı', 'YALNIZ BİRİNE YETTİ.'),
        esya=dict(baslik=f'KPSS {h["donem"]}', satirlar=[(f'Arkadaşım: {yer(a)}', f'Taban {_puan(a["min"])}'), (f'Ben: {yer(u)}', f'Taban {_puan(u["min"])}')]),
        mesajlar=[('o', f'{p} aldım, {h["mezun"]}yum'), ('o', f'Arkadaşım da {p} aldı. Ona yetti, bana yetmedi'),
                  ('ben', 'Aynı kadroyu mu yazdınız?'), ('o', f'Evet, ikimiz de {_ad(a["unvan"])}'),
                  ('ben', 'O zaman şartları farklıdır'), ('o', ayni),
                  ('ben', 'Tercihlerinizin tabanını at'), ('o', 'ESYA'),
                  ('ben', f'{ne} farklı. Gördün mü?'),
                  ('ben', f'Aynı kadronun tabanı her {"kurumda" if il_mi else "ilde"} ayrı. Burada {int(f["fark"])} puan fark var'),
                  ('o', 'Ben yalnız kadronun adına bakmıştım'),
                  ('ben', 'Tabanların hepsi kpsstercihi.com\'da'),
                  ('o', SORAN[tohum % len(SORAN)]), ('o', SON)])


def _yetmez(h, tohum):
    f, il_mi = h['fark'], h['il_mi']
    a, u, grup = f['alt'], f['ust'], f['grup']
    p = ara_puan(a['min'], u['min'])
    if not p:
        return None
    yer = _kurum if il_mi else lambda r: _ad(r['il'])
    goster = [a, grup[len(grup) // 2], u] if len(grup) > 2 else [a, u]
    return dict(
        kanca=(f'“{p} yetmez” dediler', 'TABLOYA BAKMAMIŞLAR.'),
        esya=dict(baslik=f'KPSS {h["donem"]} TABANLARI', satirlar=[(yer(r), _puan(r['min'])) for r in goster]),
        mesajlar=[('o', f'{p} aldım, {h["mezun"]}yum'), ('o', f'{_ad(a["unvan"])} kadrosuna yetmez dediler, vazgeçtim'),
                  ('ben', 'Kim dedi?'), ('o', f'{yer(u)} {_puan(u["min"])} ile kapanmış'),
                  ('ben', 'Başka yere baktın mı?'), ('o', 'Kadro aynı, şartlar aynı. Ne değişecek?'),
                  ('ben', 'Tablonun tamamını aç'), ('o', 'ESYA'),
                  ('o', f'{yer(a)} {_puan(a["min"])}. Benim puanım yetiyormuş!'),
                  ('ben', f'Aynı kadronun tabanı her {"kurumda" if il_mi else "ilde"} ayrı oluşur'),
                  ('o', 'Bu tabanlar yine aynı mı olur?'),
                  ('ben', 'Hayır, her dönem değişir. Son dönemin listesi kpsstercihi.com\'da'),
                  ('o', SORAN[tohum % len(SORAN)]), ('o', SON)])


def _olmaz(h, tohum):
    duzey = h['satirlar'][0].get('_duzey')   # il dizisinde üç düzey karışık: kişi kendi düzeyinin kadrolarına bakar
    satirlar = [r for r in h['satirlar'] if r.get('_duzey') == duzey][:3]
    if len(satirlar) < 2 or satirlar[0]['min'] >= 99:
        return None
    m = satirlar[0]['min']
    p = ustu(m)
    yer = f'{h["yer"]} ' if h.get('yer') else ''
    return dict(
        kanca=(f'“{yer}{p} olmaz” dedi' if yer else f'“{p} puanla olmaz” dedi', 'TABLO ÖYLE DEMİYOR.'),
        esya=dict(baslik=f'KPSS {h["donem"]} TABANLARI', satirlar=[(f'{_ad(r["unvan"])}, {h["alt"](r)}', _puan(r['min'])) for r in satirlar]),
        mesajlar=[('o', f'{p} aldım, {h["mezun"]}yum'), ('o', f'Bu puanla {yer}atanılmaz, tercih yapmayacağım'),
                  ('ben', 'Yapmazsan zaten atanamazsın'), ('o', 'Herkes çok daha yüksek puanla giriyor'),
                  ('ben', 'Herkes mi? ÖSYM\'nin tablosunu aç'), ('o', 'ESYA'),
                  ('o', f'İlk satır {_puan(m)}. Benim puanım bunu geçiyor!'),
                  ('ben', 'Atanmanın tek bir puanı yok, taban her kadroda ayrı'),
                  ('o', 'Hepsini yazabilir miyim?'),
                  ('ben', 'Nitelik kodu bölümüne uyuyorsa evet. Kodlar ve tabanlar kpsstercihi.com\'da'),
                  ('o', SORAN[tohum % len(SORAN)]), ('o', SON)])


def ilan_hikayesi(puan, kurum, kadro, bitis, tohum=0):
    """Puan şartı 70 ve altındaki açık ilan. bitis: '8 Ocak' ya da None."""
    son = [('o', 'Son gün ne zaman?'), ('ben', f'{bitis}. Öteki şartlar ilanda, kpsstercihi.com\'dan aç')] if bitis else \
          [('ben', 'Öteki şartlar ilanda, kpsstercihi.com\'dan aç')]
    return _tamam(dict(
        kanca=('“85 altına ilan yok” dedi', 'İLANI AÇINCA SUSTU.'),
        esya=dict(baslik='İLAN ŞARTI', satirlar=[('Kurum', kurum), ('Kadro', kadro), ('En düşük KPSS puanı', _puan(puan))]),
        mesajlar=[('o', f'{ustu(puan)} aldım, boşuna girmişim'), ('o', '85 altına ilan yok'),
                  ('ben', 'En son ne zaman ilan açıp okudun?'), ('o', 'Okumadım, herkes öyle diyor'),
                  ('ben', 'Şunun puan satırını oku'), ('ben', 'ESYA'),
                  ('o', f'En az {_puan(puan)} yazıyor… Benimki yetiyor!'),
                  ('ben', 'Puan şartını her ilan kendi yazar, 85 diye bir sınır yok'), *son,
                  ('o', SORAN[tohum % len(SORAN)]), ('o', SON)]), tohum)


def _tamam(sn, tohum):
    return dict(sn, ilan=None, kapanis=None, renk=RENKLER[tohum % len(RENKLER)], kisi=KISILER[tohum % len(KISILER)], saat='21:12')


def senaryo(h, tohum):
    """h: kanca konusunun 'hikaye' alanı. tohum: gün ve vakte göre ilerleyen sayı (kişi, renk ve kurgu bununla döner)."""
    if h['tur'] == 'ilan':
        return ilan_hikayesi(h['puan'], h['kurum'], h['kadro'], h['bitis'], tohum)
    kurgular = (_iki_kisi, _yetmez) if h.get('fark') else ()
    if kurgular and tohum % 2:
        kurgular = kurgular[::-1]
    for kur in (*kurgular, _olmaz):
        sn = kur(h, tohum)
        if sn:
            return _tamam(sn, tohum)
    return None


def uygula(konu, tohum):
    """Konunun sahnelerini hikâyeyle değiştirir; kurulamazsa konu liste biçiminde kalır."""
    h = konu.pop('hikaye', None)
    if not h:
        return konu
    import reels
    import reels_sohbet
    eski = reels.R.ad
    try:
        sn = senaryo(h, tohum)
        if sn:
            konu['sahneler'] = reels_sohbet.sahneler_kur(sn, None, None)
            konu['palet'] = reels.R.ad
            konu['bicim'] = 'hikaye'
            konu['satirlar'] = konu['satirlar'][:5] + [f'Mesajlaşma kurgudur, sayılar {"ilandan" if h["tur"] == "ilan" else "ÖSYM verisinden"}.']
    except Exception as hata:   # beklenmedik veri paylaşımı durdurmaz
        print(f'::warning::Hikâye kurulamadı ({konu.get("anahtar")}): {hata}')
        reels.palet_sec(eski)
    return konu
