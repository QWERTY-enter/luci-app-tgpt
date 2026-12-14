'use strict';
'require view';
'require fs';

async function call(action, data = {}) {
    const r = await fs.exec('/usr/lib/tgpt-ui/controller', [action, JSON.stringify(data)]);
    if (r.code || !r.stdout) throw Error('Controller tidak tersedia');
    const value = JSON.parse(r.stdout);
    if (value.error) throw Error(value.error);
    return value;
}

return view.extend({
    handleSave: null, handleSaveApply: null, handleReset: null,
    load: () => call('status'),
    render(c) {
        const app = E('div', {id:'tg'});
        let history = [], busy = false;
        const q = s => app.querySelector(s);
        function page(i) {
            app.innerHTML = `<style>
#tg{--ink:#152f36;color:var(--ink);font:15px/1.5 system-ui;background:#f2f6f5;padding:clamp(12px,4vw,48px);border-radius:20px}
#tg *{box-sizing:border-box}#tg header,#tg nav,#tg footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
#tg header{margin-bottom:26px}#tg strong{font-size:22px;letter-spacing:-1px;margin-right:auto}#tg b{display:inline-block;background:#12695f;color:white;border-radius:13px;padding:4px 11px;margin-right:8px}
#tg button{cursor:pointer;border:none;background:transparent;color:#546a70;padding:10px 15px;border-radius:12px;font:600 14px system-ui}#tg button:hover,#tg .on{background:#d7ebe5;color:#116055}#tg .go{background:#10695d;color:white}#tg button:disabled{opacity:.45}
#tg section{background:white;border:1px solid #dfe9e7;border-radius:20px;padding:clamp(15px,3vw,32px);box-shadow:0 12px 30px #16463e08}
#tg small{color:#57716e}#tg h2{color:inherit;font:600 24px system-ui;margin:8px 0 20px;border:0;padding:0}#tg article{min-height:320px;max-height:52vh;overflow:auto;padding:16px 0}#tg center{padding-top:65px}#tg center b{font-size:30px;margin:0 0 10px}
#tg input:not([type=checkbox]),#tg textarea{display:block;width:100%;height:auto;font:inherit;color:inherit;background:#f8faf9;border:1px solid #d8e4e1;padding:13px;border-radius:12px;margin:6px 0 18px;resize:vertical}#tg footer textarea{flex:1;min-width:140px;margin:0}#tg p{white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f6f5;padding:14px;border-radius:15px;max-width:85%}#tg .user{margin-left:auto;background:#daf1ea}#tg output{display:block;color:#976236;margin-top:10px}
</style><header><strong><b>✳</b>TGPT</strong><nav>${['Chat','Otomasi','Pengaturan'].map((s,j)=>`<button class="${i===j?'on':''}">${s}</button>`).join('')}</nav></header><section></section><output></output>`;
            app.querySelectorAll('nav button').forEach((el,j)=>el.onclick=()=>{if(!busy) page(j)});
            const box = q('section');
            function bind(selector, fn) {
                q(selector).onclick = async e => {
                    if (busy) return;
                    const btn = e.currentTarget;
                    busy = btn.disabled = true;
                    q('output').textContent = 'Memproses…';
                    try { await fn(); q('output').textContent = i ? 'Selesai' : ''; }
                    catch(err) { q('output').textContent = err.message; }
                    finally { busy = btn.disabled = false; }
                };
            }
            if (!i) {
                box.innerHTML = `<footer><small style="margin-right:auto"></small><button id="clear">＋ Chat baru</button></footer><article></article><footer><textarea rows="2" maxlength="4000" placeholder="Tulis pesan…"></textarea><button class="go">Kirim ↑</button></footer>`;
                q('small').textContent = c.model;
                const log = q('article');
                if (!history.length) log.innerHTML = '<center><b>✳</b><h2>Apa yang ingin kamu bahas?</h2><button>Jelaskan DNS</button> <button>Tips hemat bandwidth</button></center>';
                log.querySelectorAll('button').forEach(el=>el.onclick=()=>{q('textarea').value=el.textContent;q('textarea').focus()});
                history.forEach(m=>log.append(E('p',{class:m.role},[document.createTextNode(m.content)])));
                requestAnimationFrame(()=>log.scrollTop=log.scrollHeight);
                q('#clear').onclick=()=>{if(!busy){history=[];page(0)}};
                q('textarea').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();q('.go').click()}};
                bind('.go',async()=>{
                    const text=q('textarea').value.trim();
                    if(!text)return;
                    if(!c.configured)throw Error('Tambahkan API key di Pengaturan.');
                    const reply=await call('chat',{text,history:history.slice(-8)});
                    history.push({role:'user',content:text},{role:'assistant',content:reply.text});
                    page(0);
                });
                return;
            }
            const fields = i===1 ? [['prompt','Prompt','textarea'],['interval','Interval (menit · 5–1440)','number'],['enabled','Aktif','checkbox']] : [['key',c.configured?'API key · tersimpan':'API key','password'],['model','Model','text'],['tokens','Maksimum token · 1–4096','number'],['temperature','Temperatur · 0–2','number']];
            box.innerHTML=`<h2>${i===1?'Jadwal prompt':'Koneksi OpenAI'}</h2>`;
            fields.forEach(([k,title,type])=>{
                const el=E(type==='textarea'?'textarea':'input',{id:'tg-'+k,type,autocomplete:'off'});
                el[type==='checkbox'?'checked':'value']=c[k];
                box.append(E('label',{},[title+' ',el]),E('br'));
            });
            box.insertAdjacentHTML('beforeend','<button class="go">Simpan</button>');
            async function save(){
                const data={};
                fields.forEach(([k,,type])=>{
                    const el=q('#tg-'+k);
                    data[k]=type==='checkbox'?el.checked:type==='number'?Number(el.value):el.value;
                });
                c=await call('save',data);
                page(i);
            }
            bind('.go',save);
            if(i===1){
                box.insertAdjacentHTML('beforeend','<button id="now">Simpan & jalankan</button><hr><small></small><p></p>');
                q('small').textContent=c.last.at?new Date(c.last.at*1000).toLocaleString():'Hasil terakhir';
                q('p').textContent=c.last.text||'Belum ada hasil';
                bind('#now',async()=>{await save();c=await call('now');page(i)});
            }
        }
        page(0);
        return app;
    }
});
