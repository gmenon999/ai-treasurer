/* Reader rating (owner, 1 Dec 2026). Reader triggered only: a side tab on desktop and a footer
   link on every screen. Score only, sent to Netlify Forms ("site-rating"; the static copy that
   Netlify detects is rating-form.html). Results are never shown on the site. One rating per
   browser per 90 days. Council review: claude/council-review-reader-rating-widget-2026-12-01.md */
(function(){
  if (window.__aitRating) return; window.__aitRating = 1;
  var NAV='#0D1A2C',NAVY='#14263F',MID='#1B3150',SOFT='#3B4A60',GOLD='#B08D3C',GOLDL='#D9B867';
  var SANS='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif';
  var css=''+
  '.rt-tab{position:fixed;right:0;top:50%;transform:translateY(-50%) rotate(180deg);writing-mode:vertical-rl;z-index:40;background:'+NAV+';color:#fff;border:1px solid rgba(255,255,255,.18);border-right:0;padding:14px 9px;font:600 13px/1 '+SANS+';letter-spacing:.04em;cursor:pointer}'+
  '.rt-tab:hover{background:'+MID+'}'+
  '.rt-foot{background:none;border:0;padding:0;font:inherit;color:inherit;text-decoration:underline;cursor:pointer}'+
  '.rt-scrim{position:fixed;inset:0;background:rgba(5,20,36,.55);z-index:60;display:none}'+
  '.rt-box{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);width:min(520px,calc(100% - 32px));background:#fff;color:'+NAVY+';z-index:61;display:none;padding:28px 24px 22px;border-top:3px solid '+GOLD+';box-sizing:border-box;font-family:'+SANS+'}'+
  '.rt-on .rt-scrim,.rt-on .rt-box{display:block}'+
  '.rt-x{position:absolute;top:8px;right:8px;width:44px;height:44px;border:0;background:none;font-size:26px;line-height:1;color:'+SOFT+';cursor:pointer}'+
  '.rt-box h2{margin:0 0 18px;font:700 20px/1.3 '+SANS+';text-align:center;color:'+NAVY+';letter-spacing:0}'+
  '.rt-row{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}'+
  '.rt-face{background:none;border:0;padding:6px 0;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:6px;color:'+NAVY+';font:600 14px '+SANS+'}'+
  '.rt-face svg{width:44px;height:44px;fill:none;stroke:currentColor;stroke-width:1.4;stroke-linecap:round}'+
  '.rt-face .d{fill:currentColor;stroke:none}'+
  '.rt-face:hover svg,.rt-face:focus-visible svg{stroke:'+GOLD+'}.rt-face:hover .d,.rt-face:focus-visible .d{fill:'+GOLD+'}'+
  '.rt-face:hover svg .o{fill:rgba(217,184,103,.15)}'+
  '.rt-face:focus-visible{outline:3px solid '+GOLDL+';outline-offset:2px}'+
  '.rt-ends{display:flex;justify-content:space-between;margin-top:10px;font:600 12px '+SANS+';letter-spacing:.08em;text-transform:uppercase;color:'+SOFT+'}'+
  '.rt-note{margin:14px 0 0;text-align:center;font:13px/1.4 '+SANS+';color:'+SOFT+'}'+
  '.rt-thanks{display:none;text-align:center}.rt-done .rt-ask{display:none}.rt-done .rt-thanks{display:block}'+
  '.rt-thanks h2{margin-bottom:8px}.rt-thanks p{margin:0;font:15px/1.5 '+SANS+';color:'+SOFT+'}'+
  '@media (max-width:760px){.rt-tab{display:none}.rt-box{top:auto;bottom:24px;transform:translateX(-50%)}.rt-bar .rt-box{bottom:96px}.rt-face svg{width:40px;height:40px}}';
  var faces=[['M8.5 16.8c1.1-1.7 2.3-2.5 3.5-2.5s2.4.8 3.5 2.5','Not useful'],['M9 16c1-1 2-1.5 3-1.5s2 .5 3 1.5','Of little use'],['M9 15.4c1-.4 2-.6 3-.6s2 .2 3 .6','Somewhat useful'],['M9 15h6','Fairly useful'],['M9 14.6c1 .7 2 1 3 1s2-.3 3-1','Useful'],['M8.5 14c1 1.6 2.2 2.4 3.5 2.4s2.5-.8 3.5-2.4','Very useful']];
  function init(){
    var rated=false; try{ rated = Date.now()-(+localStorage.getItem('aitRated')||0) < 7776000000; }catch(e){}
    if (rated) return;
    var st=document.createElement('style'); st.textContent=css; document.head.appendChild(st);
    var btns=faces.map(function(f,i){return '<button type="button" class="rt-face" data-v="'+(i+1)+'" aria-label="'+(i+1)+' of 6, '+f[1]+'"><svg viewBox="0 0 24 24" aria-hidden="true"><circle class="o" cx="12" cy="12" r="10"/><circle class="d" cx="9" cy="10" r=".9"/><circle class="d" cx="15" cy="10" r=".9"/><path d="'+f[0]+'"/></svg><span>'+(i+1)+'</span></button>';}).join('');
    var w=document.createElement('div');
    w.innerHTML='<button type="button" class="rt-tab" data-rate>Rate this site</button>'+
      '<div class="rt-scrim" data-rt-close></div>'+
      '<div class="rt-box" role="dialog" aria-modal="true" aria-labelledby="rt-h">'+
      '<button type="button" class="rt-x" aria-label="Close" data-rt-close>&times;</button>'+
      '<form name="site-rating" class="rt-ask"><input type="hidden" name="form-name" value="site-rating"><input type="hidden" name="page"><input type="hidden" name="score"><p hidden><label>Leave blank <input name="company" tabindex="-1" autocomplete="off"></label></p>'+
      '<h2 id="rt-h">How useful is this site?</h2><div class="rt-row">'+btns+'</div>'+
      '<div class="rt-ends"><span>Not useful</span><span>Very useful</span></div>'+
      '<p class="rt-note">Your score only. No name or email.</p></form>'+
      '<div class="rt-thanks"><h2>Thank you</h2><p>Your rating helps shape what comes next.</p></div></div>';
    while (w.firstChild) document.body.appendChild(w.firstChild);
    var fp=document.querySelector('footer p');
    if (fp){ var a=fp.querySelector('a[href$="#about"]'); var b=document.createElement('button'); b.type='button'; b.className='rt-foot'; b.setAttribute('data-rate',''); b.textContent='Rate this site';
      if (a){ a.insertAdjacentText('afterend',' · '); a.nextSibling.after(b); } else { fp.insertBefore(document.createTextNode(' · '),fp.firstChild); fp.insertBefore(b,fp.firstChild); } }
    var body=document.body, box=document.querySelector('.rt-box'), f=box.querySelector('form'), last=null;
    function show(){ var tb=document.querySelector('.tabbar'); body.classList.toggle('rt-bar', !!(tb && getComputedStyle(tb).display!=='none')); last=document.activeElement; body.classList.add('rt-on'); box.querySelector('.rt-face').focus(); }
    function hide(){ body.classList.remove('rt-on'); if (last && last.focus) try{last.focus();}catch(e){} }
    function gone(){ document.querySelectorAll('[data-rate]').forEach(function(x){ if (x.previousSibling && x.previousSibling.nodeType===3 && x.className==='rt-foot') x.previousSibling.textContent=x.previousSibling.textContent.replace(/ · $/,''); x.remove(); }); }
    document.querySelectorAll('[data-rate]').forEach(function(x){ x.addEventListener('click', show); });
    document.querySelectorAll('[data-rt-close]').forEach(function(x){ x.addEventListener('click', hide); });
    document.addEventListener('keydown', function(e){ if (e.key==='Escape' && body.classList.contains('rt-on')) hide(); });
    box.querySelectorAll('.rt-face').forEach(function(x){ x.addEventListener('click', function(){
      f.score.value=x.getAttribute('data-v'); f.page.value=location.pathname+location.hash;
      try{ fetch('/', {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body:new URLSearchParams(new FormData(f)).toString()}).catch(function(){}); }catch(e){}
      try{ localStorage.setItem('aitRated', String(Date.now())); }catch(e){}
      box.classList.add('rt-done'); box.querySelector('.rt-x').focus();
      setTimeout(function(){ hide(); gone(); }, 2500);
    }); });
  }
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
