#!/usr/bin/env python3
"""Generate any missing Coco y Mango illustration.

Runs in CI, where outbound network is unrestricted. The Anthropic Cloud routine that
writes the stories cannot do this: its egress proxy returns 403 for api.openai.com
(verified 2026-08-22, run cse_012J5AbhYMTChLbkBHuMaBC6), which is why eight stories
shipped cartoonless between 4 July and 22 August 2026.

For every story 1..N declared by index.html that has no imagenes/imagenNN.png, this
generates one from the story's own "image_prompt" field, falling back to a prompt built
from the character bible plus the title. Writes nothing when every story already has an
illustration, so it is safe to run on every push.

  OPENAI_API_KEY=... python3 bin/illustrate.py [--dry-run]
"""
import base64
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry-run" in sys.argv

STYLE_OPEN = "Soft dreamy painterly 3D children's book illustration style."
STYLE_CLOSE = (
    "STYLE: Soft painterly 3D rendering like a children's storybook, Pixar-meets-storybook. "
    "Warm saturated colors. Soft diffused lighting. NOT hyper-realistic: soft, stylized, magical. "
    "Square 1:1 format."
)
BIBLE = (
    "COCO: taller, bright lime-green cartoon lizard with a yellow-cream belly and a yellow spiky "
    "ridge running down his back and tail, large round expressive eyes with GREEN irises, friendly "
    "rounded snout, slender body. "
    "MANGO: shorter and stockier, warm orange-golden cartoon lizard the color of a ripe mango, "
    "rounder cuter face with NO spikes, large round eyes with ORANGE-AMBER irises."
)


def declared_count(index_html):
    m = re.search(r"length:\s*(\d+)", index_html)
    if not m:
        sys.exit("ERROR: could not read the STORIES 'length: N' value from index.html")
    return int(m.group(1))


def build_prompt(story, number):
    """The story's own art brief wins. The fallback is deliberately generic but on-model."""
    brief = (story.get("image_prompt") or "").strip()
    if brief:
        return brief
    title = (story.get("title") or f"historia {number}").strip()
    opening = " ".join(story.get("content", [])[1:3])[:600]
    return (
        f"{STYLE_OPEN}\n\n"
        f"Two cartoon lizards in a scene from the Spanish children's story \"{title}\", "
        f"set in a small town in Colima, Mexico. {BIBLE}\n\n"
        f"SCENE (from the story): {opening}\n\n"
        f"{STYLE_CLOSE}"
    )


def generate(prompt, out_path, api_key):
    body = json.dumps({
        "model": "gpt-image-1.5",
        "prompt": prompt,
        "size": "1024x1024",
        "quality": "high",
        "n": 1,
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        payload = json.load(resp)
    item = payload["data"][0]
    if item.get("b64_json"):
        blob = base64.b64decode(item["b64_json"])
    else:
        with urllib.request.urlopen(item["url"], timeout=120) as img:
            blob = img.read()
    if len(blob) < 50_000:
        raise RuntimeError(f"refusing to write a {len(blob)}-byte image to {out_path}")
    with open(out_path, "wb") as fh:
        fh.write(blob)
    return len(blob)


def main():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
        count = declared_count(fh.read())

    missing = []
    for i in range(1, count + 1):
        nn = f"{i:02d}"
        img = os.path.join(ROOT, "imagenes", f"imagen{nn}.png")
        if not os.path.exists(img) or os.path.getsize(img) == 0:
            missing.append((i, nn, img))

    if not missing:
        print(f"All {count} stories already have an illustration. Nothing to generate.")
        return 0

    print(f"{len(missing)} illustration(s) missing: {', '.join(nn for _, nn, _ in missing)}")

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key and not DRY:
        print("ERROR: OPENAI_API_KEY is not set, so the missing illustrations cannot be generated.")
        print("       The publish gate will now block the deploy, which is the correct outcome:")
        print("       the live site keeps its last good state rather than showing a cartoonless story.")
        return 1

    failures = 0
    for number, nn, img in missing:
        story_path = os.path.join(ROOT, "historias", f"historia{nn}.json")
        if not os.path.exists(story_path):
            print(f"  story {nn}: no JSON at {story_path}, skipping (the gate will catch this)")
            failures += 1
            continue
        with open(story_path, encoding="utf-8") as fh:
            story = json.load(fh)
        prompt = build_prompt(story, number)
        source = "story image_prompt" if story.get("image_prompt") else "fallback (title + opening)"
        print(f"  story {nn}: generating from {source}")
        if DRY:
            print(f"    [dry run] {prompt[:200]}...")
            continue
        try:
            size = generate(prompt, img, api_key)
            print(f"    wrote {img} ({size:,} bytes)")
        except Exception as exc:  # noqa: BLE001 - the reason matters more than the type
            print(f"    FAILED: {exc}")
            failures += 1

    if failures:
        print(f"\n{failures} illustration(s) could not be generated. The gate will block the deploy.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
