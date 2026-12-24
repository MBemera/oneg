---
name: oneg-baku
description: Prepare and render a Blender shot with Baku on a local device or authorised RunPod SSH host, then insert it into oneg.
---

Use the installed Baku skill and ba guide to author in Psychoscript. Work in a new named session. Run ba describe session.reset and ba describe render.sequence before using unfamiliar versions. Inspect the camera, lights, materials, keyframe timing, spatial clearance and framing. Save a fresh packed Cycles .blend with dependencies included and the intended dimensions and fps. Check a low-sample still before a sequence. Never enable embedded scripts. Close only your own session.

For a local shot run python3 /path/to/baku.py scene.blend shot.mp4 --first 1 --last 48 --device GPU. Set --device CPU explicitly for a CPU-only Cycles host. GPU selection is separate from oneg video encoding. If no device is available report the failure. Do not silently change devices or open a paid instance.

For an existing authorised RunPod host, confirm the packed file is cleared for transfer, the SSH alias has a verified host key, and ba and python3 are on the remote noninteractive PATH. Add --pod ALIAS. The helper sends the packed scene and helper source over SSH and streams back the encoded MP4. The local host needs ffprobe. Inspect the device in the Baku result on stderr. The helper checks the inclusive frame count before publishing. Probe and sheet the returned file locally and insert it by basename into clips. No oneg server needs to be exposed over the network.
