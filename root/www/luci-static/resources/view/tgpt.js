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
        // Keep LuCI theme rules for headers, labels and text outside this view.
        const host = E('div');
        const app = E('div', {id:'tg'});
        host.attachShadow({mode:'open'}).append(app);
        let history = [], busy = false;
        const q = s => app.querySelector(s);
        function page(i) {
            app.innerHTML = `<style>
:host { display:block; min-width:0; padding-bottom:calc(76px + env(safe-area-inset-bottom)); }
#tg {
    all:initial; display:block; color-scheme:light; color:#163337; -webkit-text-fill-color:currentColor;
    font:15px/1.55 system-ui,sans-serif; background:#f1f6f5; border-radius:20px;
    max-width:960px; margin:auto; padding:clamp(10px,3vw,32px); container-type:inline-size;
}
#tg, #tg * { box-sizing:border-box; min-width:0; }
[hidden] { display:none !important; }
header, nav, footer, .toggle { display:flex; align-items:center; gap:8px; }
header, footer { flex-wrap:wrap; }
header { margin:4px 0 16px; gap:16px; }
strong { display:flex; align-items:center; gap:10px; font-size:21px; letter-spacing:-.6px; margin-right:auto; }
b { display:inline-grid; place-items:center; background:#10695d; color:white; border-radius:12px; width:36px; height:36px; }
nav { background:#e1ebe9; border-radius:13px; padding:4px; gap:2px; }
button { cursor:pointer; border:0; background:transparent; color:#36575a; padding:10px 13px; border-radius:10px; font:600 14px system-ui; min-height:40px; }
button:hover, center button, #apply { background:#e6f3f0; color:#105951; }
nav .on { background:white; color:#075e50; box-shadow:0 2px 5px #12353315; }
.go { background:#10695d; color:#fff; }
.go:hover { background:#095649; color:white; }
button:disabled { opacity:.55; cursor:default; }
:focus-visible { outline:2px solid #148477; outline-offset:2px; }
section { background:white; border:1px solid #dce8e5; border-radius:17px; padding:clamp(14px,3vw,30px); }
small { color:#486564; font-size:13px; }
h2 { font-size:21px; line-height:1.3; margin:4px 0 16px; letter-spacing:-.4px; }
article { min-height:min(320px,38vh); max-height:48vh; overflow:auto; padding:8px 0; scrollbar-width:thin; }
center { padding:36px 0 14px; }
center b { width:46px; height:46px; font-size:28px; margin-bottom:10px; }
center button { margin:3px 0; }
input:not([type=checkbox]), textarea, select { display:block; width:100%; font:16px/1.45 system-ui; color:#163337; background:#f8faf9; border:1px solid #bdcfcb; padding:12px; border-radius:12px; margin:8px 0 16px; resize:vertical; }
textarea::placeholder { color:#566f70; }
footer textarea { flex:1; margin:0; }
footer:has(#clear) { border-bottom:1px solid #e1ebe9; padding-bottom:6px; }
#clear { padding:6px; color:#10695d; }
p { white-space:pre-wrap; overflow-wrap:anywhere; color:#163337; background:#eff4f3; padding:13px; border-radius:14px; margin:12px 0; }
article p { max-width:92%; width:fit-content; border-bottom-left-radius:4px; }
.user { margin-left:auto; background:#d5f2e8; border-radius:14px 14px 4px 14px; }
output:not(:empty) { display:block; color:#804e13; padding:12px 4px 0; overflow-wrap:anywhere; }
.toggle { cursor:pointer; flex-direction:row-reverse; justify-content:space-between; padding:11px 0; border-bottom:1px solid #e5edeb; font-weight:500; }
#manual, #admin { margin-top:16px; }
#manual .go, #apply { width:100%; }
@container (max-width:560px) {
    nav { width:100%; }
    nav button { flex:1 1 auto; font-size:13px; padding:6px 3px; min-height:36px; }
    header { gap:12px; margin-bottom:12px; }
    #clear, footer small { font-size:12px; }
    footer { gap:4px; }
    footer textarea { padding:10px; }
    h2 { font-size:19px; }
}
@container (max-width:285px) {
    nav { display:grid; grid-template-columns:1fr 1fr; }
}
#tg .toggle input{appearance:none;width:38px;height:22px;background:#748e8b;border-radius:16px;border:0;margin:0;padding:3px;cursor:pointer}
#tg .toggle input:checked{background:#10695d}#tg .toggle input:disabled{opacity:.4}
#tg .toggle input:before{content:"";display:block;width:16px;height:16px;border-radius:50%;background:white;transition:transform .15s}
#tg .toggle input:checked:before{transform:translateX(16px)}
</style><header><strong><b>✳</b>TGPT</strong><nav>${['Chat','Teks','Otomasi','Pengaturan'].map((s,j)=>`<button class="${i===j?'on':''}">${s}</button>`).join('')}</nav></header><section></section><output></output>`;
            app.querySelectorAll('nav button').forEach((el,j)=>el.onclick=()=>{if(!busy) page(j)});
            const box = q('section');
            function bind(selector, fn) {
                q(selector).onclick = async e => {
                    if (busy) return;
                    const btn = e.currentTarget;
                    busy = btn.disabled = true;
                    q('output').textContent = 'Memproses…';
                    try { await fn(); if(q('output').textContent==='Memproses…') q('output').textContent = i ? 'Selesai' : ''; }
                    catch(err) { q('output').textContent = err.message; }
                    finally { busy = btn.disabled = false; }
                };
            }
            if (!i) {
                box.innerHTML = `<footer><small style="margin-right:auto"></small><button id="clear">＋ Chat baru</button></footer><article></article><footer><textarea rows="1" maxlength="4000" placeholder="Tulis pesan…"></textarea><button class="go">Kirim ↑</button></footer>`;
                q('small').textContent = 'Layanan publik';
                const log = q('article');
                log.style.maxWidth=80+'ch';
                log.style.margin='auto';
                if (!history.length) log.innerHTML = '<center><b>✳</b><h2>Apa yang ingin kamu bahas?</h2><button>Jelaskan DNS</button> <button>Tips hemat bandwidth</button></center>';
                log.querySelectorAll('button').forEach(el=>el.onclick=()=>{q('textarea').value=el.textContent;q('textarea').focus()});
                history.forEach(m=>log.append(E('p',{class:m.role},[document.createTextNode(m.content)])));
                requestAnimationFrame(()=>log.scrollTop=log.scrollHeight);
                q('#clear').onclick=()=>{if(!busy){history=[];page(0)}};
                q('textarea').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();q('.go').click()}};
                bind('.go',async()=>{
                    const text=q('textarea').value.trim();
                    if(!text) return;
                    const reply=await call('chat',{text,history:history.slice(-8)});
                    history.push({role:'user',content:text},{role:'assistant',content:reply.text});
                    page(0);
                });
            } else if(i===1) {
                box.innerHTML=`<h2>Teks</h2>
                    <label class="toggle"><input type="checkbox" role="switch" id="shell">Shell (-s)</label>
                    <label class="toggle"><input type="checkbox" role="switch" id="auto" disabled>Auto (-y) · terbatas</label>
                    <label class="toggle"><input type="checkbox" role="switch" id="system">Sistem</label>
                    <div id="admin" hidden>
                        <h2>Administrasi lokal</h2>
                        <select aria-label="Tindakan sistem">
                            <option value="hostname">Ubah hostname hingga reboot</option>
                            <option value="cron:restart">Mulai ulang Cron</option>
                            <option value="cron:enable">Aktifkan Cron saat boot</option>
                            <option value="cron:disable">Nonaktifkan Cron saat boot</option>
                            <option value="sysntpd:restart">Mulai ulang sinkronisasi waktu</option>
                            <option value="sysntpd:enable">Aktifkan sinkronisasi waktu saat boot</option>
                            <option value="sysntpd:disable">Nonaktifkan sinkronisasi waktu saat boot</option>
                        </select>
                        <input id="hostname" maxlength="63" placeholder="Hostname baru">
                        <button id="apply">Tinjau perubahan</button>
                    </div>
                    <div id="manual"><div><small></small></div>
                    <textarea rows="5" maxlength="3800" placeholder="Prompt tanpa riwayat"></textarea>
                    <button class="go">Jalankan</button><p hidden></p></div>`;
                const shell=q('#shell'), auto=q('#auto');
                const system=q('#system'), choice=q('#admin select'), hostname=q('#hostname');
                choice.onchange=()=>{hostname.style.display=choice.value==='hostname'?'block':'none';};
                system.onchange=()=>{
                    if(system.checked && !window.confirm('Aktifkan mode Sistem?\n\nPerubahan lokal dapat mengganggu jadwal dan sinkronisasi waktu. Pengaturan boot bertahan setelah reboot. Tidak ada perintah AI yang dijalankan dalam mode ini.')) system.checked=false;
                    shell.checked=auto.checked=false;
                    shell.disabled=system.checked;
                    shell.onchange();
                    q('#admin').hidden=!system.checked;
                    q('#manual').hidden=system.checked;
                    q('output').textContent='';
                };
                bind('#apply',async()=>{
                    if(!system.checked) return;
                    const action=choice.value;
                    const value=action==='hostname'?hostname.value.trim():'';
                    if(action==='hostname' && !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(value)) throw Error('Hostname tidak valid.');
                    const label=choice.selectedOptions[0].textContent+(value?' → '+value:'');
                    if(!window.confirm('Terapkan pada router ini?\n\n'+label)){
                        q('output').textContent='Dibatalkan';
                        return;
                    }
                    system.checked=false;
                    system.onchange();
                    const result=await fs.exec('/usr/lib/tgpt-ui/system-actions',[action,value || '-']);
                    if(result.code || !result.stdout) throw Error('Akses sistem ditolak.');
                    const status=JSON.parse(result.stdout);
                    if(!status.ok) throw Error(status.error);
                    q('output').textContent='Berhasil: '+label;
                });
                shell.onchange=auto.onchange=()=>{
                    auto.disabled=!shell.checked;
                    if(!shell.checked) auto.checked=false;
                    q('small').textContent=auto.checked ? 'Eksekusi lokal: uptime, free, df -h, uname -a.' :
                        shell.checked ? 'Pratinjau saja · perintah tidak dijalankan.' : '';
                    q('.go').textContent=auto.checked ? 'Jalankan diagnostik' : shell.checked ? 'Buat perintah' : 'Jalankan';
                    q('p').hidden=true;
                };
                bind('.go',async()=>{
                    const text=q('textarea').value.trim();
                    if(!text) throw Error('Isi prompt terlebih dahulu.');
                    q('p').hidden=true;
                    const reply=await call('tx',{text,shell:shell.checked,auto:auto.checked});
                    q('p').hidden=false;
                    q('p').textContent=reply.text;
                });
            } else if(i===2) {
                box.innerHTML=`<h2>Jadwal prompt</h2><textarea rows="4" maxlength="4000" placeholder="Prompt"></textarea>
                    <label>Interval (menit)<input type="number" min="5" max="1440"></label>
                    <footer><label><input type="checkbox"> Aktif</label><button class="go">Simpan</button><button id="now">Simpan & jalankan</button></footer><hr><small></small><p></p>`;
                q('textarea').value=c.prompt;
                q('[type=number]').value=c.interval;
                q('[type=checkbox]').checked=c.enabled;
                q('small').textContent=c.last.at?new Date(c.last.at*1000).toLocaleString():'Hasil terakhir';
                q('p').textContent=c.last.text||'Belum ada hasil';
                async function save(now){
                    c=await call('save',{prompt:q('textarea').value,interval:Number(q('[type=number]').value),enabled:q('[type=checkbox]').checked});
                    if(now) c=await call('now');
                    page(i);
                }
                bind('.go',()=>save(false));
                bind('#now',()=>save(true));
            } else {
                box.innerHTML=`<small>aandrew-me / tgpt · GitHub Releases</small><h2>Core TGPT</h2><p></p>
                    <button class="go">Perbarui core</button><button id="refresh">Segarkan status</button>`;
                q('p').textContent=`${c.version} · ${c.arch}`;
                q('output').textContent=c.update.message || '';
                q('.go').disabled=!!c.update.pending;
                bind('#refresh',async()=>{c=await call('status');page(i)});
                bind('.go',async()=>{c=await call('update');page(i)});
                if(c.update.pending) setTimeout(async()=>{
                    if(!box.isConnected) return;
                    try {
                        const status=await call('status');
                        if(box.isConnected){c=status;page(i);}
                    } catch(err){if(box.isConnected) q('output').textContent=err.message;}
                },4000);
            }
        }
        page(0);
        return host;
    }
});
