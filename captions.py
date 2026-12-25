"""Sanguine cue tools. Attach times to original sources and reflow at export."""
import os
from pathlib import Path
import re
import tempfile
from workflow import local, normalize, number

STYLES = ["classic", "bold", "italic", "bolditalic"]
MOTIONS = ["still", "rise", "slide", "punch"]
POSITIONS = ["top", "center", "bottom"]
COLORS = ["white", "red", "black"]
MS = {"type":"integer","minimum":0,"maximum":86400000}
STYLE = {"enum":STYLES}
LINE = {"type":"string","maxLength":48,"pattern":"^[ -~]+$"}
DESIGN = {"style":STYLE, "motion":{"enum":MOTIONS}, "position":{"enum":POSITIONS}, "color":{"enum":COLORS}}
CUES = {"type":"array","maxItems":128,"items":{"type":"object","additionalProperties":False,
        "properties":{"start_ms":MS,"end_ms":MS,"text":LINE,**DESIGN},"required":["start_ms","end_ms","text"]}}


def schema(project):
    selected={"project":project,"index":{"type":"integer","minimum":0}}
    return {
        "typography":("List the installed Sanguine styles, movements, positions and colours",{}),
        "captions":("Replace timed text for one clip. Use absolute source ms. An empty array clears it.",
                    {**selected,"cues":CUES}),
        "kinetic":("Replace captions with one animated word at a time over the selected clip. Equal spacing, not speech recognition.",
                   {**selected,"text":{"type":"string","maxLength":500},**DESIGN}),
        "import_srt":("Attach a source-timed SubRip file to a clip. Use a local .srt basename.",
                      {**selected,"filename":{"type":"string"},**DESIGN}),
        "export_srt":("Write a new SubRip file timed to the edited sequence",{"project":project,"output":{"type":"string"}}),
        "select_text":("Return a cut of matching captions in timeline order. Merge overlapping handles.",
                       {"project":project,"query":{"type":"string","minLength":1},"padding_ms":MS}),
    }


def parse_srt(raw):
    def millis(s):
        h,m,sec,ms = map(int,re.split("[:,.]",s))
        if m>=60 or sec>=60:
            raise ValueError("Invalid subtitle time")
        return ((h*60+m)*60+sec)*1000+ms
    stamp=r"(\d{2}:\d{2}:\d{2}[,.]\d{3})"
    items=[]
    for block in re.split(r"\n[ \t]*\n+",raw.replace("\r","").strip()):
        lines=block.splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        match=re.fullmatch(stamp+r"\s*-->\s*"+stamp,lines[0].strip()) if lines else None
        if not match or len(lines)<2:
            raise ValueError(f"Malformed subtitle block {len(items)+1}")
        items.append(dict(start_ms=millis(match[1]),end_ms=millis(match[2]),text=" ".join(lines[1:])))
    return items


def stamp(ms):
    sec,ms=divmod(ms,1000)
    minutes,sec=divmod(sec,60)
    hours,minutes=divmod(minutes,60)
    return f"{hours:02}:{minutes:02}:{sec:02},{ms:03}"


def visible(c):
    for cue in c["cues"]:
        a=max(cue["start_ms"],c["start_ms"])
        b=min(cue["end_ms"],c["end_ms"])
        if b>a:
            yield a,b,cue["text"]


def subtitle_text(project):
    lines=[]
    offset=0
    for c in project["clips"]:
        def output(t):
            return offset+(t-c["start_ms"])*100//c["speed"]
        for a,b,text in visible(c):
            if output(b)>output(a):
                lines.append(f"{len(lines)+1}\n{stamp(output(a))} --> {stamp(output(b))}\n{text}\n\n")
        offset=output(c["end_ms"])
    if not lines:
        raise ValueError("No visible captions")
    return "".join(lines)


def action(name,a):
    if name=="typography":
        return dict(font="Sanguine",styles=STYLES,motions=MOTIONS,positions=POSITIONS,
                    colors=COLORS,text="1–48 printable ASCII characters",timebase="source milliseconds")
    project,_=normalize(a["project"])
    if name=="export_srt":
        output=a["output"]
        if Path(output).name!=output or not output.endswith(".srt") or output.startswith(".") or ":" in output:
            raise ValueError("Choose a new .srt basename")
        s=subtitle_text(project)
        with tempfile.TemporaryDirectory(dir=".") as folder:
            tmp=Path(folder)/"sub.srt"
            tmp.write_text(s,encoding="utf-8")
            os.link(tmp,output)
        return {"output":output,"cues":s.count("\n\n")}
    if name=="select_text":
        query=a["query"].strip().casefold()
        if not query:
            raise ValueError("Supply a phrase")
        pad=number(a["padding_ms"],0,30000)
        clips=[]
        for c in project["clips"]:
            ranges=[]
            for start,end,text in visible(c):
                if query not in text.casefold():
                    continue
                left=max(c["start_ms"],start-pad)
                right=min(c["end_ms"],end+pad)
                if ranges and ranges[-1][1]>=left:
                    ranges[-1][1]=max(ranges[-1][1],right)
                else:
                    ranges.append([left,right])
            for left,right in ranges:
                keep=[q for q in c["cues"] if q["start_ms"]<right and q["end_ms"]>left]
                clips.append({**c,"start_ms":left,"end_ms":right,"cues":keep})
        if not clips:
            raise ValueError("No matching visible captions")
        project["clips"]=clips
    else:
        c=project["clips"][number(a["index"],0,len(project["clips"])-1)]
        if name=="captions":
            cues=a["cues"]
        else:
            design={k:a[k] for k in DESIGN}
            if name=="kinetic":
                words=a["text"].split()
                number(len(words),1,128)
                start=c["start_ms"]
                length=c["end_ms"]-start
                if length*100//c["speed"]<100*len(words):
                    raise ValueError("Allow at least 100 ms per word")
                cues=[dict(start_ms=start+i*length//len(words),end_ms=start+(i+1)*length//len(words),
                           text=word,**design) for i,word in enumerate(words)]
            else:
                path=local(a["filename"],{".srt"})
                if path.stat().st_size>262144:
                    raise ValueError("Subtitle file too large")
                imported=parse_srt(path.read_text(encoding="utf-8-sig"))
                cues=[{**item,**design} for item in imported if item["start_ms"]<c["end_ms"] and item["end_ms"]>c["start_ms"]]
                if not cues:
                    raise ValueError("No cues intersect this clip")
        c["cues"]=cues
    project,ms=normalize(project)
    return {"project":project,"duration_ms":ms}
