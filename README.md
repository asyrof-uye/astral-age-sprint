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
  written by `generate_video.py`
- `main.py` — stdlib-only entrypoint: copies `keyframes.jpg` to
  `/output/entry.png` and prints that path

## Shots (7.5 s each)

1. Hook — traveller on a chrome ridge, a sigil ignites above a raised hand
2. Chrome temple — floating octahedrons around a glowing portal arch
3. Sigil constellation — a giant rotating rune wheel in the sky
4. Star bridge — the traveller crosses a luminous arc over a nebula sea
5. The Oracle — a huge ringed chrome sphere with an eye-sigil
6. Transformation — swirling energy, orbiting sigils, light burst
7. Return — traveller with a glowing staff under twin moons
8. Closing — the opening shot echoed, traveller and sigil return
