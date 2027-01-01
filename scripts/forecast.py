"""Retrains the forecast network for the NEPSE stock cards page on all finished history, logs new forecasts, grades old ones.
Usage: python3 forecast.py WORKDIR PREV_FORECAST_JSON   (run after refresh.py in the same WORKDIR)
Writes WORKDIR/out/forecast.json. Last line is FORECAST_READY <date>, or a failure."""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
import pandas as pd,numpy as np,glob,json,sys,warnings
warnings.filterwarnings('ignore')
W_=os.path.abspath(sys.argv[1]);old=json.load(open(sys.argv[2]));R=W_+'/data/'
def train_predict(Xa,ya,da,Xt,seeds=5,ep=12,hid=(48,24),lr=1e-3,wd=.02,drop=.3,bs=1024):
    """Small neural network in plain numpy, averaged over several random starts, with early stopping on the newest 15% of training dates."""
    mu,sd=Xa.mean(0),Xa.std(0)+1e-6;f=lambda X:np.clip((X-mu)/sd,-5,5).astype('float32');Xa,Xt=f(Xa),f(Xt);ya=ya.astype('float32')
    q=np.quantile(da,.85);tr=np.where(da<q-21)[0];va=np.where(da>=q)[0];out=np.zeros(len(Xt));sz=(Xa.shape[1],)+hid+(1,)
    sig=lambda z:1/(1+np.exp(-np.clip(z,-30,30)))
    for s in range(seeds):
        g=np.random.default_rng(s);W=[(g.standard_normal((a,b))*np.sqrt(2/a)).astype('float32') for a,b in zip(sz,sz[1:])];W[-1]*=.1;B=[np.zeros(b,'float32') for b in sz[1:]]
        P=W+B;m=[np.zeros_like(p) for p in P];v=[np.zeros_like(p) for p in P];t=0;best=9;keep=None;bad=0
        def fwd(X):
            for i in range(len(hid)): X=np.maximum(X@P[i]+P[len(W)+i],0)
            return (X@P[len(hid)]+P[-1])[:,0]
        for e in range(ep):
            o=g.permutation(tr)
            for i in range(0,len(o),bs):
                j=o[i:i+bs];A=[Xa[j]];K=[]
                for k in range(len(hid)):
                    z=A[-1]@P[k]+P[len(W)+k];mk=(z>0)*(g.random(z.shape,'float32')>drop)/(1-drop);K.append(mk.astype('float32'));A.append(z*K[-1])
                d=((sig((A[-1]@P[len(hid)]+P[-1])[:,0])-ya[j])/len(j)).astype('float32')[:,None];G=[None]*len(P)
                for k in range(len(W)-1,-1,-1):
                    G[k]=A[k].T@d;G[len(W)+k]=d.sum(0)
                    if k: d=(d@P[k].T)*K[k-1]
                t+=1
                for k in range(len(P)):
                    m[k]=.9*m[k]+.1*G[k];v[k]=.999*v[k]+.001*G[k]**2;P[k]=P[k]-lr*(m[k]/(1-.9**t)/(np.sqrt(v[k]/(1-.999**t))+1e-8)+(wd*P[k] if k<len(W) else 0))
            pr=np.clip(sig(fwd(Xa[va])),1e-6,1-1e-6);l=-(ya[va]*np.log(pr)+(1-ya[va])*np.log(1-pr)).mean()
            if l<best-1e-5: best=l;keep=[p.copy() for p in P];bad=0
            else:
                bad+=1
                if bad>=3: break
        P=keep;out+=sig(fwd(Xt))/seeds
    return out
ix=pd.read_csv(R+'NEPSE-Data/data/market/indices/NEPSE_Index.csv').drop_duplicates('date').sort_values('date').set_index('date').close
SK={'Corporate_Debentures','Government_Bonds','Promoter_Share','Preference_Share','Mutual_Fund'}
cal=ix.index[ix.index>='2018-06-01'];C={};V={};H={};L={};SEC={}
_n=pd.read_csv(R+'NEPSE-Data/data/prices/by_company/Commercial_Bank/NABIL.csv',low_memory=False);CUT=_n.date[_n.adj_close.notna()].max()
for p in glob.glob(R+'NEPSE-Data/data/prices/by_company/*/*.csv'):
    sec=p.split('/')[-2]
    if sec in SK: continue
    s=os.path.basename(p)[:-4];d=pd.read_csv(p,low_memory=False);d=d[(d.close>0)&(d.date>='2018-01-01')].drop_duplicates('date')
    hp=R+f'nepse-auto-data/history/stocks/{s}.csv'
    if os.path.exists(hp):
        z=pd.read_csv(hp);z=z[(z.date>CUT)&(z.close>0)&~z.date.isin(d.date)];d=pd.concat([d,z],ignore_index=True)
    d=d.sort_values('date').reset_index(drop=True)
    if len(d)<150: continue
    if 'adj_close' not in d: d['adj_close']=np.nan
    k=(d.adj_close/d.close).fillna(1).to_numpy().copy();pc=d.prev_close.to_numpy(float) if 'prev_close' in d else np.full(len(d),np.nan);c=d.close.to_numpy()
    for i in range(1,len(d)):
        if d.date[i]>CUT and pc[i]>0 and pc[i]/c[i-1]<.985: k[:i]*=pc[i]/c[i-1]
    k=pd.Series(k);d=d.set_index('date');k.index=d.index
    C[s]=d.close*k;H[s]=d.high.where(d.high>0,d.close)*k;L[s]=d.low.where(d.low>0,d.close)*k;V[s]=d.close*d.volume.fillna(0);SEC[s]=sec
mk=lambda D:pd.DataFrame(D).reindex(cal)
raw=mk(C);C=raw.ffill(limit=5);H=mk(H);L=mk(L);V=mk(V).fillna(0)
r=C.pct_change(fill_method=None);print('stocks',C.shape,'jumps<-16%',int((r<-.16).sum().sum()),'>16%',int((r>.16).sum().sum()),'by year',(r.abs()>.16).sum(axis=1).groupby(r.index.str[:4]).sum().to_dict())
m=ix.reindex(cal)
d=C.diff();rs=d.clip(lower=0).ewm(alpha=1/14,min_periods=14).mean()/(-d.clip(upper=0)).ewm(alpha=1/14,min_periods=14).mean().replace(0,1e-9)
F={f'r{k}':C.pct_change(k,fill_method=None) for k in(1,5,10,20,60,120)}
F.update(vol20=r.rolling(20,15).std(),vol60=r.rolling(60,40).std(),rsi=100-100/(1+rs),d20=C/C.rolling(20,15).mean()-1,d50=C/C.rolling(50,35).mean()-1,d200=C/C.rolling(200,120).mean()-1,hi=C/C.rolling(250,120).max()-1,lo=C/C.rolling(250,120).min()-1,
 liq=np.log1p(V.rolling(20).mean()),vr=np.log((V.rolling(5).mean()+1)/(V.rolling(60).mean()+1)),rng=((H-L)/C).rolling(20,10).mean(),mx=r.rolling(20,15).max(),skew=r.rolling(60,40).skew())
sec=pd.Series(SEC)[C.columns]
for k in(5,20,60): F[f's{k}']=F[f'r{k}'].T.groupby(sec).transform('mean').T;F[f'x{k}']=F[f'r{k}']-F[f's{k}']
elig=(V.rolling(20).mean()>5e5)&raw.notna()&(raw.notna().rolling(120).sum()>=100)
mkt=pd.DataFrame({'m5':m.pct_change(5),'m20':m.pct_change(20),'m60':m.pct_change(60),'mv':m.pct_change().rolling(20).std(),'m200':m/m.rolling(200).mean()-1,'br':(C>C.rolling(50,35).mean()).where(elig).mean(axis=1)})
fwd=C.ffill().shift(-21)/C.shift(-1)-1
print('stocks that stopped trading before 2026:',int((raw.apply(lambda s:s.last_valid_index())<'2026-01-01').sum()));last=raw.apply(lambda s:s.last_valid_index())
X=[]
for n,f in F.items(): X.append((f.where(elig).rank(axis=1,pct=True)-.5).stack().rename(n))
T=pd.concat(X,axis=1);T.index.names=['date','s']
T=T[elig.stack().reindex(T.index).fillna(False).astype(bool)];T['fwd']=fwd.stack(future_stack=True).reindex(T.index);T=T.join(mkt,on='date');feats=[c for c in T if c!='fwd'];T[feats]=T[feats].fillna(0)
T=T.reset_index();T['di']=T.date.map({d:i for i,d in enumerate(cal)})
med=T.groupby('date').fwd.transform('median');T['y']=np.where(T.fwd.notna(),(T.fwd>med).astype(float),np.nan)
LAST=cal[-1];X=T[feats].to_numpy('float32');di=T.di.to_numpy();done=T.fwd.notna().to_numpy()
tr=np.where(done&(di%3==di[done].max()%3))[0];nw=np.where(di==di.max())[0]
p=train_predict(X[tr],T.y.to_numpy('float32')[tr],di[tr],X[nw]);rk=pd.Series(p,T.s.iloc[nw]).rank(pct=True)
now={s:int(min(99,v*100)) for s,v in rk.items()};ld=T.date.iloc[nw[0]]
if ld!=LAST or len(now)<150: print('FAILED forecast: last date',ld,'stocks',len(now));sys.exit(1)
rows=[r for r in old['log'] if r['d']!=LAST]+[{'d':LAST,'live':1,'p':now}];fw=fwd;keep=set(cal[-240:])
n_live=0
for r in rows:
    if r.get('live') and 'right' not in r and r['d'] in fw.index and list(cal).index(r['d'])+21<len(cal):
        f=fw.loc[r['d']].reindex(list(r['p'])).dropna();q=pd.Series(r['p'])[f.index]
        r['n']=len(f);r['right']=int(((q>=50)==(f>f.median())).sum())
        if (list(cal).index(r['d']))%10: r.pop('p')
rows=[r for r in rows if r.get('live') or r['d'] in keep]
for r in rows:
    if r['d'] not in keep: r.pop('p',None)
g=[r for r in rows if 'right' in r]
out={'date':LAST,'trained':int(len(tr)),'from':T.date.iloc[0],'now':now,'test':old['test'],'log':rows}
json.dump(out,open(W_+'/out/forecast.json','w'),separators=(',',':'))
print('graded live days',len(g),'average right %.1f'%(100*sum(r['right'] for r in g)/max(1,sum(r['n'] for r in g))),'waiting',sum(1 for r in rows if r.get('live') and 'right' not in r))
print('FORECAST_READY',LAST,'stocks',len(now),'training examples',len(tr))
