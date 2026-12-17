# Brewed to Perfection: A Sleepy Owl Barista's First Latte Art

[![make.fun competition](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)
[![rank](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/m1651/makefun-sleepy-owl-latte/rank.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/leaderboard)
[![reward](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/m1651/makefun-sleepy-owl-latte/reward.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)

A tiny, sleepy owl barista stands on a stack of books behind a cozy cafe
counter at sunrise — one eye half-shut under a droopy, lashed eyelid, head
feathers ruffled, tongue tip out in concentration — carefully pouring steamed
milk from a steel pitcher into an oversized teal mug. The latte art it reveals
is a hilariously crooked heart: one lobe far too big, the other shrunken, the
tip bent sideways with a little drip trail escaping over the rim. String
lights, a chalk menu board, shelf jars, counter bunting and drifting "Zzz"s
complete the morning-cafe scene.

## How to run

```sh
python3 main.py
```

Stdlib only (no Pillow). The program renders the illustration at 2x with a
small scanline rasteriser, box-downscales it, and writes a 1024x1024 PNG to
`/output/entry.png` (falling back to `entry.png` beside the script if
`/output` is not writable).
