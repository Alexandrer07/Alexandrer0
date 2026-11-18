# Older Than Trees: shot prompts

A 40-second, 9:16, photoreal nature documentary about sharks. It is built from **7 generated clips**. AI video tools usually stop at 5–10 s per generation, and shots 4 and 5 each have a cut or transition inside them, so those shots are split in two (4a/4b and 5a/5b). `tools/assemble.py` trims each clip, joins them with the transitions and adds the captions.

| Clip | On screen | Generate at least | Into next clip |
|---|---|---|---|
| `shot1.mp4` | 0.0 – 5.0 s | 5.5 s | 1.0 s dissolve |
| `shot2.mp4` | 5.0 – 15.0 s | 11.0 s | 1.0 s dissolve |
| `shot3.mp4` | 15.0 – 25.0 s | 11.0 s | 1.0 s dissolve |
| `shot4a.mp4` | 25.0 – 30.0 s | 5.7 s | 0.4 s white flash (impact) |
| `shot4b.mp4` | 30.0 – 35.0 s | 5.6 s | 0.8 s dissolve |
| `shot5a.mp4` | 35.0 – 37.5 s | 3.4 s | 1.0 s dissolve |
| `shot5b.mp4` | 37.5 – 40.0 s | 3.0 s | fade out |

If your tool stops at 8 s, use its *extend* feature for shots 2 and 3. Or set `"speed": 0.75` on that segment in `timeline.json`, which turns 8.25 s of footage into 11 s of slightly slower motion.

## Keeping the look consistent

1. **Use the same settings for every clip:** 9:16, 24 fps, the highest resolution your tool offers (4K, or 1080p and upscale), and the same model and version.
2. **Make the start frames as stills first.** Generate one still per clip with an image model, using the style block below, and check that they look like a set. Then make each clip with *image-to-video* from its still. This is the most reliable way to keep the colour grade and the shark consistent between clips.
3. **Add the style block** below to the end of every prompt, word for word.
4. **Add the negative prompt** wherever your tool accepts one.
5. Keep the sound off when generating, or throw it away. The soundtrack is added at the end (see `docs/SOUND_AND_NARRATION.md`).

**Style block** (add to the end of every prompt):

> Photorealistic wildlife documentary cinematography, shot on ARRI Alexa 65 with anamorphic lenses, 4K, vertical 9:16 frame, 24 fps, natural motion blur, dramatic volumetric lighting, deep teal-and-amber colour grade, fine film grain, shallow depth of field, BBC natural history documentary style, no text, no logos.

**Negative prompt:**

> cartoon, CGI look, 3D render, illustration, anime, text, subtitles, watermark, logo, humans, divers, boats, cages, extra fins, deformed shark, two tails, blurry, low resolution, jittery motion, morphing, flicker (except shot 4b), horizontal letterbox

---

## Shot 1 · 0–5 s · "Out of the gloom"
**Clip:** `shot1.mp4` (≥ 5.5 s) · **Camera:** very slow push-in, locked-off, no shake

> Deep open ocean far from shore, dark blue gloom fading to black below. A large shark appears first as a faint silhouette in the distance and swims slowly straight toward the camera, emerging from the haze until its head and pectoral fins nearly fill the frame. Shafts of sunlight pierce the water from the surface above, moving gently. Tiny suspended particles drift through the light beams. Slow cinematic push-in. Silent, ominous, majestic.

*For the cut:* end with the shark's dark body filling most of the frame. That makes the dissolve into shot 2 smooth.

## Shot 2 · 5–15 s · "450 million years ago"
**Clip:** `shot2.mp4` (≥ 11 s) · **Camera:** slow side-on tracking shot that moves with the shark, about 1 m above the seabed

> Prehistoric Ordovician ocean 450 million years ago, shallow sea with murky teal-green water and soft sunbeams. A small, slender primitive early shark, about one metre long, with a blunt snout, a long upturned tail and short bony spines in front of its dorsal fins, swims calmly along the seabed. Around it swim armoured jawless fish (ostracoderms) with flat bony head shields and no jaws. On the muddy sand below, dozens of trilobites crawl slowly; there are also sponges and straight-shelled nautiloids. Slow lateral tracking shot following the shark. Hazy, ancient, otherworldly.

*Accuracy:* no modern sharks, no coral reefs, no bony fish with jaws. The shark should look less refined than a modern one.

## Shot 3 · 15–25 s · "No trees. Not one."
**Clip:** `shot3.mp4` (≥ 11 s) · **Camera:** slow, smooth aerial drone shot flying forward along the coast, high, looking down at about 30°

> Barren ancient Earth, about 430 million years ago. A vast, empty, rocky shoreline under a flat grey overcast sky. The land is bare grey and brown rock and sand, covered only by low patches of green moss, liverworts and tiny primitive plants a few centimetres tall. No trees, no grass, no shrubs, no animals anywhere. Waves break on the empty coast with white foam. Wind blows spray and dust across the land. Slow aerial drone shot gliding forward along the coastline. Desolate, silent, primordial.

*Negative prompt, add:* trees, forest, grass, bushes, flowers, animals, buildings, roads.

## Shot 4a · 25–30 s · "66 million years ago"
**Clip:** `shot4a.mp4` (≥ 5.7 s) · **Camera:** low-angle wide shot from behind the dinosaurs, slight handheld feel; shake in the last second

> Late Cretaceous coastline at dusk, 66 million years ago, with tall cycads and conifers. A herd of long-necked sauropods and a few theropod dinosaurs stand on the shore and slowly raise their heads to look up as a huge fiery meteor streaks across the orange and purple sky, trailing flames and smoke and lighting the whole scene orange. In the final second the horizon explodes in a blinding white flash.

*For the cut:* the clip should end on the white flash. The 0.4 s white transition then becomes the impact, and the film cuts underwater.

## Shot 4b · 30–35 s · "The shark swims on"
**Clip:** `shot4b.mp4` (≥ 5.6 s) · **Camera:** locked-off side view, mid-water

> Underwater in a dim teal sea just after an asteroid impact. A shark swims calmly from left to right across the frame, steady and unbothered. Above it, the water surface flickers with orange and white light from the burning sky. Light beams pulse irregularly through the water, and fine dark ash slowly sinks through the frame. The shark keeps a slow, steady pace. Tense but calm.

## Shot 5a · 35–37.5 s · "Still here"
**Clip:** `shot5a.mp4` (≥ 3.4 s) · **Camera:** close-up, locked-off, at eye level with the shark

> Close-up of a modern great white shark gliding slowly past the camera in clear, bright blue ocean water, its grey back and white belly sharply defined. Its dark eye, gill slits and scarred skin fill the frame as it passes, with sunlight caustics rippling across its body. Crystal-clear water, sunbeams, majestic and calm.

## Shot 5b · 37.5–40 s · "Older than trees"
**Clip:** `shot5b.mp4` (≥ 3.0 s) · **Camera:** smooth tilt up from the forest floor to the canopy

> A sunlit old-growth forest of very tall trees. The camera starts low among ferns on the forest floor and tilts smoothly upward along the giant trunks to the bright green canopy, with golden sunbeams streaming through the leaves and light haze in the air. Peaceful, warm, awe-inspiring.

*For the transition:* if your tool supports first-and-last-frame (keyframe) control, use the final frame of 5a as the first frame of 5b. You can then make one continuous clip with an in-camera transition where blue water light becomes forest light.

---

## Science check (why these shots are accurate)

- **About 450 Mya, the first sharks.** The oldest shark-like evidence is scales from the Late Ordovician, about 450 million years ago. Trilobites and armoured jawless fish lived in the same seas. Early sharks were small and spiny, so the prompt avoids anything that looks like a great white.
- **No trees.** At that time, life on land was limited to mosses and liverwort-like plants. The first true trees, such as *Wattieza* and *Archaeopteris*, appeared about 385 Mya, roughly 65 million years after sharks. That fact is where the title "Older Than Trees" comes from.
- **66 Mya, the Chicxulub impact.** Non-avian dinosaurs died out. Sharks lost many species but the group survived.
- **Great white.** *Carcharodon carcharias* is a recent species, a few million years old. It stands in for "modern sharks" in shot 5.
