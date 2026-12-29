import os,sys,json,time,subprocess,urllib.request as U,urllib.error,tempfile,threading,stat
os.makedirs('tmp',exist_ok=True);D=tempfile.mkdtemp(dir='tmp');os.environ.update(BUDGET_DATA=D,BUDGET_PIN='482913');sys.path.insert(0,'..');sys.dont_write_bytecode=True;import server as s
def ok(n,c,x=''): print('ok  ' if c else 'FAIL',n,x)
A=s.Lock();T=[1e6];s.time=type('t',(),{'time':staticmethod(lambda:T[0]),'sleep':time.sleep})
raw=open(D+'/auth.json').read();ok('PIN stored only as hash, private file','482913' not in raw and stat.S_IMODE(os.stat(D+'/auth.json').st_mode)==0o600)
r=[A.check('000000','a')[1] for _ in range(5)];ok('5 tries then wait',r==[0,0,0,0,30],r)
ok('right PIN refused while waiting',A.check('482913','a')==(False,30));ok('other visitor not blocked',A.check('482913','b')==(True,0))
w=[]
for _ in range(7): T[0]+=901;w.append(A.check('1111','a')[1])
ok('waits grow to 15 min',w==[60,120,240,480,900,900,900],w);T[0]+=901;ok('right PIN works after wait',A.check('482913','a')==(True,0))
for k in range(200): A.check('9999','v%d'%k)
ok('daily cap across all visitors',len(A.all_wrong)==100 and A.check('482913','fresh')[1]==int(A.all_wrong[0]+86400-T[0])+1,A.check('482913','fresh'));T[0]+=86401;ok('cap clears after a day',A.check('482913','fresh')==(True,0))
t=A.add_device(False);k=A.add_device(True);T[0]+=13*3600;ok('short session ends, kept one stays',not A.knows(t) and A.knows(k));T[0]+=91*86400;ok('kept one ends at 90 days',not A.knows(k))
k=A.add_device(True);ok('unlock survives restart',s.Lock().knows(k));A.set_pin('1234');ok('PIN change locks devices',not A.knows(k) and A.check('1234','z')[0])
ok('bad PINs refused',not any(A.good(x) for x in['123','1'*13,'12a4','',None,1234,'１２３４']))
# over HTTP
def srv(port,**e):
    d=tempfile.mkdtemp(dir='tmp');env={k:v for k,v in os.environ.items() if not k.startswith('BUDGET')};env.update(BUDGET_DATA=d,BUDGET_PORT=str(port),BUDGET_HOST='127.0.0.1',**e);return subprocess.Popen([sys.executable,'../server.py'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
def q(port,p,m='GET',d=None,h={}):
    r=U.Request('http://127.0.0.1:%d%s'%(port,p),method=m,data=None if d is None else json.dumps(d).encode(),headers={'Content-Type':'application/json',**h})
    try: x=U.urlopen(r)
    except urllib.error.HTTPError as e: x=e
    return x.status,x.read().decode(),x.headers
P=[srv(18131,BUDGET_PIN='482913'),srv(18132,BUDGET_PASSWORD='pw'),srv(18133,BUDGET_NO_PASSWORD='1'),srv(18134),srv(18135,BUDGET_PIN='12')];
def up(port):
    try: return U.urlopen('http://127.0.0.1:%d/health'%port).status==200
    except OSError: return False
for _ in range(300):
    if all(up(p) for p in (18131,18132,18133)) and P[3].poll() is not None and P[4].poll() is not None: break
    time.sleep(.1)
ok('will not start open by accident, or with a bad PIN',P[3].poll() is not None and P[4].poll() is not None)
B={'rev':0,'data':{'items':[],'pays':[]}}
ok('locked: no data in, out',[q(18131,p,m,d)[0] for p,m,d in[('/api/budget','GET',None),('/api/mortgage','GET',None),('/api/rev','GET',None),('/api/lock','GET',None),('/api/budget','PUT',B),('/api/pin','POST',{'new':'1111'}),('/api/logout','POST',{'x':1})]]==[401]*7)
c,b,h=q(18131,'/');ok('page shows only the pad',c==401 and 'Enter your PIN' in b and 'function calc' not in b and not h['WWW-Authenticate']);ok('health open',q(18131,'/health')[0]==200)
c,b,h=q(18131,'/api/login','POST',{'pin':'482913','keep':True},{'X-Forwarded-Proto':'https'});ck=h['Set-Cookie'];ok('cookie flags',c==200 and all(x in ck for x in('HttpOnly','SameSite=Lax','Secure','Max-Age=7776000')))
C={'Cookie':ck.split(';')[0]};ok('unlocked',q(18131,'/api/budget',h=C)[0]==200 and q(18131,'/api/budget','PUT',B,C)[0]==200)
ok('must keep a PIN here',q(18131,'/api/pin','POST',{'current':'482913','new':None},C)[0]==403);ok('change needs current PIN',q(18131,'/api/pin','POST',{'current':'000000','new':'555555'},C)[0]==403)
ok('fake or odd cookies refused',[q(18131,'/api/budget',h={'Cookie':x})[0] for x in(ck.split('=')[0]+'=zzz','a=b;;=;','budget_=')]==[401]*3)
q(18131,'/api/logout','POST',{'x':1},C);ok('lock now works',q(18131,'/api/budget',h=C)[0]==401)
R=[];L=[threading.Thread(target=lambda:R.append(q(18131,'/api/login','POST',{'pin':'111111'})[0])) for _ in range(30)];[x.start() for x in L];[x.join() for x in L];ok('30 guesses at once: only a few checked',R.count(403)<=5,{x:R.count(x) for x in set(R)})
import base64;ok('password mode unchanged',q(18132,'/api/budget')[0]==401 and q(18132,'/')[2]['WWW-Authenticate'] and q(18132,'/api/budget',h={'Authorization':'Basic '+base64.b64encode(b'x:pw').decode()})[0]==200)
ok('open mode unchanged',q(18133,'/api/budget')[0]==200)
[p.kill() for p in P]
import shutil,glob;[shutil.rmtree(x) for x in glob.glob('tmp/tmp*') if os.path.isdir(x)]
