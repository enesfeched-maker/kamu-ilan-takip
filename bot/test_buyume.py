import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import buyume as b
import sosyal_ajan as sa

TR = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 28, 9, 40, tzinfo=TR)   # sabit gün; test sonucu çalıştığı güne bağlı değil


def gunler(ad, *ciftler):
    return {(SIMDI.date() - timedelta(days=g)).isoformat(): {ad: s} for g, s in ciftler}


class Okuma(unittest.TestCase):
    def test_telegram_ve_tiktok_sayisi(self):
        self.assertEqual(b.telegram_sayisi('<div class="tgme_page_extra">1 466 subscribers</div>'), 1466)
        self.assertEqual(b.telegram_sayisi('<div class="tgme_page_extra">48 members, 3 online</div>'), 48)
        self.assertIsNone(b.telegram_sayisi('<html>engel</html>'))
        self.assertEqual(b.tiktok_sayisi('{"followerCount":581,"x":1}'), 581)

    def test_okunamayan_eski_degerle_doldurulmaz(self):
        with tempfile.TemporaryDirectory() as t, mock.patch('sosyal_panel_topla.youtube', return_value={'durum': 'bekliyor'}), \
                mock.patch.dict('os.environ', {}, clear=True):
            yol = Path(t) / 'buyume.json'
            yol.write_text(json.dumps({'gunler': gunler('tiktok', (1, 580))}), encoding='utf-8')

            def sayfa(adres):
                if 'tiktok' in adres:
                    raise OSError('engel')
                return '<div class="tgme_page_extra">1 500 subscribers</div>'
            veri = b.topla(SIMDI, yol, sayfa)
            self.assertEqual(veri['gunler'][SIMDI.date().isoformat()], {'telegram': 1500, 'grup': 1500})
            self.assertEqual(veri['okunamayan'], ['youtube', 'instagram', 'tiktok'])
            self.assertEqual(json.loads(yol.read_text(encoding='utf-8')), veri)


class Artis(unittest.TestCase):
    def test_yedi_gunluk_artis(self):
        self.assertEqual(b.artis(gunler('telegram', (0, 1500), (7, 1458), (14, 1400)), 'telegram', SIMDI.date()), (1500, 42))

    def test_eksik_gunde_yedi_gune_oranlanir(self):
        self.assertEqual(b.artis(gunler('telegram', (0, 1500), (10, 1400)), 'telegram', SIMDI.date()), (1500, 70))

    def test_karsilastirma_yoksa_artis_yazilmaz(self):
        self.assertEqual(b.artis(gunler('telegram', (0, 1500), (3, 1490)), 'telegram', SIMDI.date()), (1500, None))
        self.assertEqual(b.artis(gunler('telegram', (5, 1500)), 'telegram', SIMDI.date()), (None, None))   # sayı bayat


class Rapor(unittest.TestCase):
    def test_artis_ve_uyarilar(self):
        videolar = [{'yayin': (SIMDI - timedelta(days=g)).isoformat(), 'views': str(i)}
                    for g, i in ((0, 5), (3, 40), (4, 60), (5, 900), (10, 1000), (11, 1200))]
        veri = {'gunler': gunler('telegram', (0, 1500), (7, 1490), (14, 1440)), 'okunamayan': ['instagram'],
                'video': b.video_ozeti(videolar, SIMDI)}
        m = '\n'.join(b.rapor_satirlari(SIMDI, veri))
        self.assertIn('Telegram kanalı: 1500 üye, bu hafta +10 (geçen hafta +50)', m)
        self.assertIn('ortanca 60 izlenme, 3 video (önceki hafta 1100)', m)
        self.assertIn('yarısının altında', m)
        self.assertIn('konular tekrar ediyor olabilir', m)
        self.assertIn('Instagram anahtarı çalışmıyor', m)

    def test_haftalik_rapora_eklenir(self):
        m = sa.rapor_metni([], SIMDI, buyume_=['Üye ve takipçi:', '• Telegram kanalı: 1500 üye'])
        self.assertLess(m.index('Telegram kanalı: 1500'), m.index('paylaşım (önceki hafta'))

    def test_veri_yoksa_bos(self):
        self.assertEqual(b.rapor_satirlari(SIMDI, {}), [])


if __name__ == '__main__':
    unittest.main()
