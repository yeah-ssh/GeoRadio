# Geo launch video

This folder makes `out/geo-launch.mp4`, a 1080p, 2:59 launch video:

1. the problem;
2. the Geo reveal;
3. a live demo recorded from the real app;
4. how it's built;
5. the close.

There's no narration. The pitch is on screen as captions, and `VOICEOVER.md` is a timed script for recording your own voice.

## Rebuild it

```
backend/.venv/bin/python video/audio/driver.py        # driver's lines (Sarvam Bulbul) for Chrome's fake mic
backend/.venv/bin/python video/capture/record.py      # record drive / hindi / demo from the real app
python3 -m venv video/.venv && video/.venv/bin/pip install numpy
video/.venv/bin/python video/build.py                 # edit list -> remotion/src/data/manifest.json + media
video/.venv/bin/python video/audio/score.py           # original music + sound effects, made in code
cd video/remotion && npm i && npx remotion render src/index.ts GeoLaunch ../out/geo-launch-nomusic.mp4 --props='{"music":false}'
```

Then mix in the score with ffmpeg; see "Final mix" below.

- **What gets recorded:** `record.py` drives the real web app in Chrome. It records screen frames (Chrome screencast) and every sound Geo plays. The app is not modified.
- **What gets cut:** in the edit (`build.py`), segments only skip or speed up waiting time, and speed-ups are labelled on screen.
- **Ideas for another take:** `remotion studio` previews everything live. Change the `EDL` list in `build.py` to recut.

## Final mix

```
ffmpeg -i out/geo-launch-nomusic.mp4 -i remotion/public/sfx/score.wav \
  -filter_complex "[1:a]volume=0.55[m];[0:a][m]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5[a]" \
  -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 256k out/geo-launch.mp4
```
