# Pretend phones

Phones that ring, listen and answer on this computer, to try calls to ordinary phones (docs/without-links.md) without a provider. They can't reach a real phone.

1. **The phones:** `go build -o pretend . && ./pretend 127.0.0.1:28403 28405` (Go 1.27). The first is where you tell them what to do, the second is where they are rung.
2. **What a number does:** `PUT http://127.0.0.1:28403/number/999000000042` with `{"does": "answers", "ring": 2, "says": ["yes.wav"], "record": "call.wav"}`. `does` is `answers`, `busy`, `off`, `rejects` or `rings`. `says` holds sounds of 8,000 samples a second, one for each time the caller has finished, and `""` for keeping quiet. `first` speaks before the caller, and `hang_up` ends the call after the last one. `GET` tells what happened.
3. **The way there:** LiveKit's own server and its phone bridge ([livekit/sip](https://github.com/livekit/sip), v1.30.0), both with the same Redis. Make an outbound trunk to `127.0.0.1:28405`, and put its ID into `DIAL_TRUNK`.

The recording has two channels: what they heard, and what they said.
