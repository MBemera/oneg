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

        # CLI ergonomics: help, version, studio.py --help and missing folder
        oneg_bin = str(home / "oneg")
        for flag in ("help", "-h", "--help"):
            r = sp.run([oneg_bin, flag], cwd=root, capture_output=True, text=True)
            assert r.returncode == 0 and "scenes VIDEO [THRESHOLD]" in r.stdout, (flag, r.returncode, r.stdout)
        for flag in ("version", "-V", "--version"):
            r = sp.run([oneg_bin, flag], cwd=root, capture_output=True, text=True)
            assert r.returncode == 0 and r.stdout.strip() == "oneg 0.3.0", (flag, r.returncode, r.stdout)
        r = sp.run([sys.executable, str(home / "studio.py"), "--help"], capture_output=True, text=True)
        assert r.returncode == 0 and "usage:" in r.stdout.lower(), (r.returncode, r.stdout, r.stderr)
        r = sp.run([sys.executable, str(home / "studio.py"), str(root / "no_such_folder")], capture_output=True, text=True)
        assert r.returncode != 0 and "Traceback" not in r.stderr, (r.returncode, r.stderr)

        # Duplicate JSON key vs malformed JSON
        dup_json = '{"clips":[{"src":"b.mp4","volume":50,"volume":80}]}'
        r = sp.run([oneg_bin, "plan", "-"], input=dup_json, cwd=root, capture_output=True, text=True)
        assert r.returncode == 2 and "Duplicate project field" in r.stdout, (r.returncode, r.stdout)
        r = sp.run([oneg_bin, "plan", "-"], input='{"clips":[', cwd=root, capture_output=True, text=True)
        assert r.returncode == 2 and "Invalid project JSON" in r.stdout, (r.returncode, r.stdout)

        # Scene detection threshold and failure stderr
        run("ffmpeg","-v","error","-f","lavfi","-i","color=c=0x606060:s=160x90:r=15:d=1",
            "-f","lavfi","-i","color=c=0x787878:s=160x90:r=15:d=1",
            "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","subtle.mp4")
        default_scenes = json.loads(sp.check_output([oneg_bin, "scenes", "subtle.mp4"], cwd=root, text=True))
        low_scenes = json.loads(sp.check_output([oneg_bin, "scenes", "subtle.mp4", "0.05"], cwd=root, text=True))
        assert len(default_scenes["clips"]) == 1, default_scenes
        assert len(low_scenes["clips"]) == 2 and low_scenes["clips"][1]["start_ms"] == 1000, low_scenes
        assert len(call("scenes", src="subtle.mp4", threshold=0.05)["clips"]) == 2
        r = sp.run([oneg_bin, "scenes", "subtle.mp4", "1.5"], cwd=root, capture_output=True, text=True)
        assert r.returncode == 2 and "threshold" in r.stdout.lower(), (r.returncode, r.stdout)
        r = sp.run([oneg_bin, "scenes", "missing_video.mp4"], cwd=root, capture_output=True, text=True)
        assert r.returncode == 2 and "No such file" in r.stdout, (r.returncode, r.stdout)

        # Rotation metadata: probe, upright render on landscape and portrait canvases, sheet
        run("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=320x180:r=30:d=1","-c:v","libx264","rot_src.mp4")
        run("ffmpeg","-v","error","-display_rotation","90","-i","rot_src.mp4","-c","copy","rotated.mp4")
        rot_probe = call("probe", src="rotated.mp4")
        assert rot_probe["streams"][0]["side_data_list"][0]["rotation"] == 90, rot_probe
        rot_land = {"clips":[{"src":"rotated.mp4"}], "width":320, "height":180, "fps":30}
        call("render", project=rot_land, output="rot_land.mp4")
        ref_land = sp.check_output(
            ["ffmpeg","-v","error","-i","rotated.mp4","-an","-frames:v","1",
             "-vf","scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p",
             "-f","rawvideo","-pix_fmt","rgb24","-"], cwd=root)
        got_land = sp.check_output(
            ["ffmpeg","-v","error","-i","rot_land.mp4","-an","-frames:v","1",
             "-f","rawvideo","-pix_fmt","rgb24","-"], cwd=root)
        # Compare mean absolute pixel difference (lossy H.264 re-encode) to confirm upright orientation
        diff_land = sum(abs(a - b) for a, b in zip(ref_land, got_land)) / len(ref_land)
        assert diff_land < 12.0, f"Rotated landscape frame mismatch: MAD={diff_land}"
        rot_port = {"clips":[{"src":"rotated.mp4"}], "width":180, "height":320, "fps":30}
        call("render", project=rot_port, output="rot_port.mp4")
        rot_port_probe = call("probe", src="rot_port.mp4")
        assert [rot_port_probe["streams"][0]["width"], rot_port_probe["streams"][0]["height"]] == [180, 320]
        assert call("sheet", src="rotated.mp4")[:2] == b"\xff\xd8"

        # Atomic output: deterministic failed render leaves no destination or temp file, retry succeeds
        if os.name == "posix":
            fakebin = root / "fakebin"
            fakebin.mkdir()
            fake_ffmpeg = fakebin / "ffmpeg"
            fake_ffmpeg.write_text('#!/bin/sh\necho "simulated encode error" >&2\nfor last; do :; done\n: > "$last"\nexit 1\n')
            fake_ffmpeg.chmod(0o755)
            env_fail = {**os.environ, "PATH": f"{fakebin}:{os.environ.get('PATH','')}"}
            retry_proj = json.dumps({"clips":[{"src":"b.mp4","end_ms":500}]})
            r = sp.run([oneg_bin, "render", "-", "retry.mp4"], input=retry_proj, cwd=root, env=env_fail, capture_output=True, text=True)
            assert r.returncode == 2 and "simulated encode error" in r.stdout, (r.returncode, r.stdout)
            assert not (root / "retry.mp4").exists(), "Failed render left destination file"
            assert not list(root.glob(".oneg-tmp-*")), "Failed render left temp file"
            r = sp.run([oneg_bin, "render", "-", "retry.mp4"], input=retry_proj, cwd=root, capture_output=True, text=True)
            assert r.returncode == 0 and (root / "retry.mp4").stat().st_size > 0, (r.returncode, r.stdout)

        # Font env override when binary is copied away from repo fonts/
        if os.name == "posix":
            import shutil
            iso = root / "isolated"
            iso.mkdir()
            copied = iso / "oneg"
            shutil.copy2(oneg_bin, copied)
            title_proj = json.dumps({"clips":[{"src":str(root / "b.mp4"),"graphic":"title","text":"HI","end_ms":500}]})
            r = sp.run([str(copied), "plan", "-"], input=title_proj, cwd=iso, capture_output=True, text=True)
            assert r.returncode == 2 and "checked:" in r.stdout, (r.returncode, r.stdout)
            env_font = {**os.environ, "ONEG_FONT": str(home / "fonts" / "Sanguine.ttf")}
            r = sp.run([str(copied), "plan", "-"], input=title_proj, cwd=iso, env=env_font, capture_output=True, text=True)
            assert r.returncode == 0, (r.returncode, r.stdout)

        # Declick default backwards compatibility and active mode
        plan_default = call("plan", project=project)
        plan_zero = call("plan", project={**project, "declick_ms": 0})
        plan_declick = call("plan", project={**project, "declick_ms": 10})
        assert plan_default["args"] == plan_zero["args"]
        assert "afade=" not in " ".join(plan_default["args"])
        assert "afade=" in " ".join(plan_declick["args"])
        call("render", project={**project, "declick_ms": 10}, output="declick.mp4")
        assert call("verify", src="declick.mp4", project={**project, "declick_ms": 10})["ok"]

        # Contiguous same-source splits skip shared declick fades; real cuts keep them
        def graph_of(proj):
            args = call("plan", project=proj)["args"]
            return args[args.index("-filter_complex") + 1]
        def audio_chains(fc):
            return [p for p in fc.split(";") if p.endswith("]") and "[a" in p[-5:]]

        fc_contig = graph_of({
            "declick_ms": 15,
            "clips": [
                {"src": "a clip.mp4", "start_ms": 0, "end_ms": 1000, "look": "clean"},
                {"src": "a clip.mp4", "start_ms": 1000, "end_ms": 2000, "look": "punch"},
                {"src": "a clip.mp4", "start_ms": 2000, "end_ms": 3000, "graphic": "lower", "text": "HI"},
            ],
        })
        ac = audio_chains(fc_contig)
        assert "afade=t=in:" in ac[0] and "afade=t=out:" not in ac[0], ac[0]
        assert "afade=" not in ac[1], ac[1]
        assert "afade=t=in:" not in ac[2] and "afade=t=out:" in ac[2], ac[2]
        assert "atempo=" not in fc_contig, fc_contig
        assert "concat=n=3:v=1:a=0[v];[a0][a1][a2]concat=n=3:v=0:a=1[a]" in fc_contig, fc_contig

        fc_real = graph_of({
            "declick_ms": 15,
            "clips": [
                {"src": "a clip.mp4", "start_ms": 0, "end_ms": 1000},
                {"src": "a clip.mp4", "start_ms": 1200, "end_ms": 2200, "speed": 150},
            ],
        })
        ar = audio_chains(fc_real)
        assert "afade=t=in:" in ar[0] and "afade=t=out:" in ar[0], ar[0]
        assert "afade=t=in:" in ar[1] and "afade=t=out:" in ar[1], ar[1]
        assert "atempo=" not in ar[0] and "atempo=1.5," in ar[1], ar

        # Hard splice of AAC MP4: no inserted >=15ms silence and A/V stays aligned
        import struct
        run("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=320x180:r=30:d=3",
            "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:d=3",
            "-c:v","libx264","-c:a","aac","tone.mp4")
        splice_proj = {
            "width": 320, "height": 180, "fps": 30, "declick_ms": 0,
            "clips": [
                {"src": "tone.mp4", "start_ms": 0, "end_ms": 1217},
                {"src": "tone.mp4", "start_ms": 1500, "end_ms": 2500},
            ],
        }
        call("render", project=splice_proj, output="splice.mp4")
        assert call("verify", src="splice.mp4", project=splice_proj)["ok"]
        sp_probe = call("probe", src="splice.mp4")
        durs = [float(s["duration"]) for s in sp_probe["streams"]]
        assert abs(durs[0] - durs[1]) < 0.05, durs
        pcm_raw = run("ffmpeg","-v","error","-i","splice.mp4","-ac","1","-ar","48000","-f","s16le","-")
        samples = struct.unpack(f"<{len(pcm_raw)//2}h", pcm_raw)
        # Check every 10ms window from 100ms..2100ms has healthy signal (no 15ms silence gap)
        win = 480  # 10ms at 48kHz
        rms_vals = [(sum(x*x for x in samples[i:i+win]) / win) ** 0.5
                    for i in range(4800, 100800, win)]
        med_rms = sorted(rms_vals)[len(rms_vals) // 2]
        assert min(rms_vals) > med_rms * 0.25, f"Silence dip at splice: min={min(rms_vals):.1f} med={med_rms:.1f}"

        # Punch look: shadow-preserving curve filter and dark-frame luma check
        fc_punch = graph_of({"clips": [{"src": "b.mp4", "end_ms": 500, "look": "punch"}]})
        assert "curves=" in fc_punch and "saturation=1.25" in fc_punch, fc_punch
        assert "eq=contrast=1.12:saturation=1.25" not in fc_punch, fc_punch
        run("ffmpeg","-v","error","-f","lavfi","-i","color=c=0x22262c:s=160x90:r=30:d=1",
            "-c:v","libx264","dark.mp4")
        call("render", project={"width":160,"height":90,"fps":30,"clips":[{"src":"dark.mp4","end_ms":500,"look":"clean"}]}, output="dark_clean.mp4")
        call("render", project={"width":160,"height":90,"fps":30,"clips":[{"src":"dark.mp4","end_ms":500,"look":"punch"}]}, output="dark_punch.mp4")
        def mean_luma(path):
            raw = run("ffmpeg","-v","error","-i",path,"-an","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-")
            ys = [0.2126*raw[i] + 0.7152*raw[i+1] + 0.0722*raw[i+2] for i in range(0, len(raw), 3)]
            return sum(ys) / len(ys), sum(1 for y in ys if y < 1.0) / len(ys)
        clean_y, _ = mean_luma("dark_clean.mp4")
        punch_y, punch_black = mean_luma("dark_punch.mp4")
        assert abs(punch_y - clean_y) / clean_y < 0.10, (clean_y, punch_y)
        assert punch_black < 0.01, (punch_y, punch_black)

        print("PASS: MCP, edits, stream timing, graphics, sheet, scene cut, validation")
    finally:
        server.stdin.close()
        server.wait(timeout=5)
