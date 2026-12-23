"""Sunuculu 18:00 videosu: sessiz tepki sahnesi (tam ekran) + üst ses + sesle birlikte gelen bilgi kartları. Müzik yok.

Kartların geliş anı seslendirmenin kelime zamanlarından (faster-whisper) bulunur; elle saniye yazılmaz. Sunucu konuşmaz ve gerçek kişi
değildir; paylaşırken yapay zekâ etiketi açılır.
Kullanım: python bot/sunucu_video.py --sunucu sahne.mp4 --ses anlatim.wav --kelimeler kelime.json --cikti video.mp4 [--kare klasör]"""
import argparse
import json
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw

import kart_tasarimlari as k
import reels
from kart_tasarimlari import F
from reels import FPS, GEN, SAG, SOL, VH, VW, Oge, Sayac, hap, panel, yazi

SON_SURE = 0.9     # son sözden sonra kalan süre (sn)


def _kok(s):
    return ''.join(c for c in s.replace('I', 'ı').replace('İ', 'i').lower() if c.isalnum())


def an(kelimeler, ifade, sonra=0.0):
    """`ifade` sözcüklerinin sesle söylendiği an. kelimeler: [[baş, son, söz], ...]; bulunamazsa hata (yanlış ana kart konmasın)."""
    metin, sahip = '', []
    for i, (b, _, s) in enumerate(kelimeler):
        if b >= sonra:
            metin += _kok(s)
            sahip += [i] * len(_kok(s))
    yer = metin.find(''.join(map(_kok, ifade.split())))
    if yer < 0:
        raise SystemExit(f'Seste bulunamadı: {ifade}')
    return kelimeler[sahip[yer]][0]


class Klip:
    """Sunucu sahnesinin kareleri, dikey ekrana doldurulmuş."""

    def __init__(self, yol):
        import cv2   # yalnız yerelde üretirken gerekir; testler onsuz koşar
        c = cv2.VideoCapture(str(yol))
        self.fps, self.kareler = c.get(cv2.CAP_PROP_FPS), []
        while True:
            var, x = c.read()
            if not var:
                break
            o = max(VW / x.shape[1], VH / x.shape[0])
            x = cv2.resize(x, (round(x.shape[1] * o), round(x.shape[0] * o)), interpolation=cv2.INTER_CUBIC)
            sol = (x.shape[1] - VW) // 2
            self.kareler.append(cv2.cvtColor(x[:VH, sol:sol + VW], cv2.COLOR_BGR2RGB))
        if not self.kareler:
            raise SystemExit(f'Sunucu sahnesi okunamadı: {yol}')

    def bastan(self, t):
        return Image.fromarray(self.kareler[min(int(t * self.fps), len(self.kareler) - 1)])

    def gulus(self, t, uzunluk=1.1, hiz=0.6):
        """Son gülümseme ileri geri yavaşça oynar: kapanış donuk durmaz."""
        n = round(uzunluk * self.fps)
        x = int(t * self.fps * hiz) % (2 * n)
        return Image.fromarray(self.kareler[len(self.kareler) - 1 - (n - x if x <= n else x - n)])


def serit(metin, boy, dolgu, renk):
    """Fotoğraf üstünde okunan, köşeleri hafif yuvarlak dolu yazı şeridi."""
    w = round(reels._OLC.textlength(metin, font=F(boy, True))) + 56
    im = panel(w, round(boy * 1.36), dolgu, 16)
    ImageDraw.Draw(im).text((w / 2, im.height / 2 + 2), metin, font=F(boy, True), fill=renk, anchor='mm')
    return im


def ortala(kat, y, bas, tur='buyu'):
    return Oge(kat, (VW - kat.width) // 2, y, bas, tur)


def kart(baslik, metin, h):
    R = reels.R
    im = panel(GEN, h, yaricap=36)
    d = ImageDraw.Draw(im)
    satir = k.lines(d, metin, F(42), GEN - 88, 3)
    y = (h - 66 - 52 * len(satir)) / 2
    d.text((44, y), baslik, font=F(52, True), fill=R.vurgu)
    for n, s in enumerate(satir):
        d.text((44, y + 72 + n * 52), s, font=F(42), fill=R.yazi)
    return im


def sahneler(kel, son):
    """[(başlangıç, zemin türü, öğeler)]; öğe anları sahne başına göredir."""
    R, sari, siyah = reels.R, '#ffd400', '#111111'
    b2, b3 = an(kel, 'Sağlık Bakanlığı') - 0.12, an(kel, 'Temizlik görevlisi') - 0.12
    b4 = an(kel, 'İkametgah') - 0.12
    b5 = an(kel, 'En önemlisi') - 0.12
    b6 = an(kel, 'Başvuru', b5) - 0.12
    baslik = lambda s, y=460: Oge(reels.sigan_yazi(s, [104, 96, 88, 80], GEN, 1, R.yazi), SOL, y, 0.0, 'sol')
    s = [(0.0, 'bas', [ortala(serit('SINAV YOK', 124, siyah, sari), 1010, 0.0), ortala(serit('KURA VAR', 124, sari, siyah), 1192, 0.0),
                       ortala(serit('İlkokul mezunu da başvurabiliyor', 50, siyah, '#ffffff'), 1376, 0.0)])]
    s.append((b2, 'kart', [ortala(yazi('Sağlık Bakanlığı', 84, R.yazi), 520, 0.0, 'yukari'), Sayac(8939, VW // 2, 660, 300, R.vurgu, 0.1, 0.9, 'mt'),
                           ortala(yazi('sürekli işçi alıyor', 84, R.yazi), 1010, 0.3, 'yukari')]))
    s.append((b3, 'kart', [baslik('KİM BAŞVURABİLİR?'),
                           Oge(kart('Temizlik görevlisi', 'En az ilkokul mezunu', 210), SOL, 620, 0.1),
                           Oge(kart('Güvenlik görevlisi (silahsız)', 'En az ortaokul mezunu ve geçerli özel güvenlik kimlik kartı', 262), SOL, 860, an(kel, 'Güvenlik görevlisi') - b3 - 0.1),
                           Oge(kart('Klinik destek elemanı', 'Lisede hemşire yardımcılığı, ebe yardımcılığı ya da sağlık bakım teknisyenliği', 310), SOL, 1152, an(kel, 'Klinik destek') - b3 - 0.1)]))
    s.append((b4, 'kart', [baslik('İKAMETGAH ŞARTI VAR'),
                           Oge(kart('Adres', 'Nüfusta kayıtlı adresin hangi ildeyse o ildeki alıma başvurursun', 262), SOL, 630, an(kel, 'Nüfusta') - b4 - 0.1),
                           Oge(kart('Yaş', '22 Aralık 1986 ve sonrası doğumlular. 18 yaşını doldurmuş olmak şart', 262), SOL, 926, an(kel, 'Yaşın') - b4 - 0.1)]))
    iki = an(kel, 'Bir iş yeri') - b5
    s.append((b5, 'kart', [ortala(reels.sigan_yazi('TEK HAKKIN VAR', [128, 116, 104], GEN, 1, R.vurgu), 560, 0.0),
                           ortala(yazi('1 iş yeri', 120, R.yazi), 800, iki, 'yukari'),
                           ortala(yazi('1 meslek', 120, R.yazi), 960, an(kel, 'bir meslek', b5) - b5, 'yukari')]))
    son_gun = an(kel, 'Son gün', b6) - b6
    s.append((b6, 'son', [ortala(serit('esube.iskur.gov.tr', 68, siyah, '#ffffff'), 1010, 0.1), ortala(serit('SON GÜN 28 ARALIK', 84, sari, siyah), 1122, son_gun),
                          ortala(serit('İş arayan tanıdığına gönder', 56, siyah, sari), 1266, an(kel, 'İş arayan', b6) - b6),
                          ortala(serit('kpsstercihi.com', 44, '#ffffff', siyah), 1362, an(kel, 'İş arayan', b6) - b6 + 0.3)]))
    return [(b, tur, o, (s[n + 1][0] if n + 1 < len(s) else son) - b) for n, (b, tur, o) in enumerate(s)]


def marka(im):
    """Sunucu sahnesinde sol üstte marka, altında yapay zekâ bilgisi."""
    logo = k.logo_kare(56)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((SOL - 16, 216, SOL + 330, 304), radius=20, fill='#ffffff')
    if logo is not None:
        im.paste(logo, (SOL, 232), logo)
    d.text((SOL + 72, 260), 'KPSS Tercihi', font=F(34, True), fill='#111111', anchor='lm')
    d.text((SAG, 1490), 'Sunucu yapay zekâ ile üretildi', font=F(28, True), fill='#ffffff', anchor='rm', stroke_width=3, stroke_fill='#111111')


def kareler(plan, klip):
    taban, toplam = reels.zemin(), sum(p[3] for p in plan)
    for f in range(int(toplam * FPS)):
        t = f / FPS
        no = max(n for n, p in enumerate(plan) if p[0] <= t)
        bas, tur, ogeler, _ = plan[no]
        im = taban.copy() if tur == 'kart' else klip.bastan(t) if tur == 'bas' else klip.gulus(t - bas)
        if tur == 'kart':
            d = ImageDraw.Draw(im)
            logo = k.logo_kare(56)
            if logo is not None:
                im.paste(logo, (SOL, 232), logo)
            d.text((SOL + 72, 260), 'KPSS Tercihi', font=F(34, True), fill=reels.R.yazi, anchor='lm')
        else:
            marka(im)
        for o in ogeler:
            o.ciz(im, t - bas + (reels.OTURMUS_KAYDIRMA if no == 0 else 0), 0.0)   # ilk kare = kapak: baştan dolu
        yield im


def yaz(plan, klip, ses, yol):
    """Önce sessiz görüntü, sonra ses: yerel ffmpeg ses filtresiyle boru girdisini birlikte işleyemiyor."""
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory() as g:
        goruntu, iz = Path(g) / 'v.mp4', Path(g) / 's.wav'
        p = subprocess.Popen([ff, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{VW}x{VH}', '-r', str(FPS), '-i', '-',
                              '-c:v', 'libx264', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-crf', '19', str(goruntu)], stdin=subprocess.PIPE)
        for im in kareler(plan, klip):
            p.stdin.write(im.tobytes())
        p.stdin.close()
        if p.wait():
            raise SystemExit('ffmpeg görüntüyü yazamadı')
        kos = lambda *x: subprocess.run([ff, '-y', '-loglevel', 'error', *map(str, x)], check=True)
        kos('-i', ses, '-af', f'loudnorm=I=-14:TP=-1.5:LRA=11,apad=pad_dur={SON_SURE + 1}', '-ar', 48000, iz)
        kos('-i', goruntu, '-i', iz, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', yol)


def main():
    a = argparse.ArgumentParser()
    for ad in ('sunucu', 'ses', 'kelimeler', 'cikti'):
        a.add_argument('--' + ad, required=True)
    a.add_argument('--kare', help='yalnız her sahnenin son karesini bu klasöre yaz')
    s = a.parse_args()
    reels.palet_sec('sari_siyah')
    kel = json.loads(Path(s.kelimeler).read_text(encoding='utf-8'))
    with wave.open(s.ses) as w:
        sure = w.getnframes() / w.getframerate()
    plan, klip = sahneler(kel, sure + SON_SURE), Klip(s.sunucu)
    if s.kare:
        Path(s.kare).mkdir(parents=True, exist_ok=True)
        anlar = {int((b + sr - 0.1) * FPS): n for n, (b, _, _, sr) in enumerate(plan, 1)}
        for f, im in enumerate(kareler(plan, klip)):
            if f in anlar:
                im.save(Path(s.kare) / f'{anlar[f]}.png')
        return
    yaz(plan, klip, s.ses, s.cikti)
    print(f'{s.cikti} {sure + SON_SURE:.1f} sn; sahneler: ' + ', '.join(f'{b:.1f}' for b, *_ in plan))


if __name__ == '__main__':
    main()
