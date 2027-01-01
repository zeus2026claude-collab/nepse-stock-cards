"""Which brokers bought and sold each share, from one day to three years.
Usage: python3 brokers.py WORKDIR STATE_DIR SEED_DIR   (run after history.py in the same WORKDIR)
Reads the exchange's floorsheets, which list the buyer's and seller's broker for every trade.
Keeps daily totals for the last 30 sessions and monthly totals before that, in STATE_DIR.
Writes WORKDIR/out/brokers.json. Last line is BROKERS_READY <date>."""
import io, json, os, pickle, subprocess, sys
import numpy as np, pandas as pd

W, ST, SEED = (os.path.abspath(a) for a in sys.argv[1:4])
S = json.load(open(W + '/out/stocks.json')); EQ = {x['s']: x for x in S if x.get('f')}
hist = pickle.load(open(W + '/hist.pkl', 'rb'))['H']; idx = pd.read_csv(W + '/data/NEPSE-Data/data/market/indices/NEPSE_Index.csv').date
CAL = sorted(set(idx[idx >= '2024-01-01'])); KEEP = 30
V = ['bq', 'ba', 'sq', 'sa']; gz = dict(index=False, compression={'method': 'gzip', 'compresslevel': 9, 'mtime': 0})


def load(name):
    mine = os.path.join(ST, name)
    return pd.read_csv(mine if os.path.exists(mine) else os.path.join(SEED, name))


old = pd.read_csv(SEED + '/broker_months.csv.gz'); days = load('broker_days.csv.gz')
newer = pd.read_csv(ST + '/broker_later.csv.gz') if os.path.exists(ST + '/broker_later.csv.gz') else old.iloc[:0]
have = set(days.d); first = min(have); need = [d for d in CAL if d > first and d not in have]
if need:
    G = W + '/src_floor'
    subprocess.run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--no-checkout', 'https://github.com/simple1314z/nepse-auto-data', G], check=True, timeout=300)
    for d in need:
        try:
            b = subprocess.run(['git', '-C', G, '-c', 'gc.auto=0', 'show', f'HEAD:floorsheet/floorsheet_{d}.csv'], check=True, capture_output=True, timeout=180).stdout
        except subprocess.CalledProcessError:
            print('no floorsheet yet for', d); continue
        x = pd.read_csv(io.BytesIO(b), usecols=['transaction', 'symbol', 'buyer', 'seller', 'quantity', 'amount', 'date'])
        x = x[(x.date == d) & x.symbol.isin(EQ)].drop_duplicates('transaction')
        if len(x) < 5000:
            print('floorsheet looks incomplete for', d, len(x)); continue
        p = x.groupby(['symbol', 'buyer'])[['quantity', 'amount']].sum(); q = x.groupby(['symbol', 'seller'])[['quantity', 'amount']].sum()
        p.index.names = q.index.names = ['s', 'b']; y = p.join(q, how='outer', lsuffix='b', rsuffix='s').fillna(0); y.columns = ['bq', 'ba', 'sq', 'sa']
        y = y.reset_index(); y.insert(0, 'd', d); y[['ba', 'sa']] /= 1000; y[V] = y[V].round().astype(int); y['b'] = y.b.astype(int); days = pd.concat([days, y], ignore_index=True)
# close finished months before their days are dropped
done = set(old.m) | set(newer.m); cur = max(days.d)[:7]
for m in sorted({d[:7] for d in days.d} - done - {cur}):
    y = days[days.d.str[:7] == m]
    if set(y.d) >= {d for d in CAL if d[:7] == m}:
        y = y.groupby(['s', 'b'])[V].sum().reset_index(); y.insert(0, 'm', m); newer = pd.concat([newer, y], ignore_index=True); done.add(m)
keep = sorted(set(days.d))[-KEEP:]; days = days[days.d.isin(keep) | ~days.d.str[:7].isin(done)]
os.makedirs(ST, exist_ok=True); days.to_csv(ST + '/broker_days.csv.gz', **gz)
if len(newer): newer.to_csv(ST + '/broker_later.csv.gz', **gz)

# put old share counts on today's footing, so a bonus does not hide or invent buying
fac = {s: (d.date.to_numpy(), d.k.to_numpy()) for s, d in hist.items()}


def scale(f, when, pad):
    out = np.ones(len(f)); key = f.groupby(['s', when]).indices
    for (s, d), i in key.items():
        if s in fac:
            j = np.searchsorted(fac[s][0], str(d) + pad, side='right') - 1
            out[i] = 1 / fac[s][1][max(j, 0)]
    g = f.copy(); g['bq'] = g.bq * out; g['sq'] = g.sq * out; return g


D = scale(days, 'd', ''); MO = scale(pd.concat([old, newer]), 'm', '-31'); ses = sorted(set(days.d)); last = ses[-1]
months = sorted(set(MO.m)); rest = D[~D.d.str[:7].isin(months)]
WIN = [('1 day', D[D.d == last], last), ('1 week', D[D.d.isin(ses[-5:])], ses[-5]), ('1 month', D[D.d.isin(ses[-22:])], ses[-22])]
for name, k in (('3 months', 3), ('6 months', 6), ('1 year', 12), ('3 years', 36)):
    u = [m for m in months if m < (rest.d.min()[:7] if len(rest) else '9999')][-k:]; WIN.append((name, pd.concat([MO[MO.m.isin(u)], rest]), next(d for d in CAL if d[:7] == u[0])))
C, B = {s: [] for s in EQ}, {}
r3 = lambda v: float(f'{v:.4g}')
for name, f, since in WIN:
    g = f.groupby(['s', 'b'])[V].sum().reset_index(); g['n'] = g.bq - g.sq
    for s, x in g.groupby('s'):
        vol = x.bq.sum()
        if s not in C or not vol: continue
        t = x.sort_values('n'); up, dn = t[t.n > 0].tail(5)[::-1], t[t.n < 0].head(5)
        C[s].append([name, round(vol), [[int(a.b), round(a.n), r3(a.ba * 1000 / a.bq)] for a in up.itertuples()], [[int(a.b), round(-a.n), r3(a.sa * 1000 / a.sq)] for a in dn.itertuples()]])
    g['na'] = (g.ba - g.sa) / 1e4                       # Rs crore
    for b, x in g.groupby('b'):
        t = x.sort_values('na'); up, dn = t[t.na > 0].tail(5)[::-1], t[t.na < 0].head(5)
        B.setdefault(int(b), []).append([name, round(x.ba.sum() / 1e4, 1), round(x.sa.sum() / 1e4, 1), [[a.s, round(a.na, 2)] for a in up.itertuples()], [[a.s, round(-a.na, 2)] for a in dn.itertuples()]])
try:
    Y = W + '/src_names'; subprocess.run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--no-checkout', 'https://github.com/Shubhamnpk/yonepse', Y], check=True, timeout=300)
    names = {x['memberCode']: x['memberName'] for x in json.loads(subprocess.run(['git', '-C', Y, 'show', 'HEAD:data/other/brokers.json'], check=True, capture_output=True, timeout=120).stdout)}
    import re
    tidy = lambda v: re.sub(r'\s*\(?\b(Private|Pvt|Limited|Ltd|Company|Co|P\. ?Ltd)\b\.?\)?\.?', '', v, flags=re.I).strip(' .,&()')
    names = {int(k): ' '.join(w.title() if w.isupper() and len(w) > 4 or w.islower() and w != 'and' else w for w in tidy(v).split()) for k, v in names.items()}
except Exception as e:
    print('broker names kept from before', type(e).__name__); names = json.load(open(SEED + '/broker_names.json')) if os.path.exists(SEED + '/broker_names.json') else {}
json.dump({'asof': last, 'w': [[n, s] for n, _, s in WIN], 'nm': names, 'c': C, 'b': B}, open(W + '/out/brokers.json', 'w'), separators=(',', ':'), ensure_ascii=False)
if sum(len(v) >= 5 for v in C.values()) < 200: sys.exit('FAILED: too few shares with broker data')
print('sessions', len(ses), 'months', len(months), 'brokers', len(B)); print('BROKERS_READY', last)
