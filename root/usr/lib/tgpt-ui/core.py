#!/usr/bin/python3
import hashlib
import json
import os
import platform
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

CORE = Path('/usr/lib/tgpt-ui/tgpt')
CLI = Path('/usr/bin/tgpt')
CONFIG = Path('/etc/tgpt-go.json')
STATE = Path('/var/run/tgpt-ui')
REPO = 'aandrew-me/tgpt'
ARCH = {'x86_64':'amd64', 'i686':'i386-softfloat', 'i386':'i386-softfloat',
        'aarch64':'arm64', 'armv7l':'arm-softfloat', 'armv6l':'arm-softfloat'}


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as f:
        json.dump(data, f)
    os.replace(f.name, path)


def execute(binary, *args, timeout=5):
    with tempfile.TemporaryDirectory() as home:
        return subprocess.run([binary, *args], cwd=home, stdin=subprocess.DEVNULL,
                              env={'HOME':home, 'PATH':'/usr/bin:/bin', 'NO_COLOR':'1'},
                              capture_output=True, text=True, timeout=timeout, check=True).stdout.strip()


def version(binary):
    value = execute(binary, '--version')
    if not re.fullmatch(r'tgpt \d+\.\d+\.\d+', value):
        raise ValueError('Versi TGPT tidak valid')
    return value.split()[1]


def install():
    arch = ARCH.get(platform.machine())
    if not arch:
        raise ValueError('Tidak ada binary resmi untuk CPU ini')
    if (CLI.exists() or CLI.is_symlink()) and not (CLI.is_symlink() and CLI.resolve() == CORE):
        raise ValueError('/usr/bin/tgpt sudah digunakan')
    with urllib.request.urlopen(f'https://api.github.com/repos/{REPO}/releases/latest', timeout=20) as r:
        release = json.load(r)
    tag = release['tag_name']
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise ValueError('Tag tidak valid')
    name = 'tgpt-linux-' + arch
    asset = next(a for a in release['assets'] if a['name'] == name)
    digest = asset['digest']
    if not re.fullmatch('sha256:[a-f0-9]{64}', digest) or not 0 < asset['size'] <= 64000000:
        raise ValueError('Metadata binary tidak valid')
    url = f'https://github.com/{REPO}/releases/download/{tag}/{name}'
    with tempfile.TemporaryDirectory(dir=CORE.parent) as folder:
        candidate = Path(folder) / name
        sha = hashlib.sha256()
        with urllib.request.urlopen(url, timeout=45) as body, candidate.open('wb') as out:
            while chunk := body.read(65536):
                if out.tell() + len(chunk) > asset['size']:
                    raise ValueError('Ukuran tidak valid')
                sha.update(chunk)
                out.write(chunk)
        if candidate.stat().st_size != asset['size'] or 'sha256:' + sha.hexdigest() != digest:
            raise ValueError('SHA256 tidak cocok')
        candidate.chmod(0o755)
        if 'v' + version(candidate) != tag:
            raise ValueError('Versi tidak cocok')
        os.replace(candidate, CORE)
    if not CLI.is_symlink():
        CLI.symlink_to(CORE)
    return tag


def ask(text, history):
    if not text.strip() or len(text) > 4000:
        raise ValueError('Prompt tidak valid')
    context = '\n'.join(m['role'] + ': ' + m['content'] for m in history[-8:])
    prompt = context[-12000:] + '\nuser: ' + text if context else 'user: ' + text
    provider = random.choice(['fx', 'isou', 'opencode'])
    answer = execute(CORE, '--provider', provider, '--quiet', '--whole', '--', prompt, timeout=22)
    if not answer or re.search(r'^(error|429|rate limit)', answer, re.I):
        raise ValueError('Layanan sedang tidak tersedia. Coba lagi nanti.')
    return answer[:16000]


# Native -s prompts on a TTY and -y executes arbitrary provider output.
# Use non-interactive generation and dispatch only fixed local diagnostics.
DIAGNOSTICS = {
    'uptime': ('/bin/busybox', 'uptime'),
    'free': ('/bin/busybox', 'free'),
    'df -h': ('/bin/busybox', 'df', '-h'),
    'uname -a': ('/bin/busybox', 'uname', '-a'),
}


def manual(data):
    shell, auto = data.get('shell', False), data.get('auto', False)
    if type(shell) is not bool or type(auto) is not bool or (auto and not shell):
        raise ValueError('Mode tidak valid')
    if not shell:
        return dict(text=ask(data['text'], []))
    instruction = 'Respond only with one OpenWrt shell command, without markdown. '
    if auto:
        instruction += 'Choose only from: ' + ', '.join(DIAGNOSTICS) + '. If unrelated reply NONE. '
    command = ask(instruction + data['text'], []).strip()
    if not auto:
        return dict(text=command)
    argv = DIAGNOSTICS.get(command)
    if not argv:
        return dict(error='Tidak dijalankan: perintah di luar daftar diagnostik.')
    return dict(text=command + '\n\n' + execute(*argv))


def run(action, data):
    c = read(CONFIG, dict(prompt='', interval=60, enabled=False))
    if action == 'save':
        c = {k:data[k] for k in ('prompt','interval','enabled')}
        if not (type(c['interval']) is int and 5 <= c['interval'] <= 1440 and
                type(c['enabled']) is bool and isinstance(c['prompt'], str) and
                len(c['prompt']) <= 4000 and (not c['enabled'] or c['prompt'].strip())):
            raise ValueError('Periksa prompt dan interval.')
        save(CONFIG, c)
    elif action == 'tx':
        return manual(data)
    elif action == 'chat':
        return dict(text=ask(data['text'], data.get('history', [])))
    elif action == 'now':
        save(STATE/'last', dict(at=int(time.time()), text=ask(c['prompt'], [])))
    elif action == 'update':
        save(STATE/'update', dict(pending=True, message='Menunggu pembaruan…'))
    try:
        current = version(CORE)
    except (OSError, ValueError, subprocess.SubprocessError):
        current = 'Tidak tersedia'
    return dict(c, version=current, arch=platform.machine(), last=read(STATE/'last', {}),
                update=read(STATE/'update', {}))


def worker():
    while True:
        if read(STATE/'update', {}).get('pending'):
            try:
                message = 'Core aktif: ' + install()
            except Exception as err:
                message = 'Pembaruan gagal: ' + type(err).__name__
            save(STATE/'update', dict(message=message))
        c = read(CONFIG, {})
        if c.get('enabled') and time.time() - read(STATE/'last', {}).get('at', 0) >= c['interval']*60:
            try:
                run('now', {})
            except Exception:
                save(STATE/'last', dict(at=int(time.time()), text='Permintaan gagal.'))
        time.sleep(3)


if __name__ == '__main__':
    STATE.mkdir(mode=0o700, exist_ok=True)
    if sys.argv[1] == 'install':
        print(install())
    else:
        worker()
