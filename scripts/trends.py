"""Builds hourly, weekly and monthly candles for the NEPSE stock cards page.
Usage: python3 trends.py WORKDIR PREV_HOURLY_JSON   (run after refresh.py in the same WORKDIR; use - if there is no earlier file)
Writes WORKDIR/out/mt.json and WORKDIR/out/hourly.json. Last line is TRENDS_READY <date> ..., or a failure."""
import pandas as pd,numpy as np,glob,os,sys,json,subprocess,io,tempfile
W=os.path.abspath(sys.argv[1]);R=W+'/data/';O=W+'/out/';DAYS=20
prev=json.load(open(sys.argv[2])) if sys.argv[2]!='-' and os.path.exists(sys.argv[2]) else {'days':[],'skip':[],'b':{}}
P=R+'NEPSE-Data/data/';S=json.load(open(O+'stocks.json'));M=json.load(open(O+'market.json'));LAST=M['date'];want={h['s'] for h in S}
ix=pd.read_csv(P+'market/indices/NEPSE_Index.csv').drop_duplicates('date').sort_values('date').set_index('date');cal=ix.index.tolist();cs=set(cal)
n=pd.read_csv(P+'prices/by_company/Commercial_Bank/NABIL.csv',low_memory=False);CUT=n.date[n.adj_close.notna()].max()
g5=lambda a:[float(f'{x:.5g}') for x in a]
def bars(d,key,m):
    g=d.groupby(key,sort=True);o=pd.DataFrame({'d':g.date.last(),'o':g.o.first(),'h':g.h.max(),'l':g.l.min(),'c':g.c.last()}).tail(m)
    return {'d':o.d.tolist(),**{k:g5(o[k]) for k in 'ohlc'}}
def multi(d):
    t=pd.to_datetime(d.date);wk=(t-pd.to_timedelta((t.dt.dayofweek+1)%7,unit='D')).dt.strftime('%Y-%m-%d')
    return {'W':bars(d,wk.values,60),'M':bars(d,d.date.str[:7].values,48)}
mt={};RAW={};K={}
for p in glob.glob(P+'prices/by_company/*/*.csv'):
    s=os.path.basename(p)[:-4]
    if s not in want: continue
    d=pd.read_csv(p,low_memory=False);d=d[d.close>0].drop_duplicates('date');hp=R+f'nepse-auto-data/history/stocks/{s}.csv'
    if os.path.exists(hp):
        z=pd.read_csv(hp);z=z[(z.date>CUT)&(z.close>0)&z.date.isin(cs)&~z.date.isin(d.date)]
        if len(z): d=pd.concat([d,z],ignore_index=True)
    d=d.sort_values('date').reset_index(drop=True)
    if 'adj_close' not in d: d['adj_close']=np.nan
    k=(d.adj_close/d.close).fillna(1).to_numpy().copy();pc=d.prev_close.to_numpy(float) if 'prev_close' in d else np.full(len(d),np.nan);c=d.close.to_numpy();pos={x:i for i,x in enumerate(cal)} if not mt else pos
    for i in range(1,len(d)):
        if d.date[i]>CUT and pc[i]>0:
            q=pc[i]/c[i-1];gap=pos.get(d.date[i],0)-pos.get(d.date[i-1],-9)
            if (gap==1 and q<.985) or q<.84: k[:i]*=q
    hi=pd.concat([d.high,d.close],axis=1).max(axis=1);lo=pd.concat([d.low.where(d.low>0,d.close),d.close],axis=1).min(axis=1)
    x=pd.DataFrame({'date':d.date,'o':d.open.where(d.open>0,d.close).clip(lower=lo,upper=hi)*k,'h':hi*k,'l':lo*k,'c':d.close*k});mt[s]=multi(x);RAW[s]=dict(zip(d.date.tail(40),d.close.tail(40)));K[s]=dict(zip(d.date.tail(40),k[-40:]))
i=ix.reset_index();x=pd.DataFrame({'date':i.date,'o':i.open,'h':i[['high','close','open']].max(axis=1),'l':i[['low','close','open']].min(axis=1),'c':i.close});mt['NEPSE']={**multi(x),'D':{'d':x.date.tail(240).tolist(),**{k:[round(float(v),2) for v in x[k].tail(240)] for k in 'ohlc'},'v':[int(v) for v in i.turnover.fillna(0).tail(240)]}}
# hourly candles from the exchange's own trade times
B={s:dict(v) for s,v in prev['b'].items()};days=[d for d in prev['days'] if d in cal[-DAYS:]];skip=[d for d in prev['skip'] if d in cal[-DAYS:]]
H2={s:dict(v) for s,v in prev.get('h',{}).items()};hd=[d for d in prev.get('hd',[]) if d in cal[-10:]]  # half-hour candles, last 10 sessions
need=[d for d in cal[-DAYS:] if (d not in days or (d in cal[-10:] and d not in hd)) and not(d in skip and d<cal[-4])];src=[('jagdishsah126/nepse-floorsheet-archive','Floorsheet/%s.csv'),('mekalimaicha/nepse-floorsheet','data/%s_Floorsheet.csv')];tmp=tempfile.mkdtemp()
def load(d):
    for r,f in src:
        g=tmp+'/'+r.split('/')[1]
        try:
            if not os.path.exists(g): subprocess.run(['git','clone','-q','--depth','1','--filter=blob:none','--no-checkout','https://github.com/'+r,g],check=True,timeout=180)
            b=subprocess.run(['git','-C',g,'-c','gc.auto=0','show','HEAD:'+f%d],check=True,timeout=180,capture_output=True).stdout
            x=pd.read_csv(io.BytesIO(b),usecols=['stockSymbol','contractQuantity','contractRate','tradeTime','businessDate'])
            if x.tradeTime.notna().mean()<.95 or len(x)<8000: continue
            x['t']=x.tradeTime.astype(str)
            if (x.t.str[:10]==d).mean()<.99: continue
            x=x.sort_values('t',kind='stable');x['b']=(x.t.str[11:13].astype(int).clip(11,14)-11);x['b2']=x.b*2+((x.t.str[14:16].astype(int)>=30)&(x.t.str[11:13].astype(int)<15)).astype(int);ok=x.groupby('stockSymbol').contractRate.last();cmp=[abs(v/RAW[s][d]-1)<.01 for s,v in ok.items() if s in RAW and d in RAW[s]]
            if len(cmp)<200 or np.mean(cmp)<.9: print('hourly source disagrees with closing prices on',d,r);continue
            return x
        except Exception as e: print('no hourly file',d,r,type(e).__name__)
for d in need:
    x=load(d)
    if x is None:
        if d not in skip: skip.append(d)
        continue
    a=x.groupby(['stockSymbol','b']).contractRate.agg(['first','max','min','last'])
    for (s,b),v in zip(a.index,a.to_numpy()):
        if s in want: B.setdefault(s,{})[d+'T'+str(b)]=g5(v)
    if d in cal[-10:]:
        a=x.groupby(['stockSymbol','b2']).contractRate.agg(['first','max','min','last'])
        for (s,b),v in zip(a.index,a.to_numpy()):
            if s in want: H2.setdefault(s,{})[d+'T'+str(b)]=g5(v)
        hd=sorted({*hd,d})
    if d in days: continue
    days.append(d);skip=[z for z in skip if z!=d]
days.sort();ds=set(days);B={s:{k:v for k,v in sorted(b.items()) if k[:10] in ds} for s,b in B.items()};B={s:b for s,b in B.items() if b}
adj={s:{d:round(float(K[s][d]),5) for d in days if d in K[s] and abs(K[s][d]-1)>1e-4} for s in B if s in K};adj={s:a for s,a in adj.items() if a}
# estimated hourly NEPSE: shares outstanding times last traded price, scaled to the official close each day
sh={h['s']:h['mc']/h['p'] for h in S if h.get('mc')};lp={};nx=[]
for d in days:
    row=[]
    for b in range(4):
        for s in sh:
            v=B.get(s,{}).get(f'{d}T{b}')
            if v: lp[s]=v[3]*adj.get(s,{}).get(d,1)
        row.append(sum(sh[s]*q for s,q in lp.items()))
    nx+=[[f'{d}T{b}',round(float(ix.close[d]*v/row[3]),2)] for b,v in enumerate(row)]
json.dump({'date':LAST,'days':days,'skip':skip,'b':B,'adj':adj,'nepse':nx[8:],'hd':hd,'h':{s:{k:v for k,v in sorted(b.items()) if k[:10] in hd} for s,b in H2.items()}},open(O+'hourly.json','w'),separators=(',',':'));json.dump(mt,open(O+'mt.json','w'),separators=(',',':'))
if len(mt)<400 or mt['NEPSE']['D']['d'][-1]!=LAST: print('FAILED trends: stocks',len(mt));sys.exit(1)
print('hourly days',len(days),days[:1],days[-1:],'missing',skip,'adjusted',list(adj)[:8])
print('TRENDS_READY',LAST,'hourly includes last day:',LAST in ds)
