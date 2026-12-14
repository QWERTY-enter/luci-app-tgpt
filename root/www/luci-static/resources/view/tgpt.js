'use strict';
'require view';
'require fs';

async function call(action, data = {}) {
    const local = data.mode && data.mode !== 'ai';
    const r = await fs.exec(local ? '/usr/lib/tgpt-ui/system-actions' : '/usr/lib/tgpt-ui/controller', [action, JSON.stringify(data)]);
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
        let history = [], busy = false, chatMode = 'ai';
        const modes = `<select id="mode" aria-label="Mode">
            <option value="ai">AI · Layanan publik</option>
            <option value="shell">Shell · Diagnostik lokal</option>
            <option value="system">Sistem · Administrasi lokal</option></select>`;
        const hints = {
            ai:'Prompt dikirim ke layanan publik.',
            shell:'uptime · free · df -h · uname -a',
            system:'Bersihkan cache sistem · hostname router · restart, enable atau disable untuk cron / sysntpd'
        };
        async function approve(mode, text, schedule='') {
            const {name}=await call('plan',{mode,text});
            const risk=name==='bersihkan cache sistem' ? 'Melepas cache RAM dapat memperlambat router sementara. Tidak menghapus file.' : 'Jalankan tindakan lokal pada router ini?';
            return window.confirm([name,risk,schedule].filter(Boolean).join('\n\n'));
        }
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
</style><header><strong><b>✳</b>TGPT</strong><nav>${['Chat','Otomasi','Pengaturan'].map((s,j)=>`<button class="${i===j?'on':''}">${s}</button>`).join('')}</nav></header><section></section><output></output>`;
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
                box.innerHTML = `${modes}<footer><small style="margin-right:auto"></small><button id="clear">＋ Chat baru</button></footer><article></article><footer><textarea rows="1" maxlength="4000" placeholder="Tulis pesan…"></textarea><button class="go">Kirim ↑</button></footer>`;
                q('#mode').value=chatMode;
                q('#mode').onchange=e=>{
                    if(busy){e.target.value=chatMode;return;}
                    chatMode=e.target.value;
                    history=[];
                    page(0);
                };
                q('small').textContent = hints[chatMode];
                const log = q('article');
                log.style.maxWidth=80+'ch';
                log.style.margin='auto';
                if (!history.length && chatMode!=='ai') log.innerHTML=chatMode==='system' ? '<center><h2>Kelola router</h2><button>Bersihkan cache sistem</button> <button>restart cron</button></center>' : '<center><h2>Diagnostik router</h2><button>Cek RAM</button> <button>uptime</button></center>';
                else if (!history.length) log.innerHTML = '<center><b>✳</b><h2>Apa yang ingin kamu bahas?</h2><button>Jelaskan DNS</button> <button>Tips hemat bandwidth</button></center>';
                log.querySelectorAll('button').forEach(el=>el.onclick=()=>{q('textarea').value=el.textContent;q('textarea').focus()});
                history.forEach(m=>log.append(E('p',{class:m.role},[document.createTextNode(m.content)])));
                requestAnimationFrame(()=>log.scrollTop=log.scrollHeight);
                q('#clear').onclick=()=>{if(!busy){history=[];page(0)}};
                q('textarea').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();q('.go').click()}};
                bind('.go',async()=>{
                    const text=q('textarea').value.trim();
                    if(!text) return;
                    if(chatMode==='system' && !await approve(chatMode,text)) return;
                    const reply=await call('chat',{mode:chatMode,text,history:history.slice(-8)});
                    history.push({role:'user',content:text},{role:'assistant',content:reply.text});
                    page(0);
                });
            } else if(i===1) {
                box.innerHTML=`<h2>Otomasi</h2>${modes}<small id="hint"></small><textarea rows="4" maxlength="4000" placeholder="Prompt"></textarea>
                    <label>Interval (menit)<input type="number" min="5" max="1440"></label>
                    <footer><label><input type="checkbox"> Aktif</label><button class="go">Simpan</button><button id="now">Simpan & jalankan</button></footer><hr><small></small><p></p>`;
                const mode=q('#mode');
                mode.value=c.mode||'ai';
                q('#hint').textContent=hints[mode.value];
                mode.onchange=()=>{
                    q('textarea').value='';
                    q('#hint').textContent=hints[mode.value];
                };
                q('textarea').value=c.prompt;
                q('[type=number]').value=c.interval;
                q('[type=checkbox]').checked=c.enabled;
                q('hr + small').textContent=c.last.at?new Date(c.last.at*1000).toLocaleString():'Hasil terakhir';
                q('p').textContent=c.last.text||'Belum ada hasil';
                async function save(now){
                    const data={mode:mode.value,prompt:q('textarea').value.trim(),interval:Number(q('[type=number]').value),enabled:q('[type=checkbox]').checked};
                    if(data.mode!=='ai' && (now || data.enabled)){
                        const timing=(now?'Jalankan sekarang. ':'')+(data.enabled?`Jadwal aktif setiap ${data.interval} menit tanpa konfirmasi berikutnya. Eksekusi pertama bisa langsung berjalan.`:'');
                        if(!await approve(data.mode,data.prompt,timing)){
                            q('output').textContent='Dibatalkan';
                            return;
                        }
                    }
                    c=await call('save',{...data,immediate:now});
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
