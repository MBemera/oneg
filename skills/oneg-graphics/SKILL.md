---
name: oneg-graphics
description: Create reusable motion titles, lower thirds, stamps, cut effects and review sheets in oneg.
---

Use plate with style ember, pulse, orbit or steel, a short title and a new MP4 basename. Each plate is 3000 ms at 1280x720, 30 fps, silent. Insert the result as a normal clip. Reuse an unchanged plate across exports. Use the graphics tool to check the overlay catalogue.

Set graphic on a clip. Use lower for a speaker name, title for a centred headline, stamp for a short label. For partial coverage split at the in and out points and apply the graphic only to the middle section. Text allows up to 48 printable ASCII characters. Check spelling before rendering. Avoid squeezing long sentences into the stamp. Use look mono or punch before the overlay, or mirror when there is no text in the footage. Frame, focus, letterbox, flash and fade require no text.

Check the rendered preview at full resolution for small lettering. The live monitor approximates timed text. Use Preview for composited graphics. Use sheet to compare layout and title safe areas, then inspect actual playback for animation timing. For physical 3D scenes use oneg-baku.

Call typography for the Sanguine palette. Use captions to replace a clip's cue list with absolute source times. Use kinetic only for evenly spaced words. For spoken lines use import_srt with a local source sidecar, then select_text with query and padding_ms to assemble matching passages. Check each join and export_srt to a fresh filename after the final edit.
