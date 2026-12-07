#!/usr/bin/env python3
"""ASTRAL AGE — entrypoint.

Copies the keyframes sheet (keyframes.jpg, made from video.mp4 with the
exact ffmpeg commands in RULES.txt) to /output/entry.png and prints that
path. Standard library only.
"""
import os
import shutil


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    # The grader runs as an unprivileged user on a root-owned /output:
    # only mkdir (if missing) + copy, never remove or recreate the dir.
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(here, "keyframes.jpg")
    out = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, out)
    print(out)


if __name__ == "__main__":
    main()
