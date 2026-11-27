import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.analysis import run_analysis
from app import config
assert config.MODEL_VARIANT == 'pretrained'
text=(config.BACKEND_DIR/'tests/fixtures/resumes/registered_nurse.txt').read_text(encoding='utf-8')
a=run_analysis(text)
assert a['career_domains']['status']=='ok', a['career_domains']
for c in a['careers']:
    assert c['details']['domain_reranking'], c['details']
    assert abs(c['scores']['domain_contribution']-.10*c['scores']['domain_signal'])<.0002
    print(c['title'],c['scores'])
print('LIVE DOMAIN RANKING VERIFIED',a['career_domains'])
