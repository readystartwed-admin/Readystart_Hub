import faulthandler,sys,os
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'app.py'),encoding='utf-8').read()
src=src.replace("w=HubWindow(","import hub.brain_gl as B\nB.available()\nif os.environ.get('HARD'): B.SOFT=False\nw=HubWindow(",1)
exec(src)
import pathlib,random
R='/tmp/hang17c'
names=[f'cat{i:02d}' for i in range(17)]
cnt=[10942,7,140,130,731,35,0,0,12,4,2,4,35,7,5,2,11]
if not os.path.exists(R):
    rnd=random.Random(1)
    for n,c in zip(names,cnt):
        b=pathlib.Path(R,n);b.mkdir(parents=True);ds=[b]
        for i in range(max(0,c*3100//12067)):
            x=rnd.choice([d for d in ds if len(d.parts)<8][-400:])/f'd{i}';x.mkdir();ds.append(x)
        for i in range(c): (rnd.choice(ds)/f'f{i%3000}.{rnd.choice(["pdf","xlsx","dwg","pptx"])}').touch()
s.setValue('dashboard/folder_roots',[R]);s.sync()
from hub import foldermap as F
t=time.time();
import hub.brain_gl as B
B.available()
if os.environ.get('HARD'): B.SOFT=False
w.go('dashboard')
while F.store().data is None and time.time()-t<40: pump(.1)
print('load',round(time.time()-t,1),F.store().data and len(F.store().data.nodes),flush=True);pump(1)
import psutil,gc,tracemalloc
G=w.dash.sections['brain'].guide;g=G.map
P=psutil.Process();mem=lambda: getattr(P.memory_info(),'private',P.memory_info().rss);n=[0]
import hub.brain_gl as B
o=B.GLView.paintGL if B.QOpenGLWidget else None
cnt=[0]
if g._gl is not None:
    oo=type(g).paint_gl_frame
    def pf(self,*z): cnt[0]+=1; return oo(self,*z)
    type(g).paint_gl_frame=pf
print('gl',g._gl is not None,'spin',g._spinning(),flush=True)

def meas(tag,t=5):
    m=mem();c=cnt[0];ob=len(gc.get_objects());cp=time.process_time();pump(t)
    print('%-14s rss%+.1fMB frames %d objs%+d cpu %.2f'%(tag,(mem()-m)/1e6,cnt[0]-c,len(gc.get_objects())-ob,(time.process_time()-cp)/t),flush=True)
print('py',sys.version[:7],'links',len(g.data.links),'soft',B.SOFT,'gl',g._gl is not None,'plat',a.platformName(),flush=True)
if g._gl is None: os._exit(3)
w.activateWindow();pump(4)
V=B.GLView;M=type(g)
SAVE={(V,'draw_scene'):V.draw_scene,(M,'_paint_overlay'):M._paint_overlay,(M,'_paint_backdrop'):M._paint_backdrop,(M,'_paint_curves'):M._paint_curves,(V,'paintGL'):V.paintGL}
def only(tag,*off,t=15):
    for (c,n),f in SAVE.items(): setattr(c,n,f)
    for c,n in off: setattr(c,n,lambda *a,**k: None)
    pump(2);meas(tag,t)
D,O,K,U,G_=list(SAVE)
only('full',t=40)
only('no scene',D);only('no overlay',O);only('no backdrop',K);only('no curves',U);only('scene only',O,K);only('empty painter',D,O,K);only('empty paintGL',G_)
box=w.dash.sections['mail'];box._set_hidden(True);only('blur')
g._timer.stop();only('timer off');g._timer.start()
only('full again')
os._exit(0)
