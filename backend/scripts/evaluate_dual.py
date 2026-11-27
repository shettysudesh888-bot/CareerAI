"""Exploratory soft domain reranking; no automatic production weight selection."""
import csv,json,sys,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import config, embeddings
from app.index import get_index
from app.domain import domain_vector, _resources
from app.prediction.hybrid import HybridRetrievalPredictor,zscore,W_SEM,W_LEX

def main():
    assert config.MODEL_VARIANT == 'pretrained'
    idx=get_index(); embeddings.get_model(); p=HybridRetrievalPredictor()
    model,categories,targets=_resources()
    # Soft occupational domain affinities, no hard filtering or manual labels.
    occ=model.encode([o['title']+': '+o['description'] for o in idx.occupations],normalize_embeddings=True,convert_to_numpy=True,show_progress_bar=True,batch_size=32) @ targets.T
    occ=np.exp((occ-occ.max(axis=1,keepdims=True))/0.05); occ/=occ.sum(axis=1,keepdims=True)
    folder=config.PROJECT_DIR/'evaluation'
    with (folder/'CareerAI_profile_benchmark.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    weights=[0,.05,.10,.15,.20]; records={w:[] for w in weights}
    for n,r in enumerate(rows,1):
        truth=r['expected_onet_code']; assert truth in idx.pos and idx.rankable[idx.pos[truth]]
        s=p.raw_scores(r['profile_text']); mask=idx.rankable
        base=W_SEM*zscore(s['semantic'],mask)+W_LEX*zscore(s['lexical'],mask)
        _,d=domain_vector(r['profile_text']); d=np.exp((d-d.max())/.05); d/=d.sum()
        signal=zscore(occ@d,mask)
        for w in weights:
            order=np.argsort(-np.where(mask,base+w*signal,-np.inf),kind='stable')[:5]
            codes=[idx.occupations[i]['code'] for i in order]
            records[w].append({'query_id':r['query_id'],'truth':truth,'predictions':codes,'rank':codes.index(truth)+1 if truth in codes else 0})
        if n%20==0: print(f'{n}/{len(rows)}',flush=True)
    results=[]
    for w,rec in records.items():
        ranks=[r['rank'] for r in rec]; n=len(ranks)
        results.append(dict(weight=w,queries=n,top1=sum(r==1 for r in ranks)/n,top3=sum(0<r<=3 for r in ranks)/n,top5=sum(r>0 for r in ranks)/n,mrr_at_5=sum(1/r if r else 0 for r in ranks)/n))
    print(json.dumps(results,indent=2)); (folder/'dual_exploratory.json').write_text(json.dumps({'metrics':results,'predictions':records},indent=2))
    print('Exploratory only: no production ranking changed. Independent validation required.')
if __name__=='__main__': main()
