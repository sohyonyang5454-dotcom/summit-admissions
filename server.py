import os, json, time, urllib.request, urllib.parse, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import lru_cache
CIP = {'Business / Finance':'52','Economics':'45','Computer Science':'11','Engineering':'14','Biology':'26','Neuroscience':'26','Psychology':'42','Nursing':'51','Data Science':'30','Political Science':'45','Studio / Fine Arts':'50','Music Performance':'50','Photography':'50','Culinary Arts':'12','Graphic Design':'50','Film / Media Arts':'50','Dance / Theatre':'50','Music Technology':'50','Hospitality / Food Management':'52'}
# Broad federal program families, not exact major availability.
PREFIX='latest.admissions.'
FIELDS=[PREFIX+'sat_scores.average.overall','id','school.name','school.state',PREFIX+'admission_rate.overall']+[PREFIX+'sat_scores.'+p+'.'+s for p in ('25th_percentile','75th_percentile') for s in ('critical_reading','math')]
cache={}
lock=threading.Lock()
def get_schools(major):
    with lock:
        hit=cache.get(major)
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
            schools.append({'name':row.get('school.name'),'state':row.get('school.state'),'rate':row.get(PREFIX+'admission_rate.overall'),'avg':row.get(PREFIX+'sat_scores.average.overall'),'lo':sat('25th_percentile'),'hi':sat('75th_percentile')})
        if len(rows)<100: break
    if not schools: raise ValueError('No matching federal records')
    result={'schools':schools,'source':'College Scorecard','scope':'broad CIP family, up to 2000 schools; verify exact major'}
    with lock: cache[major]=(time.time(),result)
    return result
class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        u=urllib.parse.urlsplit(self.path)
        if u.path!='/api/colleges': return super().do_GET()
        major=urllib.parse.parse_qs(u.query).get('major',[''])[0]
        if major not in CIP: return self.reply(400,{'error':'Invalid major'})
        try: self.reply(200,get_schools(major))
        except Exception as e:
            print('Scorecard retrieval:',type(e).__name__,flush=True)
            self.reply(503,{'error':'College Scorecard unavailable or demo API limit reached; try later or configure a free API key'})
    def reply(self,status,obj):
        body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','10000'))),Handler).serve_forever()
