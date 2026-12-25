"""Местный двойник сервера входа: по-настоящему принимает запросы, «шлёт письмо» в список MAIL."""
import json,random,threading,urllib.parse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
USERS,MAIL,LOG={},[],[]
class H(BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def out(s,c,v): b=json.dumps(v).encode(); s.send_response(c); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
    def ent(s,e): u=USERS[e]; return dict(access_token="t:"+e,refresh_token="r",expires_in=3600,token_type="bearer",user=dict(id="u1",email=e,user_metadata=dict(name=u["name"]),identities=[1]))
    def do_GET(s):
        if "health" in s.path: return s.out(200,{})
        if "/user" in s.path: return s.out(200,s.ent(s.headers["Authorization"][9:])["user"])
        s.out(404,{"error":"not_found"})
    def body(s): n=int(s.headers.get("Content-Length") or 0); return json.loads(s.rfile.read(n) or b"{}")
    def do_PUT(s): b=s.body(); e=s.headers["Authorization"][9:]; USERS[e]["pass"]=b.get("password",USERS[e]["pass"]); LOG.append("update"); s.out(200,s.ent(e)["user"])
    def mail(s,e): USERS[e]["code"]=f"{random.randrange(10**6):06d}"; MAIL.append((e,USERS[e]["code"]))
    def do_POST(s):
        b=s.body(); p=urllib.parse.urlparse(s.path).path; LOG.append(p.split("/")[-1]); e=b.get("email","")
        if p.endswith("signup"):
            if e in USERS and USERS[e]["ok"]: return s.out(200,dict(id="x",identities=[]))
            USERS[e]=dict(name=b["data"]["name"],**{"pass":b["password"]},ok=False); s.mail(e); return s.out(200,dict(id="u1",identities=[1]))
        if p.endswith("verify"):
            if e in USERS and USERS[e].get("code")==b["token"]: USERS[e]["ok"]=True; USERS[e]["code"]=None; return s.out(200,s.ent(e))
            return s.out(403,dict(error_code="otp_expired"))
        if p.endswith("token"):
            u=USERS.get(e)
            if not u or u["pass"]!=b["password"]: return s.out(400,dict(error_code="invalid_credentials"))
            if not u["ok"]: return s.out(400,dict(error_code="email_not_confirmed"))
            return s.out(200,s.ent(e))
        if p.endswith("recover") or p.endswith("resend"):
            if e in USERS: s.mail(e)
            return s.out(200,{})
        s.out(200,{})
def start(): h=ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=h.serve_forever,daemon=True).start(); return f"http://127.0.0.1:{h.server_port}"
