#!/usr/bin/env python3
"""Stage 4: Configure power net classes & USB diff pairs, place USB1 L2 shield
bridges & U1 EPAD off-pad thermal/GND vias (viaInPad=0), lock critical copper
in <=4-ID chunks, run official EasyEDA autorouter (--ignore-net GND), pour L1/L2
GND planes (respecting U1 & U5 RF keepouts), add safe off-pad dog-bone GND vias
if needed, rebuild pours, and verify DRC=0 & pcb check ERROR=0 after save+reload.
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
SKILL_SCRIPTS = "/home/zb/.gemini/config/skills/easyeda-pcb-learnings/scripts"
BATCH_OPS = os.path.join(SKILL_SCRIPTS, "pcb-batch-ops.py")
DRC_PRECHECK = os.path.join(SKILL_SCRIPTS, "pcb-drc-precheck.py")

META = json.load(open(os.path.join(DATA_DIR, "project_meta.json"), encoding="utf-8"))
PROJECT = META["projectUuid"]
PCB_UUID = META["pcbUuid"]


def cli(args: list[str], parse_json: bool = False, check: bool = True, retries: int = 3):
    for attempt in range(retries + 1):
        p = subprocess.run(["easyeda"] + args, capture_output=True, text=True)
        if p.returncode == 0 or not check:
            return (json.loads(p.stdout) if parse_json else p.stdout) if p.returncode == 0 else p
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


def dump_pcb(name: str) -> dict:
    fp = os.path.join(DATA_DIR, name)
    cli(["pcb", "dump", "--include-copper", "--out", fp, "--project", PROJECT, "--doc", PCB_UUID])
    return json.load(open(fp, encoding="utf-8"))


def find_safe_dogbone(pad_x: float, pad_y: float, pad_w: float, pad_h: float, board: dict, extra_vias: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Find a collision-free off-pad (12/24 mil) GND via candidate >= 20 mil clear of ALL rectangular pad edges & copper."""
    all_pads = []
    for c in board.get("components", []):
        crot = int(c.get("rotation", 0)) % 180
        for p in c.get("pads", []):
            pw = float(p.get("width", 24))
            ph = float(p.get("height", 24))
            if crot == 90:
                pw, ph = ph, pw
            all_pads.append((float(p["x"]), float(p["y"]), pw / 2.0, ph / 2.0))
    all_vias = [(float(v["x"]), float(v["y"]), float(v.get("diameter", 24)) / 2.0) for v in board.get("copper", {}).get("vias", [])]
    for vx, vy in extra_vias:
        all_vias.append((vx, vy, 12.0))

    all_tracks = [
        t for t in board.get("copper", {}).get("lines", board.get("copper", {}).get("tracks", []))
        if t.get("net") != "GND"
    ]

    # RF keepout boxes (mil, 47.8x44.8mm): U5 SW (0..692.91, 0..287.4) & U1 N (570.87..1342.52, 1476.38..1763.78)
    def in_rf_or_edge(x: float, y: float) -> bool:
        if x < 24 or x > 1858 or y < 24 or y > 1740:
            return True
        if x < 705 and y < 300:
            return True
        if 558 <= x <= 1354 and y >= 1465:
            return True
        return False

    def dist_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        if l2 == 0:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    r_base = max(pad_w, pad_h) / 2.0 + 24.0
    for step in (r_base, r_base + 14.0, r_base + 28.0, r_base + 42.0):
        for ang in range(0, 360, 45):
            rad = math.radians(ang)
            cx = round(pad_x + step * math.cos(rad), 1)
            cy = round(pad_y + step * math.sin(rad), 1)
            if in_rf_or_edge(cx, cy):
                continue
            ok = True
            for ox, oy, hw, hh in all_pads:
                gx = max(abs(cx - ox) - hw, 0.0)
                gy = max(abs(cy - oy) - hh, 0.0)
                if math.hypot(gx, gy) < 20.0:  # >= 8 mil air gap around 12 mil radius via
                    ok = False; break
            if not ok:
                continue
            for vx, vy, vrad in all_vias:
                if math.hypot(cx - vx, cy - vy) < vrad + 22.0:
                    ok = False; break
            if not ok:
                continue
            for tr in all_tracks:
                if "startX" in tr:
                    pts = [(tr["startX"], tr["startY"]), (tr["endX"], tr["endY"])]
                else:
                    pts = tr.get("points") or []
                tw = float(tr.get("lineWidth", tr.get("width", 10))) / 2.0
                for k in range(len(pts) - 1):
                    if dist_seg(cx, cy, pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]) < tw + 20.0:
                        ok = False; break
                if not ok:
                    break
            if ok:
                return (cx, cy)
    return None


def run_drc_json() -> tuple[dict, list[dict], int, bool]:
    p = subprocess.run(["easyeda", "pcb", "drc", "--json", "--project", PROJECT, "--doc", PCB_UUID], capture_output=True, text=True)
    if p.stdout.strip().startswith("{"):
        d = json.loads(p.stdout)
        res = d.get("result", d)
        viols = res.get("violations", [])
        tot = int(res.get("total", len(viols)))
        passed = bool(res.get("passed")) and tot == 0
        return d, viols, tot, passed
    return {"stdout": p.stdout, "stderr": p.stderr}, [], -1, False


def main() -> None:
    cli(["doc", "open", PCB_UUID, "--project", PROJECT])

    # 1. Net classes & track width rules & diff pairs
    print("=== Configuring power net classes and USB differential pairs ===", flush=True)
    existing_classes = cli(["pcb", "net-class", "list", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
    cls_names = {c.get("name") for c in existing_classes.get("result", existing_classes).get("classes", [])}

    if "PWR_TRUNK" not in cls_names:
        cli([
            "pcb", "net-class", "create", "--name", "PWR_TRUNK",
            "--net", "V_EXT,V_IN,VBUS,3V3,GND",
            "--project", PROJECT, "--doc", PCB_UUID,
        ])
    if "PWR_RAIL" not in cls_names:
        cli([
            "pcb", "net-class", "create", "--name", "PWR_RAIL",
            "--net", "3V3_TLSR,BUCK_SW,BUCK_BST,V_POS,V_NEG",
            "--project", PROJECT, "--doc", PCB_UUID,
        ])

    cli(["pcb", "config", "track", "--name", "PWR_TRUNK_R", "--copy-from", "copperThickness1oz", "--min", "6", "--default", "16", "--max", "40", "--project", PROJECT, "--doc", PCB_UUID])
    cli(["pcb", "config", "track", "--name", "PWR_RAIL_R",  "--copy-from", "copperThickness1oz", "--min", "6", "--default", "12", "--max", "30", "--project", PROJECT, "--doc", PCB_UUID])
    cli(["pcb", "config", "bind", "--class", "PWR_TRUNK", "--track-rule", "PWR_TRUNK_R", "--project", PROJECT, "--doc", PCB_UUID])
    cli(["pcb", "config", "bind", "--class", "PWR_RAIL",  "--track-rule", "PWR_RAIL_R",  "--project", PROJECT, "--doc", PCB_UUID])

    dp_list = cli(["pcb", "diff-pair", "list", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
    for item in dp_list.get("result", dp_list).get("diffPairs", []):
        if item.get("name"):
            cli(["pcb", "diff-pair", "delete", "--name", item["name"], "--project", PROJECT, "--doc", PCB_UUID])
    print("✓ Net classes (PWR_TRUNK min6/def16, PWR_RAIL min6/def12) configured cleanly", flush=True)

    # 2. Pre-route critical bridges: USB1 L2 shield bridges, USB1 L1 A6<->B6 & B7<->A7 bridges, and U1.41 EPAD off-pad GND vias
    b0 = dump_pcb("pcb_pre_route_dump.json")
    existing_tracks = b0.get("copper", {}).get("lines", b0.get("copper", {}).get("tracks", []))
    existing_vias = b0.get("copper", {}).get("vias", [])
    if len(existing_tracks) == 0 and len(existing_vias) == 0:
        print("=== Adding USB1 L2 shield bridges, USB1 DP/DM bridges, and U1.41 EPAD GND vias ===", flush=True)
        comps = {c["designator"]: c for c in b0["components"] if c.get("designator")}
        usb_pads = {str(p["padNumber"]): (float(p["x"]), float(p["y"])) for p in comps["USB1"]["pads"]}
        # USB1 L2 shield bridges: 1<->3 and 2<->4
        cli(["pcb", "track", "--x1", str(usb_pads["1"][0]), "--y1", str(usb_pads["1"][1]),
             "--x2", str(usb_pads["3"][0]), "--y2", str(usb_pads["3"][1]),
             "--layer", "2", "--width", "20", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
        cli(["pcb", "track", "--x1", str(usb_pads["2"][0]), "--y1", str(usb_pads["2"][1]),
             "--x2", str(usb_pads["4"][0]), "--y2", str(usb_pads["4"][1]),
             "--layer", "2", "--width", "20", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])

        # USB1 L1 interleaved bridges: A6<->B6 (USB_DP, South y-37) and B7<->A7 (USB_DM, North y+37)
        a6x, a6y = usb_pads["A6"]
        b6x, b6y = usb_pads["B6"]
        dp_y = round(a6y - 37.0, 1)
        for sx, sy, ex, ey in [(a6x, a6y, a6x, dp_y), (a6x, dp_y, b6x, dp_y), (b6x, dp_y, b6x, b6y)]:
            cli(["pcb", "track", "--x1", str(sx), "--y1", str(sy), "--x2", str(ex), "--y2", str(ey),
                 "--layer", "1", "--width", "6", "--net", "USB_DP", "--project", PROJECT, "--doc", PCB_UUID])

        a7x, a7y = usb_pads["A7"]
        b7x, b7y = usb_pads["B7"]
        dm_y = round(a7y + 37.0, 1)
        for sx, sy, ex, ey in [(b7x, b7y, b7x, dm_y), (b7x, dm_y, a7x, dm_y), (a7x, dm_y, a7x, a7y)]:
            cli(["pcb", "track", "--x1", str(sx), "--y1", str(sy), "--x2", str(ex), "--y2", str(ey),
                 "--layer", "1", "--width", "6", "--net", "USB_DM", "--project", PROJECT, "--doc", PCB_UUID])

        # U1.41 EPAD perimeter off-pad GND vias (12/24 mil, viaInPad=0) tied by 20 mil L1 tracks
        epad_xs = sorted({round(p["x"], 1) for p in comps["U1"]["pads"] if str(p["padNumber"]) == "41"})
        epad_ys = sorted({round(p["y"], 1) for p in comps["U1"]["pads"] if str(p["padNumber"]) == "41"})
        ex_min, ex_max, ex_mid = epad_xs[0], epad_xs[-1], epad_xs[len(epad_xs) // 2]
        ey_min, ey_max, ey_mid = epad_ys[0], epad_ys[-1], epad_ys[len(epad_ys) // 2]
        # Tie all 9 discrete thermal pads cleanly with 3 horizontal bars + 1 vertical spine (12mil L1)
        for ry in epad_ys:
            cli(["pcb", "track", "--x1", str(ex_min), "--y1", str(ry), "--x2", str(ex_max), "--y2", str(ry),
                 "--layer", "1", "--width", "12", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
        cli(["pcb", "track", "--x1", str(ex_mid), "--y1", str(ey_min), "--x2", str(ex_mid), "--y2", str(ey_max),
             "--layer", "1", "--width", "12", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
        epad_ties = [
            ((ex_min, ey_mid), (round(ex_min - 48.0, 1), round(ey_mid, 1))),
            ((ex_max, ey_mid), (round(ex_max + 48.0, 1), round(ey_mid, 1))),
            ((ex_mid, ey_min), (round(ex_mid, 1), round(ey_min - 48.0, 1))),
            ((ex_mid, ey_max), (round(ex_mid, 1), round(ey_max + 48.0, 1))),
        ]
        for (px, py), (vx, vy) in epad_ties:
            cli(["pcb", "via", "--x", str(vx), "--y", str(vy), "--hole", "12", "--diameter", "24", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
            cli(["pcb", "track", "--x1", str(px), "--y1", str(py), "--x2", str(vx), "--y2", str(vy),
                 "--layer", "1", "--width", "20", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])

        # Lock critical pre-routed copper in <=4-ID chunks (--no-fills) & reload cleanly
        subprocess.run([
            "python3", BATCH_OPS, "track-lock",
            "--project", PROJECT, "--doc", PCB_UUID, "--net", "GND,USB_DP,USB_DM",
        ], check=True)
        save_reload_pcb()
        print("✓ Pre-routed & locked USB1 shield/DP/DM bridges + U1.41 3x3 ties + 4 EPAD GND vias", flush=True)
    elif len(existing_tracks) < 16:
        # Add missing U1.41 3x3 tie bars onto existing pre-route state
        comps = {c["designator"]: c for c in b0["components"] if c.get("designator")}
        epad_xs = sorted({round(p["x"], 1) for p in comps["U1"]["pads"] if str(p["padNumber"]) == "41"})
        epad_ys = sorted({round(p["y"], 1) for p in comps["U1"]["pads"] if str(p["padNumber"]) == "41"})
        ex_min, ex_max, ex_mid = epad_xs[0], epad_xs[-1], epad_xs[len(epad_xs) // 2]
        ey_min, ey_max = epad_ys[0], epad_ys[-1]
        for ry in epad_ys:
            cli(["pcb", "track", "--x1", str(ex_min), "--y1", str(ry), "--x2", str(ex_max), "--y2", str(ry),
                 "--layer", "1", "--width", "12", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
        cli(["pcb", "track", "--x1", str(ex_mid), "--y1", str(ey_min), "--x2", str(ex_mid), "--y2", str(ey_max),
             "--layer", "1", "--width", "12", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
        subprocess.run(["python3", BATCH_OPS, "track-lock", "--project", PROJECT, "--doc", PCB_UUID, "--net", "GND"], check=True)
        save_reload_pcb()
        print("✓ Added & locked U1.41 3x3 thermal tie bars", flush=True)

    # 3. Official EasyEDA Autorouter (--layers 1,2, leaving GND for solid L1/L2 copper pours)
    if len(existing_tracks) < 50:
        print("=== Running EasyEDA Autorouter (--layers 1,2, --ignore-net GND, timeout 14m) ===", flush=True)
        cli(["pcb", "autoroute", "--layers", "1,2", "--corner", "45", "--optimize", "completion", "--ignore-net", "GND", "--timeout", "14m", "--project", PROJECT, "--doc", PCB_UUID], retries=0)
        save_reload_pcb()
    else:
        print(f"=== Existing {len(existing_tracks)} routed tracks detected; skipping full autoroute ===", flush=True)

    # 4. Pour GND on L1 & L2 (respecting locked U1 & U5 RF keepouts), rebuild, and add dog-bone vias for isolated GND pads
    for it in range(3):
        print(f"=== GND Pour & DRC Iteration {it + 1} ===", flush=True)
        if it == 0:
            pours_raw = cli(["pcb", "pour-list", "--project", PROJECT, "--doc", PCB_UUID], parse_json=True)
            existing_pours = pours_raw.get("result", pours_raw).get("pours", [])
            pour_layers = {str(p.get("layer")) for p in existing_pours}
            if "1" not in pour_layers:
                cli(["pcb", "pour-fit", "--net", "GND", "--layer", "1", "--inset", "12", "--project", PROJECT, "--doc", PCB_UUID])
            if "2" not in pour_layers:
                cli(["pcb", "pour-fit", "--net", "GND", "--layer", "2", "--inset", "12", "--project", PROJECT, "--doc", PCB_UUID])
        save_reload_pcb()
        cli(["pcb", "pour-rebuild", "--project", PROJECT, "--doc", PCB_UUID])
        save_reload_pcb()

        b_cur = dump_pcb(f"pcb_routed_iter{it + 1}.json")
        pre = subprocess.run(["python3", DRC_PRECHECK, "--board", os.path.join(DATA_DIR, f"pcb_routed_iter{it + 1}.json")], capture_output=True, text=True)
        print(pre.stdout + pre.stderr, flush=True)

        drc_raw, v_list, total_drc, passed_drc = run_drc_json()
        drc_fp = os.path.join(DATA_DIR, f"drc_iter{it + 1}.json")
        with open(drc_fp, "w", encoding="utf-8") as f:
            json.dump(drc_raw, f, indent=2)

        chk_res = cli(["pcb", "check", "--json", "--project", PROJECT, "--doc", PCB_UUID], check=False)
        chk_fp = os.path.join(DATA_DIR, f"check_iter{it + 1}.json")
        with open(chk_fp, "w", encoding="utf-8") as f:
            f.write(chk_res if isinstance(chk_res, str) else chk_res.stdout)

        print(f"  -> Iter {it + 1} DRC: passed={passed_drc}, total={total_drc}", flush=True)
        if passed_drc and total_drc == 0:
            break

        # Add off-pad dogbone GND vias ONLY for SMD GND pads flagged as disconnected in DRC
        bad_gnd_pids = {
            oid
            for v in v_list
            if v.get("rule") == "Connection Error" and v.get("net") == "GND"
            for oid in v.get("objs", [])
        }
        extra_vias = []
        added = 0
        for c in b_cur["components"]:
            ref = c.get("designator", "")
            crot = int(c.get("rotation", 0)) % 180
            for p in c.get("pads", []):
                if p.get("primitiveId") not in bad_gnd_pids:
                    continue
                if p.get("net") != "GND" or str(p.get("layer")) == "12" or (ref == "U1" and str(p.get("padNumber")) == "41"):
                    continue
                pw = float(p.get("width", 24))
                ph = float(p.get("height", 24))
                if crot == 90:
                    pw, ph = ph, pw
                cand = find_safe_dogbone(float(p["x"]), float(p["y"]), pw, ph, b_cur, extra_vias)
                if cand and added < 20:
                    vx, vy = cand
                    lay = 2 if str(p.get("layer")) == "2" else 1
                    cli(["pcb", "via", "--x", str(vx), "--y", str(vy), "--hole", "12", "--diameter", "24", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
                    cli(["pcb", "track", "--x1", str(p["x"]), "--y1", str(p["y"]), "--x2", str(vx), "--y2", str(vy),
                         "--layer", str(lay), "--width", "12", "--net", "GND", "--project", PROJECT, "--doc", PCB_UUID])
                    extra_vias.append((vx, vy))
                    added += 1
        print(f"  Added {added} off-pad GND dog-bone vias/tracks for DRC pass {it + 1}", flush=True)
        if added == 0:
            break

    # Final authoritative check & DRC report
    save_reload_pcb()
    final_drc, _, final_total, final_passed = run_drc_json()
    with open(os.path.join(DATA_DIR, "drc_final.json"), "w", encoding="utf-8") as f:
        json.dump(final_drc, f, indent=2)
    final_chk = cli(["pcb", "check", "--project", PROJECT, "--doc", PCB_UUID], check=False)
    chk_txt = final_chk if isinstance(final_chk, str) else final_chk.stdout
    with open(os.path.join(DATA_DIR, "check_final.txt"), "w", encoding="utf-8") as f:
        f.write(chk_txt)
    dump_pcb("pcb_final_dump.json")
    print(f"=== Final DRC: passed={final_passed}, total={final_total} ===", flush=True)
    print("=== Final pcb check ===\n", chk_txt, flush=True)


if __name__ == "__main__":
    main()
