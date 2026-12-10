import os, json, time, sqlite3, pathlib, urllib.request, urllib.parse, threading, csv, io, re, zipfile
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import lru_cache
CIP = {"Business / Finance":"52","Accounting":"52","Finance":"52","Marketing":"52","Management":"52","Entrepreneurship":"52","International Business":"52","Business Analytics":"52","Supply Chain Management":"52","Human Resource Management":"52","Real Estate":"52","Actuarial Science":"52","Economics":"45","Political Science":"45","International Relations":"45","Sociology":"45","Anthropology":"45","Public Policy":"44","Criminology":"45","Geography":"45","Urban Studies":"45","Psychology":"42","Computer Science":"11","Artificial Intelligence":"11","Cybersecurity":"11","Software Engineering":"14","Information Systems":"11","Data Science":"30","Statistics":"27","Mathematics":"27","Applied Mathematics":"27","Computational Science":"30","Game Development":"11","Engineering":"14","Mechanical Engineering":"14","Electrical Engineering":"14","Computer Engineering":"14","Civil Engineering":"14","Chemical Engineering":"14","Biomedical Engineering":"14","Aerospace Engineering":"14","Industrial Engineering":"14","Environmental Engineering":"14","Materials Science and Engineering":"14","Robotics Engineering":"14","Nuclear Engineering":"14","Engineering Technology":"15","Biology":"26","Neuroscience":"26","Biochemistry":"26","Molecular Biology":"26","Genetics":"26","Microbiology":"26","Zoology":"26","Ecology":"26","Chemistry":"40","Physics":"40","Astronomy":"40","Geology":"40","Marine Science":"30","Environmental Science":"03","Nursing":"51","Public Health":"51","Health Sciences":"51","Nutrition and Dietetics":"51","Medical Laboratory Science":"51","Pharmaceutical Sciences":"51","Health Administration":"51","Communication Sciences and Disorders":"51","Pre-Medicine (track)":"26","Pre-Dentistry (track)":"26","Pre-Veterinary (track)":"26","Pre-Physical Therapy (track)":"31","Studio / Fine Arts":"50","Photography":"50","Graphic Design":"50","Painting":"50","Sculpture":"50","Illustration":"50","Animation":"50","Industrial Design":"50","Fashion Design":"50","Interior Design":"50","Art History":"50","Digital Arts":"50","Art Education":"13","Music Performance":"50","Music Technology":"50","Music Composition":"50","Music Education":"13","Music Theory":"50","Music Therapy":"51","Music Business":"50","Dance / Theatre":"50","Dance":"50","Acting":"50","Musical Theatre":"50","Film / Media Arts":"50","Film Production":"50","Theatre Design":"50","Sport Management":"31","Exercise Science":"31","Kinesiology":"31","Athletic Training":"51","Sport and Fitness Administration":"31","Physical Education":"13","Sport Coaching":"31","Recreation and Leisure Studies":"31","Sport Communication":"09","Culinary Arts":"12","Baking and Pastry Arts":"12","Hospitality / Food Management":"52","Hotel Management":"52","Restaurant Management":"52","Tourism Management":"52","Food Science":"01","Event Management":"52","Architecture":"04","Landscape Architecture":"04","Urban Planning":"04","Construction Management":"52","Environmental Studies":"03","Natural Resources Management":"03","Sustainability Studies":"30","English":"23","Creative Writing":"23","History":"54","Philosophy":"38","Religious Studies":"38","Classics":"16","Linguistics":"16","Spanish":"16","French":"16","East Asian Languages":"16","Comparative Literature":"16","Liberal Arts":"24","Elementary Education":"13","Secondary Education":"13","Special Education":"13","Early Childhood Education":"13","Educational Studies":"13","Human Development":"19","Family Studies":"19","Journalism":"09","Communication":"09","Public Relations":"09","Advertising":"09","Digital Media":"09","Broadcast Journalism":"09","Legal Studies":"22","Pre-Law (track)":"22","Criminal Justice":"43","Homeland Security":"43","Social Work":"44","Public Administration":"44","Animal Science":"01","Agriculture":"01","Agribusiness":"01","Plant Science":"01","Horticulture":"01","Fisheries and Wildlife":"03","Equine Science":"01","Cognitive Science":"30","Global Studies":"30","Gender Studies":"05","Area Studies":"05","Aviation":"49","Forensic Science":"43","Library Science":"25","Military Science":"28","Theology":"39"}
# Broad federal program families, not exact major availability.
PREFIX='latest.admissions.'
FIELDS=[PREFIX+'sat_scores.average.overall','id','school.name','school.state',PREFIX+'admission_rate.overall']+[PREFIX+'sat_scores.'+p+'.'+s for p in ('25th_percentile','75th_percentile') for s in ('critical_reading','math')]
BASE=pathlib.Path(__file__).resolve().parent
DB=BASE/'summivia-cache.sqlite'
def db():
    return sqlite3.connect(DB, timeout=10)
def init_db():
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS cases (url TEXT PRIMARY KEY, year INTEGER, major TEXT, source TEXT, payload TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS snapshots (key TEXT PRIMARY KEY, fetched REAL, payload TEXT)")
        for x in json.loads((BASE/'cases.json').read_text(encoding='utf-8')):
            con.execute("INSERT OR REPLACE INTO cases VALUES (?,?,?,?,?)",(x['url'],x['year'],x['major'],x['source'],json.dumps(x,ensure_ascii=False)))
def snapshot(key, loader):
    with db() as con:
        row=con.execute("SELECT fetched,payload FROM snapshots WHERE key=?",(key,)).fetchone()
    if row and time.time()-row[0]<86400:
        return dict(json.loads(row[1]),cache_status='cached',retrieved_at=row[0])
    try:
        value=loader()
        now=time.time()
        with db() as con:
            con.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?)",(key,now,json.dumps(value)))
        return dict(value,cache_status='fresh',retrieved_at=now)
    except Exception:
        if row: return dict(json.loads(row[1]),cache_status='stale',retrieved_at=row[0])
        raise
init_db()
cache={}
lock=threading.Lock()
def get_schools(major):
    with lock:
        hit=cache.get(CIP[major])
        if hit and time.time()-hit[0]<3600: return hit[1]
    params={'api_key':os.environ.get('SCORECARD_API_KEY','DEMO_KEY'),'school.degrees_awarded.predominant':'3','latest.programs.cip_2_digit.'+CIP[major]:'1','fields':','.join(FIELDS),'per_page':100,'sort':'latest.admissions.admission_rate.overall:asc'}
    endpoint='https://api.data.gov/ed/collegescorecard/v1/schools'
    schools=[]
    for page in range(20):
        params['page']=page
        req=urllib.request.Request(endpoint+'?'+urllib.parse.urlencode(params),headers={'User-Agent':'SummitAdmissions/1.1','Accept':'application/json'})
        with urllib.request.urlopen(req,timeout=12) as response: data=json.load(response)
        rows=data.get('results',[])
        for row in rows:
            def sat(p):
                a=row.get(PREFIX+'sat_scores.'+p+'.critical_reading');b=row.get(PREFIX+'sat_scores.'+p+'.math')
                return a+b if isinstance(a,(int,float)) and isinstance(b,(int,float)) else None
            schools.append({'id':row.get('id'),'name':row.get('school.name'),'state':row.get('school.state'),'rate':row.get(PREFIX+'admission_rate.overall'),'avg':row.get(PREFIX+'sat_scores.average.overall'),'lo':sat('25th_percentile'),'hi':sat('75th_percentile')})
        if len(rows)<100: break
    if not schools: raise ValueError('No matching federal records')
    result={'schools':schools,'source':'College Scorecard','scope':'broad CIP family, up to 2000 schools; verify exact major'}
    with lock: cache[CIP[major]]=(time.time(),result)
    return result
CIP_SOURCE='https://nces.ed.gov/ipeds/cipcode/Files/CIPCode2020.csv'
@lru_cache(maxsize=1)
def official_catalog():
    with urllib.request.urlopen(urllib.request.Request(CIP_SOURCE,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as response:
        raw=response.read()
    try: content=raw.decode('utf-8-sig')
    except UnicodeDecodeError: content=raw.decode('cp1252')
    output={}
    for row in csv.DictReader(io.StringIO(content)):
        fields={re.sub(r'[^a-z0-9]','',k.lower()):v for k,v in row.items() if k}
        code=(fields.get('cipcode') or '').strip().strip("'").strip('"')
        title=(fields.get('ciptitle') or fields.get('title') or '').strip()
        if re.fullmatch(r'\d{2}(?:\.\d{2}(?:\d{2})?)?',code) and title:
            action=(fields.get('action') or '').lower()
            if 'deleted' not in action: output[code]={'code':code,'title':title}
    if sum(len(k)==7 for k in output)<1000: raise ValueError('Incomplete CIP source')
    return sorted(output.values(),key=lambda x:x['code'])
IPEDS_BASE='https://nces.ed.gov/ipeds/datacenter/data/'
@lru_cache(maxsize=4)
def ipeds_admissions(year):
    if year not in (2024,2025): raise ValueError('Invalid year')
    name='ADM'+str(year)
    source=IPEDS_BASE+name+'.zip'
    with urllib.request.urlopen(urllib.request.Request(source,headers={'User-Agent':'SummitAdmissions/2.0'}),timeout=25) as response:
        raw=response.read(30_000_001)
    if len(raw)>30_000_000: raise ValueError('Archive too large')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        path=next(p for p in z.namelist() if p.lower().endswith('.csv') and 'adm' in p.lower())
        data=z.read(path).decode('utf-8-sig',errors='replace')
    def num(row,k):
        try:
            v=int(float(row.get(k,'')))
            return v if v>=0 else None
        except (TypeError,ValueError): return None
    output={}
    for row in csv.DictReader(io.StringIO(data)):
        row={k.upper():v for k,v in row.items() if k}
        uid=num(row,'UNITID')
        if not uid: continue
        apps,adm,enr=[num(row,k) for k in ('APPLCN','ADMSSN','ENRLT')]
        output[str(uid)]={'applications':apps,'admitted':adm,'enrolled':enr,'rate':adm/apps if apps and adm is not None else None,'sat_reading':[num(row,k) for k in ('SATVR25','SATVR50','SATVR75')],'sat_math':[num(row,k) for k in ('SATMT25','SATMT50','SATMT75')],'sat_submit_percent':num(row,'SAT_PCT'),'act_submit_percent':num(row,'ACT_PCT')}
    if len(output)<500: raise ValueError('Incomplete federal file')
    return {'year':year,'source':source,'institutions':output,'scope':'Institution-wide first-time undergraduate admissions, not major-specific; SAT sections are not composite percentiles.'}
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(BASE),**kwargs)
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
        super().end_headers()
    def do_HEAD(self):
        if urllib.parse.urlsplit(self.path).path not in ('/','/index.html','/beta.js','/summivia-brand.svg'):
            self.send_error(404)
            return
        return super().do_HEAD()
    def do_GET(self):
        u=urllib.parse.urlsplit(self.path)
        if u.path=='/api/status':
            with db() as con:
                count=con.execute("SELECT count(*) FROM cases").fetchone()[0]
                snapshots=[{'dataset':k,'retrieved_at':t} for k,t in con.execute("SELECT key,fetched FROM snapshots")]
            return self.reply(200,{'status':'ok','scorecard_key_configured':bool(os.environ.get('SCORECARD_API_KEY') and os.environ.get('SCORECARD_API_KEY')!='DEMO_KEY'),'cases':count,'snapshots':snapshots,'storage':'SQLite on ephemeral disk; case seed restored from versioned JSON'})
        if u.path=='/api/cases':
            q=urllib.parse.parse_qs(u.query)
            with db() as con:
                rows=[json.loads(x[0]) for x in con.execute("SELECT payload FROM cases ORDER BY year DESC,url")]
            for key in ('year','major','source'):
                if q.get(key): rows=[x for x in rows if str(x.get(key,''))==q[key][0]]
            return self.reply(200,{'cases':rows,'count':len(rows),'scope':'self-reported, not representative or independently verified'})
        if u.path=='/api/admissions-history':
            try:
                year=int(urllib.parse.parse_qs(u.query).get('year',['2024'])[0])
                return self.reply(200,snapshot('ipeds:'+str(year),lambda:ipeds_admissions(year)))
            except Exception as e:
                print('IPEDS history:',type(e).__name__,flush=True)
                return self.reply(503,{'error':'Official year file unavailable; no synthetic values used'})
        if u.path=='/api/cip':
            try: return self.reply(200,snapshot('cip2020',lambda:{'source':CIP_SOURCE,'programs':official_catalog()}))
            except Exception as e: return self.reply(503,{'error':'Official NCES catalog unavailable'})
        if u.path!='/api/colleges':
            if u.path not in ('/','/index.html','/beta.js','/summivia-brand.svg'):
                return self.send_error(404)
            return super().do_GET()
        major=urllib.parse.parse_qs(u.query).get('major',[''])[0]
        if major not in CIP:
            if re.fullmatch(r'CIP:\d{2}\.\d{4}',major):
                family=major[4:6]
                if family not in set(CIP.values()): return self.reply(400,{'error':'Invalid CIP family'})
                CIP[major]=family
            else: return self.reply(400,{'error':'Invalid major'})
        try: self.reply(200,snapshot('scorecard:'+CIP[major],lambda:get_schools(major)))
        except Exception as e:
            print('Scorecard retrieval:',type(e).__name__,flush=True)
            self.reply(503,{'error':'College Scorecard unavailable or demo API limit reached; try later or configure a free API key'})
    def reply(self,status,obj):
        body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','10000'))),Handler).serve_forever()
