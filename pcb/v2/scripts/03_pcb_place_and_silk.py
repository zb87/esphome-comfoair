#!/usr/bin/env python3
"""Stage 3: Place 43-component minimal-USB + single-BOOT-button layout (47.8x44.8mm, R=2.0mm,
zero mounting holes, U1 shifted East, 6-pin H1 on Bottom under CN1 overhang with EN), add L1/L2 RF
keepouts, style 28mil/4mil silkscreen Top-Left-first without body/pad/text overlaps, add
Front & Back pin labels for CN1/CN2/H1/J1, and add bottom-left Front Title Block.
"""
from __future__ import annotations
import json
import math
import os
import subprocess
import sys
import time

BASE_DIR = "/home/zb/code/esphome-comfoair/pcb/v2"
DATA_DIR = os.path.join(BASE_DIR, "design-data")
IMG_DIR = os.path.join(BASE_DIR, "images")
SKILL_SCRIPTS = "/home/zb/.gemini/config/skills/easyeda-pcb-learnings/scripts"
BATCH_OPS = os.path.join(SKILL_SCRIPTS, "pcb-batch-ops.py")
DRC_PRECHECK = os.path.join(SKILL_SCRIPTS, "pcb-drc-precheck.py")

META = json.load(open(os.path.join(DATA_DIR, "project_meta.json"), encoding="utf-8"))
PROJECT = META["projectUuid"]
PCB_UUID = META["pcbUuid"]

MIL = 39.37007874  # 1 mm in EasyEDA PCB units (mil)
PLANNED = json.load(open(os.path.join(DATA_DIR, "planned_placement.json"), encoding="utf-8"))


def cli(args: list[str], parse_json: bool = False, retries: int = 3):
    for attempt in range(retries + 1):
        p = subprocess.run(["easyeda"] + args, capture_output=True, text=True)
        if p.returncode == 0:
            return json.loads(p.stdout) if parse_json else p.stdout
        combined = p.stdout + "\n" + p.stderr
        if attempt < retries and ("DISPATCH_FAILED" in combined or "deadline exceeded" in combined or "CONNECTOR_QUEUE_BLOCKED" in combined):
            wait_s = 6.0 if "CONNECTOR_QUEUE_BLOCKED" in combined else 3.0
            print(f"  [retry {attempt+1}/{retries}] sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
            continue
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(args)}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")


def save_reload_pcb() -> None:
    sv = cli(["pcb", "save", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
    assert sv.get("result", sv).get("saved") is True, f"PCB save failed: {sv}"
    cli(["doc", "reload", "--project", PROJECT, "--doc", PCB_UUID])


def mm_to_mil(mm: float) -> float:
    return round(mm * MIL, 2)


def norm_bbox(raw: dict) -> tuple[float, float, float, float]:
    return (
        float(raw.get("minX", raw.get("MinX", 0.0))),
        float(raw.get("minY", raw.get("MinY", 0.0))),
        float(raw.get("maxX", raw.get("MaxX", 0.0))),
        float(raw.get("maxY", raw.get("MaxY", 0.0))),
    )


def box_gap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    gx = max(a[0] - b[2], b[0] - a[2])
    gy = max(a[1] - b[3], b[1] - a[3])
    if gx > 0 or gy > 0:
        return math.hypot(max(0.0, gx), max(0.0, gy))
    return -min(-gx, -gy)


def pad_obstacles(comps: dict[str, dict]) -> tuple[list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]]:
    top_pads, bot_pads = [], []
    for c in comps.values():
        for p in c.get("pads", []):
            px, py = float(p["x"]), float(p["y"])
            pw = float(p.get("width", 40.0))
            ph = float(p.get("height", 40.0))
            # easyeda pcb dump already returns pad width/height in board-aligned world coordinates
            rect = (px - pw / 2.0, py - ph / 2.0, px + pw / 2.0, py + ph / 2.0)
            lay = str(p.get("layer"))
            if lay in ("1", "12"):
                top_pads.append(rect)
            if lay in ("2", "12"):
                bot_pads.append(rect)
    return top_pads, bot_pads


def build_pin_label_specs(comps: dict[str, dict]) -> list[dict]:
    """Compute Front (Layer 3) & Back (Layer 4) target pin labels from live pad geometry & nets."""
    def pad_map(ref: str) -> dict[str, dict]:
        return {str(p["padNumber"]): p for p in comps[ref]["pads"]}

    cn1_p = pad_map("CN1")
    cn2_p = pad_map("CN2")
    h1_p = pad_map("H1")
    j1_p = pad_map("J1")

    cn1_names = {"1": ("12V", "V_EXT"), "2": ("TX", "COMFO_RS_TX"), "3": ("RX", "COMFO_RS_RX"), "4": ("GND", "GND")}
    cn2_names = {"1": ("12V", "V_EXT"), "2": ("TX", "CTRL_RS_TX"), "3": ("RX", "CTRL_RS_RX"), "4": ("GND", "GND")}
    h1_names = {"1": ("GND", "GND"), "2": ("SWS", "TLSR_SWS"), "3": ("3V3", "3V3"), "4": ("RX0", "RXD0"), "5": ("TX0", "TXD0"), "6": ("EN", "RESET")}
    j1_names = {"1": ("GND", "GND"), "2": ("3V3", "3V3"), "3": ("SCL", "I2C_SCL"), "4": ("SDA", "I2C_SDA")}

    specs = []
    # CN1 Front (Layer 3) & Back (Layer 4)
    for pnum, (lbl, exp_net) in cn1_names.items():
        assert cn1_p[pnum].get("net") == exp_net, f"CN1.{pnum} net mismatch: {cn1_p[pnum].get('net')} vs {exp_net}"
        py = float(cn1_p[pnum]["y"])
        specs.append({"key": f"CN1.{pnum}.F", "text": lbl, "layer": 3, "cx": mm_to_mil(36.7), "cy": py, "rot": 0, "size": 28, "lw": 4})
        specs.append({"key": f"CN1.{pnum}.B", "text": lbl, "layer": 4, "cx": mm_to_mil(36.3), "cy": py, "rot": 0, "size": 28, "lw": 4})

    # CN2 Front (Layer 3) & Back (Layer 4)
    for pnum, (lbl, exp_net) in cn2_names.items():
        assert cn2_p[pnum].get("net") == exp_net, f"CN2.{pnum} net mismatch: {cn2_p[pnum].get('net')} vs {exp_net}"
        py = float(cn2_p[pnum]["y"])
        # Top strip West of CN2 is X=[35.59..37.83] (2.24mm) -> center at 36.75mm with 28mil/4mil font
        specs.append({"key": f"CN2.{pnum}.F", "text": lbl, "layer": 3, "cx": mm_to_mil(36.7), "cy": py, "rot": 0, "size": 28, "lw": 4})
        specs.append({"key": f"CN2.{pnum}.B", "text": lbl, "layer": 4, "cx": mm_to_mil(36.3), "cy": py, "rot": 0, "size": 28, "lw": 4})

    # H1 Front (Layer 3) & Back (Layer 4) - in pad-free strip between CN1 pads (~41.15) & H1 body (43.70)
    for pnum, (lbl, exp_net) in h1_names.items():
        assert h1_p[pnum].get("net") == exp_net, f"H1.{pnum} net mismatch: {h1_p[pnum].get('net')} vs {exp_net}"
        py = float(h1_p[pnum]["y"])
        specs.append({"key": f"H1.{pnum}.F", "text": lbl, "layer": 3, "cx": mm_to_mil(42.45), "cy": py, "rot": 0, "size": 28, "lw": 4})
        specs.append({"key": f"H1.{pnum}.B", "text": lbl, "layer": 4, "cx": mm_to_mil(42.45), "cy": py, "rot": 0, "size": 28, "lw": 4})

    # J1 Front (Layer 3) & Back (Layer 4) - rotated 90deg just North of J1 body (Y=28.80..30.82mm)
    for pnum, (lbl, exp_net) in j1_names.items():
        assert j1_p[pnum].get("net") == exp_net, f"J1.{pnum} net mismatch: {j1_p[pnum].get('net')} vs {exp_net}"
        px = float(j1_p[pnum]["x"])
        specs.append({"key": f"J1.{pnum}.F", "text": lbl, "layer": 3, "cx": px, "cy": mm_to_mil(29.8), "rot": 90, "size": 28, "lw": 4})
        specs.append({"key": f"J1.{pnum}.B", "text": lbl, "layer": 4, "cx": px, "cy": mm_to_mil(29.8), "rot": 90, "size": 28, "lw": 4})

    return specs


def main() -> None:
    print("=== Opening PCB1 & verifying 43-component netlist ===", flush=True)
    cli(["doc", "open", PCB_UUID, "--project", PROJECT])

    silk_only = "--silk-only" in sys.argv
    cur = cli(["pcb", "list", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
    cur_comps = cur.get("result", cur).get("components", [])
    if not silk_only and len(cur_comps) != len(PLANNED["components"]):
        cli(["pcb", "import-changes", "--project", PROJECT, "--doc", PCB_UUID])
        save_reload_pcb()

    imp_dump_path = os.path.join(DATA_DIR, "pcb_imported_dump.json")
    cli(["pcb", "dump", "--include-copper", "--out", imp_dump_path, "--project", PROJECT, "--doc", PCB_UUID])
    imp_dump = json.load(open(imp_dump_path, encoding="utf-8"))
    imp_comps = {c["designator"]: c for c in imp_dump.get("components", []) if c.get("designator")}
    assert len(imp_comps) == len(PLANNED["components"]), f"Expected {len(PLANNED['components'])} PCB components, got {len(imp_comps)}"
    print(f"✓ Verified all {len(imp_comps)} components on PCB1", flush=True)

    bw_mm = PLANNED["board_mm"]["w"]
    bh_mm = PLANNED["board_mm"]["h"]
    br_mm = PLANNED["board_mm"]["radius"]
    bw_mil, bh_mil = mm_to_mil(bw_mm), mm_to_mil(bh_mm)

    if not silk_only:
        cli([
            "pcb", "outline-round",
            "--rect", f"0,0,{bw_mil},{bh_mil}",
            "--radius", f"{mm_to_mil(br_mm)}",
            "--project", PROJECT, "--doc", PCB_UUID,
        ])
        out_info = cli(["pcb", "outline-get", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
        print(f"✓ Board outline set: {bw_mm}x{bh_mm}mm R={br_mm}mm ->", out_info.get("result", out_info), flush=True)

        comp_specs = PLANNED["components"]
        print(f"=== Placing {len(comp_specs)} components ===", flush=True)
        for ref, spec in comp_specs.items():
            c = imp_comps[ref]
            pid = c["primitiveId"]
            tx = mm_to_mil(spec["x"])
            ty = mm_to_mil(spec["y"])
            trot = int(spec["rot"]) % 360
            tlay = "bottom" if spec["layer"] == 2 else "top"
            cur_lay = 2 if str(c.get("layer")) in ("2", "bottom") else 1
            if abs(c["x"] - tx) < 0.5 and abs(c["y"] - ty) < 0.5 and int(c.get("rotation", 0)) % 360 == trot and cur_lay == spec["layer"]:
                continue
            if c.get("locked"):
                cli(["pcb", "lock", "--unlock", "--ids", pid, "--project", PROJECT, "--doc", PCB_UUID])
            patch = {"x": tx, "y": ty, "rotation": trot, "layer": tlay}
            cli(["pcb", "modify", "--id", pid, "--patch", json.dumps(patch), "--project", PROJECT, "--doc", PCB_UUID])

        save_reload_pcb()

        placed_path = os.path.join(DATA_DIR, "pcb_placed_dump.json")
        cli(["pcb", "dump", "--include-copper", "--out", placed_path, "--project", PROJECT, "--doc", PCB_UUID])
        placed = json.load(open(placed_path, encoding="utf-8"))
        comps = {c["designator"]: c for c in placed["components"] if c.get("designator")}

        for cn in ("CN1", "CN2"):
            c = comps[cn]
            pads = {str(p["padNumber"]): (p["x"] / MIL, p["y"] / MIL) for p in c["pads"]}
            assert pads["1"][1] < pads["2"][1] < pads["3"][1] < pads["4"][1], f"{cn} pad order not South->North: {pads}"
            bmax_x = c["bbox"]["maxX"] / MIL
            assert bmax_x - pads["1"][0] > 7.0, f"{cn} shroud not opening East!"
            print(f"✓ {cn} verified: shroud East (maxX={bmax_x:.2f}mm), V_EXT(1)@Y={pads['1'][1]:.2f}..GND(4)@Y={pads['4'][1]:.2f}", flush=True)

        for bot_ref in ("U5", "H1"):
            assert str(comps[bot_ref]["layer"]) in ("2", "bottom"), f"{bot_ref} must be Bottom, got {comps[bot_ref]['layer']}"
        u5b = comps["U5"]["bbox"]
        u5_x0, u5_y0, u5_x1, u5_y1 = u5b["minX"] / MIL, u5b["minY"] / MIL, u5b["maxX"] / MIL, u5b["maxY"] / MIL
        u5_pads = {str(p["padNumber"]): (p["x"] / MIL, p["y"] / MIL) for p in comps["U5"]["pads"]}
        u5_sws_x, u5_sws_y = u5_pads["11"]
        print(f"✓ Bottom U5=[{u5_x0:.2f}..{u5_x1:.2f}, {u5_y0:.2f}..{u5_y1:.2f}]mm, Bottom H1 @ ({comps['H1']['x']/MIL:.2f},{comps['H1']['y']/MIL:.2f})mm", flush=True)

        for ref, c in comps.items():
            if ref == "U5":
                continue
            for p in c["pads"]:
                if str(p.get("layer")) == "12":
                    px, py = p["x"] / MIL, p["y"] / MIL
                    assert not (u5_x0 - 0.5 <= px <= u5_x1 + 0.5 and u5_y0 - 0.5 <= py <= u5_y1 + 0.5), (
                        f"THT pin {ref}.{p.get('padNumber')} at ({px:.2f},{py:.2f}) intrudes into Bottom U5!"
                    )
        assert (comps["H1"]["x"] - comps["CN1"]["x"]) / MIL >= 4.5, "H1 too close to CN1 THT pads!"

        top_live = []
        for ref, c in comps.items():
            if str(c.get("layer")) in ("2", "bottom"):
                continue
            b = c["bbox"]
            ax0, ay0, ax1, ay1 = b["minX"] / MIL, b["minY"] / MIL, b["maxX"] / MIL, b["maxY"] / MIL
            top_live.append((ref, ax0, ay0, ax1, ay1))
            assert not (ax0 < 17.5 and ay0 < 7.2), f"Live Top part {ref} enters U5 SW RF window: ({ax0:.2f},{ay0:.2f})"
            dx = max(ax0 - u5_sws_x, 0.0, u5_sws_x - ax1)
            dy = max(ay0 - u5_sws_y, 0.0, u5_sws_y - ay1)
            assert math.hypot(dx, dy) >= 2.0, f"Live Top part {ref} too close to U5.11 SWS PTH: {math.hypot(dx, dy):.2f}mm"

        for i in range(len(top_live)):
            r1, a0, a1, a2, a3 = top_live[i]
            for j in range(i + 1, len(top_live)):
                r2, b0, b1, b2, b3 = top_live[j]
                gx = max(a0 - b2, b0 - a2)
                gy = max(a1 - b3, b1 - a3)
                gap = max(gx, gy) if (gx > 0 or gy > 0) else -min(-gx, -gy)
                assert gap >= 0.40, f"Live courtyard overlap/tight {r1} <-> {r2}: gap={gap:.2f}mm"
        print(f"✓ Live Top ({len(top_live)}) & Bottom (2) clearances, H1/CN1 separation, U5 RF window, and SWS clearance verified!", flush=True)

        mech_ids = [comps[r]["primitiveId"] for r in ("U1", "U5", "CN1", "CN2", "USB1", "H1", "J1")]
        for i in range(0, len(mech_ids), 4):
            cli(["pcb", "lock", "--ids", ",".join(mech_ids[i:i + 4]), "--project", PROJECT, "--doc", PCB_UUID])
        print("✓ Locked mechanical parts (U1, U5, CN1, CN2, USB1, H1, J1)", flush=True)

        print("=== Updating L1 & L2 RF antenna keepouts (U1-shifted + U5 SW) ===", flush=True)
        reg_raw = cli(["pcb", "region", "list", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
        old_regs = [r["primitiveId"] for r in reg_raw.get("result", reg_raw).get("regions", [])]
        if old_regs:
            for i in range(0, len(old_regs), 4):
                cli(["pcb", "region", "delete", "--ids", ",".join(old_regs[i:i + 4]), "--project", PROJECT, "--doc", PCB_UUID])

        u5_ko_rect = f"0,0,{mm_to_mil(17.6)},{mm_to_mil(7.3)}"
        u1_ko_rect = f"{mm_to_mil(14.5)},{mm_to_mil(37.29)},{mm_to_mil(34.1)},{mm_to_mil(bh_mm)}"
        for lay in (1, 2):
            for rect in (u5_ko_rect, u1_ko_rect):
                cli([
                    "pcb", "region", "create",
                    "--rect", rect, "--layer", str(lay),
                    "--rule", "no-wires", "--rule", "no-pours", "--rule", "no-fills",
                    "--locked", "--project", PROJECT, "--doc", PCB_UUID,
                ])
        print(f"✓ RF keepouts set on L1 & L2: U1 North {u1_ko_rect} + U5 SW {u5_ko_rect}", flush=True)

    # Silkscreen Overhaul: stroke font ("default", line-width 4 mil) at 28 mil height Top & Bottom
    print("=== Styling stroke designators (<=4 IDs/chunk) ===", flush=True)
    pre_silk_path = os.path.join(DATA_DIR, "pcb_pre_silk_dump.json")
    cli(["pcb", "dump", "--include-copper", "--out", pre_silk_path, "--project", PROJECT, "--doc", PCB_UUID])
    d_silk = json.load(open(pre_silk_path, encoding="utf-8"))
    top_des_ids = [s["ID"] for s in d_silk.get("silk", []) if s.get("Key") == "Designator" and s.get("visible") and str(s.get("Layer")) == "3"]
    bot_des_ids = [s["ID"] for s in d_silk.get("silk", []) if s.get("Key") == "Designator" and s.get("visible") and str(s.get("Layer")) == "4"]
    if top_des_ids:
        subprocess.run([
            "python3", BATCH_OPS, "silk-set", "--project", PROJECT, "--doc", PCB_UUID,
            "--ids", ",".join(top_des_ids),
            "--font-family", "default", "--font-size", "28", "--line-width", "4", "--rotation", "0",
        ], check=True)
    if bot_des_ids:
        subprocess.run([
            "python3", BATCH_OPS, "silk-set", "--project", PROJECT, "--doc", PCB_UUID,
            "--ids", ",".join(bot_des_ids),
            "--font-family", "default", "--font-size", "28", "--line-width", "4", "--rotation", "0",
        ], check=True)

    # Place/update Front & Back pin-name labels + Bottom-Left Title Block BEFORE designator resolution
    print("=== Adding & centering Front (Layer 3) + Back (Layer 4) pin-name labels & Title Block ===", flush=True)
    save_reload_pcb()
    pin_prep_path = os.path.join(DATA_DIR, "pcb_for_pinlabels.json")
    cli(["pcb", "dump", "--include-copper", "--out", pin_prep_path, "--project", PROJECT, "--doc", PCB_UUID])
    d_pp = json.load(open(pin_prep_path, encoding="utf-8"))
    comps_pp = {c["designator"]: c for c in d_pp["components"] if c.get("designator")}
    pin_specs = build_pin_label_specs(comps_pp)
    pin_specs.extend([
        {"key": "TITLE.1", "text": "ComfoAir v2.0",            "layer": 3, "cx": 265.0, "cy": 224.0, "minx": 45.0, "maxy": 252.0, "rot": 0, "size": 52, "lw": 6.0},
        {"key": "TITLE.2", "text": "Antigravity + peterzhang", "layer": 3, "cx": 325.0, "cy": 152.0, "minx": 45.0, "maxy": 170.0, "rot": 0, "size": 34, "lw": 4.5},
        {"key": "TITLE.3", "text": "2026-11-29",               "layer": 3, "cx": 185.0, "cy":  90.0, "minx": 45.0, "maxy": 108.0, "rot": 0, "size": 34, "lw": 4.5},
    ])

    existing_free = [s for s in d_pp.get("silk", []) if s.get("Kind") != "attribute" and not s.get("CompID") and s.get("visible")]
    used_free_ids: set[str] = set()
    spec_to_id: dict[str, str] = {}
    for sp in pin_specs:
        # Match unused free silk with exact (Layer, Text) if re-running idempotently
        matches = []
        for s in existing_free:
            if s["ID"] not in used_free_ids and int(s.get("Layer", 0)) == sp["layer"] and s.get("Text") == sp["text"]:
                sb = norm_bbox(s["BBox"]) if s.get("BBox") else (s["X"], s["Y"], s["X"], s["Y"])
                scx, scy = (sb[0] + sb[2]) / 2.0, (sb[1] + sb[3]) / 2.0
                matches.append((math.hypot(scx - sp["cx"], scy - sp["cy"]), s["ID"]))
        if matches and (sp["key"].startswith("TITLE.") or min(matches)[0] < 120.0):
            sid = min(matches)[1]
            used_free_ids.add(sid)
            spec_to_id[sp["key"]] = sid
            cli([
                "pcb", "silk-set", "--ids", sid,
                "--font-family", "default", "--font-size", str(sp["size"]),
                "--line-width", str(sp["lw"]), "--rotation", str(sp["rot"]),
                "--project", PROJECT, "--doc", PCB_UUID,
            ])
        else:
            res = cli([
                "pcb", "silk-add",
                "--text", sp["text"],
                "--x", f"{sp['cx']:.2f}", "--y", f"{sp['cy']:.2f}",
                "--layer", str(sp["layer"]),
                "--font-family", "default",
                "--font-size", str(sp["size"]),
                "--line-width", str(sp["lw"]),
                "--rotation", str(sp["rot"]),
                "--project", PROJECT, "--doc", PCB_UUID,
            ], parse_json=True)
            sid = res.get("result", {}).get("primitiveId") or res.get("result", {}).get("id")
            if sid:
                spec_to_id[sp["key"]] = sid

    # Re-dump measured free silk BBoxes and align pins by center & Title Block by (MinX, MaxY)
    save_reload_pcb()
    pin_meas_path = os.path.join(DATA_DIR, "pcb_pinlabels_measured.json")
    cli(["pcb", "dump", "--include-copper", "--out", pin_meas_path, "--project", PROJECT, "--doc", PCB_UUID])
    d_pm = json.load(open(pin_meas_path, encoding="utf-8"))
    silk_by_id = {s["ID"]: s for s in d_pm.get("silk", [])}

    for sp in pin_specs:
        sid = spec_to_id.get(sp["key"])
        if not sid or sid not in silk_by_id:
            cands = [
                (math.hypot(float(s["X"]) - sp["cx"], float(s["Y"]) - sp["cy"]), s["ID"])
                for s in d_pm.get("silk", [])
                if s.get("Kind") != "attribute" and not s.get("CompID") and int(s.get("Layer", 0)) == sp["layer"] and s.get("Text") == sp["text"]
            ]
            sid = min(cands)[1]
            spec_to_id[sp["key"]] = sid
        s = silk_by_id[sid]
        sb = norm_bbox(s["BBox"])
        if "minx" in sp and "maxy" in sp:
            nx = round(float(s["X"]) + (sp["minx"] - sb[0]), 2)
            ny = round(float(s["Y"]) + (sp["maxy"] - sb[3]), 2)
        else:
            cur_cx = (sb[0] + sb[2]) / 2.0
            cur_cy = (sb[1] + sb[3]) / 2.0
            nx = round(float(s["X"]) + (sp["cx"] - cur_cx), 2)
            ny = round(float(s["Y"]) + (sp["cy"] - cur_cy), 2)
        if abs(nx - float(s["X"])) > 0.5 or abs(ny - float(s["Y"])) > 0.5:
            cli(["pcb", "silk-set", "--ids", sid, "--x", str(nx), "--y", str(ny), "--project", PROJECT, "--doc", PCB_UUID])

    # Re-dump measured pin/title labels & all 28mil/4mil designators, then place ALL designators Top-Left-first
    save_reload_pcb()
    res_path = os.path.join(DATA_DIR, "pcb_pre_resolve_dump.json")
    cli(["pcb", "dump", "--include-copper", "--out", res_path, "--project", PROJECT, "--doc", PCB_UUID])
    d_res = json.load(open(res_path, encoding="utf-8"))
    comps_res = {c["designator"]: c for c in d_res["components"] if c.get("designator")}
    top_pads, bot_pads = pad_obstacles(comps_res)
    top_bodies = [norm_bbox(c["bbox"]) for c in comps_res.values() if str(c.get("layer")) not in ("2", "bottom")]
    bot_bodies = [norm_bbox(c["bbox"]) for c in comps_res.values() if str(c.get("layer")) in ("2", "bottom")]
    comp_by_pid = {c["primitiveId"]: c for c in comps_res.values()}

    def move_silk_center(s_obj: dict, tx: float, ty: float, rot: int | None = None) -> tuple[float, float, float, float]:
        if rot is not None and int(s_obj.get("Rotation", 0)) % 360 != rot % 360:
            cli(["pcb", "silk-set", "--ids", s_obj["ID"], "--rotation", str(rot % 360), "--project", PROJECT, "--doc", PCB_UUID])
            tmp_p = os.path.join(DATA_DIR, "pcb_tmp_rot.json")
            cli(["pcb", "dump", "--include-copper", "--out", tmp_p, "--project", PROJECT, "--doc", PCB_UUID])
            d_tmp = json.load(open(tmp_p, encoding="utf-8"))
            s_obj = next(x for x in d_tmp["silk"] if x["ID"] == s_obj["ID"])
        sb = norm_bbox(s_obj["BBox"])
        cx, cy = (sb[0] + sb[2]) / 2.0, (sb[1] + sb[3]) / 2.0
        nx = round(float(s_obj["X"]) + (tx - cx), 2)
        ny = round(float(s_obj["Y"]) + (ty - cy), 2)
        cli(["pcb", "silk-set", "--ids", s_obj["ID"], "--x", str(nx), "--y", str(ny), "--project", PROJECT, "--doc", PCB_UUID])
        dx, dy = tx - cx, ty - cy
        return (sb[0] + dx, sb[1] + dy, sb[2] + dx, sb[3] + dy)

    R_CORNER = mm_to_mil(2.0)  # 78.74 mil rounded corners

    def inside_board(box: tuple[float, float, float, float], m: float = 12.0) -> bool:
        x0, y0, x1, y1 = box
        if x0 < m or y0 < m or x1 > bw_mil - m or y1 > bh_mil - m:
            return False
        r_in_sq = (R_CORNER - m) ** 2
        if x0 < R_CORNER and y0 < R_CORNER and ((R_CORNER - x0) ** 2 + (R_CORNER - y0) ** 2 > r_in_sq):
            return False
        if x1 > bw_mil - R_CORNER and y0 < R_CORNER and ((x1 - (bw_mil - R_CORNER)) ** 2 + (R_CORNER - y0) ** 2 > r_in_sq):
            return False
        if x0 < R_CORNER and y1 > bh_mil - R_CORNER and ((R_CORNER - x0) ** 2 + (y1 - (bh_mil - R_CORNER)) ** 2 > r_in_sq):
            return False
        if x1 > bw_mil - R_CORNER and y1 > bh_mil - R_CORNER and ((x1 - (bw_mil - R_CORNER)) ** 2 + (y1 - (bh_mil - R_CORNER)) ** 2 > r_in_sq):
            return False
        return True

    def is_legal(cbox: tuple[float, float, float, float], pads_l, bodies_l, fixed_l, placed_l) -> bool:
        if not inside_board(cbox, m=12.0):
            return False
        for pb in pads_l:
            if box_gap(cbox, pb) < 8.0:
                return False
        for bb in bodies_l:
            if box_gap(cbox, bb) < 4.0:
                return False
        for sb in fixed_l:
            if box_gap(cbox, sb) < 6.0:
                return False
        for ob in placed_l:
            if box_gap(cbox, ob) < 6.0:
                return False
        return True

    def solve_designators_for_layer(layer_str: str, pads_l, bodies_l) -> None:
        fixed_l = [norm_bbox(s["BBox"]) for s in d_res.get("silk", []) if s.get("visible") and str(s.get("Layer")) == layer_str and s.get("Key") != "Designator"]
        des_items = [s for s in d_res.get("silk", []) if s.get("visible") and str(s.get("Layer")) == layer_str and s.get("Key") == "Designator"]
        is_bot_lay = (layer_str == "4")
        body_pairs_l = [
            (c["designator"], norm_bbox(c["bbox"]))
            for c in comps_res.values()
            if (str(c.get("layer")) in ("2", "bottom")) == is_bot_lay
        ]

        # Precompute fixed-obstacle legal candidates per part and solve tightest-constrained components first
        part_entries = []
        for s in des_items:
            comp = comp_by_pid.get(s.get("CompID")) or comps_res.get(s["Text"])
            assert comp is not None, f"No component found for designator {s}"
            cb = norm_bbox(comp["bbox"])
            other_bodies = [bb for r2, bb in body_pairs_l if r2 != comp["designator"]]
            sb0 = norm_bbox(s["BBox"])
            w0, h0 = sb0[2] - sb0[0], sb0[3] - sb0[1]
            cur_rot = int(round(float(s.get("Rotation", 0)))) % 180
            bx0, by0, bx1, by1 = cb
            cands = []
            for rot in (0, 90):
                tw, th = (w0, h0) if (rot % 180) == cur_rot else (h0, w0)
                rot_pen = 0 if rot == 0 else 1
                nw_top_tx, nw_top_ty = bx0 + tw / 2.0, by1 + 8.0 + th / 2.0
                xs_grid = sorted({
                    nw_top_tx, nw_top_tx - 16.0, nw_top_tx + 16.0,
                    (bx0 + bx1) / 2.0, bx1 - tw / 2.0,
                    12.5 + tw / 2.0, bw_mil - 12.5 - tw / 2.0,
                    bx0 - 6.0 - tw / 2.0, bx0 - 12.0 - tw / 2.0, bx0 - 20.0 - tw / 2.0,
                    bx1 + 6.0 + tw / 2.0, bx1 + 12.0 + tw / 2.0, bx1 + 20.0 + tw / 2.0,
                    *[bx0 + d for d in range(-96, int(bx1 - bx0) + 97, 8)],
                })
                ys_grid = sorted({
                    nw_top_ty, by1 + 12.0 + th / 2.0, by1 + 20.0 + th / 2.0,
                    by1 - th / 2.0, (by0 + by1) / 2.0, by0 + th / 2.0,
                    12.5 + th / 2.0, bh_mil - 12.5 - th / 2.0,
                    by0 - 6.0 - th / 2.0, by0 - 12.0 - th / 2.0, by0 - 20.0 - th / 2.0,
                    *[by1 + d for d in range(96, -int(by1 - by0) - 97, -8)],
                })
                seen_k = set()
                for tx in xs_grid:
                    for ty in ys_grid:
                        k = (rot, round(tx, 1), round(ty, 1))
                        if k in seen_k:
                            continue
                        seen_k.add(k)
                        cbox = (tx - tw / 2.0, ty - th / 2.0, tx + tw / 2.0, ty + th / 2.0)
                        own_g = box_gap(cbox, cb)
                        if own_g < 4.0 or own_g > 90.0:
                            continue
                        if not is_legal(cbox, pads_l, bodies_l, fixed_l, []):
                            continue
                        other_g = min((box_gap(cbox, bb) for bb in other_bodies), default=999.0)
                        c_minx, c_miny, c_maxx, c_maxy = cbox
                        is_above = c_miny >= by1 + 3.5
                        is_left  = c_maxx <= bx0 - 3.5
                        is_below = c_maxy <= by0 - 3.5
                        if is_above and c_minx <= (bx0 + bx1) / 2.0 + 10.0:
                            tier = 0
                        elif is_left and c_maxy >= (by0 + by1) / 2.0 - 10.0:
                            tier = 1
                        elif is_above and is_left:
                            tier = 2
                        elif is_above or is_left:
                            tier = 3
                        elif is_below and c_minx <= (bx0 + bx1) / 2.0 + 10.0:
                            tier = 4
                        else:
                            tier = 5
                        # Strict local affinity before directional preference; never sit closer to a neighbor than own body
                        loc_b = 0 if own_g <= 22.0 else (1 if own_g <= 45.0 else 2)
                        ambig = 0 if own_g <= other_g - 2.0 else (1 if own_g <= other_g + 6.0 else 2)
                        dist_nw = math.hypot(tx - nw_top_tx, ty - nw_top_ty)
                        score = (rot_pen, loc_b, ambig, tier, round(own_g, 1), round(dist_nw, 1))
                        cands.append((score, rot, tx, ty, cbox, own_g, other_g))
            cands.sort(key=lambda t: t[0])
            coarse = len({(int(cbox[0] // 20), int(cbox[1] // 20)) for _, _, _, _, cbox, _, _ in cands[:40]})
            part_entries.append((coarse, len(cands), s, comp, cands))

        part_entries.sort(key=lambda t: (t[0], t[1]))
        placed_boxes: list[tuple[float, float, float, float]] = []
        print(f"=== Solving Layer {layer_str} strict-proximity Top-Left designators ({len(part_entries)} parts) ===", flush=True)
        for _, _, s, comp, cands in part_entries:
            chosen = None
            for score, rot, tx, ty, cbox, own_g, other_g in cands:
                if all(box_gap(cbox, ob) >= 6.0 for ob in placed_boxes):
                    chosen = (score, rot, tx, ty, cbox, own_g, other_g)
                    break
            assert chosen is not None, f"Could not find zero-overlap local silk slot for {s['Text']} (comp {comp['designator']}, layer={layer_str})"
            score, rot, tx, ty, _, own_g, other_g = chosen
            print(f"  {s['Text']:4s} -> tier={score[3]} own={own_g/MIL:.2f}mm other={other_g/MIL:.2f}mm center=({tx/MIL:.2f},{ty/MIL:.2f})mm rot={rot}", flush=True)
            final_box = move_silk_center(s, tx, ty, rot=rot)
            placed_boxes.append(final_box)

    solve_designators_for_layer("3", top_pads, top_bodies)
    solve_designators_for_layer("4", bot_pads, bot_bodies)

    # Mandatory 2x Save -> Reload -> Readback zero-drift verification + Precheck + Silk Boundary Audit
    print("=== 2x Save -> Reload -> Fresh Readback zero-drift check ===", flush=True)
    save_reload_pcb()
    snap_r1 = os.path.join(DATA_DIR, "pcb_layout_r1_dump.json")
    cli(["pcb", "dump", "--include-copper", "--out", snap_r1, "--project", PROJECT, "--doc", PCB_UUID])

    save_reload_pcb()
    snap_r2 = os.path.join(DATA_DIR, "pcb_layout_r2_dump.json")
    cli(["pcb", "dump", "--include-copper", "--out", snap_r2, "--project", PROJECT, "--doc", PCB_UUID])

    d_r1 = json.load(open(snap_r1, encoding="utf-8"))
    d_r2 = json.load(open(snap_r2, encoding="utf-8"))
    r1_c = {c["designator"]: c for c in d_r1["components"] if c.get("designator")}
    r2_c = {c["designator"]: c for c in d_r2["components"] if c.get("designator")}
    for ref in sorted(r1_c):
        a, b = r1_c[ref], r2_c[ref]
        dx, dy = abs(a["x"] - b["x"]), abs(a["y"] - b["y"])
        assert dx < 0.5 and dy < 0.5 and a["rotation"] == b["rotation"] and a["layer"] == b["layer"], (
            f"Zero-drift check FAILED on {ref}: r1=({a['x']},{a['y']},r={a['rotation']},L={a['layer']}) r2=({b['x']},{b['y']},r={b['rotation']},L={b['layer']})"
        )
    print(f"✓ 2x Save -> Reload -> Readback zero-drift passed for all {len(r2_c)} components!", flush=True)

    # Audit ALL Layer 3 & Layer 4 visible silk on final snap_r2
    r2_top_pads, r2_bot_pads = pad_obstacles(r2_c)
    r2_top_bodies = [norm_bbox(c["bbox"]) for c in r2_c.values() if str(c.get("layer")) not in ("2", "bottom")]
    r2_vis_l3 = [s for s in d_r2.get("silk", []) if s.get("visible") and str(s.get("Layer")) == "3"]
    r2_vis_l4 = [s for s in d_r2.get("silk", []) if s.get("visible") and str(s.get("Layer")) == "4"]
    body_hits, pad_hits, silk_hits, offboard_hits = [], [], [], []
    for layer_list, pads_l, bodies_l in [(r2_vis_l3, r2_top_pads, r2_top_bodies), (r2_vis_l4, r2_bot_pads, [])]:
        boxes_l = [(s["Text"], norm_bbox(s["BBox"]), s) for s in layer_list]
        for i in range(len(boxes_l)):
            t1, b1, s1 = boxes_l[i]
            if b1[0] < 2.0 or b1[1] < 2.0 or b1[2] > bw_mil - 2.0 or b1[3] > bh_mil - 2.0:
                offboard_hits.append((t1, [round(v, 1) for v in b1]))
            if s1.get("Key") == "Designator":
                for bb in bodies_l:
                    if box_gap(b1, bb) < 0.5:
                        body_hits.append((t1, round(box_gap(b1, bb), 2)))
            for pb in pads_l:
                if box_gap(b1, pb) < 0.5:
                    pad_hits.append((t1, round(box_gap(b1, pb), 2)))
            for j in range(i + 1, len(boxes_l)):
                t2, b2, _ = boxes_l[j]
                if box_gap(b1, b2) < 1.0:
                    silk_hits.append((t1, t2, round(box_gap(b1, b2), 2)))
    print(f"Final Silk Audit -> offboard={offboard_hits}, body_hits={body_hits}, pad_hits={pad_hits}, silk_hits={silk_hits}", flush=True)
    assert not offboard_hits and not body_hits and not pad_hits and not silk_hits, "Silk overlap/offboard audit failed!"

    r2_by_pid = {c["primitiveId"]: c for c in r2_c.values()}
    far_des = []
    for s in r2_vis_l3 + r2_vis_l4:
        if s.get("Key") == "Designator" and s.get("CompID") in r2_by_pid:
            own_g = box_gap(norm_bbox(s["BBox"]), norm_bbox(r2_by_pid[s["CompID"]]["bbox"])) / MIL
            if own_g > 1.0:
                far_des.append((s["Text"], round(own_g, 2)))
    print(f"Designator Proximity Audit -> >1.0mm={far_des}", flush=True)
    assert not far_des, f"Designators too far from parent components: {far_des}"

    pre_out = subprocess.run(["python3", DRC_PRECHECK, "--board", snap_r2], capture_output=True, text=True)
    print("=== pcb-drc-precheck.py output ===\n" + pre_out.stdout + pre_out.stderr, flush=True)
    chk_out = subprocess.run(["easyeda", "pcb", "check", "--json", "--project", PROJECT, "--doc", PCB_UUID], capture_output=True, text=True)
    if chk_out.stdout.strip().startswith("{"):
        csum = json.loads(chk_out.stdout).get("summary", {})
        print(f"=== pcb check silk/antenna summary === silkOverPad={csum.get('silkOverPad')} silkOffBoard={csum.get('silkOffBoard')} antennaKeepout={csum.get('antennaKeepout')}", flush=True)


if __name__ == "__main__":
    main()
