"""Evaluate one configured encoder on the same provisional skills-only benchmark."""
import csv,json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import config, embeddings
from app.index import get_index
from app.prediction.hybrid import HybridRetrievalPredictor

def main():
    idx=get_index(); embeddings.verify_model_files(); embeddings.get_model()
    p=HybridRetrievalPredictor(); folder=config.PROJECT_DIR/'evaluation'
    with (folder/'CareerAI_profile_benchmark.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    assert rows and all(r['expected_onet_code'] in idx.pos and idx.rankable[idx.pos[r['expected_onet_code']]] for r in rows)
    records=[]
    for n,r in enumerate(rows,1):
        t=time.perf_counter(); ranked=p.rank(r['profile_text'],k=5); elapsed=time.perf_counter()-t
        codes=[x.code for x in ranked]; truth=r['expected_onet_code']; rank=codes.index(truth)+1 if truth in codes else 0
        records.append(dict(query_id=r['query_id'],truth=truth,predictions=codes,rank=rank,seconds=elapsed))
        if n%20==0: print(f'{n}/{len(rows)}',flush=True)
    ranks=[r['rank'] for r in records]; n=len(ranks)
    result=dict(variant=config.MODEL_VARIANT,weights_sha256=config.MINILM['weights_sha256'],queries=n,top1=sum(r==1 for r in ranks)/n,top3=sum(0<r<=3 for r in ranks)/n,top5=sum(r>0 for r in ranks)/n,mrr_at_5=sum(1/r if r else 0 for r in ranks)/n,mean_seconds=sum(r['seconds'] for r in records)/n)
    (folder/f'minilm_{config.MODEL_VARIANT}.json').write_text(json.dumps(dict(metrics=result,predictions=records),indent=2))
    print(json.dumps(result,indent=2))
if __name__=='__main__': main()
