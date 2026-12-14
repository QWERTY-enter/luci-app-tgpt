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
    stub = b'#!/bin/sh\nif [ "$1" = --version ]; then echo tgpt 2.17.0; else echo "$6"; fi\n'
    asset = dict(name='tgpt-linux-amd64', size=len(stub), digest='sha256:'+hashlib.sha256(stub).hexdigest())
    meta = json.dumps(dict(tag_name='v2.17.0', assets=[asset])).encode()
    with patch('urllib.request.urlopen', side_effect=[io.BytesIO(meta),io.BytesIO(stub)]):
        assert core.install() == 'v2.17.0'
    assert core.version(core.CLI) == '2.17.0'
    assert core.run('chat', {'text':'--config=x'})['text'] == 'user: --config=x'
    assert core.run('update', {})['update']['pending']
    with patch('urllib.request.urlopen', side_effect=[io.BytesIO(meta),io.BytesIO(b'x'*len(stub))]):
        try:
            core.install()
        except ValueError as e:
            assert 'SHA256' in str(e)
        else:
            raise AssertionError('corrupt update accepted')
    assert core.CORE.read_bytes() == stub

with patch.object(core, 'ask', return_value='uptime') as ask, patch.object(core, 'execute', return_value='ok') as execute:
    request = dict(text='lama aktif', shell=True)
    assert core.run('tx', request)['text'] == 'uptime'
    execute.assert_not_called()
    request['auto'] = True
    assert core.run('tx', request)['text'] == 'uptime\n\nok'
    execute.assert_called_once_with('/bin/busybox', 'uptime')
    ask.return_value = 'uptime; date'
    assert 'error' in core.run('tx', request)
    execute.assert_called_once()
    request['shell'] = False
    try:
        core.run('tx', request)
    except ValueError:
        pass
    else:
        raise AssertionError('auto without shell')

import runpy
command = runpy.run_path('root/usr/lib/tgpt-ui/system-actions')['command']
assert command('hostname', 'router-1') == ['/bin/busybox', 'hostname', 'router-1']
assert command('cron:enable') == ['/etc/init.d/cron', 'enable']
assert command('sysntpd:restart') == ['/etc/init.d/sysntpd', 'restart']
for action, value in [('hostname','-f'), ('hostname','a; date'), ('unknown:restart',''), ('cron:stop','')]:
    try:
        command(action, value)
    except ValueError:
        continue
    raise AssertionError(action)
