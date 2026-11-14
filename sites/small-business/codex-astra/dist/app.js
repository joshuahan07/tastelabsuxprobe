const items = [
 {name:'Honey Oat Latte',price:'5.50',type:'coffee',image:'https://images.unsplash.com/photo-1541167760496-1628856ab772?auto=format&fit=crop&w=700&q=85',description:'Espresso, silky oat milk, and a little honey.',badge:'HOUSE FAVORITE'},
 {name:'The Everyday Flat White',price:'4.50',type:'coffee',image:'https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?auto=format&fit=crop&w=700&q=85',description:'A double shot with velvety steamed milk.'},
 {name:'Butter Croissant',price:'4.00',type:'bakery',image:'https://images.unsplash.com/photo-1555507036-ab1f4038808a?auto=format&fit=crop&w=700&q=85',description:'Golden, flaky, and worth every crumb.',badge:'FRESHLY BAKED'},
 {name:'Slow-Steeped Cold Brew',price:'4.75',type:'coffee',image:'https://images.unsplash.com/photo-1517701550927-30cf4ba1dba5?auto=format&fit=crop&w=700&q=85',description:'Smooth, chocolatey coffee, poured over ice.'},
 {name:'Vanilla Matcha',price:'5.25',type:'other',image:'https://images.unsplash.com/photo-1515823064-d6e0c04616a7?auto=format&fit=crop&w=700&q=85',description:'Earthy matcha, milk, and a hint of vanilla.'},
 {name:'Blueberry Muffin',price:'3.75',type:'bakery',image:'https://images.unsplash.com/photo-1607958996333-41aef7caefaa?auto=format&fit=crop&w=700&q=85',description:'Juicy blueberries and a golden crumble top.'}
];
const grid=document.getElementById('menu-grid');
function render(filter){grid.innerHTML=items.filter(item=>filter==='all'||item.type===filter).map(item=>`<article class="menu-card"><div class="item-image"><img src="${item.image}" alt="${item.name}" loading="lazy">${item.badge?`<span class="item-badge">${item.badge}</span>`:''}</div><h3>${item.name}<span>$${item.price}</span></h3><p>${item.description}</p></article>`).join('')}
render('all');
document.querySelectorAll('[data-filter]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('[data-filter]').forEach(b=>{b.classList.toggle('active',b===button);b.setAttribute('aria-pressed',String(b===button))});render(button.dataset.filter)}));
const toggle=document.querySelector('.nav-toggle'),nav=document.getElementById('nav');
function closeNav(){nav.classList.remove('open');toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-label','Open navigation')}
toggle.addEventListener('click',()=>{const open=nav.classList.toggle('open');toggle.setAttribute('aria-expanded',String(open));toggle.setAttribute('aria-label',open?'Close navigation':'Open navigation')});
nav.querySelectorAll('a').forEach(a=>a.addEventListener('click',closeNav));document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeNav();toggle.focus()}});document.getElementById('year').textContent=new Date().getFullYear();
