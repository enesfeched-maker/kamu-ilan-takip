"""Kaynaklar arası yinelenen ilanlar ("kopya"): aynı gerçek ilanın İŞKUR / SBB / ÇŞB / Kariyer Kapısı'ndan ayrı kayıtlar olarak gelmesi.

Derleme zamanı, saf fonksiyonlar; veriye dokunmaz. Kural: yanlış birleştirme, kaçan kopyadan kötüdür; bu yüzden
her eşleşme şu koşulların HEPSİNİ ister: farklı kaynak (resmî bağlantı sunucuları ayrık), çözülmüş aynı il,
aynı kurum çekirdeği, aynı son başvuru günü ve uyumlu kadro. Belirsiz durumda eşleştirme yapılmaz.

kopya_bul() -> {'kopya_of': {ikincil id: birincil id}, 'gruplar': {birincil id: [ikincil id, …]}}"""
import re
from datetime import date, timedelta
from urllib.parse import urlparse

import kurum_sayfasi as ks
import liste_verisi
from siniflandir import akademik_ilan, kucuk

GENEL_UNVANLAR = {'memur', 'sözleşmeli personel', 'personel', 'işçi', 'sürekli işçi', 'sözleşmeli', 'daimi işçi'}
CSB_PENCERE_GUN = 60  # ÇŞB duyuru tarihi -> eşleşen ilanın son başvurusu en çok bu kadar sonra olabilir
RUTBE = {'kariyerkapisi.gov.tr': 0, 'kamuilan.sbb.gov.tr': 0, 'yerelyonetimler.csb.gov.tr': 1, 'www.iskur.gov.tr': 2, 'iskur.gov.tr': 2}
AD_SIRASI = ['Kariyer Kapısı', 'SBB', 'ÇŞB', 'İŞKUR']


def _kaynak_listesi(item):
    """[{'ad','link'}] — kaynaklar alanı, yoksa tek kaynak (link + kaynak adı)."""
    kay = [s for s in (item.get('kaynaklar') or []) if isinstance(s, dict) and s.get('link')]
    return kay or [{'ad': item.get('kaynak') or 'Kariyer Kapısı', 'link': item.get('link') or ''}]


def _hostlar(item):
    return {urlparse(s['link']).hostname or '' for s in _kaynak_listesi(item)} - {''}


def _rutbe(item):
    return min([RUTBE.get(h, 3) for h in _hostlar(item)] or [3])


def _ad_kisalt(ad):
    return {'SBB Kamu İlan': 'SBB', 'ÇŞB Yerel Yönetimler': 'ÇŞB'}.get(ad, ad)


def _il_kendi(item):
    """Kaydın kendi bildirdiği tek il (addan/iller/yerden); çoklu, bilinmeyen ya da geçersiz il için ''."""
    il = liste_verisi.il_bul(item, None)
    return il if il and ks.kurum_anahtari(il) in ks.IL_ADI else ''


def _unvanlar(item):
    return {re.sub(r'\s*\(.*?\)', '', kucuk(ad)).strip() for _, ad in ks.kadrolar(item)} - {''}


def _toplam(item):
    return ks.kart_alanlari(item).get('toplam')


def _isci(item):
    metin = ks.kurum_anahtari(' '.join(str(item.get(a) or '') for a in ('baslik', 'kadro', 'ozet')))
    return bool(re.search(r'\bisci', metin))


def _uyumlu_kadro(a, b):
    """Kadro uyumlu mu: unvanlar kesişiyor; ya da bir taraf yalnız genel unvan ('memur') ve toplamlar eşit;
    ya da iki tarafta da unvan yok ama toplam eşit. Yalnız bir tarafta kadro bilgisi varsa doğrulanamaz -> False."""
    ua, ub = _unvanlar(a), _unvanlar(b)
    ta, tb = _toplam(a), _toplam(b)
    if ua and ub:
        if ua & ub:
            return True
        # 'Uzman' ile 'Uzman Personel' (elle düzeltilmiş kadro adı): toplamlar eşit ve biliniyorsa biri ötekinin sözcük altkümesi sayılır
        # (2 Kasım 2026: Doğu Karadeniz Kalkınma Ajansı ilanı sitede üç satır göründü).
        if ta and ta == tb and any(set(x.split()) <= set(y.split()) or set(y.split()) <= set(x.split()) for x in ua for y in ub):
            return True
        return (ua <= GENEL_UNVANLAR or ub <= GENEL_UNVANLAR) and bool(ta) and ta == tb
    if not ua and not ub:
        return bool(ta) and ta == tb
    return False


def _tur(item):
    """'sozlesmeli' | 'memur' | None — başlık/ilan türü/kadro metninden."""
    def bak(alanlar):
        m = ks.kurum_anahtari(' '.join(str(item.get(a) or '') for a in alanlar))
        return 'sozlesmeli' if 'sozlesmeli' in m else 'memur' if re.search(r'\bmemur', m) else None
    # Başlık/kadro önce: Kariyer Kapısı'nın 'Sözleşmeli Personel İlanları' kategorisi memur alımını da kapsar
    # (2 Kasım 2026: 'J.GN.K.LIĞI AÇIKTAN DEVLET MEMURU' ilanı sözleşmeli sayılıp SBB kaydıyla eşleşmedi).
    return bak(('baslik', 'kadro')) or bak(('ilan_turu',))


def _tur_uyumlu(a, b):
    x, y = _tur(a), _tur(b)
    return not x or not y or x == y


def _gun(iso):
    try:
        return date.fromisoformat((iso or '')[:10])
    except ValueError:
        return None


# Esas kaynak sırası (12 Ekim 2026 kararı): SBB resmî ilan PDF'ine dayanır (kadro tablosu, şartlar, gerçek başvuru tarihi;
# Kariyer Kapısı'nın bitişi bazen yalnız yayın penceresidir, örn. ÖSYM'den başvurulan Adalet ilanı), sonra Kariyer Kapısı,
# ÇŞB, en son İŞKUR (kurum adı/tarih hataları). Esas kaydın eksik alanları sıradaki kaynaklardan tamamlanır (birlestir).
KAYNAK_SIRASI = ('sbb', 'kk', 'csb', 'iskur')
TAMAMLANAN_ALANLAR = ('kadro', 'sartlar', 'ozet', 'ogrenim', 'belge_ogrenim', 'puan_turleri', 'son_tarih', 'son_zaman',
                      'baslangic_zaman', 'basvuru_notu', 'yer', 'iller', 'ilan_turu', 'kpss', 'kadro_detay', 'kadro_ortak', 'kurum_logo')


YZ_ALANLARI = ('yz_kadrolar', 'yz_ortak', 'basvuru_kisa_sartlar', 'basvuru_puani_belirtilmemis')
SBB_YER_TUTUCU = 'şartlar aşağıdaki ilan belgesinde yer alıyor'


def _ozet_bos(ozet):
    """SBB'nin koşul bulunamayınca yazdığı yer tutucu özet ('… Özel şartlar aşağıdaki ilan belgesinde yer alıyor.') ya da boş."""
    return not ozet or SBB_YER_TUTUCU in str(ozet)


def kaynak_turu(item):
    t = item.get('kaynak_turu')
    if t in ('sbb', 'csb', 'iskur'):
        return t
    return 'kk' if KK in str(item.get('id') or item.get('link') or '') else ''


def _kaynak_sira(item):
    t = kaynak_turu(item)
    return KAYNAK_SIRASI.index(t) if t in KAYNAK_SIRASI else len(KAYNAK_SIRASI)


def _zengin(item):
    """Birincil seçimi için sıralama anahtarı (küçük = önce): esas kaynak sırası, sonra içerik zenginliği."""
    return (_kaynak_sira(item), 0 if ks.kadrolar(item) else 1, 0 if (item.get('ozet') or item.get('sartlar')) else 1,
            _rutbe(item), -(_toplam(item) or 0), item.get('ilk_gorulme') or '9999', item.get('id') or '')


def birlestir(ilanlar, kopyalar):
    """Her kopya grubunun esas (birincil) kaydındaki BOŞ alanları, gruptaki öteki kayıtlardan kaynak sırasıyla doldurur.
    Esas kaydın dolu alanı hiç değişmez. Girdi değişmez; değişen kayıtlar kopya olarak döner."""
    uyeler = (kopyalar or {}).get('uyeler') or {}
    if not uyeler:
        return ilanlar
    sonuc = []
    for i in ilanlar:
        grup = uyeler.get(i.get('id'))
        if grup:
            yeni = dict(i)
            for m in sorted((m for m in grup if m.get('id') != i.get('id')), key=_kaynak_sira):
                if not any(a for a, _ in ks.kadrolar(yeni)) and any(a for a, _ in ks.kadrolar(m)):
                    yeni['kadro'] = m['kadro']   # esas kayıttaki kadro yalnız genel cümleyse ('… BİLİŞİM PERSONELİ ALIMI') sayılı kadro
                for alan in TAMAMLANAN_ALANLAR:
                    if alan in ('son_zaman', 'baslangic_zaman') and m.get('son_tarih') != yeni.get('son_tarih'):
                        continue   # saat/başlangıç ancak aynı son güne ait kayıttan alınır
                    if alan == 'ozet' and _ozet_bos(yeni.get('ozet')) and m.get(alan) and not _ozet_bos(m.get(alan)):
                        yeni[alan] = m[alan]   # SBB'nin 'özel şartlar belgede' yer tutucusu gerçek özetin önüne geçmesin
                        continue
                    if not yeni.get(alan) and m.get(alan):
                        yeni[alan] = m[alan]
                # Yapay zekâ okumaları (kadrolar, ortak şartlar, kısa şart anahtarları) bir bütündür: esas kayıtta hiçbiri yoksa birlikte alınır
                if not any(yeni.get(a) for a in YZ_ALANLARI) and any(m.get(a) for a in YZ_ALANLARI):
                    for a in YZ_ALANLARI:
                        if m.get(a) is not None and a not in yeni:
                            yeni[a] = m[a]
            i = yeni
        sonuc.append(i)
    return sonuc


def _uygun(item):
    if akademik_ilan(item) or item.get('duyuru_turu') or item.get('iptal_edildi') or not (item.get('kurum') or '').strip():
        return False
    try:
        import site_uret
        return site_uret.detail_page(item) is not None
    except Exception:
        return False


# kısaltma -> adın ayırt edici sözcükleri (10 Aralık 2026: İŞKUR 'İSKİ Genel Müdürlüğü' / SBB 'İstanbul Su ve Kanalizasyon İdaresi';
# İŞKUR başlığı 'TCDD İşletmesi …' / Kariyer Kapısı 'Türkiye Cumhuriyeti Devlet Demiryolları İşletmesi …' ayrı satır göründü)
KURUM_TAKMA = {'iett': 'elektrik tramvay tunel', 'iski': 'su kanalizasyon idaresi', 'tcdd': 'devlet demiryollari'}
KURUM_GENEL = {'ve', 'ile', 'genel', 'mudurlugu', 'sekreterligi', 'kurumu', 'kurulu', 'cumhurbaskanligi', 'baskanlik',
               'a', 's', 'as', 'anonim', 'sirketi', 'sirket'}


def kurum_sade(ad):
    """'Türkiye Cumhuriyeti Devlet Demiryolları Taşımacılık Anonim Şirketi' ile 'Devlet Demiryolları Taşımacılık A.Ş.' aynı
    çekirdeğe iner: baştaki 'Türkiye Cumhuriyeti' (arkasından ≥3 sözcük geliyorsa) ve şirket türü ekleri atılır."""
    ad = re.sub(r'\ba\.? ?s\.?\b', ' as ', ad)
    ad = re.sub(r'^t c (?=(?:\S+\s+){2}\S+)', '', ad)   # SBB 'T.C.DEVLET DEMİRYOLLARI …' -> 't c devlet …'
    ad = re.sub(r'^turkiye cumhuriyeti (?=(?:\S+\s+){2}\S+)', '', ad)
    return ' '.join(ad.split())
BASLIK_GENEL = {'ve', 'ile', 'veya', 'alim', 'alimi', 'ilani', 'duyurusu', 'personel', 'sinav', 'sinavi', 'yili', 'yilinda',
                'alacak', 'alinacak', 'ilk', 'defa', 'atanmak', 'uzere', 'aciktan', 'temin', 'edecektir', 'adet', 'kisi',
                'toplam', 'sozlesmeli', 'mevcut'}
ILK_GORULME_FARKI_GUN = 10   # bir tarafta son tarih yoksa kayıtlar en çok bu kadar gün arayla görülmüş olmalı
SINAV_PENCERE_GUN = 60       # Kariyer Kapısı ilan penceresi sonu ile SBB sınav başvuru sonu arası en çok bu kadar
BASLIK_ORTAK_ESIK = 0.6
KK, SBB_HOST, CSB_HOST = 'kariyerkapisi.gov.tr', 'kamuilan.sbb.gov.tr', 'yerelyonetimler.csb.gov.tr'


def _kurum_cekirdek(item, kan):
    """Kurum adının karşılaştırma çekirdeği: parantezli kısaltma, 've/genel müdürlüğü/kurumu', 'Cumhurbaşkanlığı' öneki ve
    (geriye ≥3 sözcük kalıyorsa) baştaki il atılır; belediyelerde kanonik ad olduğu gibi kalır.
    'İstanbul Bankacılık Düzenleme ve Denetleme Kurumu' ile 'BANKACILIK DÜZENLEME VE DENETLEME KURUMU BAŞKANLIĞI (BDDK)' aynıdır."""
    if kan.endswith(' belediye'):
        return frozenset(kan.split())
    ad = kurum_sade(ks.kurum_anahtari(re.sub(r'\([^)]*\)', ' ', item.get('kurum') or '')))
    # İŞKUR ilan türünü kurum adına ekler ('Türkiye Şeker Fabrikaları A.Ş. Sözleşmeli Mühendis ve Tekniker'): şirket türü
    # ekinden (A.Ş.) sonrası çekirdekten atılır.
    ad = re.sub(r'\bas\b\s+\S.*$', 'as', ad)
    # İŞKUR bazen başlığı kurum alanına taşır ('Jandarma Genel Komutanlığı 2026 Yılı Devlet Memuru'): yıl ve alım sözcükleri atılır
    # (2 Kasım 2026: Jandarma ilanı SBB ve İŞKUR kaydıyla iki kez paylaşıldı).
    ad = ' '.join(re.sub(r'\b20\d\d\b|\byili\b|\bdevlet (?=memuru)|\bmemuru\b|\balim\b|\bilani\b', ' ', ad).split()) or ad
    for kisa, acik in KURUM_TAKMA.items():
        ad = re.sub(r'\b' + kisa + r'\b', acik, ad)
    sozcukler = [w for w in ad.split() if w not in KURUM_GENEL]
    if len(sozcukler) >= 4 and sozcukler[0] in ks.IL_ANAHTAR:
        sozcukler = sozcukler[1:]
    return frozenset(sozcukler)


JSGA = 'jandarma ve sahil guvenlik akademisi'
JGK = 'jandarma genel komutanligi'


def _jandarma_takma(a, b):
    """Jandarma ve Sahil Güvenlik Akademisi, J.Gn.K.'lığı adına personel temin eder: başlığında 'J.Gn.K.' ya da 'Jandarma Genel
    Komutanlığı' geçen Akademi ilanı, Jandarma Genel Komutanlığı ilanıyla aynı kurum sayılır. Başka Akademi ilanı sayılmaz."""
    ka, kb = (JGK if k.startswith(JGK) else k for k in (ks.kurum_kanonik(a.get('kurum')), ks.kurum_kanonik(b.get('kurum'))))
    if {ka, kb} != {JSGA, JGK}:
        return False
    akademi = a if ka == JSGA else b
    baslik = ks.kurum_anahtari(str(akademi.get('baslik') or '')).replace('.', '')
    return bool(re.search(r'\bj ?gn ?k\b', baslik) or JGK in baslik)


def _genel_belge_kelimeleri(item):
    """Kaydın şart / özet metnindeki sözcük kökleri (SBB'de kadro adı yalnız 'MEMUR' ise unvan burada geçer)."""
    metin = ' '.join([str(item.get('ozet') or '')] + [str(s.get('kadro') or '') + ' ' + str(s.get('metin') or '')
                                                       for s in item.get('sartlar') or [] if isinstance(s, dict)])
    return {w[:5] for w in ks.kurum_anahtari(metin).split()}


def _belgede_unvan_gecer(genel, bilgisiz):
    """Kadrosu yalnız genel unvan ('MEMUR') olan kaydın belge metni, kadro bilgisi olmayan kaydın başlığındaki özgül unvan
    sözcüklerinin (örn. 'zabıta') hepsini içeriyor mu."""
    if not _unvanlar(genel) or not _unvanlar(genel) <= GENEL_UNVANLAR or _unvanlar(bilgisiz):
        return False
    ozgul = {w for w in _baslik_belirtecleri(bilgisiz) if w not in {'memur', 'perso', 'isci'}}
    return bool(ozgul) and ozgul <= _genel_belge_kelimeleri(genel)


def _baslik_belirtecleri(item):
    kurum = set(ks.kurum_anahtari(item.get('kurum') or '').split())
    sozcukler = ks.kurum_anahtari(' '.join(str(item.get(a) or '') for a in ('baslik', 'kadro'))).split()
    return {w[:5] for w in sozcukler if not w.isdigit() and w not in BASLIK_GENEL and w not in kurum}   # 5 harflik kök: yardımcısı/yardımcılığı


def _baslik_ortak(a, b):
    """Unvan sözcüklerinin örtüşme oranı (küçük kümeye göre); bir tarafta sözcük yoksa 0."""
    x, y = _baslik_belirtecleri(a), _baslik_belirtecleri(b)
    return len(x & y) / min(len(x), len(y)) if x and y else 0


def ortak_unvan(a, b):
    """Başlık/kadro sözcükleri ≥ BASLIK_ORTAK_ESIK örtüşüyor ve en az 2 ortak sözcük var."""
    return _baslik_ortak(a, b) >= BASLIK_ORTAK_ESIK and len(_baslik_belirtecleri(a) & _baslik_belirtecleri(b)) >= 2


def _toplam_esit_ya_da_bilinmiyor(a, b):
    ta, tb = _toplam(a), _toplam(b)
    return not (ta and tb) or ta == tb


def _basvuru_araligi(item):
    """Başvuru notundaki ilk 'gg/aa/yyyy – gg/aa/yyyy' aralığı (yoksa None)."""
    m = re.search(r'(\d{2}/\d{2}/\d{4})\s*[–—-]\s*(\d{2}/\d{2}/\d{4})', str(item.get('basvuru_notu') or ''))
    return m.groups() if m else None


def _asamada(a, b):
    """a'nın aşamalı başvuru takvimi (basvuru_asamalari) b'nin son tarihini kapsıyor mu."""
    try:
        s = a['basvuru_asamalari']
        bas, bit = _gun(s['on'][0]), _gun(s['nihai'][1])
        return bool(bas and bit and _gun(b.get('son_tarih')) and bas <= _gun(b['son_tarih']) <= bit)
    except (KeyError, TypeError, IndexError):
        return False


def _takma_ad(a, b):
    return a.get('id') in (b.get('kaynak_kimlikleri') or []) or b.get('id') in (a.get('kaynak_kimlikleri') or [])


def _ayni_ilan(a, b):
    try:
        from ek_kaynaklar import same_listing
        return bool(same_listing(a, b))
    except Exception:
        return False


def kopya_bul(ilanlar):
    """Kaynaklar arası yinelenen ilanları bulur; bkz. modül açıklaması. Girdi değiştirilmez."""
    ilanlar = [liste_verisi.donem_tamamla(i) for i in ilanlar]   # SBB'de son tarih yoksa dönemden türetilir
    aday = [i for i in ilanlar if i.get('id') and _uygun(i)]
    # İli kayıtta yazmayan belediye (SBB 'HANAK BELEDİYE BAŞKANLIĞI'), aynı adın ili yalnızca TEK ilse o ile bağlanır.
    kendi_il = {}
    for i in ilanlar:
        il = _il_kendi(i)
        if il:
            kendi_il.setdefault(ks.kurum_kanonik(i.get('kurum')), set()).add(il)

    def il_coz(i, kan):
        il = _il_kendi(i)
        if il:
            return il
        adaylar = kendi_il.get(kan, set()) if kan.endswith(' belediye') else set()
        return next(iter(adaylar)) if len(adaylar) == 1 else ''

    bilgi = {}
    for i in aday:
        kan = ks.kurum_kanonik(i.get('kurum'))
        bilgi[i['id']] = {'il': il_coz(i, kan), 'kan': kan, 'host': _hostlar(i), 'cekirdek': _kurum_cekirdek(i, kan)}
    siralama = sorted(aday, key=_zengin)

    def temel(a, b):
        x, y = bilgi[a['id']], bilgi[b['id']]
        if x['host'] & y['host'] or not x['kan'] or _isci(a) != _isci(b):
            return False
        if not (x['kan'] == y['kan'] or x['cekirdek'] and x['cekirdek'] == y['cekirdek'] or _jandarma_takma(a, b)):
            return False
        if x['il'] and y['il']:
            if x['il'] != y['il'] and any('iskur.gov.tr' in h for h in x['host'] | y['host']) and not x['kan'].endswith(' belediye'):
                return True   # İŞKUR kurumun merkez ilini yazar, ilan başka ilde olabilir (2 Kasım 2026: DOKA İŞKUR 'Trabzon', ilan Rize); belirleyici kural yine kadro/tekillik
            return x['il'] == y['il']
        # ili bir tarafta yazmayan (İŞKUR'un şehri, SBB'de il yok) ulusal kurum ilanı eşleşebilir; belediyede il şarttır
        return not x['kan'].endswith(' belediye')

    def baslangica_denk(a, b):
        """İŞKUR bazen başvurunun BAŞLADIĞI günü son tarih diye yazar (12 Ekim 2026, İstanbul Kalkınma Ajansı: İŞKUR '2 Kasım',
        Kariyer Kapısı '2–22 Kasım'): a İŞKUR kaydı ve son tarihi b'nin başlangıç günü."""
        return (any('iskur.gov.tr' in h for h in bilgi[a['id']]['host']) and bool(_gun(a.get('son_tarih')))
                and _gun(a.get('son_tarih')) == _gun(b.get('baslangic_zaman')))

    def tarih_uyumlu(a, b):
        sa, sb = _gun(a.get('son_tarih')), _gun(b.get('son_tarih'))
        if sa and sb:
            fark = abs((sa - sb).days)
            if fark == 0 or baslangica_denk(a, b) or baslangica_denk(b, a):
                return True
            if _asamada(a, b) or _asamada(b, a):
                return True   # ön + nihai başvuru: öteki kaynağın tarihi aşamalardan birine denk geliyor
            if fark == 1:   # bir günlük kayma (İŞKUR'un 23:59'u): ancak unvan sözcükleri de güçlü biçimde örtüşürse
                return ortak_unvan(a, b)
            if fark <= 3 and _basvuru_araligi(a) and _basvuru_araligi(a) == _basvuru_araligi(b):
                return True   # iki kaynak da belgeden aynı başvuru aralığını (örn. 01/10 – 05/10) veriyor; SBB dönem sonu farklı olabilir
            return sinav_penceresi(a, b, fark)
        if not (sa or sb):
            return False
        eksik = b if sa else a
        ga, gb = _gun(a.get('ilk_gorulme')), _gun(b.get('ilk_gorulme'))
        return bool(ga and gb and abs((ga - gb).days) <= ILK_GORULME_FARKI_GUN and bilgi[eksik['id']]['host'] != {CSB_HOST})

    def sinav_penceresi(a, b, fark):
        """Kariyer Kapısı'nın bitiş tarihi ilan penceresidir, SBB'nin sınav başvuru sonu: aynı kurum, ortak unvan, eşit kadro."""
        hostlar = {frozenset(bilgi[a['id']]['host']), frozenset(bilgi[b['id']]['host'])}
        return (hostlar == {frozenset({KK}), frozenset({SBB_HOST})} and fark <= SINAV_PENCERE_GUN
                and bilgi[a['id']]['cekirdek'] == bilgi[b['id']]['cekirdek']
                and _baslik_ortak(a, b) >= BASLIK_ORTAK_ESIK and _toplam_esit_ya_da_bilinmiyor(a, b))

    def kismi_kadro(a, b):
        """Kariyer Kapısı ayrıştırması kadroların yalnız bir kısmını listeleyebilir (ör. 18 kadrodan 13'ü): aynı son tarih ve aynı
        başlangıç günü, toplamlar farklı, küçük tarafın unvanları büyük tarafın unvanlarının altkümesi ya da büyük taraf genel
        unvanlı ('sözleşmeli personel') ise aynı ilandır. Birincil, belgeye dayalı büyük toplamlı kayıttır (_zengin)."""
        ta, tb = _toplam(a), _toplam(b)
        if not (ta and tb) or ta == tb or not a.get('son_tarih') or a.get('son_tarih') != b.get('son_tarih'):
            return False
        ba, bb = _gun(a.get('baslangic_zaman')), _gun(b.get('baslangic_zaman'))
        if not ba or ba != bb or not _tur_uyumlu(a, b):
            return False
        kucuk_, buyuk_ = (a, b) if ta < tb else (b, a)
        uk, ub = _unvanlar(kucuk_), _unvanlar(buyuk_)
        return bool(uk) and bool(ub) and (uk <= ub or ub <= GENEL_UNVANLAR)

    def kadro_uyumlu(a, b):
        """Unvanlar uyumlu; ya da toplam çelişmiyor ve unvan sözcükleri büyük oranda ortak (en az 2 ortak sözcük);
        bir tarafta unvan bilgisi yoksa eşit bilinen toplam da yeter. Her iki tarafta unvan bilinip uyuşmuyorsa ortak sözcük şart."""
        if _uyumlu_kadro(a, b) or kismi_kadro(a, b):
            return True
        if not _tur_uyumlu(a, b) or not _toplam_esit_ya_da_bilinmiyor(a, b):
            return False
        if (_jandarma_takma(a, b) and a.get('son_tarih') and a.get('son_tarih') == b.get('son_tarih')
                and _tur(a) == _tur(b) == 'memur' and not (_unvanlar(a) and _unvanlar(b))):
            return True   # Akademi, J.Gn.K. adına temin eder: aynı gün kapanan, unvanı okunamayan Jandarma devlet memuru alımı aynı ilandır
            # (sözleşmeli ilanlarda — pilot, bilişim — unvan sözcükleri ayırt edicidir; yukarıdaki genel kurallara bırakılır)
        ortak = ortak_unvan(a, b)
        if _unvanlar(a) and _unvanlar(b):
            return ortak
        return (ortak or bool(_toplam(a) and _toplam(a) == _toplam(b)) or _belgede_unvan_gecer(a, b) or _belgede_unvan_gecer(b, a)
                or _genel_baslikli_tekil(a, b) or _unvansiz_tekil(a, b))

    def _unvansiz_tekil(a, b):
        """19 Ekim 2026: iki tarafta da unvan yok (SBB 'TÜRKİYE İŞ KURUMU GENEL MÜDÜRLÜĞÜ - 11 ALACAK', İŞKUR 'Sözleşmeli
        Bilişim Personeli sınavı'): belediye dışı aynı kurum çekirdeği, AYNI son tarih ve o gün o kurumun her kaynakta tek
        kaydı varsa aynı ilandır."""
        if _unvanlar(a) or _unvanlar(b):
            return False
        ba, bb = bilgi[a['id']], bilgi[b['id']]
        if ba['kan'].endswith(' belediye') or not (ba['cekirdek'] and ba['cekirdek'] == bb['cekirdek']):
            return False
        son = a.get('son_tarih')
        if not son or son != b.get('son_tarih'):
            return False
        say = {}
        for c in aday:
            bc = bilgi[c['id']]
            if bc['cekirdek'] == ba['cekirdek'] and c.get('son_tarih') == son:
                for h in bc['host']:
                    say[h] = say.get(h, 0) + 1
        return all(n == 1 for n in say.values())

    def _genel_baslikli_tekil(a, b):
        """Bir tarafta kadro de unvan de yok ('X Ajansı Personel Alım İlanı'): belediye dışı kurumda, aynı son tarihte, o kurumun her
        kaynaktan yalnız tek ilanı varsa aynı ilan sayılır (içerik doğrulanamaz ama başka aday da yoktur)."""
        x = a if not _unvanlar(a) else b
        y = b if x is a else a
        if _unvanlar(x) or _baslik_belirtecleri(x) or not _unvanlar(y):
            return False
        bx, by = bilgi[x['id']], bilgi[y['id']]
        if bx['kan'].endswith(' belediye') or not (bx['cekirdek'] and bx['cekirdek'] == by['cekirdek']):
            return False
        son = x.get('son_tarih')
        if not son or son != y.get('son_tarih') and not (baslangica_denk(x, y) or baslangica_denk(y, x)):
            return False
        gunler = {son, y.get('son_tarih')}
        say = {}
        for c in aday:
            bc = bilgi[c['id']]
            if bc['cekirdek'] == bx['cekirdek'] and c.get('son_tarih') in gunler:
                for h in bc['host']:
                    say[h] = say.get(h, 0) + 1
        return all(n == 1 for n in say.values())

    def detaysiz_tekil(a, b):
        """Kariyer Kapısı ayrıntısı henüz okunmamış kayıt (son tarih ve kadro yok): belediye dışı kurumun her kaynakta TEK
        kaydı varsa öteki kaynaktaki ilanla aynıdır. 13 Ekim 2026: Mevlana KA, ayrıntı gelene kadar sitede iki kez göründü.
        Ayrıntı okununca eşleşme olağan kurallarla yeniden kurulur."""
        x = a if not a.get('son_tarih') else b
        y = b if x is a else a
        bx, by = bilgi[x['id']], bilgi[y['id']]
        if x.get('son_tarih') or x.get('kadro') or _toplam(x) or bx['host'] != {KK} or not y.get('son_tarih'):
            return False
        if bx['kan'].endswith(' belediye') or not (bx['cekirdek'] and bx['cekirdek'] == by['cekirdek']):
            return False
        say = {}
        for c in aday:
            if bilgi[c['id']]['cekirdek'] == bx['cekirdek']:
                for h in bilgi[c['id']]['host']:
                    say[h] = say.get(h, 0) + 1
        return all(n == 1 for n in say.values())

    def baslik_cekirdek(i):
        if 'baslik_cekirdek' not in bilgi[i['id']]:
            sahte = {'kurum': i.get('baslik') or ''}
            bilgi[i['id']]['baslik_cekirdek'] = _kurum_cekirdek(sahte, ks.kurum_kanonik(sahte['kurum']))
        return bilgi[i['id']]['baslik_cekirdek']

    def ust_kurum(a, b):
        """20 Kasım 2026: İŞKUR kurum alanına üst bakanlığı yazar ('Adalet Bakanlığı'), asıl birim başlıktadır ('Adalet
        Bakanlığı Adli Tıp Kurumu Başkanlığı Sözleşmeli Personel Alım İlanı'); Kariyer Kapısı 'Adli Tıp Kurumu Başkanlığı'
        der. Öteki kaydın kurum çekirdeği İŞKUR başlığında geçiyor, son tarih aynı, toplam çelişmiyor ve o gün o birimin
        her kaynakta tek kaydı varsa aynı ilandır."""
        for x, y in ((a, b), (b, a)):
            bx, by = bilgi[x['id']], bilgi[y['id']]
            # 10 Aralık 2026: Kariyer Kapısı da kurum alanına bakanlığı yazar ('TARIM VE ORMAN BAKANLIĞI'), birim başlıktadır
            # ('… - DOĞA KORUMA VE MİLLİ PARKLAR GENEL MÜDÜRLÜĞÜ- SÖZLEŞMELİ PERSONEL ALIMI'); orada iki toplam da bilinip eşit olmalı.
            iskur_x, kk_x = any('iskur.gov.tr' in h for h in bx['host']), bx['host'] == {KK}
            if (not (iskur_x or kk_x) or bx['host'] & by['host'] or not by['cekirdek']
                    or by['kan'].endswith(' belediye') or bx['cekirdek'] == by['cekirdek'] or _isci(x) != _isci(y)):
                continue
            if kk_x and not (_toplam(x) and _toplam(x) == _toplam(y)):
                continue
            son = x.get('son_tarih')
            if not son or son != y.get('son_tarih') or not _toplam_esit_ya_da_bilinmiyor(x, y):
                continue
            if not by['cekirdek'] <= baslik_cekirdek(x):
                continue
            say = {}
            for c in aday:
                bc = bilgi[c['id']]
                if c.get('son_tarih') != son:
                    continue
                if bc['cekirdek'] == by['cekirdek'] or (bc['host'] & bx['host'] and by['cekirdek'] <= baslik_cekirdek(c)):
                    for h in bc['host']:
                        say[h] = say.get(h, 0) + 1
            if all(n == 1 for n in say.values()):
                return True
        return False

    def gunun_tek_ilani(a, b):
        """10 Aralık 2026: aynı ilan SBB'de 'X SÜREKLİ İŞÇİ ALACAK' / '1170 SÖZLEŞMELİ PERSONEL ALACAK' (genel unvan), Kariyer
        Kapısı'nda 'TÜBA Uzmanı' ya da kadrosuz başlık olarak geliyor; işçi/memur sözcüğü ve unvan uyuşmadığı için iki satır
        görünüyordu. Belediye dışı aynı kurum çekirdeği, AYNI son tarih, toplam çelişmiyor, unvanlar çelişmiyor (bir taraf boş ya
        da yalnız genel unvan) ve o gün o kurumun her kaynakta TEK kaydı varsa aynı ilandır."""
        ba, bb = bilgi[a['id']], bilgi[b['id']]
        if ba['host'] & bb['host'] or not ba['kan'] or ba['kan'].endswith(' belediye') or bb['kan'].endswith(' belediye'):
            return False
        if not (ba['cekirdek'] and ba['cekirdek'] == bb['cekirdek']):
            return False
        son = a.get('son_tarih')
        if not son or son != b.get('son_tarih') or not _toplam_esit_ya_da_bilinmiyor(a, b):
            return False
        ua, ub = _unvanlar(a), _unvanlar(b)
        if ua and ub and not (ua & ub or ua <= GENEL_UNVANLAR or ub <= GENEL_UNVANLAR or ortak_unvan(a, b)):
            return False
        if ba['il'] and bb['il'] and ba['il'] != bb['il']:
            return False
        say = {}
        for c in aday:
            bc = bilgi[c['id']]
            if bc['cekirdek'] == ba['cekirdek'] and c.get('son_tarih') == son:
                for h in bc['host']:
                    say[h] = say.get(h, 0) + 1
        return all(n == 1 for n in say.values())

    def guclu(a, b):
        if _takma_ad(a, b) or _ayni_ilan(a, b) and not (bilgi[a['id']]['host'] & bilgi[b['id']]['host']):
            return True
        if ust_kurum(a, b) or gunun_tek_ilani(a, b):
            return True
        return temel(a, b) and tarih_uyumlu(a, b) and (kadro_uyumlu(a, b) or detaysiz_tekil(a, b))

    atanan, gruplar = {}, {}
    for r in siralama:
        if r['id'] in atanan:
            continue
        gruplar[r['id']] = [r]
        atanan[r['id']] = r['id']
        hostlar = set(bilgi[r['id']]['host'])
        for s in siralama:
            # 10 Aralık 2026: yalnız esas kayıtla değil gruptaki her kayıtla karşılaştırılır (TÜBA: İŞKUR kaydı Kariyer Kapısı
            # kaydına uyuyordu; esas kayıt SBB olunca dışarıda kaldı). Kaynak başına tek kayıt kuralı grubu sınırlar.
            if s['id'] in atanan or bilgi[s['id']]['host'] & hostlar or not any(guclu(m, s) for m in gruplar[r['id']]):
                continue
            gruplar[r['id']].append(s)
            atanan[s['id']] = r['id']
            hostlar |= bilgi[s['id']]['host']

    # ÇŞB duyuruları son tarih/kadro taşımaz: yalnız TEK bir gruba uyuyorsa (ve o grubun başka ÇŞB adayı yoksa) bağlanır.
    csb = [i for i in aday if bilgi[i['id']]['host'] == {'yerelyonetimler.csb.gov.tr'} and not i.get('son_tarih') and atanan[i['id']] == i['id'] and len(gruplar[i['id']]) == 1]

    def csb_uyar(c, lider):
        if lider['id'] == c['id']:
            return False
        for u in gruplar[lider['id']]:
            if not temel(c, u) or not u.get('son_tarih') or not _tur_uyumlu(c, u):
                continue
            yayim, son = _gun(c.get('yayim_tarihi') or c.get('ilk_gorulme')), _gun(u['son_tarih'])
            if yayim and son and yayim <= son <= yayim + timedelta(days=CSB_PENCERE_GUN):
                return True
        return False

    kimlik = {i['id']: i for i in aday}
    uyan = {c['id']: [l for l in gruplar if csb_uyar(c, kimlik[l])] for c in csb}
    for c in csb:
        liderler = [l for l in uyan[c['id']] if gruplar[l][0]['id'] == l]
        if len(liderler) != 1 or sum(1 for d in csb if liderler[0] in uyan[d['id']]) != 1:
            continue
        gruplar[liderler[0]].append(c)
        atanan[c['id']] = liderler[0]
        del gruplar[c['id']]

    kopya_of = {i: l for i, l in atanan.items() if i != l}
    return {'kopya_of': kopya_of, 'gruplar': {l: [m['id'] for m in g[1:]] for l, g in gruplar.items() if len(g) > 1},
            'uyeler': {l: g for l, g in gruplar.items() if len(g) > 1}}


def sayfa_bilgisi(kopyalar, item, kimlik_harita, simdi=None):
    """Ayrıntı sayfası için: ikincil kayıtta {'rol': 'ikincil', 'birincil': anahtar}; birincilde {'rol': 'birincil', 'adlar', 'baglantilar'}; yoksa None."""
    kimlik = item.get('id')
    birincil = (kopyalar.get('kopya_of') or {}).get(kimlik)
    if birincil:
        hedef = kimlik_harita.get(birincil)
        return {'rol': 'ikincil', 'birincil': ks.anahtar(hedef)} if hedef else None
    uyeler = (kopyalar.get('uyeler') or {}).get(kimlik)
    if uyeler:
        return {'rol': 'birincil', 'adlar': kaynak_adlari(uyeler), 'baglantilar': kaynak_baglantilari(uyeler, simdi), 'ikincil_idler': [m['id'] for m in uyeler[1:]]}
    return None


def kaynak_adlari(uyeler):
    """Gruptaki kayıtların (birincil ilk) kaynak görünen adları, tekrarsız, kısa: ['İŞKUR', 'ÇŞB']."""
    sonuc = []
    for m in uyeler:
        for s in _kaynak_listesi(m):
            ad = _ad_kisalt(s.get('ad') or '')
            if ad and ad not in sonuc:
                sonuc.append(ad)
    return sorted(sonuc, key=lambda a: AD_SIRASI.index(a) if a in AD_SIRASI else 9)


def kaynak_baglantilari(uyeler, simdi=None):
    """[(kısa ad, resmî bağlantı)] — yalnız resmî sunucular, tekrarsız. Sayfası silinen ÇŞB duyurusunda bağlantı ilan belgesine
    gider; belge de yoksa bağlantı '' olur (yalnız ad yazılır)."""
    from csb_kaynak import ilan_eki, sayfasi_silinir
    sonuc, gorulen = [], set()
    for m in uyeler:
        silinen = sayfasi_silinir(m, simdi)
        for s in _kaynak_listesi(m):
            u = urlparse(s.get('link') or '')
            if u.scheme == 'https' and u.hostname in RUTBE and not u.username and not u.password and s['link'] not in gorulen:
                gorulen.add(s['link'])
                bag = (ilan_eki(m) or '') if silinen and u.hostname == CSB_HOST else s['link']
                sonuc.append((_ad_kisalt(s.get('ad') or ''), bag))
    return sonuc
