"""Render a packed Cycles scene with Baku here or on an existing SSH host."""
import argparse, json, os, re, shlex, shutil, subprocess, sys, tempfile, uuid
from pathlib import Path


def render(scene, out, first, last, device, samples):
    session = "oneg-" + uuid.uuid4().hex[:12]
    def ba(command, **args):
        r = subprocess.run(["ba", "--session", session, command, "--json", json.dumps(args)],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout)[:2000])
        data = json.loads(r.stdout)
        if data.get("ok") is False:
            raise RuntimeError(str(data))
        return data

    try:
        ba("session.open", path=str(scene.resolve()), run_scripts=False)
        if device == "GPU":
            ba("session.ping", init_gpu=True)
        with tempfile.TemporaryDirectory() as folder:
            result = ba("render.sequence", out_dir=folder, frame_start=first, frame_end=last,
                        samples=samples, device=device, encode_mp4="shot.mp4")
            print(json.dumps(result), file=sys.stderr)
            with open(Path(folder) / "shot.mp4", "rb") as f:
                shutil.copyfileobj(f, out)
    finally:
        subprocess.run(["ba", "--session", session, "--no-start", "session.shutdown"],
                       capture_output=True, timeout=30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--last", type=int, default=48)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--device", choices=["CPU","GPU","AUTO"], default="GPU")
    parser.add_argument("--pod", help="SSH config alias of an existing RunPod instance running Baku")
    a = parser.parse_args()
    if not 1 <= a.first <= a.last <= 100000 or not 1 <= a.samples <= 4096:
        parser.error("Invalid frame or sample range")
    if a.output.suffix != ".mp4" or a.output.exists() or a.scene.suffix != ".blend":
        parser.error("Use a .blend input and a new .mp4 destination")
    with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
        path = Path(tmp) / "result.mp4"
        with path.open("wb") as out:
            if a.pod:
                if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", a.pod):
                    parser.error("Use an SSH alias")
                # Send only this helper and the selected packed scene. No credentials in argv.
                script = Path(__file__).read_text().rsplit("if __name__ ==", 1)[0]
                script += '''
with tempfile.TemporaryDirectory() as td:
    scene = Path(td) / "packed.blend"
    with scene.open("wb") as f:
        shutil.copyfileobj(sys.stdin.buffer, f)
    render(scene, sys.stdout.buffer, %d, %d, %r, %d)
''' % (a.first, a.last, a.device, a.samples)
                with a.scene.open("rb") as f:
                    subprocess.run(["ssh","-T","-oBatchMode=yes","-oStrictHostKeyChecking=yes",
                                    a.pod, "python3 -c " + shlex.quote(script)], stdin=f, stdout=out, check=True)
            else:
                render(a.scene, out, a.first, a.last, a.device, a.samples)
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError("Baku produced no output")
        frames = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
            "-show_entries","stream=nb_frames","-of","csv=p=0",str(path.resolve())], text=True)
        if int(frames.strip()) != a.last - a.first + 1:
            raise ValueError("Frame count mismatch")
        os.link(path, a.output)
    print(json.dumps({"src": str(a.output), "frames": int(frames)}))


if __name__ == "__main__":
    main()
