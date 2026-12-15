---
name: pixverse-v7-prompts
description: Pick and adapt a creator-credited PixVerse video prompt (V6 Max, V6, C1, V5.x, plus original V7 Fusion recipes) for text-to-video, image-to-video, transitions, or reference-driven scenes. Use when someone wants a PixVerse prompt, a shot sequence, or a starting point for a music video.
---

# PixVerse V7 Prompts

## Install

Clone the repository into the skills directory for your client. Keep the data folder beside this file.

**Claude Code**

```sh
git clone https://github.com/freebeatfit/awesome-pixverse-v7-prompts.git ~/.claude/skills/pixverse-v7-prompts
```

**Codex**

```sh
git clone https://github.com/freebeatfit/awesome-pixverse-v7-prompts.git ~/.agents/skills/pixverse-v7-prompts
```

Open a new session and ask for a PixVerse prompt based on your scene, image, or song.

## Adapt a V7 Fusion recipe

Start with [V7-FUSION.md](V7-FUSION.md) when the user has V7 Fusion access and wants to combine visuals with a song. Match the musical events to cues in their excerpt, include at least one visual reference, and leave an ASCII space after each `@ref_name`. Reference audio totals 3–30 seconds. Return the adapted text in a copyable code block and identify it as an original starting template.

## Adapt a gallery example

Read [data/prompts.json](data/prompts.json) and choose an example by the user's idea, available inputs and model. Open the entry's `data/prompts/<id>.txt` and adapt the shot order, movement and sound to their scene. Return the text in a copyable code block. Credit the example's creator, model and source link from the entry.

For a text-to-video or starting-image prompt, subscribers can paste it into the [Freebeat video generator](https://freebeat.ai/pixverse-v7-ai-video-generator?utm_source=github&utm_medium=awesome_repo&utm_campaign=pixverse_v7), which currently uses PixVerse V6 Max for clips up to 15 seconds. For a different input mode, use the example's source to see what it needs.
