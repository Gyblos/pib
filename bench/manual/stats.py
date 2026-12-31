"""stats.py RESULTS: the numbers of PLAN.md's rule, from the results.jsonl of run.py."""
import sys,json,random,statistics as st,collections
R=[json.loads(l) for l in open(sys.argv[1])]
P=collections.defaultdict(dict)
for r in R: P[r['task'],r['rep']][r['arm']]=r
pairs=[p for p in P.values() if len(p)==2]; print('runs',len(R),'pairs',len(pairs),'errors',[r.get('error') for r in R if r.get('error')][:5])
T=collections.defaultdict(list)
for p in pairs: T[p['with']['task']].append(p)
def s(ps,a,k): return sum(p[a][k] for p in ps)
for a in('without','with'):
    n=len(pairs); print(a,'solved',s(pairs,a,'solved'),'/',n,'cost',round(s(pairs,a,'cost'),3),'per solved',round(s(pairs,a,'cost')/max(1,s(pairs,a,'solved')),5),'turns',st.median(p[a]['turns'] for p in pairs),'sec',st.median(p[a]['seconds'] for p in pairs),'failed compiles',s(pairs,a,'failed'),'/',s(pairs,a,'compiles'),'read guide',sum(p[a]['guide']+p[a]['manual']>0 for p in pairs),'timed',s(pairs,a,'timed'))
for t,ps in sorted(T.items()): print(f"{t:7} n {len(ps)} without {s(ps,'without','solved')} with {s(ps,'with','solved')}  cost {s(ps,'without','cost')/len(ps):.4f} {s(ps,'with','cost')/len(ps):.4f}")
random.seed(1); D=[];C=[];keys=list(T)
for _ in range(20000):
    b=[random.choice(T[t]) for t in keys for _ in T[t]]
    a0,a1=s(b,'without','solved'),s(b,'with','solved'); D.append((a1-a0)/len(b))
    if a0 and a1: C.append((s(b,'with','cost')/a1)/(s(b,'without','cost')/a0)-1)
q=lambda v:(sorted(v)[int(.025*len(v))],sorted(v)[int(.975*len(v))])
n=len(pairs); print('difference solved %+.3f'%((s(pairs,'with','solved')-s(pairs,'without','solved'))/n),q(D)); print('cost per solved %+.3f'%((s(pairs,'with','cost')/s(pairs,'with','solved'))/(s(pairs,'without','cost')/s(pairs,'without','solved'))-1),q(C))
