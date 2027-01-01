"""Hourly price snapshot for the NEPSE stock cards page.
Usage: python3 live.py WORKDIR MARKET_JSON PREV_LIVE_JSON   (use - if there is no earlier live file)
Writes WORKDIR/live.json. Last line is LIVE_READY <time>, NO_NEW_DATA, or a failure."""
import json,sys,os,subprocess,datetime as dt
W=os.path.abspath(sys.argv[1]);os.makedirs(W,exist_ok=True);M=json.load(open(sys.argv[2]));pv=json.load(open(sys.argv[3])) if sys.argv[3]!='-' and os.path.exists(sys.argv[3]) else {}
G=W+'/yone';DAY=os.environ.get('TEST_DAY')   # TEST_DAY replays an old day; never set in normal runs
if not os.path.exists(G): subprocess.run(['git','clone','-q','--depth','80' if DAY else '14','--filter=blob:none','--no-checkout','https://github.com/Shubhamnpk/yonepse',G],check=True,timeout=300)
git=lambda *a:subprocess.run(['git','-C',G,'-c','gc.auto=0',*a],check=True,capture_output=True,timeout=120).stdout
npt=dt.timezone(dt.timedelta(hours=5,minutes=45));cs=[l.split() for l in git('log','--format=%H %ct').decode().splitlines()]
cs=[(h,dt.datetime.fromtimestamp(int(t),npt)) for h,t in cs];day=DAY or cs[0][1].strftime('%Y-%m-%d');end=os.environ.get('TEST_UNTIL','23:59')
if day<=M['date']: print('newest snapshot is from',cs[0][1].strftime('%Y-%m-%d %H:%M'));print('NO_NEW_DATA');sys.exit()
snaps=[]
for h,t in reversed(cs):
    if t.strftime('%Y-%m-%d')!=day or t.strftime('%H:%M')>end: continue
    try: q=json.loads(git('show',h+':data/nepse_data.json'));ix=json.loads(git('show',h+':data/market/indices.json'))
    except Exception as e: print('unreadable snapshot',t,type(e).__name__);continue
    q=[x for x in q if str(x.get('last_updated',''))[:10]==day and x.get('ltp') and x.get('previous_close')]
    n=next((x for x in ix if x.get('index')=='NEPSE Index'),None)
    if len(q)<40 or not n or str(n.get('generatedTime',''))[:10]!=day: continue
    a=max(x['last_updated'] for x in q)[:16]
    if snaps and snaps[-1][0]==a: continue
    snaps.append((a,q,n))
if not snaps or snaps[-1][0]<=pv.get('asof',''): print('no newer trades than',pv.get('asof','none'),'for',day);print('NO_NEW_DATA');sys.exit()
B={};Q={};nb=[];lo0={};hi0={};last={};nl=None
for a,q,n in snaps:
    m=int(a[11:13])*60+int(a[14:16]);b=str(max(0,min(3,(m-8)//60-11)))
    for x in q:
        s=x['symbol'];p,pc,h,l=(float(x[k]) for k in('ltp','previous_close','high','low'))
        if abs(p/pc-1)>.16: continue
        o=last.get(s,p);r=B.setdefault(s,{}).setdefault(b,[o,max(o,p),min(o,p),p]);r[3]=p;r[1]=max(r[1],p);r[2]=min(r[2],p)
        if s in hi0 and h>hi0[s]: r[1]=max(r[1],h)
        if s in lo0 and l<lo0[s]: r[2]=min(r[2],l)
        if s not in hi0: r[1]=max(r[1],h);r[2]=min(r[2],l)
        hi0[s],lo0[s],last[s]=h,l,p;Q[s]=[p,pc,h,l,int(x.get('volume') or 0),Q.get(s,[0]*5+[p])[5]]
    v=float(n['currentValue']);nb=[z for z in nb if z[0]!=b]+[[b,round(v,2)]];N=[round(float(z),2) for z in(v,n['previousClose'],max(n['high'],v),min(n['low'],v))]
bad=sum(abs(v[0]/v[1]-1)>.11 for v in Q.values())
if len(Q)<60 or abs(N[0]/N[1]-1)>.09 or abs(N[1]/M['nepse'][-1]-1)>.01 or bad>len(Q)*.1:
    print('FAILED live checks: stocks',len(Q),'index',N,'last close',M['nepse'][-1],'large moves',bad);sys.exit(1)
json.dump({'asof':snaps[-1][0],'day':day,'n':N,'nb':nb,'q':Q,'b':B},open(W+'/live.json','w'),separators=(',',':'))
print('snapshots',[s[0][11:] for s in snaps],'stocks',len(Q),'index',N);print('LIVE_READY',snaps[-1][0])
