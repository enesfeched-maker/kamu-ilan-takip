"""Arama sonucunda cevabı gösteren başlık ve açıklamalar (23 Aralık 2026, Search Console sorgularından)."""
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meslek_sayfalari as ms
import puan_sayfalari as ps
import rehberler
import site_uret

SIMDI = datetime(2026, 12, 23, 12, tzinfo=site_uret.TR)


class TabanPuaniBasligi(unittest.TestCase):
    OZ = {'min': 72.61, 'max': 86.67}

    def test_puan_araligi_ve_duzey(self):
        b = ps.kadro_basligi('Büro Personeli', 'Önlisans', '2026-1', self.OZ, 2022, 2026)
        self.assertEqual(b, 'KPSS Büro Personeli Taban Puanları (Önlisans): 72,61–86,67')
        uzun = ps.kadro_basligi('Koruma ve Güvenlik Görevlisi', 'Önlisans', '2026-1', self.OZ, 2022, 2026)
        self.assertEqual(uzun, 'Koruma ve Güvenlik Görevlisi Taban Puanları (Önlisans): 72,61')

    def test_eski_puan_donemsiz_verilmez(self):
        b = ps.kadro_basligi('Büro Personeli', 'Önlisans', '2022-2', self.OZ, 2022, 2026, guncel=False)
        self.assertTrue('2022/2' in b or '72,61' not in b, b)

    def test_puan_yoksa_eski_bicim(self):
        b = ps.kadro_basligi('Aşçı', 'Lisans', '2026-1', {'min': None, 'max': None}, 2022, 2026)
        self.assertEqual(b, 'KPSS Aşçı Taban Puanları (Lisans) — 2022–2026')


class MeslekAramaMetni(unittest.TestCase):
    ACIK = [{'kurum': 'Niğde Bozköy Belediye Başkanlığı', 'son_tarih': '2026-12-24'}, {'kurum': 'Muğla Ula Belediye Başkanlığı', 'son_tarih': '2027-01-04'}]

    def test_acik_ilanlar_tarihiyle_sayilir(self):
        b, a = ms.arama_metni('İtfaiye Eri', self.ACIK, [], SIMDI, True)
        self.assertEqual(b, 'İtfaiye Eri Alımı 2026 Ne Zaman? Açık İlanlar, Yaş Sınırı')
        self.assertEqual(a, 'İtfaiye Eri alımı ne zaman? Şu an 2 açık ilan var; son başvuru: Muğla Ula Belediyesi (4 Ocak), Niğde Bozköy Belediyesi (24 Aralık).')

    def test_sinirlar(self):
        for ad, *_ in [(m[1],) for m in ms.MESLEKLER]:
            for acik in (self.ACIK * 1 + [{'kurum': f'Uzun Adlı {n}. Örnek Üniversitesi Rektörlüğü', 'son_tarih': '2026-12-30'} for n in range(9)], []):
                for genel in (True, False):
                    b, a = ms.arama_metni(ad, acik, [], SIMDI, genel)
                    self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)
                    self.assertLessEqual(len(a), site_uret.ACIKLAMA_SINIRI, a)
                    self.assertEqual('Açık İlanlar' in b, bool(acik), b)


class AciklamaVeRehber(unittest.TestCase):
    def test_uzun_aciklama_tam_cumlede_biter(self):
        ilk = 'Lisans mezunları için 81 ilde açılan kadroların en düşük ve en yüksek puanları dönem dönem bu tabloda yer alır.'
        self.assertEqual(site_uret.kisa_aciklama(ilk + ' İkinci cümle ise sınırı aşacak kadar uzun tutulmuş bir devam cümlesidir ve kesilir.'), ilk)

    def test_rehber_basliklari_kesilmez(self):
        import uygulamali_rehberler as ur
        basliklar = [rehberler._baslik(r, SIMDI) for r in rehberler.REHBERLER] + [r['title'] for r in ur.icerikler()]
        for b in basliklar:
            self.assertLessEqual(len(b), site_uret.TITLE_SINIRI, b)
        for r in rehberler.REHBERLER:
            self.assertLessEqual(len(r[2]), site_uret.ACIKLAMA_SINIRI, r[0])


if __name__ == '__main__':
    unittest.main()