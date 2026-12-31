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

    # ---------- 11. backing off means about 10%, and never more weight on a light day ----------
    pg = page(b); pg.goto(APP_URL); pg.wait_for_timeout(300); onboard(pg)
    LOG = '''(id,sets,rating,check)=>{sessions.unshift({id:'t'+sessions.length,date:new Date(Date.now()-864e5+sessions.length*1000).toISOString(),template:'full',name:'T',dur:1800000,
        check:check||null,entries:[{id,name:id,rating:rating||'medium',sets:sets.map(([kg,reps])=>({kg,reps}))}]})}'''
    pg.evaluate("window.LOG=" + LOG + ";window.HARD=(id,kg,reps)=>progress(id,{kg,reps,sets:3,hard:1},[1,2,3].map(()=>({kg:String(kg),reps:String(reps)})),'hard').kg")
    drops = pg.evaluate("[['leg-curl',22],['leg-curl',31],['preacher-curl',7],['db-bench',20],['leg-press',100],['leg-curl',60]].map(([id,kg])=>[id,kg,HARD(id,kg,10)])")
    check('11a back-off is about 10% on light and heavy weights', all(0.84 * kg <= nk < kg for _, kg, nk in drops) and drops[4][2] == 90, drops)
    pg.evaluate("LOG('leg-curl',[[19.7,12],[20.9,10],[22,8]])")
    r = pg.evaluate("HARD('leg-curl',22,10)")
    check('11b back-off picks a weight used before when one is close', r == 19.7, r)
    r = pg.evaluate("(()=>{state.active={check:{energy:'tired'},entries:{},exIds:[]};const o=[['preacher-curl',7],['db-bench',10],['leg-curl',8],['leg-press',100]].map(([id,kg])=>{state.plans[id]={kg,reps:10,sets:3};const k=eff(id).kg;delete state.plans[id];return [id,kg,k]});state.active=null;return o})()")
    check('11c light day is lighter, by about 10%', all(0.84 * kg <= k < kg for _, kg, k in r), r)

    # ---------- 12. rising 12 / 10 / 8 sets ----------
    pg.evaluate("state.plans['leg-curl']={kg:17,reps:10,sets:3,easy:0,hard:0,why:'cut back'};save();openSheet(sEx,'leg-curl')")
    pg.select_option('[data-ch=style]', 'rise'); pg.wait_for_timeout(100)
    pl = pg.evaluate("state.plans['leg-curl']")
    check('12a switching to 12/10/8 starts from the last workout, not the cut-back target', pl['kg'] == 22 and pl['reps'] == 8, pl)
    check('12b target reads clearly and weight jumps are automatic', '12 / 10 / 8' in pg.inner_text('#sheetPanel .target') and pg.input_value('[data-ch=inc]') == '' and pg.locator('[data-ch=range]').count() == 0)
    pg.evaluate("closeSheet();ACT.start({t:'full'})"); pg.tap('[data-a=go]:not([data-g])'); pg.wait_for_timeout(100)
    pg.evaluate("ACT.addToWo({id:'leg-curl'});openSheet(sLog,'leg-curl')"); pg.wait_for_timeout(100)
    pre = pg.evaluate("state.active.entries['leg-curl'].sets.map(s=>s.kg+'x'+s.reps).join(' ')")
    check('12c all three sets are filled in, rising', pre == '19.7x12 20.9x10 22x8', pre)
    pg.tap('[data-r=medium]'); pg.tap('[data-a=saveLog]'); pg.wait_for_timeout(100)
    pl = pg.evaluate("state.plans['leg-curl']")
    check('12d logging it as planned moves forward instead of "fell short"', pl['kg'] == 22 and pl['reps'] == 9, pl)
    R = "(top,reps,rating,hard)=>{const o=progressRise('leg-curl',{kg:top,reps:8,sets:3,hard:hard||0},[{kg:19.7,reps:12},{kg:20.9,reps:10},{kg:top,reps}],rating);return [o.kg,o.reps,o.hard]}"
    r = pg.evaluate("(()=>{const R=" + R + ";return {ten:R(22,10,'medium'),easy:R(22,8,'easy'),hard1:R(22,8,'hard'),hard2:R(22,8,'hard',1),short:R(22,6,'medium'),shortHard:R(22,6,'hard')}})()")
    check('12e top set: 10 reps or Easy adds a small step, Hard once repeats, twice backs off 10%',
          r == {'ten': [23.1, 8, 0], 'easy': [23.1, 8, 0], 'hard1': [22, 8, 1], 'hard2': [19.7, 8, 0], 'short': [22, 8, 0], 'shortHard': [19.7, 8, 0]}, r)
    pg.evaluate("LOG('leg-curl',[[20.9,12],[22,10],[23.5,8]])")
    r = pg.evaluate("stepUp('leg-curl',22,[{kg:20.9},{kg:22}])")
    check('12f next weight up is one the machine has, when it has been used before', r == 23.5, r)
    pg.evaluate("LOG('leg-ext',[[30,12],[32,10],[34,8]]);LOG('leg-ext',[[27,12],[29,10],[30.5,8]],'medium',{energy:'tired'});setStyle('leg-ext','rise')")
    r = pg.evaluate("state.plans['leg-ext'].kg"); check('12g a light day is not used as the starting point', r == 34, r)
    pg.evaluate("ACT.addToWo({id:'leg-press'});state.plans['leg-press']={kg:80,reps:10,sets:3};ensureEntry('leg-press').sets[0].kg='77';setStyle('leg-press','rise')")
    r = pg.evaluate("state.active.entries['leg-press'].sets[0].kg"); check('12h numbers already typed survive a style change', r == '77', r)
    pg.evaluate("state.plans['chest-press']={kg:40,reps:10,sets:3};setStyle('chest-press','pyr')")
    r = pg.evaluate("ensureEntry('chest-press').sets.map(s=>s.kg)"); check('12i switching to Pyramid keeps its heaviest set', len(r) == 5 and r[-1] == '40', r)
    r = pg.evaluate("[!isRise('push-up'),(state.cfg['assist-pullup']={style:'rise'},!isRise('assist-pullup')),targetText('lat-pulldown')]")
    check('12j not offered where it makes no sense, and other exercises are unchanged', r[0] and r[1] and '12 / 10' not in r[2], r)
    errs6 = pg.errs; bk = pg.evaluate("JSON.stringify({app:'gymcoach',v:1,state,sessions})"); n = pg.evaluate("sessions.length"); pg.context.close()

    # ---------- 13. restore a backup from the first setup screen ----------
    pg = page(b); pg.goto(APP_URL); pg.wait_for_timeout(300)
    shown = pg.locator('#ob [data-a=obRestore]').count() == 1
    if shown:
        pg.tap('#ob [data-a=obRestore]'); pg.fill('#ob textarea', 'not a backup'); pg.tap('[data-a=obImport]'); pg.wait_for_timeout(150)
        msg = pg.locator('#ob .notice').count() == 1 and pg.input_value('#ob textarea') == 'not a backup'
        size = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#ob textarea')).fontSize)")
        pg.fill('#ob textarea', bk); pg.tap('[data-a=obImport]'); pg.wait_for_timeout(300)
        check('13a a bad paste explains itself and can be fixed', msg and size >= 16, [msg, size])
        check('13b restoring skips setup and brings everything back', pg.evaluate("sessions.length") == n and pg.evaluate("state.cfg['leg-curl'].style") == 'rise' and pg.locator('#ob.hidden').count() == 1)
        pg.reload(); pg.wait_for_timeout(300); check('13c still there after reopening', pg.evaluate("sessions.length") == n)
        pg.evaluate("ACT.editProfile();ACT.obBack()"); check('13d not offered over existing data', pg.locator('#ob [data-a=obRestore]').count() == 0)
    else: check('13 restore is offered on the first setup screen', False)
    errs7 = pg.errs; pg.context.close()

    # ---------- 14. combined sets (supersets) ----------
    pg = page(b); pg.goto(APP_URL); pg.wait_for_timeout(300); onboard(pg)
    pg.evaluate("state.routines.unshift({id:'r-t',name:'Legs T',ex:['leg-ext','leg-curl','goblet-squat','bike']});state.plans['leg-ext']={kg:30,reps:10,sets:3};state.plans['goblet-squat']={kg:12,reps:10,sets:3};save();ACT.start({t:'r-t'})")
    pg.tap('[data-a=go]:not([data-g])'); pg.wait_for_timeout(100); pg.evaluate("openSheet(sLog,'leg-ext')")
    pg.tap('[data-a=pairOpen]'); pg.wait_for_timeout(80)
    opts = pg.evaluate("[...document.querySelectorAll('#sheetPanel [data-a=doPair]')].map(x=>x.dataset.to)")
    pg.tap('[data-a=doPair][data-to=goblet-squat]'); pg.wait_for_timeout(80)
    check('14a combining offers the other strength exercises and keeps the two together', opts == ['leg-curl', 'goblet-squat']
          and pg.evaluate("state.active.exIds.join()") == 'leg-ext,goblet-squat,leg-curl,bike', [opts, pg.evaluate("state.active.exIds.join()")])
    check('14b it is remembered in the routine for next time', pg.evaluate("pairOf(getTpl('r-t'),'goblet-squat')") == 'leg-ext')
    RESTING = "document.body.classList.contains('resting')"
    pg.tap('[data-a=tick][data-i="0"]'); r1 = pg.evaluate(RESTING); t1 = pg.inner_text('#pairNext')
    pg.tap('#pairNext [data-a=pairGo]'); pg.wait_for_timeout(80); pg.tap('[data-a=tick][data-i="0"]'); r2 = pg.evaluate(RESTING); t2 = pg.inner_text('#pairNext')
    check('14c no rest until both have done the set, then on to the next one', not r1 and r2 and 'Goblet Squat, set 1' in t1 and 'Leg Extension, set 2' in t2, [r1, t1, r2, t2])
    pg.evaluate("ACT.restX();closeSheet();state.active.entries={};save();say=()=>{};openPlay(guidedPlayer())"); pg.wait_for_timeout(80)
    trail = []
    for i in range(6):
        trail.append(pg.evaluate("play.cur().id+' '+(play.set+1)")); pg.tap('[data-a=pDone]'); pg.wait_for_timeout(40)
        ph = pg.evaluate("play.phase"); trail.append(ph)
        if ph == 'rest': pg.evaluate("play.end=0;play.tick()"); pg.wait_for_timeout(40)
    want = ['leg-ext 1', 'set', 'goblet-squat 1', 'rest', 'leg-ext 2', 'set', 'goblet-squat 2', 'rest', 'leg-ext 3', 'set', 'goblet-squat 3', 'rate']
    check('14d guided workout alternates the two and rests after each round', trail == want, trail)
    pg.tap('[data-a=pRate][data-r=medium]'); pg.tap('[data-a=pNextEx]'); q = pg.evaluate("play.phase+' '+play.cur().id"); pg.tap('[data-a=pRate][data-r=easy]'); pg.tap('[data-a=pNextEx]')
    check('14e each one gets its own rating, then the workout moves on', q == 'rate leg-ext' and pg.evaluate("play.cur().id") == 'leg-curl'
          and pg.evaluate("state.active.entries['goblet-squat'].rating+state.active.entries['leg-ext'].rating") == 'mediumeasy', q)
    pg.evaluate("closePlay();state.active.entries={};save();openPlay(guidedPlayer())"); pg.tap('[data-a=pDone]'); pg.tap('[data-a=pSkip]'); pg.wait_for_timeout(50)
    r = pg.evaluate("play.phase+' '+play.cur().id+' '+(play.set+1)"); pg.tap('[data-a=pDone]'); r2 = pg.evaluate("play.phase+' '+play.cur().id")
    check('14f skipping one carries on with the other, with normal rests', r == 'set leg-ext 2' and r2 == 'rest leg-ext', [r, r2])
    pg.evaluate("closePlay();openSheet(sLog,'leg-ext')"); pg.tap('#sheetPanel .swap[data-a=pairOff]'); pg.wait_for_timeout(50)
    check('14g combining can be undone, in the routine too', pg.evaluate("pairOf(state.active,'leg-ext')===null&&pairOf(getTpl('r-t'),'leg-ext')===null"))
    pg.evaluate("closeSheet();openSheet(sRoutine,'r-t')"); pg.tap('.r-row [data-a=pairOpen] >> nth=0'); pg.tap('[data-a=pairPick]'); pg.wait_for_timeout(50); pg.evaluate("ACT.pcat({c:'Core'})")
    nocardio = pg.locator('#sheetPanel .chip[data-c=Cardio]').count() == 0; pg.tap('[data-a=doPair] >> nth=0'); pg.wait_for_timeout(50)
    r = pg.evaluate("[getTpl('r-t').ex.length,getEx(pairOf(getTpl('r-t'),getTpl('r-t').ex[0])).cat]")
    check('14h an exercise from the library can be combined in a routine', nocardio and r == [5, 'Core'] and pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), r)
    pg.evaluate("closeSheet();ACT.discard();ACT.discard()"); check('14i the question asks about the last set', 'last set' in pg.evaluate("rateBtns('leg-ext',{},false)") and 'last set' not in pg.evaluate("rateBtns('bike',{},true)"))

    # ---------- 15. a forgotten workout asks what you did ----------
    def forget(js):
        pg.evaluate("ACT.start({t:'r-u'})"); pg.tap('[data-a=go]:not([data-g])'); pg.evaluate(js); pg.evaluate("state.active.started=Date.now()-20*3600e3;save();autoReset();render()"); pg.wait_for_timeout(50)
    pg.evaluate("state.routines.unshift({id:'r-u',name:'Legs U',ex:['leg-ext','leg-curl','goblet-squat','bike','plank']});state.plans['goblet-squat']={kg:0,reps:10,sets:3};save()")
    forget('''(()=>{const e=ensureEntry('leg-ext');e.rating='medium';saveEntry('leg-ext');
        const c=ensureEntry('leg-curl');c.sets=[[25,12],[25,10],[25,10]].map(([kg,reps],i)=>({kg:String(kg),reps:String(reps),done:i<2}))})()''')
    card = pg.inner_text('#app')
    check('15a what was saved is kept, and the home screen asks about the rest', pg.evaluate("sessions[0].entries.length") == 1 and "wasn't finished" in card and 'other 4' in card, card[:300])
    pg.evaluate("ACT.start({t:'r-u'})"); pg.wait_for_timeout(80); txt = pg.inner_text('#sheetPanel')
    check('15b starting the next workout asks first', 'What did you do?' in txt and pg.evaluate("!state.active"), txt[:200])
    check('15c ticked sets that were never rated are not lost', '2 sets · 12/10 @ 25 kg' in txt, txt[:400])
    pg.tap('[data-a=catchRate][data-id=leg-curl][data-r=hard]'); pg.tap('[data-a=catchRate][data-id=goblet-squat][data-r=easy]'); pg.tap('[data-a=catchRate][data-id=bike][data-r=medium]')
    pg.tap('[data-a=catchEdit][data-id=bike]'); pg.fill('[data-in=umins]', ''); pg.tap('[data-a=catchSave]'); pg.wait_for_timeout(120)
    check('15d a missing number is explained, and nothing is half-saved', 'minutes' in pg.inner_text('#sheetPanel .notice') and pg.evaluate("sessions[0].entries.length") == 1)
    pg.fill('[data-in=umins]', '12'); pg.tap('[data-a=catchSave]'); pg.wait_for_timeout(120)
    r = pg.evaluate("({n:sessions.length,ids:sessions[0].entries.map(e=>e.id).join(),mins:sessions[0].entries.find(e=>e.id==='bike').cardio.mins,day:new Date(sessions[0].date).getTime()<Date.now()-19*3600e3,plan:state.plans['leg-curl'].last.rating,left:!!state.catchup,sheet:document.querySelector('#sheetPanel').innerText.includes('Start guided')})")
    check('15e answers go into that day, in order, and the coach learns from them', r == {'n': 1, 'ids': 'leg-ext,leg-curl,goblet-squat,bike', 'mins': 12, 'day': True, 'plan': 'hard', 'left': False, 'sheet': True}, r)
    pg.evaluate("closeSheet()"); forget("0")
    pg.tap('[data-a=catchOpen]'); pg.wait_for_timeout(80); none = "I didn't do this workout" in pg.inner_text('#sheetPanel'); pg.tap('[data-a=catchAll]'); pg.wait_for_timeout(50)
    lab = pg.inner_text('[data-a=catchSave]'); pg.tap('[data-a=catchSave]'); pg.wait_for_timeout(100)
    check('15f nothing logged at all: one tap says "I did all of these"', none and lab == 'Save 5 exercises' and pg.evaluate("sessions.length===2&&sessions[0].entries.length===5"), lab)
    forget("0"); pg.tap('[data-a=catchOpen]'); pg.tap('[data-a=catchSave]'); pg.wait_for_timeout(100)
    check('15g "I didn\'t do this workout" saves nothing and stops asking', pg.evaluate("sessions.length===2&&!state.catchup") and pg.locator('[data-a=catchOpen]').count() == 0)
    forget("(()=>{ensureEntry('leg-ext').rating='easy';saveEntry('leg-ext')})()"); pg.evaluate("ACT.catchOpen();ACT.catchRate({id:'leg-curl',r:'easy'});closeSheet()"); pg.reload(); pg.wait_for_timeout(300)
    check('15h half-answered, then reopened: still there', pg.evaluate("state.catchup.entries['leg-curl'].rating") == 'easy' and pg.locator('[data-a=catchOpen]').count() == 1)
    errs8 = pg.errs; pg.context.close()
    # filled in while the account can't be reached, then the app is reopened
    pg = page(b, mock=True); pg.goto(APP_URL); pg.wait_for_timeout(300)
    s1 = {'id': 'sF', 'date': '2026-12-01T08:00:00.000Z', 'template': 'push', 'name': 'F', 'dur': 1800000, 'auto': True, 'entries': [{'id': 'db-bench', 'name': 'DB', 'rating': 'medium', 'sets': [{'kg': 20, 'reps': 10}]}]}
    set_mock(pg, {'data/users/u1/state': acct_doc(ACCT), 'data/users/u1/s-sF': {'json': json.dumps(s1), 'date': s1['date']}}); ready(pg)
    set_cfg(pg, {'failWrites': 99}); ready(pg)
    pg.evaluate("(()=>{const o=sessions.find(x=>x.id==='sF');const s=Object.assign({},o,{entries:o.entries.concat({id:'lateral',name:'L',rating:'easy',sets:[{kg:5,reps:12}]})});sessions=sessions.map(x=>x.id==='sF'?s:x);save();putSession(s)})()"); pg.wait_for_timeout(300)
    set_cfg(pg, {}); ready(pg); pg.wait_for_timeout(1500)
    r = pg.evaluate("[sessions.find(x=>x.id==='sF').entries.length,JSON.parse(JSON.parse(localStorage.getItem('MOCKDB'))['data/users/u1/s-sF'].json).entries.length]")
    check('15i answers given offline survive reopening and reach the account', r == [2, 2], r)
    errs9 = pg.errs; pg.context.close()
    b.close()

for e in errs1 + errs2 + errs3 + errs4 + errs5 + errs6 + errs7 + errs8 + errs9: check('no js errors', False, e)
print('\nTOTAL FAILURES', len(fails))
