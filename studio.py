"""Local HTTP bridge for the oneg Blood executable. Python 3.10+."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
import workflow, captions
import sqlite3
import argparse, json, mimetypes, os, re, shutil, subprocess, sys, tempfile, threading, webbrowser

HOME = Path(__file__).resolve().parent
jobs = threading.BoundedSemaphore(1)


def source(name):
    return workflow.is_local_media(name)


class Studio(BaseHTTPRequestHandler):
    def reply(self, data, status=200, mime="application/json"):
        if isinstance(data, (list, dict)):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != host:
            return self.send_error(403)
        route = urlsplit(self.path).path
        if route == "/":
            return self.reply((HOME / "studio.html").read_bytes(), mime="text/html; charset=utf-8")
        if route == "/Sanguine.woff2":
            return self.reply((HOME/"fonts"/"Sanguine.woff2").read_bytes(),mime="font/woff2")
        if route == "/graphics":
            return self.reply(subprocess.check_output([workflow.BIN, "graphics"]))
        if route == "/bin":
            return self.reply(sorted(n for n in os.listdir() if source(n)))
        name = unquote(route.removeprefix("/media/"))
        if not route.startswith("/media/") or not source(name):
            return self.send_error(404)
        with open(name, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            start, end = 0, size - 1
            if match:
                start = int(match[1])
                end = min(end, int(match[2] or end))
                if start > end:
                    return self.send_error(416)
            self.send_response(206 if match else 200)
            if match:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            f.seek(start)
            try:
                while start <= end:
                    block = f.read(min(262144, end - start + 1))
                    if not block:
                        break
                    self.wfile.write(block)
                    start += len(block)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_POST(self):
        if self.headers.get("Host") != host or self.headers.get("Origin") != url:
            return self.send_error(403)
        if self.path.startswith("/agent/"):
            try:
                op=self.path[7:]
                size=int(self.headers["Content-Length"])
                if op in {"kinetic","captions","subtitles","select_text"} and 0<size<=262144:
                    data=json.loads(self.rfile.read(size))
                    if op=="subtitles":
                        project,_=workflow.normalize(data["project"])
                        return self.reply({"text":captions.subtitle_text(project)})
                    return self.reply(captions.action(op,data))
                if op not in {"message","link","status","request","accepted","dismissed","inspect","tighten","fit","compare"} or not 0<size<=262144:
                    return self.send_error(400)
                return self.reply(workflow.action(op,json.loads(self.rfile.read(size))))
            except (ValueError, KeyError, IndexError, TypeError, OSError, AttributeError, sqlite3.Error) as e:
                return self.reply({"error":str(e)},400)
        if not jobs.acquire(False):
            return self.reply({"error": "Another job is running"}, 409)
        try:
            length = int(self.headers["Content-Length"])
            if self.path.startswith("/import/"):
                name = unquote(self.path[8:])
                if (Path(name).name != name or name.startswith(".") or ":" in name
                        or Path(name).suffix.lower() not in workflow.MEDIA or length <= 0):
                    raise ValueError("Choose a video file")
                with tempfile.TemporaryDirectory(dir=".") as folder:
                    tmp = Path(folder) / "upload"
                    with tmp.open("wb") as dest:
                        while length:
                            data = self.rfile.read(min(length, 1048576))
                            if not data:
                                raise ValueError("Incomplete upload")
                            dest.write(data)
                            length -= len(data)
                    os.link(tmp, name)
                return self.reply({"src": name})
            if self.path == "/scenes" and 0 < length < 4096:
                name = json.loads(self.rfile.read(length))["src"]
                if not source(name):
                    raise ValueError("Select local media")
                proc = subprocess.run([workflow.BIN, "scenes", name], capture_output=True)
                if proc.returncode:
                    return self.reply({"error": workflow.extract_error(proc.stdout, proc.stderr)}, 400)
                return self.reply(proc.stdout, 200)
            if self.path not in ("/plan", "/render", "/preview") or not 0 < length <= 262144:
                return self.send_error(400)
            body = self.rfile.read(length)
            project = json.loads(body)
            for clip in project["clips"]:
                if not source(clip["src"]):
                    raise ValueError("Missing media in the open folder")
            with tempfile.TemporaryDirectory(dir=".") as folder:
                cmd = [workflow.BIN, self.path[1:], "-"]
                out = Path(folder) / "cut.mp4"
                if self.path != "/plan":
                    cmd.append(out)
                proc = subprocess.run(cmd, input=body, capture_output=True)
                if proc.returncode:
                    return self.reply({"error": workflow.extract_error(proc.stdout, proc.stderr)}, 400)
                if self.path == "/plan":
                    return self.reply(proc.stdout, 200)
                if not out.is_file() or out.stat().st_size == 0:
                    return self.reply({"error": "Engine produced no output"}, 400)
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(out.stat().st_size))
                self.end_headers()
                with out.open("rb") as f:
                    shutil.copyfileobj(f, self.wfile)
        except FileExistsError:
            self.reply({"error": "File already exists in this folder"}, 409)
        except (ValueError, OSError, KeyError, TypeError) as e:
            self.reply({"error": str(e)}, 400)
        finally:
            jobs.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start the local oneg Studio web UI for a media folder.")
    parser.add_argument("folder", nargs="?", default=".", help="Media folder to open (default: current directory)")
    args = parser.parse_args()
    if not workflow.BIN.is_file():
        sys.exit("Build first with blood build --release --opt z -o oneg")
    folder = Path(args.folder)
    if not folder.is_dir():
        sys.exit(f"Media folder not found: {args.folder}")
    os.chdir(folder)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Studio)
    host = f"127.0.0.1:{server.server_port}"
    url = "http://" + host
    print(url, flush=True)
    if not os.getenv("ONEG_NO_BROWSER"):
        webbrowser.open(url)
    server.serve_forever()
