# Sound and narration (optional)

The generated clips are cut without sound. Mix one 40-second soundtrack and pass it to `tools/assemble.py --audio soundtrack.wav`.

## Voice-over: calm, low, documentary tone (about 95 words, roughly 38 s)

| Time | Line |
|---|---|
| 0.5 – 4.5 s | *"Long before us… long before almost anything… there was the shark."* |
| 5.5 – 14 s | *"Four hundred and fifty million years ago, the first sharks were already hunting — in seas ruled by armoured fish and trilobites."* |
| 15.5 – 24 s | *"On land, there was nothing. No forests. No trees. Just moss, clinging to bare rock. Sharks are older than trees."* |
| 25.5 – 34 s | *"Sixty-six million years ago, the sky caught fire. The dinosaurs vanished. The sharks… kept swimming."* |
| 35.5 – 39.5 s | *"They have outlived at least four mass extinctions. And they are still here."* |

## Sound design

| Time | Sound |
|---|---|
| 0–5 s | Low underwater drone, muffled pressure hum, a single deep pulse as the shark nears the camera |
| 5–15 s | Murky ambience, soft clicks and bubbles, low ancient-sounding strings come in |
| 15–25 s | The underwater sound drops out; dry wind, waves on an empty shore, no birds or insects (sharpens the "nothing alive" feeling) |
| 25–30 s | Distant dinosaur calls, then a rising roar as the meteor crosses the sky; a hard bass hit on the white flash at 30.0 s |
| 30–35 s | Muffled rumble from above water, crackle, slow heartbeat-like percussion |
| 35–40 s | The music opens up into a warm, wide chord; birdsong fades in as the forest appears; resolve by 39.5 s |

Example mix with ffmpeg (voice-over, music and ambience as separate stems):

```bash
ffmpeg -i vo.wav -i music.wav -i sfx.wav \
  -filter_complex "[1]volume=0.35[m];[2]volume=0.6[s];[0][m][s]amix=inputs=3:normalize=0,atrim=0:40" \
  soundtrack.wav
python3 tools/assemble.py --audio soundtrack.wav
```
