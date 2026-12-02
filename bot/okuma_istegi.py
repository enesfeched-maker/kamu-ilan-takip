"""Claude okuma rutinini uyandıran istek dosyası (2 Aralık 2026).

Kullanıcı: "ilan gelirse Claude uyansın; 2 saatte bir çalışması çok token yiyor ve işe yaramıyor." Rutin artık saatle
değil olayla çalışır: veri_kaydet her taramada bu modülle isteği hesaplar; okunacak YENİ bir ilan varsa
denetim/okuma-istegi.json'u main'e yazar. Bu yolu değiştiren push, claude.ai rutininin GitHub olay tetiğini çalıştırır
(push.paths_changed). Okumalar main'e döndüğünde liste küçülür; dosyaya dokunulmaz, rutin boşuna uyanmaz.
Bir ilan rutin okuyamadan kalırsa Telegram yine en çok yz_isle.EN_COK_BEKLEME bekler, sonra botun verisiyle gider."""
from datetime import datetime

ISTEK = 'denetim/okuma-istegi.json'


def istek_guncelle(state, veri, eski, simdi=None):
    """Okunması gereken (yeni ya da içeriği değişmiş) ilanların 'kimlik|imza' listesi.

    Yalnız daha önce istenmemiş bir belirteç çıktığında yeni istek (sözlük) döner; liste küçüldüğünde ya da aynı
    kaldığında None. Kariyer Kapısı ayrıntısı henüz inmemiş kayıt istenmez (Claude okuyamaz); ayrıntı inince imzası
    değişir ve o zaman istenir."""
    import yz_isle
    from site_uret import TR
    from yayin_tamlik import kk_ayrinti_bekliyor
    from yz_denetim import imza
    simdi = (simdi or datetime.now(TR)).astimezone(TR)
    adaylar = yz_isle.adaylar(state.get('ilanlar') or [], set(state.get('telegram_bekleyen') or []), veri or {}, simdi)
    belirtecler = sorted({f"{i['id']}|{imza(i)}" for i in adaylar if not kk_ayrinti_bekliyor(i)})
    yeni = sorted(set(belirtecler) - set((eski or {}).get('bekleyen') or []))
    if not yeni:
        return None
    return {'zaman': simdi.isoformat(timespec='seconds'), 'yeni': yeni, 'bekleyen': belirtecler}
