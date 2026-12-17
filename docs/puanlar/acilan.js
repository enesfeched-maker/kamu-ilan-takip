'use strict';
/* KPSS merkezi atama kadroları (bot/acilan_kadrolar.py): puan, bölüm, il ve ünvana göre süzme + 30'luk tercih listesi.
   Veri: acilan-<dönem>.json. Eşleme kuralı puanlar.js'deki bolumDurumu ile aynıdır. */
(function(){
  const kap=document.getElementById('kadrolar');if(!kap)return;
  const $=id=>document.getElementById(id);
  const ILK=40,SINIR=2,EN_COK=30;
  let veri=null,duzey='lisans',bolumListesi=[],gorunen=ILK,aranan=false;
  const E=(t,c,y)=>{const n=document.createElement(t);if(c)n.className=c;if(y!=null)n.textContent=y;return n;};
  const kucuk=s=>String(s||'').toLocaleLowerCase('tr').replace(/\s+/g,' ').trim();
  const ad=s=>kucuk(s).split(' ').map((w,n)=>n&&/^(ve|ile|veya)$/.test(w)?w:w.replace(/(^|[-("./])([a-zçğıöşü])/g,(_,a,b)=>a+b.toLocaleUpperCase('tr'))).join(' ').replace(/^Kit Söz/,'KİT söz');
  const puanYaz=p=>p.toLocaleString('tr-TR',{minimumFractionDigits:2,maximumFractionDigits:2});
  const A=p=>{try{if(window.kpssA)window.kpssA('tikla',p);}catch(_e){}};
  const oku=(k,f)=>{try{const v=JSON.parse(localStorage.getItem(k));return v==null?f:v;}catch(_e){return f;}};
  const yaz=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v));}catch(_e){}};

  /* ---- tercih listem (yalnız bu tarayıcıda) ---- */
  const anahtar=()=>'kit-tercih-'+veri.donem;
  let liste=[];
  const kadroBul=kod=>{for(const d in veri.kadrolar){const k=veri.kadrolar[d].find(x=>x.k===kod);if(k)return k;}return null;};
  function listeCiz(){
    const kutu=$('ac-liste');kutu.replaceChildren();kutu.hidden=!liste.length;if(!liste.length)return;
    kutu.append(E('h3',null,'Tercih listem ('+liste.length+'/'+EN_COK+')'));
    const ol=E('ol','ac-listem');
    liste.forEach((kod,n)=>{
      const k=kadroBul(kod);if(!k)return;
      const li=E('li'),y=E('span',null,kod+' · '+ad(k.u)+', '+ad(k.ku)+', '+ad(k.il));
      const yukari=E('button','ac-kucuk','↑'),sil=E('button','ac-kucuk','Çıkar');
      yukari.type=sil.type='button';yukari.setAttribute('aria-label',kod+' kodunu yukarı taşı');sil.setAttribute('aria-label',kod+' kodunu listeden çıkar');
      yukari.disabled=n===0;
      yukari.onclick=()=>{liste.splice(n-1,0,liste.splice(n,1)[0]);kaydet();};
      sil.onclick=()=>{liste.splice(n,1);kaydet();ciz();};
      li.append(y,yukari,sil);ol.append(li);
    });
    const kop=E('button','btn btn-ikinci','Kodları kopyala');kop.type='button';
    kop.onclick=async()=>{try{await navigator.clipboard.writeText(liste.join('\n'));kop.textContent='Kopyalandı';}catch(_e){kop.textContent='Kopyalanamadı';}setTimeout(()=>{kop.textContent='Kodları kopyala';},2000);A({a:'tercih_liste',x:'kopyala',n:liste.length});};
    kutu.append(ol,kop,E('p','muted','Bu liste yalnız bu tarayıcıda durur. Tercihini ÖSYM’nin ais.osym.gov.tr adresinden yaparsın.'));
  }
  function kaydet(){yaz(anahtar(),liste);listeCiz();}

  /* ---- süzme ---- */
  function bolumler(){return [...new Set(Object.values(veri.bolum[duzey]))].sort((a,b)=>a.localeCompare(b,'tr'));}
  /* Yazılan metin bir bölümün tam adıysa ("İşletme / İşletmecilik" içindeki tek ad da sayılır) kesin sonuç; değilse kelimelerin hepsini içeren bölümler, yazılanla başlayanlar önce. */
  function bolumSec(metin){
    const q=kucuk(metin);if(!q)return null;
    const tam=bolumListesi.filter(a=>kucuk(a)===q||kucuk(a).split(' / ').includes(q));
    if(tam.length)return {adlar:tam,kesin:true};
    const l=eslesen(metin);return {adlar:l,kesin:l.length===1};
  }
  /* Türkçe harf farkı aranmaz ("isletme" → İşletme). */
  const sade=s=>kucuk(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ı/g,'i');
  function eslesen(metin){
    const q=sade(metin),bas=a=>sade(a).startsWith(q)?0:1;
    return bolumListesi.filter(a=>q.split(' ').every(w=>sade(a).includes(w))).sort((a,b)=>bas(a)-bas(b));
  }

  /* ---- bölüm kutusu: yazdıkça süzülen liste (tarayıcının datalist'i ekranı kaplıyordu) ---- */
  const bolumKutusu=(function(){
    const inp=$('ac-bolum'),ul=$('ac-bolumler'),kok=inp.parentElement;
    let acik=false,aktif=-1,yeniOdak=false;
    function kapat(){acik=false;aktif=-1;ul.hidden=true;kok.classList.remove('acik');inp.setAttribute('aria-expanded','false');inp.removeAttribute('aria-activedescendant');}
    function oge(a,n){
      const deger=a?ad(a):'',secili=kucuk(inp.value)===kucuk(deger),li=E('li','secim-oge'+(secili?' secili':''),deger||'Tüm bölümler');
      li.id='ac-b'+n;li.setAttribute('role','option');li.setAttribute('aria-selected',String(secili));li.onclick=()=>{inp.value=deger;kapat();};return li;
    }
    function ac(suz){
      if(!veri)return;
      const l=suz&&kucuk(inp.value)?eslesen(inp.value):['',...bolumListesi];
      ul.replaceChildren(...(l.length?l.map(oge):[E('li','secim-yok','Eşleşme yok')]));
      acik=true;aktif=-1;ul.hidden=false;kok.classList.add('acik');inp.setAttribute('aria-expanded','true');inp.removeAttribute('aria-activedescendant');
      const s=suz?null:ul.querySelector('.secili');ul.scrollTop=s?s.offsetTop-ul.clientHeight/2:0;
    }
    function git(yon){
      const l=ul.querySelectorAll('[role=option]');if(!l.length)return;
      if(l[aktif])l[aktif].classList.remove('aktif');
      aktif=aktif<0?(yon>0?0:l.length-1):(aktif+yon+l.length)%l.length;
      l[aktif].classList.add('aktif');l[aktif].scrollIntoView({block:'nearest'});inp.setAttribute('aria-activedescendant',l[aktif].id);
    }
    ul.onmousedown=e=>e.preventDefault();   // seçim ve kaydırma sırasında odak kutuda kalır
    inp.addEventListener('focus',()=>{yeniOdak=true;ac(false);});
    inp.addEventListener('click',()=>{if(!acik){ac(false);yeniOdak=true;}if(yeniOdak)inp.select();yeniOdak=false;});
    inp.addEventListener('input',()=>ac(true));
    inp.addEventListener('blur',kapat);
    inp.addEventListener('keydown',e=>{
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(!acik)ac(false);git(e.key==='ArrowDown'?1:-1);}
      else if(e.key==='Enter'&&acik&&aktif>=0){e.preventDefault();ul.querySelectorAll('[role=option]')[aktif].click();}
      else if(e.key==='Escape'&&acik){e.preventDefault();kapat();}
    });
    return {kapat};
  })();
  /* 'uygun' | 'kismi' (aynı adlı program kodlarının yalnız bir kısmı) | 'belirsiz' (kılavuzda kod yok) | null */
  function bolumDurumu(k,kodlar){
    if(!k.o.length)return 'belirsiz';
    const kabul=new Set();let soru=false;
    for(const o of k.o){const b=(veri.nit[duzey][o]||{}).b||[];if(b.includes('?'))soru=true;
      for(const s of kodlar)if(b.includes('*')||b.some(e=>e===s||e.endsWith('-*')&&s.startsWith(e.slice(0,-1))))kabul.add(s);}
    return kabul.size===kodlar.length?'uygun':kabul.size?'kismi':soru?'belirsiz':null;
  }
  const NOT={belirsiz:'Bölüm şartını kılavuzdan kontrol et.',kismi:'Aynı adlı programların yalnız bir kısmı kabul ediliyor; diplomandaki program kodunu kılavuzdan kontrol et.'};
  const ROZET={yeter:['guclu','Geçmiş tabanı geçiyorsun'],sinir:['sinirda','Geçmiş tabana yakınsın'],yok:['uygun','Geçmiş taban yok'],dusuk:['uygun','Geçmiş taban daha yüksek']};
  const SIRA={yeter:0,sinir:1,yok:2,dusuk:3};

  function satir(k,durum,bd){
    const li=E('li');
    if(durum)li.append(E('span','rozet '+ROZET[durum][0],ROZET[durum][1]));else li.append(E('span','rozet','Kod '+k.k));
    const orta=E('div');orta.append(E('h3',null,ad(k.u)));
    const ilce=k.ic&&k.ic!=='TÜM İLÇELER'&&k.ic!=='MERKEZ'?' / '+ad(k.ic):'';
    orta.append(E('p',null,ad(k.ku)+' · '+ad(k.il)+ilce+' · '+k.n+' kişi · '+ad(k.is)));
    if(durum)orta.append(E('p',null,'ÖSYM kodu: '+k.k));
    if(NOT[bd])orta.append(E('p','bolum-not',NOT[bd]));
    const det=E('details','ac-sart');det.append(E('summary',null,k.s.length?'Öğrenim ve '+k.s.length+' ek şart':'Öğrenim şartı'));
    const ul=E('ul');
    for(const o of k.o)ul.append(E('li',null,o+': '+((veri.nit[duzey][o]||{}).m||'')));
    for(const s of k.s)ul.append(E('li',null,s+': '+(veri.sart[s]||'')));
    if(!ul.children.length)ul.append(E('li',null,'Şartlar kılavuzda yazıyor.'));
    det.append(ul);orta.append(det);
    const sag=E('div','robot-puan');
    if(k.tb){const t=E('div');t.append(E('strong',null,puanYaz(k.tb[1])),E('span',null,k.tb[0].replace('-','/')+' taban puanı'));sag.append(t);}
    const var_=liste.includes(k.k),ek=E('button','ac-kucuk',var_?'Listemde':'Listeme ekle');ek.type='button';ek.setAttribute('aria-pressed',String(var_));
    ek.onclick=()=>{
      const n=liste.indexOf(k.k);
      if(n>=0)liste.splice(n,1);else if(liste.length>=EN_COK){ek.textContent='Liste dolu (30)';return;}else{liste.push(k.k);A({a:'tercih_liste',x:'ekle',n:liste.length});}
      const simdi=liste.includes(k.k);ek.textContent=simdi?'Listemde':'Listeme ekle';ek.setAttribute('aria-pressed',String(simdi));kaydet();
    };
    sag.append(ek);li.append(orta,sag);return li;
  }

  function ciz(){
    const kutu=$('ac-sonuc');if(!veri||!aranan){kutu.replaceChildren();return;}
    const puan=parseFloat(String($('ac-puan').value).replace(',','.')),il=$('ac-il').value,ara=kucuk($('ac-ara').value).split(' ').filter(Boolean);
    const sec=bolumSec($('ac-bolum').value);
    kutu.replaceChildren();
    if(sec&&!sec.adlar.length){kutu.append(E('p','not','Bu adla bölüm bulunamadı. Kılavuzdaki adını yazmayı dene.'));return;}
    if(sec&&!sec.kesin){
      kutu.append(E('p',null,'Hangi bölüm?'));const d=E('div','aranan-cip');
      for(const a of sec.adlar.slice(0,24)){const b=E('button','cip',ad(a));b.type='button';b.onclick=()=>{$('ac-bolum').value=ad(a);gorunen=ILK;ciz();};d.append(b);}
      kutu.append(d);if(sec.adlar.length>24)kutu.append(E('p','muted','Listeyi daraltmak için bölümün adını biraz daha yaz.'));return;
    }
    const kodlar=sec?Object.entries(veri.bolum[duzey]).filter(([,a])=>sec.adlar.includes(a)).map(([k])=>k):null,sonuc=[];
    for(const k of veri.kadrolar[duzey]){
      if(il&&k.il!==il)continue;
      const metin=kucuk(k.u+' '+k.ku+' '+k.il);if(!ara.every(a=>metin.includes(a)))continue;
      const bd=kodlar?bolumDurumu(k,kodlar):null;if(kodlar&&!bd)continue;
      const durum=!(puan>0)?null:!k.tb?'yok':puan>=k.tb[1]?'yeter':puan>=k.tb[1]-SINIR?'sinir':'dusuk';
      sonuc.push({k,bd,durum});
    }
    const taban=x=>x.k.tb?x.k.tb[1]:0;
    sonuc.sort((a,b)=>(puan>0?SIRA[a.durum]-SIRA[b.durum]||(a.durum==='dusuk'?taban(a)-taban(b):taban(b)-taban(a)):0)||b.k.n-a.k.n||a.k.k.localeCompare(b.k.k));
    const kisi=sonuc.reduce((t,x)=>t+x.k.n,0),ozet=E('div','robot-ozet');
    ozet.append(E('span',null,kisi.toLocaleString('tr-TR')+' kişilik '+sonuc.length.toLocaleString('tr-TR')+' kadro'));
    if(puan>0)ozet.append(E('span',null,sonuc.filter(x=>x.durum==='yeter').length+' kadroda geçmiş tabanı geçiyorsun'));
    kutu.append(ozet);
    if(!sonuc.length){kutu.append(E('p','muted','Bu seçimle kadro yok. İl ya da kadro filtresini boş bırakıp yeniden dene.'));return;}
    const ol=E('ol','robot-liste ac-kadrolar');for(const x of sonuc.slice(0,gorunen))ol.append(satir(x.k,x.durum,x.bd));kutu.append(ol);
    if(sonuc.length>gorunen){const b=E('button','btn btn-ikinci ac-daha','Daha fazla göster ('+(sonuc.length-gorunen)+')');b.type='button';b.onclick=()=>{gorunen+=ILK;ciz();};kutu.append(b);}
    kutu.append(E('p','muted','Geçmiş taban, aynı kurum, il ve ünvanda aynı şartla açılan son kadronun puanıdır. Bu dönemin tabanı tercihlere göre değişir.'));
  }

  function duzeyAc(d){
    duzey=d;for(const b of document.querySelectorAll('#ac-duzey .tab')){const s=b.dataset.duzey===d;b.classList.toggle('secili',s);b.setAttribute('aria-pressed',String(s));}
    bolumListesi=bolumler();bolumKutusu.kapat();
    const il=$('ac-il'),eski=il.value,iller=[...new Set(veri.kadrolar[d].map(k=>k.il))].sort((a,b)=>a.localeCompare(b,'tr'));
    il.replaceChildren(new Option('Tüm iller',''),...iller.map(x=>new Option(ad(x),x)));il.value=iller.includes(eski)?eski:'';
    gorunen=ILK;
  }

  fetch(kap.dataset.veri,{cache:'no-cache'}).then(r=>{if(!r.ok)throw 0;return r.json();}).then(v=>{
    veri=v;liste=oku(anahtar(),[]);liste=Array.isArray(liste)?liste.filter(x=>typeof x==='string'&&kadroBul(x)).slice(0,EN_COK):[];
    const q=new URLSearchParams(location.search),p=oku('kit-profil',null)||{};
    const ilk=[q.get('duzey'),p.ogrenim].find(x=>x&&v.kadrolar[x])||'lisans';duzeyAc(ilk);listeCiz();
    if(p.ogrenim===ilk){if(typeof p.puan==='number'&&p.puan>0&&p.puan<=100)$('ac-puan').value=p.puan.toLocaleString('tr-TR',{maximumFractionDigits:5});if(typeof p.bolum==='string'&&p.bolum&&(bolumSec(p.bolum)||{}).kesin)$('ac-bolum').value=ad(p.bolum);}
    if(q.get('bolum'))$('ac-bolum').value=q.get('bolum').slice(0,80);
    if(q.get('bolum')||$('ac-puan').value){aranan=true;ciz();}
  }).catch(()=>{$('ac-sonuc').replaceChildren(E('p','not','Kadro listesi yüklenemedi. Sayfayı yenile.'));});
  for(const b of document.querySelectorAll('#ac-duzey .tab'))b.onclick=()=>{if(!veri)return;duzeyAc(b.dataset.duzey);$('ac-bolum').value='';ciz();};
  document.addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[data-bolum]');if(!a||!veri)return;
    duzeyAc(a.dataset.duzey);$('ac-bolum').value=ad(a.dataset.bolum);$('ac-ara').value='';aranan=true;A({a:'kadro_ara',x:'bolum'});ciz();});
  $('ac-form').onsubmit=e=>{e.preventDefault();bolumKutusu.kapat();if(!veri)return;aranan=true;gorunen=ILK;A({a:'kadro_ara',x:duzey});ciz();};
})();