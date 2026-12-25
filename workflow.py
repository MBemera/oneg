"""Agent edit operations and folder-local review queue. The Blood planner is authoritative."""
import base64
import functools
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import uuid
import time

BIN = Path(__file__).resolve().with_name("oneg")
MEDIA = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
DEFAULTS = dict(start_ms=0, end_ms=0, speed=100, volume=100, look="clean", graphic="none", text="", style="classic", cues=[])


def is_local_media(name, extensions=MEDIA):
    if not isinstance(name, str) or not name or name.startswith(".") or ":" in name:
        return False
    path = Path(name)
    return (name == path.name and path.suffix.lower() in extensions
            and not path.is_symlink() and path.is_file())


def local(name, extensions=MEDIA):
    if not is_local_media(name, extensions):
        raise ValueError("Choose an existing file in the media folder")
    return Path(name).resolve()


def extract_error(stdout, stderr=b"", fallback="Engine failed", limit=1500):
    out = stdout.decode(errors="replace").strip() if isinstance(stdout, (bytes, bytearray)) else str(stdout or "").strip()
    err = stderr.decode(errors="replace").strip() if isinstance(stderr, (bytes, bytearray)) else str(stderr or "").strip()
    msg = ""
    if out:
        try:
            data = json.loads(out)
            if isinstance(data, dict) and data.get("error"):
                msg = str(data["error"]).strip()
        except ValueError:
            pass
        if not msg:
            msg = out
    if err and err not in msg:
        msg = f"{msg}: {err}" if msg else err
    return (msg or fallback)[:limit]


def number(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f"Expected integer {low}–{high}")
    return n


def run(cmd, body=b""):
    p = subprocess.run(cmd, input=body, capture_output=True)
    if p.returncode:
        raise ValueError(extract_error(p.stdout, p.stderr))
    return p


def engine(op, project, *args):
    if not 1 <= len(project["clips"]) <= 64:
        raise ValueError("Choose 1 to 64 clips")
    for clip in project["clips"]:
        local(clip["src"])
    body = json.dumps(project, allow_nan=False).encode()
    return json.loads(run([BIN, op, "-", *args], body).stdout)


def normalize(project):
    plan = engine("plan", project)
    out = dict(width=1280, height=720, fps=30, encoder="cpu", declick_ms=0)
    out.update(project)
    out["clips"] = [{**DEFAULTS, **clip, "end_ms": shot["source_end_ms"]}
                    for clip, shot in zip(project["clips"], plan["shots"])]
    return out, plan["duration_ms"]


def metadata(src):
    path = local(src)
    st = path.stat()
    return path, st.st_mtime_ns, st.st_size, st.st_ino


@functools.lru_cache(maxsize=128)
def probe(key):
    return json.loads(run([BIN, "probe", key[0]]).stdout)


def duration(info):
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    return round(1000 * float(video.get("duration") or info["format"]["duration"]))


@functools.lru_cache(maxsize=48)
def analyze(key, noise, minimum, visual):
    info = probe(key)
    length = duration(info)
    audio = any(s["codec_type"] == "audio" for s in info["streams"])
    cmd = ["ffmpeg","-nostdin","-nostats","-hide_banner","-xerror","-protocol_whitelist","file","-i",key[0]]
    if visual:
        cmd += ["-map","0:v:0","-vf","scale=320:-2,blackdetect=d=0.3:pix_th=0.08,freezedetect=n=-55dB:d=1"]
    if audio:
        cmd += ["-map","0:a:0","-af",f"silencedetect=n={noise}dB:d={minimum/1000},volumedetect"]
    log = ""
    if visual or audio:
        log = run(cmd+["-f","null","-"]).stderr.decode(errors="replace")
    def ranges(tag):
        pairs = []
        start = None
        for line in log.splitlines():
            if not line.startswith("[") or not any(s in line.split("]")[0] for s in
                                                    ("silencedetect","blackdetect","freezedetect")):
                continue
            for event, val in re.findall(tag+r"_(start|end):\s*([-+0-9.eE]+)", line):
                ms = min(length, max(0, round(float(val)*1000)))
                if event == "start":
                    start = ms
                elif start is not None:
                    if ms > start:
                        pairs.append([start,ms])
                    start = None
        if start is not None and length > start:
            pairs.append([start,length])
        return pairs
    result = dict(duration_ms=length, audio=audio, silence_ms=ranges("silence"))
    if visual:
        result.update(black_ms=ranges("black"), frozen_ms=ranges("freeze"))
    for key, val in re.findall(r"(max|mean)_volume: ([-.0-9]+) dB",log):
        result[key+"_db"] = float(val)
    return result


def compact(project, noise, minimum, pad):
    number(noise,-90,-10)
    number(minimum,100,30000)
    number(pad,0,5000)
    if 2*pad >= minimum:
        raise ValueError("Padding must be less than half the minimum pause")
    original, before = normalize(project)
    clips = []
    for c in original["clips"]:
        report = analyze(metadata(c["src"]), noise, minimum, False)
        start, end = c["start_ms"], c["end_ms"]
        # Leave muted B-roll and clips without audio alone.
        pauses = report["silence_ms"] if c["volume"] and report["audio"] else []
        parts = []
        for a,b in pauses:
            a,b = max(a,start),min(b,end)
            if b-a < minimum:
                continue
            if a>start:
                parts.append((start,a+pad))
            start = b-pad if b<end else end
        if start<end:
            parts.append((start,end))
        for a,b in parts:
            if ((b-a)*100//c["speed"])*original["fps"]>=1000:
                clips.append({**c,"start_ms":a,"end_ms":b})
    if not clips:
        raise ValueError("Entire selection is quiet. Original retained.")
    if len(clips)>64:
        raise ValueError("More than 64 shots. Increase minimum pause duration.")
    cut, after = normalize({**original,"clips":clips})
    return dict(project=cut, before_ms=before, after_ms=after, removed_ms=before-after)


def edit(project, operations):
    cut, before = normalize(project)
    clips = cut["clips"]
    number(len(operations),1,128)
    for operation in operations:
        op = operation["op"]
        i = number(operation["index"],0,len(clips)-1)
        c = clips[i]
        fields = {"remove":set(),"duplicate":set(),"move":{"to"},"split":{"at_ms"},"set":{"values"}}
        if op not in fields or set(operation) != {"op","index"}|fields[op]:
            raise ValueError("Unexpected edit fields")
        if op=="remove":
            clips.pop(i)
        elif op=="duplicate":
            clips.insert(i+1,c.copy())
        elif op=="move":
            target = number(operation["to"],0,len(clips)-1)
            clips.insert(target,clips.pop(i))
        elif op=="split":
            point = number(operation["at_ms"],c["start_ms"]+1,c["end_ms"]-1)
            clips[i:i+1] = [{**c,"end_ms":point},{**c,"start_ms":point}]
        else:
            changes = operation["values"]
            if not isinstance(changes,dict) or not changes or not set(changes)<=DEFAULTS.keys():
                raise ValueError("Set clip properties only")
            c.update(changes)
    out, after = normalize(cut)
    return dict(project=out,before_ms=before,after_ms=after)


def compare(left,right):
    a, before = normalize(left)
    b, after = normalize(right)
    diff = []
    for i in range(max(len(a["clips"]),len(b["clips"]))):
        old = a["clips"][i] if i<len(a["clips"]) else {}
        new = b["clips"][i] if i<len(b["clips"]) else {}
        fields = {key:[old.get(key),new.get(key)] for key in ("src",*DEFAULTS)
                  if old.get(key)!=new.get(key)}
        if fields:
            diff.append(dict(index=i,fields=fields))
    settings = {k:[a[k],b[k]] for k in ("width","height","fps","encoder","declick_ms") if a[k]!=b[k]}
    return dict(before_ms=before,after_ms=after,changes=diff,settings=settings)


def review(action, data):
    db = Path(".oneg-review.sqlite3")
    if db.is_symlink():
        raise ValueError("Invalid review database")
    con = sqlite3.connect(db,timeout=5)
    try:
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS requests
                (id TEXT PRIMARY KEY, brief TEXT, base TEXT, result TEXT, state TEXT)""")
            con.execute("""CREATE TABLE IF NOT EXISTS messages
                (seq INTEGER PRIMARY KEY, request TEXT, author TEXT, body TEXT, at_ms INTEGER, delivery TEXT)""")
            con.execute("CREATE INDEX IF NOT EXISTS thread ON messages(request,seq)")
            con.execute("CREATE TABLE IF NOT EXISTS roam (key INTEGER PRIMARY KEY, ping INTEGER, target TEXT)")
            bridge = con.execute("SELECT target FROM roam WHERE key=1 AND ping BETWEEN ? AND ?",
                                      (int(time.time())-6,int(time.time())+1)).fetchone()
            linked = bool(bridge)
            if action=="link":
                return {"linked":linked}

            def post(author,body):
                if not isinstance(body,str) or not 1<=len(body.strip())<=1500:
                    raise ValueError("Write 1 to 1500 characters")
                at=number(data.get("at_ms",0),0,86400000*128)
                delivery="local"
                if author=="editor" and data.get("roam") is True:
                    if not linked:
                        raise ValueError("Pi Roam disconnected. Retry or use the inbox.")
                    delivery="queued:"+bridge[0]
                seq=con.execute("INSERT INTO messages(request,author,body,at_ms,delivery) VALUES (?,?,?,?,?)",
                                (token,author,body.strip(),at,delivery)).lastrowid
                return dict(id=token,seq=seq,state="pending")

            if action=="request":
                brief = data["brief"].strip()
                if not 1<=len(brief)<=1500:
                    raise ValueError("Write a brief of 1 to 1500 characters")
                base,_ = normalize(data["project"])
                token = uuid.uuid4().hex
                con.execute("INSERT INTO requests VALUES (?,?,?,NULL,'pending')",
                            (token,brief,json.dumps(base)))
                return post("editor",brief)
            if action=="inbox":
                return [{"id":i,"brief":b,"project":json.loads(p)} for i,b,p in con.execute(
                    "SELECT id,brief,base FROM requests WHERE state='pending' ORDER BY rowid LIMIT 10")]
            token = data["id"]
            con.execute("BEGIN IMMEDIATE" if action in ("reply","message") else "BEGIN")
            row = con.execute("SELECT base,result,state FROM requests WHERE id=?",(token,)).fetchone()
            if row is None:
                raise ValueError("Unknown request")
            base,result,state = row
            if action in ("message","reply") and state=="pending":
                return post("agent" if action=="reply" else "editor",data["text"])
            if action in ("status","context"):
                thread=[dict(seq=i,author=a,text=b,at_ms=t,delivery=d.split(":")[0]) for i,a,b,t,d in con.execute(
                    "SELECT seq,author,body,at_ms,delivery FROM messages WHERE request=? ORDER BY seq",(token,))]
                info=dict(id=token,state=state,messages=thread,proposal=json.loads(result) if result else None)
                if action=="context":
                    info.update(project=json.loads(base),brief=con.execute("SELECT brief FROM requests WHERE id=?",(token,)).fetchone()[0])
                return info
            con.commit()
            if action=="propose":
                if state!="pending":
                    raise ValueError("Request already handled")
                summary = data["summary"].strip()
                if not 1<=len(summary)<=500:
                    raise ValueError("Use a short summary")
                project,_ = normalize(data["project"])
                diff = compare(json.loads(base),project)
                if not diff["changes"] and not diff["settings"]:
                    raise ValueError("No change to review")
                result = json.dumps(dict(summary=summary,project=project,**diff))
                updated = con.execute("UPDATE requests SET result=?,state='ready' WHERE id=? AND state='pending'",
                                      (result,token))
                state="ready"
            elif action in ("accepted","dismissed") and (state=="ready" or action=="dismissed" and state=="pending"):
                updated = con.execute("UPDATE requests SET state=? WHERE id=? AND state=?",(action,token,state))
                state=action
            else:
                raise ValueError("Request no longer active")
            if updated.rowcount!=1:
                raise ValueError("Request already handled")
            return dict(id=token,state=state)
    finally:
        con.close()


def action(name,a):
    if name in ("locate","extract_range"):
        project,total=normalize(a["project"])
        start=number(a["at_ms"] if name=="locate" else a["start_ms"],0,total-1)
        end=start+1 if name=="locate" else number(a["end_ms"],start+1,total)
        clips=[]
        for i,shot in enumerate(engine("plan",project)["shots"]):
            c=project["clips"][i]
            offset=shot["offset_ms"]
            stop=offset+shot["duration_ms"]
            if start>=stop or end<=offset:
                continue
            lo=c["start_ms"]+max(0,start-offset)*c["speed"]//100
            hi=c["end_ms"] if end>=stop else min(c["end_ms"],c["start_ms"]+((end-offset)*c["speed"]+99)//100)
            if name=="locate":
                return dict(index=i,src=c["src"],source_ms=lo,
                            cues=[q for q in c["cues"] if q["start_ms"]<=lo<q["end_ms"]])
            clips.append(dict(c,start_ms=lo,end_ms=hi))
        cut,ms=normalize(dict(project,clips=clips))
        return dict(project=cut,duration_ms=ms)
    if name in ("context","reply","link","message","inbox","propose","status","request","accepted","dismissed"):
        return review(name,a)
    if name=="fit":
        ms=number(a["target_ms"],1,86400000*128)
        cut=engine("fit",a["project"],str(ms))
        out,actual=normalize(cut)
        return {"project":out,"duration_ms":actual}
    if name=="tighten":
        return compact(a["project"],a["noise_db"],a["minimum_ms"],a["padding_ms"])
    if name=="edit":
        return edit(a["project"],a["operations"])
    if name=="compare":
        return compare(a["before"],a["after"])
    if name=="inspect":
        return analyze(metadata(a["src"]),-36,500,True)
    if name=="frame":
        key=metadata(a["src"])
        t=number(a["at_ms"],0,duration(probe(key))-1)
        img=run(["ffmpeg","-v","error","-nostdin","-ss",f"{t}ms","-protocol_whitelist","file","-i",key[0],
                 "-frames:v","1","-vf","scale=960:-2","-f","image2pipe","-c:v","mjpeg","-"]).stdout
        if not img:
            raise ValueError("No frame at that time")
        return {"type":"image","mimeType":"image/jpeg","data":base64.b64encode(img).decode()}
    if name=="load":
        path=local(a["filename"],{".json"})
        if path.stat().st_size>262144:
            raise ValueError("Project too large")
        project=json.loads(path.read_bytes())
        return normalize(project)[0]
    if name=="verify":
        key=metadata(a["src"])
        info=probe(key)
        plan=engine("plan",a["project"])
        report=analyze(key,-36,500,True)
        video=next(x for x in info["streams"] if x["codec_type"]=="video")
        sound=next((x for x in info["streams"] if x["codec_type"]=="audio"),{})
        fps=a["project"].get("fps",30)
        audio_ms=round(float(sound.get("duration","0"))*1000)
        tolerance=round(1000/fps)+1
        checks=dict(duration=abs(report["duration_ms"]-plan["duration_ms"])<=tolerance,
                    audio_sync=abs(audio_ms-report["duration_ms"])<=tolerance,
                    codecs=video["codec_name"]=="h264" and sound.get("codec_name")=="aac",
                    size=[video["width"],video["height"]]==[a["project"].get("width",1280),a["project"].get("height",720)])
        return dict(ok=all(checks.values()),checks=checks,expected_ms=plan["duration_ms"],analysis=report)
    raise ValueError("Unknown tool")
