"""Works out new watchlist and IPO alerts for the NEPSE stock cards page.
Usage: python3 alerts.py IN_FOLDER WORKDIR
IN_FOLDER holds market.json stocks.json prices.json mt.json, and if they exist live.json, watch.txt (saved db_list answer) and sent.txt (saved db_get answer).
WORKDIR/yone is the snapshot clone made by live.py. Writes WORKDIR/ipo.json and WORKDIR/sent.json. Prints ALERTS <n>, then one line per alert."""
import json,sys,os,re,subprocess,datetime as dt
I,W=sys.argv[1]+'/',sys.argv[2]+'/';G=W+'yone'
J=lambda n:json.load(open(I+n));NPT=dt.timezone(dt.timedelta(hours=5,minutes=45));TODAY=os.environ.get('TEST_TODAY') or dt.datetime.now(NPT).strftime('%Y-%m-%d')
def docs(n):   # documents out of a saved database answer, whatever wraps them
    out=[]
    if os.path.exists(I+n):
        t=open(I+n).read();D=json.JSONDecoder();i=0
        while (i:=t.find('{',i))>=0:
            try: o,e=D.raw_decode(t,i)
            except ValueError: i+=1;continue
            i=e;q=[o]
            while q:
                x=q.pop()
                if isinstance(x,list): q+=x
                elif isinstance(x,dict):
                    if isinstance(x.get('data'),dict): out.append(x['data'])
                    elif 'ids' in x or 's' in x: out.append(x)
                    else: q+=[v for v in x.values() if isinstance(v,(list,dict))]
    return out
f=lambda x:f'{x:,.2f}'.rstrip('0').rstrip('.') if abs(x)<1e5 else f'{x:,.0f}';day=lambda d:f"{int(d[8:])} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(d[5:7])-1]}"
def pivots(h,l,k):
    a=[]
    for i in range(k,len(h)-k):
        H=max(h[i-k:i+k+1])<=h[i];L=min(l[i-k:i+k+1])>=l[i]
        if H==L: continue
        q=(i,h[i] if H else l[i],H)
        if a and a[-1][2]==H:
            if q[1]>a[-1][1] if H else q[1]<a[-1][1]: a[-1]=q
        else: a.append(q)
    return a
def trend(r,k,cut=0):
    m,pv={'D':(20,3),'W':(10,2)}[k];n=len(r['c'])-cut
    if n<m+4: return None
    a=max(0,n-70);c=r['c'][:n];A=lambda i:sum(c[i-m+1:i+1])/m;bk=max(1,int(m/4+.5));s=A(n-1)/A(n-1-bk)-1;p=pivots(r['h'][a:n],r['l'][a:n],pv);H=[q[1] for q in p if q[2]][-2:];L=[q[1] for q in p if not q[2]][-2:];e=.002
    v1=0 if abs(c[-1]/A(n-1)-1)<e/2 else 1 if c[-1]>A(n-1) else -1;v2=0 if abs(s)<e else 1 if s>0 else -1;v3=0 if len(H)<2 or len(L)<2 else 1 if H[1]>H[0] and L[1]>L[0] else -1 if H[1]<H[0] and L[1]<L[0] else 0
    v=[v1,v2,v3];u=v.count(1);d=v.count(-1);return 1 if u>=2 and not d else -1 if d>=2 and not u else 0
M=J('market.json');cal=M['cal'];S={h['s']:h for h in J('stocks.json')};P={r['s']:r for r in J('prices.json')};MT=J('mt.json');LV=J('live.json') if os.path.exists(I+'live.json') else None;LAST=M['date'];when='at the close'
if LV and LV['day']>LAST:
    cal=cal+[LV['day']];LAST=LV['day'];hh,mm=LV['asof'][11:13],LV['asof'][14:16];when=f"at {(int(hh)-1)%12+1}:{mm} {'am' if int(hh)<12 else 'pm'}";wk=lambda d:(lambda x:x-dt.timedelta(days=(x.weekday()+1)%7))(dt.date.fromisoformat(d))
    for s,q in LV['q'].items():
        h=S.get(s)
        if not h: continue
        ok=abs(q[1]/h['p']-1)<.015;h['p']=q[0];h['d']=LAST
        if not ok: continue
        if s in P:
            r=P[s];r['i'].append(len(cal)-1);r['o'].append(q[5]);r['h'].append(max(q[2],q[5]));r['l'].append(min(q[3],q[5]));r['c'].append(q[0])
        w=MT.get(s,{}).get('W')
        if w:
            if w['d'] and wk(w['d'][-1])==wk(LAST): w['h'][-1]=max(w['h'][-1],q[2]);w['l'][-1]=min(w['l'][-1],q[3]);w['c'][-1]=q[0];w['d'][-1]=LAST
            else: w['d'].append(LAST);w['o'].append(q[5]);w['h'].append(q[2]);w['l'].append(q[3]);w['c'].append(q[0])
N={1:'an uptrend',0:'sideways',-1:'a downtrend'}
def events(s,tg=None):
    o=[];h=S.get(s);r=P.get(s)
    if not h or not r: return o
    n=len(r['c']);i=n-1
    if n>40 and cal[r['i'][i]]==LAST:
        a,b=trend(r,'D'),trend(r,'D',1);pv,now=r['c'][i-1],r['c'][i]
        if a is not None and b is not None and a!=b: o.append((f'{s}|D{a}|{LAST}',f'{s} daily trend now {N[a]}'))
        z=max(0,i-120);q=pivots(r['h'][z:i],r['l'][z:i],3);lo=[y for _,y,H in q if not H and y<pv];hi=[y for _,y,H in q if H and y>pv]
        if lo and now<max(lo)*.997: o.append((f'{s}|S|{LAST}',f'{s} broke below support {f(max(lo))}, price {f(now)}'))
        if hi and now>min(hi)*1.003: o.append((f'{s}|R|{LAST}',f'{s} broke above resistance {f(min(hi))}, price {f(now)}'))
        mv=(now/pv-1)*100
        if abs(mv)>=5: o.append((f"{s}|V|{LAST}",f"{s} {'up' if mv>0 else 'down'} {abs(mv):.1f}% in a day, price {f(now)}"))
    w=MT.get(s,{}).get('W')
    if w and w['d'] and w['d'][-1]==LAST:
        a,b=trend(w,'W'),trend(w,'W',1)
        if a is not None and b is not None and a!=b: o.append((f"{s}|W{a}|{LAST}",f'{s} weekly trend now {N[a]}'))
    if tg and tg.get('v'):
        hit=any(cal[r['i'][j]]>tg['at'] and (r['h'][j]>=tg['v'] if tg['u'] else r['l'][j]<=tg['v']) for j in range(n)) or (h['p']>=tg['v'] if tg['u'] else h['p']<=tg['v'])
        if hit: o.append((f"{s}|T{tg['v']}|{tg['at']}",f"{s} reached your price {f(tg['v'])}, now {f(h['p'])}"))
    return o
# IPO dates arrive in the Nepali calendar
ML={2082:[31,31,32,31,31,31,30,29,30,29,30,30],2083:[31,31,32,31,31,31,30,29,30,29,30,30],2084:[31,31,32,31,31,30,30,30,29,30,30,30],2085:[31,32,31,32,30,31,30,30,29,30,30,30],2086:[30,32,31,32,31,30,30,30,29,30,30,30],2087:[31,31,32,31,31,31,30,29,30,30,30,30],2088:[30,31,32,32,30,31,30,30,29,30,30,30]}
Y1={2083:dt.date(2026,4,14),2084:dt.date(2027,4,14),2085:dt.date(2028,4,13),2086:dt.date(2029,4,14),2087:dt.date(2030,4,14),2088:dt.date(2031,4,15)}
MN=['bai','jes','asa','shr','bha','ash','kar','man','pou','mag','fal','cha'];AL={'jet':1,'jy':1,'asha':2,'aasa':2,'saw':3,'sha':3,'shra':3,'aswi':5,'aswin':5,'aso':5,'asoj':5,'mar':7,'pus':8,'pau':8,'pha':10}
def mon(w):
    w=w.lower()
    if w.startswith(('ashad','asad','asar','ashar','aasha')): return 2
    if w.startswith(('ashw','asw','aso','ashoj','asho')): return 5
    for k in sorted(AL,key=len,reverse=True):
        if w.startswith(k): return AL[k]
    return MN.index(w[:3]) if w[:3] in MN else None
def rng(t):
    y=re.search(r'(20\d\d)',t);d=re.findall(r'(\d{1,2})(?:st|nd|rd|th)?\s*([A-Za-z]{3,})?',t[:y.start()] if y else '')
    d=[(int(a),b) for a,b in d if not b or b.lower() not in('to','and')] if y else []
    if not y or len(d)<2: return None
    y=int(y[1]);m2=mon(d[-1][1]) if d[-1][1] else None;m1=mon(d[0][1]) if d[0][1] and d[0][1].lower()!='to' else m2
    if m2 is None or m1 is None: return None
    y1=y-1 if m1>m2 else y
    ad=lambda Y,m,x:Y1[Y]+dt.timedelta(days=sum(ML[Y][:m])+x-1)
    try: a,b=ad(y1,m1,d[0][0]),ad(y,m2,d[-1][0])
    except KeyError: return None
    return (a.isoformat(),b.isoformat()) if a<=b and (b-a).days<60 else None
ipo=[];g=lambda p:json.loads(subprocess.run(['git','-C',G,'-c','gc.auto=0','show','HEAD:'+p],check=True,capture_output=True,timeout=120).stdout)
try:
    for src in('data/ipo/upcoming.json','data/ipo/old.json'):
        for x in g(src):
            r=rng(x.get('date_range',''));k=re.sub(r'\D','',str(x.get('url','')))[-8:]
            if not k or any(z['id']==k for z in ipo): continue
            to='abroad' if 'abroad' in x.get('reserved_for','').lower() else 'local' if x.get('is_reserved_share') else 'public'
            u=int(float(re.sub(r'[^\d.]','',x.get('units','0')) or 0))
            if r and u: ipo.append({'id':k,'c':x['company'][:80],'u':u,'to':to,'o':r[0],'e':r[1],'bs':x['date_range'][:60],'url':x['url'] if str(x['url']).startswith('https://merolagani.com/') else ''})
            elif src.endswith('upcoming.json'): print('could not read IPO dates:',x.get('company'),x.get('date_range'))
except Exception as e: print('IPO list not available',type(e).__name__)
ipo.sort(key=lambda z:z['o'],reverse=True);ipo=ipo[:24]
if ipo: json.dump({'at':TODAY,'list':ipo},open(W+'ipo.json','w'),separators=(',',':'),ensure_ascii=False)
WHO={'public':'general public','abroad':'Nepalis working abroad','local':'local residents'};out=[]
for z in ipo:
    a=z['c'].replace(' Limited','').replace(' Ltd.','')+' IPO'
    if z['to']!='public': a+=f" ({WHO[z['to']]})"
    left=(dt.date.fromisoformat(z['e'])-dt.date.fromisoformat(TODAY)).days
    if TODAY<z['o']: out.append((f"ipo|{z['id']}|new",f"{a} announced, opens {day(z['o'])}"))
    elif 0<=left<=1: out.append((f"ipo|{z['id']}|end",f"{a} closes {'today' if left==0 else 'tomorrow'}"))
    elif left>1: out.append((f"ipo|{z['id']}|open",f"{a} is open, closes {day(z['e'])}"))
watch=[d for d in docs('watch.txt') if re.fullmatch(r'[A-Z0-9]{1,14}',str(d.get('s','')))]
for d in watch: out+=events(d['s'],d.get('tg') if isinstance(d.get('tg'),dict) else None)
if __name__=='__main__':
    sent=next((d['ids'] for d in docs('sent.txt') if isinstance(d.get('ids'),list)),[]);new=[o for o in out if o[0] not in sent];cur={o[0] for o in out}
    json.dump({'ids':sorted(set([i for i in sent if i in cur or i.startswith('ipo|') or i.endswith(LAST)]+[o[0] for o in new]))[-250:],'at':LAST},open(W+'sent.json','w'))
    print('following',len(watch),'prices',LAST,when,'IPOs listed',len(ipo));print('ALERTS',len(new));[print('-',t) for _,t in new]
