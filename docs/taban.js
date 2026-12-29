'use strict';
/* /kpss-taban-puanlari/: mezuniyet seçimi, puan karşılaştırması, kadro arama ve sıralama.
   Sayılar sayfanın kendisinden okunur; yazılan puan hiçbir yere gönderilmez. */
(function () {
  var paneller = [].slice.call(document.querySelectorAll('.tp-panel')), dugmeler = [].slice.call(document.querySelectorAll('.tp-duzey .tab'));
  if (!paneller.length) return;
  var TUR = { lisans: 'P3', onlisans: 'P93', ortaogretim: 'P94' }, AD = { lisans: 'lisans', onlisans: 'önlisans', ortaogretim: 'ortaöğretim' };
  var form = document.querySelector('.tp-form'), giris = document.getElementById('tp-puan'), sonuc = document.querySelector('.tp-sonuc'), acik = '', durum = {};
  document.documentElement.classList.add('tp-js');
  form.hidden = false;
  function oku(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } }
  function yaz(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* depolama kapalı */ } }
  function el(t, x) { var n = document.createElement(t); n.textContent = x; return n; }
  function kucuk(s) { return String(s || '').toLocaleLowerCase('tr').trim(); }
  function tam(n) { return n.toLocaleString('tr-TR'); }
  function puan() { var s = giris.value.trim(); if (!/^\d{2,3}([.,]\d{1,5})?$/.test(s)) return 0; var p = parseFloat(s.replace(',', '.')); return p <= 100 ? p : 0; }

  paneller.forEach(function (p) {
    var t = p.querySelector('.tp-tablo'), govde = t.tBodies[0];
    var d = durum[p.dataset.duzey] = {
      p: p, t: t, govde: govde, alt: Number(t.dataset.alt), ilk: Number(t.dataset.ilk), hepsi: false,
      ara: p.querySelector('.tp-ara-kutu'), sira: p.querySelector('.tp-sira select'), dugme: p.querySelector('.tp-hepsi'), yok: p.querySelector('.tp-yok'),
      satir: [].map.call(govde.rows, function (r) {
        var m = r.dataset.m ? r.dataset.m.split(' ').map(Number) : [], k = r.querySelector('small');
        return { r: r, ad: r.dataset.ad, k: Number(r.dataset.k), m: m, kucuk: k, yazi: k.textContent, yeten: 0 };
      })
    };
    d.ara.oninput = function () { tablo(d); };
    d.sira.onchange = function () { tablo(d); };
    d.dugme.onclick = function () { d.hepsi = true; tablo(d); };
  });

  /* Puanı açıklanmayan kadro iki sıralamada da sona kalır. */
  function sirala(s, a, b) {
    if (s === 'd' || s === 'y') {
      if (!a.m.length || !b.m.length) return b.m.length - a.m.length;
      return s === 'd' ? a.m[0] - b.m[0] : b.m[0] - a.m[0];
    }
    return s === 'a' ? 0 : b.k - a.k;
  }

  function tablo(d) {
    var x = puan(), q = kucuk(d.ara.value).split(/\s+/).filter(Boolean), s = d.sira.value, gorunen = 0, uyan = 0;
    d.satir.forEach(function (o) {
      o.yeten = x ? o.m.filter(function (m) { return x >= m; }).length : 0;
      o.r.classList.toggle('yeter', !!o.yeten);
      o.r.classList.toggle('uzak', !!x && !o.yeten);
      o.kucuk.textContent = !o.yeten ? o.yazi : o.yazi + ', ' + (o.yeten < o.m.length ? tam(o.yeten) + ' tanesine ' : o.yeten > 1 ? 'hepsine ' : '') + 'puanın yetiyor';
      var bar = o.r.querySelector('.tp-bar'), im = bar && bar.querySelector('u');
      if (im) im.remove();
      if (bar && x >= d.alt) { im = document.createElement('u'); im.style.left = (x - d.alt) / (100 - d.alt) * 100 + '%'; bar.append(im); }
    });
    d.satir.slice().sort(function (a, b) {
      return (x ? !!b.yeten - !!a.yeten : 0) || sirala(s, a, b) || a.ad.localeCompare(b.ad, 'tr');
    }).forEach(function (o) {
      var uygun = q.every(function (k) { return o.ad.indexOf(k) >= 0; });
      if (uygun) uyan++;
      o.r.hidden = !uygun || (!d.hepsi && !q.length && gorunen >= d.ilk);
      if (!o.r.hidden) gorunen++;
      d.govde.append(o.r);
    });
    d.dugme.hidden = gorunen >= uyan;
    d.yok.hidden = uyan > 0;
    d.t.parentNode.hidden = !uyan;
  }

  function ciz() {
    var d = durum[acik], x = puan(), toplam = 0, yeten = 0;
    tablo(d);
    [].forEach.call(d.p.querySelectorAll('.tp-sutun'), function (c) {
      var oran = !x ? 100 : Math.max(0, Math.min(100, (x - Number(c.dataset.alt)) / 5 * 100));
      c.style.setProperty('--sutun', oran === 100 ? 'var(--lime)' : oran === 0 ? 'var(--surface-3)' : 'linear-gradient(90deg,var(--lime) ' + oran + '%,var(--surface-3) ' + oran + '%)');
    });
    sonuc.hidden = !x;
    if (!x) return;
    d.satir.forEach(function (o) { toplam += o.m.length; yeten += o.yeten; });
    var a = el('a', 'Tercih robotunda gör →');
    a.href = '../puanlar/#' + acik + '-' + giris.value.trim();
    sonuc.replaceChildren(tam(toplam) + ' ' + AD[acik] + ' kadrosunun ', el('strong', tam(yeten)), ' tanesine puanın yetiyor. Kadronun istediği bölüm ve belgeler ayrıca aranır.', a);
  }

  function ac(d) {
    acik = d;
    paneller.forEach(function (p) { p.classList.toggle('acik', p.dataset.duzey === d); });
    dugmeler.forEach(function (b) { if (b.dataset.duzey === d) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); });
    ciz();
  }
  dugmeler.forEach(function (b) {
    b.onclick = function (e) {
      e.preventDefault();
      try { history.replaceState(null, '', '#' + b.dataset.duzey); } catch (x) { /* gerekmez */ }
      yaz('kit-puan-duzey', b.dataset.duzey);
      ac(b.dataset.duzey);
    };
  });
  giris.oninput = ciz;
  form.onsubmit = function (e) { e.preventDefault(); ciz(); giris.blur(); };

  /* Açılış: adresteki mezuniyet, yoksa profil, yoksa son seçim. Profildeki puan aynı mezuniyetteyse kutuya yazılır. */
  var pr = oku('kit-profil'), hash = location.hash.slice(1), kayitli = oku('kit-puan-duzey');
  if (!pr || pr.v !== 1 || pr.atlandi === true || !durum[pr.ogrenim]) pr = null;
  var ilk = durum[hash] ? hash : pr ? pr.ogrenim : durum[kayitli] ? kayitli : paneller[0].dataset.duzey;
  if (pr && pr.ogrenim === ilk && typeof pr.puan === 'number' && pr.puan > 0 && pr.puan <= 100 && (!pr.puan_turu || pr.puan_turu === TUR[ilk])) giris.value = pr.puan.toLocaleString('tr-TR', { maximumFractionDigits: 5 });
  ac(ilk);
})();
