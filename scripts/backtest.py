"""Tests simple chart rules on ten years of NEPSE prices, after broker fees.
Usage: python3 backtest.py WORKDIR   (run after history.py in the same WORKDIR)
Writes WORKDIR/out/tests.json. Last line is TESTS_READY <n>.

Rules of the test
- A signal seen at one close is traded at the next session's close, never the same day.
- Each buy and each sell costs 0.4% (broker, SEBON and DP charges on a small order).
- Money is split equally over every ordinary share with at least a year of history and enough trading. Idle money earns nothing.
- Years up to 2021 choose the winner. 2022 onwards are only used to check it.
"""
import json, os, pickle, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings('ignore')
W = os.path.abspath(sys.argv[1]); x = pickle.load(open(W + '/hist.pkl', 'rb')); H, ix = x['H'], x['ix']
COST, SPLIT = .004, '2022-01-01'
cal = ix.date.tolist()
sma = lambda c, n: c.rolling(n).mean()
ema = lambda c, n: c.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(c, n=14):
    d = c.diff(); u = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean(); w = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + u / w.replace(0, np.nan))


def latch(buy, sell):                                # hold from a buy signal until a sell signal
    s = pd.Series(np.nan, buy.index); s[sell] = 0; s[buy & ~sell] = 1
    return s.ffill().fillna(0)


def rules(d):
    c, h, l, v = d.c, d.h, d.l, d.v
    r = rsi(c); m = ema(c, 12) - ema(c, 26); va = v.rolling(20).mean(); out = {}
    for n in (20, 50, 100, 200): out[f'sma{n}'] = c > sma(c, n)
    for n in (20, 50, 100, 200): out[f'ema{n}'] = c > ema(c, n)
    for a, b in ((5, 20), (10, 50), (20, 50), (20, 100), (50, 200)): out[f'smax{a}_{b}'] = sma(c, a) > sma(c, b)
    for a, b in ((9, 21), (12, 26), (20, 50), (50, 200)): out[f'emax{a}_{b}'] = ema(c, a) > ema(c, b)
    out['rsi_rev'] = latch(r < 30, r > 70); out['rsi_rev2'] = latch(r < 30, r > 50); out['rsi50'] = r > 50
    out['macd'] = m > ema(m.dropna(), 9).reindex(m.index)
    hi = h.shift().rolling(20).max(); lo = l.shift().rolling(10).min()
    out['brk'] = latch(c > hi, c < lo); out['brkv'] = latch((c > hi) & (v > 1.5 * va), c < lo)
    out['combo'] = latch((c > ema(c, 50)) & (r > 50) & (v > 1.5 * va), c < ema(c, 50))
    out['hold'] = pd.Series(True, c.index)
    need = c.notna() & (np.arange(len(c)) >= 200)     # every rule starts on the same day, so the race is fair
    return {k: (z.astype(float) * need) for k, z in out.items()}, need


R, N, T, trades = {}, {}, {}, {}
used = 0
for s, d in H.items():
    d = d.copy()
    if len(d) < 450: continue
    d.index = d.date; ret = d.c.pct_change().clip(-.2, .2); liq = d.t.rolling(60).median().shift() > 3e5
    p, need = rules(d); used += 1
    for k, z in p.items():
        z = z * liq                                   # skip shares that hardly trade
        held = z.shift(2).fillna(0); cost = z.shift(1).diff().abs().fillna(0).shift(1).fillna(0) * COST
        R.setdefault(k, {})[s] = (ret * held - cost).where(liq.shift(2).fillna(False).astype(bool) & need.shift(2).fillna(False))
        T.setdefault(k, {})[s] = held.where(liq.shift(2).fillna(False).astype(bool) & need.shift(2).fillna(False))
        q = z.shift(1).fillna(0).to_numpy(); c = d.c.to_numpy(); o = None
        for i in range(1, len(q)):                    # single trades, for the win rate
            if q[i] and not q[i - 1]: o = i
            elif o and not q[i] and q[i - 1]: trades.setdefault(k, []).append((d.date.iloc[o], c[i] / c[o] * (1 - COST) ** 2 - 1)); o = None


def stats(r):
    r = r.fillna(0); e = (1 + r).cumprod(); y = len(r) / 236
    return round((e.iloc[-1] ** (1 / y) - 1) * 100, 1), round((e / e.cummax() - 1).min() * 100, 1), round(r.mean() / r.std() * 236 ** .5, 2) if r.std() else 0


NAME = {'hold': 'Buy and hold'}
NAME |= {f'sma{n}': f'Price above its {n}-day average' for n in (20, 50, 100, 200)} | {f'ema{n}': f'Price above its {n}-day EMA' for n in (20, 50, 100, 200)}
NAME |= {f'smax{a}_{b}': f'{a}-day average above {b}-day' for a, b in ((5, 20), (10, 50), (20, 50), (20, 100), (50, 200))} | {f'emax{a}_{b}': f'{a}-day EMA above {b}-day EMA' for a, b in ((9, 21), (12, 26), (20, 50), (50, 200))}
NAME |= {'rsi_rev': 'RSI: buy under 30, sell over 70', 'rsi_rev2': 'RSI: buy under 30, sell over 50', 'rsi50': 'RSI above 50', 'macd': 'MACD above its signal line', 'brk': 'New 20-day high, sell at 10-day low', 'brkv': 'New 20-day high on heavy volume', 'combo': 'EMA 50, RSI and heavy volume together'}
rows, curves = [], {}
for k in R:
    F = pd.DataFrame(R[k]).reindex(cal); r = F.mean(axis=1); ok = F.notna().sum(axis=1) >= 20; r = r[ok]
    a, b = r[r.index < SPLIT], r[r.index >= SPLIT]; t = pd.DataFrame(T[k]).reindex(cal)
    hb = pd.DataFrame(R['hold']).reindex(cal); sl = F.index >= SPLIT
    tot = ((1 + F[sl].fillna(0)).prod() - 1); th = ((1 + hb[sl].fillna(0)).prod() - 1); en = F[sl].notna().sum() >= 236
    w = [z for d0, z in trades.get(k, []) if d0 >= SPLIT]
    rows.append({'k': k, 'n': NAME[k], 'a': stats(a), 'b': stats(b), 'in': round(float(np.nanmean(t[sl].to_numpy())) * 100), 'beat': round(float((tot > th)[en].mean()) * 100), 'win': round(np.mean([z > 0 for z in w]) * 100) if w else None, 'avg': round(float(np.mean(w)) * 100, 1) if w else None, 'nt': len(w)})
    e = (1 + r.fillna(0)).cumprod() * 100; curves[k] = e
best = max((r for r in rows if r['k'] != 'hold'), key=lambda r: r['a'][2])['k']
aft = max((r for r in rows if r['k'] != 'hold'), key=lambda r: r['b'][2])['k']
e = curves['hold']; wk = e.index[::10].tolist() + ([e.index[-1]] if (len(e) - 1) % 10 else [])
json.dump({'from': e.index[0], 'to': e.index[-1], 'split': SPLIT, 'used': used, 'cost': COST * 100, 'best': best, 'after': aft, 'rows': rows, 'd': wk, 'c': {k: [round(float(curves[k][d]), 1) for d in wk] for k in curves}}, open(W + '/out/tests.json', 'w'), separators=(',', ':'))
for r in sorted(rows, key=lambda r: -r['b'][2]): print(f"{r['n']:42s} to21 {r['a']}  22on {r['b']} in {r['in']} beat {r['beat']} win {r['win']} avg {r['avg']} n {r['nt']}")
print('TESTS_READY', used)
