"""Rebuilds the data files of the NEPSE stock cards page.
Usage: python3 refresh.py WORKDIR PREV_DATE   (PREV_DATE = "date" in the live market.json)
Writes WORKDIR/out/*.json. Last line is READY <date>, NO_NEW_DATA <date>, or a failure."""
import pandas as pd,numpy as np,glob,os,json,re,sys,subprocess,shutil
W=os.path.abspath(sys.argv[1]);PREV=sys.argv[2];R=W+'/data/';O=W+'/out/';os.makedirs(R,exist_ok=True);shutil.rmtree(O,ignore_errors=True);os.makedirs(O)
def pull(repo,name,paths):
    if os.path.exists(R+name): return
    u='https://github.com/'+repo;run=lambda *a:subprocess.run(a,check=True,timeout=900)
    run('git','clone','-q','--depth','1','--filter=blob:none','--sparse',u,R+name);run('git','-C',R+name,'sparse-checkout','set',*paths)
pull('zeutonx/NEPSE-Data','NEPSE-Data',['data/prices/by_company','data/market/indices'])
pull('simple1314z/nepse-auto-data','nepse-auto-data',['fundamentals','history/stocks'])
pull('menaceXnadin/nepse-historical-market-data-csv','qr',['data'])
f=pd.read_csv(R+'nepse-auto-data/fundamentals/fundamentals_latest.csv').set_index('symbol')
if 'SHL' in f.index and f.loc['SHL','sharesOutstanding']<5e7: f.loc['SHL','sharesOutstanding']*=10  # Rs 10 face value, but the source counts Rs 100 shares
b={os.path.basename(p)[:-4]:p for p in glob.glob(R+'NEPSE-Data/data/prices/by_company/*/*.csv')}
SK={'Corporate_Debentures','Government_Bonds','Promoter_Share','Preference_Share'}
SN={'Commercial_Bank':'Commercial banks','Development_Bank':'Development banks','Finance':'Finance','Hotel_and_Tourism':'Hotels & tourism','Hydropower':'Hydropower','Investment':'Investment','Life_Insurance':'Life insurance','Manufacturing_and_Processing':'Manufacturing','Microfinance':'Microfinance','Mutual_Fund':'Mutual funds','Non_Life_Insurance':'Non-life insurance','Others':'Others','Trading':'Trading'}
ix=pd.read_csv(R+'NEPSE-Data/data/market/indices/NEPSE_Index.csv').drop_duplicates('date').sort_values('date')
print(ix.tail(3).to_string())
LAST=ix.date.iloc[-1]
if LAST<=PREV: print('NO_NEW_DATA',LAST);sys.exit()
ago=lambda k:str((pd.Timestamp(LAST)-pd.Timedelta(days=k)).date())
_a=pd.read_csv(b['NABIL'],low_memory=False);CUT=_a.date[_a.adj_close.notna()].max();print('archive adjusts prices up to',CUT)
cal=ix.date.tolist()[-240:];ci={d:i for i,d in enumerate(cal)};print(cal[0],cal[-1])
n=ix.set_index('date').close
def cl(x,k=2):
    return None if x is None or pd.isna(x) or np.isinf(x) else round(float(x),k)
SN.update(Corporate_Debentures='Debentures & bonds',Government_Bonds='Debentures & bonds',Promoter_Share='Promoter shares',Preference_Share='Promoter shares');old=[]
S=[];P=[];log=[];fill=[];AL=ix.date.tolist();pos={x:i for i,x in enumerate(AL)};cs=set(AL)
for s,p in sorted(b.items()):
    sec=p.split('/')[-2]
    d=pd.read_csv(p,low_memory=False);d=d[d.close>0].reset_index(drop=True)
    if not len(d): old.append((s,sec,'-'));continue
    if d.date.iloc[-1]<ago(365): old.append((s,sec,d.date.iloc[-1]));continue
    hp=R+f'nepse-auto-data/history/stocks/{s}.csv'
    if os.path.exists(hp):
        z=pd.read_csv(hp);z=z[(z.date>CUT)&(z.close>0)&z.date.isin(cs)&~z.date.isin(d.date)]
        if len(z): d=pd.concat([d,z],ignore_index=True).sort_values('date').reset_index(drop=True);fill.append(len(z))
    if 'adj_close' not in d: d['adj_close']=np.nan
    k=(d.adj_close/d.close).fillna(1).to_numpy().copy()
    # exchange-adjusted previous close reveals book closures after the archive's own adjustments stop
    pc=d.prev_close.to_numpy(float) if 'prev_close' in d else np.full(len(d),np.nan)
    ca=None;skip=globals().setdefault('skip',[])
    for i in range(1,len(d)):
        if d.date[i]>CUT and pc[i]>0:
            q=pc[i]/d.close[i-1]
            gap=pos.get(d.date[i],0)-pos.get(d.date[i-1],-9)
            if (gap==1 and q<.985) or q<.84: k[:i]*=q;ca=d.date[i];log.append((s,ca,round(float(q),3),gap))
            elif abs(q-1)>.015: skip.append((s,d.date[i],round(float(q),3),gap))
    for c in ['open','high','low','close']: d[c]=d[c]*k
    d['open']=d.open.where(d.open>0,d.close)
    hi_=pd.concat([d.high,d.close],axis=1).max(axis=1);lo_=pd.concat([d.low.where(d.low>0,d.close),d.close],axis=1).min(axis=1);d['high']=hi_;d['low']=lo_;d['open']=d.open.clip(lower=lo_,upper=hi_)
    c=d.close;N=len(c);px=c.iloc[-1]
    sma=lambda m:c.rolling(m).mean().iloc[-1] if N>=m else None
    df=c.diff();g=df.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean();l=(-df.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rsi=(100-100/(1+g/l)).iloc[-1] if N>30 else None
    m=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean();sg=m.ewm(span=9,adjust=False).mean()
    dt=pd.to_datetime(d.date);last=dt.iloc[-1]
    def ret(days):
        q=c[dt<=last-pd.Timedelta(days=days)]
        return (px/q.iloc[-1]-1)*100 if len(q) else None
    y=d[dt>last-pd.Timedelta(days=365)]
    w=d.tail(60);v=d.volume.fillna(0)
    h={'s':s,'n':re.sub(r'\s+',' ',str(d.company_name.iloc[-1])).strip(),'sec':SN[sec],'p':cl(px),'d':d.date.iloc[-1],
     'ch':cl((d.close.iloc[-1]/d.close.iloc[-2]-1)*100) if N>1 else 0,'hi':cl(y.high.max()),'lo':cl(y.low.min()),
     's20':cl(sma(20)),'s50':cl(sma(50)),'s200':cl(sma(200)),'rsi':cl(rsi,1),'mac':cl((m-sg).iloc[-1],3) if N>35 else None,
     'r1':cl(ret(30),1),'r3':cl(ret(91),1),'r12':cl(ret(365),1),'sup':cl(w.low.min()),'res':cl(w.high.max()),
     'vol':cl(c.pct_change().tail(60).std()*100,2) if N>30 else None,'to':int((d.close*v).tail(20).mean()),'vr':cl(v.iloc[-1]/max(v.tail(21).iloc[:-1].mean(),1),2) if N>21 else None,'N':N,'ca':ca}
    if s in f.index and sec!='Mutual_Fund' and sec not in SK:
        q=f.loc[s];h.update(eps=cl(q.eps),bv=cl(q.bookValue),per=re.sub(r'FY:0?(\d+)-0?(\d+), Q:(\d)',r'FY 20\1/\2 Q\3',q.epsPeriod),
          pe=cl(px/q.eps) if q.eps>0 else None,pb=cl(px/q.bookValue) if q.bookValue>0 else None,roe=cl(q.eps/q.bookValue*100,1) if q.bookValue>0 else None,
          mc=cl(q.sharesOutstanding*px/1e7,0),dv=cl(q.latestDividendPct),dfy=re.sub(r'.*?0?(\d+)-0?(\d+).*',r'20\1/\2',str(q.latestDividendFy)) if pd.notna(q.latestDividendFy) else None)
        if abs(px-q.marketPrice)>.011*px: print('PRICE MISMATCH',s,px,q.marketPrice,d.date.iloc[-1])
    a=c[dt>last-pd.Timedelta(days=365)].to_numpy();h['sp']=[int(round((v-a.min())/((a.max()-a.min()) or 1)*99)) for v in a[np.linspace(0,len(a)-1,min(28,len(a))).round().astype(int)]]
    S.append(h)
    t=d[d.date.isin(ci)]
    fm=lambda a:[float(f'{x:.5g}') for x in a]
    if len(t): P.append({'s':s,'i':[ci[x] for x in t.date],'o':fm(t.open),'h':fm(t.high),'l':fm(t.low),'c':fm(t.close),'v':[int(x) for x in t.volume.fillna(0)]})
# quarterly results: archive holds year-to-date profit; take differences for single quarters
q=pd.read_csv(R+'qr/data/quarterly_reports.csv',low_memory=False);q['fy']=q.fiscal_year.replace({'074/75':'074/075'});q['k']=q.quarter.str[1].astype(int)
q=q.sort_values('published_date').drop_duplicates(['symbol','fy','k'],keep='last')
q['core']=q.net_interest_income.fillna(q.operating_income)
imp=q.eps*q.paidup_capital/100*q.k/4;ratio=q.net_profit/imp
print('eps-implied ratio',ratio.describe(percentiles=[.02,.05,.1,.5,.9,.95,.98]).round(2).to_dict())
bad=(ratio.abs()>4)|(ratio.abs()<.2)|(ratio<0);bad&=(imp.abs()>5e6);print('dropped rows',int(bad.sum()),'of',len(q));q.loc[bad,'net_profit']=np.nan
FY=sorted(x for x in q.fy.dropna().unique() if re.fullmatch(r'0\d\d/0\d\d',x))[-5:];X=[];look={h['s']:h for h in S}
for s,g0 in q[q.fy.isin(FY)].groupby('symbol'):
    if s not in look or 'eps' not in look[s]: continue
    g1={(a,b):(n_,c_,e_) for a,b,n_,c_,e_ in zip(g0.fy,g0.k,g0.net_profit,g0.core,g0.eps)}
    rows=[]
    for a in FY:
        for b_ in (1,2,3,4):
            if (a,b_) not in g1: continue
            n_,c_,e_=g1[(a,b_)];pr=g1.get((a,b_-1)) if b_>1 else (0,0,0)
            sq=lambda j:None if pr is None or pd.isna(pr[j]) or pd.isna([n_,c_][j]) else round(([n_,c_][j]-pr[j])/1e7,2)
            co=sq(1); rows.append(['20'+a[1:3]+'/'+a[5:],b_,sq(0),co if co is not None and co>0 else None,cl(e_)])
    while rows and rows[0][2] is None: rows.pop(0)
    rows=rows[-13:]
    if not any(r[2] is not None for r in rows): continue
    X.append({'s':s,'q':rows});L=rows[-1];h=look[s];pv=[r for r in rows if r[1]==L[1] and int(r[0][:4])==int(L[0][:4])-1]
    if L[2] is not None:
        h['qp']=L[2];h['qn']=L[0]+' Q'+str(L[1]);h['qv']=pv[0][2] if pv else None
        if pv and pv[0][2] and pv[0][2]>0: h['qy']=round((L[2]/pv[0][2]-1)*100,1)
qi=lambda y,k:int(y[:4])*4+k
cnt=pd.Series([qi(x['q'][-1][0],x['q'][-1][1]) for x in X]).value_counts();QM=max(i for i,c_ in cnt.items() if c_>=20)
DY='%d/%02d'%((QM-1)//4-1,(QM-1)//4%100);print('newest quarter',(QM-1)//4,'Q',(QM-1)%4+1,'dividend year',DY)
for h in S:   # drop a company's quarters where the two sources disagree on the same period
    if h.get('mc') and h.get('qn') and h.get('per')=='FY '+h['qn']:
        rw=next(x['q'] for x in X if x['s']==h['s']);yt=[z[2] for z in rw if z[0]==rw[-1][0]];k_=rw[-1][1]
        if len(yt)!=k_ or None in yt: continue
        e1=h['eps']*h['mc']/h['p']*k_/4
        if abs(sum(yt)-e1)>max(.35*abs(e1),1):
            print('dropped quarters for',h['s']);X[:]=[x for x in X if x['s']!=h['s']];[h.pop(z,None) for z in('qp','qn','qv','qy')]
QX={x['s']:x['q'] for x in X}
for h in S:
    if 'eps' not in h: continue
    h['eq']=h['eps'];h['b']=0;r=QX.get(h['s'],[])[-4:];ix4=[int(z[0][:4])*4+z[1] for z in r]
    if len(r)==4 and ix4[3]-ix4[0]==3 and all(z[2] is not None for z in r) and h.get('mc') and ix4[3]>=QM-1:
        s4=sum(z[2] for z in r);h['b']=1;h['e4']=round(s4,1);h['eps']=cl(s4/(h['mc']/h['p']));h['pe']=cl(h['mc']/s4) if s4>0 else None;h['roe']=cl(h['eps']/h['bv']*100,1) if h['bv'] and h['bv']>0 else None
print('four-quarter basis',sum(h.get('b',0) for h in S),'of',sum('eps' in h for h in S))
print('quarter cos',len(X),'latest',pd.Series([h.get('qn') for h in S if 'eps' in h]).value_counts(dropna=False).to_dict())
D0=pd.DataFrame(S);act=(D0.d>=ago(16))&~D0.sec.isin(['Debentures & bonds','Promoter shares']);D=D0[act].copy()
ri=(n.iloc[-1]/n[pd.to_datetime(n.index)<=pd.Timestamp(cal[-1])-pd.Timedelta(days=91)].iloc[-1]-1)*100
ri12=(n.iloc[-1]/n[pd.to_datetime(n.index)<=pd.Timestamp(cal[-1])-pd.Timedelta(days=365)].iloc[-1]-1)*100
E=D[D.sec!='Mutual funds'];med=E.groupby('sec').agg(pe=('pe','median'),pb=('pb','median'),roe=('roe','median')).round(1)
pc=lambda s,asc=True:(s.rank(pct=True,ascending=asc)*99).round()
D['k_val']=pc((1/E.pe).where(E.pe.notna(),-1).where(E.eps.notna())*.5+(1/E.pb).where(E.pb.notna(),-1)*.5 if False else ((pc((1/E.pe).fillna(-1))+pc((1/E.pb).fillna(-1)))/2))
D['k_pro']=pc(E.roe.where(E.roe.notna(),-99));D['k_mom']=pc(D.r3);D['k_calm']=pc(D.vol,False);D['k_liq']=pc(D['to'])
for i,h in enumerate(S):
    h['k']=[None if i not in D.index or pd.isna(D.at[i,x]) else int(D.at[i,x]) for x in ['k_val','k_pro','k_mom','k_calm','k_liq']]
    tech=[None if h['s50'] is None else int(h['p']>h['s50']),None if h['s200'] is None else int(h['s50']>h['s200']),None if h['rsi'] is None else int(45<=h['rsi']<=70),None if h['mac'] is None else int(h['mac']>0),None if h['r3'] is None else int(h['r3']>ri)]
    if 'eps' in h:
        M=med.loc[h['sec']] if h['sec'] in med.index else None
        h['f']=[int(h['eps']>0),int(h['pe'] is not None and h['pe']<=M.pe),int(h['pb'] is not None and h['pb']<=M.pb),int((h['roe'] or -1)>=10),int(h['dfy']==DY and (h['dv'] or 0)>0)]
    h['t']=tech
json_=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
sec=[]
for a in glob.glob(R+'NEPSE-Data/data/market/indices/*.csv'):
    q=pd.read_csv(a).drop_duplicates('date').sort_values('date');z=pd.to_datetime(q.date);c=q.close
    sec.append((os.path.basename(a)[:-4],q.date.iloc[-1],round((c.iloc[-1]/c[z<=z.iloc[-1]-pd.Timedelta(days=365)].iloc[-1]-1)*100,1)))
print(sorted(sec,key=lambda x:-x[2]))
A=E[E.s200.notna()]
print('older than a year, left out',len(old),pd.Series([o[1] for o in old]).value_counts().to_dict())
g={'date':cal[-1],'dy':DY,'act':ago(16),'cal':cal,'nepse':[cl(x) for x in n.loc[cal]],'r3':cl(ri,1),'r12':cl(ri12,1),'med':{k:v for k,v in med.to_dict('index').items()},'sec':sec,
 'above200':int((A.p>A.s200).sum()),'n200':len(A),'up':int((D.ch>0).sum()),'down':int((D.ch<0).sum()),'n':len(D),'all':len(S),'neq':len(E),'loss':int((E.eps<=0).sum())}
json.dump(g,open(O+'market.json','w'),separators=(',',':'))
for nme,L in (('stocks',S),('prices',P),('quarters',X)): open(O+nme+'.json','w').write('[\n'+',\n'.join(map(json_,L))+'\n]')
print({k:v for k,v in g.items() if k not in('cal','nepse','sec','med')});print('adjusted',log[-12:])
# refuse to hand over anything that looks broken
fresh=sum(h['d']==LAST for h in S);chk={'securities':len(S)>=430,'traded on last day':fresh>=230,'companies':len(E)>=250,'quarters':len(X)>=230,'four-quarter earnings':sum(h.get('b',0) for h in S)>=150,
 'index matches':abs(g['nepse'][-1]/g['nepse'][-2]-1)<.09,'no price jumps':sum(abs(h['ch'] or 0)>20 for h in S if h['k'][2] is not None)<=3,'fundamentals':sum('eps' in h for h in S)>=250}
bad=[k for k,v in chk.items() if not v]
if bad: print('FAILED checks:',bad);sys.exit(1)
print('READY',LAST,'securities',len(S),'traded',fresh)
