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
#tg .toggle{display:inline-flex;gap:8px;align-items:center;margin:0 16px 12px 0;cursor:pointer}
#tg .toggle input{appearance:none;width:38px;height:22px;background:#adbdbb;border-radius:16px;border:0;margin:0;padding:3px;cursor:pointer}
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
                box.innerHTML = `<footer><small style="margin-right:auto"></small><button id="clear">＋ Chat baru</button></footer><article></article><footer><textarea rows="2" maxlength="4000" placeholder="Tulis pesan…"></textarea><button class="go">Kirim ↑</button></footer>`;
                q('small').textContent = 'Otomatis · Layanan publik';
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
        return app;
    }
});
