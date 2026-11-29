#!/usr/bin/env python3
"""Stage 1: Probe exact schematic symbol pins/bboxes/designator geometry and
PCB footprint pad geometry for all 28 unique devices in comfoair v2.
Checkpoints schematic batches to disk so completed batches are never re-run.
"""
from __future__ import annotations
import json
import os
import subprocess
import time

BASE_DIR = "/home/zb/code/esphome-comfoair/pcb/v2"
DATA_DIR = os.path.join(BASE_DIR, "design-data")
META = json.load(open(os.path.join(DATA_DIR, "project_meta.json"), encoding="utf-8"))

PROJECT = META["projectUuid"]
P1_UUID = META["pages"]["P1_MCU_USB_UI"]
P2_UUID = META["pages"]["P2_Power_RS232"]
P3_UUID = META["pages"]["P3_OEPL_TLSR"]
PCB_UUID = META["pcbUuid"]

SYS_LIB = "0819f05c4eef4c71ace90d822a990e87"
PERS_LIB = "1ce80040053342f6a5ec54f71cd0a3ca"

OUT_PATH = os.path.join(DATA_DIR, "probe_bundle.json")
CKPT_PATH = os.path.join(DATA_DIR, "probe_ckpt.json")
PAGES_META_PATH = os.path.join(DATA_DIR, "pages_meta_3p.json")

UNIQUE_PARTS: dict[str, tuple[str, str, str, bool]] = {
    "U1_ESP32S3":  (SYS_LIB,  "701a1177d7184d1bbf7f86d69d9385c2", "mcu",       True),
    "U2_AP63203":  (SYS_LIB,  "e25f0d003ec44bd1987511a4c8ea23ad", "regulator", True),
    "U3_SP3232":   (SYS_LIB,  "998d58ed24054ec9b5a4770f705127aa", "ic",        True),
    "U4_SRV05":    (SYS_LIB,  "e5f3360875a64a2d97d70eeb098b223a", "diode",     True),
    "EWN8258":     (PERS_LIB, "cdc4d4ca8fac44bf8fb0b9ef6093be0d", "mcu",       True),
    "CN_508_4P":   (SYS_LIB,  "f57c6a52ad344d9f8643d745a9487160", "connector", True),
    "USB1_TYPEC":  (SYS_LIB,  "b4de8f0f4a564327b51be4d1ed6f4b35", "connector", True),
    "F1_PTC":      (SYS_LIB,  "05cd847d1763435a86da8096499ba2c9", "fuse",      True),
    "L1_3R9":      (SYS_LIB,  "c311b6fc417b435394069573712ed6b5", "inductor",  True),
    "D_SS34":      (SYS_LIB,  "009407eaaa604eb9b6f73cc3868f316d", "diode",     True),
    "D_1N5819WS":  (SYS_LIB,  "f6ddb4d1896c48fb93741cc428d25950", "diode",     True),
    "Q1_AO3401A":  (SYS_LIB,  "c9c0d5c4c0f842539abe3355695d746d", "mosfet",    True),
    "FB1_600R":    (SYS_LIB,  "9d3912d732144016bbdae90a9c1eaccd", "inductor",  False),
    "SW_42X33":    (SYS_LIB,  "887be68771214f3fb5e7fe8e86179463", "switch",    True),
    "SW_39X29":    (SYS_LIB,  "74bd52f1120e4bee9df6a4e8c1f72428", "switch",    True),
    "LED1_WS2812": (SYS_LIB,  "d3aa7601df814310b257b26bc8299990", "led",       True),
    "H1_1X5P":     (SYS_LIB,  "6c523678c07b441485fb2153517a5e95", "connector", True),
    "H1_1X6P":     (SYS_LIB,  "81e297b8cc684b8eb97c4ca17920ee7e", "connector", True),
    "J_I2C_1X4P":  (SYS_LIB,  "9b540f58c6ad4e26b03d1a299cfb1108", "connector", True),
    "C_10U_50V":   (SYS_LIB,  "74cea0f477be463badd284766cb2291d", "capacitor", True),
    "C_100N_06":   (SYS_LIB,  "b470d7af3c48415db6a4748fa8e62805", "capacitor", True),
    "C_1U_06":     (SYS_LIB,  "f3f85a5c97c6405b8afd6e620051d66e", "capacitor", False),
    "C_10U_06":    (SYS_LIB,  "d71d3f000ceb44948ca545c067643a78", "capacitor", False),
    "C_22U_06":    (SYS_LIB,  "78c549e435f745ff89f256a309aff34c", "capacitor", False),
    "R_22R_06":    (SYS_LIB,  "9cb5859516184c498ddd23f2e6e92c41", "resistor",  True),
    "R_100R_06":   (SYS_LIB,  "0899a47c35074f83b7086a535f2f802b", "resistor",  False),
    "R_470R_06":   (SYS_LIB,  "ffa4a8b484c949cab91cf952f976a628", "resistor",  False),
    "R_1K_06":     (SYS_LIB,  "185ec9156267410e8a72be9fa0bd054d", "resistor",  False),
    "R_5K1_06":    (SYS_LIB,  "7f73bc9b909b4d519d5499acdd443b44", "resistor",  False),
    "R_10K_06":    (SYS_LIB,  "7d0a4241f13846d38eb1c0e45cc6ecf8", "resistor",  False),
    "R_100K_06":   (SYS_LIB,  "a8ced70c90564625b1939eaf737576ef", "resistor",  False),
}


def cli(args: list[str], parse_json: bool = True, retries: int = 4):
    for attempt in range(retries + 1):
        p = subprocess.run(["easyeda"] + args, capture_output=True, text=True)
        if p.returncode == 0:
            return json.loads(p.stdout) if parse_json else p.stdout
        if attempt < retries and ("DISPATCH_FAILED" in p.stdout or "deadline exceeded" in p.stdout or "CONNECTOR_QUEUE_BLOCKED" in p.stdout):
            wait_s = 6.0 if "CONNECTOR_QUEUE_BLOCKED" in p.stdout else 3.0
            print(f"  [retry {attempt+1}/{retries}] sleeping {wait_s}s...", flush=True)
            time.sleep(wait_s)
            continue
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(args)}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")


def main() -> None:
    ckpt = json.load(open(CKPT_PATH, encoding="utf-8")) if os.path.exists(CKPT_PATH) else {"batchesDone": [], "probeMap": {}, "schComps": [], "desItems": [], "sheetComp": None}

    items = list(UNIQUE_PARTS.items())
    # Run batch 2 FIRST because PRB15..PRB23 are already on P1!
    batches = [(2, items[14:], 14), (1, items[:14], 0)]

    cli(["doc", "open", P1_UUID, "--project", PROJECT], parse_json=False)
    for b_id, batch, offset in batches:
        if b_id in ckpt["batchesDone"]:
            print(f"=== Schematic probe batch {b_id} (cached in ckpt) ===", flush=True)
            continue
        print(f"=== Schematic probe batch {b_id} ({len(batch)} parts) ===", flush=True)
        cur_sch = cli(["sch", "list", "--project", PROJECT, "--doc", P1_UUID])["result"]["components"]
        placed_des = {c["designator"] for c in cur_sch if c.get("componentType") != "sheet"}
        # If current page has probes from another batch, clear it
        batch_des = {f"PRB{offset + i + 1}" for i in range(len(batch))}
        if placed_des and not placed_des.issubset(batch_des):
            cli(["sch", "clear", "--project", PROJECT, "--doc", P1_UUID], parse_json=False)
            placed_des = set()

        for i, (skey, (lib_u, dev_u, role, _)) in enumerate(batch):
            idx_global = offset + i + 1
            des = f"PRB{idx_global}"
            ckpt["probeMap"][des] = {"sampleKey": skey, "libraryUuid": lib_u, "uuid": dev_u, "role": role}
            if des in placed_des:
                print(f"  SCH [{idx_global}/{len(items)}] {skey} (already placed)", flush=True)
                continue
            gx = 180 + (i % 4) * 260
            gy = 700 - (i // 4) * 180
            print(f"  SCH [{idx_global}/{len(items)}] {skey} @ ({gx},{gy})...", flush=True)
            cli([
                "sch", "place", "--project", PROJECT, "--doc", P1_UUID,
                "--lib", lib_u, "--uuid", dev_u,
                "--x", str(gx), "--y", str(gy), "--rotation", "0",
                "--designator", des,
            ], parse_json=False)

        snap = cli([
            "sch", "list", "--project", PROJECT, "--doc", P1_UUID,
            "--include-device-identity", "--include-pins", "--include-bbox",
            "--include-wires", "--include-page-primitives",
        ])["result"]
        des_g = cli(["sch", "designator-geometry", "--project", PROJECT, "--doc", P1_UUID])
        for c in snap["components"]:
            if c.get("componentType") == "sheet":
                ckpt["sheetComp"] = c
            else:
                ckpt["schComps"].append(c)
        ckpt["desItems"].extend(des_g.get("designators", []))
        ckpt["batchesDone"].append(b_id)
        with open(CKPT_PATH, "w", encoding="utf-8") as f:
            json.dump(ckpt, f, ensure_ascii=False, indent=2)
        cli(["sch", "clear", "--project", PROJECT, "--doc", P1_UUID], parse_json=False)

    cli(["sch", "save", "--project", PROJECT, "--doc", P1_UUID], parse_json=False)

    sch_snap = {"components": ([ckpt["sheetComp"]] if ckpt["sheetComp"] else []) + ckpt["schComps"]}
    des_geom = {"designators": ckpt["desItems"]}

    # 2. Probe PCB footprints (skip already placed FP_*)
    cli(["doc", "open", PCB_UUID, "--project", PROJECT], parse_json=False)
    cur_pcb = cli(["pcb", "list", "--project", PROJECT, "--doc", PCB_UUID])["result"]["components"]
    placed_fp = {c["designator"] for c in cur_pcb}

    fp_list = [(k, v) for k, v in items if v[3]]
    for idx, (skey, (lib_u, dev_u, _, _)) in enumerate(fp_list, start=1):
        des = f"FP_{skey}"
        if des in placed_fp:
            print(f"  PCB [{idx}/{len(fp_list)}] {skey} (already placed)", flush=True)
            continue
        print(f"  PCB [{idx}/{len(fp_list)}] {skey}...", flush=True)
        cli([
            "pcb", "add-component", "--project", PROJECT, "--doc", PCB_UUID,
            "--library", lib_u, "--uuid", dev_u,
            "--x", str(400 + (idx % 4) * 900), "--y", str(400 + (idx // 4) * 900),
            "--rotation", "0", "--designator", des,
            "--unique-id", f"prb_{idx}", "--nets", "{}",
        ], parse_json=False)

    for r_i, rot in enumerate([0, 180]):
        des = f"FP_EWN_BOT_{rot}"
        if des not in placed_fp:
            cli([
                "pcb", "add-component", "--project", PROJECT, "--doc", PCB_UUID,
                "--library", PERS_LIB, "--uuid", "cdc4d4ca8fac44bf8fb0b9ef6093be0d",
                "--x", str(1200 + r_i * 1200), "--y", "4500",
                "--rotation", str(rot), "--layer", "2",
                "--designator", des,
                "--unique-id", f"prb_ewn_bot_{rot}", "--nets", "{}",
            ], parse_json=False)

    pcb_snap = cli([
        "pcb", "list", "--include-bbox", "--include-pads",
        "--project", PROJECT, "--doc", PCB_UUID,
    ])["result"]["components"]

    cli(["pcb", "clear", "--project", PROJECT, "--doc", PCB_UUID], parse_json=False)
    cli(["pcb", "save", "--project", PROJECT, "--doc", PCB_UUID], parse_json=False)

    bundle = {
        "probeMap": ckpt["probeMap"],
        "schList": sch_snap,
        "designators": des_geom,
        "pcbFootprints": pcb_snap,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)

    print("\n=== PROBED SCHEMATIC PINS ===")
    for c in ckpt["schComps"]:
        des = c["designator"]
        skey = ckpt["probeMap"][des]["sampleKey"]
        pins = [(p["pinNumber"], p["pinName"]) for p in c["pins"]]
        print(f"  {skey:12s} ({des}): bbox={c['bbox']} pins={pins}")

    print("\n=== PROBED PCB FOOTPRINTS ===")
    for fc in pcb_snap:
        b = fc["bbox"]
        w_mm = (b["maxX"] - b["minX"]) * 0.0254
        h_mm = (b["maxY"] - b["minY"]) * 0.0254
        pads = [(p["padNumber"], p["layer"], round((p["x"] - fc["x"])*0.0254, 2), round((p["y"] - fc["y"])*0.0254, 2)) for p in fc.get("pads", [])]
        print(f"  {fc['designator']:16s} layer={fc['layer']}: {w_mm:.2f}x{h_mm:.2f}mm anchor=({fc['x']},{fc['y']}) pads={pads[:6]}{'...' if len(pads)>6 else ''}")


if __name__ == "__main__":
    main()