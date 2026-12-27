# SAMPire

A btop-style terminal sampler, chopper and drum machine with an autonomous creative engine. Feed it a loop, a record, a field recording or a live input; it finds the hits, chops them, assigns them to 16 pads, writes patterns, plays them and records the result.

Source, docs and screenshots: https://github.com/fourzerosix/SAMPire
Site: https://fourzerosix.github.io/SAMPire/

## Run it

The image's entrypoint is `sampire`, so everything after the image name is a SAMPire option. It is a full-screen terminal app, so use a TTY:

```bash
docker run --rm -it fourzerosix/sampire
```

Headless demo render to a WAV on your host (runs as the current user so the file is yours):

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/out" fourzerosix/sampire \
  --demo --render - --out /out/demo.wav --stems --seed 3
```

Chop your own loop headlessly:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work fourzerosix/sampire \
  --render loop.wav --out out.wav
```

Containers usually have no sound card or MIDI device. Use the render commands above, or run SAMPire natively with `pip install sampire` for live audio.

## Tags

- `latest` - newest release
- `X.Y.Z` and `X.Y` - specific releases
- Images are built for linux/amd64 and linux/arm64

License: GPL-3.0
