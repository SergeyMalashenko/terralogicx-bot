(()=>{
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)],menu=$('#menu'),nav=$('#nav'),toc=$('.toc');
function toggle(on){nav.classList.toggle('open',on);menu.textContent=on?'Закрыть ×':'Меню ☰';menu.setAttribute('aria-expanded',on)}
menu.onclick=()=>toggle(!nav.classList.contains('open'));nav.onclick=()=>toggle(false);
document.addEventListener('keydown',e=>{if(e.key==='Escape')toggle(false)});
if(toc){
const b=toc.querySelector('button');b.onclick=()=>{const state=toc.classList.toggle('expanded');b.setAttribute('aria-expanded',state);b.textContent=state?'Свернуть содержание −':'Содержание +'};
toc.querySelectorAll('a').forEach(a=>a.onclick=()=>{if(toc.classList.contains('expanded'))b.click()});
}
const tabs=$$('.tabs button');
function choose(i){tabs.forEach((b,j)=>b.setAttribute('aria-pressed',i===j));$$('.faqbox>div').forEach((x,j)=>x.hidden=i!==j)}
tabs.forEach((b,i)=>b.onclick=()=>choose(i));
function deep(){if(!tabs.length)return;let h=location.hash.slice(1);const a={'kak-rabotaet':'how','chto-proveryaem':'scope',primer:'example','dva-etapa':'about',sravnenie:'prices',metodika:'about',author:'about','service-facts':'prices',situacii:'faq',voprosy:'faq'};
if(h==='voprosy'||h.startsWith('service-question-'))choose(1);
if(h==='situacii'||h.startsWith('land-situation-'))choose(0);
if(a[h])document.getElementById(a[h]).scrollIntoView()}
window.addEventListener('hashchange',deep);deep();
$$('[name=query]').forEach(q=>q.addEventListener('input',()=>{$$('[name=query]').forEach(p=>{if(q!==p){p.value=q.value;p.closest('form').querySelector('.err').textContent=''}})}));
if(location.protocol==='file:')$$('a[href]').forEach(a=>{if(a.protocol==='file:'&&a.pathname.endsWith('/'))a.pathname+='index.html'});
})();
