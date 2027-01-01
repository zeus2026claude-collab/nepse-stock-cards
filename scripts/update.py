"""Runs every step that keeps the page fresh. Nothing here needs an AI service.

  python scripts/update.py full   rebuild all data, retrain the network, then live prices and alerts
  python scripts/update.py rebuild   the same, even if there is no new trading day
  python scripts/update.py live   newest hourly prices and alerts only

State and published data live in ./data, which is public. Shares you follow are only ever stored there scrambled. Settings come from the environment:
  WATCHLIST   shares for phone alerts, e.g. "NABIL, NTC, CHCL>600, GVL<400"
  NTFY_TOPIC  the private ntfy topic that your phone is subscribed to
"""
import hashlib, hmac, json, os, re, runpy, shutil, subprocess, sys, tempfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S, D, SEED = ROOT / 'scripts', ROOT / 'data', ROOT / 'seed'
D.mkdir(exist_ok=True)
problems = []


def run(script, *args):
    """Run one step and return its output lines. The last line says how it went."""
    p = subprocess.run([sys.executable, str(S / script), *map(str, args)], capture_output=True, text=True, timeout=1500)
    lines = [x for x in p.stdout.splitlines() if x.strip()] or ['(no output)']
    print(f'--- {script}', *lines[-6:], sep='\n', flush=True)
    if p.returncode:
        problems.append(f'{script}: {lines[-1]}')
        print(p.stderr[-1500:])
    return lines


def state(name):
    """The saved file, or the starting copy that came with the project."""
    return D / name if (D / name).exists() else SEED / name


def company(work):
    """Ownership, balance sheets, dividends, rights and news. Runs every morning, even after a holiday."""
    work.mkdir(parents=True, exist_ok=True)
    prev = D / 'company.json'
    if run('company.py', work, D / 'stocks.json', prev if prev.exists() else '-')[-1].startswith('COMPANY_READY'):
        shutil.copy(work / 'company.json', D)


def full(work):
    last = '2000-01-01' if mode == 'rebuild' else json.loads((D / 'market.json').read_text())['date'] if (D / 'market.json').exists() else '2000-01-01'
    if not run('refresh.py', work, last)[-1].startswith('READY'):
        return
    if not any(x.startswith('TRENDS_READY') for x in run('trends.py', work, state('hourly.json'))):
        problems.append('trends did not finish, so the last good data stays up')
        return
    names = ['market', 'stocks', 'quarters', 'prices', 'mt', 'hourly']
    if run('history.py', work)[-1].startswith('HISTORY_READY'):
        shutil.rmtree(D / 'h', ignore_errors=True)
        shutil.copytree(work / 'out' / 'h', D / 'h')
        if run('backtest.py', work)[-1].startswith('TESTS_READY'):
            names.append('tests')
        if run('brokers.py', work, D, SEED)[-1].startswith('BROKERS_READY'):
            names.append('brokers')
    if run('forecast.py', work, state('forecast.json'))[-1].startswith('FORECAST_READY'):
        names.append('forecast')
    elif not (D / 'forecast.json').exists():
        shutil.copy(SEED / 'forecast.json', D)
    for n in names:
        shutil.copy(work / 'out' / f'{n}.json', D)


def code(text):
    """A one-way code, so public files do not show which shares you follow."""
    return hmac.new(os.environ.get('NTFY_TOPIC', '').encode(), text.encode(), hashlib.sha256).hexdigest()[:20]


def watchlist():
    """Turn 'MEN, NABIL>600' into the records alerts.py reads. A price target counts from the day it was first seen."""
    f = D / 'targets.json'
    seen = json.loads(f.read_text()) if f.exists() else {}
    today = json.loads((D / 'market.json').read_text())['date']
    out, keep = [], {}
    for item in re.sub(r'\s*([<>])\s*', r'\1', os.environ.get('WATCHLIST', '').upper()).replace('&', ' ').translate(str.maketrans(';|/"\'()[]:', ' ' * 10)).replace(',', ' ').split():
        item = item.strip('.-')
        if item in ('AND', 'WATCHLIST', ''):
            continue
        m = re.fullmatch(r'([A-Z0-9]{1,14})(?:([<>])(\d+(?:\.\d+)?))?', item)
        if not m:
            if item:
                print('skipped a watchlist entry that could not be read')
            continue
        tg = None
        if m[2]:
            keep[code(item)] = seen.get(code(item), today)
            tg = {'v': float(m[3]), 'u': m[2] == '>', 'at': keep[code(item)]}
        out.append({'s': m[1], 'tg': tg})
    f.write_text(json.dumps(keep))
    return out


def notify(lines):
    topic = os.environ.get('NTFY_TOPIC', '').strip()
    if not topic:
        print('no NTFY_TOPIC set, so no phone message')
        return False
    body = '\n'.join(lines[:12]) + (f'\n+{len(lines) - 12} more on the page' if len(lines) > 12 else '') + '\nLook before acting. Not buy or sell advice.'
    req = urllib.request.Request(os.environ.get('NTFY_URL', 'https://ntfy.sh') + '/' + topic, data=body.encode(), headers={'Title': f"Base Camp: {len(lines)} new alert{'s' if len(lines) > 1 else ''}"})
    try:
        urllib.request.urlopen(req, timeout=30).read()
        return True
    except Exception as e:  # the topic is private, so never print it
        problems.append(f'phone message failed: {type(e).__name__}')
        return False


def live_and_alerts(work):
    prev = D / 'live.json'
    if run('live.py', work, D / 'market.json', prev if prev.exists() else '-')[-1].startswith('LIVE_READY'):
        shutil.copy(work / 'live.json', D)
    box = work / 'in'
    box.mkdir(exist_ok=True)
    for n in ('market', 'stocks', 'prices', 'mt', 'live'):
        if (D / f'{n}.json').exists():
            shutil.copy(D / f'{n}.json', box)
    (box / 'watch.txt').write_text('\n'.join(json.dumps({'data': w}) for w in watchlist()))
    sys.argv = ['alerts.py', str(box), str(work)]
    try:
        found = runpy.run_path(str(S / 'alerts.py'))  # (id, text) for everything that is true right now
    except Exception as e:
        problems.append(f'alerts.py failed: {type(e).__name__}')
        return
    if (work / 'ipo.json').exists():
        shutil.copy(work / 'ipo.json', D)
    f = D / 'sent.json'
    sent = json.loads(f.read_text()) if f.exists() else {}
    day, now = found['LAST'], {code(i): text for i, text in found['out']}
    new = {k: v for k, v in now.items() if k not in sent}
    print('new alerts:', len(new))  # only the number: this log is public
    if new and notify(list(new.values())):
        sent.update(dict.fromkeys(new, day))
    # forget old records once they can no longer come back
    f.write_text(json.dumps({k: d for k, d in sent.items() if k in now or d >= day}))


mode = sys.argv[1] if len(sys.argv) > 1 else 'live'
with tempfile.TemporaryDirectory() as t:
    if mode == 'live' and not all((D / f'{n}.json').exists() for n in ('market', 'tests', 'brokers')):
        mode = 'rebuild'                                 # first run, or a new part was added
    if mode != 'live':
        full(Path(t) / 'full')
    if not (D / 'market.json').exists():
        sys.exit('There is no data yet and the first build failed. See the messages above.')
    if mode != 'live' or not (D / 'company.json').exists():
        company(Path(t) / 'company')
    w = Path(t) / 'live'
    w.mkdir()
    live_and_alerts(w)
flag = ROOT / 'problems.txt'
flag.unlink(missing_ok=True)
if problems:
    flag.write_text('\n'.join(problems))
    print('PROBLEMS:', *problems, sep='\n- ')
