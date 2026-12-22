import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import trend_denetci as td
import trend_icerik as ti

SIMDI = datetime(2099, 3, 10, 15, 30, tzinfo=timezone(timedelta(hours=3)))
ILAN = {'id': 'ogm', 'kurum': 'ORMAN GENEL MÜDÜRLÜĞÜ', 'baslik': '76 güvenlik görevlisi', 'kadro': 'Toplam 76 kişi', 'son_tarih': '2099-03-19'}
SAYFA = '<main><h3>Son başvuru ne zaman?</h3><p>Son gün 19 Mart 2099.</p></main>'
IYI = {'soru': 'OGM kaç güvenlik görevlisi alacak?', 'cevap': 'Orman Genel Müdürlüğü 76 güvenlik görevlisi alıyor.', 'kaynak': 'ogm', 'alinti': 'kadro: Toplam 76 kişi'}
KOTU = {'soru': 'Güvenlik görevlisi alımı son gün ne zaman?', 'cevap': 'Başvuruların son günü 19 Mart 2099 olarak açıklandı.',
        'kaynak': 'kurum/ogm/', 'alinti': 'Son gün 19 Mart 2099.'}


def kayit(n='1', durum='taslak', bitis='2099-03-19', sorular=(IYI, KOTU)):
    return {'istek': n, 'konu': 'kurum:orman', 'ad': 'OGM', 'sayfa': 'kurum/ogm/', 'bitis': bitis, 'neden': 'arama', 'tarih': '2099-03-10',
            'sorular': [dict(s) for s in sorular], 'durum': durum}


def karar(*k, n='1', **ek):
    return {'kararlar': [{'istek': n, 'sorular': [{'soru': s['soru'], 'neden': 'kontrol edildi', **c} for s, c in zip((IYI, KOTU), k)], **ek}]}


class Istek(unittest.TestCase):
    def test_yalniz_suresi_dolmamis_taslak_guncel_kaynakla_gider(self):
        i = td.istek_hazirla([kayit(), kayit('2', 'yayinda'), kayit('3', bitis='2099-03-01')], [ILAN], SIMDI, lambda y: SAYFA)
        self.assertEqual([m['istek'] for m in i['metinler']], ['1'])
        self.assertEqual(set(i['metinler'][0]['kaynaklar']), {'kurum/ogm/', 'ogm'})
        self.assertEqual(i['metinler'][0]['mevcut_sorular'], ['Son başvuru ne zaman?'])
        self.assertIsNone(td.istek_hazirla([kayit('2', 'silindi')], [ILAN], SIMDI, lambda y: SAYFA))

    def test_kapanan_ilan_kaynak_olmaz_site_kapaliysa_metin_bekler(self):
        i = td.istek_hazirla([kayit()], [], SIMDI, lambda y: SAYFA)
        self.assertNotIn('ogm', i['metinler'][0]['kaynaklar'])

        def kapali(yol):
            raise OSError('kapalı')
        self.assertIsNone(td.istek_hazirla([kayit()], [ILAN], SIMDI, kapali))


class Kaynak(unittest.TestCase):
    def test_denetci_yazarla_ayni_ilanlari_gorur(self):
        """trend_tara ile aynı yükleme: ham ilanlar.json'da elle girilen kadro ve koşullar yoktur."""
        with mock.patch('sosyal_motor.ilanlari_yukle', return_value=['ham']), \
                mock.patch('sosyal_motor.acik_ilanlar', side_effect=lambda i, z: [(i[0], z)]):
            self.assertEqual(td.guncel_ilanlar(SIMDI), [('ham', SIMDI)])


class Karar(unittest.TestCase):
    def uygula(self, k, ilanlar=(ILAN,)):
        kayitlar = [kayit()]
        return td.uygula(kayitlar, k, td.istek_hazirla(kayitlar, list(ilanlar), SIMDI, lambda y: SAYFA), SIMDI)

    def test_onaylanan_yayinlanir_silinen_duser(self):
        yeni, sonuc, h = self.uygula(karar({'karar': 'yayinla'}, {'karar': 'sil'}))
        self.assertEqual((h, sonuc), ([], [('kurum:orman', 'yayinda')]))
        self.assertEqual([s['soru'] for s in yeni[0]['sorular']], [IYI['soru']])
        self.assertEqual((yeni[0]['onay'], len(yeni[0]['denetim'])), ('denetci', 2))
        self.assertEqual(len(ti.gecerli(yeni, SIMDI)), 1)

    def test_hepsi_silinince_metin_silinir(self):
        self.assertEqual(self.uygula(karar({'karar': 'sil'}, {'karar': 'sil'}))[1], [('kurum:orman', 'silindi')])

    def test_duzeltme_de_ayni_denetimden_gecer(self):
        yeni, _, h = self.uygula(karar({'karar': 'duzelt', 'yeni_cevap': 'OGM toplam 76 güvenlik görevlisi alacak, sayı ilanda yazıyor.'}, {'karar': 'sil'}))
        self.assertEqual(h, [])
        self.assertIn('toplam 76', yeni[0]['sorular'][0]['cevap'])
        yeni, sonuc, h = self.uygula(karar({'karar': 'duzelt', 'yeni_cevap': 'Orman Genel Müdürlüğü 80 güvenlik görevlisi alıyor.'}, {'karar': 'sil'}))
        self.assertIn('80', ' '.join(h))
        self.assertEqual((yeni[0]['durum'], sonuc), ('taslak', []))

    def test_kaynagi_kapanan_metin_yayinlanamaz(self):
        yeni, _, h = self.uygula(karar({'karar': 'yayinla'}, {'karar': 'sil'}), ilanlar=())
        self.assertTrue(h)
        self.assertEqual(yeni[0]['durum'], 'taslak')

    def test_eksik_ve_bozuk_karar_gecmez(self):
        for k in (None, {}, {'kararlar': []}, karar({'karar': 'yayinla'}), karar({'karar': 'olur'}, {'karar': 'sil'}),
                  karar({'karar': 'yayinla', 'neden': ''}, {'karar': 'sil'}), karar({'karar': 'yayinla'}, {'karar': 'sil'}, n='yok')):
            yeni, sonuc, h = self.uygula(k)
            self.assertTrue(h, k)
            self.assertEqual((yeni[0]['durum'], sonuc), ('taslak', []))

    def test_karar_yalniz_taslagi_degistirir(self):
        kayitlar = [kayit()]
        istek = td.istek_hazirla(kayitlar, [ILAN], SIMDI, lambda y: SAYFA)
        yeni, sonuc, _ = td.uygula([kayit(durum='silindi')], karar({'karar': 'yayinla'}, {'karar': 'sil'}), istek, SIMDI)
        self.assertEqual((yeni[0]['durum'], sonuc), ('silindi', []))


class IsAkisi(unittest.TestCase):
    def test_zamanlanmis_paylasimlar_dalin_son_halini_alir(self):
        """Sırada bekleyen çalışma, öncekinin yazdığı paylaşım geçmişini görmeli; yoksa aynı gönderi iki kez çıkar (19 ve 20 Aralık 2026)."""
        klasor = Path(td.ti.ROOT) / '.github' / 'workflows'
        for ad in ('sosyal.yml', 'sosyal-ilan.yml', 'sosyal-ozel.yml', 'sosyal-gorsel.yml', 'sonuc-takip.yml', 'trend.yml'):
            m = (klasor / ad).read_text(encoding='utf-8')
            sayi = len(re.findall(r'uses: actions/checkout@', m))
            self.assertEqual(len(re.findall(r'uses: actions/checkout@\S+\s+with:\s+(?:#.*\s+)?ref: \$\{\{ github\.ref_name \}\}', m)), sayi, ad)


if __name__ == '__main__':
    unittest.main()
