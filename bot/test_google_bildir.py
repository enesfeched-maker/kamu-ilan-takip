import contextlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import google_bildir as g


def harita(**ilanlar):
    return ''.join(f'<url><loc>{g.ILAN}{k}/</loc><lastmod>{v}</lastmod></url>' for k, v in ilanlar.items()) + '<url><loc>https://kpsstercihi.com/kurum/</loc></url>'


class GoogleBildir(unittest.TestCase):
    def docs(self, **sayfalar):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for k, etiketli in sayfalar.items():
            (Path(t.name) / 'ilan' / k).mkdir(parents=True)
            (Path(t.name) / 'ilan' / k / 'index.html').write_text('{"@type":"JobPosting"}' if etiketli else 'kapalı', encoding='utf-8')
        return t.name

    def test_yalniz_yeni_ya_da_degisen_is_ilanlari(self):
        d = self.docs(a=True, b=True, c=True, kapali=False)
        yeni = harita(a='2026-12-01', b='2026-12-20', c='2026-12-21', kapali='2026-12-22')
        eski = harita(a='2026-12-01', b='2026-12-02')
        self.assertEqual(g.bildirilecek(yeni, eski, d), [g.ILAN + 'c/', g.ILAN + 'b/'])
        self.assertEqual(len(g.bildirilecek(yeni, None, d)), 3)

    def test_kota_dolunca_durur(self):
        def ac(istek, timeout):
            raise urllib.error.HTTPError(istek.full_url, 429, 'kota', {}, None)
        with contextlib.redirect_stdout(io.StringIO()) as cikti:
            self.assertEqual(g.gonder(['x', 'y'], 'b', ac), 0)
        self.assertEqual(cikti.getvalue().count('429'), 1)

    def test_anahtar_yoksa_ya_da_bozuksa_isi_dusurmez(self):
        for deger in (None, '{bozuk-gizli'):
            ortam = {} if deger is None else {'GOOGLE_INDEX_ANAHTARI': deger}
            with patch.dict(os.environ, ortam), patch.object(g, 'KOK', Path(self.docs(a=True))), contextlib.redirect_stdout(io.StringIO()) as cikti:
                if deger is None:
                    os.environ.pop('GOOGLE_INDEX_ANAHTARI', None)
                (g.KOK / 'sitemap.xml').write_text(harita(a='2026-12-01'), encoding='utf-8')
                g.main(['--hepsi'])
            self.assertNotIn('gizli', cikti.getvalue())

    def test_sahiplik_adimlari(self):
        istekler = []

        def ac(istek, timeout):
            istekler.append((istek.full_url, json.loads(istek.data)))
            return io.BytesIO(json.dumps({'token': 'google123.html', 'owners': ['a', 'b']}).encode())
        self.assertEqual(g.dogrulama_dosyasi('b', ac), 'google123.html')
        self.assertEqual(g.sahip_ol('b', ac), 2)
        self.assertEqual(istekler[0], (g.DOGRULAMA + 'token', {'site': g.SITE, 'verificationMethod': 'FILE'}))
        self.assertTrue(istekler[1][0].endswith('webResource?verificationMethod=FILE'))

    def test_sahiplik_hatasi_gorunur_ama_anahtar_yazilmaz(self):
        for deger in ('', '{bozuk-gizli'):
            with patch.dict(os.environ, {'GOOGLE_INDEX_ANAHTARI': deger}), self.assertRaises(SystemExit) as c:
                g.main(['--dosya'])
            self.assertNotIn('gizli-', str(c.exception.code))
            self.assertNotIn('bozuk', str(c.exception.code))

    def test_canli_yalniz_etiketli_ilanlar(self):
        def ac(istek, timeout):
            u = istek.full_url
            return io.BytesIO((harita(a='2026-12-01', b='2026-12-20', kapali='2026-12-22') if u.endswith('sitemap.xml')
                               else 'kapalı' if 'kapali' in u else '{"@type":"JobPosting"}').encode())
        self.assertEqual(g.canli_ilanlar(ac), [g.ILAN + 'b/', g.ILAN + 'a/'])

    def test_canli_eksik_kalirsa_is_kirmizi_biter(self):
        with patch.dict(os.environ, {'GOOGLE_INDEX_ANAHTARI': '{}'}), patch.object(g, 'canli_ilanlar', return_value=['x', 'y']), \
                patch.object(g, 'belirtec_al', return_value='b'), patch.object(g, 'gonder', return_value=1), \
                contextlib.redirect_stdout(io.StringIO()) as cikti, self.assertRaises(SystemExit):
            g.main(['--canli'])
        self.assertIn('1/2', cikti.getvalue())

    def test_dogrulama_dosyasi_yerinde(self):
        """Silinirse servis hesabının sahipliği ve Google'a bildirim düşer."""
        ad = 'google2f53c9cbfc768ecb.html'
        self.assertEqual((g.KOK / ad).read_text(encoding='utf-8').strip(), 'google-site-verification: ' + ad)

    def test_imza_dogrulanir(self):
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding, rsa
        except ImportError:
            self.skipTest('cryptography kurulu değil')
        import base64
        k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        jwt = g.imzali_istek({'client_email': 'bot@ornek.test', 'private_key': pem}, 1000)
        coz = lambda s: base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
        bas, govde, imza = jwt.split('.')
        k.public_key().verify(coz(imza), f'{bas}.{govde}'.encode(), padding.PKCS1v15(), hashes.SHA256())
        self.assertEqual(json.loads(coz(govde)), {'iss': 'bot@ornek.test', 'scope': g.KAPSAM, 'aud': g.BELIRTEC, 'iat': 1000, 'exp': 4600})


if __name__ == '__main__':
    unittest.main()
