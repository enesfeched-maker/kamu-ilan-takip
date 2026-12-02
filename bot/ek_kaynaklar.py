"""Public SBB/İŞKUR listings. Store factual metadata and original links only."""
import hashlib
import html
import http.cookiejar
import io
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from bs4 import BeautifulSoup
from pypdf import PdfReader

TR = timezone(timedelta(hours=3))
SBB = 'https://kamuilan.sbb.gov.tr/'
ISKUR = 'https://www.iskur.gov.tr/ilanlar/kamu-memur-alim-ilanlari/'
HOSTS = {'kamuilan.sbb.gov.tr', 'www.iskur.gov.tr', 'iskur.gov.tr', 'kariyerkapisi.gov.tr'}
MONTHS = ['ocak','şubat','mart','nisan','mayıs','haziran','temmuz','ağustos','eylül','ekim','kasım','aralık']


def now():
    return datetime.now(TR)


def norm(value):
    value = str(value or '').translate(str.maketrans('Iİ', 'ıi')).lower().replace('ı', 'i')
    return re.sub(r'[^a-z0-9 ]', ' ', ''.join(c for c in unicodedata.normalize('NFD', value) if not unicodedata.combining(c)))


def clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def identity(source, value):
    return source + '-' + hashlib.sha256(value.encode()).hexdigest()[:24]


def safe_url(value, base=''):
    value = urllib.parse.urljoin(base, html.unescape(value))
    p = urllib.parse.urlsplit(value)
    if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password:
        raise ValueError('Resmi kaynak dışı bağlantı')
    return urllib.parse.urlunsplit((p.scheme,p.netloc,urllib.parse.quote(urllib.parse.unquote(p.path),safe='/'),p.query,''))


class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_url(newurl, req.full_url)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def session():
    return urllib.request.build_opener(OfficialRedirect(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def get(opener, url, referer=None):
    headers = {'User-Agent':'kamu-ilan-takip/1.0 (+https://kpsstercihi.com/)'}
    if referer:
        headers['Referer'] = referer
    request = urllib.request.Request(safe_url(url), headers=headers)
    with opener.open(request, timeout=25) as response:
        data = response.read(12_000_001)
        if len(data) > 12_000_000:
            raise ValueError('Kaynak dosya boyutu sınırı aşıldı')
        return data, safe_url(response.geturl())


def soup(data):
    return BeautifulSoup(data.decode('utf-8-sig') if isinstance(data,bytes) else data, 'html.parser')


def fresh(item):
    try:
        age = now() - datetime.fromisoformat(item['detay_guncelleme'])
        return timedelta(0) <= age < timedelta(hours=12)
    except (KeyError, ValueError, TypeError):
        return False


def kind(title):
    t = norm(title)
    for needle, label in [('ogretim uyes','Öğretim Üyesi'),('arastirma gorevl','Araştırma Görevlisi'),
                          ('ogretim eleman','Öğretim Elemanı'),('ogretim gorevl','Öğretim Görevlisi'),
                          ('pilot','Pilot'),('bilisim','Bilişim Personeli'),('uzman','Uzman'),
                          ('sozlesmeli','Sözleşmeli Personel'),('isci','İşçi'),('memur','Memur')]:
        if needle in t:
            return label
    return 'Kamu Personeli'


def notice(title):
    n=norm(title)
    # 'DÜLETME İLANI' gibi yazım hataları da düzeltme duyurusudur (22 Ekim 2026: Sarıidris ilan sanıldı)
    return any(w in n for w in ('iptal','sure uzatim')) or bool(re.search(r'\bduz?e?le?tme\b',n))


def total(item):
    text = item.get('kadro','')
    m = re.search(r'Toplam\s+(\d+)\s+kişi',text,re.I) or re.match(r'\s*(?!(?:19|20)\d\d\b)(\d+)\s+',text)
    if not m:
        return None
    if ',' in text and 'Toplam' not in text and ' — ' not in text:
        values=re.findall(r'(\d+)\s+[A-ZÇĞİÖŞÜa-zçğıöşü]',text)
        return sum(map(int,values)) if values else None
    return int(m.group(1))


# Başlığı kısaltmayla başlayan ilanlar ("TMSF Fon Denetçi Yardımcılığı ... Sınav İlanı"): kurum adı kısaltmadan bulunur.
# 12 Ekim 2026: kurum boş kaldığı için TMSF ilanı kopya sayılmadı, kanalda iki kez paylaşıldı.
KURUM_KISALTMALARI = {
    'TMSF': 'Tasarruf Mevduatı Sigorta Fonu Başkanlığı', 'SPK': 'Sermaye Piyasası Kurulu Başkanlığı',
    'BDDK': 'Bankacılık Düzenleme ve Denetleme Kurumu Başkanlığı', 'EPDK': 'Enerji Piyasası Düzenleme Kurumu Başkanlığı',
    'RTÜK': 'Radyo ve Televizyon Üst Kurulu', 'TCMB': 'Türkiye Cumhuriyet Merkez Bankası', 'SGK': 'Sosyal Güvenlik Kurumu Başkanlığı',
    'TÜİK': 'Türkiye İstatistik Kurumu Başkanlığı', 'ÖSYM': 'Ölçme, Seçme ve Yerleştirme Merkezi Başkanlığı',
    'DSİ': 'Devlet Su İşleri Genel Müdürlüğü', 'TCDD': 'Türkiye Cumhuriyeti Devlet Demiryolları Genel Müdürlüğü',
    'TPAO': 'Türkiye Petrolleri Anonim Ortaklığı Genel Müdürlüğü', 'BOTAŞ': 'BOTAŞ Genel Müdürlüğü',
    'TÜBİTAK': 'Türkiye Bilimsel ve Teknolojik Araştırma Kurumu Başkanlığı', 'KOSGEB': 'KOSGEB Başkanlığı',
    'TOKİ': 'Toplu Konut İdaresi Başkanlığı', 'AFAD': 'Afet ve Acil Durum Yönetimi Başkanlığı',
    'TİKA': 'Türk İşbirliği ve Koordinasyon Ajansı Başkanlığı', 'MTA': 'Maden Tetkik ve Arama Genel Müdürlüğü',
    'KGM': 'Karayolları Genel Müdürlüğü', 'BTK': 'Bilgi Teknolojileri ve İletişim Kurumu Başkanlığı',
    'SSB': 'Savunma Sanayii Başkanlığı', 'GİB': 'Gelir İdaresi Başkanlığı', 'MSB': 'Milli Savunma Bakanlığı',
    'KİK': 'Kamu İhale Kurumu Başkanlığı', 'TRT': 'Türkiye Radyo-Televizyon Kurumu Genel Müdürlüğü',
}


def kisaltma_kurumu(title):
    """Başlığın ilk sözcüğü bilinen bir kurum kısaltmasıysa kurumun tam adı; değilse ''."""
    ilk = (title or '').strip().split(' ', 1)[0].strip('.,:;-–()')
    return KURUM_KISALTMALARI.get(ilk.replace('i', 'İ').upper(), '') if ilk else ''


def institution(title):
    # Keep the actual named institution; never infer a workplace from its city name.
    if kisaltma_kurumu(title):
        return kisaltma_kurumu(title)
    m = re.match(r'(.+?\b(?:Belediye Başkanlığı|Belediyesi|Üniversitesi|Kurumu Başkanlığı|Kalkınma Ajansı|Ajansı|Enstitüsü|Kurumu|Birliği|Bakanlığı|Genel Müdürlüğü|Başkanlığı))\b',title,re.I)
    if m:
        org=clean(m.group(1))
        # "İstanbul Büyükşehir Belediyesi İETT İşletmeleri Genel Müdürlüğü": ilanı veren en özgül birimdir.
        birim=re.match(r'\s+(\S+(?:\s+\S+){0,4}?\s+Genel Müdürlüğü)\b',title[m.end():],re.I)
        if birim and re.search(r'Büyükşehir Belediyesi$',org,re.I):
            org=clean(birim.group(1))
        return org
    return kurum_basliktan(title)


def kurum_basliktan(title):
    """Kurum adı bilinen bir sözcükle bitmiyorsa ("… Personel Alım İlanı"), kurum adı başlıktaki ilan türü ekinden önceki kısımdır."""
    ad=clean(re.sub(r'\s+(?:(?:Sözleşmeli\s+)?(?:Personel|Memur|İşçi|Bilişim Personeli|Uzman)\s+)?Alım(?:ı)?\s+İlanı.*$','',title,flags=re.I))
    return ad if ad!=clean(title) and len(ad.split())>=2 and len(ad)<=90 else ''


def pdf_text(data):
    if not data.startswith(b'%PDF-'):
        raise ValueError('İlan bağlantısı PDF döndürmedi')
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > 100:
        raise ValueError('PDF sayfa sınırı aşıldı')
    return clean(' '.join(p.extract_text() or '' for p in reader.pages))


def pdf_dates(text, range_text):
    """Match a listing's displayed end day/month to an explicit PDF date, never KPSS year."""
    dates = []
    for d,m,y in re.findall(r'(?<!\d)(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(20\d{2})(?!\d)',text):
        try:
            dates.append(date(int(y),int(m),int(d)))
        except ValueError:
            continue
    parts = re.findall(r'(\d{1,2})\s+('+'|'.join(MONTHS)+r')',range_text.lower())
    if len(parts) != 2:
        return {}
    from basvuru_penceresi import pencere as _pencere
    asamali=_pencere(text,now())
    if asamali and asamali.get('asamalar'):
        # Ön başvuru + nihai başvuru: son başvuru nihai aşamanın bitişidir.
        return {'son_tarih':asamali['bitis'].isoformat(),
                'baslangic_zaman':datetime.combine(asamali['baslangic'],datetime.min.time(),TR).isoformat()}
    start_day,start_month=int(parts[0][0]),MONTHS.index(parts[0][1])+1
    end_day,end_month=int(parts[1][0]),MONTHS.index(parts[1][1])+1
    candidates={d for d in dates if d.day==end_day and d.month==end_month and abs((d-now().date()).days)<370}
    if not candidates:
        # Belge açık bir başvuru aralığı veriyorsa (ör. "başvurular, 01/10/2026 - 05/10/2026 tarihleri arasında") SBB listesinin
        # gösterdiği dönem değil belge kazanır; dönem yalnız belgede aralık yoksa yedek kalır.
        from basvuru_penceresi import pencere
        p=pencere(text,now())
        if p:
            return {'son_tarih':p['bitis'].isoformat(),
                    'baslangic_zaman':datetime.combine(p['baslangic'],datetime.min.time(),TR).isoformat()}
    # The start date also establishes the range year when the PDF says "15 days".
    if not candidates:
        starts={d for d in dates if d.day==start_day and d.month==start_month and abs((d-now().date()).days)<185}
        if len(starts)==1:
            start=next(iter(starts))
            candidates={date(start.year+(end_month<start_month),end_month,end_day)}
    if len(candidates)!=1:
        return {}
    end=next(iter(candidates))
    result={'son_tarih':end.isoformat()}
    start=date(end.year-(start_month>end_month),start_month,start_day)
    result['baslangic_zaman']=datetime.combine(start,datetime.min.time(),TR).isoformat()
    return result


# Uyumsuz belgeden gelen alanlar. 31 Ekim 2026: belge bağlantısı da alınmaz (site yanlış PDF'i göstermesin, yapay zekâ onu
# okumasın); merge_sources eski kayıtta kalmış bu alanları da siler.
UYUMSUZ_BELGE_ALANLARI = ('kadro','sartlar','ozet','kadro_detay','basvuru_notu','puan_turleri','belge_ogrenim','ogrenim','kpss',
                          'belge_kopyasi','belge_sha256','belge_aciklamasi')


def _belge_gunleri(text):
    """Belgedeki (gün, ay) çiftleri: (hepsi, yalnız BAŞVURU bağlamında geçenler). Resmî Gazete/yönetmelik/yazı tarihleri ('13.10.2026 tarihli ve 33399
    sayılı', '10/6/2004 tarihli') ve başvuruyla ilgisiz tarihler sayılmaz: iptal/düzeltme duyurularının ve duyuru tarihi dönemden
    önce olan geçerli ilanların tarihleri yanlışlıkla 'uyumsuz' sayılmasın (18 Kasım 2026'da 26 kayıttan 25'i böyle yanlış işaretliydi)."""
    kucuk = text.translate(str.maketrans({'I':'ı','İ':'i'})).lower()
    adaylar = [(m.start(),m.end(),int(m.group(1)),int(m.group(2)))
               for m in re.finditer(r'(?<![\d/.])(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*20\d{2}(?!\d)',kucuk)]
    adaylar += [(m.start(),m.end(),int(m.group(1)),MONTHS.index(m.group(2))+1)
                for m in re.finditer(r'(?<![\d/.])(\d{1,2})\s+('+'|'.join(MONTHS)+r')\s+20\d{2}(?!\d)',kucuk)]
    tum, basvuru = set(), set()
    for bas,son,d,m in adaylar:
        if re.match(r'\s*(?:tarihli|tarih\s+ve|tarihinde\s+yay)',kucuk[son:son+30]):
            continue
        tum.add((d,m))
        # 'başvuru' sözcüğü tarihle AYNI cümlede olmalı (önceki cümlenin sonundaki 'başvuruları kabul edilmez' sayılmaz)
        cumle = re.split(r'[.!?;]\s+',kucuk[max(0,bas-160):bas])[-1]
        if re.search(r'ba[sş]vuru',cumle):
            basvuru.add((d,m))
    return tum, basvuru


def belge_uyumsuz(text, range_text, bildirim=False):
    """SBB satırına başka (eski) ilanın PDF'i bağlanmış mı? Belge BAŞVURU tarihleri veriyor ama listedeki dönemin ne başlangıcı ne
    bitişi bunların arasında: 28 Ekim 2026 Milli Saraylar satırına 12–22 Ekim'deki 158 kişilik ilanın PDF'i bağlıydı.
    İptal/düzeltme duyurusu (bildirim=True) hiç sınanmaz: metnindeki tarihler özgün ilanındır."""
    if bildirim:
        return False
    parts = re.findall(r'(\d{1,2})\s+('+'|'.join(MONTHS)+r')',(range_text or '').lower())
    if len(parts) != 2:
        return False
    tum, basvuru = _belge_gunleri(text)
    if not basvuru:
        return False
    donem = {(int(p[0]),MONTHS.index(p[1])+1) for p in parts}
    return not (tum & donem)


def sbb_rows(data):
    doc=soup(data)
    root=doc.find(id='nav2')
    if root is None:
        raise ValueError('SBB aktif ilan listesi bulunamadı')
    rows=[]
    for a in root.select('a[href]'):
        if 'ilanDetay.aspx?' not in a.get('href',''):
            continue
        p1,p2=a.select_one('.alt_p1'),a.select_one('.alt_p2')
        if not p1 or not p2 or not p2.find('em'):
            raise ValueError('SBB ilan satırı değişti')
        period=clean(p2.find('em').get_text(' '))
        job=clean(p2.get_text(' ').replace(p2.find('em').get_text(' '),''))
        org=clean(p1.get_text(' '))
        key=identity('sbb',str(now().year)+'|'+org+'|'+job+'|'+period)
        rows.append({'id':key,'baslik':org+' - '+job,'kurum':org,'kadro':job,
            'ilan_turu':kind(job),'son_tarih':None,'kaynak':'SBB Kamu İlan',
            'kaynak_turu':'sbb','donem':period,'gecici_link':safe_url(a['href'],SBB)})
    if not rows:
        raise ValueError('SBB ilan listesi beklenmedik şekilde boş')
    return rows


def read_sbb(previous,bitis=None):
    """bitis (time.monotonic) geçince önbellekteki eski kayıt yeniden okunmaz, olduğu gibi kalır; yeni ilan yine okunur.
    2 Aralık 2026: telefonda 29 Kasım'dan beri her tarama 25 dk sınırına takılıp hiçbir şey aktaramıyordu."""
    from sbb_detay import VERSION,pdf_govdesi
    op=session()
    data,_=get(op,SBB)
    records=[]
    errors=0
    cache={alias:i for i in previous.values() for alias in [i['id']]+i.get('kaynak_kimlikleri',[])}
    for row in sbb_rows(data):
        # Keep the same listing identity when a year boundary changes the hash salt.
        older=[i for i in previous.values() if i.get('kaynak_turu')=='sbb' and i.get('baslik')==row['baslik'] and i.get('donem')==row['donem'] and i.get('ilk_gorulme') and now()-datetime.fromisoformat(i['ilk_gorulme'])<timedelta(days=90)]
        if len(older)==1:
            row['id']=older[0]['id']
        cached=cache.get(row['id'])
        # Uyumsuz belgeli satır önbellekten verilmez: eski alanları bir sonraki taramada temizlensin, SBB belgeyi düzeltirse görülsün.
        if cached and fresh(cached) and cached.get('sbb_detay_surumu')==VERSION and cached.get('belge_kopyasi') and not cached.get('belge_uyumsuz'):
            cached=dict(cached)
            if cached.get('kaynak_turu')=='sbb':
                cached.update(link=SBB,kaynaklar=[{'ad':'SBB Kamu İlan','link':SBB}])
                if notice(cached['baslik']):
                    cached['duyuru_turu']='İptal duyurusu' if 'iptal' in norm(cached['baslik']) else 'Düzeltme / süre değişikliği'
            records.append(cached)
            continue
        if cached and bitis is not None and time.monotonic()>bitis:
            records.append(cached)   # süre doldu: eski okuma kalır, sonraki taramada tazelenir
            continue
        try:
            data,url=get(op,row.pop('gecici_link'),SBB)
            text=pdf_text(data)
            row.update(pdf_dates(text,row['donem']))
            if not row.get('son_tarih'):
                # PDF'de açık tarih yoksa SBB'nin gösterdiği dönem ('( 20 Ekim - 26 Ekim)') son başvuru günüdür.
                from liste_verisi import donem_tarihleri
                tarihler=donem_tarihleri(row['donem'],now())
                if tarihler:
                    row['son_tarih']=tarihler[1].isoformat()
                    row.setdefault('baslangic_zaman',datetime.combine(tarihler[0],datetime.min.time(),TR).isoformat())
            # SBB's PDF endpoint rejects navigation outside its own page/session.
            # Link to its working search page rather than publishing a broken PDF URL.
            row.update(link=SBB,detay_guncelleme=now().isoformat(timespec='seconds'),
                       belge_ozeti=hashlib.sha256(pdf_govdesi(data)).hexdigest())
            row['kaynaklar']=[{'ad':row['kaynak'],'link':SBB}]
            if notice(row['baslik']):
                row['duyuru_turu']='İptal duyurusu' if 'iptal' in norm(row['baslik']) else 'Düzeltme / süre değişikliği'
            from sbb_detay import summarize
            ozet_alanlari=summarize(data,row)
            if belge_uyumsuz(text,row['donem'],bildirim=bool(row.get('duyuru_turu'))):
                # Yanlış belgeden okunan kadro/şart sitede yanıltır; Kariyer Kapısı kopyası varsa koşullar oradan gelir.
                for alan in UYUMSUZ_BELGE_ALANLARI:
                    ozet_alanlari.pop(alan,None)
                ozet_alanlari['belge_uyumsuz']=True
                print(f'SBB belgesi listedeki döneme uymuyor, koşulları alınmadı: {row["kurum"]} {row["donem"]}',flush=True)
            row.update(ozet_alanlari)
            records.append(row)
        except Exception as exc:
            errors+=1
            print(f'SBB belge kontrolü ertelendi ({type(exc).__name__}: {str(exc)[:100]}): {row["kurum"]}',flush=True)
            if cached:
                records.append(cached)
        time.sleep(.15)
    return records,errors


def iskur_cities(data):
    doc=soup(data)
    regions=doc.select('#svg-turkiye-haritasi g[data-iladi]')
    if len(regions)<70:
        raise ValueError('İŞKUR il haritası okunamadı')
    return [(g['id'],g['data-iladi']) for g in regions if str(g.get('data-count','')).isdigit() and int(g['data-count'])>0]


def iskur_rows(data, city):
    doc=soup(data)
    records=[]
    for tr in doc.select('tr.clickable-row'):
        td=tr.find_all('td')
        if len(td)<2 or tr.get('data-has-file')!='True':
            continue
        link=safe_url(tr.get('data-file-url',''),ISKUR)
        title=clean(td[1].get_text(' '))
        raw=clean(td[0].get_text(' '))
        match=re.match(r'\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}',raw)
        if not match:
            raise ValueError('İŞKUR son tarih biçimi değişti')
        deadline=datetime.strptime(match.group(),'%d.%m.%Y %H:%M').replace(tzinfo=TR)
        org=institution(title)
        short=re.sub(r'\s*\d{1,2}[.]\d{1,2}[.]20\d{2}\s*$','',title)
        records.append({'id':identity('iskur',urllib.parse.unquote(link)),
            'baslik':short,'kurum':org,'yer':city,'ilan_turu':kind(title),
            'son_tarih':deadline.date().isoformat(),'son_zaman':deadline.isoformat(),
            'link':link,'kaynak':'İŞKUR','kaynak_turu':'iskur',
            'kaynaklar':[{'ad':'İŞKUR','link':link}],
            'detay_guncelleme':now().isoformat(timespec='seconds')})
    if not records and not doc.select('tr.clickable-row'):
        raise ValueError('İŞKUR il ilan tablosu boş veya okunamadı')
    return records


def iskur_il_duzelt(row):
    """Özetteki "İstanbul'da görev yapmak üzere" İŞKUR'un ilan şehrinden (kayıt ofisi) daha güvenilirdir."""
    import liste_verisi
    il=liste_verisi.ozet_gorev_ili(row)
    if il and row.get('yer')!=il:
        row['yer']=il
    return row


def iskur_pencere_uygula(row):
    """Belgedeki başvuru penceresi (basvuru_notu) İŞKUR tablosundaki tarihten farklıysa belge kazanır; başlangıç belgeden gelir."""
    from basvuru_penceresi import uygula
    yeni=uygula(row,[row.get('basvuru_notu')],now())
    if yeni is row:
        return row
    for key in ('son_tarih','son_zaman','baslangic_zaman'):
        if key in yeni:
            row[key]=yeni[key]
        else:
            row.pop(key,None)
    return row


DETAY_ALANLARI=('kadro','sartlar','ozet','basvuru_notu','iskur_detay_surumu','iskur_belge_sha256','iskur_detay_guncelleme')
ISKUR_PDF_SINIRI=15


def _iskur_onbellek(row,cached):
    """Önceki ayrıntı alanlarını (varsa, dolu olanları) satıra kopyalar."""
    for key in DETAY_ALANLARI:
        if cached and cached.get(key):
            row[key]=cached[key]
    if cached and cached.get('iskur_detay_denemesi'):
        row['iskur_detay_denemesi']=cached['iskur_detay_denemesi']


def iskur_zenginlestir(op,records,previous):
    """İlan PDF'lerinden kadro/şart/özet alanlarını doldurur. Başarısızlık kaynak hatası sayılmaz."""
    import iskur_detay
    cache={alias:i for i in previous.values() for alias in [i['id']]+i.get('kaynak_kimlikleri',[])}
    indirilen=hata=0
    for row in records:
        cached=cache.get(row['id'])
        if cached and cached.get('kaynak_turu')!='iskur':
            continue
        if cached and cached.get('iskur_detay_surumu')==iskur_detay.VERSION and cached.get('link')==row['link']:
            _iskur_onbellek(row,cached)
            continue
        _iskur_onbellek(row,cached)
        try:
            denendi=datetime.fromisoformat(cached['iskur_detay_denemesi']) if cached and cached.get('iskur_detay_denemesi') else None
        except (ValueError,TypeError):
            denendi=None
        if denendi and timedelta(0)<=now()-denendi<timedelta(hours=12):
            continue
        if indirilen>=ISKUR_PDF_SINIRI:
            continue
        indirilen+=1
        try:
            data,_=get(op,row['link'],ISKUR)
            row.update(iskur_detay.ozetle(data,row))
            row.pop('iskur_detay_denemesi',None)
        except Exception as exc:
            hata+=1
            print(f'İŞKUR ilan belgesi okunamadı ({type(exc).__name__}: {str(exc)[:100]}): {row["baslik"]}',flush=True)
            row['iskur_detay_denemesi']=now().isoformat(timespec='seconds')
        time.sleep(.3)
    for row in records:
        iskur_pencere_uygula(row)
        iskur_il_duzelt(row)
    return indirilen,hata


def read_iskur(previous):
    op=session()
    data,_=get(op,ISKUR)
    records=[]
    errors=0
    for ident,city in iskur_cities(data):
        try:
            url=ISKUR+'?'+urllib.parse.urlencode({'idId':ident,'il':city})
            data,_=get(op,url)
            records.extend(iskur_rows(data,city))
        except Exception as exc:
            errors+=1
            print(f'İŞKUR il kontrolü ertelendi ({type(exc).__name__}: {str(exc)[:100]}): {city}',flush=True)
            records.extend(i for i in previous.values() if i.get('kaynak_turu')=='iskur' and i.get('yer')==city)
        time.sleep(.2)
    indirilen,hata=iskur_zenginlestir(op,records,previous)
    print(f'İŞKUR ilan belgeleri: {indirilen} indirildi, {hata} okunamadı',flush=True)
    return records,errors

def same_listing(a,b):
    if a['id']==b['id'] or a.get('link') and a.get('link')==b.get('link') and urllib.parse.urlsplit(a['link']).path not in ('','/'):
        return True
    if a.get('belge_ozeti') and a.get('belge_ozeti')==b.get('belge_ozeti'):
        return True
    if notice(a['baslik']) or notice(b['baslik']):
        return False
    # ÇŞB kayıtlarında kadro sayısı yok; kurum+tarih eşleşmesi farklı ilanları birleştirebilir.
    if 'csb' in (a.get('kaynak_turu'),b.get('kaynak_turu')):
        return False
    if a.get('kaynak_turu','kariyer')==b.get('kaynak_turu','kariyer'):
        return False
    if not a.get('son_tarih') or a.get('son_tarih')!=b.get('son_tarih'):
        return False
    def org(i):
        t=norm(i.get('kurum'))
        t=re.sub(r'\b(rektorlugu|baskanligi)\b','',t)
        t=re.sub(r'\bbelediyesi\b','belediye',t)
        t=re.sub(r'\bpasof\b','posof',t)   # İŞKUR kaynağındaki bilinen yazım hatası
        return clean(t)
    x,y=org(a),org(b)
    if not x or not y or not (x==y or x.endswith(' '+y) or y.endswith(' '+x)):
        return False
    # Distinct positions at the same institution/date must not disappear.
    compatible_kind=kind(a.get('ilan_turu','')+' '+a['baslik'])==kind(b.get('ilan_turu','')+' '+b['baslik'])
    count_matches=total(a) is not None and total(a)==total(b)
    iskur_side='iskur' in (a.get('kaynak_turu'),b.get('kaynak_turu'))
    return compatible_kind and (count_matches or iskur_side)


def merge_sources(records, previous):
    """Keep an existing public ID and sent history; attach alternative source references."""
    result={}
    from csb_kaynak import eslesme_ciftleri
    pairs=eslesme_ciftleri({**previous,**{i['id']:i for i in records}}.values())
    def same_pair(a,b):
        if same_listing(a,b) or frozenset((a['id'],b['id'])) in pairs:
            return True
        # Önceden birleşmiş ÇŞB kimliği: kalıcı takma ad.
        return any(x.get('kaynak_turu')=='csb' and x['id'] in y.get('kaynak_kimlikleri',[]) for x,y in ((a,b),(b,a)))
    for item in records:
        exact=previous.get(item['id'])
        matches=[old for old in previous.values() if same_pair(item,old)]
        if not matches:
            matches=[old for old in result.values() if same_pair(item,old)]
        # En düşük sıra kalıcı kimliği taşır. ÇŞB hiçbir zaman kalıcı kimlik olmaz: önceden kendi kimliğiyle
        # kaydedilmiş ÇŞB kaydı (exact) bile varken eşleşen SBB/İŞKUR/Kariyer kaydına katılır.
        rank=lambda obj: {'sbb':2,'iskur':1,'csb':3}.get(obj.get('kaynak_turu'),0)
        best=min([rank(item)]+[rank(obj) for obj in matches])
        preferred=[obj for obj in matches if rank(obj)==best and best<rank(item)]
        chosen=preferred[0] if len(preferred)==1 else exact or (matches[0] if len(matches)==1 else item)
        ident=chosen['id']
        if ident==item['id']:
            merged={**chosen,**item}
            if item.get('belge_uyumsuz'):   # yanlış belgeden önceki taramada okunmuş alanlar kalmasın
                for alan in UYUMSUZ_BELGE_ALANLARI:
                    if alan not in item:
                        merged.pop(alan,None)
            elif item.get('kaynak_turu')=='sbb' and item.get('belge_sha256'):
                merged.pop('belge_uyumsuz',None)   # belge sonradan uyumlu çıktı: eski işaret kalmasın
        else:
            merged={**result.get(ident,chosen)}
        prior=result.get(ident,{})
        refs={s['link']:s for obj in (chosen,prior,item) for s in obj.get('kaynaklar',[{'ad':obj.get('kaynak','Kariyer Kapısı'),'link':obj.get('link','')}]) if s.get('link')}
        merged['kaynaklar']=list(refs.values())
        for kaynak_kayit in (chosen,prior,item):
            if kaynak_kayit.get('iptal_edildi') and not merged.get('iptal_edildi'):
                merged['iptal_edildi']=kaynak_kayit['iptal_edildi']
        merged['kaynak_kimlikleri']=sorted(set(chosen.get('kaynak_kimlikleri',[])+prior.get('kaynak_kimlikleri',[])+item.get('kaynak_kimlikleri',[])+[item['id'],ident]))
        # İlk görülme en eskisi kalır: kalıcı kimlik yeni kayda (örn. ÇŞB -> İŞKUR) geçince ilan "bugün yayımlandı" görünmesin
        # (13 Ekim 2026: 9 Ekim'den beri açık Sarıidris Belediyesi listede 13 Ekim'e düştü).
        ilkler=[o.get('ilk_gorulme') for o in (chosen,prior,item) if o.get('ilk_gorulme')]
        if ilkler:
            merged['ilk_gorulme']=min(ilkler)
        # Belge özeti değişince eski PDF adresi ilan sayfasına yönlendirilsin diye önceki özetler saklanır (eski_belgeler).
        from eski_belgeler import isle as eski_belgeleri_isle
        eski_belgeleri_isle(merged,item,prior,chosen)
        result[ident]=merged
    return list(result.values())
