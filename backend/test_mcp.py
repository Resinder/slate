"""Self-check for the tools that assistants use (/api/v1/mcp), with the fake engines of test_film.py. Run: python test_mcp.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_api import *
import base64, mcp
AT=V+"/mcp"; NEW=mcp.NOW; OLD=mcp.BEFORE[0]; FAR={"peer":"192.168.1.7","host":"192.168.1.5:7860"}

def rpc(method, params=None, new=False, status=200, id=1, headers={}, **k):
    """One message, as a client of the newest version (new) or of an older one sends it: its answer without the envelope."""
    params=dict(params or {}); heads={"mcp_protocol_version":OLD}
    if new:
        params["_meta"]={mcp.META+"protocolVersion":NEW,mcp.META+"clientInfo":{"name":"t","version":"1"},mcp.META+"clientCapabilities":{}}
        heads={"mcp_protocol_version":NEW,"mcp_method":method,**({"mcp_name":params["name"]} if "name" in params else {})}
    heads={a:b for a,b in {**heads,**headers}.items() if b is not None}
    s,d=ask("POST",AT,{"jsonrpc":"2.0","id":id,"method":method,"params":params},**heads,**k); assert s==status and d["jsonrpc"]=="2.0" and d["id"]==id and ("result" in d)!=("error" in d),(s,d)
    return d.get("result",d.get("error"))
def use(name, new=True, wrong=False, **given):
    r=rpc("tools/call",{"name":name,"arguments":given},new); assert r.get("isError",False)==wrong and ("resultType" in r)==new,r
    text=r["content"][0]["text"]; return text if wrong else (json.loads(text),r["content"][1:])

def test_protocol():
    # the newest version: every request says all of it, in the headers too
    d=rpc("server/discover",new=True); assert d["supportedVersions"]==[NEW] and d["capabilities"]=={"tools":{}} and d["resultType"]=="complete" and d["_meta"][mcp.META+"serverInfo"]["name"]=="slate-studio" and f"127.0.0.1:7860{V}/files" in d["instructions"],d
    tools=rpc("tools/list",new=True); assert tools["ttlMs"] and tools["cacheScope"]=="public" and tools["resultType"]=="complete"
    call={"name":"list_jobs","arguments":{}}
    for wrong in ({"mcp_protocol_version":OLD},{"mcp_protocol_version":None},{"mcp_method":"tools/list"},{"mcp_method":None},{"mcp_name":"make_film"},{"mcp_name":None},{"mcp_name":"=?base64?%%?="}): assert rpc("tools/call",call,True,400,headers=wrong)["code"]==-32020,wrong
    assert rpc("tools/call",call,True,headers={"mcp_name":"=?base64?"+base64.b64encode(b"list_jobs").decode()+"?="})["content"]
    e=rpc("tools/list",{},False,400,headers={"mcp_protocol_version":NEW}); assert e["code"]==-32020,e   # the header alone is not enough
    s,d=ask("POST",AT,{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{"_meta":{mcp.META+"protocolVersion":"2099-01-01"}}},mcp_protocol_version="2099-01-01",mcp_method="tools/list"); assert s==400 and d["error"]["code"]==-32022 and d["error"]["data"]=={"supported":[NEW],"requested":"2099-01-01"},d
    assert rpc("initialize",new=True,status=404)["code"]==-32601 and rpc("prompts/list",new=True,status=404)["code"]==-32601

    # the versions before it: a greeting first, and no word of the new ones
    for asked,got in ((OLD,OLD),("2025-06-18","2025-06-18"),("2024-11-05",OLD),(NEW,OLD)):
        d=rpc("initialize",{"protocolVersion":asked,"capabilities":{},"clientInfo":{"name":"t","version":"1"}},headers={"mcp_protocol_version":None}); assert d["protocolVersion"]==got and d["serverInfo"]["name"]=="slate-studio" and d["instructions"] and "resultType" not in d,d
    assert ask("POST",AT,{"jsonrpc":"2.0","method":"notifications/initialized"},mcp_protocol_version=OLD)==(202,b"")
    assert rpc("ping",id="a")=={} and rpc("tools/list")=={"tools":tools["tools"]} and rpc("prompts/list")["code"]==-32601 and rpc("tools/list",status=400,headers={"mcp_protocol_version":"2020-01-01"})["code"]==-32022

    # what is no message at all
    for raw,code in ((b"{",-32700),(b"[]",-32600),(b'{"id":1,"method":"ping"}',-32600),(b'{"jsonrpc":"2.0","id":null,"method":"ping"}',-32600),(b'{"jsonrpc":"2.0","id":1,"method":5}',-32600),(b'{"jsonrpc":"2.0","id":1,"method":"ping","params":[1]}',-32602)):
        s,d=ask("POST",AT,raw=[raw]); assert (s,d["error"]["code"])==(400,code),(raw,d)
    for bad in ({"name":"nothing"},{"name":["x"]},{"name":"list_jobs","arguments":[1]}): assert rpc("tools/call",bad)["code"]==-32602,bad
    for m in ("GET","DELETE"): refused(405,"method_not_allowed",ask(m,AT))

    # who gets in is the business of the API
    refused(403,"forbidden",ask("POST",AT,{},origin="https://evil.example")); refused(403,"forbidden",ask("POST",AT,{},**FAR))
    most=A.MAX_JSON; A.MAX_JSON=100; refused(413,"too_large",ask("POST",AT,raw=[b" "*80]*2)); A.MAX_JSON=most
    server.restart=lambda: None; key=ask("POST","/setup/api/keys",{"name":"claude"})[1]["key"]; ask("POST","/setup/api",{"on":True}); bearer={"authorization":"Bearer "+key}
    d=rpc("initialize",**FAR,headers=bearer); assert "http://192.168.1.5:7860/api/v1/files" in d["instructions"],d; refused(403,"forbidden",ask("POST",AT,{},**FAR,authorization="Bearer x")); ask("POST","/setup/api",{"on":False})
    print("mcp protocol OK")

def test_tools():
    tools={t["name"]:t for t in mcp.LIST}; assert set(tools)==set(mcp.TOOLS) and all(re.fullmatch("[a-z_]{1,64}",n) for n in tools)
    for t in tools.values():
        s=t["inputSchema"]; assert s["type"]=="object" and t["description"] and set(s["required"])<=set(s["properties"]) and "callback" not in s["properties"] and "$defs" not in s,t
    assert "/options" not in json.dumps(mcp.LIST) and tools["make_clip"]["inputSchema"]["required"]==["kind"] and tools["make_dub"]["inputSchema"]["required"]==["start","to","sure"] and tools["get_job"]["annotations"]["readOnlyHint"] and not tools["make_film"]["annotations"]["readOnlyHint"]
    # everything that can be ordered with a call can be ordered here
    kinds={k for m in mcp.MAKE.values() for k in mcp.get_args(m.model_fields["kind"].annotation)}; assert kinds==set(json.loads(json.dumps(api("GET",V+"/openapi.json")["paths"][V+"/jobs"]["post"]["requestBody"]))["content"]["application/json"]["schema"]["discriminator"]["mapping"]),kinds

    j,_=use("make_clip",kind="image",prompt="a cup",**SMALL); a=j["id"]; assert j["status"]=="queued"
    j,seen=use("get_job",id=a); assert j["status"]=="done" and j["files"][0]["url"].endswith(f"{V}/files/{a}.png"),j
    im=cv2.imdecode(np.frombuffer(base64.b64decode(seen[0]["data"]),np.uint8),1); assert seen[0]["type"]=="image" and max(im.shape)<=640,im.shape
    big=np.zeros((900,1800,4),np.uint8); big[:,:900]=(0,0,255,255); cv2.imencode(".png",big)[1].tofile(OUT/"abcabcabcabc.png"); im=cv2.imdecode(np.frombuffer(base64.b64decode(mcp.glance([{"name":"abcabcabcabc.png","type":"image"}])[0]["data"]),np.uint8),1)
    assert im.shape==(320,640,3) and im[100,100,2]>240 and abs(int(im[100,600,1])-200)<4,im.shape; (OUT/"abcabcabcabc.png").unlink()   # what is clear is light grey

    # a result goes into the next job by the id of its job, and stays as it is
    at=(OUT/f"{a}.png").stat().st_mtime; j,_=use("make_clip",new=False,kind="video",prompt="it moves",start=a,**SMALL); j,seen=use("get_job",new=False,id=j["id"]); assert (j["status"],j["files"][0]["type"],seen)==("done","video",[]) and (OUT/f"{a}.png").stat().st_mtime==at,j
    f=j["id"]; j,_=use("make_film",prompt="a robot",scenes=1,settings=SMALL); film_=j["id"]
    while (j:=use("get_job",id=film_)[0])["status"] in ("queued","running"): pass
    assert j["status"]=="done" and A.upload(film_).name==j["files"][0]["name"] and A.upload(f).suffix==".mp4",j

    HOLD.clear(); j,_=use("make_clip",kind="video",prompt="a",**SMALL); t=time.time(); assert use("get_job",id=j["id"],wait=1)[0]["status"]=="running" and .9<time.time()-t<4
    use("stop_job",id=j["id"]); assert use("get_job",id=j["id"])[0]["status"]=="cancelled"; HOLD.set(); assert use("list_jobs",limit=2)[0]["jobs"][0]["id"]==j["id"]
    o,_=use("get_options"); assert o["looks"] and o["voices"] is not None and "poses" not in o and "missing" in o

    # what is wrong with a call is told to the assistant, in words it knows
    for name,given,word in (("make_clip",{"kind":"image","prompt":"x","shot":"huge"},"get_options lists"),("make_clip",{"prompt":"x"},"kind"),("make_film",{},"prompt"),("make_film",{"prompt":"x","kind":"dub"},"kind"),("make_logo",{"colour":"red"},"colour"),("get_job",{"id":"nope"},"no such job"),
        ("get_job",{"id":a,"wait":60},"45"),("make_clip",{"kind":"image","prompt":"x","start":"0"*12},"no finished job"),("make_dub",{"start":f,"to":"tr"},"sure"),("get_workflow",{"id":"0"*12},"")): said=use(name,wrong=True,**given); assert word in said and "/options" not in said,(name,said)
    real=server.models; server.models=lambda: 1/0; assert "Its window" in use("get_options",wrong=True); server.models=real
    print("mcp tools OK")

if __name__ == "__main__":
    fake_engines(); planner.LLM_BASE="http://127.0.0.1:9/v1"; P.picture=lambda *a,**k: TMP/"in"/P.first_frame(a[0],*a[1:4],"pic")  # nobody listens on port 9
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="critical"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    try: test_protocol(); test_tools()
    finally: shutil.rmtree(TMP,ignore_errors=True); shutil.rmtree(config.DATA.parent,ignore_errors=True)
