// Minimal DOM test double. Run from the project root with node tests/ui-check.js.
const assert=require('node:assert/strict');
const html=require('fs').readFileSync('index.html','utf8');
class El {
  constructor(){this.children=[];this.dataset={};this.value='';this.attributes={};this.textContent=''}
  replaceChildren(){this.children=[];}
  append(t){this.children.push(t);}
  add(t){this.append(t)}
  setAttribute(k,v){this.attributes[k]=v}
  toggleAttribute(k,v){this.attributes[k]=v}
  focus(){}
  querySelector(k){return this[k]??=new El()}
  get text(){return [this.textContent,...this.children.map(n=>n.text)].join(' ')}
}
const ids=Object.fromEntries([...html.matchAll(/ id="([a-zA-Z]+)"/g)].map(m=>[m[1],new El()]));
ids.examples.textContent=html.split('id="examples">')[1].split('</script>')[0];
global.document={getElementById:k=>ids[k],createElement:()=>new El(),querySelectorAll:q=>Array.from({length:q==='.stage'?4:3},()=>new El())};
global.location={protocol:'file:'};global.matchMedia=()=>({matches:false});global.Option=El;
const code=html.split('<script>')[1].split('</script>')[0];
eval(code+`
(async function test(){
  assert.equal(samples.length,10);
  for(let i=0;i<10;i++){
    loadSample(i);
    assert.ok(result);
    const approved=[0,5,6].includes(i);
    assert.equal($('status').textContent,approved?'Draft ready':'Halted');
    if(!approved) assert.equal(cards[3].dataset.state,'skip');
    for (const tab of tabs) {tab.onclick();assert.ok(report.children.length);}
    for (const c of cards) c.onclick();
  }
  mode='local'; input.value='Ingredients: 1 g butter';input.oninput();
  assert.equal(result,null);assert.equal($('export').disabled,true);
  global.fetch=async()=>({ok:true,json:async()=>samples[0].result});
  await run(); assert.ok(report.text.includes('Contains: milk.'));
  const bad=structuredClone(samples[0].result);bad.review_result.status='PROBLEMS';
  global.fetch=async()=>({ok:true,json:async()=>bad});
  await run(); assert.equal($('status').textContent,'Error');assert.equal(result,null);
  let resolve;global.fetch=()=>new Promise(f=>resolve=f);
  const late=run();input.oninput();resolve({ok:true,json:async()=>samples[0].result});
  await late;assert.equal(result,null);
  $('benchClear').onclick();assert.equal(input.value,'');
  console.log('All 10 examples, result tabs, agent details, stale responses and invalid gate passed.');
})().catch(e=>{console.error(e);process.exitCode=1;})`);
