"""Ownership, balance sheet, dividends, rights issues and news for every ordinary share.
Usage: python3 company.py WORKDIR STOCKS_JSON PREV_COMPANY_JSON|-
Writes WORKDIR/company.json. Last line is COMPANY_READY <n>, or an error.
Each source is read on its own: if one is down, that part keeps its last good values."""
import csv, datetime as dt, glob, io, json, os, re, statistics, subprocess, sys

W, STOCKS, PREV = sys.argv[1], sys.argv[2], sys.argv[3]
SRC = os.path.join(W, 'src')
os.makedirs(SRC, exist_ok=True)
S = [x for x in json.load(open(STOCKS)) if x.get('f')]           # ordinary shares only
BY = {x['s']: x for x in S}
TODAY = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=45)).date()
OLD = json.load(open(PREV)) if PREV != '-' and os.path.exists(PREV) else {'c': {}, 'src': {}}
C, when = {s: {} for s in BY}, dict(OLD.get('src', {}))


def pull(repo, *paths):
    d = os.path.join(SRC, repo.replace('/', '_'))
    if not os.path.exists(d):
        subprocess.run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--no-checkout', f'https://github.com/{repo}', d], check=True, timeout=300)
        subprocess.run(['git', '-C', d, 'sparse-checkout', 'set', '--no-cone', *paths], check=True, timeout=60)
        subprocess.run(['git', '-C', d, 'checkout', '-q'], check=True, timeout=600)
    return d


def rows(path):
    return list(csv.DictReader(io.StringIO(open(path, encoding='utf-8-sig', errors='replace').read())))


def num(v):
    m = re.match(r'\s*(-?[\d,]*\.?\d+)', str(v or ''))
    return float(m[1].replace(',', '')) if m else None


def day(v):
    m = re.match(r'\d{4}-\d\d-\d\d', str(v or ''))
    return m[0] if m else None


def fy_of(d):
    """Nepali fiscal year, which starts in mid July, for a western date."""
    y, m, x = map(int, d.split('-'))
    y += 57 if (m, x) >= (7, 17) else 56
    return f'{y}/{(y + 1) % 100:02d}'


def part(keys, fn):
    try:
        got, asof, least = fn()
        if len(got) < least:
            raise ValueError(f'only {len(got)} companies')
        when[keys[0]] = asof
    except Exception as e:
        print('kept the old', keys[0], 'because', type(e).__name__, e)
        got = {s: {k: v for k, v in x.items() if k in keys} for s, x in OLD['c'].items()}
    for s, x in got.items():
        if s in C:
            C[s].update(x)


def ownership():
    d = pull('mekalimaicha/Nepse-Index-Scarper', '/data/indices/Promoter Lock In.csv', '/data/fundamental/Dividend History.csv')
    out, asof = {}, ''
    for r in rows(d + '/data/indices/Promoter Lock In.csv'):
        t, p, u = num(r['Listed Share']), num(r['Promoter Share']), num(r['Public Share'])
        if not t:
            continue
        asof = max(asof, r.get('As Of:') or '')
        h = BY.get(r['Symbol'].strip())
        if h and h.get('mc') and h.get('p') and t < .3 * h['mc'] * 1e7 / h['p']:
            t, p = round(h['mc'] * 1e7 / h['p'], -3), None    # a slip in this source: use the market's own count
        x = {'sh': int(t)}
        if p is not None and u is not None and abs(t - p - u) <= t * .001:
            x |= {'pr': int(p), 'pu': int(u)}
            lock = day(r['Promoter Lock In Date'])
            if r['Status'] == 'Locked' and lock and lock > str(TODAY):
                x['lk'] = lock
                mf = day(r['Mutual Fund Lock In Date'])
                if mf and mf > str(TODAY):
                    x['mk'] = mf
        out[r['Symbol'].strip()] = x
    return out, asof, 200


def balance():
    d = pull('menaceXnadin/nepse-historical-market-data-csv', '/data/quarterly_reports.csv')
    R = {}
    for r in rows(d + '/data/quarterly_reports.csv'):
        m, q = re.match(r'0(\d\d)/0?(\d\d)$', r['fiscal_year']), re.match(r'q([1-4])', r['quarter'])
        if r['symbol'] in BY and m and q:
            R.setdefault(r['symbol'], {})[(2000 + int(m[1]), int(q[1]))] = r
    newest = max(y * 4 + q for v in R.values() for y, q in v)
    cr = lambda v: None if v is None else round(v / 1e7, 2)

    def read(r):
        g = lambda k: num(r.get(k))
        paid, eq, ta, bv, res = g('paidup_capital'), g('total_equity'), g('total_assets'), g('net_worth'), g('reserve_surplus')
        x = {'pd': cr(paid)} if paid else {}
        face = 10 if r['symbol'] == 'SHL' else 100
        # equity has to agree with the published book value per share, or nothing built on it is shown
        if paid and eq is not None and bv is not None and abs(bv * paid / face - eq) <= max(abs(eq), paid) * .15:
            x['eq'] = cr(eq)
            x['rs'] = cr(eq - paid)
            if ta and ta > max(eq, 0):
                x |= {'ta': cr(ta), 'ow': cr(ta - eq)}
        elif paid and eq is None and bv is not None:          # older reports give only the book value per share
            x['rs'] = cr((bv / face - 1) * paid)
        if ta and paid and 'ta' not in x and ta > paid * .2:
            x['ta'] = cr(ta)
        loan, dep = g('loan'), g('deposit')
        if loan and ta and loan < ta:                        # lenders only: money lent to customers
            x['ln'] = cr(loan)
            if dep and dep < ta:
                x['dp'] = cr(dep)
            for k, c, lo, hi in (('npl', 'np', 0, 60), ('capital_fund_to_rwa', 'cp', -50, 60), ('cost_of_fund', 'cf', 0, 20), ('base_rate', 'br', 0, 25), ('interest_spread', 'sd', 0, 20), ('cd_ratio', 'cd', 1, 400)):
                v = g(k)
                if v is not None and lo <= v <= hi:
                    x[c] = v
        ca, cl, fe = g('total_currentassets'), g('total_currentliabilities'), g('financial_expenses')
        if ca and cl and ca > 0 and cl > 0:
            x |= {'ca': cr(ca), 'cl': cr(cl)}
        if fe and not loan:
            x['fe'] = cr(abs(fe))
        return {k: v for k, v in x.items() if v is not None}

    out = {}
    for s, v in R.items():
        y, q = max(v)
        if newest - (y * 4 + q) > 3:
            continue
        b = read(v[(y, q)])
        if 'pd' not in b:
            continue
        b['q'] = f'{y}/{(y + 1) % 100:02d} Q{q}'
        yr = []
        for z in range(y - 5, y + 1):                        # year-end reports, to compare year by year
            if (z, 4) in v:
                a = read(v[(z, 4)])
                np_ = num(v[(z, 4)]['net_profit'])
                yr.append([f'{z}/{(z + 1) % 100:02d}', a.get('pd'), a.get('rs'), a.get('ow'), cr(np_)])
        out[s] = {'b': b, 'y': yr}
    return out, f'{newest // 4 if newest % 4 else newest // 4 - 1}', 200


def dividends():
    A = pull('SamirWagle/Nepse-All-Scraper', '/data/company-wise/*/dividend.csv', '/data/company-wise/*/right-share.csv')
    B = pull('mekalimaicha/Nepse-Index-Scarper', '/data/indices/Promoter Lock In.csv', '/data/fundamental/Dividend History.csv')
    got = {}
    fy = lambda v: re.sub(r'^(\d{4})/\d\d(\d\d)$', r'\1/\2', str(v).strip())

    def add(src, s, year, b, c, close):
        if s in BY and re.fullmatch(r'20\d\d/\d\d', year) and 0 <= b <= 200 and 0 <= c <= 1000 and b + c > 0:
            got.setdefault((s, year), {}).setdefault(src, []).append((b, c, close))
    for p in glob.glob(A + '/data/company-wise/*/dividend.csv'):
        for r in rows(p):
            add(0, p.split('/')[-2], fy(r['fiscal_year']), num(r['bonus_share']) or 0, num(r['cash_dividend']) or 0, day(r['book_closure_date']))
    for r in rows(B + '/data/fundamental/Dividend History.csv'):
        add(1, r['SYMBOL'].strip(), fy(r['Fiscal Year']), num(r['Bonus (%)']) or 0, num(r['Cash (%)']) or 0, day(r['Book Closure Date']))
    out = {}
    for (s, year), v in sorted(got.items(), reverse=True):
        keep = []
        for b, c, d in v[min(v)]:                            # first source that has the year; drop repeats, add up instalments
            same = next((i for i, k in enumerate(keep) if abs(k[0] - b) < .1 and (b > 0 or abs(k[1] - c) < .1)), None)
            if same is None:
                keep.append((b, c, d))
            elif c > keep[same][1]:
                keep[same] = (b, c, d)
        out.setdefault(s, {}).setdefault('d', []).append([year, round(sum(k[0] for k in keep), 2), round(sum(k[1] for k in keep), 2), max((k[2] for k in keep if k[2]), default=None)])
    for p in glob.glob(A + '/data/company-wise/*/right-share.csv'):
        s, L = p.split('/')[-2], []
        for r in rows(p):
            m = re.fullmatch(r'\s*([\d.]+)\s*:\s*([\d.]+)\s*', r['ratio'] or '')
            if m and float(m[1]) > 0 and float(m[2]) > 0:    # held : new
                o = day(r['opening_date'])
                L.append([float(m[1]), float(m[2]), int(num(r['total_units']) or 0) or None, num(r['issue_price']), o, day(r['closing_date']), fy_of(o) if o else None])
        if L:
            out.setdefault(s, {})['r'] = sorted(L, key=lambda x: x[4] or '9999', reverse=True)
    return out, str(TODAY), 200


def funds():
    d = os.path.join(SRC, 'funds')
    if not os.path.exists(d):
        subprocess.run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--no-checkout', 'https://github.com/mazinod13/mutual-funds-datasets', d], check=True, timeout=300)
    MON = ['baishakh', 'jestha', 'ashad', 'shrawan', 'bhadra', 'ashwin', 'kartik', 'mangsir', 'poush', 'magh', 'falgun', 'chaitra']
    F = []
    for p in subprocess.run(['git', '-C', d, 'ls-tree', '-r', '--name-only', 'HEAD', 'output/'], check=True, capture_output=True, text=True).stdout.split():
        m = re.fullmatch(r'output/([a-z]+)_(20\d\d)_holdings_upload\.csv', p)
        if m and m[1] in MON:
            F.append((int(m[2]), MON.index(m[1]), f'{m[1].title()} {m[2]}', p))
    F = sorted(F)[-6:]
    out, seen = {}, {}
    for *_, name, p in F:
        t = subprocess.run(['git', '-C', d, '-c', 'gc.auto=0', 'show', 'HEAD:' + p], check=True, capture_output=True, timeout=120).stdout.decode('utf-8-sig')
        R = list(csv.DictReader(io.StringIO(t)))
        if len({r['Mutual Funds'] for r in R}) < 30:
            continue                                         # a partial month would look like selling
        for r in R:
            q = num(r['Qty'])
            if r['symbol'] in BY and q and q > 0:
                k = seen.setdefault(name, {}).setdefault(r['symbol'], {})
                k[r['Mutual Funds']] = k.get(r['Mutual Funds'], 0) + int(q)
    L = list(seen)
    for s in {s for v in seen.values() for s in v}:
        now = seen[L[-1]].get(s, {})
        out[s] = {'mf': {'q': sum(now.values()), 't': sorted(([f, q] for f, q in now.items()), key=lambda z: -z[1])[:5], 'n': len(now), 'h': [[m, sum(seen[m].get(s, {}).values())] for m in L]}}
    return out, L[-1], 100


def news():
    d = pull('Sawan-Mukhiya/NEPSE-news', '/data/announcements.csv')
    out, since, top = {}, str(TODAY - dt.timedelta(days=450)), ''
    L = []
    for r in rows(d + '/data/announcements.csv'):
        m = re.fullmatch(r'(\d+)/(\d+)/(\d{4})', r['date'] or '')
        if m and r['symbol'] in BY and r['url'].startswith('https://www.sharesansar.com/'):
            L.append((f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}', r['symbol'], re.sub(r'\s+', ' ', r['title']).strip(), r['url'][28:]))
    for t, s, title, u in sorted(L, reverse=True):
        top = max(top, t)
        x = out.setdefault(s, {'n': []})['n']
        if t >= since and len(x) < 6 and title not in [k[1] for k in x]:
            x.append([t, title[:220], u])
    return out, top, 150


part(['sh', 'pr', 'pu', 'lk', 'mk'], ownership)
part(['b', 'y'], balance)
part(['d', 'r'], dividends)
part(['n'], news)
part(['mf'], funds)

# the middle company of each sector, for comparison
med = {}
for sec in {x['sec'] for x in S}:
    L = [C[x['s']] for x in S if x['sec'] == sec]
    f = {'pu': lambda c: c['pu'] / c['sh'] * 100, 'rs': lambda c: c['b']['rs'] / c['b']['pd'] * 100, 'ow': lambda c: c['b']['ow'] / c['b']['eq'] if c['b']['eq'] > 0 else None}
    f |= {k: (lambda c, k=k: c['b'][k]) for k in ('np', 'cp', 'cf', 'sd', 'cd')}
    m = {}
    for k, g in f.items():
        v = []
        for c in L:
            try:
                v.append(g(c))
            except KeyError:
                pass
        v = [z for z in v if z is not None]
        if len(v) >= 5:
            m[k] = round(statistics.median(v), 2)
    med[sec] = m
n = sum('sh' in c for c in C.values())
if n < 200:
    sys.exit('FAILED: too few companies with share counts')
json.dump({'asof': str(TODAY), 'src': when, 'med': med, 'c': C}, open(os.path.join(W, 'company.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print({k: sum(k in c for c in C.values()) for k in ('sh', 'pr', 'lk', 'b', 'y', 'd', 'r', 'n', 'mf')}, 'of', len(C), when)
print('COMPANY_READY', n)
