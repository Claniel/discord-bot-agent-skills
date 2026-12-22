"""Reads sound files through the /play command of the voice skill and counts the Opus packets. No Discord involved."""
import importlib.util
import sys
from pathlib import Path

command, folder = sys.argv[1], Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("play", command)
play = importlib.util.module_from_spec(spec)
spec.loader.exec_module(play)
for name in ("tone.mp3", "tone.ogg"):
    source = play.make_source(folder / name)
    packets = 0
    while source.read():
        packets += 1
    source.cleanup()
    print(f"{name}: {packets} Opus packets")       # 2 seconds are 100 packets of 20 ms, encoders add a few
    if not 95 <= packets <= 110:
        sys.exit(1)
