"""Ten years of adjusted daily candles for the trading chart and the strategy test.
Usage: python3 history.py WORKDIR   (run after refresh.py in the same WORKDIR)
Writes WORKDIR/out/h/<SYMBOL>.json (one small file per security, loaded only when needed) and WORKDIR/hist.pkl.
Last line is HISTORY_READY <n>."""
import glob, json, os, pickle, sys, datetime as dt
import numpy as np, pandas as pd

W = os.path.abspath(sys.argv[1]); R = W + '/data/'; O = W + '/out/'
os.makedirs(O + 'h', exist_ok=True)
S = json.load(open(O + 'stocks.json')); LAST = json.load(open(O + 'market.json'))['date']; want = {x['s'] for x in S}
P = R + 'NEPSE-Data/data/'
ix = pd.read_csv(P + 'market/indices/NEPSE_Index.csv').drop_duplicates('date').sort_values('date').reset_index(drop=True)
cal = ix.date.tolist(); cs = set(cal); pos = {d: i for i, d in enumerate(cal)}
n = pd.read_csv(P + 'prices/by_company/Commercial_Bank/NABIL.csv', low_memory=False); CUT = n.date[n.adj_close.notna()].max()
START = f'{int(LAST[:4]) - 10}{LAST[4:]}'
EP = dt.date(2000, 1, 1).toordinal()
num = lambda s: pd.to_numeric(s, errors='coerce')


def clean(p):
    s = os.path.basename(p)[:-4]
    d = pd.read_csv(p, low_memory=False); d = d[d.close > 0].drop_duplicates('date')
    hp = R + f'nepse-auto-data/history/stocks/{s}.csv'
    if os.path.exists(hp):                       # a second archive fills days the first one missed
        z = pd.read_csv(hp); z = z[(z.date > CUT) & (z.close > 0) & z.date.isin(cs) & ~z.date.isin(d.date)]
        if len(z): d = pd.concat([d, z], ignore_index=True)
    d = d.sort_values('date').reset_index(drop=True)
    if 'adj_close' not in d: d['adj_close'] = np.nan
    c = d.close.to_numpy(float); k = (num(d.adj_close) / c).fillna(1).to_numpy().copy()
    pc = num(d.prev_close).to_numpy(float) if 'prev_close' in d else np.full(len(d), np.nan)
    for i in range(1, len(d)):                   # bonus and rights after the archive's own adjustments stop
        if d.date[i] > CUT and pc[i] > 0:
            q = pc[i] / c[i - 1]; gap = pos.get(d.date[i], 0) - pos.get(d.date[i - 1], -9)
            if (gap == 1 and q < .985) or q < .84: k[:i] *= q
    o, h, l = (num(d[x]).to_numpy(float) for x in ('open', 'high', 'low'))
    hi = np.fmax(h, c); lo = np.fmin(np.where(l > 0, l, c), c); o = np.clip(np.where(o > 0, o, c), lo, hi)
    v = np.nan_to_num(num(d.volume).to_numpy(float)) / k
    t = np.nan_to_num(num(d.turnover).to_numpy(float)) if 'turnover' in d else np.zeros(len(d)); t = np.where(t > 0, t, c * v * k)
    return s, pd.DataFrame({'date': d.date, 'o': o * k, 'h': hi * k, 'l': lo * k, 'c': c * k, 'v': v, 't': t, 'k': k})


g = lambda a: [float(f'{x:.5g}') for x in a]
H = {}; done = 0
for p in sorted(glob.glob(P + 'prices/by_company/*/*.csv')):
    sec = p.split('/')[-2]
    s, d = clean(p); d = d[d.date >= START].reset_index(drop=True)
    if len(d) < 2: continue
    if sec not in ('Corporate_Debentures', 'Government_Bonds', 'Promoter_Share', 'Preference_Share', 'Mutual_Fund'): H[s] = d
    if s in want:
        days = [dt.date.fromisoformat(x).toordinal() - EP for x in d.date]
        json.dump({'d': [days[0]] + [b - a for a, b in zip(days, days[1:])], 'o': g(d.o), 'h': g(d.h), 'l': g(d.l), 'c': g(d.c), 'v': [int(x) for x in d.v]}, open(O + f'h/{s}.json', 'w'), separators=(',', ':')); done += 1
x = ix[ix.date >= START]; days = [dt.date.fromisoformat(a).toordinal() - EP for a in x.date]
hi = x[['high', 'close', 'open']].max(axis=1); lo = x[['low', 'close', 'open']].min(axis=1)
json.dump({'d': [days[0]] + [b - a for a, b in zip(days, days[1:])], 'o': g(x.open), 'h': g(hi), 'l': g(lo), 'c': g(x.close), 'v': [round(a / 1e5) if a == a else 0 for a in x.turnover]}, open(O + 'h/NEPSE.json', 'w'), separators=(',', ':'))
pickle.dump({'H': H, 'ix': x[['date', 'close']].reset_index(drop=True)}, open(W + '/hist.pkl', 'wb'))
if done < 400: sys.exit('FAILED: too few price histories')
print('from', START, 'companies for the test', len(H)); print('HISTORY_READY', done)
