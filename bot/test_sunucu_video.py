import json
import unittest
from pathlib import Path
from unittest import mock

import sosyal_yayinla as y
import sunucu_video as sv

KOK = Path(__file__).resolve().parent.parent


class SunucuVideoTest(unittest.TestCase):
    KEL = [[0.0, 0.4, 'Sınav'], [0.4, 0.6, 'yok,'], [1.0, 1.3, 'Bir'], [1.3, 1.5, 'iş'], [1.5, 1.8, 'yeri,'], [2.0, 2.2, 'bir'], [2.2, 2.6, 'meslek.'],
           [3.0, 3.4, "İŞKUR'un"]]

    def test_ifadenin_ani(self):
        self.assertEqual(sv.an(self.KEL, 'Bir iş yeri'), 1.0)
        self.assertEqual(sv.an(self.KEL, 'bir meslek'), 2.0)
        self.assertEqual(sv.an(self.KEL, 'işkur'), 3.0)
        with self.assertRaises(SystemExit):   # seste geçmeyen kart yanlış ana konmaz
            sv.an(self.KEL, 'mülakat')

    def test_sunuculu_videolar_yapay_zeka_etiketli(self):
        sira = json.loads((KOK / 'sosyal/ozel/sira.json').read_text(encoding='utf-8'))
        tanimlar = [o['tanim'] for o in sira if Path(o['tanim']).name.startswith('sunucu-')]
        self.assertTrue(tanimlar)
        for yol in tanimlar:
            d = json.loads((KOK / yol).read_text(encoding='utf-8'))
            self.assertIs(d.get('yapay_zeka'), True, yol)
            self.assertIn('yapay zekâ', d['aciklama'], yol)
            self.assertTrue((KOK / d['video']).is_file(), yol)
            self.assertLessEqual(len(d['baslik']), 100)
            self.assertLessEqual(len(d['aciklama']), 2200)

    def sorgu(self, metin, servis):
        gelen = []

        def sahte(s, anahtar):
            gelen.append(s)
            return {'createPost': {'post': {'id': 'g', 'status': 'sending'}}}
        with mock.patch.object(y, '_buffer', side_effect=sahte), mock.patch.object(y, 'buffer_kanal', return_value='k'):
            y.buffer_paylas(metin, 'a', 'https://ornek/reel.mp4', servis, bekle=0)
        return gelen[0]

    def test_buffer_yapay_zeka_etiketi(self):
        yz = {'aciklama': 'A', 'yapay_zeka': True}
        self.assertIn('metadata: { tiktok: { isAiGenerated: true } }', self.sorgu(yz, 'tiktok'))
        self.assertIn('metadata: { instagram: { type: reel shouldShareToFeed: true isAiGenerated: true } }', self.sorgu(yz, 'instagram'))
        for servis in ('tiktok', 'instagram'):
            self.assertNotIn('isAiGenerated', self.sorgu({'aciklama': 'A'}, servis))

    def test_youtube_yapay_icerik_beyani(self):
        for etiket in (True, False):
            govdeler = []

            def sahte(url, json_veri=None, ham=False, **kw):
                if 'oauth2' in url:
                    return {'access_token': 'e'}
                if ham:
                    govdeler.append(json_veri)
                    return mock.Mock(headers={'Location': 'https://yukle'}), b''
                return {'id': 'v'}
            with mock.patch.object(y, '_istek', side_effect=sahte), mock.patch.object(y, '_yorum_yaz', return_value=None), \
                    mock.patch.dict('os.environ', {'YT_KANAL': ''}):
                y.youtube(Path(__file__), {'baslik': 'B', 'aciklama': 'A', 'yapay_zeka': etiket}, ortam=('a', 'b', 'c'))
            self.assertEqual(govdeler[0]['status'].get('containsSyntheticMedia', False), etiket)


if __name__ == '__main__':
    unittest.main()
