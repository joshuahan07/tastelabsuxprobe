const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function boot(saved='[]'){
 const nodes=new Map();
 const node=s=>{if(!nodes.has(s))nodes.set(s,{value:s==='#sort'?'featured':'',textContent:'',innerHTML:'',hidden:true,dataset:{},classList:{add(){},remove(){},toggle(){}},setAttribute(){},addEventListener(){},showModal(){this.open=true},close(){this.open=false},scrollIntoView(){},focus(){},reset(){}});return nodes.get(s)};
 const sizeNodes=['XS','S','M','L','XL'].map(size=>Object.assign(node('size'+size),{dataset:{size}}));
 const storage={'form-cart':saved};
 const context=vm.createContext({document:{querySelector:node,querySelectorAll:s=>s==='[data-size]'?sizeNodes:[],addEventListener(){}},localStorage:{getItem:k=>storage[k],setItem:(k,v)=>storage[k]=v},Intl,crypto:require('node:crypto').webcrypto,setTimeout:()=>1,clearTimeout(){}});
 vm.runInContext(fs.readFileSync('dist/app.js','utf8'),context);
 return{run:s=>vm.runInContext(s,context),node,storage,sizeNodes};
}
test('catalog, category, search and price sorting',()=>{const a=boot();assert.match(a.node('#results-count').textContent,/8 pieces/);a.run("category='Knitwear';renderProducts()");assert.match(a.node('#results-count').textContent,/2 pieces/);a.node('#search').value='nonexistent';a.run('renderProducts()');assert.equal(a.node('#no-results').hidden,false);a.node('#search').value='';a.node('#sort').value='low';a.run("category='All pieces';renderProducts()");assert.ok(a.node('#products').innerHTML.indexOf('The Essential Tee')<a.node('#products').innerHTML.indexOf('The Studio Jacket'));});
test('size required, add to cart, merge same size and persist',()=>{const a=boot();a.run('showProduct(1)');a.node('#add-to-bag').onclick();assert.equal(a.run('cart.length'),0);assert.match(a.node('#size-message').textContent,/choose a size/);a.sizeNodes[2].onclick();a.node('#add-to-bag').onclick();a.run('showProduct(1)');a.sizeNodes[2].onclick();a.node('#add-to-bag').onclick();assert.equal(a.run('cart[0].qty'),2);assert.equal(JSON.parse(a.storage['form-cart'])[0].size,'M');assert.equal(a.node('#bag-count').textContent,2);});
test('shipping threshold and quantity removal',()=>{const a=boot();a.run("cart=[{id:1,size:'M',qty:2}];renderCart()");assert.equal(a.run('totals().total'),144);a.run("cart.push({id:5,size:'S',qty:1})");assert.equal(a.run('totals().shipping'),0);assert.equal(a.run('totals().total'),174);a.node('#cart-content').onclick({target:{closest:s=>s==='[data-remove]'?{dataset:{remove:'0'}}:null}});assert.equal(a.run('cart.length'),1);assert.equal(a.run('totals().total'),46);});
test('checkout completes demo order, clears cart, shows no-charge disclosure',()=>{const a=boot();a.run("cart=[{id:2,size:'L',qty:1}];openCheckout()");assert.match(a.node('#checkout-content').innerHTML,/required pattern=/);a.node('#checkout-form').onsubmit({preventDefault(){}});assert.equal(a.run('cart.length'),0);assert.match(a.node('#checkout-content').innerHTML,/confirmed/);assert.match(a.node('#checkout-content').innerHTML,/not been charged/);assert.equal(a.storage['form-cart'],'[]');});
test('malformed or unknown persisted items are safely discarded',()=>{assert.equal(boot('oops').run('cart.length'),0);assert.equal(boot('[{"id":999,"size":"M","qty":1}]').run('cart.length'),0);});
