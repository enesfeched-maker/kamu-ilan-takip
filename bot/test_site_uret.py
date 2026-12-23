import unittest
from datetime import datetime
import site_uret
from site_uret import TR, bot_ilanlari, detail_page


class SiteTests(unittest.TestCase):
    def test_safe_static_detail_and_canonical(self):
        result = detail_page({'baslik': '<script>alert(1)</script>', 'link': 'https://kariyerkapisi.gov.tr/IlanDetay?i=11111111-1111-4111-8111-111111111111', 'son_tarih': '2000-01-01'})
        self.assertIn('&lt;script&gt;', result[1])
        self.assertNotIn('<script>alert', result[1])
        self.assertIn('Başvuru sona erdi', result[1])
        self.assertIn('/ilan/11111111-1111-4111-8111-111111111111/', result[1])

    def test_reject_foreign_host_and_path_traversal(self):
        self.assertIsNone(detail_page({'link': 'https://evil.example/?i=11111111-1111-4111-8111-111111111111'}))
        self.assertIsNone(detail_page({'link': 'https://kariyerkapisi.gov.tr/?i=../../secret'}))


    def test_alt_baslik_temizlenir_ve_h1_ile_ayniysa_atilir(self):
        item = {'baslik': 'ADALET BAKANLIĞI - 150 İCRA MÜDÜR VE İCRA MÜDÜR YARDIMCISI ALACAK.', 'kurum': 'ADALET BAKANLIĞI', 'kadro': '150 İCRA MÜDÜR VE İCRA MÜDÜR YARDIMCISI ALACAK.',
                'link': 'https://kariyerkapisi.gov.tr/IlanDetay?i=11111111-1111-4111-8111-111111111111', 'son_tarih': '2099-01-01'}
        html = detail_page(item, simdi=datetime(2026, 10, 5, tzinfo=TR))[1]
        self.assertNotIn('d-alt', html)
        self.assertNotIn('Alacak', html.split('</section>')[0])
        item['baslik'] = 'ADALET BAKANLIĞI - 2026 Yılı Açıktan İcra Müdür Alım İlanı'
        html = detail_page(item, simdi=datetime(2026, 10, 5, tzinfo=TR))[1]
        self.assertNotIn('d-alt', html)  # alt başlık kaldırıldı (sade sayfa)

    def test_google_is_ilani_yapisal_verisi(self):
        import json, re
        item = {'baslik': 'ADALET BAKANLIĞI - 150 İCRA MÜDÜR YARDIMCISI ALACAK.', 'kurum': 'ADALET BAKANLIĞI', 'kadro': '150 İCRA MÜDÜR YARDIMCISI ALACAK.',
                'link': 'https://kariyerkapisi.gov.tr/IlanDetay?i=11111111-1111-4111-8111-111111111111', 'son_tarih': '2026-10-20', 'ilk_gorulme': '2026-10-01T10:00:00+03:00'}
        simdi = datetime(2026, 10, 5, tzinfo=TR)
        html = detail_page(item, simdi=simdi)[1]
        veriler = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html)]
        is_ = next(v for v in veriler if v['@type'] == 'JobPosting')
        self.assertEqual(is_['hiringOrganization']['name'], 'Adalet Bakanlığı')
        self.assertEqual(is_['datePosted'], '2026-10-01')
        self.assertTrue(is_['validThrough'].startswith('2026-10-20T23:59'))
        self.assertTrue(any(v['@type'] == 'BreadcrumbList' for v in veriler))
        self.assertIn('<title>Adalet Bakanlığı', html)
        self.assertIn('Son başvuru: 20 Ekim 2026', html)
        self.assertEqual(is_['jobLocation']['address']['addressRegion'], 'Ankara')   # il yazmayan bakanlık: merkezi Ankara
        import liste_verisi as lv
        self.assertEqual([lv.merkez_il({'kurum': k}) for k in ('Tasarruf Mevduatı Sigorta Fonu', 'Devlet Arşivleri Başkanlığı', 'İnebolu Belediye Başkanlığı',
                                                              'Hacettepe Üniversitesi Rektörlüğü', 'Gençlik ve Spor İl Müdürlüğü')],
                         ['İstanbul', 'Ankara', 'Kastamonu', '', ''])
        # il bilinince addressRegion + addressLocality; çok illi ilanda il başına bir yer
        def yer(kayit):
            h = detail_page(item, simdi=simdi, kayit=kayit)[1]
            return next(v for v in (json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h)) if v['@type'] == 'JobPosting')['jobLocation']
        self.assertEqual(yer({'il': 'İzmir'})['address']['addressRegion'], 'İzmir')
        self.assertEqual(yer({'il': 'İzmir'})['address']['addressLocality'], 'İzmir')
        self.assertEqual([y['address']['addressRegion'] for y in yer({'il': 'Birden çok il', 'iller': ['Ankara', 'Bursa']})], ['Ankara', 'Bursa'])
        # süresi dolmuş ilan ve başka kaynaktaki kopya Google İş İlanları'na girmez; kopya esas kayda kanonik bağlanır
        self.assertNotIn('JobPosting', detail_page(item, simdi=datetime(2026, 10, 21, tzinfo=TR))[1])
        kopya = detail_page(item, simdi=simdi, kopya={'rol': 'ikincil', 'birincil': 'esas-kayit'})[1]
        self.assertNotIn('JobPosting', kopya)
        self.assertIn('rel="canonical" href="https://kpsstercihi.com/ilan/esas-kayit/"', kopya)

    def test_bot_ilanlari(self):
        simdi = datetime(2026, 5, 10, 12, 0, tzinfo=TR)
        kk = 'https://kariyerkapisi.gov.tr/IlanDetay?i=11111111-1111-4111-8111-111111111111'
        ilanlar = [
            {'id': 'b', 'link': kk, 'baslik': 'Zabıta Memuru', 'kurum': 'İzmir Belediyesi', 'kaynak_kimlikleri': ['z', 'b', 'a'],
             'son_tarih': '2026-05-10', 'ozet': 'KPSS İLE', 'iller': ['İzmir'], 'kpss': 'kpss'},
            {'id': 'gecti', 'link': kk, 'son_tarih': '2026-05-09'},
            {'id': 'gecti2', 'link': kk, 'son_tarih': '2099-01-01', 'son_zaman': '2026-05-10T11:00:00+03:00'},
            {'id': 'tarihsiz', 'link': 'https://ornek.example/x', 'baslik': 'I' * 3000},
        ]
        cikti = bot_ilanlari(ilanlar, simdi)['ilanlar']
        self.assertEqual([i['id'] for i in cikti], ['b', 'tarihsiz'])
        self.assertEqual(cikti[0]['kimlikler'], ['a', 'b', 'z'])
        self.assertTrue(cikti[0]['sayfa'].endswith('/ilan/11111111-1111-4111-8111-111111111111/'))
        self.assertEqual(cikti[0]['iller'], ['İzmir'])
        self.assertIn('zabıta memuru', cikti[0]['metin'])
        self.assertEqual(cikti[1]['sayfa'], 'https://ornek.example/x')
        self.assertEqual(len(cikti[1]['metin']), 1500)

    def test_bot_ilanlari_en_az_puan(self):
        simdi = datetime(2026, 5, 10, 12, 0, tzinfo=TR)
        def kayit(kadrolar):
            i = {'id': 'x', 'link': 'https://ornek.example/x', 'baslik': 'A', 'kpss': 'kpss'}
            if kadrolar is not None:
                i['yz_kadrolar'] = kadrolar
            return bot_ilanlari([i], simdi)['ilanlar'][0]
        self.assertEqual(kayit([{'en_dusuk_puan': 72.5}, {'en_dusuk_puan': 60}])['en_az_puan'], 60)
        self.assertEqual(kayit([{'en_dusuk_puan': 72.5}, {'en_dusuk_puan': 60}])['kpss'], 'kpss')
        self.assertIsNone(kayit([{'en_dusuk_puan': 72.5}, {'en_dusuk_puan': None}])['en_az_puan'])
        self.assertIsNone(kayit([{'en_dusuk_puan': 72.5}, {'unvan': 'x'}])['en_az_puan'])
        self.assertIsNone(kayit([{'en_dusuk_puan': 170}])['en_az_puan'])
        self.assertIsNone(kayit([{'en_dusuk_puan': '70'}])['en_az_puan'])
        self.assertIsNone(kayit([])['en_az_puan'])
        self.assertIsNone(kayit(None)['en_az_puan'])


class TemaBetigiTests(unittest.TestCase):
    def test_tema_kurali_isaretleri(self):
        from site_uret import TEMA_BETIGI
        for isaret in ('kit-theme', 'prefers-color-scheme: dark', 'getHours()', 'h>=20||h<7', 'kitKoyu', 'kitOto', 'kitTemaUygula', 'setInterval', '"change"', '#0D0E0C', '#F6F6F1'):
            self.assertIn(isaret, TEMA_BETIGI)
        self.assertNotIn('removeItem', TEMA_BETIGI)   # elle seçilen renk teması gece/gündüz değişince silinmez

    def test_tema_betigi_statik_sayfalarla_ayni(self):
        import os
        from site_uret import TEMA_BETIGI
        kok = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs')
        for yol in ('index.html', '404.html', os.path.join('puanlar', 'index.html')):
            with open(os.path.join(kok, yol), encoding='utf-8') as f:
                self.assertIn(TEMA_BETIGI, f.read(), yol)


class KosulTemizTests(unittest.TestCase):
    def test_karisik_gizlenir_maddeler_alt_alta(self):
        import site_uret
        self.assertEqual(site_uret._kosul_temiz('Ünvan Başvuru Cinsiyet Adet Aranan Nitelikler Kodu Ofis 1 BÜRO PERSONELİ BP01 - 4birinden mezun olmak.'), '')
        t = site_uret._kosul_temiz('6) Tüm unvanlar için en az 60 puan. a) Lisans için KPSSP3. b) Ön lisans için KPSSP93.')
        self.assertEqual(site_uret._kosul_html(t), 'Tüm unvanlar için en az 60 puan.<br>a) Lisans için KPSSP3.<br>b) Ön lisans için KPSSP93.')

class BasBilgiTest(unittest.TestCase):
    def test_uzun_baslikta_once_marka_atilir(self):
        b = 'A' * 50 + ' Personel Alımı 2026 | KPSS Tercihi'
        self.assertEqual(site_uret.kisa_baslik(b), 'A' * 50 + ' Personel')

    def test_ilan_basliginda_meslek_dusmez(self):
        for kurum, manset, beklenen in (
            ('İstanbul Elektrik Tramvay ve Tünel İşletmeleri Genel Müdürlüğü (İETT)', 'Mühendis (Makine), Mühendis (Elektronik) +10', 'İETT Mühendis (Makine), Mühendis (Elektronik) +10 Alımı 2026'),
            ('Bankacılık Düzenleme ve Denetleme Kurumu Başkanlığı', 'Kıdemli Yazılım Geliştirme Uzmanı, Ağ Güvenlik Uzmanı +3', 'Kıdemli Yazılım Geliştirme Uzmanı Alımı'),
            ('Milli Savunma Bakanlığı', 'Türk Silahlı Kuvvetlerine En Az Dört Yıl Süreli Fakülte veya Yüksekokul Mezunlarından 2026 Yılı Muvazzaf Subay', 'TSK Muvazzaf Subay'),
        ):
            b = site_uret._ilan_basligi(kurum, manset, ' 2026')
            self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)
            self.assertIn(beklenen, b)
        self.assertEqual(site_uret._ilan_basligi('Posof Belediye Başkanlığı', '1 Teknisyen', ' 2026'), 'Posof Belediye Başkanlığı 1 Teknisyen Alımı 2026')

    def test_kisa_baslik_degismez(self):
        self.assertEqual(site_uret.kisa_baslik('Kısa | KPSS Tercihi'), 'Kısa | KPSS Tercihi')

    def test_aciklama_sozcukte_kesilir(self):
        k = site_uret.kisa_aciklama('kelime ' * 40)
        self.assertLessEqual(len(k), site_uret.ACIKLAMA_SINIRI)
        self.assertTrue(k.endswith('kelime…'))

    def test_gorselsiz_sayfaya_varsayilan_eklenir(self):
        self.assertIn('og:image', site_uret.varsayilan_gorsel(''))
        self.assertEqual(site_uret.varsayilan_gorsel('<meta property="og:image" content="x">'), '')


if __name__ == '__main__':
    unittest.main()


class CsbSatirlariAyriTesti(unittest.TestCase):
    def test_ayni_unvanli_satirlar_birlesmez(self):
        item = {'kadro': '23 Zabıta Memuru', 'sartlar': [
            {'kadro': 'Zabıta Memuru · 18 kadro', 'metin': 'KPSS P3 puan türünden en az 65 puan. Lisans mezunu.'},
            {'kadro': 'Zabıta Memuru · 5 kadro', 'metin': 'KPSS P3 puan türünden en az 65 puan. Veteriner mezunu.'}]}
        import site_uret
        html_ = site_uret._kadro_tablosu(item)
        self.assertIn('>18<', html_)
        self.assertIn('>5<', html_)
        self.assertNotIn('>23<', html_)
        self.assertIn('Veteriner mezunu', html_)
