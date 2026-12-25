"""Session-scoped single-worker render queue. Publish only completed outputs."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import time
import uuid
import workflow

_pool = ThreadPoolExecutor(max_workers=1)
_lock = threading.Lock()
_jobs = {}
_active = {"running", "queued", "cancelling"}


def _view(job):
    return {k:v for k,v in job.items() if not k.startswith("_")}


def _stop(proc):
    try:
        os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:
        pass


def _run(job, body):
    try:
        with tempfile.TemporaryDirectory(dir=".") as work:
            path = Path(work)/"encode.mp4"
            with _lock:
                if job["state"]=="cancelled":
                    return
                proc=subprocess.Popen([workflow.BIN,job["mode"],"-",path], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
                job.update(state="running",_proc=proc)
            out,err=proc.communicate(body)
            with _lock:
                job.pop("_proc",None)
                if job["state"]=="cancelling":
                    job.update(state="cancelled")
                elif proc.returncode:
                    job.update(state="failed",error=workflow.extract_error(out,err,limit=1500))
                else:
                    if not path.is_file() or path.stat().st_size==0:
                        raise ValueError("Engine produced no output")
                    result=json.loads(out)
                    os.link(path,job["output"])
                    job.update(state="complete",duration_ms=result["duration_ms"])
    except Exception as e:
        with _lock:
            job.pop("_proc",None)
            job.update(state="failed",error=str(e))
    finally:
        with _lock:
            job["elapsed_ms"]=round((time.monotonic()-job["_start"])*1000)


def submit(project, mode, output):
    if os.name!="posix":
        raise ValueError("Use synchronous render on this platform")
    if mode not in ("render","preview") or not isinstance(output,str) or Path(output).name!=output or (
            output.startswith(".") or ":" in output or not output.endswith(".mp4") or os.path.lexists(output)):
        raise ValueError("Choose preview or render and a fresh .mp4 basename")
    if not 1<=len(project["clips"])<=64:
        raise ValueError("Expected 1–64 shots")
    for clip in project["clips"]:
        workflow.local(clip["src"])
    body=json.dumps(project,allow_nan=False).encode()
    with _lock:
        active=[j for j in _jobs.values() if j["state"] in _active]
        if len(active)>=8 or any(j["output"]==output for j in active):
            raise ValueError("Queue full or output already reserved")
        if len(_jobs)>=100:
            del _jobs[next(k for k,j in _jobs.items() if j["state"] not in _active)]
        job=dict(id=uuid.uuid4().hex,output=output,state="queued",mode=mode,_start=time.monotonic())
        _jobs[job["id"]]=job
        _pool.submit(_run,job,body)
        return _view(job)


def query(token,cancel=False):
    with _lock:
        job=_jobs[token]
        if cancel:
            if job["state"]=="queued":
                job.update(state="cancelled")
            elif job["state"]=="running":
                job.update(state="cancelling")
                _stop(job["_proc"])
        return _view(job)


def shutdown():
    for key in list(_jobs):
        query(key,True)
    _pool.shutdown(wait=True)
