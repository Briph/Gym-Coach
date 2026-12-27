import os,pathlib
APP_URL=pathlib.Path(os.environ.get("APP", pathlib.Path(__file__).resolve().parent.parent/"index.html")).resolve().as_uri()
OUT=os.environ.get("OUT","/tmp")
from playwright.sync_api import sync_playwright
ids=['incline-chest-press','plate-chest-press','high-row','pullover-machine','tri-ext-machine','standing-calf-machine','leg-press-calf','hip-thrust-machine','belt-squat','smith-bench','smith-shoulder','cable-crunch','pull-through','cable-oh-tri','decline-situp','ski-erg']
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get("CHROME") or None)
    pg=b.new_page(viewport={'width':900,'height':700})
    pg.goto(APP_URL);pg.wait_for_timeout(300)
    html=''.join(f'<div style="display:inline-block;width:200px;margin:4px;background:#11141a;color:#ccc;font:12px sans-serif"><svg class="fig" data-fig="{i}" data-t="{t}"></svg>{i} t={t}</div>' for i in ids for t in (0,1))
    pg.evaluate("h=>{document.body.innerHTML='<div id=t style=\"background:#0d0f13\">'+h+'</div>';document.querySelectorAll('svg[data-fig]').forEach(s=>{const f=buildFig(s,getEx(s.dataset.fig));f(+s.dataset.t)})}",html)
    pg.screenshot(path=os.path.join(OUT,'figs.png'),full_page=True)
