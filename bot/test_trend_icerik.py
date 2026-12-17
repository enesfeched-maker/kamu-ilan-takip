import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import trend_icerik as ti

SIMDI = datetime(2099, 3, 10, 15, 30, tzinfo=timezone(timedelta(hours=3)))
ILAN = {'id': 'ogm', 'kurum': 'ORMAN GENEL MÜDÜRLÜĞÜ', 'baslik': '76 güvenlik görevlisi', 'kadro': 'Toplam 76 kişi', 'son_tarih': '2099-03-19',
        'yz_kadrolar': [{'unvan': 'Güvenlik Görevlisi', 'adet': 76, 'en_dusuk_puan': 60, 'kosullar': ['Silahlı özel güvenlik kimlik kartı']}], '_not': 'gizli 999'}
ADAY = {'konu': 'kurum:orman', 'ad': 'Orman Genel Müdürlüğü', 'sayfa': None, 'veri': '1 açık ilan', 'ilanlar': ['ogm'],
        'sorgular': ['ogm personel alımı'], 'isaretler': {'rakip': 'A, B'}}
SAYFA = ('<head><title>x</title></head><body><main id="icerik"><article><section><h2>Açık ilanlar</h2><h3>Son başvuru ne zaman?</h3>'
         '<p>Son gün 19 Mart 2099.</p><script>var a=5</script></section></article></main></body>')


def istek(**k):
    return dict(ti.istek_kur(ADAY, [ILAN], SIMDI, lambda yol: SAYFA), **k)


def cikti(**k):
    s = {'soru': 'OGM kaç güvenlik görevlisi alacak?', 'cevap': 'Orman Genel Müdürlüğü 76 güvenlik görevlisi alıyor.', 'kaynak': 'ogm', 'alinti': 'kadro: Toplam 76 kişi'}
    s.update({a: k.pop(a) for a in list(k) if a in s})
    return {'konu': 'kurum:orman', 'neden': 'ogm personel alımı araması', 'bitis': '2099-03-19', 'sorular': [s], **k}


class Istek(unittest.TestCase):
    def test_kanit_sayfa_metni_ve_ilan_kaydidir(self):
        i = istek()
        self.assertEqual(i['sayfa'], 'kurum/orman-genel-mudurlugu/')
        self.assertEqual(i['mevcut_sorular'], ['Son başvuru ne zaman?'])
        self.assertIn('Son gün 19 Mart 2099.', i['kaynaklar'][i['sayfa']])
        self.assertNotIn('var a', i['kaynaklar'][i['sayfa']])
        self.assertIn('en_dusuk_puan: 60', i['kaynaklar']['ogm'])
        self.assertNotIn('999', i['kaynaklar']['ogm'])
        json.dumps(i, ensure_ascii=False)

    def test_sayfasi_olmayan_ya_da_dizine_kapali_konuya_istek_kurulmaz(self):
        def yok(yol):
            raise OSError('404')
        self.assertIsNone(ti.istek_kur(ADAY, [ILAN], SIMDI, yok))
        self.assertIsNone(ti.istek_kur(ADAY, [ILAN], SIMDI, lambda y: '<meta name="robots" content="noindex,follow">' + SAYFA))
        self.assertIsNone(ti.istek_kur(dict(ADAY, konu='tercih:robot', sayfa='puanlar/'), [], SIMDI, lambda y: SAYFA))
        self.assertIsNone(ti.istek_kur(dict(ADAY, konu='unvan:infaz koruma memuru'), [ILAN], SIMDI, lambda y: SAYFA))

    def test_tercih_konusunda_kadro_sayfasi_da_kaynaktir(self):
        with mock.patch.object(ti, 'kadro_sayfasi', return_value='kpss-2099-1-merkezi-atama/'):
            aday = dict(ADAY, konu='tercih:zaman', sayfa='rehber/kpss-tercih/', ilanlar=[])
            self.assertEqual(list(ti.istek_kur(aday, [], SIMDI, lambda y: SAYFA)['kaynaklar']), ['rehber/kpss-tercih/', 'kpss-2099-1-merkezi-atama/'])
            self.assertEqual(ti.istek_kur(dict(aday, konu='tercih:kilavuz'), [], SIMDI, lambda y: SAYFA)['sayfa'], 'kpss-2099-1-merkezi-atama/')

    def test_meslek_adresleri_sitede_var(self):
        from meslek_sayfalari import MESLEKLER
        from trend_tara import UNVANLAR
        self.assertLessEqual(set(ti.MESLEK.values()), {m[0] for m in MESLEKLER})
        self.assertLessEqual(set(ti.MESLEK), {u[0] for u in UNVANLAR})


class Denetim(unittest.TestCase):
    def hata(self, **k):
        kayit, h = ti.denetle(cikti(**k), istek(), SIMDI)
        self.assertIsNone(kayit)
        return ' '.join(h)

    def test_dogru_metin_gecer(self):
        kayit, h = ti.denetle(cikti(), istek(), SIMDI)
        self.assertEqual(h, [])
        self.assertEqual((kayit['sayfa'], kayit['bitis'], len(kayit['sorular'])), ('kurum/orman-genel-mudurlugu/', '2099-03-19', 1))

    def test_alintida_olmayan_sayi_gecmez(self):
        self.assertIn('80', self.hata(cevap='Orman Genel Müdürlüğü 80 güvenlik görevlisi alıyor.'))
        self.assertIn('60', self.hata(cevap='Orman Genel Müdürlüğü 76 kişi için 60 puan istiyor.'))   # kaynakta var, alıntıda yok

    def test_uydurma_alinti_gecmez(self):
        self.assertIn('birebir', self.hata(alinti='kadro: Toplam 77 kişi'))
        self.assertIn('kaynak', self.hata(kaynak='baska-ilan'))

    def test_yasak_soz_baglanti_ve_html_gecmez(self):
        for s in ('Müjde: 76 güvenlik görevlisi alınacak, başvurular açık.', '76 kişi alınacak, ayrıntı https://ornek.com adresinde.',
                  '76 kişi alınacak <b>başvuru açık</b> görünüyor.', '76 kişi alınacak, başvurunu hemen tamamla.', '76 kişi alınacak, başvurular açık 🔥 durumda.'):
            self.assertIn('yazılamaz', self.hata(cevap=s), s)

    def test_sayfada_olan_soru_ve_bicim_hatasi_gecmez(self):
        self.assertIn('zaten var', self.hata(soru='Son başvuru ne zaman olacak?'.replace(' olacak', '')))
        self.assertIn('soru işareti', self.hata(soru='OGM güvenlik görevlisi alımı'))
        self.assertIn('konu', self.hata(konu='kurum:baska'))
        self.assertIn('geçmişte', self.hata(bitis='2099-03-01'))
        self.assertIn('En çok', self.hata(sorular=cikti()['sorular'] * 4))
        self.assertTrue(ti.denetle([], istek(), SIMDI)[1])

    def test_bos_liste_gecerli_bitis_sinirli(self):
        kayit, h = ti.denetle(cikti(sorular=[], bitis=None), istek(), SIMDI)
        self.assertEqual((h, kayit['bitis']), ([], '2099-04-09'))
        self.assertEqual(ti.denetle(cikti(bitis='2199-01-01'), istek(), SIMDI)[0]['bitis'], '2099-05-09')

    def test_binlik_nokta_ve_tarih_sayilari(self):
        self.assertEqual(ti.sayilar('3.778 kişi, 82,5 puan, 2099-03-09'), {'3778', '82,5', '2099', '3', '9'})


class Onay(unittest.TestCase):
    def kayit(self, n, sorular=True):
        return {'istek': str(n), 'konu': f'k{n}', 'sorular': [1] if sorular else [], 'bitis': '2099-03-20', 'sayfa': 'x/'}

    def test_ilk_uc_metin_onay_bekler_sonrakiler_yayinlanir(self):
        liste = []
        for n in range(3):
            liste = ti.ekle(liste, self.kayit(n))
            self.assertEqual(liste[-1]['durum'], 'taslak')
            self.assertEqual(ti.gecerli(liste[-1:], SIMDI), [])
            ti.karar_ver(liste, 'yayinla')
        self.assertEqual(ti.ekle(liste, self.kayit(9))[-1]['durum'], 'yayinda')
        self.assertEqual(ti.ekle(liste, self.kayit(9, sorular=False))[-1]['durum'], 'atlandi')
        self.assertEqual(len(ti.ekle(liste, self.kayit(2))), 3)   # aynı istek iki kez eklenmez

    def test_silinen_metin_onay_sayilmaz_yayindaki_de_kaldirilabilir(self):
        liste = ti.ekle([], self.kayit(1))
        self.assertEqual(ti.karar_ver(liste, 'sil')['durum'], 'silindi')
        self.assertIsNone(ti.karar_ver(liste, 'yayinla'))
        liste = ti.ekle(liste, self.kayit(2))
        self.assertEqual(liste[-1]['durum'], 'taslak')
        ti.karar_ver(liste, 'yayinla')
        self.assertIsNone(ti.karar_ver(liste, 'sil'))
        self.assertEqual(ti.karar_ver(liste, 'sil', 'k2')['durum'], 'silindi')

    def test_suresi_dolan_metin_duser(self):
        k = dict(self.kayit(1), durum='yayinda')
        self.assertEqual(len(ti.gecerli([k], SIMDI)), 1)
        self.assertEqual(ti.gecerli([k], SIMDI + timedelta(days=11)), [])


class Site(unittest.TestCase):
    SORU = [{'soru': 'OGM kaç kişi alacak?', 'cevap': '76 kişi <alınacak> & "kadro".'}]

    def sema(self, h):
        return [json.loads(x) for x in re.findall(r'(?s)<script type="application/ld\+json">(.*?)</script>', h)]

    def test_kisa_cevap_bolumu_yoksa_acilir(self):
        h = ti.sayfaya_koy(SAYFA, self.SORU)
        self.assertIn('<h2>Kısa cevaplar</h2><!--trend--><h3>OGM kaç kişi alacak?</h3><p>76 kişi &lt;alınacak&gt; &amp; &quot;kadro&quot;.</p>', h)
        self.assertLess(h.index('trend'), h.index('</article></main>'))
        self.assertEqual(self.sema(h)[0]['mainEntity'][0]['acceptedAnswer']['text'], self.SORU[0]['cevap'])
        self.assertEqual(ti.sayfaya_koy(h, self.SORU), h)

    def test_var_olan_bolumun_basina_girer_tek_faq_kalir(self):
        import puan_sayfalari as ps
        h = ti.sayfaya_koy('<main>' + ps._soru_bolumu([('Eski soru burada mı?', 'Evet.')]) + '</main>', self.SORU)
        self.assertEqual(h.count('Kısa cevaplar'), 1)
        self.assertLess(h.index('OGM kaç'), h.index('<h3>Eski soru'))
        self.assertEqual([s['name'] for s in self.sema(h)[0]['mainEntity']], ['OGM kaç kişi alacak?', 'Eski soru burada mı?'])
        self.assertEqual(len(self.sema(h)), 1)

    def test_rehber_sayfasindaki_sema_bozulmaz(self):
        import rehberler
        r = next(r for r in rehberler.REHBERLER if r[0] == 'kpss-tercih')
        _, html = rehberler.sayfa(r, 'https://ornek.test/', simdi=SIMDI)
        h = ti.sayfaya_koy(html, self.SORU)
        g = self.sema(h)[0]['@graph']
        self.assertEqual([x['@type'] for x in g], ['Article', 'FAQPage'])
        self.assertEqual(g[1]['mainEntity'][0]['name'], 'OGM kaç kişi alacak?')
        self.assertEqual(h.count('<h2>Kısa cevaplar</h2>'), 1)

    def test_sayfada_olan_soru_yeniden_eklenmez(self):
        self.assertEqual(ti.sayfaya_koy(SAYFA, [{'soru': 'Son başvuru ne zaman?', 'cevap': 'x'}]), SAYFA)

    def test_yalniz_yayindaki_metin_uretilmis_sayfaya_girer(self):
        with tempfile.TemporaryDirectory() as k:
            docs, veri = Path(k) / 'docs', Path(k) / 'icerik.json'
            for yol in ('kurum/a', 'kurum/b', 'puanlar'):
                (docs / yol).mkdir(parents=True)
                (docs / yol / 'index.html').write_text(SAYFA, encoding='utf-8')
            ortak = {'tarih': '2099-03-10', 'bitis': '2099-03-20', 'sorular': self.SORU}
            veri.write_text(json.dumps({'kayitlar': [dict(ortak, sayfa=s, durum=d) for s, d in
                            (('kurum/a/', 'yayinda'), ('kurum/b/', 'taslak'), ('puanlar/', 'yayinda'), ('kurum/yok/', 'yayinda'))]}), encoding='utf-8')
            self.assertEqual(ti.isle(docs, SIMDI, veri), {'kurum/a/': '2099-03-10'})
            self.assertEqual((docs / 'puanlar/index.html').read_text(encoding='utf-8'), SAYFA)
            self.assertEqual(ti.isle(docs, SIMDI, Path(k) / 'olmayan.json'), {})


if __name__ == '__main__':
    unittest.main()
