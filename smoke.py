"""Exercise every MCP tool against real, synthetic media in a temporary folder."""
from pathlib import Path
import json, tempfile, subprocess as sp, sys, time, base64

home = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    def run(*args):
        return sp.check_output(args, cwd=root)
    run("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=320x180:r=30:d=3",
        "-f","lavfi","-i","sine=d=3","a clip.mp4")
    run("ffmpeg","-v","error","-f","lavfi","-i","color=red:s=180x320:r=30:d=2","b.mp4")
    server=sp.Popen([sys.executable,home/"agent.py",root],stdin=sp.PIPE,stdout=sp.PIPE,text=True)
    def rpc(method, **params):
        server.stdin.write(json.dumps(dict(jsonrpc="2.0",id=1,method=method,params=params))+"\n")
        server.stdin.flush()
        return json.loads(server.stdout.readline())["result"]
    def call(name, bad=False, **args):
        result=rpc("tools/call",name=name,arguments=args)
        assert bool(result.get("isError"))==bad, result
        if bad:
            return
        block=result["content"][0]
        if "data" in block:
            return base64.b64decode(block["data"])
        return json.loads(block["text"])
    try:
        assert rpc("initialize")["serverInfo"]["name"]=="oneg"
        assert len(rpc("tools/list")["tools"])==10
        assert len(call("media"))==2
        project={"clips":[{"src":"a clip.mp4","start_ms":200,"end_ms":2200,"speed":200,"look":"mono"},
                          {"src":"b.mp4","speed":50,"end_ms":1000}]}
        call("save",project=project,output="cut.json")
        assert json.loads((root/"cut.json").read_bytes())==project
        assert call("plan",project=project)["shots"][1]["offset_ms"]==1000
        t=time.monotonic()
        call("render",project=project,output="out.mp4")
        print("3s 720p encode:", round(time.monotonic()-t,3),"s")
        probe=call("probe",src="out.mp4")
        assert [x["codec_name"] for x in probe["streams"]]==["h264","aac"]
        assert all(abs(float(x["duration"])-3)<.04 for x in probe["streams"])
        assert call("scenes",src="out.mp4")["clips"][1]["start_ms"]==1000
        assert call("sheet",src="out.mp4")[:2]==b"\xff\xd8"
        for style in ["ember","orbit","pulse","steel"]:
            plate=call("plate",style=style,title="ONEG",output=style+".mp4")
            assert float(call("probe",src=plate["src"])["format"]["duration"])==3
        graphics=call("graphics")
        call("preview",project={"clips":[dict(src="a clip.mp4",graphic=g,text="ONEG",end_ms=500)
                                        for g in graphics]},output="draft.mp4")
        assert call("probe",src="draft.mp4")["streams"][0]["width"]==640
        call("render",bad=True,project=project,output="out.mp4")
        call("probe",bad=True,src="../secret.mp4")
        for changes in [dict(speed=0),dict(end_ms=5000),dict(typo=1),dict(text="x:y"),dict(graphic="unknown")]:
            call("plan",bad=True,project={"clips":[dict(src="b.mp4",**changes)]})
        print("PASS: MCP, edits, stream timing, graphics, sheet, scene cut, validation")
    finally:
        server.stdin.close()
        server.wait(timeout=5)
