import sys,os,time,json,datetime as dt,cProfile,pstats,threading
from types import SimpleNamespace
os.environ.setdefault('HOME','/tmp/home');os.environ['XDG_CONFIG_HOME']=os.environ.get('CFG','/tmp/home/.config')
os.environ['NEXUS_FAKE_RECENT']='견적서.xlsx,브래킷 도면.dwg,회의록.docx,시험성적서.pdf,하우징.step,구매목록.xlsx'
SRC=os.environ.get('SRC','/home/user/readystart_hub')
sys.path.insert(0,SRC);os.chdir(SRC)
from PySide6.QtCore import *
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from hub.office import init_before_app
init_before_app()
a=QApplication([]);a.setStyle('Fusion')
fs_=[f for f in QFontDatabase.families() if 'Noto Sans KR' in f or 'CJK KR' in f or 'Nanum' in f]
a.setFont(QFont(fs_[0] if fs_ else 'Sans',9))
if 'inactive' not in sys.argv: QApplication.applicationState=staticmethod(lambda: Qt.ApplicationActive)
from app import theme
dark='dark' in sys.argv; theme.apply(a,dark)
s=QSettings('WorkManager','NexusHub');s.setValue('theme','dark' if dark else 'light')
s.setValue('hub/onboard','1');s.setValue('dashboard/lang','ko')
s.setValue('dashboard/folder_roots',['/tmp/hang17c'])
now=time.time();d=dt.date.today()
s.setValue('dashboard/todos',json.dumps([{'text':t,'done':i==3,'ts':now-i,**({'due':(d+dt.timedelta(days=i*2-2)).isoformat()} if i>2 else {})} for i,t in enumerate(['견적서 회신','금형 샘플 확인','도면 검토','주간 보고','시험 성적서 정리','ACME 회의 자료','염수테스트 결과 정리'])]))
s.sync()
from hub.window import ONBOARD_KEY,HubWindow,Model
s.setValue(ONBOARD_KEY,'1')
class Fake:
    def __getattr__(self,n): return lambda *a,**k: [] if n.startswith(('list','users','pending')) else None
    def can_use(self,*a): return True
    def count(self): return 1
m=Model();m.refresh(online=False)
u=SimpleNamespace(id='u1',username='tester',display='tester',role='user',is_admin=False,status='active',email='',phone='',dept='')
from hub.mailbox import Mailbox,Mail
Mailbox.connected=lambda self:True
Mailbox.fetch=lambda self,*a:None
Mailbox.address='me@example.com'
from hub import gcal
w=HubWindow(u,Fake(),m);w.resize(1820,860);w.show()
b=w.dash.sections['mail'].box
b.mails=[Mail(str(i),n,t,now-3600*(i+1)**2,i>2,'x@example.com') for i,(n,t) in enumerate([('협력사 김과장','[견적] 브래킷 견적 요청드립니다'),('품질팀','시험 성적서 송부'),('GitHub','[Hub] Release 2.9.23'),('구매팀','금형 샘플 입고 일정'),('Google Calendar','초대: 주간 회의'),('ACME','Drawing review'),('회계팀','12월 정산 안내'),('Naver','보안 알림')])];b.unread=3
gcal.GCal.connected=lambda s:True
gcal.GCal.fetch=lambda s,*a:None
gc=w.dash.gcal
gc.events=[gcal.Event(**{k:v for k,v in dict(uid=str(i),title=t,start=(d+dt.timedelta(days=o)).isoformat(),end=(d+dt.timedelta(days=o+n)).isoformat(),key=str(i),color=c).items() if k in gcal.Event.__dataclass_fields__}) for i,(t,o,n,c) in enumerate([('염수테스트 진행',-6,5,'#d50000'),('주간 회의',0,0,'#33b679'),('금형 샘플 입고',1,2,'#f6bf26'),('특성 실험',4,3,'#7986cb')])] if hasattr(gcal,'Event') else []
def pump(t):
    e=time.perf_counter()+t
    while time.perf_counter()<e: a.processEvents(QEventLoop.AllEvents,5);time.sleep(.0005)

pump(3);print('design page',w.design is not None,flush=True)
w.design_btn.click();pump(25)
d=w.design;print('page',w.page,'ready',d.ready,'cur',d.lay.currentWidget() is d.box,'holder',d.box.size().toTuple(),'checked',w.design_btn.isChecked(),flush=True)
d.web.runJavaScript("document.readyState+' | '+document.title+' | '+location.host+' | '+innerWidth+'x'+innerHeight",lambda r:print('js',r,flush=True));pump(3)
w.go('dashboard');pump(2);w.go('designlink');pump(2);print('again loaded',d.loaded,w.page,flush=True)
sc=a.primaryScreen().grabWindow(0).toImage();r=d.box.mapToGlobal(QPoint(0,0));c={sc.pixel(r.x()+x,r.y()+y) for x in range(20,d.box.width()-20,40) for y in range(20,d.box.height()-20,30)};print('colours',len(c),flush=True)
from hub.office import log_path
print(open(log_path(),encoding='utf-8').read()[-1500:],flush=True)
from hub.watchdog import proc_mem_mb,sys_mem
print('mem',proc_mem_mb(),sys_mem(),flush=True)
os._exit(0)
