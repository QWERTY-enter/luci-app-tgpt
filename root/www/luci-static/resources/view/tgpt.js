'use strict';
'require view';
'require fs';
'require tgptmarkdown';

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
        let history = [], busy = false;
        function permission(name, note){
            const card=E('div',{class:'permission',role:'group','aria-label':'Izin eksekusi'});
            const yes=E('button',{id:'yes'},['Yes · Jalankan']);
            const no=E('button',{id:'no'},['No · Batal']);
            card.append(E('small',{},['Izinkan eksekusi di router?']),
                E('pre',{},[document.createTextNode(name)]),
                E('small',{},[document.createTextNode(note)]),no,yes);
            q('output').textContent='';
            q('section').append(card);
            no.focus();
            card.scrollIntoView?.({block:'nearest'});
            return new Promise(resolve=>{
                const finish=ok=>{
                    card.remove();
                    q('output').textContent=ok?'Memproses…':'Dibatalkan';
                    resolve(ok);
                };
                yes.onclick=()=>finish(true);
                no.onclick=()=>finish(false);
                card.onkeydown=e=>{if(e.key==='Escape') finish(false);};
            });
        }
        async function approve(mode, text, schedule='') {
            const {name}=await call('plan',{mode,text});
            const risk=name==='bersihkan cache sistem' ? 'Melepas cache RAM dapat memperlambat router sementara.' : '';
            return permission(name,[risk,schedule].filter(Boolean).join(' '));
        }
        function suggestions(text, container){
            const parsed=document.createElement('div');
            parsed.innerHTML=tgptmarkdown.render(text);
            const items=new Map();
            for(const node of parsed.querySelectorAll('code, li')){
                const label=node.textContent.trim();
                if(!label || label.length>84 || label.includes('\n')) continue;
                const cmd=label.replace(/^\$\s+|^-s\s+/, '');
                if(/^(?:free|uptime|date|df -h|uname -a|cek sistem|bersihkan cache sistem|(?:restart|enable|disable) (?:cron|sysntpd))$/i.test(cmd))
                    items.set('Tinjau: '+cmd,'-s '+cmd);
                else if(/^opkg install [a-z0-9][a-z0-9+._-]*$/.test(cmd))
                    items.set('Cari: '+cmd.slice(13),cmd);
                else if(node.tagName==='LI' && !node.querySelector('code'))
                    items.set(label,'Jelaskan pilihan ini: '+label);
                if(items.size===4) break;
            }
            for(const [label,prompt] of items){
                const btn=E('button',{},[document.createTextNode(label)]);
                btn.onclick=()=>{
                    if(busy) return;
                    q('textarea').value=prompt;
                    q('textarea').focus();
                    if(prompt.startsWith('-s ')) q('.go').click();
                };
                container.append(btn);
            }
        }
        const q = s => app.querySelector(s);
        const panel = `<details id="process" hidden><summary></summary><div></div></details>
            <button id="stop" hidden>Hentikan</button>
            <button id="copy" hidden>Salin</button><button id="retry" hidden>Ulangi</button>`;
        function format(el, text) {
            if(el.classList.contains('terminal')) el.textContent=text;
            else el.innerHTML=tgptmarkdown.render(text);
        }

        // Parse each snapshot once, then reveal its text without splitting HTML tags.
        function* reveal(parent, source) {
            for(const node of source.childNodes){
                if(node.nodeType===3){
                    const out=parent.appendChild(document.createTextNode(''));
                    for(const part of node.data.match(/\s+|\S+\s*/gu)||[]){
                        out.appendData(part);
                        if(part.trim()) yield;
                    }
                } else {
                    yield* reveal(parent.appendChild(node.cloneNode(false)),node);
                }
            }
        }

        const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
        function followOutput(log){
            if(!log || log.frame) return;
            function move(){
                log.frame=0;
                if(!log.isConnected || log.paused) return;
                const remaining=log.scrollHeight-log.clientHeight-log.scrollTop;
                if(remaining<=1) return;
                log.scrollTop+=reduced.matches?remaining:Math.max(1,remaining*.24);
                log.frame=requestAnimationFrame(move);
            }
            log.frame=requestAnimationFrame(move);
        }

        function paint(job,target,schedule){
            const text=[job.text,job.error].filter(Boolean).join('\n') || (job.active?'…':'Belum ada hasil');
            const previous=target.playback;
            if(previous && previous.text===text && previous.id===job.id && previous.active===job.active) return;
            if(previous) cancelAnimationFrame(previous.frame);
            const state=target.playback={id:job.id,text,active:job.active,shown:0};
            const log=schedule?null:q('article');
            target.classList.toggle('recommendations',!!job.choices);
            target.classList.toggle('terminal',job.mode==='shell'||job.mode==='agent');
            if(job.mode!=='ai'||!job.text||job.error||reduced.matches||
               (schedule && !previous && !job.active)||job.steps?.at(-1)==='Dihentikan'){
                format(target,text);
                followOutput(log);
                return;
            }
            const source=document.createElement('div');
            // A streamed snapshot can end before the closing emphasis delimiter.
            let preview=text;
            if(job.active && !text.includes('`')){
                const tail=text.split('\n').pop();
                for(const marker of ['**','__','~~']){
                    if(tail.split(marker).length%2===0)
                        preview=preview.endsWith(marker)?preview.slice(0,-2):preview.trimEnd()+marker;
                }
            }
            format(source,preview);
            const words=reveal(target,source);
            target.replaceChildren();
            if(previous?.id===job.id && text.startsWith(previous.text)){
                for(;state.shown<previous.shown;state.shown++) if(words.next().done) return;
            }
            // Catch up on large buffered responses without a long typing delay.
            const remaining=Math.max(1,(source.textContent.match(/\S+/gu)||[]).length-state.shown);
            const interval=Math.min(48,(job.active?680:3200)/remaining);
            const start=performance.now(), offset=state.shown;
            function tick(now){
                if(!target.isConnected || target.playback!==state) return;
                const limit=offset+1+Math.floor((now-start)/interval);
                if(state.shown<limit) followOutput(log);
                while(state.shown<limit){
                    if(words.next().done) return;
                    state.shown++;
                }
                state.frame=requestAnimationFrame(tick);
            }
            tick(start);
        }
        function showJob(job, target, schedule){
            const details=q('#process'), stop=q('#stop');
            details.hidden=!job.steps;
            if(job.steps){
                const duration=job.active?Math.max(0,Math.floor(Date.now()/1000-job.at)):job.elapsed;
                q('summary').textContent=`${job.steps.at(-1)} · ${duration}s`;
                q('#process div').textContent=job.steps.join(' → ');
            }
            stop.hidden=!(job.active && job.mode==='ai');
            stop.onclick=async()=>{
                try { await call('stop',{schedule,id:job.id}); }
                catch(err){q('output').textContent=err.message;}
            };
            const copy=q('#copy'), retry=q('#retry');
            copy.hidden=job.active || !job.text;
            copy.onclick=async()=>{
                try { await navigator.clipboard.writeText(job.text); }
                catch(err){
                    const range=document.createRange();
                    range.selectNodeContents(target);
                    const selection=window.getSelection();
                    selection.removeAllRanges();
                    selection.addRange(range);
                    if(!document.execCommand('copy')) q('output').textContent='Salin teks yang dipilih.';
                }
            };
            retry.hidden=job.active || job.mode!=='ai' || schedule;
            retry.onclick=()=>{
                if(busy || history.length<2) return;
                const previous=history.splice(-2);
                page(0);
                q('textarea').value=previous[0].content;
                q('.go').click();
            };
            paint(job,target,schedule);
        }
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
header strong { display:flex; align-items:center; gap:10px; font-size:21px; letter-spacing:-.6px; margin-right:auto; }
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
section > p, .assistant, .user { white-space:pre-wrap; overflow-wrap:anywhere; color:#163337; background:#eff4f3; padding:13px; border-radius:14px; margin:12px 0; }
article > .assistant, article > .user { max-width:92%; width:fit-content; border-bottom-left-radius:4px; }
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
#process { margin:8px 0; font-size:13px; color:#275b55; overflow-wrap:anywhere; }
summary { cursor:pointer; font-weight:600; }
#stop { color:#982f1c; background:#fff0ea; margin-bottom:8px; }
.assistant strong { display:inline; font:inherit; font-weight:bold; letter-spacing:normal; }
pre, code { white-space:pre-wrap; background:#dfe9e7; border-radius:6px; padding:3px; }
.terminal { font:13px/1.6 monospace; white-space:pre; overflow-x:auto; max-width:100%; }
article { overflow-anchor:none; overscroll-behavior:contain; }
.assistant:not(.terminal) { white-space:normal; line-height:1.65; }
.assistant :is(h1,h2,h3,h4,h5,h6) { margin:1em 0 .45em; font-size:1.08em; line-height:1.35; color:#114f48; }
.assistant h1 { font-size:1.28em; }
.assistant h2 { font-size:1.17em; }
.assistant :is(p,ul,ol,blockquote,pre,table) { margin:.65em 0; }
.assistant :is(ul,ol) { padding-left:1.45em; }
.assistant li + li { margin-top:.3em; }
.assistant blockquote { border-left:3px solid #46968b; padding-left:12px; color:#395858; }
.assistant a { color:#006857; text-underline-offset:3px; }
.assistant pre { padding:13px; overflow:auto; white-space:pre; background:#142f35; color:#e3faf6; border-radius:10px; }
.assistant pre code { padding:0; background:none; white-space:inherit; }
.assistant table { display:block; overflow:auto; border-collapse:collapse; font-size:.92em; }
.assistant th,.assistant td { padding:7px 10px; border:1px solid #b9d3cf; }
.assistant th { background:#d8ebe7; }
.assistant hr { border:0; border-top:1px solid #bed6d2; }
.assistant > :first-child { margin-top:0; }
.assistant > :last-child { margin-bottom:0; }
#packages { display:flex; flex-wrap:wrap; gap:6px; max-height:135px; overflow:auto; }
#packages button { background:#e6f3f0; color:#105951; overflow-wrap:anywhere; }
.assistant.terminal.recommendations { white-space:pre-wrap; }
.permission { margin-top:12px; background:#eef6f4; border:1px solid #b5d6ce; border-radius:14px; padding:14px; scroll-margin:90px; }
.permission small { display:block; margin-bottom:10px; }
.permission pre { white-space:pre-wrap; overflow-wrap:anywhere; padding:10px; }
#yes { background:#10695d; color:white; }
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
                box.innerHTML = `<footer><small style="margin-right:auto"></small><button id="clear">＋ Chat baru</button></footer><article></article>${panel}<footer><textarea rows="1" maxlength="4000" placeholder="Tulis pesan…"></textarea><button class="go">Kirim ↑</button></footer>`;
                q('small').textContent='Shell lokal aktif · AI publik untuk pertanyaan umum';
                const log = q('article');
                let lastTop=0;
                log.addEventListener('scroll',()=>{
                    if(log.scrollTop<lastTop-1) log.paused=true;
                    else if(log.scrollHeight-log.clientHeight-log.scrollTop<20) log.paused=false;
                    lastTop=log.scrollTop;
                },{passive:true});
                log.style.maxWidth=80+'ch';
                log.style.margin='auto';
                if(!history.length) log.innerHTML='<center><b>✳</b><h2>Apa yang ingin kamu lakukan?</h2><button>List directory tmp</button> <button>Cek sistem</button> <button>Install DNS adblock</button> <button>Jelaskan DNS</button></center>';
                log.querySelectorAll('button').forEach(el=>el.onclick=()=>{q('textarea').value=el.textContent;q('textarea').focus()});
                history.forEach(m=>{
                    const node=E('div',{class:m.role});
                    if(m.role==='assistant'){
                        if(['agent','shell'].includes(m.mode)) node.classList.add('terminal');
                        format(node,m.content);
                    }
                    else node.textContent=m.content;
                    log.append(node);
                });
                requestAnimationFrame(()=>log.scrollTop=log.scrollHeight);
                q('#clear').onclick=()=>{if(!busy){history=[];page(0)}};
                q('textarea').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();q('.go').click()}};
                const choices=E('div',{id:'packages'});
                q('article').after(choices);
                let offer=null;
                bind('.go',async()=>{
                    const input=q('textarea').value.trim();
                    if(!input) return;
                    const previous=history.slice().reverse().find(m=>m.directory)?.directory;
                    const {mode:chatMode,command,local,directory}=await call('route',{text:input,previous});
                    const text=command || local || input;
                    if((command || chatMode==='system') && !await approve(chatMode,text)) return;
                    const intent=text.match(/^(?:ya,?\s+)?(?:install?|pasang|lanjut)(?:\s+([a-z0-9+._-]+))?[.!]?$/i);
                    const selected=offer && intent && (intent[1] || offer.choices[0]);
                    let job;
                    if(selected && offer.choices.includes(selected)){
                        if(!await permission('opkg install '+selected,'Paket dan dependensi akan dipasang sebagai root. Jangan matikan router.')) return;
                        job=await call('install-package',{mode:offer.mode,id:offer.id,package:selected});
                    } else {
                        job=await call('start',{mode:chatMode,text,history:chatMode==='ai'?history.filter(m=>m.mode==='ai').slice(-8).map(({role,content})=>({role,content})):[]});
                    }
                    offer=null;
                    choices.replaceChildren();
                    q('textarea').value='';
                    q('output').textContent='';
                    if(!history.length) log.replaceChildren();
                    const target=E('div',{class:'assistant'});
                    log.append(E('p',{class:'user'},[document.createTextNode(input)]),target);
                    log.paused=false;
                    followOutput(log);
                    const deadline=Date.now()+(job.installing?600000:120000);
                    let failures=0;
                    while(true){
                        showJob(job,target,false);
                        if(!job.active) break;
                        if(Date.now()>deadline) throw Error('Worker tidak merespons.');
                        await new Promise(done=>setTimeout(done,650));
                        try {
                            job=await call('progress',{id:job.id});
                            if(failures) q('output').textContent='';
                            failures=0;
                        } catch(err){
                            if(++failures>3) throw err;
                            q('output').textContent=`Menghubungkan kembali ke LuCI · ${failures}/3`;
                            await new Promise(done=>setTimeout(done,500*failures));
                        }
                    }
                    if(job.mode==='ai' && !job.error && job.text) suggestions(job.text,choices);
                    if(job.choices?.length && !job.error){
                        offer=job;
                        for(const name of job.choices){
                            const button=E('button',{},[document.createTextNode('Pasang '+name)]);
                            button.onclick=()=>{
                                q('textarea').value='pasang '+name;
                                q('.go').click();
                            };
                            choices.append(button);
                        }
                    }
                    history.push({mode:job.mode,role:'user',content:input,directory:job.error?undefined:directory},{mode:job.mode,role:'assistant',content:job.text||target.textContent});
                });
            } else if(i===1) {
                box.innerHTML=`<h2>Otomasi</h2><small id="hint"></small><textarea rows="4" maxlength="4000" placeholder="Prompt"></textarea>
                    <label>Interval (menit)<input type="number" min="5" max="1440"></label>
                    <footer><label><input id="scheduled" type="checkbox"> Aktif</label><button class="go">Simpan</button><button id="now">Simpan & jalankan</button></footer><hr><small></small>${panel}<div class="assistant"></div>`;
                q('#hint').textContent='Otomatis · Pertanyaan umum dikirim ke AI publik.';
                q('textarea').value=c.prompt;
                q('[type=number]').value=c.interval;
                q('#scheduled').checked=c.enabled;
                function display(job){
                    q('hr + small').textContent=job.at?new Date(job.at*1000).toLocaleString():'Hasil terakhir';
                    showJob(job,q('.assistant'),true);
                    q('#now').disabled=!!job.active;
                }
                display(c.last);
                async function poll(){
                    if(!box.isConnected) return;
                    try {
                        const job=await call('progress',{schedule:true});
                        if(!box.isConnected) return;
                        c.last=job;
                        display(job);
                    } catch(err){if(box.isConnected) q('output').textContent=err.message;}
                    setTimeout(poll,c.last.active?650:4000);
                }
                setTimeout(poll,c.last.active?650:4000);
                async function save(now){
                    const prompt=q('textarea').value.trim();
                    const {mode,command,local}=await call('route',{text:prompt,schedule:true});
                    const data={mode,prompt:command||local||prompt,interval:Number(q('[type=number]').value),enabled:q('#scheduled').checked};
                    if((command || data.mode==='system') && (now || data.enabled)){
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
                box.innerHTML=`<h2>Update</h2><p></p>
                    <button class="go">Update</button><button id="refresh">Segarkan status</button>`;
                q('p').textContent=`LuCI IPK   ·   ${c.appVersion}\nCore TGPT   ·   ${c.version} (${c.arch})`;
                q('output').textContent=c.update.message || '';
                q('.go').disabled=!!c.update.pending;
                bind('#refresh',async()=>{c=await call('status');page(i)});
                bind('.go',async()=>{
                    if(!window.confirm('Periksa dan pasang IPK serta core terbaru dari GitHub? LuCI dapat terputus sementara. Jangan matikan router.')){
                        q('output').textContent='Dibatalkan';
                        return;
                    }
                    c=await call('update');page(i);
                });
                async function pollUpdate(){
                    if(!box.isConnected) return;
                    try {
                        const status=await call('status');
                        if(box.isConnected){c=status;page(i);}
                    } catch(err){
                        if(!box.isConnected) return;
                        q('output').textContent='Menunggu LuCI tersambung kembali…';
                        setTimeout(pollUpdate,4000);
                    }
                }
                if(c.update.pending) setTimeout(pollUpdate,4000);
            }
        }
        page(0);
        return host;
    }
});
