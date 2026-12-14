#!/usr/bin/python3
import errno
import fcntl
import secrets
import select
import threading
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


def exec_tty(*argv, timeout=15, emit=None, publish=None):
    """Give a validated local command a private Linux PTY, never the router console."""
    try:
        master, slave = os.openpty()
    except (AttributeError, OSError):
        # Only fall back before starting the command. Never replay side effects.
        if publish:
            publish('PTY tidak tersedia · menggunakan pipe')
        return execute(*argv, timeout=timeout)

    proc = None
    output = bytearray()
    try:
        if publish:
            publish('TTY · ' + os.ttyname(slave))
        env = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin', 'TERM':'dumb', 'NO_COLOR':'1',
               'COLUMNS':'100', 'LINES':'30', 'HOME':'/'}
        proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave,
                                start_new_session=True, env=env, cwd='/')
        os.close(slave)
        slave = None
        deadline = time.monotonic()+timeout
        while True:
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, timeout)
            if not select.select([master], [], [], min(remaining, .2))[0]:
                if proc.poll() is not None:
                    break
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError as err:
                if err.errno == errno.EIO:  # Linux PTY EOF after slave closes
                    break
                raise
            if not chunk:
                break
            if len(output) < 64000:
                output.extend(chunk[:64000-len(output)])
                text = re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]', '', output.decode(errors='replace'))
                text = text.replace('\r\n', '\n').replace('\r', '\n')
                if len(text)>16000 or len(output)==64000:
                    text = text[:16000] + '\n… output dipotong'
                if emit:
                    emit(text)
        if proc.wait(timeout=max(.1, deadline-time.monotonic())):
            raise subprocess.CalledProcessError(proc.returncode, argv)
        return text.rstrip() if output else ''
    finally:
        if slave is not None:
            os.close(slave)
        os.close(master)
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()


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
    if CORE.is_file() and CLI.is_symlink() and CORE.stat().st_size == asset['size']:
        checksum = hashlib.sha256()
        with CORE.open('rb') as current:
            for block in iter(lambda: current.read(65536), b''):
                checksum.update(block)
        if 'sha256:' + checksum.hexdigest() == digest and 'v' + version(CORE) == tag:
            return tag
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


APP = 'QWERTY-enter/luci-app-tgpt'
APP_VERSION = '2.10.0-1'


def fetch_file(name, limit):
    url = f'https://api.github.com/repos/{APP}/contents/{name}?ref=main'
    request = urllib.request.Request(url, headers={'Accept':'application/vnd.github.raw+json'})
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read(limit+1)
    if not content or len(content) > limit:
        raise ValueError('Ukuran berkas tidak valid')
    return content


def revision(text):
    return tuple(map(int, re.split(r'[.-]', text)))


def download_ipk(folder):
    manifest = fetch_file('SHA256SUMS', 512).decode('ascii').strip()
    match = re.fullmatch(r'([0-9a-f]{64})  (luci-app-tgpt_(\d+\.\d+\.\d+-\d+)_all\.ipk)', manifest)
    if not match:
        raise ValueError('Manifest IPK tidak valid')
    digest, filename, target = match.groups()
    if revision(target) <= revision(APP_VERSION):
        return None, None
    content = fetch_file(filename, 4*1024*1024)
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError('SHA256 IPK tidak cocok')
    path = Path(folder)/filename
    path.write_bytes(content)
    return target, path


def update_status():
    status = read(STATE/'update', {})
    if status.get('pending') and time.time()-status.get('started', 0) > 600:
        return dict(message='Waktu tunggu habis. Periksa status opkg sebelum mencoba lagi.')
    return status


def update_all():
    def report(message, pending=True):
        save(STATE/'update', dict(message=message, pending=pending, started=time.time()))

    try:
        report('Memeriksa IPK di GitHub…')
        with tempfile.TemporaryDirectory(dir=STATE) as folder:
            try:
                target, path = download_ipk(folder)
            except (OSError, ValueError) as err:
                # Core updates remain available even if the app repository is offline.
                report('IPK gagal diperiksa. Memeriksa core…')
                report('IPK gagal diperiksa (' + type(err).__name__ + '). Core: ' + install(), False)
                return
            if not path:
                report('IPK sudah terbaru. Memeriksa core…')
                report('IPK ' + APP_VERSION + ' · Core ' + install(), False)
                return
            # postinst updates the core and restarts both TGPT and rpcd.
            report('Memasang IPK ' + target + ' dan core…')
            subprocess.run(['/bin/opkg', 'install', str(path)], check=True)
            status = subprocess.check_output(['/bin/opkg', 'status', 'luci-app-tgpt'], text=True)
            if 'Version: '+target not in status.splitlines() or not re.search(r'^Status: .* installed$', status, re.M):
                raise ValueError('Versi terpasang tidak sesuai')
            report('IPK ' + target + ' · Core ' + version(CORE) + '. Muat ulang halaman.', False)
    except Exception as err:
        report('Update gagal (' + type(err).__name__ + '). Periksa koneksi, ruang kosong dan opkg.', False)


def launch_update():
    # Run independently of procd's TGPT service: prerm stops that service.
    lock = (STATE/'installer.lock').open('a')
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if any(read(STATE/key, {}).get('active') for key in ('chat', 'last')):
            raise ValueError('Tugas masih aktif')
        save(STATE/'update', dict(pending=True, started=time.time(), message='Menyiapkan update…'))
        try:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'update-all'],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, pass_fds=(lock.fileno(),), cwd='/')
        except OSError:
            save(STATE/'update', dict(message='Installer tidak dapat dimulai.'))
            raise


ERROR_PREFIX = re.compile(r'^(?:error(?:\s*:| making request)|429\b|rate limit exceeded|too many requests|failed to (?:connect|fetch|send)|5\d\d\b)', re.I)
PROVIDERS = ('fx', 'isou', 'opencode')


class ServiceError(Exception):
    pass


OPENWRT_RELEASE = Path('/etc/openwrt_release')
OPENWRT_PROMPT = """You are the OpenWrt router assistant embedded in LuCI. The target is this OpenWrt device, not a desktop Linux host. Answer in the user's language. Preserve any requested machine-readable format exactly (JSON only or command name only, no Markdown).
For device tasks use BusyBox ash (/bin/sh), POSIX syntax, absolute paths, quoted arguments, opkg, UCI, ubus and /etc/init.d/<service>. Avoid bash-only syntax, GNU-only flags, sudo, apt and systemctl. Check optional tools with command -v. Never invent device state, installed packages, file contents or execution results.
For directory listings prefer ls -la /tmp or ls -la /etc/config, adapting the path to the request. LuCI runs supported listings and diagnostics locally. Do not claim that you ran commands or that this device lacks a shell. If a command requires the user's terminal, label it clearly.
For system file edits clarify the target and intended change first. Prefer UCI for /etc/config: inspect only relevant options, back up the affected file, preview uci changes, explain how to revert before commit, commit only the affected package, reload the relevant service and verify. For plain text use BusyBox vi after a backup. Explain restoration after commit. /tmp is volatile. Warn of connectivity loss before network changes. Never request secrets, private keys or full config dumps. Changes require administrator approval; generated text is not execution."""


def openwrt_prompt():
    # Only send a numeric release and architecture, never raw firmware metadata.
    try:
        release = OPENWRT_RELEASE.read_text(errors='replace')
    except OSError:
        release = ''
    match = re.search(r"^DISTRIB_RELEASE=['\"]?(\d{2}\.\d{1,2}(?:\.\d{1,3})?|SNAPSHOT)['\"]?$", release, re.M)
    version = match[1] if match else 'unknown'
    arch = platform.machine()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,24}', arch):
        arch = 'unknown'
    return f'{OPENWRT_PROMPT}\nOpenWrt release: {version}; architecture: {arch}.'


def ai_args(text, history, provider):
    if not text.strip() or len(text) > 4000:
        raise ValueError('Prompt tidak valid')
    context = '\n'.join(m['role'] + ': ' + m['content'] for m in history[-8:])
    prompt = context[-12000:] + '\nuser: ' + text if context else 'user: ' + text
    return [CORE, '--provider', provider, '--quiet', '--preprompt', openwrt_prompt(), '--', prompt]


def failure_reason(message):
    if re.search(r'\b429\b|rate limit|too many requests|quota exceeded', message, re.I):
        raise ServiceError('Batas layanan tercapai. Tunggu sebelum mencoba lagi.')
    if re.search(r'x509|certificate|tls handshake', message, re.I):
        raise ServiceError('TLS gagal. Periksa waktu router dan sertifikat CA.')
    if re.search(r'no such host|lookup |dns|network is unreachable', message, re.I):
        return 'Periksa koneksi WAN dan DNS router.'
    if re.search(r'timeout|timed out|deadline exceeded', message, re.I):
        return 'Provider tidak merespons tepat waktu.'
    return 'Provider gagal memberikan jawaban.'


def ask(text, history, publish=lambda step: None, emit=lambda output: None, cancelled=lambda: False):
    # Keep retries within the job lease. Never replay a partially answered request.
    deadline = time.monotonic() + 65
    for index, provider in enumerate(random.sample(PROVIDERS, len(PROVIDERS))):
        if cancelled():
            raise InterruptedError()
        publish('Menghubungi AI · %d/%d' % (index+1, len(PROVIDERS)))
        answer = ''

        def receive(value):
            nonlocal answer
            answer = value.strip()
            if answer and not ERROR_PREFIX.match(answer):
                emit(value)

        try:
            stream(ai_args(text, history, provider), receive, cancelled, deadline)
            if not answer:
                raise ConnectionError('empty')
            if ERROR_PREFIX.match(answer):
                raise ConnectionError(answer)
            return answer
        except (TimeoutError, subprocess.TimeoutExpired, ConnectionError) as err:
            if answer and not ERROR_PREFIX.match(answer):
                raise ServiceError('Respons terputus. Hasil sebagian dipertahankan.') from err
            reason = failure_reason(str(err) + ' ' + answer)
            if index+1 == len(PROVIDERS) or time.monotonic()+4 >= deadline:
                raise ServiceError(reason + ' Coba lagi nanti.') from err
            publish(reason + ' Mencoba layanan lain…')
            for _ in range(5 * (index+1)):
                if cancelled():
                    raise InterruptedError()
                time.sleep(.2)


# Native -s prompts on a TTY and -y executes arbitrary provider output.
# Use non-interactive generation and dispatch only fixed local diagnostics.
DIAGNOSTICS = {
    'date': ('/bin/busybox', 'date'),
    'uptime': ('/bin/busybox', 'uptime'),
    'free': ('/bin/busybox', 'free'),
    'df -h': ('/bin/busybox', 'df', '-h'),
    'uname -a': ('/bin/busybox', 'uname', '-a'),
}


CACHE = Path('/proc/sys/vm/drop_caches')
ALIASES = {
    'cek ram': 'free', 'cek memori': 'free', 'cek penyimpanan': 'df -h',
    'lama aktif': 'uptime', 'cek kernel': 'uname -a',
    'bersihkan cache system': 'bersihkan cache sistem',
    'hapus cache sistem': 'bersihkan cache sistem',
    'bersihkan cache': 'bersihkan cache sistem',
}


CHECKUP = ('uptime', 'free', 'df -h', 'uname -a')


def capabilities():
    # Discover kernel counters on this device. Never accept provider-supplied paths.
    sources = dict(DIAGNOSTICS)
    for metric in ('meminfo', 'loadavg', 'vmstat', 'pressure/cpu', 'pressure/memory', 'pressure/io'):
        path = Path('/proc') / metric
        if path.is_file():
            sources[metric] = ('/bin/busybox', 'cat', str(path))
    for path in sorted(Path('/sys/class/thermal').glob('thermal_zone[0-9]*/temp'))[:12]:
        if path.is_file():
            sources[path.parent.name] = ('/bin/busybox', 'cat', str(path))
    if Path('/proc/stat').is_file():
        sources['cpu_usage'] = None
    return sources


def cpu_usage():
    def snapshot():
        with open('/proc/stat') as f:
            return {row[0]:list(map(int,row[1:9])) for row in map(str.split,f) if row and row[0].startswith('cpu')}
    before = snapshot()
    time.sleep(.4)
    lines = []
    for cpu, values in snapshot().items():
        if cpu in before:
            delta = [b-a for a,b in zip(before[cpu], values)]
            total = sum(delta)
            if total > 0:
                lines.append(f'{cpu}: {100*(total-sum(delta[3:5]))/total:.1f}%')
    return '\n'.join(lines) or 'Sampel CPU belum tersedia.'


def parse_plan(raw, sources):
    # Parse fenced or plain JSON, including the legacy list of strings.
    match = re.search(r'```(?:json)?\s*(.*?)```', raw, re.S | re.I)
    try:
        plan = json.loads(match[1] if match else raw)
    except ValueError:
        return []
    if not isinstance(plan, list) or not 1 <= len(plan) <= 6:
        return []
    steps = []
    for item in plan:
        step = {'source':item} if isinstance(item, str) else item
        if not isinstance(step, dict) or set(step)-{'source','contains','sort','limit'}:
            return []
        key, pattern, limit = step.get('source'), step.get('contains',''), step.get('limit',50)
        if (not isinstance(key,str) or key not in sources or type(limit) is not int or not 1 <= limit <= 100
                or not isinstance(pattern,str) or len(pattern)>64 or step.get('sort') not in (None,'asc','desc')):
            return []
        if step not in steps:
            steps.append(step)
    return steps


def local_plan(text, sources):
    rules = [('suhu|temperatur|thermal', [k for k in sources if k.startswith('thermal_zone')]),
             (r'\bcpu\b|prosesor', ['cpu_usage','loadavg']),
             (r'\bram\b|memori|memory', ['free','meminfo']),
             ('disk|penyimpanan|storage', ['df -h']),
             ('lambat|lemot|kinerja|performa', ['cpu_usage','loadavg','free','df -h'])]
    names = [key for pattern,keys in rules if re.search(pattern,text,re.I) for key in keys if key in sources]
    return [{'source':key} for key in list(dict.fromkeys(names))[:6]]


def diagnostics(text, publish):
    sources = capabilities()
    if text == 'cek sistem':
        plan = [{'source':key} for key in CHECKUP]
    else:
        publish('Menyusun pemeriksaan sesuai perangkat')
        instruction = ('Plan read-only OpenWrt diagnostics. Return only a JSON array of 1-6 objects. '
                       'Example: [{"source":"meminfo","contains":"Cached","limit":4}]. '
                       'Optional contains is a literal substring, sort asc/desc by first number, limit 1-100. '
                       'For temperature use thermal_zone sources. Choose source IDs only from '
                       + json.dumps(list(sources)) + '. If unsupported return []. Request: ')
        try:
            plan = parse_plan(ask(instruction + text[:3400], [], publish), sources)
        except (ServiceError, OSError, subprocess.SubprocessError):
            plan = []
        if not plan:
            publish('Mencocokkan metrik lokal')
            plan = local_plan(text, sources)
        if not plan:
            return 'Tidak ada metrik yang cocok. Tersedia di perangkat ini: ' + ', '.join(sources)
    results = []
    for step in plan:
        key = step['source']
        publish('Memeriksa: ' + key)
        try:
            output = cpu_usage() if key=='cpu_usage' else exec_tty(*sources[key], timeout=3, publish=publish)
            if key.startswith('thermal_zone'):
                output = f'{int(output)/1000:.1f} °C'
            pattern = step.get('contains','').casefold()
            rows = [line for line in output.splitlines() if pattern in line.casefold()]
            if step.get('sort'):
                def numeric(line):
                    match = re.search(r'(?<![a-zA-Z0-9])\d+(?:\.\d+)?', line)
                    return float(match[0]) if match else 0
                rows.sort(key=numeric, reverse=step['sort']=='desc')
            output = '\n'.join(rows[:step.get('limit',50)]) or 'Tidak ada baris yang sesuai.'
        except (OSError, subprocess.SubprocessError, ValueError):
            output = 'Metrik tidak dapat dibaca.'
        results.append(key + '\n' + output[:2500])
    return '\n\n'.join(results)


# The public provider never receives local paths or listing output.
LIST_DIRS = {'/', '/tmp', '/etc', '/etc/config', '/var', '/var/log', '/mnt', '/www',
             '/bin', '/sbin', '/usr', '/usr/bin', '/usr/sbin', '/overlay'}


def listing(text, previous=''):
    text = re.sub(r'^(?:(?:tolong|please|coba|lalu|sekarang|kemudian)\s+)+', '', text)
    base = previous if previous in LIST_DIRS else '/tmp'
    if previous in LIST_DIRS and text in ('tampilkan file tersembunyi', 'lihat semua', 'tampilkan semua',
                                          'show hidden files', 'lebih detail', 'ulangi', 'cek lagi'):
        text = 'ls -la'
    if previous in LIST_DIRS and re.fullmatch(r'(?:di |kalau )?/[a-z/]*', text):
        text = 'ls -la ' + text.split()[-1]
    command = re.fullmatch(r'ls(?: -([alhA1]{1,5}))?(?: ((?!-)[a-z0-9_/.-]+))?', text)
    if command:
        flags, path = command.groups()
    else:
        request = re.fullmatch(
            r'(?:ls|list|show|lihat|tampilkan|daftar|buka|cek|periksa|apa)(?: (?:isi|files?|semua|directory|direktori|folder|di|in|of|yang|ada))* ([a-z0-9_/.-]+)', text)
        if not request:
            return None
        flags, path = 'la', request[1]
    path = (('/'+path.strip('/')) if path else base)
    if path not in LIST_DIRS:
        return None
    args = ('/bin/busybox', 'ls') + (('-'+flags,) if flags else ()) + (path,)
    return ' '.join(args[1:]), args


def resolve(mode, text):
    name = ' '.join(text.lower().split()).rstrip('.!')
    if mode == 'shell':
        entry = listing(' '.join(text.split()).strip('`').rstrip('?!')) or listing(name.rstrip('?'))
        if entry:
            return entry
    name = ALIASES.get(name, name)
    if mode == 'agent':
        if not text.strip():
            raise ValueError('Isi pertanyaan terlebih dahulu.')
        return text.strip(), None
    if mode == 'shell' and re.fullmatch(r'(?:cek|check|periksa) (?:sistem|system|router)(?: ini)?', name):
        return 'cek sistem', None
    if mode == 'shell' and name == 'tty':
        return name, (sys.executable, '-c', "import os; print(os.ttyname(0) if os.isatty(0) else 'Pipe')")
    if mode == 'shell' and name in DIAGNOSTICS:
        return name, DIAGNOSTICS[name]
    if mode == 'system':
        if name == 'bersihkan cache sistem':
            return name, None
        if re.fullmatch(r'(restart|enable|disable) (cron|sysntpd)', name):
            op, service = name.split()
            return name, ('/etc/init.d/' + service, op)
        if re.fullmatch(r'hostname [a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', name):
            return name, ('/bin/busybox', 'hostname', name.split()[1])
    if mode == 'shell':
        raise ValueError('Perintah Shell tidak dikenal. Coba cek RAM, uptime, df -h atau uname -a.')
    raise ValueError('Perintah Sistem tidak dikenal. Coba bersihkan cache sistem atau restart cron.')


def perform(mode, text):
    name, argv = resolve(mode, text)
    if mode == 'agent' or name == 'cek sistem':
        return diagnostics(name, lambda step: None)
    if mode == 'system' and argv is None:
        os.sync()
        CACHE.write_text('3\n')
        return 'Permintaan pelepasan cache RAM diterima kernel. File dan konfigurasi tidak dihapus.'
    output = exec_tty(*argv, timeout=15)
    return name + '\n' + (output or 'Berhasil dijalankan.')


OPKG = '/bin/opkg'
PACKAGE = re.compile(r'[a-z0-9][a-z0-9+._-]{0,95}')


def package_intent(text):
    return re.search(r'\b(?:instal+l?|menginstal|pasang|memasang|carikan|cari paket|rekomendasi paket)\b', text, re.I)


def route(text, schedule=False, previous=''):
    # -s requests a preview, never an interactive root shell.
    if re.match(r'^(?:tgpt\s+)?-s(?:\s|$)', text):
        prompt = re.sub(r'^(?:tgpt\s+)?-s\s*', '', text).strip().strip('"').strip("'")
        if not prompt:
            return dict(error='Contoh: -s cek RAM')
        for mode in ('shell', 'system'):
            try:
                name, _ = resolve(mode, prompt)
                result = dict(mode=mode, command=name)
                if name.startswith('ls '):
                    result['directory'] = name.split()[-1]
                return result
            except ValueError:
                pass
        if prompt.startswith('-'):
            return dict(error='Gunakan -s tanpa opsi tambahan.')
        instruction = ('Select one exact OpenWrt diagnostic from ' + json.dumps(list(DIAGNOSTICS)) +
                       '. Output only its name, or NONE if unrelated. Request: ')
        try:
            name = execute(*ai_args(instruction + prompt[:500], [], random.choice(PROVIDERS)), timeout=12).strip('`')
        except (OSError, subprocess.SubprocessError):
            return dict(error='AI tidak merespons. Coba -s cek sistem.')
        if name in DIAGNOSTICS:
            return dict(mode='shell', command=name)
        return dict(error='Tidak ada perintah yang sesuai. Tidak ada tindakan dijalankan.')
    normalized = ' '.join(text.split()).strip('`').rstrip('?!')
    entry = listing(normalized, previous) or listing(normalized.lower(), previous)
    if entry:
        return dict(mode='shell', local=entry[0], directory=entry[1][-1])
    if re.match(r'^(?:ls(?:\s|$)|(?:list|show|tampilkan|lihat|daftar) (?:directory|folder|direktori)\b)', normalized, re.I):
        return dict(error='Direktori atau opsi ls tidak didukung. Contoh: ls -la /tmp. Permintaan tetap lokal.')
    # Classify locally before sending any prompt to a public service.
    for mode in ('shell', 'system'):
        try:
            resolve(mode, text)
            return dict(mode=mode)
        except ValueError:
            pass
    if package_intent(text):
        if schedule:
            return dict(error='Cari dan konfirmasi pemasangan paket melalui Chat.')
        return dict(mode='agent')
    if re.search(r'\b(cek|check|periksa|diagnosis|diagnosa|analisis|kenapa|berapa|tampilkan|urutkan|pantau|lihat|ukur|bagaimana)\b', text, re.I) and re.search(
            r'\b(router|sistem|system|memori|memory|ram|disk|kernel|cpu|storage|penyimpanan|suhu|temperatur|prosesor|loadavg|meminfo|vmstat)\b', text, re.I):
        return dict(mode='agent')
    return dict(mode='ai')


def package_terms(text, agent, publish):
    query = text.lower()
    words = re.findall(r'[a-z0-9][a-z0-9+._-]+', query)
    ignore = 'saya mau ingin tolong bisa apakah untuk di router ini openwrt instal install menginstal pasang memasang carikan cari paket rekomendasi opkg dong yang'.split()
    terms = [w.rstrip('.') for w in words if w not in ignore and len(w)>2]
    if re.search(r'ad[ -]?block|blokir iklan|pemblokir iklan', query):
        terms = ['adblock', 'adblock-fast', 'adguardhome']
    if agent:
        publish('AI mencari nama paket')
        prompt = 'Suggest up to four relevant OpenWrt opkg package names as a JSON array only: '+text[:500]
        try:
            suggestions = json.loads(execute(*ai_args(prompt, [], random.choice(PROVIDERS)), timeout=12))
            if isinstance(suggestions, list):
                extra = [s for s in suggestions[:4] if isinstance(s,str) and PACKAGE.fullmatch(s)]
                terms = terms[:3]+extra+terms[3:]
        except (ValueError, OSError, subprocess.SubprocessError):
            publish('Menggunakan kata kunci lokal')
    return list(dict.fromkeys(t for t in terms if PACKAGE.fullmatch(t)))[:6]


def installed_packages():
    return {line.split(' - ',1)[0] for line in execute(OPKG, 'list-installed', timeout=10).splitlines()}


def recommend(text, agent, job, publish):
    terms = package_terms(text, agent, publish)
    if not terms:
        raise ServiceError('Sebutkan paket atau kebutuhan, misalnya install DNS adblock.')
    publish('Memperbarui indeks opkg')
    try:
        execute(OPKG, 'update', timeout=40)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ServiceError('Indeks opkg gagal diperbarui. Periksa WAN, DNS dan feed OpenWrt.')
    publish('Mencocokkan feed dengan paket terpasang')
    installed = installed_packages()
    matches = {}
    for term in terms:
        for row in execute(OPKG, 'list', '*'+term+'*', timeout=5).splitlines():
            fields = row.split(' - ', 2)
            name = fields[0]
            if len(fields)<2 or not PACKAGE.fullmatch(name) or term not in name or name.startswith('luci-i18n-'):
                continue
            if name == 'luci-app-tgpt':
                continue
            matches[name] = fields
    def rank(name):
        for index, term in enumerate(terms):
            if name in (term, 'luci-app-'+term):
                return index, not name.startswith('luci-app-'), name
        return len(terms), len(name), name
    names = sorted(matches, key=rank)[:6]
    if not names:
        raise ServiceError('Paket tidak ditemukan di feed perangkat. Coba nama yang lebih spesifik.')
    job['choices'] = [n for n in names if n not in installed]
    lines = ['Rekomendasi dari feed router:']
    for n in names:
        fields = matches[n]
        status = ' · terpasang' if n in installed else ''
        description = fields[2][:140] if len(fields)>2 else ''
        lines.append(f'{n} · {fields[1]}{status}\n{description}')
    if 'adblock' in terms:
        lines.append('Pilih satu solusi DNS. Utamakan luci-app-adblock jika tersedia untuk pengaturan lewat LuCI. Instalasi tidak mengonfigurasi DNS.')
    return '\n\n'.join(lines)


def install_package(name, publish):
    if not PACKAGE.fullmatch(name):
        raise PermissionError()
    if name in installed_packages():
        return name + ' sudah terpasang.'
    publish('Memasang ' + name)
    # Do not kill opkg mid-transaction or automatically replay an installation.
    result = subprocess.run([OPKG, 'install', name], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode or name not in installed_packages():
        raise ServiceError('Instalasi gagal atau belum terverifikasi. Periksa ruang flash, dependensi dan feed opkg.')
    return name + ' berhasil dipasang dan diverifikasi. Periksa konfigurasi sebelum mengaktifkan layanan.'


# One RAM-backed slot per channel. Only the procd worker consumes queued jobs.
def enqueue(channel, data, install_name=None):
    mode = data.get('mode', 'ai')
    text = data['text'] if channel == 'chat' else data['prompt']
    search = channel == 'chat' and mode in ('shell','agent') and bool(package_intent(text))
    if mode != 'ai' and not search and not install_name:
        resolve(mode, text)
    if not text.strip() or len(text) > 4000:
        raise ValueError()
    if update_status().get('pending'):
        raise ValueError('Update sedang berjalan')
    path = STATE/channel
    with (STATE/'queue.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = read(path, {})
        if old.get('active') and (old.get('installing') or time.time()-old['at'] < 100):
            raise ValueError('Tugas sebelumnya masih berjalan. Tunggu hingga selesai.')
        job = dict(id=secrets.token_hex(16), mode=mode, at=time.time(), active=True,
                   text='', steps=['Antrean'], elapsed=0)
        if install_name:
            if (channel != 'chat' or old.get('id') != data.get('id') or old.get('active') or
                    time.time()-old['at'] > 300 or install_name not in old.get('choices', [])):
                raise ValueError('Pilihan kedaluwarsa. Cari paket kembali.')
            job['installing'] = True
        save(path, dict(job, request=dict(text=text, history=data.get('history', [])[-8:],
                                          search=search, package=install_name)))
        return job


def progress(action, data, privileged):
    channel = 'last' if data.get('schedule') else 'chat'
    job = read(STATE/channel, {})
    job.pop('request', None)
    if channel == 'chat' and (not job or job['id'] != data.get('id')):
        return dict(error='Sesi sudah berakhir.')
    if action == 'stop' and job.get('active'):
        if data.get('id') != job['id'] or job['mode'] != 'ai':
            raise PermissionError()
        save(STATE/(channel+'.stop'), job['id'])
    return job


def stream(argv, emit, cancelled, ai_deadline=None):
    with tempfile.TemporaryDirectory() as home:
        proc = subprocess.Popen(argv, cwd=home, env={'HOME':home, 'PATH':'/usr/bin:/bin', 'NO_COLOR':'1'},
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = min(ai_deadline, time.monotonic()+18) if ai_deadline else time.monotonic()+60
        pipes = [proc.stdout, proc.stderr]
        errors = bytearray()
        raw = bytearray()
        try:
            while pipes:
                if cancelled():
                    raise InterruptedError()
                if time.monotonic() > deadline:
                    raise TimeoutError('timeout ' + errors.decode(errors='ignore'))
                ready = select.select(pipes, [], [], .2)[0]
                if not ready:
                    continue
                pipe = ready[0]
                chunk = os.read(pipe.fileno(), 4096)
                if not chunk:
                    pipes.remove(pipe)
                    continue
                if pipe is proc.stderr:
                    errors.extend(chunk[:4096-len(errors)])
                    continue
                if ai_deadline and chunk.strip():
                    deadline = min(ai_deadline, time.monotonic()+22)
                raw.extend(chunk)
                if len(raw) > 64000:
                    raise ValueError()
                emit(re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]', '', raw.decode(errors='ignore'))[:16000])
            if proc.wait(timeout=2) or (ai_deadline and not raw.strip()):
                raise ConnectionError(errors.decode(errors='ignore'))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()


def consume(channel):
    path = STATE/channel
    job = read(path, {})
    request = job.pop('request', None)
    if not request:
        if job.get('active') and time.time()-job['at'] > 90:
            job.update(active=False, error='Worker terputus.')
            save(path, job)
        return
    start = time.monotonic()
    last_write = 0

    def publish(step=None):
        nonlocal last_write
        if step:
            job['steps'].append(step)
        last_write = time.monotonic()
        job['elapsed'] = round(last_write-start, 1)
        save(path, job)

    def emit(text):
        job['text'] = text
        if job['steps'][-1] != 'Menerima output':
            publish('Menerima output')
        elif time.monotonic()-last_write > .2:
            publish()

    def cancelled():
        return read(STATE/(channel+'.stop'), '') == job['id']

    try:
        text = request['text']
        if request.get('search') or request.get('package'):
            with (STATE/'installer.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if request.get('package'):
                    job['text'] = install_package(request['package'], publish)
                else:
                    job['text'] = recommend(text, job['mode']=='agent', job, publish)
        elif job['mode'] == 'ai':
            job['text'] = ask(text, request['history'], publish, emit, cancelled)
        else:
            name, argv = resolve(job['mode'], text)
            if job['mode'] == 'agent' or name == 'cek sistem':
                job['text'] = diagnostics(name, publish)
            elif argv:
                publish('Menjalankan: ' + name)
                output = exec_tty(*argv, emit=emit, publish=publish)
                job['text'] = name + '\n' + (output or 'Berhasil dijalankan.')
            else:
                publish('Menjalankan: ' + name)
                job['text'] = perform(job['mode'], text)
        step = 'Selesai'
    except InterruptedError:
        step = 'Dihentikan'
    except Exception as err:
        step = 'Gagal'
        if isinstance(err, ServiceError):
            job['error'] = str(err)
        elif isinstance(err, FileNotFoundError):
            job['error'] = 'Program tidak ditemukan. Periksa core TGPT atau utilitas lokal.'
        elif isinstance(err, PermissionError):
            job['error'] = 'Akses ditolak. Periksa izin eksekusi pada router.'
        elif isinstance(err, (TimeoutError, subprocess.TimeoutExpired)):
            job['error'] = 'Tugas lokal terlalu lama. Periksa status sebelum mengulang.'
        else:
            job['error'] = 'Tugas gagal. Periksa layanan dan log router.'
    job.update(active=False, at=time.time())
    publish(step)


def local_request(action, data):
    """RPC boundary: bind a single-use confirmation to an exact local request."""
    mode = data['mode']
    if mode not in ('shell', 'system', 'agent') or action not in ('install-package', 'start', 'save', 'plan'):
        raise PermissionError()
    note = []
    if action == 'install-package':
        if mode == 'system' or not PACKAGE.fullmatch(data['package']):
            raise PermissionError()
        name = 'opkg install ' + data['package']
        note.append('Paket dan dependensi dipasang sebagai root. Jangan matikan router.')
    elif mode == 'system' and (action == 'start' or
            (action == 'save' and (data.get('enabled') or data.get('immediate')))):
        name = resolve(mode, data['text'] if action == 'start' else data['prompt'])[0]
        if name == 'bersihkan cache sistem':
            note.append('Router dapat melambat sementara.')
        if action == 'start' or data.get('immediate'):
            note.append('Jalankan sekarang.')
        if action == 'save' and data.get('enabled'):
            interval = data['interval']
            if type(interval) is not int or not 5 <= interval <= 1440:
                raise ValueError('Interval harus 5–1440 menit.')
            note.append(f'Ulangi setiap {interval} menit tanpa konfirmasi berikutnya. Bisa langsung berjalan.')
    else:
        return run(action, data, privileged=True)

    token = data.get('approval')
    payload = {k:v for k,v in data.items() if k != 'approval'}
    digest = hashlib.sha256(json.dumps([action, payload], sort_keys=True).encode()).hexdigest()
    path = STATE/'approval'
    with (STATE/'approval.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if token is None:
            token = secrets.token_hex(24)
            save(path, dict(token=token, digest=digest, expires=time.monotonic()+90))
            return dict(approval=token, name=name, note=' '.join(note))
        pending = read(path, {})
        if (not isinstance(token, str) or pending.get('digest') != digest or
                not secrets.compare_digest(token, pending['token']) or time.monotonic() >= pending['expires']):
            raise ValueError('Persetujuan tidak valid atau kedaluwarsa. Kirim ulang permintaan.')
        path.unlink()
    return run(action, payload, privileged=True)


def run_task(c):
    mode = c['mode'] if 'mode' in c else 'ai'
    answer = ask(c['prompt'], []) if mode == 'ai' else perform(mode, c['prompt'])
    save(STATE/'last', dict(at=int(time.time()), text=answer))


def run(action, data, privileged=False):
    c = read(CONFIG, dict(prompt='', interval=60, enabled=False))
    mode = data.get('mode', 'ai')
    if mode not in ('ai', 'shell', 'system', 'agent') or (mode != 'ai' and not privileged):
        raise PermissionError()
    if action == 'route':
        return route(data['text'], data.get('schedule', False), data.get('previous', ''))
    if action in ('progress', 'stop'):
        return progress(action, data, privileged)
    if action == 'install-package':
        if not privileged or mode not in ('shell','agent') or not PACKAGE.fullmatch(data['package']):
            raise PermissionError()
        return enqueue('chat', dict(data, text=data['package']), data['package'])
    if action == 'start':
        return enqueue('chat', data)
    if action == 'plan':
        return dict(name=resolve(mode, data['text'])[0])
    if action == 'save':
        c = {k:data[k] for k in ('prompt','interval','enabled')}
        if type(c['interval']) is not int or not 5 <= c['interval'] <= 1440:
            raise ValueError('Interval harus 5–1440 menit (bilangan bulat).')
        if not (type(c['enabled']) is bool and isinstance(c['prompt'], str) and
                len(c['prompt']) <= 4000 and (not c['enabled'] or c['prompt'].strip())):
            raise ValueError('Periksa prompt dan status jadwal.')
        c['mode'] = mode
        if mode != 'ai':
            c['prompt'] = resolve(mode, c['prompt'])[0]
        if data.get('immediate') is True:
            enqueue('last', c)
        save(CONFIG, c)
    elif action == 'chat':
        if mode != 'ai':
            return dict(text=perform(mode, data['text']))
        return dict(text=ask(data['text'], data.get('history', [])))
    elif action == 'now':
        if mode != c.get('mode', 'ai') or data.get('prompt') != c['prompt']:
            raise ValueError('Jadwal berubah')
        run_task(c)
    elif action == 'update':
        launch_update()
    try:
        current = version(CORE)
    except (OSError, ValueError, subprocess.SubprocessError):
        current = 'Tidak tersedia'
    return dict(c, version=current, arch=platform.machine(), last=progress('progress', {'schedule':True}, privileged),
                appVersion=APP_VERSION, update=update_status())


def worker():
    threads = {}
    tick = 0
    while True:
        for channel in ('chat', 'last'):
            if channel in threads and threads[channel].is_alive():
                continue
            state = read(STATE/channel, {})
            if state.get('active'):
                threads[channel] = threading.Thread(target=consume, args=(channel,))
                threads[channel].start()
            elif channel == 'chat' and state and time.time()-state['at'] > 300:
                with (STATE/'queue.lock').open('a') as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    if read(STATE/channel, {}).get('id') == state['id']:
                        (STATE/channel).unlink()
        if time.monotonic() >= tick:
            tick = time.monotonic()+3
            c = read(CONFIG, {})
            last = read(STATE/'last', {})
            if c.get('enabled') and not last.get('active') and time.time()-last.get('at', 0) >= c['interval']*60:
                try:
                    enqueue('last', c)
                except ValueError:
                    pass
        time.sleep(.5)


if __name__ == '__main__':
    STATE.mkdir(mode=0o700, exist_ok=True)
    if sys.argv[1] == 'install':
        print(install())
    elif sys.argv[1] == 'update-all':
        update_all()
    else:
        worker()
