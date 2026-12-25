# oneg

A local video editor for agents and people. Blood compiles a JSON timeline into one FFmpeg filter graph. Edit it in the browser, through MCP or with a command. Keep the project alongside your footage and change tools without converting it.

![Studio editing a Sanguine title](studio.jpg)

## Start

Install [Blood 0.0.19](https://github.com/anomalyco/blood), a compatible Clang and FFmpeg with ffprobe, libx264, AAC, drawtext, gradients and FreeType. Keep `fonts/Sanguine.ttf` next to the binary inside its `fonts` folder, install it under `share/oneg/fonts/`, or point `ONEG_FONT` at the `.ttf` file. Studio loads the bundled WOFF2. Both come from [Sanguine](https://github.com/MBemera/sanguine/tree/2c7fbee4d7187abb6f55f4a47c5fd37ff85327b1) under the [MIT licence](fonts/LICENSE). Python 3.10+ is only needed for the optional bridges and integration tests. Tested on Linux x86-64.

```sh
blood build --release --opt z -o oneg
python3 studio.py /path/to/footage
```

Run `oneg --help` (`help`, `-h`), `oneg --version` (`version`, `-V`), or `python3 studio.py --help` for usage.

Studio opens on loopback. Choose a trusted media folder. Import copies files into it and refuses name collisions. Click a thumbnail to append the whole video or choose Detect scenes to add individual shots. Click the ruler to seek, press S to split, use arrows to step and Space to play. Use Clip for in/out points, speed, volume and overlays. Use Output for frame size, frame rate and encoder. Move clips, duplicate, delete or undo. Save downloads the editable timeline. Put it beside the footage for CLI use.

The source monitor approximates looks and caps volume at 100%. Use Preview for composited graphics and encoded timing. Export downloads H.264/AAC MP4. The browser needs a playable source codec. Studio and MCP use media basenames from one folder. CLI paths resolve from the working directory.

## First cut from the terminal

With oneg on PATH, run these in a fresh media directory.

```sh
oneg plate ember "Opening shot" intro.mp4
oneg plate steel "End credits" outro.mp4
oneg init intro.mp4 outro.mp4 > cut.json
oneg plan cut.json
oneg preview cut.json draft.mp4
oneg sheet draft.mp4 review.jpg
oneg render cut.json final.mp4
oneg probe final.mp4
```

For existing footage use `oneg scenes take.mp4 [THRESHOLD] > shots.json` to find hard cuts with a downscaled pass. Review the proposed boundaries. The detector defaults to a 0.32 threshold (pass a value strictly between 0 and 1, such as `0.1`, to tune sensitivity), ignores cuts within 200 ms of the previous cut and stops adding boundaries after 63. It can miss gradual changes. Use `oneg plan -` to validate piped JSON. Commands write JSON to stdout, with exit 2 on handled failures.

```json
{
  "width": 1280, "height": 720, "fps": 30, "encoder": "cpu",
  "clips": [
    {"src": "intro.mp4", "start_ms": 200, "end_ms": 2400, "speed": 100},
    {"src": "outro.mp4", "look": "mono", "volume": 0, "graphic": "stamp", "text": "TAKE 02"}
  ]
}
```

| Field | Meaning |
|---|---|
| clips | 1–64, played in order. Repeat a source for split edits. |
| width, height, fps | Even dimensions 16–4096, 1–60 fps. Fit and pad. Defaults to 1280×720 at 30. |
| start_ms, end_ms | Source in/out. Defaults 0 and 0, where end 0 means through the end. |
| speed, volume | Integer percentages. Speed 50–200, volume 0–400. Both default to 100. |
| look | clean, mirror, mono, punch (shadow-preserving contrast and saturation boost) |
| graphic | none, lower, title, stamp, frame, focus, flash, fade, letterbox |
| text | Up to 48 printable ASCII characters |
| style | Sanguine classic, bold, italic or bolditalic |
| cues | Up to 128 across the sequence, in source milliseconds. Order by time without overlap within a clip. |
| encoder | cpu, nvenc or videotoolbox. Hardware modes require a compatible FFmpeg build, driver and device. |
| declick_ms | Optional audio boundary micro-fade in milliseconds (0–100, default 0). Skips the shared boundary between contiguous same-source clips with matching speed and audible volume so splits for overlays or looks do not dip audio. |

Blood caches probe results per project invocation, reads display-matrix rotation (and legacy `rotate` tags) during `probe`, and applies orientation filters before scaling. Each clip seeks at input. The graph normalises stereo to 48 kHz and supplies silence when needed. Preview halves standard dimensions. Plan reports intended duration, rounded down to milliseconds per clip. Frame rounding and source timestamps can affect actual durations. Check the final streams. This is a single-track hard-cut editor with one preset graphic per clip. It has no multitrack audio mixer. Use new output paths. Direct CLI outputs (`render`, `preview`, `plate`, `sheet`) write to a sibling temporary file and publish atomically without overwriting existing files.

## Sanguine

Choose **Type** to replace the selected clip’s timed text with a line or evenly spaced words. Click a word on the timeline to seek. The viewer approximates animation. Check Preview for final placement. **Save SRT** exports the sequence. An example clip with a rising title follows.

```json
{"src":"take.mp4","cues":[{"start_ms":250,"end_ms":1600,"text":"Signal","style":"bolditalic","position":"center","color":"white","motion":"rise"}]}
```

Times stay tied to the source through trims, splits and speed changes. Cues outside the trim are hidden. The MCP tools can import a local SRT, extract matching passages with handles, and export a retimed SRT. Spoken words require existing timestamps for accurate sync.

## Connect an agent

Use the [Pi Roam setup](roam/README.md) for notifications to one editing session. The optional plugin needs a dedicated Pi and a configured model. The standard inbox also works with other MCP clients.

Register this stdio MCP server with your client, using absolute paths. No API key or Python packages required.

```json
{"mcpServers":{"oneg":{"command":"python3","args":["/path/to/oneg/agent.py","/path/to/footage"]}}}
```

### Studio review

1. Point Studio and the agent at the **same media directory**. For offline controls open **Agent → Quick edits**. Inspect source, Cut pauses and Fit to time work locally.
2. Seek to a frame and send a brief. **Send to Pi Roam** notifies the configured session. **Send to inbox** queues locally for manual collection with [oneg-review](skills/oneg-review/SKILL.md). Click a reply’s timecode to jump there. Add follow-up notes while the request is pending.
3. Keep the tab open. Compare the shot changes, download a rendered preview, then apply or discard. Editing the timeline disables application of an outdated proposal. Undo those edits or discard and request a fresh cut. One Undo reverses the entire accepted proposal.

The local SQLite file `.oneg-review.sqlite3` retains messages, briefs, timeline snapshots, proposals and review decisions. It contains no video. Keep the folder private. Remove this database after closing both processes to clear the review history. The active review is bound to the browser tab. Use trusted media only. Neither bridge is a filesystem sandbox.

### 34 MCP tools

| Workflow | Tools |
|---|---|
| Find footage | media, probe, scenes, sheet, frame, inspect, locate |
| Build an edit | load, edit, tighten, fit, graphics, plate, extract_range |
| Text and subtitles | typography, captions, kinetic, import_srt, export_srt, select_text |
| Review together | inbox, context, reply, propose, status, compare |
| Check and export | plan, save, preview, render, verify |
| Background rendering | enqueue, job, cancel |

**edit** returns a changed copy after the Blood planner validates the full batch. Operations use the updated zero-based positions. Here is an example for a source clip spanning 3 seconds or more.

```json
{
  "project": {"clips":[{"src":"take.mp4"}]},
  "operations": [
    {"op":"split","index":0,"at_ms":1200},
    {"op":"set","index":0,"values":{"look":"mono"}},
    {"op":"set","index":1,"values":{"graphic":"fade"}}
  ]
}
```

**fit** is also available natively as `oneg fit cut.json 8000 > short.json`. It preserves shot order and speed, centring the remaining source ranges. Check for cut-off dialogue. **tighten** splits audible clips at long pauses, retaining padding. The local button uses −36 dB, a 500 ms minimum and 80 ms padding. The detection threshold is independent of clip gain. Clips with no audio stream or zero volume are left intact. Review the proposed ranges before applying.

**inspect** runs a decode pass for quiet sections, volume, black and frozen frames. A bounded memory cache uses path, modification time, size and inode. **verify** compares the master against the plan for duration, audio/video length, codecs and dimensions. Flags need human judgement. This is not a perceptual sync or speech test.

**enqueue** accepts project, mode (preview or render) and a fresh output basename on POSIX. One worker encodes at a time with up to eight running or waiting jobs per server. Use **job** or **cancel** with the returned id while keeping the MCP server alive. Requests run in the same session. Closing stdin cancels unfinished work. Completed files publish by hard link in the media directory, with no replacement. Other platforms can use synchronous preview and render.

Use the [editing](skills/oneg-edit/SKILL.md), [graphics](skills/oneg-graphics/SKILL.md) and [Baku](skills/oneg-baku/SKILL.md) instructions directly or copy their folders into your agent's skills directory.

## Baku and GPUs

The optional [Baku](https://github.com/anomalyco/baku) bridge targets ba 0.7.5. It renders a packed Blender scene to a reusable clip. Install ba on the render host. Use a new output name.

```sh
python3 baku.py scene.blend local.mp4 --first 1 --last 48 --device GPU
python3 baku.py scene.blend remote.mp4 --pod my-runpod --device GPU
```

The second command uploads the packed scene to an existing SSH alias. It requires a verified host key, key-based login, Python and ba available on the remote PATH. It does not rent or shut down instances. Billing on an existing pod continues independently. The GPU path and live Baku rendering still require hardware validation. CPU video editing works without Baku. Encoding acceleration does not accelerate the whole filter graph.

## Verify

```sh
blood check
blood test
blood lint
blood build --release --opt z -o oneg
python3 smoke.py
```

The smoke test generates local test footage, runs all 34 MCP tools on POSIX, checks stream duration, scene boundaries, four animated plates and all overlay presets, and exercises review decisions, job cancellation, invalid requests and overwrite refusal.
