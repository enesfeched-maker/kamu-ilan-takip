"""Yeni, içeriği değişen ve kalkan sayfaları IndexNow ile Bing'e (ChatGPT aramasının dayandığı dizin), Yandex vb. bildirir.

Ücretsizdir, hesap gerektirmez: anahtar docs/<ANAHTAR>.txt olarak sitede yayımlanır, gizli değildir.
Kullanım: python bot/indexnow.py <eski-sitemap.xml>   → yeni, değişen (lastmod) ve kalkan adresler
          python bot/indexnow.py --hepsi                → tüm site haritası (ilk kurulum)
Bu adım işi asla düşürmez.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ANAHTAR = '29cecb3e9c3e4d3a1b2029610ebb0f23'
HOST = 'kpsstercihi.com'
BASE = f'https://{HOST}/'
HARITA = Path(__file__).resolve().parents[1] / 'docs' / 'sitemap.xml'
UC = 'https://api.indexnow.org/indexnow'


def adresler(metin):
    return re.findall(r'<loc>([^<]+)</loc>', metin or '')


def tarihler(metin):
    """{adres: lastmod ya da None}"""
    sonuc = {}
    for blok in re.findall(r'<url>(.*?)</url>', metin or '', re.S):
        adres, tarih = re.search(r'<loc>([^<]+)</loc>', blok), re.search(r'<lastmod>([^<]+)</lastmod>', blok)
        if adres:
            sonuc[adres.group(1)] = tarih.group(1) if tarih else None
    return sonuc


def bildirilecek(yeni_harita, eski_harita=None):
    """eski_harita None ise hepsi; değilse yeni, lastmod'u değişen ve haritadan kalkan adresler.

    Bing, sayfa eklenince, güncellenince ve silinince bildirim ister (Webmaster Guidelines). Tarihi olmayan sayfanın
    değiştiği bilinemez, bildirilmez. Yeni ya da kalkan sayfa varsa ana sayfa ve llms.txt de değişmiştir.
    """
    if eski_harita is None:
        return adresler(yeni_harita) + [BASE + 'llms.txt']
    yeni, eski = tarihler(yeni_harita), tarihler(eski_harita)
    eklenen = [u for u in yeni if u not in eski]
    degisen = [u for u, gun in yeni.items() if u in eski and gun and gun != eski[u]]
    kalkan = [u for u in eski if u not in yeni]
    bas = [BASE, BASE + 'llms.txt'] if eklenen or kalkan else []
    return list(dict.fromkeys(bas + eklenen + degisen + kalkan))


def gonder(liste, ac=urllib.request.urlopen):
    govde = json.dumps({'host': HOST, 'key': ANAHTAR, 'keyLocation': f'{BASE}{ANAHTAR}.txt', 'urlList': liste[:10000]}).encode()
    istek = urllib.request.Request(UC, data=govde, headers={'Content-Type': 'application/json; charset=utf-8'})
    with ac(istek, timeout=30) as yanit:
        return yanit.status


def main(argv):
    try:
        yeni = HARITA.read_text(encoding='utf-8')
        if argv and argv[0] == '--hepsi':
            eski = None
        else:
            yol = Path(argv[0]) if argv else None
            if not yol or not yol.is_file() or not adresler(yol.read_text(encoding='utf-8', errors='replace')):
                print('Eski site haritası yok; IndexNow atlandı.')
                return
            eski = yol.read_text(encoding='utf-8', errors='replace')
        liste = bildirilecek(yeni, eski)
        if not liste:
            print('Yeni, değişen ya da kalkan sayfa yok; IndexNow bildirimi gerekmedi.')
            return
        print(f'IndexNow: {len(liste)} adres bildirildi (HTTP {gonder(liste)}).')
    except Exception as hata:  # noqa: BLE001 - bildirim hatası yayını durdurmaz
        print(f'IndexNow bildirilemedi ({type(hata).__name__}: {hata}); devam ediliyor.')


if __name__ == '__main__':
    main(sys.argv[1:])
