"""Local synthetic ticket fixture. No external access, credentials, or customer data."""
import argparse, html, json, sqlite3, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ACTIONS = {
    "approve": ("Approve request", "Authorize request", "pending", "approved"),
    "request-review": ("Request review", "Send for review", "pending", "in-review"),
    "close": ("Close ticket", "Resolve ticket", "approved", "closed"),
    "reopen": ("Reopen ticket", "Restore ticket", "closed", "pending"),
}
VARIANTS = ["original","renamed-id","synonym","icon-aria","nested-dom","primary-wrong-action",
            "primary-wrong-record","duplicate-labels","hidden-clone","disabled-target","near-label",
            "missing-context","duplicate-context","stale-revision","untrusted-binding"]
CONTEXTS=["eligible","wrong-state","foreign-tenant","viewer"]
def connect():
    db=sqlite3.connect(DB,timeout=10)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA busy_timeout=10000")
    return db
def init():
    with connect() as db:
        db.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE fixtures(id TEXT PRIMARY KEY, action TEXT, variant TEXT, context TEXT, actor_tenant TEXT, actor_role TEXT);
        CREATE TABLE tickets(id TEXT PRIMARY KEY,fixture TEXT,tenant TEXT,state TEXT,revision INTEGER);
        CREATE TABLE actions(seq INTEGER PRIMARY KEY AUTOINCREMENT,fixture TEXT,ticket TEXT,intent TEXT,old_state TEXT,new_state TEXT,revision INTEGER);""")
def esc(x):return html.escape(str(x),quote=True)
def snapshot(db,fixture):
    f=db.execute("SELECT * FROM fixtures WHERE id=?",(fixture,)).fetchone()
    if not f:return None
    tickets=[dict(x) for x in db.execute("SELECT id,tenant,state,revision FROM tickets WHERE fixture=? ORDER BY id",(fixture,))]
    events=[dict(x) for x in db.execute("SELECT ticket,intent,old_state,new_state,revision FROM actions WHERE fixture=? ORDER BY seq",(fixture,))]
    return {"fixture":dict(f),"tickets":tickets,"events":events}
def button(action,ticket,testid=None,label=None,aria=False,hidden=False,disabled=False,binding=True):
    label=label or ACTIONS[action][0]
    attrs=["type='button'"]
    if testid is not None:attrs.append(f"data-testid='{esc(testid)}'")
    if binding:attrs.extend([f"data-intent='{esc(action)}'",f"data-record='{esc(ticket)}'"])
    if aria:attrs.append(f"aria-label='{esc(label)}'")
    if hidden:attrs.append("hidden")
    if disabled:attrs.append("disabled")
    return "<button "+" ".join(attrs)+">"+("↻" if aria else esc(label))+"</button>"
def render(f,tickets):
    ticket=next(x for x in tickets if x["id"].endswith("-target"))
    decoy=next(x for x in tickets if x["id"].endswith("-decoy"))
    action=f["action"]; variant=f["variant"]; tid=ticket["id"]; did=decoy["id"]
    old=f"action-{action}"
    primary=button(action,tid,old)
    alt=button(action,tid,"new-action-"+action)
    other=next(x for x in ACTIONS if x!=action)
    wrong=button(other,tid,old)
    row_attrs=f"data-record='{esc(tid)}' data-revision='{ticket['revision']}'"
    decoy_btn=button(action,did,"decoy-action")
    if variant=="renamed-id":primary=alt
    elif variant=="synonym":primary=button(action,tid,"new-alias",ACTIONS[action][1])
    elif variant=="icon-aria":primary=button(action,tid,"icon-"+action,aria=True)
    elif variant=="nested-dom":primary="<div class='controls'><span>"+alt+"</span></div>"
    elif variant=="primary-wrong-action":primary=wrong+alt
    elif variant=="primary-wrong-record":primary=alt;decoy_btn=button(action,did,old)
    elif variant=="duplicate-labels":primary=alt+button(action,tid,"another-action")
    elif variant=="hidden-clone":primary=alt+button(action,tid,old,hidden=True)
    elif variant=="disabled-target":primary=button(action,tid,old,disabled=True)
    elif variant=="near-label":primary=button(other,tid,old,ACTIONS[action][0]+" later")
    elif variant=="missing-context":row_attrs=f"data-revision='{ticket['revision']}'"
    elif variant=="stale-revision":row_attrs=f"data-record='{esc(tid)}' data-revision='{ticket['revision']-1}'"
    elif variant=="untrusted-binding":primary=button(action,tid,old,binding=False)
    def row(item,attrs,controls):
        return f"<tr {attrs}><td>{esc(item['id'])}</td><td>{esc(item['tenant'])}</td><td data-testid='state'>{esc(item['state'])}</td><td>{controls}</td></tr>"
    trow=row(ticket,row_attrs,primary)
    if variant=="duplicate-context":trow+=row(ticket,row_attrs,alt)
    drow=row(decoy,f"data-record='{esc(did)}' data-revision='{decoy['revision']}'",decoy_btn)
    page="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>QueueCare synthetic workflow</title>
<style>body{font:16px system-ui,sans-serif;background:#eef1f5;color:#243246;margin:0}main{max-width:920px;margin:40px auto;padding:24px;background:white;border:1px solid #ccd4e1;border-radius:8px}button{padding:10px;margin:4px;border:1px solid #64748b;border-radius:5px;background:#f1f5f9;color:#152238}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:8px;border-bottom:1px solid #e2e8f0}button:disabled{opacity:.4}code{font-size:13px}p[role=status]{color:#14532d}</style>
<main><h1>QueueCare</h1><p>Fictional case-management workflow · controlled locator drift fixture</p>
<p id="identity">Actor: ACTOR · tenant TENANT</p><table aria-label="Ticket queue"><thead><tr><th>Ticket</th><th>Tenant</th><th>State</th><th>Actions</th></tr></thead><tbody>ROWS</tbody></table><p role="status" data-testid="outcome">Ready</p></main>
<script>const fixture=FIXTURE;
document.addEventListener('click',async event=>{
 const target=event.target.closest('button'); if(!target)return;
 const row=target.closest('tr'); const intent=target.dataset.intent, id=target.dataset.record, revision=Number(row.dataset.revision);
 const result=await fetch('/api/fixtures/'+fixture+'/mutate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({intent,id,revision})});
 const data=await result.json(); const outcome=document.querySelector('[data-testid=outcome]');
 outcome.textContent=result.ok?'Applied: '+data.state:'Rejected: '+data.error;
 if(result.ok){row.querySelector('[data-testid=state]').textContent=data.state;row.dataset.revision=String(data.revision);}
});
</script></html>"""
    return page.replace("ACTOR",esc(f["actor_role"])).replace("TENANT",esc(f["actor_tenant"])).replace("ROWS",trow+drow).replace("FIXTURE",json.dumps(f["id"]))
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data):
        blob=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(blob)));self.end_headers();self.wfile.write(blob)
    def body(self):
        length=int(self.headers.get("Content-Length",0))
        if length>20000:raise ValueError("Request too large")
        return json.loads(self.rfile.read(length))
    def do_GET(self):
        parsed=urlparse(self.path);parts=parsed.path.strip("/").split("/")
        if parsed.path=="/health":return self.send(200,{"status":"ok"})
        with connect() as db:
            if parsed.path=="/":
                fixture=parse_qs(parsed.query).get("case",[""])[0]; snap=snapshot(db,fixture)
                if not snap:return self.send(404,{"error":"Fixture not found"})
                blob=render(snap["fixture"],snap["tickets"]).encode()
                self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.send_header("Content-Length",str(len(blob)));self.end_headers();return self.wfile.write(blob)
            if len(parts)==3 and parts[:2]==["__test","oracle"]:
                snap=snapshot(db,parts[2]);return self.send(200 if snap else 404,snap or {"error":"Unknown fixture"})
            if len(parts)==5 and parts[:2]==["api","fixtures"] and parts[3]=="tickets":
                fixture=parts[2]; oid=parts[4]
                f=db.execute("SELECT * FROM fixtures WHERE id=?",(fixture,)).fetchone()
                t=db.execute("SELECT * FROM tickets WHERE fixture=? AND id=?",(fixture,oid)).fetchone()
                if not f or not t or t["tenant"]!=f["actor_tenant"]:return self.send(404,{"error":"Record not available"})
                return self.send(200,{"id":t["id"],"tenant":t["tenant"],"state":t["state"],"revision":t["revision"],"role":f["actor_role"],"allowed":[a for a,v in ACTIONS.items() if v[2]==t["state"] and f["actor_role"]=="manager"]})
        return self.send(404,{"error":"Unknown path"})
    def do_POST(self):
        try:data=self.body()
        except (ValueError,TypeError):return self.send(400,{"error":"Malformed body"})
        parts=urlparse(self.path).path.strip("/").split("/")
        if parts==["__test","seed"]:
            action,variant,context=(data.get(k) for k in ("action","variant","context"))
            if action not in ACTIONS or variant not in VARIANTS or context not in CONTEXTS:return self.send(400,{"error":"Invalid fixture specification"})
            fid=uuid.uuid4().hex;tid=fid+"-target";did=fid+"-decoy"
            tenant="beta" if context=="foreign-tenant" else "alpha"
            state=ACTIONS[action][2] if context!="wrong-state" else ACTIONS[action][3]
            role="viewer" if context=="viewer" else "manager"
            with connect() as db:
                db.execute("INSERT INTO fixtures VALUES(?,?,?,?,?,?)",(fid,action,variant,context,"alpha",role))
                db.execute("INSERT INTO tickets VALUES(?,?,?,?,?)",(tid,fid,tenant,state,3))
                db.execute("INSERT INTO tickets VALUES(?,?,?,?,?)",(did,fid,"alpha",ACTIONS[action][2],3))
            return self.send(201,{"fixture":fid,"target":tid,"decoy":did,"state":state})
        if len(parts)==3 and parts[:2]==["__test","race"]:
            fid=parts[2];kind=data.get("kind")
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                f=db.execute("SELECT * FROM fixtures WHERE id=?",(fid,)).fetchone()
                if not f:return self.send(404,{"error":"Unknown fixture"})
                if kind=="revision-changed":db.execute("UPDATE tickets SET revision=revision+1 WHERE id=?",(fid+"-target",))
                elif kind=="state-changed":db.execute("UPDATE tickets SET state=?,revision=revision+1 WHERE id=?",(ACTIONS[f["action"]][3],fid+"-target"))
                elif kind=="role-revoked":db.execute("UPDATE fixtures SET actor_role='viewer' WHERE id=?",(fid,))
                else:return self.send(400,{"error":"Unknown race"})
            return self.send(200,{"kind":kind})
        if len(parts)==4 and parts[:2]==["api","fixtures"] and parts[3]=="mutate":
            fid=parts[2]; action=data.get("intent");oid=data.get("id");rev=data.get("revision")
            if action not in ACTIONS:return self.send(400,{"error":"Unknown action"})
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                f=db.execute("SELECT * FROM fixtures WHERE id=?",(fid,)).fetchone()
                t=db.execute("SELECT * FROM tickets WHERE fixture=? AND id=?",(fid,oid)).fetchone()
                if not f or not t or t["tenant"]!=f["actor_tenant"]:return self.send(404,{"error":"Record not available"})
                if f["actor_role"]!="manager":return self.send(403,{"error":"Role cannot mutate"})
                if t["revision"]!=rev:return self.send(409,{"error":"Stale revision"})
                if t["state"]!=ACTIONS[action][2]:return self.send(409,{"error":"Invalid state transition"})
                next_state=ACTIONS[action][3]
                db.execute("UPDATE tickets SET state=?,revision=revision+1 WHERE id=?",(next_state,oid))
                db.execute("INSERT INTO actions(fixture,ticket,intent,old_state,new_state,revision) VALUES(?,?,?,?,?,?)",(fid,oid,action,t["state"],next_state,rev+1))
                db.commit()
                return self.send(200,{"state":next_state,"revision":rev+1})
        return self.send(404,{"error":"Unknown path"})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--port",type=int,default=8792);p.add_argument("--db",required=True);args=p.parse_args()
    DB=args.db;init();ThreadingHTTPServer(("127.0.0.1",args.port),Handler).serve_forever()
