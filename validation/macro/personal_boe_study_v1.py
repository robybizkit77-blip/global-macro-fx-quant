"""Private local study overlay; never write restricted data to Git or Pages."""
import argparse,copy,json,os,tempfile
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from validation.macro.prepare_boe_secondary_append_v1 import prepare
ROOT=Path(__file__).resolve().parents[2]
MACRO=Path("live_data/sections/MACRO_SERIES.json")
NATIVE=Path("live_data/sections/NATIVE_RATES_DATA.json")
ALLOWED={"GBP_RATES_2016_2026_5Y","GBP_RATES_2016_2026_25Y"}
def need(ok,msg):
    if not ok: raise ValueError(msg)
def private_path(p):
    p=p.expanduser().resolve()
    need(not p.is_relative_to(ROOT),"Private data must be outside the repository")
    need(not any((a/".git").exists() for a in (p,*p.parents)),"Private data must not be in a Git working tree")
    return p
def check_scope(old,new):
    need(set(old)==set(new),"country set")
    changed=set()
    for c in old:
        need(len(old[c])==len(new[c]),"row count")
        for a,b in zip(old[c],new[c]):
            need(a["id"]==b["id"],"row identity")
            if a!=b:
                need(c=="GBP" and a["id"] in ALLOWED,"unexpected changed row")
                need(b["dates"][:len(a["dates"])]==a["dates"] and b["values"][:len(a["values"])]==a["values"],"historical overwrite")
                changed.add(a["id"])
    return changed
def refresh(dest):
    dest=private_path(dest)
    old=json.loads((ROOT/MACRO).read_text());native=json.loads((ROOT/NATIVE).read_text())
    out,receipt=prepare(old,native)
    need(len(receipt["series"])==2 and all(r["status"] in ("READY","NO_CHANGE") for r in receipt["series"]), "BoE source withheld; existing local copy unchanged")
    changed=check_scope(old,out)
    need(changed=={r["id"] for r in receipt["series"] if r["status"]=="READY"},"receipt mismatch")
    if dest.exists():
        previous=json.loads(dest.read_text())
        for ident in ALLOWED:
            prior=next(x for x in previous["GBP"] if x["id"]==ident)
            current=next(x for x in out["GBP"] if x["id"]==ident)
            obs=dict(zip(current["dates"],current["values"]))
            need(all(d in obs and abs(obs[d]-v)<=1e-8 for d,v in zip(prior["dates"],prior["values"])),"private history rollback or revision")
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".macro-",dir=dest.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as file:json.dump(out,file,ensure_ascii=False,indent=2);file.write("\n")
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    print(json.dumps({"status":"PRIVATE_STUDY_REFRESHED","series":receipt["series"]},sort_keys=True))
def handler(dest,port):
    class PrivateHandler(SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT),**kwargs)
        def allowed_host(self):return self.headers.get("Host") in (f"127.0.0.1:{port}",f"localhost:{port}") and self.headers.get("Sec-Fetch-Site")!="cross-site"
        def do_GET(self):
            if not self.allowed_host():self.send_error(403);return
            super().do_GET()
        def do_HEAD(self):
            if not self.allowed_host():self.send_error(403);return
            super().do_HEAD()
        def translate_path(self,path):
            p=Path(super().translate_path(path)).resolve()
            if p==ROOT/MACRO:return str(dest)
            if p.is_relative_to(ROOT) and (p.is_relative_to(ROOT/"site") or p.is_relative_to(ROOT/"live_data") or p.is_relative_to(ROOT/"payload")) and not any(part.startswith(".") for part in p.relative_to(ROOT).parts):return str(p)
            return str(ROOT/".private-study-not-served")
        def list_directory(self,path):self.send_error(403);return None
        def end_headers(self):
            self.send_header("Cache-Control","no-store")
            self.send_header("Cross-Origin-Resource-Policy","same-origin")
            super().end_headers()
    return PrivateHandler
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--private-file",type=Path,default=Path.home()/".fx-quant-personal"/"MACRO_SERIES.json");p.add_argument("--serve",action="store_true");p.add_argument("--port",type=int,default=8765);a=p.parse_args()
    dest=private_path(a.private_file)
    refresh(dest)
    if a.serve:
        print(f"Private local study: http://127.0.0.1:{a.port}/site/fx-quant-v2/",flush=True)
        with ThreadingHTTPServer(("127.0.0.1",a.port),handler(dest,a.port)) as server:server.serve_forever()
if __name__=="__main__":main()
