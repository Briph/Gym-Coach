"""Regression tests for the bugs fixed after the Claude Code review (one check per bug).
Prints PASS/FAIL per check and ends with TOTAL FAILURES n."""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mock_claude import MOCK
from serve import app_url
APP_URL = app_url()  # over http: reloads right after a localStorage write are reliable there
from playwright.sync_api import sync_playwright

fails = []
def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '  -> ' + str(detail)))
    if not ok: fails.append(name)

def page(b, mock=False):
    # service workers off: the app registers sw.js over http, and requests through it would skip the font block below
    ctx = b.new_context(viewport={'width': 375, 'height': 667}, has_touch=True, is_mobile=True, service_workers='block')
    if mock: ctx.add_init_script(MOCK)
    pg = ctx.new_page(); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.route('**/fonts.g*/**', lambda r: r.abort())
    return pg

def onboard(pg):
    for i in range(5): pg.tap('[data-a=obNext]'); pg.wait_for_timeout(60)

def quiet(pg):
    """Stop the running page from saving (it saves on unload), so injected storage survives the reload."""
    pg.evaluate("saveLocal=()=>{};flush=async()=>{};flushNow=()=>{}"); pg.wait_for_timeout(100)

def reload_after(pg, js, arg=None, before=None):
    """Run the page function js(arg) (it writes localStorage), then reload."""
    if before: before(pg)
    pg.evaluate("([arg])=>{(" + js + ")(arg)}", [arg]); pg.reload()

def set_mock(pg, db, cfg=None, local=None):
    """Replace the fake account (MOCKDB), its behaviour (MOCKCFG) and this phone's own copy (gymcoach.v1), then reload."""
    reload_after(pg, "([db,cfg,local])=>{localStorage.clear();localStorage.setItem('MOCKDB',JSON.stringify(db));localStorage.setItem('MOCKCFG',JSON.stringify(cfg||{}));if(local)localStorage.setItem('gymcoach.v1',JSON.stringify(local))}", [db, cfg, local], before=quiet)

def set_cfg(pg, cfg):
    """Change the fake account's behaviour and reopen the app (keeps this phone's own saved copy)."""
    reload_after(pg, "c=>localStorage.setItem('MOCKCFG',JSON.stringify(c))", cfg)
def ready(pg): pg.wait_for_function("store.phase==='ready'", timeout=20000)
def account(pg):
    db = pg.evaluate("JSON.parse(localStorage.getItem('MOCKDB')||'{}')")
    st = db.get('data/users/u1/state')
    return (json.loads(st['json']) if st else {}), db

def acct_doc(state): return {'json': json.dumps(state), 'at': state['at']}
NOW = int(time.time() * 1000)
ACCT = {'v': 1, 'at': NOW - 86400000, 'profile': {'name': 'Alex', 'goal': 'muscle', 'exp': 'some', 'done': True},
        'plans': {'db-bench': {'kg': 30, 'reps': 10, 'sets': 3, 'at': NOW - 86400000}},
        'prs': {'db-bench': {'e1': 40, 'kg': 30, 'r': 10, 'heavy': 30, 'at': NOW - 86400000}},
        'routines': [{'id': 'r-x', 'name': 'Alex routine', 'ex': ['db-bench']}], 'body': [{'d': '2026-11-01T00:00:00.000Z', 'kg': 90}],
        'settings': {'rest': 90, 'bar': 20}, 'days': [1, 3, 5], 'cfg': {}, 'notes': {}, 'custom': []}

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROME") or None)

    # ---------- 1. sync: changes made before the account loads must not wipe the account ----------
    pg = page(b, mock=True); pg.goto(APP_URL)
    set_mock(pg, {'data/users/u1/state': acct_doc(ACCT)}, {'loadDelay': 3000}); pg.wait_for_timeout(300)
    pg.evaluate("ACT.bootSkip()")
    for i in range(5): pg.evaluate("ACT.obNext()")
    pre = pg.evaluate("store.phase==='connecting'&&!!(state.profile&&state.profile.done)")
    ready(pg); pg.wait_for_timeout(1500)
    a, _ = account(pg)
    check('1a skip + new setup before the account loads keeps the account data', pre and a.get('plans', {}).get('db-bench', {}).get('kg') == 30
          and 'db-bench' in a.get('prs', {}) and 'Alex routine' in [r['name'] for r in a.get('routines', [])] and len(a.get('body', [])) == 1
          and a.get('profile', {}).get('name') == 'Alex' and pg.evaluate("state.profile.name") == 'Alex',
          {'precondition': pre, 'plans': a.get('plans'), 'routines': [r['name'] for r in a.get('routines', [])], 'body': a.get('body'), 'name': a.get('profile', {}).get('name')})

    # 1b. a change made on this phone while saving fails is uploaded next time (account unchanged meanwhile)
    set_cfg(pg, {'failWrites': 99}); ready(pg)
    pg.evaluate("state.notes['db-bench']='Seat 4';save()"); pg.wait_for_timeout(1500)
    before = account(pg)[0].get('notes', {}).get('db-bench')
    set_cfg(pg, {}); ready(pg); pg.wait_for_timeout(1500)
    check('1b offline change on this phone is uploaded later', before is None and account(pg)[0].get('notes', {}).get('db-bench') == 'Seat 4', before)

    # 1c. this phone and another device both changed things: keep both
    set_cfg(pg, {'failWrites': 99}); ready(pg)
    pg.evaluate("state.plans['db-bench']={kg:32.5,reps:8,sets:3,at:Date.now()};save()"); pg.wait_for_timeout(1000)
    # another device changes the account meanwhile, then the network comes back
    reload_after(pg, """()=>{const db=JSON.parse(localStorage.getItem('MOCKDB'));const s=JSON.parse(db['data/users/u1/state'].json);
      s.profile.name='Alexhew';s.plans['leg-press']={kg:100,reps:10,sets:3,at:Date.now()};s.at=Date.now();
      db['data/users/u1/state']={json:JSON.stringify(s),at:s.at};localStorage.setItem('MOCKDB',JSON.stringify(db));localStorage.setItem('MOCKCFG','{}')}""")
    ready(pg); pg.wait_for_timeout(1500)
    a, _ = account(pg)
    check('1c changes from this phone and another device are both kept', a['plans'].get('db-bench', {}).get('kg') == 32.5 and 'leg-press' in a['plans']
          and a['profile']['name'] == 'Alexhew' and a.get('notes', {}).get('db-bench') == 'Seat 4', {'plans': a['plans'], 'name': a['profile']['name']})

    # 1d. an unfinished workout older than 4 hours is closed once, after the account loads, without undoing the account's newer changes
    stale = dict(ACCT, active={'id': 'w1', 'template': 'push', 'name': 'Push', 'started': NOW - 5 * 3600e3, 'exIds': ['db-bench'], 'check': None, 'skipped': [],
                               'entries': {'db-bench': {'sets': [{'kg': '30', 'reps': '10', 'done': True}], 'rating': 'medium', 'saved': True}}})
    local = {'state': stale, 'sessions': [], 'synced': [], 'pend': [], 'base': stale['at']}
    newer = dict(stale, at=NOW - 3600e3, settings={'rest': 150, 'bar': 20})  # another device changed the rest timer since
    set_mock(pg, {'data/users/u1/state': acct_doc(newer)}, {'loadDelay': 500}, local); ready(pg); pg.wait_for_timeout(1500)
    a, db = account(pg)
    check('1d stale workout is closed once and the account\'s newer settings survive', pg.evaluate("sessions.filter(s=>s.id==='w1').length") == 1
          and a.get('active') is None and 'data/users/u1/s-w1' in db and a['settings']['rest'] == 150,
          {'w1 sessions': pg.evaluate("sessions.filter(s=>s.id==='w1').length"), 'rest': a['settings']['rest'], 'active': a.get('active') is not None})

    # 1e. data saved by the previous version (no 'base' field) still loads
    old = {'state': dict(ACCT, at=5), 'sessions': [{'id': 'o1', 'date': '2026-12-01T08:00:00.000Z', 'template': 'push', 'name': 'Push', 'dur': 1800000,
           'entries': [{'id': 'db-bench', 'name': 'Dumbbell Bench Press', 'rating': 'medium', 'sets': [{'kg': 30, 'reps': 10}]}]}], 'synced': [], 'pend': []}
    pg2 = page(b); pg2.goto(APP_URL); reload_after(pg2, "o=>{localStorage.clear();localStorage.setItem('gymcoach.v1',JSON.stringify(o))}", old, before=quiet); pg2.wait_for_timeout(400)
    check('1e data saved by the previous version still loads', pg2.evaluate("state.profile.name==='Alex'&&sessions.length===1&&state.plans['db-bench'].kg===30&&document.querySelector('#ob').classList.contains('hidden')"))
    pg2.context.close(); errs1 = pg.errs; pg.context.close()

    # ---------- 2. Finish tapped twice with ticked but unrated sets must not discard ----------
    pg = page(b); pg.goto(APP_URL); pg.wait_for_timeout(300); onboard(pg)
    pg.tap('.big-hero [data-a=start]'); pg.tap('[data-a=go]:not([data-g])'); pg.wait_for_timeout(150)
    pg.tap('.wo-item >> nth=0')
    for i in range(3): pg.fill(f'input[data-in=kg][data-i="{i}"]', '20'); pg.tap(f'[data-a=tick][data-i="{i}"]')
    pg.tap('#sheetPanel .x'); pg.evaluate("ACT.restX()"); pg.wait_for_timeout(100)
    pg.tap('[data-a=finish]'); pg.wait_for_timeout(100); pg.tap('[data-a=finish]'); pg.wait_for_timeout(100)
    msg = ' '.join(pg.locator('#app .notice').all_inner_texts())
    check('2 Finish twice without a rating keeps the workout and explains why', pg.evaluate('!!state.active') and 'rate' in msg.lower(), msg)
    if pg.evaluate('!!state.active'):
        pg.tap('[data-a=discard]'); pg.tap('[data-a=discard]'); pg.wait_for_timeout(100)
        check('2b Discard still works', not pg.evaluate('!!state.active'))

    # ---------- 3. pyramid top set is pre-filled with the target reps ----------
    pg.evaluate("loadPyramid();state.plans['cable-row']={kg:40,reps:10,sets:5,easy:0,hard:0};ACT.start({t:state.routines.find(r=>r.prog==='pyr'&&r.ex.includes('cable-row')).id})"); pg.tap('[data-a=go]:not([data-g])'); pg.wait_for_timeout(100)
    pre = pg.evaluate("ensureEntry('cable-row').sets.map(s=>s.reps)")
    pg.evaluate("const e=ensureEntry('cable-row');e.sets.forEach(s=>s.done=true);e.rating='medium';saveEntry('cable-row')")
    check('3 pyramid top set pre-filled with target reps, so logging it as-is progresses', pre[-1] == '10' and pg.evaluate("state.plans['cable-row'].kg") > 40,
          {'prefill': pre, 'next': pg.evaluate("state.plans['cable-row'].why")})
    pg.evaluate("ACT.discard();ACT.discard()")

    # ---------- 4. timers must not redraw the screen while you type (keyboard would close) ----------
    pg.evaluate("sessions.unshift({id:'s1',date:new Date().toISOString(),template:'full',name:'Test',dur:1800000,entries:[{id:'db-bench',name:'DB Bench',rating:'medium',sets:[{kg:20,reps:10}]}]});save()")
    pg.tap('[data-a=tab][data-v=hist]'); pg.wait_for_timeout(100)
    pg.tap('[data-a=delSess]'); pg.wait_for_timeout(100); pg.tap('[data-in=bwkg]'); pg.keyboard.type('84'); pg.wait_for_timeout(3800)
    foc = pg.evaluate("document.activeElement.dataset.in||document.activeElement.tagName")
    pg.evaluate("document.activeElement.blur()"); pg.wait_for_timeout(200)
    check('4a "tap again to confirm" timing out keeps the keyboard open', foc == 'bwkg' and pg.inner_text('[data-a=delSess]') == 'Delete' and pg.input_value('[data-in=bwkg]') == '84',
          {'focus': foc, 'button': pg.inner_text('[data-a=delSess]')})
    pg.tap('[data-a=tab][data-v=set]'); pg.tap('[data-a=export]'); pg.wait_for_timeout(150); pg.tap('[data-in=plate]'); pg.keyboard.type('5'); pg.wait_for_timeout(2300)
    foc = pg.evaluate("document.activeElement.dataset.in||document.activeElement.tagName")
    pg.evaluate("document.activeElement.blur()"); pg.wait_for_timeout(200)
    check('4b "Copied" resetting keeps the keyboard open', foc == 'plate' and 'Copy backup' in pg.inner_text('[data-a=export]'), foc)
    errs2 = pg.errs; pg.context.close()

    # ---------- 5. a workout deleted while offline does not come back ----------
    pg = page(b, mock=True); pg.goto(APP_URL)
    s = {'id': 'sA', 'date': '2026-12-01T08:00:00.000Z', 'template': 'full', 'name': 'Old workout', 'dur': 1800000, 'entries': []}
    set_mock(pg, {'data/users/u1/state': acct_doc(ACCT), 'data/users/u1/s-sA': {'json': json.dumps(s), 'date': s['date']}}); ready(pg)
    reload_after(pg, "()=>{store.mode='local';sessions=sessions.filter(x=>x.id!=='sA');delSession('sA')}"); ready(pg); pg.wait_for_timeout(800)
    gone = 'data/users/u1/s-sA' not in account(pg)[1]
    check('5 deleted workout stays deleted after reopening', pg.evaluate("sessions.every(s=>s.id!=='sA')") and gone and pg.evaluate("!store.synced.has('sA')"),
          {'shown': pg.evaluate('sessions.map(s=>s.name)'), 'on account': not gone})
    errs3 = pg.errs; pg.context.close()

    # ---------- 6-9. progression, drawing, voice, small fixes ----------
    pg = page(b); pg.goto(APP_URL); pg.wait_for_timeout(300)
    r = pg.evaluate("progress('assist-pullup',{kg:30,reps:8,sets:3},[{kg:'30',reps:'8'},{kg:'30',reps:'8'},{kg:'40',reps:'8'}],'medium')")
    check('6a assisted machine: next target uses the set with the least help', r['kg'] == 30, r)
    pg.evaluate("state.profile={done:true};state.cfg['assist-pullup']={style:'pyr'};render();openSheet(sEx,'assist-pullup')")
    check('6b no pyramid style for assisted machines', not pg.evaluate("isPyr('assist-pullup')") and pg.locator('[data-ch=style]').count() == 0)
    pg.evaluate("closeSheet()")
    h = pg.evaluate("(()=>{const s=document.createElementNS(NS,'svg');s.setAttribute('class','fig');document.body.appendChild(s);buildFig(s,getEx('chest-press'));const r=s.querySelector('rect.plate');const v=r.getBBox().height;s.remove();return v})()")
    check('7 weight-stack plates keep their drawn size', abs(h - 7) < 0.01, h)
    n = pg.evaluate("(()=>{let n=0;const O=window.AudioContext;window.AudioContext=function(){const c=new O();const co=c.createOscillator.bind(c);c.createOscillator=()=>{n++;return co()};return c};actx=null;state.settings.voice=false;beep(880,.1);state.settings.voice=true;beep(880,.1);return n})()")
    check('8 voice coach off also silences the beeps', n == 1, n)
    reload_after(pg, "()=>localStorage.clear()", before=quiet); pg.wait_for_timeout(300)
    for i in range(3): pg.tap('[data-a=obNext]'); pg.wait_for_timeout(60)
    pg.tap('[data-a=obDay][data-n="1"]'); pg.tap('[data-a=obDay][data-n="3"]')  # leaves Friday only
    check('9a setup needs at least 2 training days, as it says', pg.locator('[data-a=obNext]').is_disabled())
    pg.tap('[data-a=obDay][data-n="1"]'); pg.tap('[data-a=obNext]'); pg.tap('[data-a=obNext]'); pg.wait_for_timeout(200)
    pg.evaluate("ACT.start({t:'cardio'})"); pg.tap('[data-a=go]:not([data-g])'); pg.wait_for_timeout(100)
    pg.evaluate("const e=ensureEntry('bike');e.cardio.mins='20';e.cardio.level='5<img src=x id=inj>';e.rating='easy';saveEntry('bike');openSheet(sLog,'bike')")
    check('9b typed cardio values are shown as text, not HTML', pg.locator('#inj').count() == 0 and '<img' in pg.inner_text('#sheetPanel .result'))
    errs4 = pg.errs
    pg.context.close()

    # ---------- 10. opened as a web page (home-screen app on GitHub Pages) ----------
    ctx = b.new_context(viewport={'width': 375, 'height': 667}, has_touch=True, is_mobile=True,
                        permissions=['clipboard-read', 'clipboard-write'])
    pg = ctx.new_page(); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(300); onboard(pg)
    links = pg.evaluate("[...document.querySelectorAll('link[rel=manifest],link[rel=apple-touch-icon]')].map(l=>l.rel)")
    check('10a web page gets the app icon and name for the home screen', sorted(links) == ['apple-touch-icon', 'manifest'], links)
    check('10a web page says "On this phone", not the red warning', pg.evaluate('store.status') == 'On this phone'
          and pg.locator('text=Not syncing to your account').count() == 0, pg.evaluate('store.status'))
    pg.evaluate("sessions.push({id:'w1',date:new Date().toISOString(),name:'Push',entries:[]});save();render()")
    shown = pg.locator('#app .note >> text=Saved on this phone only').count()
    pg.tap('#app .note [data-a=backupGo]'); pg.wait_for_timeout(100); in_view = pg.locator('[data-a=export]').is_visible() and pg.evaluate("(()=>{const r=document.querySelector('[data-a=export]').getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight})()"); pg.tap('[data-a=export]'); pg.wait_for_timeout(200)
    pg.tap('[data-a=tab][data-v=today]'); pg.wait_for_timeout(100)
    check('10b backup reminder shows once there are workouts, Back up lands on the backup buttons, reminder goes after a backup', shown == 1 and in_view
          and pg.locator('#app .note >> text=Saved on this phone only').count() == 0, shown)
    pg.evaluate("Promise.race([navigator.serviceWorker.ready.then(()=>true),new Promise(r=>setTimeout(r,5000,false))])"); pg.reload(); pg.wait_for_timeout(500)
    ctx.set_offline(True)
    try: pg.reload(); pg.wait_for_timeout(500); opened = pg.evaluate("typeof sessions!=='undefined'&&sessions.some(s=>s.id==='w1')") and pg.locator('#app .card').count() > 0
    except Exception as e: opened = False; why = str(e).splitlines()[0]
    ctx.set_offline(False)
    check('10c with no signal the home-screen app still opens, data intact', opened, locals().get('why', ''))
    errs5 = pg.errs; ctx.close()
    pg = page(b, mock=True); pg.goto(APP_URL); pg.wait_for_timeout(1500)
    check('10d inside Claude: no home-screen files, no offline worker',
          pg.evaluate("!document.querySelector('link[rel=manifest]')&&!document.querySelector('link[rel=apple-touch-icon]')"))
    pg.context.close()
    b.close()

for e in errs1 + errs2 + errs3 + errs4 + errs5: check('no js errors', False, e)
print('\nTOTAL FAILURES', len(fails))
