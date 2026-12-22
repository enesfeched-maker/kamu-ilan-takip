"""İlan sayfasına "Bu ilan için bilmen gerekenler" bölümü (19 Ekim 2026).

ÖSYM taban puanı eşleşmeyen (kurumun kendi sınavıyla alım yapan) ilanlarda da sayfaya özgü bilgi olsun diye:
ilanın kendi verisinden başvuru süresi, kapanış saati, puan türü ve öğrenim düzeyi; ilanın türüne göre kısa bir
açıklama ve ilgili rehber yazısına bağlantı. Açıklamalar "genellikle" diye yazılır; kesin usul her zaman ilan metnidir."""
import re
from datetime import datetime
from html import escape as esc

from siniflandir import kucuk

AYLAR = ('Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık')
DUZEY = {'lisans': 'Lisans', 'onlisans': 'Önlisans', 'ortaogretim': 'Ortaöğretim (lise)'}
REHBER_ADI = {
    'sozlesmeli-bilisim-personeli': 'Sözleşmeli bilişim personeli alımları',
    'ekpss-engelli-memur-alimi': 'EKPSS ve engelli kadroları',
    'kamu-isci-alimi': 'Kamu işçi alımları',
    'belediye-memur-alimi': 'Belediye memur alımları',
    'merkezi-yerlestirme-ve-kurum-ilanlari': 'Merkezi yerleştirme ve kurum ilanları',
    'sozlesmeli-personel-4b': 'Sözleşmeli personel (4/B)',
    'kariyer-kapisi-basvuru': 'Kariyer Kapısı\'ndan başvuru',
    'basvuru-belgeleri-ve-hatalar': 'Başvuru belgeleri ve sık yapılan hatalar',
}


def _zaman(deger):
    try:
        return datetime.fromisoformat(deger) if deger else None
    except ValueError:
        return None


def _tarih(z):
    return f'{z.day} {AYLAR[z.month - 1]} {z.year}'


def tur_bilgisi(item):
    """(açıklama, rehber slug) ya da (None, None)."""
    metin = kucuk(' '.join(str(item.get(a) or '') for a in ('baslik', 'kadro', 'ilan_turu', 'kurum')))
    kat = item.get('kategori')
    if kat == 'bilisim' or 'bilişim personeli' in metin:
        return ('Sözleşmeli bilişim personeli alımlarında sınava çağrı sıralaması ilandaki formülle yapılır; formül ve aranan '
                'mesleki tecrübe, ilandaki ücret katına ve kuruma göre değişir.',
                'sozlesmeli-bilisim-personeli')
    if 'engelli' in metin:
        return ('Engelli kadrolarında en az %40 engelli olduğunu gösteren sağlık kurulu raporu istenir; memur kadrolarında '
                'EKPSS puanı kullanılır, işçi kadrolarına başvuru İŞKUR üzerinden yapılır.', 'ekpss-engelli-memur-alimi')
    if kat == 'isci' or 'işçi' in metin:
        return ('Kamu işçi alımlarında başvuru genellikle İŞKUR üzerinden yapılır. Önlisans ve lisans düzeyinde KPSS puanı, '
                'ortaöğretim ve altında noter kurası kullanılır; kesin yöntem ilan metnindedir.',
                'kamu-isci-alimi')
    if kat == 'belediye':
        ek = ''
        if 'itfaiye' in metin:
            ek = ' İtfaiye eri kadrolarında boy-kilo ölçüleri, yaş sınırı ve sürücü belgesi şartı sık aranır.'
        elif 'zabıta' in metin:
            ek = ' Zabıta memuru kadrolarında boy-kilo ölçüleri ve yaş sınırı sık görülür.'
        return ('Belediye ilanlarında başvuru yöntemini ilan belirler. Memur kadrolarında adaylar KPSS puan sırasına göre, '
                'kadro sayısının en çok beş katı kadar yazılı ve/veya sözlü sınava çağrılır.' + ek, 'belediye-memur-alimi')
    if any(k in metin for k in ('uzman yardımcısı', 'müfettiş yardımcısı', 'denetçi yardımcısı', 'murakıp yardımcısı',
                                'kariyer meslek')):
        return ('Uzman ve müfettiş yardımcılığı ilanlarında KPSS A grubu puanına göre sınırlı sayıda aday giriş sınavına '
                'çağrılır; yazılı ve sözlü sınavın ardından genellikle üç yıllık yetişme dönemi ve yeterlik sınavı gelir.',
                'merkezi-yerlestirme-ve-kurum-ilanlari')
    if any(k in metin for k in ('subay', 'astsubay', 'askeri personel', 'uzman erbaş', 'sözleşmeli er')):
        return ('Askerî personel temininde başvurular genellikle ilgili kuvvetin ya da MSB\'nin personel temin sayfasından '
                'yapılır; ön değerlendirme, sağlık, fiziki yeterlilik ve mülakat aşamaları bulunur.', None)
    if 'sözleşmeli' in metin:
        return ('Sözleşmeli (4/B) personel alımlarında yerleştirme KPSS puan sırasıyla ya da yazılı/sözlü sınavla yapılır; '
                'hizmet sözleşmesinin koşulları ilan metninde yer alır.', 'sozlesmeli-personel-4b')
    return None, None


def maddeler(item):
    sonuc = []
    bas, son = _zaman(item.get('baslangic_zaman')), _zaman(item.get('son_zaman'))
    if bas and son and son >= bas:
        gun = (son.date() - bas.date()).days + 1
        aralik = (f'{bas.day} – {_tarih(son)}' if (bas.year, bas.month) == (son.year, son.month)
                  else f'{_tarih(bas)} – {_tarih(son)}')
        sonuc.append(f'Başvuru dönemi: {aralik} ({gun} gün).')
    if son and (son.hour, son.minute) not in ((23, 59), (0, 0)):
        sonuc.append(f'Son gün başvurular saat {son:%H.%M}\'de kapanıyor; son saate bırakmamak iyi olur.')
    if item.get('kpss') == 'kpsssiz':
        sonuc.append('Bu ilanda KPSS şartı aranmıyor.')
    elif item.get('kpss') == 'kpss' and item.get('puan_turleri'):
        sonuc.append(f'İstenen KPSS puan türü: {", ".join(item["puan_turleri"])}.')
    duzeyler = [DUZEY[d] for d in item.get('ogrenim') or [] if d in DUZEY]
    if duzeyler:
        sonuc.append(f'Kabul edilen mezuniyet: {", ".join(duzeyler)}.')
    kanal = basvuru_kanali(item)
    if kanal == 'iskur':
        sonuc.append('Başvuru İŞKUR üzerinden yapılır (İŞKUR hesabı ya da hizmet merkezleri).')
    elif kanal == 'kariyer':
        sonuc.append('Başvuru e-Devlet şifresiyle Kariyer Kapısı üzerinden yapılır.')
    return sonuc


def basvuru_kanali(item):
    """İlan metni açıkça söylüyorsa: 'iskur' ya da 'kariyer'; emin değilsek None (yanlış yönlendirmemek için)."""
    metin = kucuk(' '.join(str(item.get(a) or '') for a in ('ozet', 'basvuru_notu', 'duyuru_cumlesi')))
    # Kaynağın iskur.gov.tr olması yetmez: İŞKUR memur/belediye ilanlarının belgesini de yayımlar (20 Ekim 2026).
    if re.search(r'işkur[^.]{0,60}(?:başvur|müracaat)|(?:başvur|müracaat)[^.]{0,60}(?:işkur|iş kurumu)', metin):
        return 'iskur'
    if 'kariyer kapısı' in metin or 'kariyerkapisi' in metin:
        return 'kariyer'
    return None


def _saat_notu(son):
    return f' saat {son:%H.%M}' if son and (son.hour, son.minute) not in ((23, 59), (0, 0)) else ''


def sorular(item, ad, toplam=None, simdi=None):
    """Aranan biçimde soru-cevap listesi [(soru, cevap)]; yalnız ilanın kendi verisinden, verisi olmayan soru yazılmaz."""
    from zoneinfo import ZoneInfo
    simdi = (simdi or datetime.now(ZoneInfo('Europe/Istanbul')))
    if simdi.tzinfo is None:
        simdi = simdi.replace(tzinfo=ZoneInfo('Europe/Istanbul'))
    sonuc = []
    bas, son = _zaman(item.get('baslangic_zaman')), _zaman(item.get('son_zaman'))
    if son is None and item.get('son_tarih'):
        try:
            son = datetime.fromisoformat(str(item['son_tarih'])[:10])
            son = son.replace(hour=23, minute=59)
        except ValueError:
            son = None
    if son is not None:
        if son.tzinfo is None:
            son = son.replace(tzinfo=simdi.tzinfo)
        if bas and bas.tzinfo is None:
            bas = bas.replace(tzinfo=simdi.tzinfo)
        if son < simdi:
            cevap = f'Başvurular {_tarih(son)} tarihinde sona erdi.'
        elif bas and son >= bas:
            aralik = (f'{bas.day} – {_tarih(son)}' if (bas.year, bas.month) == (son.year, son.month)
                      else f'{_tarih(bas)} – {_tarih(son)}')
            cevap = f'Başvurular {aralik}; son gün {_tarih(son)}{_saat_notu(son)}.'
        else:
            cevap = f'Son başvuru günü {_tarih(son)}{_saat_notu(son)}.'
        sonuc.append((f'{ad} başvurusu ne zaman?', cevap))
    if isinstance(toplam, int) and not isinstance(toplam, bool) and toplam > 0:
        sonuc.append((f'{ad} için kaç kişi alınacak?', f'İlanda toplam {toplam:,}'.replace(',', '.') + ' kadro var.'))
    if item.get('kpss') == 'kpsssiz':
        sonuc.append((f'{ad} için KPSS şartı var mı?', 'Hayır, bu ilanda KPSS şartı aranmıyor.'))
    elif item.get('kpss') == 'kpss':
        pt = [str(p) for p in item.get('puan_turleri') or []][:4]
        sonuc.append((f'{ad} için KPSS şartı var mı?',
                      f'Evet. İstenen puan türü: {", ".join(pt)}.' if pt
                      else 'Evet, KPSS puanı isteniyor; puan türü ilan metninde.'))
    duzeyler = [DUZEY[d] for d in item.get('ogrenim') or [] if d in DUZEY]
    try:
        import ilan_bakis
        # yabancı dil etiketi kadro/birim adlarından da düşebiliyor: soru-cevaba yalnız güçlü eleyici şartlar girer
        sartlar = [s for s in ilan_bakis.sart_kelimeleri(item) if 'dil' not in s.lower()]
    except Exception:
        sartlar = []
    if duzeyler or sartlar:
        parca = []
        if duzeyler:
            parca.append(f'{", ".join(duzeyler)} mezunları.')
        if sartlar:
            parca.append(f'Öne çıkan şartlar: {", ".join(sartlar[:4])}.')
        sonuc.append((f'{ad} için kimler başvurabilir?', ' '.join(parca)))
    from basvuru_yolu import basvuru_yolu
    yol = basvuru_yolu(item) or {}
    kanal = basvuru_kanali(item) if yol.get('tur') in (None, 'iskur', 'kariyer') else None
    if yol.get('tur') == 'elden':
        sonuc.append((f'{ad} başvurusu nereden yapılır?', 'Şahsen.' if yol['yer'] == 'Şahsen' else f'{yol["yer"]} ile.'))
    elif yol and not kanal:
        sonuc.append((f'{ad} başvurusu nereden yapılır?', f'{yol["yer"]} üzerinden.'))
    elif kanal == 'iskur':
        sonuc.append((f'{ad} başvurusu nereden yapılır?', 'İŞKUR üzerinden (İŞKUR hesabı ya da hizmet merkezleri).'))
    elif kanal == 'kariyer':
        sonuc.append((f'{ad} başvurusu nereden yapılır?', 'e-Devlet şifresiyle Kariyer Kapısı üzerinden.'))
    return sonuc


def faq_jsonld(sorular):
    import json
    veri = {'@context': 'https://schema.org', '@type': 'FAQPage',
            'mainEntity': [{'@type': 'Question', 'name': s,
                            'acceptedAnswer': {'@type': 'Answer', 'text': c}} for s, c in sorular]}
    return ('<script type="application/ld+json">'
            + json.dumps(veri, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') + '</script>')


def bolum_html(item, kok='../../', ad=None, toplam=None, simdi=None):
    if item.get('duyuru_turu') or item.get('iptal_edildi'):
        return ''
    qa = sorular(item, ad, toplam, simdi) if ad else []
    satirlar = [] if len(qa) >= 2 else maddeler(item)
    aciklama, slug = tur_bilgisi(item)
    if len(qa) < 2 and len(satirlar) < 2 and not aciklama:
        return ''
    rehberler = [s for s in (slug, 'kariyer-kapisi-basvuru' if basvuru_kanali(item) == 'kariyer' else None,
                             'basvuru-belgeleri-ve-hatalar') if s]
    baglantilar = ' · '.join(f'<a class="yazi-link" href="{kok}rehber/{s}/">{esc(REHBER_ADI[s])}</a>'
                             for s in dict.fromkeys(rehberler))
    if len(qa) >= 2:
        return ('<section class="ilan-rehber ilan-sss"><h2>Sık sorulan sorular</h2>'
                + ''.join(f'<h3>{esc(s)}</h3><p>{esc(c)}</p>' for s, c in qa)
                + (f'<p>{esc(aciklama)}</p>' if aciklama else '')
                + '<p class="muted">Kesin şartlar ve değerlendirmenin nasıl yapılacağı resmî ilan metnindedir.</p>'
                + f'<p>İlgili rehber: {baglantilar}</p></section>')
    return ('<section class="ilan-rehber"><h2>Başvuru hakkında ayrıntılar</h2>'
            + (f'<ul>{"".join(f"<li>{esc(m)}</li>" for m in satirlar)}</ul>' if satirlar else '')
            + (f'<p>{esc(aciklama)}</p>' if aciklama else '')
            + '<p class="muted">Kesin şartlar ve değerlendirmenin nasıl yapılacağı resmî ilan metnindedir.</p>'
            + f'<p>İlgili rehber: {baglantilar}</p></section>')
