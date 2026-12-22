"""Site sahibine kişisel "bu ilana başvurabilirsin" bildirimi.

Claude okuma rutini (bot/yz_claude_talimat.md, adım 3a) yeni okuduğu ilanları, rutin isteminde yazan kişisel profile
göre değerlendirir ve uygun/belki kararlarını `isle` ile denetim/kisisel.enc'e yazar. Depo herkese açık olduğu için dosya
ŞİFRELİDİR: herkes bot/kisisel_acik.pem ile şifreleyebilir, yalnız KISISEL_ANAHTAR (GitHub sırrı) ile açılır. Profil depoda durmaz.
.github/workflows/yz-okuma-al.yml dalları birleştirirken `birlestir`, ardından `gonder` çalıştırır: gönderilmemiş
kayıtlar ntfy.sh'ta NTFY_KONU (gizli kanal adı, GitHub sırrı) kanalına telefon bildirimi olarak gider ve `gonderildi` işaretlenir.

  python bot/kisisel_bildirim.py isle yz-is/kisisel.json     # rutin: yeni kararları ekler (var olana dokunmaz)
  python bot/kisisel_bildirim.py birlestir <dal-kopyası.json> # iş akışı: daldaki kayıtları main'e katar
  python bot/kisisel_bildirim.py gonder                       # iş akışı: bekleyenleri ntfy'ye yollar
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOSYA = ROOT / 'denetim' / 'kisisel.enc'
ACIK_ANAHTAR = ROOT / 'bot' / 'kisisel_acik.pem'
BIRIKIM = ROOT / 'yz-is' / 'kisisel-birikim.json'   # aynı oturumda ikinci `isle` ilkini silmesin (yz-is depoya girmez)
ILANLAR = ROOT / 'docs' / 'ilanlar.json'
SITE = 'https://kpsstercihi.com/'
KARARLAR = {'uygun', 'belki'}
NEDEN_MAX = 400
KISI_MAX = 20
ALANLAR = ('karar', 'neden', 'kadrolar', 'id', 'kisi')


def _oku(yol, varsayilan):
    try:
        return json.loads(Path(yol).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return varsayilan


def _yaz(yol, veri):
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    Path(yol).write_text(json.dumps(veri, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')


def _dolgu():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def sifrele(veri, acik_pem):
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    anahtar = Fernet.generate_key()
    return {'v': 1, 'anahtar': base64.b64encode(load_pem_public_key(acik_pem).encrypt(anahtar, _dolgu())).decode(),
            'veri': Fernet(anahtar).encrypt(json.dumps(veri, ensure_ascii=False, sort_keys=True).encode()).decode()}


def coz(kutu, gizli_pem):
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    anahtar = load_pem_private_key(gizli_pem, None).decrypt(base64.b64decode(kutu['anahtar']), _dolgu())
    return json.loads(Fernet(anahtar).decrypt(kutu['veri'].encode()))


def _gizli():
    ham = os.environ.get('KISISEL_ANAHTAR', '').strip()
    if not ham:
        raise SystemExit('KISISEL_ANAHTAR sırrı yok; kişisel kararlar açılamadı.')
    return ham.encode()


def durum_oku(yol):
    """Şifreli dosyayı açar. Dosya yoksa boş; var ama açılamıyorsa HATA verir (boş sayılsa her bildirim yeniden giderdi)."""
    if not Path(yol).exists():
        return {}
    veri = json.loads(Path(yol).read_text(encoding='utf-8'))
    return coz(veri, _gizli()) if 'veri' in veri and 'anahtar' in veri else veri   # şifresiz: 22 Aralık 2026 öncesi dal


def durum_yaz(yol, veri):
    _yaz(yol, sifrele(veri, ACIK_ANAHTAR.read_bytes()))


def temiz_kayit(k):
    """Rutinin yazdığı tek kararı doğrular; geçersizse None."""
    if not isinstance(k, dict):
        return None
    kimlik, karar = k.get('id'), k.get('karar')
    if not isinstance(kimlik, str) or not kimlik.strip() or karar not in KARARLAR:
        return None
    neden = k.get('neden') if isinstance(k.get('neden'), str) else ''
    kadrolar = [str(x).strip() for x in (k.get('kadrolar') or []) if str(x).strip()][:8]
    kisi = k.get('kisi').strip()[:KISI_MAX] if isinstance(k.get('kisi'), str) else ''
    kayit = {'karar': karar, 'neden': neden.strip()[:NEDEN_MAX], 'kadrolar': kadrolar}
    if not kisi:   # asıl kişi: anahtar ilan kimliğinin kendisi (eski kayıtlarla uyumlu)
        return kimlik.strip(), kayit
    kayit.update(id=kimlik.strip(), kisi=kisi)
    return f'{kisi}|{kimlik.strip()}', kayit


def isle(yeni_liste, mevcut):
    """Yeni kararları ekler; zaten kayıtlı ilan (gönderilmiş ya da beklemede) değişmez → aynı ilan iki kez gelmez."""
    sonuc = dict(mevcut)
    for k in yeni_liste if isinstance(yeni_liste, list) else []:
        t = temiz_kayit(k)
        if t and t[0] not in sonuc:
            sonuc[t[0]] = t[1]
    return sonuc


def birlestir(ana, dal):
    """Daldaki kayıtları main'e katar. main'de olan kayıt (gonderildi bilgisiyle) korunur."""
    sonuc = dict(ana)
    for kimlik, kayit in (dal or {}).items():
        if kimlik not in sonuc and isinstance(kayit, dict) and kayit.get('karar') in KARARLAR:
            sonuc[kimlik] = {a: kayit[a] for a in ALANLAR if a in kayit}
    return sonuc


def _tarih(t):
    try:
        return datetime.strptime(t[:10], '%Y-%m-%d').strftime('%d.%m.%Y')
    except (TypeError, ValueError):
        return None


def sayfa(ilan):
    try:
        from ilan_baglanti import ilan_sayfasi
        return ilan_sayfasi(ilan, SITE)
    except Exception:
        return ilan.get('link') or SITE


def mesaj(kayit, ilan):
    """ntfy bildirimi: başlık, gövde ve dokununca açılacak ilan sayfası."""
    bas = '✅ Başvurabileceğin yeni ilan' if kayit['karar'] == 'uygun' else '⚠️ Başvurabilirsin, şartı kontrol et'
    govde = [s for s in (ilan.get('kurum'), ilan.get('baslik')) if s]
    if kayit.get('kadrolar'):
        govde.append('Kadro: ' + ', '.join(kayit['kadrolar']))
    son = _tarih(ilan.get('son_zaman') or ilan.get('son_tarih'))
    if son:
        govde.append('Son başvuru: ' + son)
    metin = '\n\n'.join(p for p in ('\n'.join(govde), kayit.get('neden') or '') if p)
    if kayit.get('kisi'):
        bas = f"{kayit['kisi']} için · {bas}"
    return {'title': bas, 'message': metin, 'click': sayfa(ilan)}


def kanal_adi(ham):
    """NTFY_KONU sırrı -> kanal adı. Sır elle ya da komutla girilince başına görünmez karakter (BOM), tırnak veya https://ntfy.sh/
    adresi gelebiliyor; 10–17 Aralık 2026'da bu yüzden hiçbir bildirim gitmedi. Yine geçersizse None (ad günlüğe yazılmaz)."""
    ad = re.sub(r'[\s\ufeff\u200b-\u200f\x00-\x1f"\']', '', ham or '')
    ad = re.sub(r'^(?:https?://)?(?:www\.)?ntfy\.sh/', '', ad, flags=re.I).strip('/')
    return ad if re.fullmatch(r'[-_A-Za-z0-9]{1,64}', ad) else None


def ntfy(konu, m, sunucu='https://ntfy.sh/'):
    """JSON ile yayın: Türkçe başlık HTTP başlığında bozulmasın diye başlık gövdede gider."""
    veri = json.dumps({'topic': konu, 'title': m['title'], 'message': m['message'], 'click': m['click'],
                       'actions': [{'action': 'view', 'label': m.get('dugme', 'İlanı aç'), 'url': m['click']}]}).encode()
    istek = urllib.request.Request(sunucu, data=veri, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(istek, timeout=30) as r:
        return 200 <= r.status < 300

def gonder(kayitlar, ilanlar, yolla, simdi=None):
    """Gönderilmemiş kayıtları yollar; gönderileni işaretler. Açık ilanlarda olmayan (kapanmış) kayıt gönderilmez."""
    simdi = simdi or datetime.now(timezone.utc).isoformat(timespec='seconds')
    harita = {i.get('id'): i for i in ilanlar}
    sayi = 0
    for kimlik, kayit in sorted(kayitlar.items()):
        if kayit.get('gonderildi'):
            continue
        ilan = harita.get(kayit.get('id') or kimlik)
        if ilan is None:
            continue
        try:
            gitti = yolla(mesaj(kayit, ilan))
        except Exception as e:   # bir ileti düşerse diğerleri ve işaretler kaybolmasın; sonraki çalışmada yeniden denenir
            neden = e.read().decode('utf-8', 'replace')[:200].strip() if isinstance(e, urllib.error.HTTPError) else ''
            print(f'::warning::Kişisel bildirim gönderilemedi: {type(e).__name__} {neden}')
            gitti = False
        if gitti:
            kayit['gonderildi'] = simdi
            sayi += 1
    return sayi


def main(arg):
    if not arg:
        print(__doc__)
        return 2
    if arg[0] == 'isle' and len(arg) == 2:   # rutin dosyayı açamaz; yalnız kendi kararlarını yazar, main'de birleştirilir
        mevcut = _oku(BIRIKIM, {})
        sonuc = isle(_oku(arg[1], []), mevcut)
        print(f'{len(sonuc) - len(mevcut)} yeni kişisel karar eklendi.')
        if sonuc != mevcut:
            _yaz(BIRIKIM, sonuc)
            durum_yaz(DOSYA, sonuc)
    elif arg[0] == 'birlestir' and len(arg) == 2:
        mevcut = durum_oku(DOSYA)
        sonuc = birlestir(mevcut, durum_oku(arg[1]))
        if sonuc != mevcut:   # her şifreleme farklı çıktı verir; değişmeyen durum yeniden yazılmaz
            durum_yaz(DOSYA, sonuc)
    elif arg[0] == 'gonder':
        konu = kanal_adi(os.environ.get('NTFY_KONU'))
        if not konu:
            print('::warning::NTFY_KONU yok ya da geçersiz (yalnız harf, rakam, - ve _ olmalı); kişisel bildirim gönderilmedi.')
            return 0
        mevcut = durum_oku(DOSYA)
        ilanlar = _oku(ILANLAR, {}).get('ilanlar', [])
        sayi = gonder(mevcut, ilanlar, lambda m: ntfy(konu, m))
        print(f'{sayi} kişisel bildirim gönderildi.')
        if sayi:
            durum_yaz(DOSYA, mevcut)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
