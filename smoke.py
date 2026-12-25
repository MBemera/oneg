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
        assert len(rpc("tools/list")["tools"])==34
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
        for changes in [dict(speed=0),dict(end_ms=5000),dict(typo=1),dict(text="x\ny"),dict(graphic="unknown")]:
            call("plan",bad=True,project={"clips":[dict(src="b.mp4",**changes)]})
        assert call("load", filename="cut.json")["clips"][0]["speed"]==200
        assert call("frame",src="out.mp4",at_ms=200)[:2]==b"\xff\xd8"
        assert call("verify",src="out.mp4",project=project)["ok"]
        assert not call("verify",src="draft.mp4",project=project)["ok"]
        fit=call("fit",project=project,target_ms=1500)
        assert fit["duration_ms"]==1500
        assert call("compare",before=project,after=fit["project"])["after_ms"]==1500
        operations=[dict(op="split",index=0,at_ms=1200),dict(op="remove",index=1),
                    dict(op="duplicate",index=1),dict(op="move",index=2,to=0),
                    dict(op="set",index=0,values={"look":"mirror"})]
        edit=call("edit",project=project,operations=operations)["project"]
        assert len(edit["clips"])==3 and edit["clips"][0]["look"]=="mirror"
        call("edit",bad=True,project=project,operations=operations+[dict(op="remove",index=99)])
        call("fit",bad=True,project=project,target_ms=5000)
        run("ffmpeg","-v","error","-f","lavfi","-i","color=black:s=320x180:r=30:d=3",
            "-f","lavfi","-i","sine=d=3","-af","volume=enable='between(t,1,2)':volume=0","pause.mp4")
        report=call("inspect",src="pause.mp4")
        assert report["black_ms"] and report["frozen_ms"] and report["silence_ms"],report
        cut=call("tighten",project={"clips":[{"src":"pause.mp4"}]},noise_db=-36,minimum_ms=500,padding_ms=80)
        assert 780<cut["removed_ms"]<900,cut
        assert call("tighten",project={"clips":[{"src":"b.mp4"}]},noise_db=-36,minimum_ms=500,padding_ms=80)["removed_ms"]==0
        call("load",bad=True,filename="../cut.json")
        import workflow,os
        original=os.getcwd()
        try:
            os.chdir(root)
            token=workflow.action("request",dict(project=project,brief="Shorten"))["id"]
            assert call("inbox")[0]["id"]==token
            assert call("locate",project=project,at_ms=1000)["source_ms"]==0
            assert call("extract_range",project=project,start_ms=500,end_ms=1500)["duration_ms"]==1000
            call("locate",bad=True,project=project,at_ms=3000)
            call("reply",id=token,text="Keep the start?",at_ms=200)
            workflow.action("message",dict(id=token,text="Yes",at_ms=350))
            ctx=call("context",id=token)
            assert [m["author"] for m in ctx["messages"]]==["editor","agent","editor"]
            assert ctx["messages"][-1]["at_ms"]==350
            call("propose",id=token,summary="Cut in half",project=fit["project"])
            call("reply",bad=True,id=token,text="late",at_ms=0)
            call("propose",bad=True,id=token,summary="Late change",project=edit)
            assert call("status",id=token)["state"]=="ready"
            workflow.action("accepted",{"id":token})
            assert call("status",id=token)["state"]=="accepted" and not call("inbox")
        finally:
            os.chdir(original)
        if os.name=="posix":
            first=call("enqueue",project=project,mode="render",output="async.mp4")
            late=call("enqueue",project=project,mode="preview",output="later.mp4")
            call("enqueue",bad=True,project=project,mode="render",output="async.mp4")
            assert call("cancel",id=late["id"])["state"] in ("cancelled","cancelling")
            for _ in range(300):
                state=call("job",id=first["id"])
                if state["state"]=="complete":
                    break
                time.sleep(.05)
            assert state["state"]=="complete",state
            assert not (root/"later.mp4").exists()
            assert call("verify",project=project,src="async.mp4")["ok"]
        assert len(call("typography")["styles"])==4
        base={"clips":[{"src":"a clip.mp4","start_ms":200,"end_ms":2200,"speed":200}]}
        settings=dict(position="center",color="white",motion="punch",style="bolditalic")
        words=call("kinetic",project=base,index=0,text="HELLO WORLD",**settings)["project"]
        assert words["clips"][0]["cues"][1]["start_ms"]==1200
        call("export_srt",project=words,output="titles.srt")
        assert "00:00:00,500 --> 00:00:01,000" in (root/"titles.srt").read_text()
        call("export_srt",bad=True,project=words,output="titles.srt")
        imported=call("import_srt",project={"clips":[{"src":"a clip.mp4"}]},index=0,filename="titles.srt",**settings)["project"]
        assert call("select_text",project=imported,query="WORLD",padding_ms=0)["duration_ms"]==500
        split=call("edit",project=words,operations=[{"index":0,"op":"split","at_ms":1200}])["project"]
        call("export_srt",project=split,output="split.srt")
        assert (root/"split.srt").read_bytes()==(root/"titles.srt").read_bytes()
        call("import_srt",bad=True,project=base,index=0,filename="../titles.srt",**settings)
        cues=[dict(start_ms=200+i*500,end_ms=700+i*500,text="It's 100%: A, B!",style=style,motion=motion)
              for i,(style,motion) in enumerate(zip(call("typography")["styles"],call("typography")["motions"]))]
        all_styles=call("captions",project=base,index=0,cues=cues)["project"]
        call("render",project=all_styles,output="type.mp4")
        assert call("verify",project=all_styles,src="type.mp4")["ok"]
        call("captions",bad=True,project=base,index=0,cues=cues+cues)
        for change in [dict(style="bad"),dict(text="🙃"),dict(color="red,box"),dict(unknown=True)]:
            call("captions",bad=True,project=base,index=0,cues=[{**cues[0],**change}])
        print("PASS: MCP, edits, stream timing, graphics, sheet, scene cut, validation")
    finally:
        server.stdin.close()
        server.wait(timeout=5)
