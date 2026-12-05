import json,sys
rows=[]
for ln in open(__import__('os').path.join(__import__('os').path.dirname(__file__),'raw.txt'),encoding='utf-8'):
    t,n,c,a=ln.rstrip('\n').split('|')
    v=float(c[:-1]); u=c[-1]; m=v*{'T':1e6,'B':1e3,'M':1}[u]
    rows.append([t,n,round(m,1),a])
rows.sort(key=lambda r:-r[2])
KO={"LLY":"일라이 릴리","NVO":"노보 노디스크","MRK":"머크","PFE":"화이자","AZN":"아스트라제네카","BMY":"BMS","ABBV":"애브비","JNJ":"존슨앤드존슨","GILD":"길리어드","REGN":"리제네론","AMGN":"암젠","VRTX":"버텍스","BIIB":"바이오젠","ALNY":"앨나일람","ARGX":"아젠엑스","EXEL":"엑셀리시스","CORT":"코어셉트","MDGL":"마드리갈","BBIO":"브릿지바이오","INSM":"인스메드","VNDA":"반다","AXSM":"액섬","AQST":"아퀘스티브","CRSP":"크리스퍼","MLYS":"미네랄리스","VKTX":"바이킹","COGT":"코젠트","DYN":"다인","PVLA":"팔벨라","BLTE":"벨라이트","PRAX":"프락시스","APMD":"앱니메드","CGEM":"컬리넌","INBX":"인히브릭스","NTLA":"인텔리아","QURE":"유니큐어","ATRA":"아타라","ANNX":"애넥슨","MRNA":"모더나","NVS":"노바티스","GSK":"GSK","SNY":"사노피","TAK":"다케다","TEVA":"테바","BNTX":"바이오엔텍"}
NOTE={
"LLY":"비만약 젭바운드·당뇨약 마운자로로 세계 최대 제약사가 됐어요.","NVO":"위고비·오젬픽의 회사. 비만약 경쟁에서 릴리와 맞서고 있어요.","MRK":"면역항암제 키트루다가 주력. 특허 만료 대비로 인수에 적극적이에요.","PFE":"시젠 인수로 항암 비중을 키웠어요. 코로나 이후 매출 공백을 메우는 중이에요.","AZN":"항암 파이프라인이 강하고 희귀질환까지 폭넓게 갖고 있어요.","BMY":"옵디보 등 항암 중심. 신경정신 분야로도 넓히는 중이에요.","ABBV":"휴미라 이후 스카이리치·린버크로 면역 분야를 이어가고 있어요.","JNJ":"제약 부문은 면역·항암이 중심이에요.",
"GILD":"HIV 치료제가 캐시카우. 세포치료 항암제로 성장을 노려요.","REGN":"안과약 아일리아와 면역약 듀피젠트(사노피와 공동)로 돈을 벌어요.","AMGN":"오래된 대형 바이오. 비만 신약 후보로 다시 주목받았어요.","VRTX":"낭포성 섬유증 치료제를 사실상 독점. 통증·신장으로 넓히는 중이에요.","BIIB":"다발성경화증·알츠하이머 등 신경계 전문이에요.","ALNY":"RNAi 기술의 선두. 심장질환 약으로 대형 회사로 올라섰어요.","ARGX":"중증근무력증 치료제 비브가트로 빠르게 성장한 면역 전문 회사예요.",
"EXEL":"신장암 약 카보메틱스로 이익을 내는 항암 회사예요.","CORT":"쿠싱증후군 약 코어릭을 팔고 있어요.","MDGL":"지방간염(MASH) 첫 승인약 레즈디프라를 팔고 있어요.","BBIO":"심장 아밀로이드증 약 아트루비 출시 후 희귀질환 신약을 이어가요.","INSM":"폐질환 약 브린수프리 출시로 커진 호흡기 전문 회사예요.","VNDA":"수면·정신과 약을 팔고 있고 피부질환 신약을 신청했어요.","AXSM":"우울증 약 오베리티 등을 파는 신경정신 전문 회사예요.","AQST":"필름형 약 제조 회사. 주사 없는 에피네프린 필름으로 재도전해요.","CRSP":"버텍스와 함께 첫 CRISPR 유전자 치료제 카제비를 승인받았어요.",
"MLYS":"고혈압 신약 한 가지에 집중하는 회사예요.","VKTX":"비만 신약 후보로 인수 후보로 자주 거론돼요.","COGT":"비만세포증 신약 한 가지에 집중해요.","DYN":"근육 질환을 겨냥한 표적 올리고 치료제를 개발해요.","PVLA":"희귀 피부질환용 바르는 라파마이신을 개발해요.","BLTE":"유전성 황반변성 신약에 집중해요.","PRAX":"뇌전증·본태성 떨림 신약 두 개가 동시에 심사 중이에요.","APMD":"수면무호흡증 먹는 약을 개발해요.","CGEM":"다이호와 함께 폐암 표적치료제를 개발해요.","INBX":"희귀 뼈암 항체 신약을 개발해요.","NTLA":"몸 안에서 바로 고치는 CRISPR 치료를 개발해요.","QURE":"유전자 치료로 헌팅턴병에 도전해요.","ATRA":"T세포 치료제로 세 번째 승인 도전 중인 소형사예요.","ANNX":"보체(C1q)를 막는 항체로 신경·안과 질환을 치료하려는 회사예요.","MRNA":"mRNA 백신 회사. 코로나 이후 암 백신 등으로 전환 중이에요."}
from detail import SITE,PART,P
import os
_ep=os.path.join(os.path.dirname(__file__),'..','data','events.json')
EV=json.load(open(_ep,encoding='utf-8'))['events']
_pp=os.path.join(os.path.dirname(__file__),'..','data','prices.json')
PR=json.load(open(_pp,encoding='utf-8')) if os.path.exists(_pp) else {'generated':'','q':{}}
for r in rows:
    q=PR['q'].get(r[0])
    if q and q[1]: r[2]=q[1]
rows.sort(key=lambda r:-r[2])
tick={r[0] for r in rows}
assert all(k in tick for k in list(P)+list(EV)),[k for k in list(P)+list(EV) if k not in tick]
assert all(k in tick for k in EV), [k for k in EV if k not in tick]
data=[r+[KO.get(r[0],""),NOTE.get(r[0],""),EV.get(r[0],[]),SITE.get(r[0],""),PART.get(r[0],""),P.get(r[0],[]),([PR["q"][r[0]][0],PR["q"][r[0]][2]] if r[0] in PR["q"] else [])] for r in rows]
import os
tp=os.path.join(os.path.dirname(__file__),'..','data','trials.json')
TR={};gen_date=''
if os.path.exists(tp):
    T=json.load(open(tp,encoding='utf-8'));gen_date=T.get('generated','')
    for k,v in T['trials'].items():
        TR[k]=[[x['nct'],x['type'],x['primary_completion'] or '',1 if x['estimated'] else 0,(x['title'] or '')[:90],(x['conditions'] or [''])[0][:50],(x['drugs'] or [''])[0][:40] if x['drugs'] else ''] for x in v]
trjs=json.dumps({'d':gen_date,'t':TR},ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
rp=os.path.join(os.path.dirname(__file__),'..','data','results.json')
RS=json.load(open(rp,encoding='utf-8')) if os.path.exists(rp) else {'updated':'','results':[]}
rsjs=json.dumps(RS,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
tpl=open(__import__('os').path.join(__import__('os').path.dirname(__file__),'tpl.html'),encoding='utf-8').read()
js=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
open(__import__('os').path.join(__import__('os').path.dirname(__file__),'index.html'),'w',encoding='utf-8').write(tpl.replace('__DATA__',js).replace('__N__',str(len(rows))).replace('__TRIALS__',trjs).replace('__RESULTS__',rsjs).replace('__PDATE__',PR.get('generated','')))
json.dump(data,open(__import__('os').path.join(__import__('os').path.dirname(__file__),'..','data','companies.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=0)
print(len(rows))
