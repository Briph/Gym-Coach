# Fake window.claude with an in-memory db stored in localStorage (MOCKDB).
# Behaviour is set through localStorage MOCKCFG: loadDelay, writeDelay, failWrites, noDb.
MOCK="""
(()=>{const store=JSON.parse(localStorage.getItem('MOCKDB')||'{}');const persist=()=>localStorage.setItem('MOCKDB',JSON.stringify(store));window.__writes=0;
 const cfg=JSON.parse(localStorage.getItem('MOCKCFG')||'{}');window.__cfg=cfg;let fails=cfg.failWrites||0;
 const delay=ms=>new Promise(r=>setTimeout(r,ms));
 const docRef=path=>({id:path.split('/').pop(),path,get:async()=>({exists:path in store,data:()=>store[path]}),
   set:async d=>{await delay(cfg.writeDelay||20);if(fails>0){fails--;throw{code:'unavailable',message:'mock fail'}}window.__writes++;store[path]=JSON.parse(JSON.stringify(d));persist()},
   delete:async()=>{delete store[path];persist()}});
 const col=path=>({path,doc:id=>docRef(path+'/'+id),limit(){return this},get:async()=>{await delay(cfg.loadDelay||30);const docs=Object.keys(store).filter(k=>k.startsWith(path+'/')&&k.split('/').length===path.split('/').length+1).map(k=>({id:k.split('/').pop(),exists:true,data:()=>store[k]}));return{docs,size:docs.length,empty:!docs.length}}});
 window.claude={use:async n=>cfg.noDb&&n==='db'?null:n==='db'?{doc:docRef,collection:col}:n==='user'?{id:async()=>'u1'}:null};})();
"""
