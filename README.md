# ASTRAL AGE — One Minute of Star Magic

Pilot for an 80s New Age space-magic fantasy series: a hooded traveller
crosses a chrome-and-nebula cosmos, wakes a sigil, meets the Oracle, and
returns beneath twin moons. Vertical MP4, 1080×1920, 60 seconds.

Everything is original: every frame is drawn by `generate_video.py`
(numpy + PIL, seeded and deterministic — no borrowed footage, art, music
or characters), and the synth-pad score is synthesised by the same program
(no samples).

## Files

- `video.mp4` — the entry video (H.264 + AAC, 1080×1920, 60 s)
- `keyframes.jpg` — the 8-still sheet the judge sees, made from
  `video.mp4` with the exact ffmpeg/ffprobe/awk commands in RULES.txt
  (1004×886 px)
- `generate_video.py` — the program that made the video (renders
  540×960 @ 24 fps, pipes to ffmpeg for the 1080×1920 upscale and AAC
  audio). Run: `python3 generate_video.py`
- `audio.wav` — the synthesised score (pad drone + pentatonic arpeggio),
  written by the v1 program and reused unchanged by v2 (never rewritten)
- `main.py` — stdlib-only entrypoint: copies `keyframes.jpg` to
  `/output/entry.png` and prints that path

## Shots (7.5 s each)

1. Hook — traveller on a chrome ridge, a sigil ignites above a raised hand
2. Chrome temple — floating octahedrons around a glowing portal arch
3. Sigil constellation — a triangular constellation seal fills the sky
   (the wheel appears ONLY in the bookend shots 1 and 8)
4. Star bridge — the traveller crosses a luminous arc over a nebula sea
5. The Oracle — a huge ringed chrome sphere with an eye-sigil, layered
   glow halos, fanning rays, orbiting shards, crystal ridge, and a large
   kneeling traveller
6. Transformation — swirling energy, four different orbiting sigils
   (spiral, hexagram, crescent, diamond), light burst peaking mid-shot
7. Return — traveller with a glowing staff under twin moons, five chrome
   spires, drifting mist, foreground rocks
8. Closing — the opening shot echoed, traveller and sigil return

The traveller wears one identifying mark in every shot: a small gold
crescent clasp at the cloak's neck, plus a glowing gold tip on his staff
where he carries one (shots 2, 4, 7).
