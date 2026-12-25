"""Why do the methods perform differently? One change at a time, on NEW circuits.
Run:  .venv/bin/python -m extra.why_tests results/why_tests.csv     (about 2 minutes)
full = each method picks its own start, fix = same start for all.
w20 = 20 gates ahead, g.9 = discount 0.9, W = lookahead weight, LS = LightSABRE."""
import sys,time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from routing.chips import *; from routing.circuits import *; from routing.result import *
import routing.sabre as rs
from routing.sabre import *; from routing.tools import _two_way,_plain,lightsabre,lightsabre_route_from,qmap
V=rs.VARIANTS
V.update({'w20 g1 (paper)':Settings(),'w20 g.9':Settings(gamma=.9),'w100 g1':Settings(lookahead_size=100),'w100 g.9 (disc)':Settings(lookahead_size=100,gamma=.9),
 'w100 g1 W.2':Settings(lookahead_size=100,lookahead_weight=.2),'w20 g1 W.2':Settings(lookahead_weight=.2),'w0':Settings(lookahead_size=0)})
def sabre_nolayout(c,h,seed,trials):
    rng=np.random.default_rng(seed); best=None; d=Dependencies(rs._pairs(c))
    for _ in range(trials):
        L=[int(x) for x in rng.permutation(h.n)]; st,_=one_pass(d,h,L,V['w20 g1 (paper)'],rng)
        if best is None or count_swaps(st)<count_swaps(best[1]): best=(L,st)
    return Routed(build_circuit(c,h,*best),best[0][:c.num_qubits])
from qiskit.transpiler import CouplingMap,PassManager
from qiskit.transpiler.passes import SabreSwap
from qiskit._accelerate.sabre import Heuristic as H,SetScaling as SS
def ls_custom(c,h,start,seed,weights,scale):
    he=H(attempt_limit=10*h.n).with_basic(1.0,scale).with_lookahead(weights,scale).with_decay(0.001,5)
    out=PassManager([SabreSwap(CouplingMap(_two_way(h)),heuristic=he,seed=seed,trials=1)]).run(QuantumCircuit(h.n).compose(c,qubits=start))
    return Routed(_plain(out),list(start))
import routing.tools as rt, mqt.qmap.plugins.qiskit.sc.compile as mc
orig=mc.compile_
def qm(c,h,**k):
    mc.compile_=lambda *a,**kw: orig(*a,**{**kw,**k})
    try: return qmap(c,h)
    finally: mc.compile_=orig
def job(a):
    c,h,ns=a; rows=[]
    def add(t,m,s,r): check(c,r,h); rows.append((t,h.name,c.name,m,s,measure(c,r)['added_2q_gates']))
    from mqt.qmap.sc import LookaheadHeuristic as LH
    add('full','QMAP default',0,qmap(c,h))
    add('full','QMAP no lookahead',0,qm(c,h,lookahead_heuristic=LH.none))
    for k in (1,3): add('full',f'QMAP +{k} bidirectional',0,qm(c,h,iterative_bidirectional_routing_passes=k))
    for s in range(ns):
        for v in ('w20 g1 (paper)','w20 g.9','w100 g1','w100 g.9 (disc)','w100 g1 W.2','w20 g1 W.2','w0'): add('full',v,s,sabre(c,h,v,s))
        add('full','paper 1 trial',s,sabre(c,h,'w20 g1 (paper)',s,trials=1))
        add('full','paper 20 trials',s,sabre(c,h,'w20 g1 (paper)',s,trials=20))
        add('full','paper no reverse, 1 trial',s,sabre_nolayout(c,h,s,1)); add('full','paper no reverse, 5 trials',s,sabre_nolayout(c,h,s,5))
        add('full','paper no reverse, 15 trials',s,sabre_nolayout(c,h,s,15))
        add('full','LS 1',s,lightsabre(c,h,s,1)); add('full','LS 5',s,lightsabre(c,h,s)); add('full','LS 20',s,lightsabre(c,h,s,20))
        st=[int(x) for x in np.random.default_rng(s).permutation(h.n)[:c.num_qubits]]
        for v in ('w20 g1 (paper)','w100 g.9 (disc)','w20 g.9','w100 g1','w100 g1 W.2','w0'): add('fix',v,s,route_from(c,h,st,v,s))
        add('fix','LS default',s,lightsabre_route_from(c,h,st,s))
        add('fix','LS rebuilt default',s,ls_custom(c,h,st,s,[.5/h.n],SS.Constant))
        for n in (2,3,5): add('fix',f'LS {n} layers same w',s,ls_custom(c,h,st,s,[.5/h.n]*n,SS.Constant))
        add('fix','LS size-scaled 1 layer',s,ls_custom(c,h,st,s,[.5],SS.Size))
        add('fix','LS size-scaled 3 layers',s,ls_custom(c,h,st,s,[.5/3]*3,SS.Size))
    return rows
def circ(n,K): return [qft(n)]+[qaoa(n,p,s) for p in (1,2) for s in K]+[random_circuit(n,4*n,s) for s in K]
if __name__=='__main__':
    t=time.time(); K=range(100,110)     # NEW circuits, never used before
    J=[(c,h,5) for n,hs in ((8,(line(8),grid(3,3))),(16,(grid(4,4),heavy_hex()))) for h in hs for c in circ(n,K)]
    with ProcessPoolExecutor(6) as p: rows=[r for x in p.map(job,J) for r in x]
    d=pd.DataFrame(rows,columns='test chip circuit method seed added'.split()); d.to_csv(sys.argv[1],index=False)
    from scipy.stats import wilcoxon
    for tt,g in d.groupby('test'):
        u=g.groupby(['chip','circuit','method']).added.mean().unstack(); b=u['w20 g1 (paper)']
        print(tt,len(u)); print(pd.DataFrame({'mean':u.mean().round(1),'%':(100*(u.sum()/b.sum()-1)).round(1),'win':(u.lt(b-1e-9,axis=0)).sum(),'loss':(u.gt(b+1e-9,axis=0)).sum(),'p':[wilcoxon(u[m],b).pvalue if (u[m]!=b).any() else 1 for m in u]}).sort_values('mean').to_string())
    print(round(time.time()-t),'s')
