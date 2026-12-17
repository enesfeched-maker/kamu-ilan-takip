'use strict';
/* Bölüm kutusu: yazdıkça süzülen liste (tarayıcının datalist'i ekranı kaplıyordu). Kullananlar: acilan.js ve ../bolum/bolum.js.
   kur(inp, ul, {liste, yazi, bos}): liste() → adlar; yazi(ad) → görünen yazı; bos → boş seçimin yazısı (yoksa o satır çıkmaz). */
window.BolumKutusu=(function(){
  const kucuk=s=>String(s||'').toLocaleLowerCase('tr').replace(/\s+/g,' ').trim();
  /* Türkçe harf farkı aranmaz ("isletme" → İşletme). */
  const bellek=new Map(),cevir=s=>kucuk(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ı/g,'i');
  const sade=a=>{let v=bellek.get(a);if(v==null)bellek.set(a,v=cevir(a));return v;};
  /* Yazılan kelimelerin hepsini içeren adlar; yazılanla başlayanlar önce. */
  function eslesen(metin,liste){
    const q=cevir(metin),k=q.split(' '),bas=a=>sade(a).startsWith(q)?0:1;
    return liste.filter(a=>k.every(w=>sade(a).includes(w))).sort((a,b)=>bas(a)-bas(b));
  }
  function kur(inp,ul,{liste,yazi=a=>a,bos=''}){
    const kok=inp.parentElement,E=(c,y)=>{const n=document.createElement('li');n.className=c;n.textContent=y;return n;};
    let acik=false,aktif=-1,yeniOdak=false;
    function kapat(){acik=false;aktif=-1;ul.hidden=true;kok.classList.remove('acik');inp.setAttribute('aria-expanded','false');inp.removeAttribute('aria-activedescendant');}
    function oge(a,n){
      const deger=a?yazi(a):'',secili=kucuk(inp.value)===kucuk(deger),li=E('secim-oge'+(secili?' secili':''),deger||bos);
      li.id=ul.id+'-'+n;li.setAttribute('role','option');li.setAttribute('aria-selected',String(secili));li.onclick=()=>{inp.value=deger;kapat();};return li;
    }
    function ac(suz){
      const hepsi=liste();if(!hepsi.length)return;
      const l=suz&&kucuk(inp.value)?eslesen(inp.value,hepsi):bos?['',...hepsi]:hepsi;
      ul.replaceChildren(...(l.length?l.map(oge):[E('secim-yok','Eşleşme yok')]));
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
    /* Liste sonradan yüklendiyse ve kullanıcı kutudaysa açılır. */
    return {kapat,yenile:()=>{kapat();if(document.activeElement===inp)ac(!!inp.value);}};
  }
  return {kur,eslesen};
})();
