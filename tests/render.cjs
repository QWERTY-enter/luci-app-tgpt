// Run with Node.js and jsdom 26. No browser dependencies on the router.
const assert = require('node:assert/strict');
const {JSDOM} = require('jsdom');
const read = name => require('node:fs').readFileSync('root/www/luci-static/resources/'+name+'.js','utf8');
const base = {extend:x=>x};
const md = Function('baseclass',read('tgptmarkdown'))(base);
const {window} = new JSDOM('<body></body>', {pretendToBeVisual:true});
const {document} = window;
window.matchMedia=()=>({matches:false});
const E=(tag, attrs={}, children=[])=>{
    const el=document.createElement(tag);
    for(const [k,v] of Object.entries(attrs)) el.setAttribute(k,v);
    el.append(...children);
    return el;
};
const text = '## Status\n\n**Baik** dan *aman*\n\n- satu\n- dua\n\n```sh\necho **raw**\n```\n\n|a|b|\n|-|-|\n|1|2|';
const job={mode:'ai', text, id:'1', active:false, steps:['Selesai']};
const fs={exec:async()=>({stdout:JSON.stringify(job)})};
const view=Function('view','fs','tgptmarkdown','window','document','E','requestAnimationFrame','cancelAnimationFrame','performance',read('view/tgpt'))(base,fs,md,window,document,E,window.requestAnimationFrame,window.cancelAnimationFrame,window.performance);
const host=view.render({last:job, interval:60, prompt:''});
document.body.append(host);
const q=s=>host.shadowRoot.querySelector(s);
const test=document.createElement('div');
test.innerHTML=md.render('<script>alert(1)</script> ![img](https://example.org) [bad](javascript:alert(1))');
assert.equal(test.querySelector('script,img,a[href^=javascript]'),null);
q('textarea').value='test';
q('.go').click();
setTimeout(()=>assert.ok(!q('.assistant table')),25);
setTimeout(()=>{
    assert.equal(q('.assistant strong').textContent,'Baik');
    assert.equal(q('.assistant em').textContent,'aman');
    assert.equal(q('.assistant code').textContent.trim(),'echo **raw**');
    assert.equal(q('.assistant td').textContent,'1');
    q('nav button:nth-child(2)').click();
    assert.equal(q('.assistant strong').textContent,'Baik');
    window.close();
    process.exit(0);
},1250);
