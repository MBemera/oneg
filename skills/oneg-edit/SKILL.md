---
name: oneg-edit
description: Find shots, cut local footage into an editable timeline, review and export using oneg MCP or CLI.
---

1. Call media and probe. Read video duration and dimensions. Use sheet to view 12 samples of each candidate. Report uncertainty about speech or events between samples. For precise dialogue cuts obtain timecoded transcripts.
2. Call scenes on footage with hard cuts. It returns candidate segments, not a relevance ranking. Select the useful parts, trim on motion, remove dead space and reorder to match the brief. Keep originals untouched. Use one project for the sequence. To split, duplicate a clip and set the first end_ms and the next start_ms to the same source time. To delete a section, leave a gap in source time. All edits use integer milliseconds. Speed and volume are percentages. Use end_ms 0 only for the rest of a source.
3. Set width, height and fps explicitly. Use the source aspect ratio unless the delivery brief specifies another. For portrait 1080 by 1920 remember that landscape clips will be letterboxed. Mute with volume 0. Check continuity when switching between silent and audible shots.
4. Run plan. Check shot offsets and total duration. Correct any error before trying render. Save a versioned JSON file with save. Use preview and then sheet on that MP4 to inspect order, framing and graphics. For small timing adjustments, change the project instead of re-encoding the previous output.
5. Render to a fresh MP4. Probe both video and audio. Allow frame rounding at cuts. Compare a final sheet against the brief and flag missing footage or any unverified audio. Return both the timeline and master.

With no MCP, run oneg --help. The CLI accepts JSON on stdin as project "-". Run in the footage folder. For many inputs, probe only changed files and work in sequences of at most 64 clips.
