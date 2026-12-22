import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import site_uret
from site_uret import TR, detail_page, _duzgun
import kurum_sayfasi as ks

KK = 'https://kariyerkapisi.gov.tr/IlanDetay?i=%s'
SIMDI = datetime(2026, 10, 3, 12, 0, tzinfo=TR)


def uid(n):
    return '%08d-1111-4111-8111-111111111111' % n


def ilan(n, kurum, **ek):
    return {'id': KK % uid(n), 'link': KK % uid(n), 'baslik': kurum + ' Alım İlanı', 'kurum': kurum,
            'kadro': '2 Zabıta Memuru', 'son_tarih': '2026-12-31', 'ogrenim': ['lisans'], **ek}


class SlugTests(unittest.TestCase):
    def test_turkce_karakterler(self):
        self.assertEqual(ks.kurum_slug('Çanakkale Onsekiz Mart Üniversitesi Rektörlüğü'), 'canakkale-onsekiz-mart-universitesi')
        self.assertEqual(ks.kurum_slug('Iğdır Şırnak İşçi Ğ'), 'igdir-sirnak-isci-g')

    def test_belediye_birlesir(self):
        s = {ks.kurum_slug(k) for k in ('Mucur Belediyesi', 'Kırşehir Mucur Belediyesi', 'MUCUR BELEDİYE BAŞKANLIĞI', 'Mucur (Kırşehir) Belediye Başkanlığı')}
        self.assertEqual(s, {'mucur-belediyesi'})

    def test_buyuksehir_ve_il_belediyesi_korunur(self):
        self.assertEqual(ks.kurum_slug('Ankara Büyükşehir Belediyesi'), 'ankara-buyuksehir-belediyesi')
        self.assertEqual(ks.kurum_slug('Rize Belediyesi'), ks.kurum_slug('Rize Belediye Başkanlığı'))
        self.assertEqual(ks.kurum_slug('Rize Belediyesi'), 'rize-belediyesi')

    def test_uzunluk_siniri(self):
        self.assertLessEqual(len(ks.kurum_slug('A ' * 100 + 'Müdürlüğü')), 80)

    def test_cakisma_il_ekler(self):
        a = ilan(1, 'Gökçeada Belediyesi', iller=['Çanakkale'])
        b = ilan(2, 'Gökçeada Üniversitesi', iller=['Çanakkale'])
        with mock.patch.object(ks, 'kurum_slug', return_value='ayni'):
            _, slugler = ks.kurum_gruplari([a, b])
        self.assertEqual(len(set(slugler.values())), 2)
        self.assertTrue(all(s.startswith('ayni-') for s in slugler.values()))


class IlAyirmaTests(unittest.TestCase):
    def bol(self, *ilanlar):
        return ks.kurum_gruplari(list(ilanlar))

    def test_ayni_adli_farkli_il_ayrilir(self):
        for a, b in ((('Çanakkale Yenice Belediyesi', 'Çanakkale'), ('Karabük Yenice Belediyesi', 'Karabük')),
                     (('Rize Pazar Belediyesi', 'Rize'), ('Pazar (Tokat) Belediye Başkanlığı', 'Tokat')),
                     (('Malatya Kale Belediyesi', 'Malatya'), ('Kale (Denizli) Belediyesi', 'Denizli'))):
            g, s = self.bol(ilan(1, a[0], iller=[a[1]]), ilan(2, b[0], iller=[b[1]]))
            self.assertEqual(len(g), 2, a)
            self.assertEqual(len(set(s.values())), 2)
        g, s = self.bol(ilan(1, 'Gölbaşı Belediyesi', iller=['Ankara']), ilan(2, 'Gölbaşı Belediyesi', iller=['Adıyaman']))
        self.assertEqual(sorted(s.values()), ['golbasi-belediyesi-adiyaman', 'golbasi-belediyesi-ankara'])

    def test_il_slug_ve_gorunen_ad(self):
        a = ilan(1, 'Yenice Belediyesi', iller=['Çanakkale'])
        b = ilan(2, 'Yenice Belediyesi', iller=['Karabük'])
        g, s = self.bol(a, b)
        self.assertIn('yenice-belediyesi-canakkale', s.values())
        kan = next(k for k in g if k.endswith('|canakkale'))
        html = ks.kurum_sayfasi(kan, g[kan], s[kan], {}, SIMDI)
        self.assertIn('Yenice Belediyesi (Çanakkale)', html)
        # konum şeması: Ana sayfa › Kurumlar › kurum
        sema = json.loads(html.split('<script type="application/ld+json">')[1].split('</script>')[0])
        self.assertEqual(sema['@type'], 'BreadcrumbList')
        self.assertEqual([o['name'] for o in sema['itemListElement']], ['Ana sayfa', 'Kurumlar', 'Yenice Belediyesi (Çanakkale)'])
        self.assertTrue(sema['itemListElement'][2]['item'].endswith('/kurum/' + s[kan] + '/'))

    def test_uzun_manset_ortak_adla_kisalir(self):
        m, n = ks.kisa_manset(['Kamu İhale Uzman Yardımcısı (İnşaat Mühendisliği)', 'Kamu İhale Uzman Yardımcısı (Hukuk)',
                               'Kamu İhale Uzman Yardımcısı (İktisat/Siyasal/İşletme/İİBF)', 'Dördüncü'])
        self.assertEqual((m, n), ('Kamu İhale Uzman Yardımcısı (İnşaat Mühendisliği, Hukuk, İktisat/Siyasal/İşletme/İİBF)', 3))
        self.assertEqual(ks.kisa_manset(['Mühendis', 'Mimar', 'Tekniker', 'Şoför']), ('Mühendis, Mimar, Tekniker', 3))
        uzun = ['A' * 60 + ' Uzmanı', 'B' * 60 + ' Uzmanı', 'C' * 60 + ' Uzmanı']
        m, n = ks.kisa_manset(uzun)
        self.assertEqual(n, 1)                      # ortak ad yok, iki ad da sığmıyor: tek kadro + rozet
        self.assertLessEqual(len(m), ks.MANSET_SINIRI)
        alan = ks.kart_alanlari(ilan(9, 'A Kurumu', kadro='Toplam 6 kişi — 3 ' + uzun[0] + ' • 2 ' + uzun[1] + ' • 1 ' + uzun[2]))
        self.assertEqual(alan.get('ek'), 2)

    def test_site_haritasi_tarihi_en_yeni_ilanin_gunu(self):
        self.assertEqual(ks.son_ilan_gunu([{'ilk_gorulme': '2026-10-01T09:00:00+03:00'}, {'ilk_gorulme': '2026-11-03T10:00:00+03:00'}, {}]), '2026-11-03')
        self.assertEqual(ks.son_ilan_gunu([{'ilk_gorulme': 'bozuk'}]), '')
        self.assertEqual(ks.son_ilan_gunu(None), '')

    def test_kurum_donem_ozeti_tablosu(self):
        import kurum_zengin
        r = lambda m, k=1: {'min': m, 'kontenjan': k, 'unvan': 'MEMUR', 'il': 'ANKARA'}
        satirlar = [('lisans', '2025-2', r(80.0, 2)), ('lisans', '2026-1', r(82.5)), ('onlisans', '2026-1', r(70.25, 3))]
        h = kurum_zengin.donem_ozeti_html(satirlar, ['2025-2', '2026-1'])
        self.assertIn('Dönem dönem özet', h)
        self.assertIn('Lisans, Önlisans', h)
        self.assertLess(h.index('2026/1'), h.index('2025/2'))   # en yeni dönem üstte
        self.assertEqual(kurum_zengin.donem_ozeti_html(satirlar[:1], ['2025-2']), '')   # tek dönemde tablo gereksiz

    def test_mucur_hala_birlesir(self):
        g, s = self.bol(ilan(1, 'Kırşehir Mucur Belediyesi'), ilan(2, 'MUCUR BELEDİYE BAŞKANLIĞI', iller=['Kırşehir']),
                        ilan(3, 'Mucur (Kırşehir) Belediye Başkanlığı'), ilan(4, 'Mucur Belediyesi'))
        self.assertEqual(len(g), 1)
        self.assertEqual(list(s.values()), ['mucur-belediyesi'])

    def test_ilsiz_kayit_tek_il_varsa_katilir(self):
        g, _ = self.bol(ilan(1, 'Yenice Belediyesi', iller=['Çanakkale']), ilan(2, 'Yenice Belediyesi'))
        self.assertEqual([len(v) for v in g.values()], [2])

    def test_detay_sayfasiz_kayit_sayilmaz(self):
        kotu = {'id': 'x', 'link': 'https://evil.example/x', 'kurum': 'A Belediyesi', 'baslik': 'x'}
        g, _ = self.bol(ilan(1, 'A Belediyesi'), kotu)
        self.assertEqual([len(v) for v in g.values()], [1])

    def test_sayfasi_yazilamayan_grupta_baglanti_yok(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        bozuk = ilan(1, 'A Belediyesi')
        gercek = ks.kart_html

        def kart(item, *a, **k):
            if item is bozuk:
                raise ValueError('bozuk tarih')
            return gercek(item, *a, **k)
        with mock.patch.object(ks, 'kart_html', side_effect=kart):
            sonuc = ks.kurum_sayfalarini_uret([bozuk, ilan(2, 'B Belediyesi')], Path(tmp.name), {}, SIMDI)
        self.assertEqual(len(sonuc[3]), 1)
        meta = ks.kart_meta([bozuk, ilan(2, 'B Belediyesi')], sonuc[3])
        self.assertNotIn('kurum_slug', meta[uid(1)])
        self.assertIn('kurum_slug', meta[uid(2)])
        self.assertFalse((Path(tmp.name) / 'kurum' / 'a-belediyesi').exists())


class BaslikTests(unittest.TestCase):
    def test_tek_kadro(self):
        a = ks.kart_alanlari({'baslik': 'X Üniversitesi 4/B', 'kurum': 'X Üniversitesi', 'kadro': '23 Sağlık Teknikeri'})
        self.assertEqual(a['manset'], '23 Sağlık Teknikeri')
        self.assertEqual(a['toplam'], 23)
        self.assertNotIn('ek', a)

    def test_cok_kadro_ve_ek(self):
        a = ks.kart_alanlari({'baslik': 'Karma', 'kurum': 'K', 'kadro': 'Toplam 77 kişi — 40 Hemşire • 20 Destek Personeli • 10 Sağlık Teknikeri • 4 Şoför • 3 Aşçı'})
        self.assertEqual(a['manset'], 'Hemşire, Destek Personeli, Sağlık Teknikeri')
        self.assertEqual(a['ek'], 2)
        self.assertEqual(a['toplam'], 77)
        self.assertEqual(len(a['meslek']), 3)

    def test_alacak_ayiklanir(self):
        a = ks.kart_alanlari({'baslik': 'b', 'kurum': 'K', 'kadro': '3 Memur ALACAK'})
        self.assertEqual(a['manset'], '3 Memur')
        a = ks.kart_alanlari({'baslik': 'b', 'kurum': 'K', 'kadro': '5 Zabıta Memuru ALINACAK'})
        self.assertEqual(a['manset'], '5 Zabıta Memuru')

    def test_kurum_kekemesi(self):
        self.assertEqual(ks.temiz_baslik({'baslik': 'HANAK BELEDİYE BAŞKANLIĞI - Memur Alım İlanı', 'kurum': 'Hanak Belediye Başkanlığı'}), 'Memur Alım İlanı')
        self.assertEqual(ks.temiz_baslik({'baslik': 'Hanak Belediye Memur Alım İlanı', 'kurum': 'Hanak Belediye Başkanlığı'}), 'Memur Alım İlanı')

    def test_duyuru_kadrosuz(self):
        a = ks.kart_alanlari({'baslik': 'Düzeltme İlanı', 'kurum': 'K', 'duyuru_turu': 'Düzeltme', 'kadro': '5 Memur'})
        self.assertEqual(a['manset'], 'Düzeltme İlanı')
        self.assertNotIn('toplam', a)
        self.assertEqual(a['alt'], 'Kamu personel alımı')

    def test_ve_ile_kucuk(self):
        self.assertEqual(_duzgun('SİGORTACILIK VE ÖZEL EMEKLİLİK'), 'Sigortacılık ve Özel Emeklilik')
        self.assertEqual(ks.kurum_adi('SEDDK (SEDDK) VE X'), 'SEDDK (SEDDK) ve X')


class SayfaTests(unittest.TestCase):
    def kos(self, ilanlar, gorseller=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        docs = Path(tmp.name)
        sonuc = ks.kurum_sayfalarini_uret(ilanlar, docs, gorseller or {}, SIMDI)
        return docs, sonuc

    def test_sayfa_uretilir_akademik_haric_ad_kacirilir(self):
        ilanlar = [ilan(1, 'A <b>Belediyesi</b>'), ilan(2, 'A <b>Belediyesi</b>', son_tarih='2026-01-01'),
                   ilan(3, 'X Üniversitesi', baslik='Öğretim Görevlisi alımı', kategori='akademik')]
        with mock.patch.object(ks, 'kurum_dizinlenir', return_value=True):
            docs, (gruplar, slugler, adresler, _) = self.kos(ilanlar)
        self.assertEqual(len(gruplar), 1)
        self.assertEqual(len(adresler), 1)
        klasorler = [p.name for p in (docs / 'kurum').iterdir() if p.is_dir()]
        self.assertEqual(len(klasorler), 1)
        html = (docs / 'kurum' / klasorler[0] / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('<b>Belediyesi', html)
        self.assertIn('&lt;b&gt;', html)
        self.assertIn('Başvurusu açık ilanlar', html)
        self.assertIn('Duyurular ve geçmiş ilanlar', html)
        self.assertIn(f'../../ilan/{uid(1)}/', html)

    def test_kurum_listesi_a_z(self):
        ilanlar = [ilan(1, 'Çankaya Belediyesi'), ilan(2, 'Adana Belediyesi'), ilan(3, 'Adana Belediyesi'),
                   ilan(4, 'Eski Belediyesi', son_tarih='2026-01-01')]
        with mock.patch.object(ks, 'kurum_dizinlenir', side_effect=lambda kan, docs: 'eski' not in kan):
            docs, _ = self.kos(ilanlar)
        html = (docs / 'kurum' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('2 kurumun sayfası var', html)
        self.assertIn('2 açık ilan', html)
        self.assertLess(html.index('Adana Belediyesi'), html.index('Çankaya Belediyesi'))
        self.assertNotIn('Eski Belediyesi', html)
        self.assertIn('<link rel="canonical" href="https://kpsstercihi.com/kurum/">', html)
        self.assertIsNone(ks.kurum_hub_sayfasi([]))

    def test_yerlestirme_gecmisi_yoksa_dizinlenmez_reklamsiz(self):
        docs, (_, _, adresler, _) = self.kos([ilan(1, 'Ankara Belediyesi')])   # açık ilanı olsa da geçmişi yok
        self.assertEqual(adresler, [])
        html = (docs / 'kurum' / 'ankara-belediyesi' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('noindex', html)
        self.assertNotIn('adsbygoogle.js', html)

    def test_bos_durum(self):
        docs, _ = self.kos([ilan(1, 'A Belediyesi', son_tarih='2026-01-01')])
        html = next((docs / 'kurum').glob('*/index.html')).read_text(encoding='utf-8')
        self.assertIn('Şu an başvurusu açık ilan yok', html)

    def test_eski_klasor_silinir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        docs = Path(tmp.name)
        (docs / 'kurum' / 'eski-kurum').mkdir(parents=True)
        (docs / 'kurum' / 'eski-kurum' / 'index.html').write_text('x', encoding='utf-8')
        ks.kurum_sayfalarini_uret([ilan(1, 'A Belediyesi')], docs, {}, SIMDI)
        self.assertFalse((docs / 'kurum' / 'eski-kurum').exists())
        self.assertTrue((docs / 'kurum' / 'a-belediyesi' / 'index.html').is_file())

    def test_main_sitemap_ve_gorseller_alanlari(self):
        with tempfile.TemporaryDirectory() as t:
            kok = Path(t)
            (kok / 'docs').mkdir()
            veri = [ilan(1, 'Ankara Belediyesi'), ilan(2, 'Ankara Belediyesi'), ilan(3, 'X Üniversitesi', kategori='akademik', baslik='Öğretim Görevlisi')]
            (kok / 'docs' / 'ilanlar.json').write_text(json.dumps({'ilanlar': veri}), encoding='utf-8')
            with mock.patch.object(site_uret, 'ROOT', kok), mock.patch.object(site_uret, 'gorselleri_uret', return_value={}), \
                    mock.patch('sosyal_paylasim.uret', side_effect=RuntimeError('atla')), \
                    mock.patch.object(ks, 'kurum_dizinlenir', return_value=True):
                site_uret.main()
            g = json.loads((kok / 'docs' / 'ilan' / 'gorseller.json').read_text(encoding='utf-8'))
            self.assertEqual(g[uid(1)]['kurum_slug'], 'ankara-belediyesi')
            self.assertEqual(g[uid(1)]['kurum_sayisi'], 2)
            self.assertEqual(g[uid(1)]['manset'], '2 Zabıta Memuru')
            self.assertTrue(1 <= len(g[uid(1)]['meslek']) <= 3)
            self.assertNotIn(uid(3), g)
            sm = (kok / 'docs' / 'sitemap.xml').read_text(encoding='utf-8')
            self.assertIn('/kurum/ankara-belediyesi/', sm)
            self.assertNotIn('universitesi', sm)

    def test_detay_sayfasi_kurum_baglantisi(self):
        i = ilan(1, 'Ankara Belediyesi')
        html = detail_page(i, {'kurum_slug': 'ankara-belediyesi', 'kurum_sayisi': 6})[1]
        self.assertIn('href="../../kurum/ankara-belediyesi/"', html)
        self.assertIn('Kurumun tüm ilanları (6) →', html)
        tek = detail_page(i, {'kurum_slug': 'ankara-belediyesi', 'kurum_sayisi': 1})[1]
        self.assertIn('Kurumun tüm ilanları →', tek)
        self.assertNotIn('tüm ilanları (', tek)
        yok = detail_page(i)[1]
        self.assertIn('href="../../kurum/ankara-belediyesi/"', yok)


class YeniBicimTests(unittest.TestCase):
    def kayit(self, n, manset='2 Zabıta Memuru', **ek):
        return {'key': uid(n), 'manset': manset, 'kurum': 'A <b>Belediyesi</b>', 'kurum_slug': 'a-belediyesi', 'meslek': ['07-zabita.jpg'],
                'il': 'Ankara', 'ogrenim': ['lisans'], 'puan_turleri': ['P3'], 'son_tarih': '2026-10-20', 'durum': 'ok', 'toplam': 2, **ek}

    def test_satir_kacis_ve_kaydet(self):
        h = ks.satir_html(self.kayit(1, manset='<img src=x onerror=1>', taban_ref={'lisans': {'medyan': 80.5, 'n': 9}}), SIMDI)
        self.assertNotIn('<img src=x', h)
        self.assertNotIn('<b>Belediyesi', h)
        self.assertIn('class="ilan"', h)
        self.assertIn(f'data-kaydet="{uid(1)}"', h)
        self.assertIn('data-ref=', h)
        self.assertIn('href="../../ilan/%s/"' % uid(1), h)

    def test_detay_yeni_iskelet(self):
        i = ilan(1, 'A <b>Belediyesi</b>', sartlar=[{'kadro': 'Zabıta Memuru', 'metin': '<i>x</i> KPSS P3'}])
        html = detail_page(i, {'kurum_slug': 'a-belediyesi', 'kurum_sayisi': 3},
                           self.kayit(1, taban_ref={'lisans': {'medyan': 80.5, 'n': 9, 'donem': '2025-2/2026-1'}}),
                           [self.kayit(n) for n in range(2, 9)], SIMDI)[1]
        self.assertIn('rel="manifest" href="../../manifest.webmanifest"', html)
        self.assertIn('sayfa.css', html)
        self.assertNotIn('portal.css', html)
        self.assertIn('Resmî ilana git · Başvur', html)
        self.assertIn('id="kaydet-btn"', html)
        self.assertIn(f'data-kaydet="{site_uret.esc(i["id"])}"', html)
        self.assertNotIn('Senin için', html)
        self.assertNotIn('<i>x</i>', html)
        self.assertNotIn('<b>Belediyesi', html)
        self.assertEqual(html.count('<article class="ilan"'), 5)
        self.assertIn('Benzer ilanlar', html)
        self.assertIn('Kurumun tüm ilanları (3) →', html)
        self.assertIn('<section class="dh"', html)
        self.assertNotIn('d-facts', html)
        self.assertNotIn('class="afis"', html)
        self.assertIn('"light"', html)

    def test_benzer_ilanlar_sinir_ve_siralama(self):
        k = self.kayit(1)
        digerleri = [self.kayit(n, son_tarih=f'2026-10-{30 - n}') for n in range(2, 9)] + [self.kayit(20, manset='Hemşire', meslek=['02-hemsire.jpg'])]
        s = site_uret.benzer_ilanlar(k, [k] + digerleri)
        self.assertEqual(len(s), 5)
        self.assertNotIn(uid(1), [x['key'] for x in s])
        self.assertNotIn(uid(20), [x['key'] for x in s])
        self.assertEqual(s[0]['key'], uid(8))
        self.assertEqual(site_uret.benzer_ilanlar(None, digerleri), [])

    def test_kurum_sayfasi_yeni_bicim(self):
        g, s = ks.kurum_gruplari([ilan(1, 'A Belediyesi'), ilan(2, 'A Belediyesi', son_tarih='2026-01-01')])
        kan = next(iter(g))
        html = ks.kurum_sayfasi(kan, g[kan], s[kan], {}, SIMDI)
        self.assertIn('class="ilan"', html)
        self.assertIn("Telegram'da takip et", html)
        self.assertIn('class="kp-tablo"', html)
        self.assertIn('rel="manifest"', html)
        self.assertNotIn('class="card"', html)

    def test_eslesme_tam_esitlik_ve_og_baslik_ve_dugme(self):
        i = ilan(1, 'A Belediyesi', kadro='1 Ebe • 1 Muhasebe', sartlar=[{'kadro': 'Muhasebe', 'metin': 'MUH-METNI'}, {'kadro': 'Ebe', 'metin': 'EBE-METNI'}])
        h = detail_page(i, None, None, None, SIMDI)[1]
        self.assertIn('<td>Ebe</td><td class="sayi" data-et="Kontenjan">1</td><td data-et="Koşullar">EBE-METNI</td>', h)
        self.assertIn('data-et="Koşullar">MUH-METNI', h)
        self.assertIn('<meta property="og:title" content="A Belediyesi', h)
        self.assertNotIn('og:title" content="A Belediyesi Alım İlanı | Kamu', h)
        self.assertIn('Resmî ilana git · Başvur', h)
        kapali = detail_page(ilan(2, 'A Belediyesi', son_tarih='2026-01-01'), None, None, None, SIMDI)[1]
        self.assertIn('Resmî ilanı aç ↗', kapali)
        self.assertNotIn('Resmî ilana git', kapali)
        self.assertIn('kapandi-not', kapali)
        self.assertNotIn('kapandi-not', h)
        yakinda = detail_page(ilan(3, 'A Belediyesi', baslangic_zaman='2026-10-20T09:00:00+03:00'), None, None, None, SIMDI)[1]
        self.assertIn('Başvuru 20 Ekim’de açılıyor', yakinda)
        aralik = detail_page(ilan(4, 'A Belediyesi', baslangic_zaman='2026-12-21T09:00:00+03:00', son_tarih='2026-12-23'), None, None, None, SIMDI)[1]
        self.assertIn('Başvuru 21 Aralık’ta açılıyor', aralik)   # 'Aralık’de' yazılıyordu
        self.assertEqual([a + '’' + e for a, e in zip(ks.AY, ks.AY_EKI)],
                         ['Ocak’ta', 'Şubat’ta', 'Mart’ta', 'Nisan’da', 'Mayıs’ta', 'Haziran’da', 'Temmuz’da', 'Ağustos’ta', 'Eylül’de', 'Ekim’de', 'Kasım’da', 'Aralık’ta'])
        self.assertIn('?profil=1', h)
    def test_manifest_ve_puanlar(self):
        m = json.loads((site_uret.ROOT / 'docs' / 'manifest.webmanifest').read_text(encoding='utf-8'))
        self.assertEqual(m['start_url'], './?g=bugun')
        self.assertEqual(m['display'], 'standalone')
        self.assertEqual(m['id'], './')
        for ic in m['icons']:
            self.assertTrue((site_uret.ROOT / 'docs' / ic['src']).is_file())
        puan = (site_uret.ROOT / 'docs' / 'puanlar' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('rel="manifest" href="../manifest.webmanifest"', puan)
        self.assertIn('sayfa.css', puan)

class HeroKartiTests(unittest.TestCase):
    """Ayrıntı sayfası birleşik başlık kartı (.dh): fotoğraf/kadro durumları ve acil durum."""
    def sayfa(self, item, kayit=None, gorsel=None):
        return detail_page(item, gorsel or {}, kayit, None, SIMDI)[1]

    def test_foto_ve_kadro_var(self):
        h = self.sayfa(ilan(1, 'A Belediyesi', kadro='3 Zabıta Memuru'), {'meslek': ['07-zabita.jpg']})
        self.assertIn('<figure class="dh-afis"><img src="../../assets/meslek/kucuk/07-zabita.jpg"', h)
        self.assertIn('<figcaption><b>3</b><small>kadro</small></figcaption>', h)
        self.assertRegex(h, r'<h1 id="dh-baslik">Zabıta Memuru<span class="sr-only"> — [^<]+</span></h1>')  # sayı başlıktan düştü; kurum adı gizli ek
        self.assertNotIn('class="afis"', h)
        self.assertNotIn('d-facts', h)

    def test_foto_var_kadro_yok(self):
        h = self.sayfa(ilan(1, 'A Belediyesi', kadro=''), {'meslek': ['07-zabita.jpg']})
        self.assertIn('<figure class="dh-afis"><img src=', h)
        self.assertNotIn('<figcaption>', h)
        self.assertNotIn('afissiz', h)

    def test_foto_yok_kadro_var(self):
        h = self.sayfa(ilan(1, 'A Belediyesi', kadro='Toplam 3 kişi'))
        self.assertIn('<figure class="dh-afis fotosuz"><figcaption><b>3</b>', h)
        self.assertNotIn('<figure class="dh-afis fotosuz"><img', h)

    def test_foto_ve_kadro_yok_karo_gizli(self):
        h = self.sayfa(ilan(1, 'A Belediyesi', kadro=''))
        self.assertIn('<section class="dh afissiz"', h)
        self.assertNotIn('<figure', h)

    def test_acil_durum(self):
        h = self.sayfa(ilan(1, 'A Belediyesi', son_tarih='2026-10-04', son_zaman='2026-10-04T17:00:00+03:00'))
        self.assertIn('<span class="pill acil">', h)
        self.assertIn('<div class="dh-son acil">', h)
        self.assertIn('data-son="2026-10-04" data-zaman="2026-10-04T17:00:00+03:00"', h)
        self.assertIn('4 Ekim 2026, 17:00', h)

    def test_normal_durumda_rozet_yok_geri_sayim_var(self):
        h = self.sayfa(ilan(1, 'A Belediyesi'))
        self.assertNotIn('class="pill', h)
        self.assertIn('class="dh-geri" data-son="2026-12-31"', h)
        self.assertNotIn('id="durum"', h)

    def test_kapali_ve_tarihsiz(self):
        k = self.sayfa(ilan(1, 'A Belediyesi', son_tarih='2026-01-01'))
        self.assertIn('<span class="pill kapali">', k)
        self.assertNotIn('data-son', k.split('<dl class="dh-bilgi">')[1].split('</dl>')[0])
        t = self.sayfa({k_: v for k_, v in ilan(2, 'A Belediyesi').items() if k_ != 'son_tarih'})
        self.assertIn('Tarihi ilandan doğrula', t)

    def test_bos_hucreler_ve_kacis(self):
        h = self.sayfa(ilan(1, 'A <b>Belediyesi</b>', ogrenim=[], kadro='', baslik='<i>x</i>'), None, {'kurum_slug': 'a'})
        self.assertIn('<dd class="bos">İlanda</dd>', h)
        self.assertNotIn('<b>Belediyesi</b>', h)
        self.assertNotIn('<i>x</i>', h)
        self.assertIn('href="../../kurum/a/"', h)

if __name__ == '__main__':
    unittest.main()
