import os,pathlib
APP_URL=pathlib.Path(os.environ.get("APP", pathlib.Path(__file__).resolve().parent.parent/"index.html")).resolve().as_uri()
OUT=os.environ.get("OUT","/tmp")
from playwright.sync_api import sync_playwright
import json,sys
issues=[]
def bad(m): issues.append(m); print('ISSUE:',m)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get("CHROME") or None)
    ctx=b.new_context(viewport={'width':375,'height':667},has_touch=True,is_mobile=True,device_scale_factor=1)
    pg=ctx.new_page()
    errs=[];pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.route('**/fonts.g*/**',lambda r:r.abort())
    pg.goto(APP_URL);pg.wait_for_timeout(500)
    # ---------- 1. figures ----------
    r=pg.evaluate("""()=>{const out=[];for(const ex of EXS){const svg=document.createElementNS(NS,'svg');document.body.appendChild(svg);const f=buildFig(svg,ex);
      for(const t of [0,.5,1]){f(t);for(const el of svg.querySelectorAll('*'))for(const a of ['x1','y1','x2','y2','cx','cy','transform','x','y'])
        {const v=el.getAttribute(a);if(v&&/NaN|undefined/.test(v))out.push(ex.id+' '+el.tagName+' '+a+'='+v)}}
      const A=Object.assign({},ex.base,ex.a),B=Object.assign({},ex.base,ex.a,ex.b);
      for(const k of ['h','sh','hip','kn','an','el','wr'])if(!A[k])out.push(ex.id+' missing joint '+k);
      for(const k in B)if(!(k in A))out.push(ex.id+' end-only joint '+k+' (ignored)');
      for(const P of [A,B])for(const k in P){const [x,y]=P[k];if(x<-5||x>205||y<-5||y>160)out.push(ex.id+' joint '+k+' off-canvas '+x+','+y)}
      svg.remove()}return out}""")
    for m in r: bad('figure: '+m)
    # ---------- 2. data integrity ----------
    r=pg.evaluate("""()=>{const out=[];const ids=new Set(EXS.map(e=>e.id));if(ids.size!==EXS.length)out.push('duplicate exercise ids');
      for(const t of TEMPLATES)for(const i of t.ex)if(!ids.has(i))out.push('template '+t.id+' bad id '+i);
      for(const k in PROGS)for(const i of PROGS[k][1])if(!ids.has(i))out.push('program '+k+' bad id '+i);
      for(const k in MG)if(!ids.has(k))out.push('MG bad id '+k);
      for(const e of EXS){if(e.kind!=='cardio'&&!MG[e.id])out.push('no muscle group: '+e.id);if(e.kind!=='cardio'&&(!e.range||e.range[0]>e.range[1]))out.push('bad range '+e.id);
        if(!e.steps||e.steps.length<2)out.push('few steps '+e.id);if(e.kind!=='cardio'&&alts(e.id).length<2)out.push('few swaps '+e.id+' ('+alts(e.id).map(x=>x.id)+')');
        if(!CATS.includes(e.cat))out.push('bad cat '+e.id)}
      return out}""")
    for m in r: bad('data: '+m)
    # ---------- 3. logic unit tests ----------
    r=pg.evaluate("""()=>{const out=[];const T=(c,m)=>{if(!c)out.push(m)};
      const S=(kg,reps,n=3)=>Array.from({length:n},()=>({kg:String(kg),reps:String(reps)}));
      let p=progress('db-bench',null,S(20,8),'medium');T(p.kg===20&&p.reps===9&&p.sets===3,'first medium '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:12,sets:3},S(20,12),'medium');T(p.kg===22.5&&p.reps===8,'top of range medium should add weight '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:9,sets:3},S(20,9),'easy');T(p.reps===11&&p.kg===20,'easy +2 '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:11,sets:3,easy:1},S(20,11),'easy');T(p.kg===22.5,'easy twice adds weight '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:10,sets:3},S(20,10),'hard');T(p.kg===20&&p.reps===10,'hard once repeat '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:10,sets:3,hard:1},S(20,10),'hard');T(p.kg<20,'hard twice deload '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:10,sets:3},S(20,5),'hard');T(p.kg<20,'below range deload '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:10,sets:3},S(20,7),'medium');T(p.reps===10&&p.kg===20,'missed reps repeat '+JSON.stringify(p));
      p=progress('assist-pullup',{kg:30,reps:10,sets:3},S(30,10),'medium');T(p.kg===25,'assist goes down '+JSON.stringify(p));
      p=progress('assist-pullup',{kg:30,reps:8,sets:3,hard:1},S(30,8),'hard');T(p.kg===35,'assist deload adds help '+JSON.stringify(p));
      p=progress('push-up',{kg:0,reps:20,sets:3},S(0,20),'easy');T(p.sets===4,'bw adds set '+JSON.stringify(p));
      p=progress('plank',{kg:0,reps:30,sets:3},S(0,30),'medium');T(p.reps===35,'plank +5s '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:10,sets:3},S(20,10,4),'medium');T(p.sets===4,'extra set adopted');
      p=progress('db-bench',{kg:20,reps:10,sets:3},[{kg:'20',reps:'10'},{kg:'',reps:''},{kg:'20',reps:''}],'medium');T(p.kg===20,'partial sets ok '+JSON.stringify(p));
      p=progress('db-bench',{kg:20,reps:10,sets:3},[{kg:'20',reps:'10'},{kg:'15',reps:'12'}],'medium');T(p.kg===20,'mixed weights uses top');
      let c=progressCardio('bike',null,{mins:'20',level:'5'},'easy');T(c.level===6&&c.mins===20,'cardio easy '+JSON.stringify(c));
      c=progressCardio('treadmill',null,{mins:'20',level:''},'easy');T(c.mins===25,'cardio easy no level');
      c=progressCardio('bike',{mins:20,level:5,hard:1},{mins:'20',level:'5'},'hard');T(c.level===4,'cardio hard twice');
      let pc=plateCalc(100,20);T(JSON.stringify(pc.out)==='[25,15]','plates 100 '+JSON.stringify(pc));
      pc=plateCalc(61,20);T(pc.left>0,'plates leftover');T(plateCalc(10,20)===null,'below bar null');
      pc=plateCalc(102.5,20);T(JSON.stringify(pc.out)==='[25,15,1.25]','plates 102.5 '+JSON.stringify(pc.out));
      let w=warmups('bb-squat',100);T(w.length>=3&&w.every(x=>x.kg<100),'warmups '+JSON.stringify(w));T(warmups('assist-pullup',30).length===0,'no warmup assist');
      T(warmups('lateral',5).length===0,'no warmup tiny');
      state.prs={};let pr=checkPR('db-bench',S(20,10));T(pr&&!pr.msg,'first log no PR msg');state.prs['db-bench']=pr.next;
      pr=checkPR('db-bench',S(22.5,8));T(pr&&pr.msg,'heavier PR');pr=checkPR('db-bench',S(15,5));T(!pr.msg&&pr.next.e1>=state.prs['db-bench'].e1,'no regress');state.prs={};
      T(lvl(0).L===1&&lvl(200).L===2,'levels');T(compare(1300).what==='cars','compare');
      const g=state.profile;state.profile={goal:'strength'};T(cfg('bb-squat').range[0]<5,'strength range '+cfg('bb-squat').range);T(cfg('lateral').range[0]===10,'strength iso unchanged');
      state.profile={goal:'lean'};T(cfg('lateral').range[0]===12,'lean range');T(cfg('plank').range[0]===20,'lean secs unchanged');state.profile=g;
      for(const d of [[1,3],[1,3,5],[1,2,4,5],[1,2,3,4,5],[0,1,2,3,4,5,6]])for(const exp of ['new','some','pro'])for(const goal of ['muscle','lean','strength','fit']){const pr=programFor({days:d,exp,goal});
        for(const r of pr){if(!r.ex.length)out.push('empty program');for(const i of r.ex)if(!EXS.find(e=>e.id===i))out.push('program bad id '+i)}}
      return out}""")
    for m in r: bad('logic: '+m)
    # ---------- 4. onboarding ----------
    def S(): return pg.evaluate("window.scrollY")
    def SP(): return pg.evaluate("document.querySelector('#sheetPanel').scrollTop")
    pg.fill('[data-in=obname]','Alex');pg.tap('[data-a=obNext]');pg.tap('[data-a=obSet][data-v=muscle]');pg.tap('[data-a=obNext]');pg.tap('[data-a=obNext]')
    pg.tap('[data-a=obNext]');pg.wait_for_timeout(100);pg.tap('[data-a=obNext]');pg.wait_for_timeout(300)
    if pg.locator('#ob:not(.hidden)').count(): bad('onboarding did not close')
    def overflow(name):
        w=pg.evaluate("[document.documentElement.scrollWidth,document.documentElement.clientWidth]")
        if w[0]>w[1]+1: bad(f'horizontal overflow on {name}: {w}')
        o=pg.evaluate("(()=>{const P=document.querySelector('#sheetPanel');return P&&!document.querySelector('#sheet').classList.contains('hidden')?[P.scrollWidth,P.clientWidth]:null})()")
        if o and o[0]>o[1]+1: bad(f'sheet horizontal overflow on {name}: {o}')
    overflow('today')
    for v in ['lib','hist','set','today']:
        pg.tap(f'[data-a=tab][data-v={v}]');pg.wait_for_timeout(150);overflow(v)
    # ---------- 5. every exercise detail + log in a custom workout ----------
    ids=pg.evaluate("EXS.map(e=>e.id)")
    pg.tap('[data-a=tab][data-v=lib]')
    for i in ids:
        pg.evaluate(f"draft=null;openSheet(sEx,'{i}')");pg.wait_for_timeout(30);overflow('detail '+i)
    pg.evaluate("closeSheet()")
    pg.tap('[data-a=tab][data-v=today]');pg.evaluate("ACT.start({t:'custom'})");pg.wait_for_timeout(200)
    for i in ids:
        pg.evaluate(f"if(!state.active.exIds.includes('{i}'))state.active.exIds.push('{i}');openSheet(sLog,'{i}')");pg.wait_for_timeout(20)
        overflow('log '+i)
        kind=pg.evaluate(f"getEx('{i}').kind")
        if kind=='cardio':
            pg.fill('[data-in=cmins]','20');pg.fill('[data-in=clevel]','4')
        else:
            n=pg.locator('input[data-in=reps]').count()
            for k in range(n):
                pg.fill(f'input[data-in=kg][data-i="{k}"]','' if kind=='bw' else '20');pg.fill(f'input[data-in=reps][data-i="{k}"]','10')
        pg.tap('[data-r=medium]');pg.tap('[data-a=saveLog]');pg.wait_for_timeout(80)
        if not pg.locator('#sheetPanel .result').count(): bad('save failed for '+i+' '+pg.inner_text('#sheetPanel .notice') if pg.locator('#sheetPanel .notice').count() else 'save failed '+i)
    pg.evaluate("closeSheet()");overflow('big workout')
    # scroll jump checks on workout page
    pg.evaluate("window.scrollTo(0,1200)");a=S();pg.tap('.wo-item >> nth=10');pg.wait_for_timeout(150);pg.tap('#sheetPanel .x');pg.wait_for_timeout(150)
    if abs(S()-a)>2: bad(f'page jump open/close log {a}->{S()}')
    pg.evaluate("window.scrollTo(0,99999)");a=S();pg.tap('[data-a=saveRoutine]');pg.wait_for_timeout(150)
    if abs(S()-a)>2: bad(f'page jump save routine {a}->{S()}')
    pg.tap('[data-a=finish]');pg.wait_for_timeout(600)
    if not pg.locator('.sum-hero').count(): bad('summary not shown')
    overflow('summary');pg.tap('#sheetPanel [data-a=copySum]');pg.wait_for_timeout(200)
    copied=pg.locator('#sheetPanel [data-a=copySum]').inner_text()
    if 'Copied' not in copied: bad('copy summary gave no feedback (clipboard blocked?) -> '+copied)
    pg.evaluate("closeSheet()")
    # ---------- 6. check-in, swap, light day ----------
    pg.tap('.hero [data-a=start]');pg.tap('[data-a=chk][data-v=tired]');pg.tap('[data-a=chkSore][data-v=Legs]');pg.tap('[data-a=chk][data-v="30"]');pg.tap('[data-a=go]:not([data-g])');pg.wait_for_timeout(200)
    n=pg.locator('.wo-item').count()
    if n>4: bad(f'30 min check-in left {n} exercises')
    pg.tap('.wo-item >> nth=0');t1=pg.inner_text('#sheetPanel .target .big')
    pg.tap('[data-a=swap]');pg.wait_for_timeout(100)
    if pg.locator('[data-a=doSwap]').count()<2: bad('swap offers <2 options')
    pg.tap('[data-a=doSwap] >> nth=0');pg.wait_for_timeout(100)
    pg.evaluate("closeSheet()")
    # remove exercise from workout exists?
    k=pg.locator('.wo-item').count();pg.tap('.wo-item >> nth=0');pg.tap('[data-a=removeEx]');pg.tap('[data-a=removeEx]');pg.wait_for_timeout(150)
    if pg.locator('.wo-item').count()!=k-1: bad('remove exercise failed')
    pg.tap('[data-a=discard]');pg.tap('[data-a=discard]');pg.wait_for_timeout(100)
    if pg.evaluate("!!state.active"): bad('discard failed')
    # ---------- 7. settings ----------
    pg.tap('[data-a=tab][data-v=set]');pg.evaluate("window.scrollTo(0,500)");a=S()
    pg.evaluate("document.querySelector('[data-a=day][data-n=\"2\"]').click()");pg.wait_for_timeout(100)
    if abs(S()-a)>2: bad(f'settings day chip jump {a}->{S()}')
    pg.tap('[data-a=export]');pg.wait_for_timeout(200)
    if 'Copied' not in pg.inner_text('[data-a=export]'): bad('backup copy gave no feedback')
    bk=pg.evaluate("JSON.stringify({app:'gymcoach',v:1,state,sessions})")
    pg.tap('[data-a=importOpen]');pg.fill('[data-in=imp]','garbage');pg.tap('[data-a=importData]');pg.wait_for_timeout(100)
    if not pg.locator('#sheetPanel .notice').count(): bad('bad backup gives no error')
    pg.fill('[data-in=imp]',bk);pg.tap('[data-a=importData]');pg.tap('[data-a=importData]');pg.wait_for_timeout(200)
    if pg.evaluate("sessions.length")<1: bad('restore lost sessions')
    # ---------- 8. history / body weight ----------
    pg.tap('[data-a=tab][data-v=hist]');pg.fill('[data-in=bwkg]','8');pg.tap('[data-a=logBody]');pg.wait_for_timeout(100)
    if not pg.locator('.notice').count(): bad('invalid body weight gives no feedback')
    pg.fill('[data-in=bwkg]','84.2');pg.tap('[data-a=logBody]');pg.wait_for_timeout(100)
    # ---------- 9. persistence ----------
    before=pg.evaluate("JSON.stringify({p:Object.keys(state.plans).length,s:sessions.length,r:state.routines.length,b:state.body.length})")
    pg.reload();pg.wait_for_timeout(500)
    after=pg.evaluate("JSON.stringify({p:Object.keys(state.plans).length,s:sessions.length,r:state.routines.length,b:state.body.length})")
    if before!=after: bad(f'persistence mismatch {before} vs {after}')
    if pg.locator('#ob:not(.hidden)').count(): bad('onboarding reappeared after reload')
    # ---------- 10. perf ----------
    pg.tap('[data-a=tab][data-v=lib]');pg.wait_for_timeout(300)
    t=pg.evaluate("""()=>{const t0=performance.now();for(const s of figs)s._f(.5);return performance.now()-t0}""")
    print('frame cost all figs ms',round(t,2),'figs',pg.evaluate('figs.size'))
    pg.wait_for_timeout(300);v=pg.evaluate('[...figs].filter(s=>s._vis).length')
    print('visible animated figs',v)
    if v>14: bad(f'animating {v} figures every frame')
    print('page errors',errs)
    for e in errs: bad('js error: '+e)
    b.close()
print('\nTOTAL ISSUES',len(issues))
