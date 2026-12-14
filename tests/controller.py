import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, 'root/usr/lib/tgpt-ui')
import core

with tempfile.TemporaryDirectory() as folder, patch('platform.machine', return_value='x86_64'):
    core.STATE = Path(folder)
    core.CORE = core.STATE/'binary'
    core.CLI = core.STATE/'tgpt'
    core.CONFIG = core.STATE/'settings'
    stub = b'#!/bin/sh\nif [ "$1" = --version ]; then echo tgpt 2.17.0; else echo "$7"; fi\n'
    asset = dict(name='tgpt-linux-amd64', size=len(stub), digest='sha256:'+hashlib.sha256(stub).hexdigest())
    meta = json.dumps(dict(tag_name='v2.17.0', assets=[asset])).encode()
    with patch('urllib.request.urlopen', side_effect=[io.BytesIO(meta),io.BytesIO(stub)]):
        assert core.install() == 'v2.17.0'
    assert core.version(core.CLI) == '2.17.0'
    assert core.run('chat', {'text':'--config=x'})['text'] == 'user: --config=x'
    with patch.object(core.subprocess, 'Popen') as launch:
        core.launch_update()
        assert core.update_status()['pending']
        launch.assert_called_once()
    meta = meta.replace(hashlib.sha256(stub).hexdigest().encode(), b"0"*64)
    with patch('urllib.request.urlopen', side_effect=[io.BytesIO(meta),io.BytesIO(b'x'*len(stub))]):
        try:
            core.install()
        except ValueError as e:
            assert 'SHA256' in str(e)
        else:
            raise AssertionError('corrupt update accepted')
    assert core.CORE.read_bytes() == stub

with tempfile.TemporaryDirectory() as folder, patch.object(core, 'ask') as ask, patch('os.sync') as sync:
    core.STATE = Path(folder)
    core.CONFIG = core.STATE/'settings'
    core.CACHE = core.STATE/'drop_caches'
    data = dict(mode='system', text='Bersihkan cache system')
    for action in ('chat','save','now'):
        try:
            core.run(action, data)
        except PermissionError:
            continue
        else:
            raise AssertionError(action)
    assert core.run('plan', data, True)['name'] == 'bersihkan cache sistem'
    sync.assert_not_called()
    core.run('chat', data, True)
    assert core.CACHE.read_text() == '3\n'
    c = core.run('save', dict(mode='system',prompt=data['text'],interval=60,enabled=True), True)
    core.run('now', c, True)
    assert sync.call_count == 2
    with patch.object(core, 'exec_tty', return_value='ok') as execute:
        core.run('chat', dict(mode='shell',text='cek ram'), True)
        execute.assert_called_once_with('/bin/busybox','free',timeout=15)
    for text in ('hostname -f','restart cron; date','bersihkan cache sistem && date'):
        try:
            core.resolve('system',text)
        except ValueError:
            continue
        else:
            raise AssertionError(text)
    ask.assert_not_called()

with tempfile.TemporaryDirectory() as folder:
    core.STATE = Path(folder)
    core.CONFIG = core.STATE/'settings'
    core.CORE = core.STATE/'tgpt'
    core.CORE.write_text('#!/bin/sh\nprintf awal; sleep 0.4; printf akhir\n')
    core.CORE.chmod(0o755)
    job = core.run('start',dict(text='tes'))
    token = dict(id=job['id'])
    assert 'request' not in core.run('progress', token)
    thread = core.threading.Thread(target=core.consume,args=('chat',))
    thread.start()
    core.time.sleep(.2)
    assert core.run('progress', token)['text'] == 'awal'
    thread.join()
    assert core.run('progress', token)['text'] == 'awalakhir'
    core.run('save',dict(prompt='tes',enabled=True,interval=60,immediate=True))
    job = core.run('progress',dict(schedule=True))
    core.run('stop',dict(schedule=True,id=job['id']))
    core.consume('last')
    assert core.run('progress',dict(schedule=True))['steps'][-1]=='Dihentikan'

with tempfile.TemporaryDirectory() as folder:
    core.STATE = Path(folder)
    ipk = b'package'
    digest = hashlib.sha256(ipk).hexdigest()
    manifest = f'{digest}  luci-app-tgpt_99.10.0-1_all.ipk'.encode()
    with patch.object(core,'fetch_file',side_effect=[manifest,ipk]), patch.object(core.subprocess,'run') as install, patch.object(core.subprocess,'check_output',return_value='Version: 99.10.0-1\nStatus: install user installed\n'), patch.object(core,'version',return_value='2.17.0'):
        core.update_all()
        assert install.call_args.args[0][:2] == ['/bin/opkg','install']
        assert '99.10.0-1' in core.update_status()['message']
    with patch.object(core,'fetch_file',side_effect=[manifest,b'bad']):
        try:
            core.download_ipk(folder)
        except ValueError as err:
            assert 'SHA256' in str(err)
        else:
            raise AssertionError('wrong checksum accepted')
    with patch.object(core,'fetch_file',return_value=manifest.replace(b'99.10',b'2.1')):
        assert core.download_ipk(folder) == (None,None)

with patch.object(core,'exec_tty',return_value='ok') as exe, patch.object(core,'ask') as planner:
    assert 'free' in core.perform('shell','Check system ini')
    assert exe.call_count == 4
    planner.assert_not_called()
    exe.reset_mock()
    planner.return_value='["free","df -h"]'
    assert 'df -h' in core.perform('agent','Apakah RAM dan disk penuh?')
    assert exe.call_count == 2
    exe.reset_mock()
    planner.return_value='["free","date; echo x"]'
    core.perform('agent','tes')
    exe.assert_not_called()

# A retry must select a different provider and never repeat local operations.
with patch.object(core.time, 'sleep', return_value=None):
    def respond(argv, emit, cancelled, deadline):
        emit('berhasil')
    def fallback(argv, emit, cancelled, deadline):
        if attempts.call_count == 1:
            raise TimeoutError('timeout')
        respond(argv, emit, cancelled, deadline)
    with patch.object(core,'stream',side_effect=fallback) as attempts:
        assert core.ask('tes', []) == 'berhasil'
        assert attempts.call_count == 2
        assert len({c.args[0][2] for c in attempts.call_args_list}) == 2
    def partial(argv, emit, cancelled, deadline):
        emit('sebagian')
        raise TimeoutError('timeout')
    for error, expected, count in [(partial,'sebagian',1),(ConnectionError('HTTP 429'),'Batas',1),
                                   (ConnectionError('no such host'),'DNS',3)]:
        with patch.object(core,'stream',side_effect=error) as attempts:
            try:
                core.ask('tes', [])
            except core.ServiceError as err:
                assert expected in str(err)
            else:
                raise AssertionError('expected service error')
            assert attempts.call_count == count

with tempfile.TemporaryDirectory() as folder:
    core.STATE = Path(folder)
    core.CONFIG = core.STATE/'settings'
    def feed(*args, **kwargs):
        if args[1] == 'list-installed':
            return 'adblock - 1.0'
        if args[1] == 'list':
            return 'adblock - 1.0 - DNS\nluci-app-adblock - 1.0 - UI\n--adblock - 1 - bad'
        return ''
    with patch.object(core,'execute',side_effect=feed):
        job=core.run('start',dict(mode='shell',text='saya mau install dns adblock'),True)
        core.consume('chat')
        assert core.progress('progress',job,True)['choices']==['luci-app-adblock']
    data=dict(id=job['id'],mode='shell',package='luci-app-adblock')
    for request, privileged in [(data,False),(dict(data,package='other'),True),(dict(data,package='--force'),True)]:
        try:
            core.run('install-package',request,privileged)
        except (PermissionError, ValueError):
            continue
        else:
            raise AssertionError('unapproved package')
    with patch.object(core,'installed_packages',side_effect=[set(),{'luci-app-adblock'}]), patch.object(core.subprocess,'run') as opkg:
        opkg.return_value.returncode=0
        task=core.run('install-package',data,True)
        core.consume('chat')
        assert 'berhasil' in core.progress('progress',task,True)['text']
        assert opkg.call_args.args[0]==['/bin/opkg','install','luci-app-adblock']

assert core.route('Cek RAM')['mode']=='shell'
assert core.route('Bersihkan cache system')['mode']=='system'
assert core.route('Kenapa router lambat?')['mode']=='agent'
assert core.route('Saya mau install DNS adblock')['mode']=='agent'
assert 'error' in core.route('install dns adblock', True)
assert core.route('Jelaskan DNS')['mode']=='ai'

assert core.route('-s cek RAM') == dict(mode='shell', command='free')
assert core.route('tgpt -s "restart cron"', True) == dict(mode='system', command='restart cron')
assert 'error' in core.route('-s -y free')
with patch.object(core,'execute',return_value='df -h'):
    assert core.route('-s bagaimana kapasitas disk?')['command']=='df -h'
with patch.object(core,'execute',return_value='free; date'):
    assert 'error' in core.route('-s bagaimana kondisi memori?')

# The two messages in the mobile report and their follow-ups stay local.
with patch.object(core, 'ask') as provider:
    for prompt in ['List directory tmp', 'ls -la /tmp', 'Tolong tampilkan isi folder /tmp']:
        result = core.route(prompt)
        assert result == dict(mode='shell',local='ls -la /tmp',directory='/tmp')
        assert core.resolve('shell',result['local'])[1] == ('/bin/busybox','ls','-la','/tmp')
    assert core.route('ls -Al /tmp')['local']=='ls -Al /tmp'
    assert core.route('tampilkan file tersembunyi', previous='/etc')['local']=='ls -la /etc'
    assert core.route('sekarang /mnt', previous='/tmp')['directory']=='/mnt'
    assert core.route('-s ls -la /tmp')['command']=='ls -la /tmp'
    assert 'error' in core.route('ls -la /tmp; date')
    assert 'error' in core.route('ls /tmp/../root')
    provider.assert_not_called()

with patch.object(core,'ask',return_value='```json\n[{"source":"meminfo","contains":"cache","sort":"desc","limit":1}]\n```'), patch.object(core,'exec_tty',return_value='Cache: 30\nOther: 900\nSwapCached: 90') as execute:
    assert core.diagnostics('urutkan cache memori', lambda _:None)=='meminfo\nSwapCached: 90'
    assert execute.call_args.args == ('/bin/busybox','cat','/proc/meminfo')
assert not core.parse_plan('[{"source":"meminfo","limit":-1}]', core.capabilities())
assert core.route('Berapa suhu CPU?')['mode']=='agent'
with patch.object(core,'ask',side_effect=core.ServiceError('Offline')), patch.object(core,'cpu_usage',return_value='cpu: 12%'):
    assert 'cpu: 12%' in core.diagnostics('cek CPU', lambda _:None)

with tempfile.TemporaryDirectory() as folder, patch.object(core,'run',return_value={'ok':True}) as dispatch:
    core.STATE=Path(folder)
    assert core.local_request('start',dict(mode='shell',text='free'))['ok']
    dispatch.reset_mock()
    data=dict(mode='system',text='restart cron')
    prompt=core.local_request('start',data)
    dispatch.assert_not_called()
    confirmed=dict(data,approval=prompt['approval'])
    for request in [dict(confirmed,text='restart sysntpd'),confirmed,confirmed]:
        try:
            core.local_request('start',request)
        except ValueError:
            continue
    dispatch.assert_called_once_with('start',data,privileged=True)
    assert 'approval' in core.local_request('install-package',dict(mode='agent',package='adblock'))
    schedule=dict(mode='system',prompt='restart cron',interval=60,enabled=True)
    assert '60 menit' in core.local_request('save',schedule)['note']
    assert core.local_request('save',dict(schedule,enabled=False))['ok']

# Every provider and turn must carry the OpenWrt context as a separate argument.
with tempfile.TemporaryDirectory() as folder:
    release = Path(folder)/'openwrt_release'
    with patch.object(core,'OPENWRT_RELEASE',release), patch('platform.machine',return_value='aarch64'):
        assert 'OpenWrt release: unknown' in core.openwrt_prompt()
        release.write_text("DISTRIB_RELEASE='24.10.2'\nDISTRIB_DESCRIPTION='PRIVATE_VALUE'\n")
        for provider in core.PROVIDERS:
            for history in ([],[{'role':'assistant','content':'previous'}]):
                argv=core.ai_args('edit file',history,provider)
                pre=argv[argv.index('--preprompt')+1]
                assert all(word in pre for word in ('OpenWrt','24.10.2','aarch64','BusyBox ash','ls -la','UCI','vi','backup'))
                assert 'PRIVATE_VALUE' not in pre
                assert argv[-2]=='--' and argv[-1].endswith('user: edit file')
assert core.route('ls directory /etc/config')['local']=='ls -la /etc/config'

# Real Linux PTY, without touching the device console or OpenWrt services.
assert core.route('tty')['mode']=='shell'
assert core.perform('shell','tty').startswith('tty\n/dev/pts/')
updates=[]
script='import os,sys;print([os.isatty(i) for i in range(3)]);print("stderr",file=sys.stderr)'
result=core.exec_tty(sys.executable,'-c',script,emit=updates.append)
assert '[True, True, True]' in result and 'stderr' in result and '\r' not in result and updates
with patch.object(core.os,'openpty',side_effect=OSError('no devpts')):
    assert core.perform('shell','tty')=='tty\nPipe'
with patch.object(core,'execute') as retry:
    try:
        core.exec_tty(sys.executable,'-c','import time; time.sleep(1)',timeout=.1)
    except core.subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError('PTY timeout')
    retry.assert_not_called()
