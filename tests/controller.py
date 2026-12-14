import base64
import os
import runpy
import tempfile
from pathlib import Path
from unittest.mock import Mock
from tgpt.config_handler import ConfigHandler

with tempfile.TemporaryDirectory() as home:
    os.environ['HOME'] = home
    run = runpy.run_path('root/usr/lib/tgpt-ui/controller')['run']
    env = run.__globals__
    env['config'] = Path(home) / '.tgpt/config'
    env['read'] = lambda path, default: default.copy()
    assert run('save', dict(key='dummy'))['key'] == ''
    native = ConfigHandler()
    assert native.get_api_key() == 'dummy' and native.get_max_tokens() == 150
    post = env['requests'].post = Mock()
    post.return_value.json.return_value = {
        'choices': [{'message': {'content': 'ok'}}]*2,
        'data': [{'url': 'https://example.org/test.png'}]}
    assert run('tx', dict(text='test', number=2, temperature=0.2))['text'] == 'ok\n\nok'
    assert post.call_args.kwargs['json']['temperature'] == 0.2
    run('chat', dict(text='next', history=[dict(role='user',content='test')]))
    assert post.call_args.kwargs['json']['messages'][1]['content'] == 'next'
    assert run('gi', dict(text='test', image_size='small'))['urls']
    assert post.call_args.kwargs['json']['size'] == '256x256'
    assert run('gv', dict(png=base64.b64encode(b'\x89PNG\r\n\x1a\n').decode()))['urls']
    assert 'image' in post.call_args.kwargs['files']
