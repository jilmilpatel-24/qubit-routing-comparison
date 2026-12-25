"""Does QMAP improve if its lookahead fades more slowly? 32 cases, 8 qubits.
Each case runs in its own process with a time limit, because some settings can get very slow.
Run:  .venv/bin/python -m extra.qmap_settings"""
import sys,subprocess
from extra.why_tests import *
from mqt.qmap.sc import Layering as LY
from concurrent.futures import ThreadPoolExecutor
C={'default':{}, 'factor .75':dict(lookahead_factor=.75),'factor .9':dict(lookahead_factor=.9),'layers: disjoint qubits':dict(layering=LY.disjoint_qubits)}
K=range(100,105); J=[(c,h) for h in (line(8),grid(3,3)) for c in circ(8,K)]
if len(sys.argv)>1:
    n,i=sys.argv[1],int(sys.argv[2]); c,h=J[i]; r=qm(c,h,**C[n]); check(c,r,h); print(measure(c,r)['added_2q_gates'])
else:
    def f(a):
        try: return (*a,int(subprocess.run([sys.executable,'-m','extra.qmap_settings',a[0],str(a[1])],capture_output=True,text=True,timeout=30).stdout))
        except Exception as e: return (*a,None)
    with ThreadPoolExecutor(6) as p: d=pd.DataFrame(list(p.map(f,[(n,i) for n in C for i in range(len(J))])),columns=['m','i','a'])
    u=d.pivot(index='i',columns='m',values='a'); print('timeouts/failed:',u.isna().sum().to_dict()); ok=u.dropna(); print(len(ok),ok.mean().round(1).to_dict())
    for m in u: 
        o=u[[m,'default']].dropna() if m!='default' else u[['default']]
        print(m,len(o),o.mean().round(1).to_dict())
