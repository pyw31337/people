// 조직 색인(orgs.html)·소속 링크: 정확히 1건이면 조직 상세, 동명이면 조직 검색, 모호하면 평문 유지(SDK 규칙).
(function(){
  var SDK='https://pyw31337.github.io/lets-sdk/sdk/lets-entity.js?v=20261230';
  function mark(){
    document.querySelectorAll('a[href*="/news/e/"][href*="career"],a[href*="/news/entity.html"]').forEach(function(el){
      if(el.dataset.letsEntity) return;
      var name=(el.textContent||'').trim(); if(!name) return;
      el.dataset.letsEntity='org'; el.dataset.name=name;
    });
    document.querySelectorAll('[data-affiliation],.affiliation-chip,.org-chip').forEach(function(el){
      if(el.dataset.letsEntity) return;
      var name=(el.getAttribute('data-affiliation')||el.textContent||'').trim(); if(!name) return;
      el.dataset.letsEntity='org'; el.dataset.name=name;
    });
    if(window.LetsEntity) window.LetsEntity.enhance(document);
  }
  function load(){
    if(window.LetsEntity){ mark(); return; }
    var s=document.createElement('script'); s.src=SDK; s.defer=true; s.onload=mark; document.head.appendChild(s);
  }
  var mo=new MutationObserver(function(){ mark(); });
  function start(){ load(); mark(); mo.observe(document.body,{childList:true,subtree:true}); setTimeout(function(){mo.disconnect();},15000); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
