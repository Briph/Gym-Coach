import os,pathlib
APP_URL=pathlib.Path(os.environ.get("APP", pathlib.Path(__file__).resolve().parent.parent/"index.html")).resolve().as_uri()
OUT=os.environ.get("OUT","/tmp")
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get("CHROME") or None)
    pg=b.new_context(viewport={'width':390,'height':844},device_scale_factor=2,has_touch=True,is_mobile=True).new_page()
    errs=[];pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.route('**/fonts.g*/**',lambda r:r.abort())
    pg.goto(APP_URL);pg.wait_for_timeout(400)
    for i in range(5): pg.tap('[data-a=obNext]')
    pg.wait_for_timeout(300)
    pg.tap('[data-a=choose]');pg.tap('[data-a=chooseTab][data-v=prog]');pg.tap('[data-a=progOpen]');pg.wait_for_timeout(300);pg.screenshot(path=os.path.join(OUT,'q1.png'))
    pg.tap('[data-a=pyrLoad]');pg.wait_for_timeout(300);pg.screenshot(path=os.path.join(OUT,'q2.png'))
    print('routines',pg.evaluate("state.routines.map(r=>r.name+':'+r.ex.length)"))
    # one copy of the app has starting weights built in, the public one doesn't
    own=pg.evaluate("'seeds' in PYR_PROGRAM");n=pg.evaluate("Object.keys(state.plans).length");print('starting weights',own,'targets set',n);assert (n>0)==own
    pg.evaluate("state.plans={};save()")
    pg.evaluate('closeSheet()');pg.wait_for_timeout(200);pg.screenshot(path=os.path.join(OUT,'q3.png'))
    pg.tap('.big-hero [data-a=start]');pg.tap('[data-a=go]:not([data-g])');pg.wait_for_timeout(200)
    pg.tap('.wo-item >> nth=1');pg.wait_for_timeout(400);pg.screenshot(path=os.path.join(OUT,'q4.png'))
    print('sets',pg.evaluate("JSON.stringify(state.active.entries['lat-pulldown'].sets.map(s=>s.kg+'x'+s.reps))"))
    for i,kg in enumerate([20,25,30,35,40]): pg.fill(f'input[data-in=kg][data-i="{i}"]',str(kg));pg.tap(f'[data-a=tick][data-i="{i}"]')
    pg.fill('input[data-in=reps][data-i="4"]','10');pg.tap('[data-r=medium]');pg.tap('[data-a=saveLog]');pg.wait_for_timeout(300)
    print('next',pg.evaluate("JSON.stringify(state.plans['lat-pulldown'])"))
    pg.screenshot(path=os.path.join(OUT,'q5.png'))
    pg.evaluate("closeSheet()")
    # guided pyramid step: +5 on set1 shifts later
    pg.tap('[data-a=guided]');pg.wait_for_timeout(300)
    before=pg.evaluate("JSON.stringify(state.active.entries[play.cur().id].sets.map(s=>s.kg))")
    pg.tap('[data-a=pStep][data-f=kg]:not([data-d^="-"])');after=pg.evaluate("JSON.stringify(state.active.entries[play.cur().id].sets.map(s=>s.kg))")
    print('guided shift',before,'->',after);pg.screenshot(path=os.path.join(OUT,'q6.png'));pg.tap('.p-x')
    # auto reset: pretend started 5h ago
    pg.evaluate("state.active.started=Date.now()-5*3600e3;autoReset();render()");pg.wait_for_timeout(200)
    print('active',pg.evaluate('!!state.active'),'sessions',pg.evaluate('sessions.length'),'notice',pg.evaluate('state.notice'))
    pg.screenshot(path=os.path.join(OUT,'q7.png'))
    # no saved -> cleared
    # starting the next workout first asks about the unfinished one
    pg.evaluate("ACT.start({t:'full'})");print('asked first',pg.locator('[data-a=catchSave]').count()==1);pg.tap('[data-a=catchSave]');pg.wait_for_timeout(100)
    pg.tap('[data-a=go]:not([data-g])');pg.evaluate("state.active.started=Date.now()-5*3600e3;autoReset();render()")
    print('cleared',pg.evaluate('!!state.active'),pg.evaluate('state.notice'),'sessions',pg.evaluate('sessions.length'))
    print(errs)
