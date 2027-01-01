r"""Retro Diffusion Studio 2.0 (rds_*) live smoke battery.

Runs against the already-running rd-engine instance (does NOT stop or restart it).
Uses ONLY free local operations and a dry-run Cloud API v2 cost quote
(check_cost=True — zero credits spent). Never prints linked_email or API keys.

Run: .venv\Scripts\python tests\test_rds.py
"""
import asyncio
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server as S  # noqa: E402

S.OUT_DIR.mkdir(parents=True, exist_ok=True)
SRC = S.OUT_DIR / "rds_test_src.png"
REF = S.OUT_DIR / "rds_test_ref.png"

# Synthetic 64x64 RGBA test sprite (red square + green dot on transparent background)
im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rectangle([12, 12, 51, 51], fill=(220, 60, 40, 255), outline=(30, 15, 10, 255), width=2)
d.ellipse([24, 24, 39, 39], fill=(80, 200, 110, 255))
im.save(SRC)

# Synthetic 16x16 cool palette reference
ref = Image.new("RGBA", (16, 16), (20, 40, 90, 255))
dr = ImageDraw.Draw(ref)
dr.rectangle([0, 0, 7, 15], fill=(60, 140, 220, 255))
dr.rectangle([8, 0, 15, 7], fill=(160, 230, 255, 255))
ref.save(REF)

FAILED = []
PASSED = 0
GENERATED = {}


def check(name, cond, detail=""):
    global PASSED
    if cond:
        PASSED += 1
        print(f"  PASS  {name}" + (f"  {detail}" if detail else ""))
    else:
        FAILED.append(name)
        print(f"  FAIL  {name}  {detail}")


def has_valid_png(res, exact_size=None, min_size=None):
    if not isinstance(res, dict):
        return False, f"not dict: {repr(res)[:160]}"
    imgs = res.get("images") or []
    if not imgs:
        return False, f"no images: {repr(res)[:200]}"
    p = Path(imgs[0]["path"])
    if not p.is_file():
        return False, f"missing file: {p}"
    with Image.open(p) as out_im:
        w, h = out_im.size
        if exact_size and (w, h) != exact_size:
            return False, f"expected {exact_size}, got {(w, h)}"
        if min_size and (w < min_size[0] or h < min_size[1]):
            return False, f"expected >= {min_size}, got {(w, h)}"
    return True, f"{p} ({w}x{h})"


async def main():
    caps = await S.px_capabilities()
    rds_cap = caps.get("retro_diffusion_studio") or {}
    check("px_capabilities: studio available", rds_cap.get("available") is True, repr(rds_cap)[:180])

    st = await S.rds_status(include_models=True)
    check("rds_status: backend up", st.get("backend") == "up", str(st.get("url")))
    check("rds_status: linked_email redacted", "linked_email" not in json.dumps(st))

    mods = await S.rds_list_models()
    check("rds_list_models: native core present", mods.get("has_native_core") is True,
          f"flow64={mods.get('has_rd_flow64')} llm={mods.get('has_local_llm')} bg={mods.get('has_bg_removal')}")

    rot = await S.rds_rotate(str(SRC), angle=45.0)
    ok, det = has_valid_png(rot, min_size=(65, 65))
    check("rds_rotate (45 deg non-clipping)", ok, det)

    kc = await S.rds_kcentroid(str(SRC), target_w=32, target_h=32)
    ok, det = has_valid_png(kc, exact_size=(32, 32))
    check("rds_kcentroid (32x32)", ok, det)

    pal = await S.rds_palettize(str(SRC), colors=8)
    ok, det = has_valid_png(pal, exact_size=(64, 64))
    check("rds_palettize (8 colors)", ok, det)

    ct = await S.rds_color_transfer(str(SRC), str(REF))
    ok, det = has_valid_png(ct, exact_size=(64, 64))
    check("rds_color_transfer", ok, det)

    pf = await S.rds_pix_fix(str(SRC), mode="standard")
    ok, det = has_valid_png(pf)
    check("rds_pix_fix (standard)", ok, det)

    rb = await S.rds_remove_bg(str(SRC))
    ok, det = has_valid_png(rb, exact_size=(64, 64))
    check("rds_remove_bg (BiRefNet)", ok, det)

    dec = await S.rds_decide_settings("a tiny red health potion sprite")
    check("rds_decide_settings", isinstance(dec, dict) and bool(dec), repr(dec)[:180])

    exp = await S.rds_expand_prompt("red health potion", style_id="default", width=64, height=64)
    check("rds_expand_prompt", isinstance(exp, dict) and bool(exp.get("expanded_prompt") or exp), repr(exp)[:180])

    fl = await S.rds_flow64("a glowing blue crystal shard, game icon", steps=8, transparent=True)
    ok, det = has_valid_png(fl, exact_size=(64, 64))
    check("rds_flow64 (64x64 transparent)", ok, det)
    if ok:
        GENERATED["flow64"] = fl["images"][0]["path"]

    gen = await S.rds_generate(
        "a wooden treasure chest with gold trim, game icon",
        width=64,
        height=64,
        steps=10,
        remove_bg=True,
    )
    ok, det = has_valid_png(gen, exact_size=(64, 64))
    check("rds_generate (64x64 remove_bg)", ok, det)
    if ok:
        GENERATED["generate"] = gen["images"][0]["path"]

    ed = await S.rds_edit(
        edit_mode="seam_tile",
        image_path=str(SRC),
        prompt="mossy dungeon stone floor tile",
        steps=8,
    )
    ok, det = has_valid_png(ed, exact_size=(64, 64))
    check("rds_edit (seam_tile)", ok, det)

    px = await S.rds_pixelate(image_path=str(SRC), max_side=64, steps=8)
    ok, det = has_valid_png(px, exact_size=(64, 64))
    check("rds_pixelate (max_side=64)", ok, det)

    cat = await S.rds_cloud_catalog()
    check("rds_cloud_catalog", isinstance(cat, dict) and bool(cat.get("styles") or cat.get("models") or cat.get("edit_tools")),
          f"keys={sorted(cat.keys()) if isinstance(cat, dict) else type(cat).__name__}")

    quote = await S.rds_cloud_generate("a red mushroom sprite", width=64, height=64, check_cost=True)
    check("rds_cloud_generate (check_cost=True dry-run)",
          isinstance(quote, dict) and quote.get("ok") is True and not quote.get("images"),
          repr(quote)[:200])

    await S.RDS_CONN.close()

    print("\nGENERATED FOR VISUAL QA:", json.dumps(GENERATED))
    print(f"\n{PASSED} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
        sys.exit(1)
    print("ALL GREEN")


if __name__ == "__main__":
    asyncio.run(main())
