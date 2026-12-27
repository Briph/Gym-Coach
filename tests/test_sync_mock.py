import os,pathlib
APP_URL=pathlib.Path(os.environ.get("APP", pathlib.Path(__file__).resolve().parent.parent/"index.html")).resolve().as_uri()
OUT=os.environ.get("OUT","/tmp")
from playwright.sync_api import sync_playwright
import sys;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from mock_claude import MOCK
from serve import app_url
APP_URL=app_url()  # over http: reloads right after a localStorage write are reliable there
def remote(pg): return pg.evaluate("Object.keys(JSON.parse(localStorage.getItem('MOCKDB')||'{}')).map(k=>k.split('/').pop())")
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get("CHROME") or None)
    ctx=b.new_context(viewport={'width':375,'height':667});ctx.add_init_script(MOCK)
    pg=ctx.new_page();errs=[];pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.route('**/fonts.g*/**',lambda r:r.abort())
    # A: slow load (25s) -> must still connect, not give up
    pg.goto(APP_URL);pg.evaluate("localStorage.setItem('MOCKCFG',JSON.stringify({loadDelay:25000}))");pg.reload();pg.wait_for_timeout(1500)
    print('A boot visible while connecting:',pg.evaluate("!document.querySelector('#boot').classList.contains('hidden')"),'onboarding hidden:',pg.evaluate("document.querySelector('#ob').classList.contains('hidden')"))
    pg.wait_for_timeout(8000);print('A skip button shown:',pg.locator('#bootSkip:not(.hidden)').count()==1)
    pg.wait_for_timeout(36000);print('A after slow load status:',pg.evaluate('store.status'),'phase',pg.evaluate('store.phase'))
    # B: onboarding + workout with first 2 writes failing -> retries
    pg.evaluate("localStorage.setItem('MOCKCFG',JSON.stringify({failWrites:2}))");pg.reload();pg.wait_for_timeout(800)
    for i in range(4): pg.click('[data-a=obNext]')
    pg.click('[data-a=obNext]');pg.wait_for_timeout(300)
    pg.click('.hero [data-a=start]');pg.click('[data-a=go]:not([data-g])');pg.click('.wo-item >> nth=0')
    for i in range(3): pg.fill(f'input[data-in=kg][data-i="{i}"]','40')
    pg.click('[data-r=easy]');pg.click('[data-a=saveLog]');pg.click('text=Back to workout');pg.click('[data-a=finish]');pg.wait_for_timeout(500)
    print('B status right after finish:',pg.evaluate('store.status'),'err:',pg.evaluate('store.err'))
    pg.wait_for_timeout(9000);print('B after retries:',pg.evaluate('store.status'),'remote:',remote(pg))
    # C: quick close: change then hide page immediately
    pg.evaluate("closeSheet()");pg.evaluate("state.notes['db-bench']='Seat 4';save();document.dispatchEvent(new Event('visibilitychange'))")
    pg.evaluate("Object.defineProperty(document,'visibilityState',{value:'hidden',configurable:true});document.dispatchEvent(new Event('visibilitychange'))");pg.wait_for_timeout(200)
    print('C note on remote after hide:','Seat 4' in pg.evaluate("JSON.parse(localStorage.getItem('MOCKDB'))['data/users/u1/state'].json"))
    # D: new phone (local wiped)
    pg.evaluate("const m=localStorage.getItem('MOCKDB');localStorage.clear();localStorage.setItem('MOCKDB',m)");pg.reload();pg.wait_for_timeout(1000)
    print('D new phone: sessions',pg.evaluate('sessions.length'),'plans',len(pg.evaluate('Object.keys(state.plans)')),'onboarding hidden',pg.evaluate("document.querySelector('#ob').classList.contains('hidden')"),'status',pg.evaluate('store.status'))
    # E: no db in this view -> banner
    pg.evaluate("localStorage.setItem('MOCKCFG',JSON.stringify({noDb:true}))");pg.reload();pg.wait_for_timeout(800)
    print('E banner shown:',pg.locator("text=Not syncing to your account").count()>0,'status',pg.evaluate('store.status'))
    # F: delete session syncs
    pg.evaluate("localStorage.setItem('MOCKCFG','{}')");pg.reload();pg.wait_for_timeout(800)
    pg.click('[data-a=tab][data-v=hist]');pg.click('[data-a=delSess]');pg.click('[data-a=delSess]');pg.wait_for_timeout(500)
    print('F remote after delete:',remote(pg))
    print('errors',errs)
