"""ÖSYM yeni yerleştirme dönemini açıkladığında taban puanlarını siteye ekler (yerelde çalışır; ÖSYM, GitHub sunucularını engeller).

    python bot/yeni_donem.py 2026-2             # duyuruları tara, PDF'leri indir, ayıkla, doğrula, docs/puanlar + sonuc_tarihleri.json yaz
    python bot/yeni_donem.py 2026-1 --deneme    # aynı işi geçici klasörde yapar, siteye yazmaz, mevcut veriyle karşılaştırır

Çıkış kodu: 0 = yazıldı (ya da deneme başarılı), 3 = ÖSYM henüz açıklamadı, 1 = doğrulama tutmadı (hiçbir şey yazılmadı).
Doğrulama tutmadan hiçbir dosya değişmez: eski dönemler birebir aynı kalmalı, çözülemeyen satır olmamalı, her kadro kılavuzda
bulunmalı ve düzey düzey kontenjan/yerleşen toplamı ÖSYM'nin özet tablosuyla tutmalı."""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit

KOK = Path(__file__).resolve().parent.parent
OSYM = 'https://www.osym.gov.tr/'
LISTE = OSYM + 'SinavGrubu/Index/3'
BELGE_KONAGI = 'dokuman.osym.gov.tr'
MASAUSTU = Path.home() / 'Desktop'
HAM = MASAUSTU / 'kamu-ilan'                           # 111lisans/{kılavuz,sayısal bilgiler}/<dönem>.pdf
ARSIV = MASAUSTU / 'codex-ws' / 'KPSS_2010_2026'       # <dönem>/Kilavuz/<belge>.pdf
DUZEYLER = {'lisans': '111lisans', 'onlisans': '111önlisans', 'ortaogretim': '111ortaöğretim'}
OZET_ADI = {'lisans': 'LİSANS', 'onlisans': 'ÖN LİSANS', 'ortaogretim': 'ORTAÖĞRETİM'}
AYLAR = {'ocak': 1, 'şubat': 2, 'mart': 3, 'nisan': 4, 'mayıs': 5, 'haziran': 6, 'temmuz': 7, 'ağustos': 8, 'eylül': 9, 'ekim': 10, 'kasım': 11, 'aralık': 12}
# kılavuz sayfasındaki bağlantı metni -> arşivdeki dosya adı (nitelik_ayikla.BELGELER ile aynı adlar)
KILAVUZ = [
    (r'^genel bilgiler', 'Genel_Bilgiler.pdf'),
    (r'^tablo-1', 'TABLO_1_Ortaogretim_Mezunlarinin_Tercihleri_Arasinda_Gosterebilecegi_Kadro_ve_Pozisyonlar.pdf'),
    (r'^tablo-2', 'TABLO_2_On_Lisans_Mezunlarinin_Tercihleri_Arasinda_Gosterebilecegi_Kadro_ve_Pozisyonlar.pdf'),
    (r'^tablo-3', 'TABLO_3_Lisans_Mezunlarinin_Tercihleri_Arasinda_Gosterebilecegi_Kadro_ve_Pozisyonlar.pdf'),
    (r'^özel koşullar', 'Ozel_Kosullar.pdf'),
    (r'^ortaöğretim .*nitelik', 'Ortaogretim_Mezunlari_Icin_Nitelik_Kodlari.pdf'),
    (r'^ön ?lisans .*nitelik', 'On_Lisans_Mezunlari_Icin_Nitelik_Kodlari.pdf'),
    (r'^lisans .*nitelik', 'Lisans_Mezunlari_Icin_Nitelik_Kodlari.pdf'),
    (r'^mezun olunan ortaöğretim', 'Mezun_Olunan_Ortaogretim_Alan_Dallar.pdf'),
    (r'^mezun olunan ön ?lisans', 'Mezun_Olunan_On_Lisans_Programi.pdf'),
    (r'^mezun olunan lisans', 'Mezun_Olunan_Lisans_Programi.pdf'),
]
TABLO = {'lisans': 'TABLO_3', 'onlisans': 'TABLO_2', 'ortaogretim': 'TABLO_1'}


class Bekle(Exception):
    """ÖSYM bu belgeyi henüz yayımlamadı."""


class Hata(Exception):
    """Doğrulama tutmadı."""


def kucuk(s):
    return s.replace('I', 'ı').replace('İ', 'i').lower()


def indir(url):
    """Ham içerik. ÖSYM, tarayıcı taklidi yapan istekleri engelliyor; curl kendi adıyla kabul ediliyor."""
    r = subprocess.run(['curl.exe' if sys.platform == 'win32' else 'curl', '-sSfL', '--retry', '2', '--max-time', '180', url], capture_output=True)
    if r.returncode:
        raise Hata(f'indirilemedi: {url} ({r.stderr.decode("utf-8", "replace").strip()[:200]})')
    return r.stdout


def baglantilar(metin, taban=OSYM):
    """[(tam adres, düz metin)]"""
    return [(urljoin(taban, html.unescape(h).strip()), ' '.join(html.unescape(re.sub('<[^>]+>', ' ', m)).split()))
            for h, m in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', metin, re.S)]


def duyurular(liste_html, donem):
    """{'kilavuz': url, 'sayisal': url, 'sonuc': 'YYYY-MM-DD'} — yalnız ÖSYM'nin bu dönem için yayımladıkları."""
    yil, no = donem.split('-')
    bul = {}
    for url, metin in baglantilar(liste_html):
        if f'KPSS-{yil}/{no}' not in metin or urlsplit(url).hostname != 'www.osym.gov.tr':
            continue
        k = kucuk(metin)
        t = re.match(r'(\d{1,2}) (\w+) (20\d\d) ', k)
        if 'tercih kılavuzu' in k and 'yerleştirme yapmak' in k:
            bul.setdefault('kilavuz', url)
        elif 'sayısal bilgiler' in k and 'yerleştirme sonuç' in k:
            bul.setdefault('sayisal', url)
        elif 'yerleştirme sonuçları açıklandı' in k and t and t.group(2) in AYLAR:
            bul.setdefault('sonuc', f'{t.group(3)}-{AYLAR[t.group(2)]:02d}-{int(t.group(1)):02d}')
    return bul


def belgeler(sayfa_html):
    return [(u, m) for u, m in baglantilar(sayfa_html) if urlsplit(u).hostname == BELGE_KONAGI and m]


def kilavuz_belgeleri(sayfa_html):
    """{arşiv dosya adı: adres}; eksik belge varsa Hata."""
    sonuc = {}
    for url, metin in belgeler(sayfa_html):
        for desen, ad in KILAVUZ:
            if re.search(desen, kucuk(metin)):
                sonuc.setdefault(ad, url)
                break
    eksik = [ad for _, ad in KILAVUZ if ad not in sonuc]
    if eksik:
        raise Hata(f'kılavuz sayfasında bulunamayan belge: {eksik}')
    return sonuc


def sayisal_belgeler(sayfa_html):
    """{'ozet'|düzey: adres}"""
    sonuc = {}
    for url, metin in belgeler(sayfa_html):
        k = kucuk(metin)
        if 'en küçük ve en büyük' in k:
            for duzey, ad in OZET_ADI.items():
                if f'({kucuk(ad)})' in k:
                    sonuc.setdefault(duzey, url)
        elif 'sayısal bilgiler' in k:
            sonuc.setdefault('ozet', url)
    eksik = {'ozet', *DUZEYLER} - set(sonuc)
    if eksik:
        raise Hata(f'sayısal bilgiler sayfasında bulunamayan belge: {sorted(eksik)}')
    return sonuc


def ozet_tablosu(metin):
    """ÖSYM özet tablosu: {düzey|'toplam': (tercih yapan, kontenjan, yerleşen, boş)}"""
    satirlar = [s.strip() for s in metin.splitlines() if s.strip()]
    sonuc = {}
    for anahtar, ad in {**OZET_ADI, 'toplam': 'TOPLAM'}.items():
        if ad in satirlar:
            i = satirlar.index(ad)
            sayilar = [s.replace('.', '') for s in satirlar[i + 1:i + 5]]
            if len(sayilar) == 4 and all(s.isdigit() for s in sayilar):
                sonuc[anahtar] = tuple(int(s) for s in sayilar)
    if len(sonuc) != 4:
        raise Hata(f'özet tablosu okunamadı: {sorted(sonuc)}')
    for n in range(4):
        if sum(sonuc[d][n] for d in OZET_ADI) != sonuc['toplam'][n]:
            raise Hata('özet tablosunun toplamı tutmuyor')
    return sonuc


def pdf_yaz(url, hedef):
    veri = indir(url)
    if not veri.startswith(b'%PDF'):
        raise Hata(f'PDF değil: {url}')
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_bytes(veri)
    print(f'indirildi: {hedef.name} ({len(veri) // 1024} KB)')


def dogrula(duzey, donem, eski, yeni, ozet, yeniden=False):
    """Eski dönemler birebir aynı, yeni dönem ÖSYM toplamıyla aynı ve her kadronun nitelik kodu var."""
    for d, kayitlar in eski['donemler'].items():
        if (d != donem or yeniden) and yeni['donemler'].get(d) != kayitlar:
            raise Hata(f'{duzey} {d}: eski dönem değişti')
    kayitlar = yeni['donemler'].get(donem) or []
    kont, yer = sum(r['kontenjan'] for r in kayitlar), sum(r['yerlesen'] for r in kayitlar)
    if (kont, yer) != ozet[duzey][1:3]:
        raise Hata(f'{duzey} {donem}: kontenjan/yerleşen {kont}/{yer}, ÖSYM özeti {ozet[duzey][1]}/{ozet[duzey][2]}')
    nitsiz = [r['kod'] for r in kayitlar if 'nit' not in r]
    if nitsiz:
        raise Hata(f'{duzey} {donem}: kılavuzda bulunamayan kadro {nitsiz[:5]}')
    if len({r['kod'] for r in kayitlar}) != len(kayitlar):
        raise Hata(f'{duzey} {donem}: aynı kadro kodu iki kez')


def ayikla(ham, arsiv, docs, donem, ozet, yeniden=False):
    """docs/puanlar'ın geçici kopyasında ayıklar ve doğrular; {dosya adı: içerik} döndürür."""
    import nitelik_ayikla
    import puan_ayikla
    yazilacak = {}
    onceki = puan_ayikla.KOK, nitelik_ayikla.KOK
    with tempfile.TemporaryDirectory() as t:
        gecici = Path(t)
        (gecici / 'docs' / 'puanlar').mkdir(parents=True)
        puan_ayikla.KOK = nitelik_ayikla.KOK = gecici
        try:
            for duzey, klasor in DUZEYLER.items():
                if puan_ayikla.main([duzey, str(ham / klasor / 'sayısal bilgiler')]):
                    raise Hata(f'{duzey}: çözülemeyen puan satırı var')
                if nitelik_ayikla.main([duzey, str(ham / klasor / 'kılavuz'), str(arsiv)]):
                    raise Hata(f'{duzey}: kılavuzda bulunmayan kadro var')
                eski = json.loads((docs / 'puanlar' / f'{duzey}.json').read_text(encoding='utf-8'))
                yeni = json.loads((gecici / 'docs' / 'puanlar' / f'{duzey}.json').read_text(encoding='utf-8'))
                dogrula(duzey, donem, eski, yeni, ozet, yeniden)
                for ad in (f'{duzey}.json', f'{duzey}-bolum.json'):
                    yazilacak[ad] = (gecici / 'docs' / 'puanlar' / ad).read_bytes()
        finally:
            puan_ayikla.KOK, nitelik_ayikla.KOK = onceki
    return yazilacak


def sonuc_kaydi(donem, sonuc, ozet, kaynak):
    """sonuc_tarihleri.json satırı; tercih günleri rehberlerdeki ÖSYM takviminden gelir."""
    import rehberler
    ad = 'KPSS-' + donem.replace('-', '/')
    takvim = next((d for d in rehberler.TERCIH_DONEMLERI if d[0] == ad), None)
    if not takvim:
        raise Hata(f'{ad} rehberler.TERCIH_DONEMLERI içinde yok; tercih tarihlerini ÖSYM takviminden ekle')
    if not takvim[2] < takvim[3] < sonuc:
        raise Hata(f'tarih sırası bozuk: {takvim[2]} {takvim[3]} {sonuc}')
    _, kont, yer, _ = ozet['toplam']
    return {'donem': ad, 'bas': takvim[2], 'son': takvim[3], 'sonuc': sonuc, 'tercih': ozet['toplam'][0], 'kontenjan': kont, 'yerlesen': yer, 'kaynak': kaynak}


def calistir(donem, deneme=False, docs=None, tarih_dosyasi=None):
    docs = docs or KOK / 'docs'
    tarih_dosyasi = tarih_dosyasi or KOK / 'bot' / 'sonuc_tarihleri.json'
    d = duyurular(indir(LISTE).decode('utf-8', 'replace'), donem)
    print('ÖSYM duyuruları:', d or 'yok')
    eksik = {'kilavuz', 'sayisal', 'sonuc'} - set(d)
    if eksik:
        raise Bekle(f'henüz yayımlanmadı: {sorted(eksik)}')
    import puan_ayikla
    with tempfile.TemporaryDirectory() as t:
        ham, arsiv = Path(t) / 'ham', Path(t) / 'arsiv'
        for klasor in DUZEYLER.values():   # eski dönemlerin PDF'leri okunur, asılları değişmez
            for alt in ('kılavuz', 'sayısal bilgiler'):
                shutil.copytree(HAM / klasor / alt, ham / klasor / alt)
        for k in ARSIV.iterdir():
            if puan_ayikla.DONEM.match(k.name) and (k / 'Kilavuz').is_dir():
                shutil.copytree(k / 'Kilavuz', arsiv / k.name / 'Kilavuz')
        yeni_dosya = []
        for ad, url in kilavuz_belgeleri(indir(d['kilavuz']).decode('utf-8', 'replace')).items():
            pdf_yaz(url, arsiv / donem / 'Kilavuz' / ad)
            yeni_dosya.append((arsiv / donem / 'Kilavuz' / ad, ARSIV / donem / 'Kilavuz' / ad))
        sayisal = sayisal_belgeler(indir(d['sayisal']).decode('utf-8', 'replace'))
        pdf_yaz(sayisal['ozet'], Path(t) / 'ozet.pdf')
        ozet = ozet_tablosu('\n'.join(puan_ayikla.pdf_metni(Path(t) / 'ozet.pdf')))
        for duzey, klasor in DUZEYLER.items():
            pdf_yaz(sayisal[duzey], ham / klasor / 'sayısal bilgiler' / f'{donem}.pdf')
            tablo = next((arsiv / donem / 'Kilavuz').glob(TABLO[duzey] + '_*.pdf'))
            shutil.copy2(tablo, ham / klasor / 'kılavuz' / f'{donem}.pdf')
            yeni_dosya += [(ham / klasor / alt / f'{donem}.pdf', HAM / klasor / alt / f'{donem}.pdf') for alt in ('kılavuz', 'sayısal bilgiler')]
        yazilacak = ayikla(ham, arsiv, docs, donem, ozet, yeniden=deneme)
        tarihler = json.loads(tarih_dosyasi.read_text(encoding='utf-8'))
        if deneme:
            farkli = [ad for ad, veri in yazilacak.items() if json.loads(veri) != json.loads((docs / 'puanlar' / ad).read_text(encoding='utf-8'))]
            kayit = next((k for k in tarihler if k['donem'] == 'KPSS-' + donem.replace('-', '/')), None)
            print('mevcut veriyle aynı' if not farkli else f'mevcut veriden farklı dosyalar: {farkli}')
            if farkli or not kayit or (kayit['sonuc'], kayit['tercih'], kayit['kontenjan'], kayit['yerlesen']) != (d['sonuc'], *ozet['toplam'][:3]):
                raise Hata('deneme: mevcut veriyle uyuşmadı')
            return
        kayit = sonuc_kaydi(donem, d['sonuc'], ozet, sayisal['ozet'])
        for kaynak, hedef in yeni_dosya:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(kaynak, hedef)
        for ad, veri in yazilacak.items():
            (docs / 'puanlar' / ad).write_bytes(veri)
        tarihler = [k for k in tarihler if k['donem'] != kayit['donem']] + [kayit]
        tarih_dosyasi.write_text(json.dumps(tarihler, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(f'yazıldı: {donem} — {kayit["kontenjan"]} kontenjan, {kayit["yerlesen"]} yerleşen, sonuç {kayit["sonuc"]}')


def main(argv=None):
    p = argparse.ArgumentParser(description='ÖSYM yeni yerleştirme dönemini ekler')
    p.add_argument('donem')
    p.add_argument('--deneme', action='store_true', help='siteye yazmadan mevcut dönemle karşılaştır')
    a = p.parse_args(argv)
    if not re.fullmatch(r'20\d\d-[12]', a.donem):
        p.error('dönem 2026-2 biçiminde olmalı')
    try:
        calistir(a.donem, a.deneme)
    except Bekle as e:
        print(f'BEKLE: {e}')
        return 3
    except Hata as e:
        print(f'HATA: {e}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
