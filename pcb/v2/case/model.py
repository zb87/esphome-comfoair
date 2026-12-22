"""Parametric 3D-Printed Snap-Fit Enclosure for ComfoAir v2.0 PCB.

Target Hardware:
  - PCB: 47.8 x 44.8 x 1.6 mm FR4, R = 2.0 mm corners, zero mounting holes
  - Top components: CN1 & CN2 WJ2EDGR-5.08-04P (8.30 mm, protruding East to X=50.8),
    USB1 TYPE-C16PIN (3.16 mm), U1 ESP32-S3-WROOM-1 (3.10 mm), L1 3.9uH (3.00 mm),
    U3 SP3232EEN (1.75 mm), SW1 TS-1088R-02526 (2.50 mm), LED1 WS2812B-2020 (0.84 mm)
  - Bottom components: U5 EWN-8258FAT1BA (~2.60 mm below PCB bottom),
    CN1/CN2/USB1 THT solder tails (up to 2.50 mm below PCB bottom),
    J1 (I2C) and H1 (6-pin debug) unpopulated (sealed flat bottom)

Design Architecture (ComfoAir v1 open-East bay + Doorman v2 shell mechanics):
  - Slim height flush with CN1/CN2 (8.30 mm above PCB top -> ~14.50 mm total height at 1.6 mm PCB)
  - Unobstructed open-drop Base tray (47.8 x 44.8 mm PCB drops straight in with zero interference)
  - Seamless full-length Top Lid with cut-back electronics chamber at X = 37.5 mm,
    inward-stepped East cheeks (1.5 mm closer to CN1/CN2), and West inner retaining wall
  - 8 vertical-drop 45-deg detented snap-fit clips (3 West, 3 North, 2 South) with
    tight lengthwise pocket clearance to eliminate West-East sliding
  - Flush-top Ø1.9 mm LED filament baffle, circular-head lollipop SW1 button (0.70 mm gap),
    and symmetric rounded-stadium USB-C boot recess

Coordinate System (Assembled Mode, viewing TOP of PCB):
  X: West (-X) / East (+X), centered on 47.8 mm PCB (X_pcb = X + 23.9)
  Y: South (-Y) / North (+Y), centered on 44.8 mm PCB (Y_pcb = Y + 22.4)
  Z: Bottom (-Z) / Top (+Z), Z = 0 is the TOP face of the PCB
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import (
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Circle,
    Cylinder,
    Plane,
    Polygon,
    Shape,
    chamfer,
    extrude,
    fillet,
    loft,
)
from cad_studio.sdk import PartResult, param


@dataclass
class Params:
    # --- PCB Parameters ---
    pcb_w: float = param(47.8, min=40.0, max=70.0, step=0.1, unit="mm", group="PCB", description="PCB width (X)")
    pcb_h: float = param(44.8, min=35.0, max=70.0, step=0.1, unit="mm", group="PCB", description="PCB height (Y)")
    pcb_t: float = param(1.6, min=0.8, max=2.0, step=0.1, unit="mm", group="PCB", description="PCB thickness")
    pcb_r: float = param(2.0, min=0.5, max=5.0, step=0.1, unit="mm", group="PCB", description="PCB corner radius")

    # --- Enclosure Dimensions ---
    wall: float = param(2.0, min=2.0, max=3.6, step=0.1, unit="mm", group="Enclosure", description="Outer wall thickness")
    bottom_t: float = param(1.4, min=1.0, max=3.0, step=0.1, unit="mm", group="Enclosure", description="Bottom floor thickness")
    top_t: float = param(1.4, min=1.0, max=2.4, step=0.1, unit="mm", group="Enclosure", description="Top roof thickness")
    bot_clear: float = param(3.2, min=2.6, max=6.0, step=0.1, unit="mm", group="Enclosure", description="Clearance below PCB bottom (U5 & THT tails)")
    cn_height: float = param(8.3, min=7.5, max=12.0, step=0.1, unit="mm", group="Enclosure", description="Exterior top height above PCB (flush with CN1/CN2)")
    bay_east_ext: float = param(3.0, min=0.0, max=5.0, step=0.1, unit="mm", group="Enclosure", description="East extension of Base cradle past PCB edge")
    lid_east_x: float = param(37.5, min=36.6, max=37.7, step=0.1, unit="mm", group="Enclosure", description="PCB-X coordinate where Top Lid ends West of CN1/CN2")
    cheek_inset: float = param(1.5, min=0.0, max=2.2, step=0.1, unit="mm", group="Enclosure", description="Inward step of East cheek walls above PCB toward CN1/CN2")
    pcb_clear: float = param(0.25, min=0.1, max=0.6, step=0.05, unit="mm", group="Enclosure", description="PCB XY cavity clearance")
    snap_clear: float = param(0.15, min=0.05, max=0.35, step=0.05, unit="mm", group="Enclosure", description="Snap-fit & cheek seam clearance")

    # --- UI & Cutouts ---
    led_hole_d: float = param(1.9, min=1.5, max=3.5, step=0.05, unit="mm", group="UI & Cutouts", description="Status LED light-pipe filament bore diameter")
    btn_gap: float = param(0.70, min=0.30, max=1.20, step=0.05, unit="mm", group="UI & Cutouts", description="Compliant boot button slot width")
    btn_head_d: float = param(4.4, min=3.6, max=4.8, step=0.1, unit="mm", group="UI & Cutouts", description="Compliant boot button circular cap diameter")
    sw_height: float = param(2.5, min=1.0, max=3.5, step=0.05, unit="mm", group="UI & Cutouts", description="SW1 switch height above PCB")

    # --- Assembly ---
    show_hardware: bool = param(False, group="Assembly", description="Show reference ComfoAir v2.0 PCB & components")
    print_layout: bool = param(False, group="Assembly", description="Lay parts flat on Z=0 for support-free printing")


def _box_corners(x1: float, y1: float, z1: float, x2: float, y2: float, z2: float) -> Shape:
    return Box(x2 - x1, y2 - y1, z2 - z1).translate(((x1 + x2) / 2.0, (y1 + y2) / 2.0, (z1 + z2) / 2.0))


def _rounded_box(x1: float, y1: float, x2: float, y2: float, z1: float, z2: float, r: float) -> Shape:
    b = _box_corners(x1, y1, z1, x2, y2, z2)
    max_r = min(abs(x2 - x1), abs(y2 - y1)) * 0.45
    rad = min(r, max_r)
    if rad > 0.05:
        v_edges = [e for e in b.edges() if abs(e.bounding_box().size.X) < 0.01 and abs(e.bounding_box().size.Y) < 0.01]
        if v_edges:
            b = fillet(v_edges, radius=rad)
    return b


def _asym_rounded_box(x1: float, y1: float, x2: float, y2: float, z1: float, z2: float, r_west: float, r_east: float) -> Shape:
    b = _box_corners(x1, y1, z1, x2, y2, z2)
    max_y = abs(y2 - y1) * 0.45
    max_x = abs(x2 - x1) * 0.45
    rw = min(r_west, max_y, max_x)
    re = min(r_east, max_y, max_x)
    if rw > 0.05:
        w_edges = [
            e for e in b.edges()
            if abs(e.bounding_box().size.X) < 0.01
            and abs(e.bounding_box().size.Y) < 0.01
            and abs(e.center().X - x1) < 0.05
        ]
        if w_edges:
            b = fillet(w_edges, radius=rw)
    if re > 0.05:
        e_edges = [
            e for e in b.edges()
            if abs(e.bounding_box().size.X) < 0.01
            and abs(e.bounding_box().size.Y) < 0.01
            and abs(e.center().X - x2) < 0.05
        ]
        if e_edges:
            b = fillet(e_edges, radius=re)
    return b


def _cyl_z(x: float, y: float, z1: float, z2: float, r: float) -> Shape:
    return Cylinder(r, abs(z2 - z1)).translate((x, y, (z1 + z2) / 2.0))


def _rounded_u_cut(
    x1: float, x2: float, y1: float, y2: float, z1: float, z2: float, r: float, round_top: bool = True
) -> Shape:
    b = _box_corners(x1, y1, z1, x2, y2, z2)
    rad = min(r, abs(x2 - x1) * 0.45, abs(z2 - z1) * 0.45)
    if rad > 0.05:
        z_mid = (z1 + z2) / 2.0
        y_edges = [
            e for e in b.edges()
            if abs(e.bounding_box().size.X) < 0.01
            and abs(e.bounding_box().size.Z) < 0.01
            and ((e.center().Z > z_mid) if round_top else (e.center().Z < z_mid))
        ]
        if y_edges:
            b = fillet(y_edges, radius=rad)
    return b


def _safe_z_face_chamfer(
    shape: Shape,
    z_target: float,
    normal_z: float,
    width: float,
    outer_bounds: tuple[float, float, float, float] | None = None,
    skip_east_x: float | None = None,
) -> Shape:
    try:
        candidates = [
            f for f in shape.faces()
            if abs(f.normal_at().Z - normal_z) < 0.01 and abs(f.center().Z - z_target) < 0.05
        ]
        if not candidates:
            return shape
        face = candidates[0]
        edges = list(face.edges())
        if outer_bounds is not None:
            ox1, oy1, ox2, oy2 = outer_bounds
            filtered = []
            for e in edges:
                c = e.center()
                bb = e.bounding_box()
                on_outer_wall = (
                    abs(c.X - ox1) < 0.1
                    or abs(c.X - ox2) < 0.1
                    or abs(c.Y - oy1) < 0.1
                    or abs(c.Y - oy2) < 0.1
                )
                is_outer_arc = (
                    bb.size.X > 0.05
                    and bb.size.Y > 0.05
                    and (
                        abs(bb.min.X - ox1) < 0.1
                        or abs(bb.max.X - ox2) < 0.1
                        or abs(bb.min.Y - oy1) < 0.1
                        or abs(bb.max.Y - oy2) < 0.1
                    )
                )
                if on_outer_wall or is_outer_arc:
                    filtered.append(e)
            edges = filtered
        if skip_east_x is not None:
            edges = [
                e for e in edges
                if not (abs(e.bounding_box().size.X) < 0.05 and abs(e.center().X - skip_east_x) < 0.05)
            ]
        if edges:
            return chamfer(edges, length=width)
        return shape
    except Exception:
        return shape


def _safe_top_chamfer(shape: Shape, width: float) -> Shape:
    try:
        top_face = max(
            [f for f in shape.faces() if abs(f.normal_at().Z - 1.0) < 0.01],
            key=lambda f: f.center().Z,
        )
        return chamfer(top_face.edges(), length=width)
    except Exception:
        return shape


def build(p: Params) -> list[PartResult]:
    # 1. Coordinate helpers (PCB origin 0..47.8 x 0..44.8 -> centered)
    half_w = p.pcb_w / 2.0
    half_h = p.pcb_h / 2.0

    def px(x_pcb: float) -> float:
        return x_pcb - half_w

    def py(y_pcb: float) -> float:
        return y_pcb - half_h

    # Cavity & outer enclosure bounds
    cav_half_x = half_w + p.pcb_clear
    cav_half_y = half_h + p.pcb_clear
    cav_x1, cav_x2 = -cav_half_x, cav_half_x
    cav_y1, cav_y2 = -cav_half_y, cav_half_y

    out_x1 = cav_x1 - p.wall
    out_x_east = half_w + max(p.pcb_clear + 1.0, p.bay_east_ext)
    out_y1 = cav_y1 - p.wall
    out_y2 = cav_y2 + p.wall

    inner_r = max(0.8, p.pcb_r + p.pcb_clear)
    out_r = inner_r + p.wall
    east_r = min(1.0, p.wall * 0.4)

    lid_x2 = px(p.lid_east_x)
    east_wall_t = 1.40
    lid_cav_x2 = lid_x2 - east_wall_t

    # Z-stackup (Z = 0.0 is PCB top surface)
    z_pcb_bot = -p.pcb_t
    z_bot_cav = z_pcb_bot - p.bot_clear
    z_bot_ext = z_bot_cav - p.bottom_t
    z_seam = 0.0
    z_top_ext = p.cn_height
    z_top_cav = z_top_ext - p.top_t

    # Dynamic slim snap-fit geometry (safe across all cn_height / top_t / wall slider combinations)
    tab_t = min(1.00, max(0.75, p.wall - 1.50))
    detent_out = min(0.45, max(0.25, p.wall - tab_t - p.snap_clear - 0.75))
    pocket_depth = tab_t + p.snap_clear
    tab_top_z = min(4.60, max(3.20, z_top_cav - pocket_depth - 0.85))
    detent_z_high = tab_top_z - 0.80
    detent_z_low = detent_z_high - 0.80
    guide_top_z = min(2.40, tab_top_z - 1.50)

    # 8 full detented snap-fit latches (3 West, 3 North, 2 South; NE & SE engage East cheeks)
    east_tab_x2 = min(px(47.5), out_x_east - east_r - 0.80)
    east_tab_x1 = max(lid_x2 + 1.50, east_tab_x2 - 8.50)
    north_mid_x2 = min(px(31.5), lid_cav_x2 - 1.0)
    tab_specs = [
        ("L", py(3.8), py(12.8)),        # West-South
        ("L", py(17.9), py(26.9)),       # West-Center
        ("L", py(32.0), py(41.0)),       # West-North
        ("T", px(4.5), px(14.0)),        # North-West
        ("T", px(21.0), north_mid_x2),   # North-Center
        ("T", east_tab_x1, east_tab_x2), # North-East (inside North East cheek)
        ("B", px(4.5), px(13.0)),        # South-West (clear of USB1 boot recess)
        ("B", east_tab_x1, east_tab_x2), # South-East (inside South East cheek)
    ]
    guide_specs: list[tuple[str, float, float]] = []

    # Shared USB-C South location & outer cable-boot recess depth
    usb_cx = px(22.50)
    boot_recess_depth = min(1.4, p.wall - 0.8)

    # =========================================================================
    # 2. BASE SHELL (Clean open drop-in tray, Z = z_bot_ext .. z_seam)
    # =========================================================================
    base_body = _asym_rounded_box(out_x1, out_y1, out_x_east, out_y2, z_bot_ext, z_seam, out_r, east_r)
    base_body = base_body - _rounded_box(cav_x1, cav_y1, cav_x2, cav_y2, z_bot_cav, z_seam + 1.0, inner_r)

    # Trim under-PCB East lip down 0.10 mm so CN1/CN2 protruding shrouds never bind
    east_shelf_trim = _box_corners(cav_x2 - 0.1, cav_y1, -0.10, out_x_east + 0.5, cav_y2, z_seam + 1.0)
    base_body = base_body - east_shelf_trim

    base_adds: list[Shape] = []
    chamf_w = min(0.4, p.top_t * 0.35)

    # PCB bottom support pedestals (strictly clear of U5, J1 pads, USB1 THT, CN1/CN2 THT, H1 pads)
    pedestals = [
        # NW + SW1 backing slab (directly supports boot button presses & LED1 area)
        (px(1.0), py(30.5), px(12.5), py(44.2), 0.6),
        # Center pad under U1 metal shield
        (px(19.0), py(23.5), px(36.5), py(36.5), 0.8),
        # North-Mid strip East of U1 antenna
        (px(34.5), py(39.0), px(37.4), py(44.2), 0.5),
        # South-Mid pad (North of USB1, East of U5)
        (px(19.5), py(10.0), px(36.5), py(18.0), 0.6),
        # South-East pad (between USB1 and CN2 pins)
        (px(29.8), py(1.2), px(36.8), py(8.5), 0.6),
        # East-South slab under CN2 overhang (East of CN2 THT pins)
        (px(42.8), py(1.2), px(47.3), py(23.5), 0.6),
        # East-North corner pad (North of CN1 & H1)
        (px(42.5), py(41.8), px(47.3), py(44.2), 0.4),
    ]
    for x1, y1, x2, y2, r in pedestals:
        if x2 > x1 + 0.5 and y2 > y1 + 0.5:
            base_adds.append(_safe_top_chamfer(_rounded_box(x1, y1, x2, y2, z_bot_cav - 0.1, z_pcb_bot, r), 0.3))

    def _make_snap_tab(side: str, c1: float, c2: float, with_detent: bool = True) -> Shape:
        z0 = z_seam - 0.2
        z_top = tab_top_z if with_detent else guide_top_z
        if side in ("L", "R"):
            s = 1.0 if side == "R" else -1.0
            x_in = cav_x2 if side == "R" else cav_x1
            x_out = x_in + s * tab_t
            x_tip = x_out + s * detent_out
            if with_detent:
                pts = [
                    (x_in, z0), (x_out, z0),
                    (x_out, detent_z_low - detent_out),
                    (x_tip, detent_z_low),
                    (x_tip, detent_z_high),
                    (x_out, detent_z_high + detent_out),
                    (x_out, z_top), (x_in, z_top),
                ]
            else:
                pts = [(x_in, z0), (x_out, z0), (x_out, z_top - 0.3), (x_in + s * (tab_t - 0.3), z_top), (x_in, z_top)]
            with BuildPart() as bp:
                with BuildSketch(Plane.XZ.offset(-c2)):
                    Polygon(*pts, align=None)
                extrude(amount=c2 - c1)
            return bp.part
        else:
            s = 1.0 if side == "T" else -1.0
            y_in = cav_y2 if side == "T" else cav_y1
            y_out = y_in + s * tab_t
            y_tip = y_out + s * detent_out
            if with_detent:
                pts = [
                    (y_in, z0), (y_out, z0),
                    (y_out, detent_z_low - detent_out),
                    (y_tip, detent_z_low),
                    (y_tip, detent_z_high),
                    (y_out, detent_z_high + detent_out),
                    (y_out, z_top), (y_in, z_top),
                ]
            else:
                pts = [(y_in, z0), (y_out, z0), (y_out, z_top - 0.3), (y_in + s * (tab_t - 0.3), z_top), (y_in, z_top)]
            with BuildPart() as bp:
                with BuildSketch(Plane.YZ.offset(c1)):
                    Polygon(*pts, align=None)
                extrude(amount=c2 - c1)
            return bp.part

    for side, c1, c2 in tab_specs:
        base_adds.append(_make_snap_tab(side, c1, c2, with_detent=True))
    for side, c1, c2 in guide_specs:
        base_adds.append(_make_snap_tab(side, c1, c2, with_detent=False))

    base_usb_boot_cut = _rounded_u_cut(
        usb_cx - 6.3, usb_cx + 6.3,
        out_y1 - 0.5, out_y1 + boot_recess_depth,
        max(z_bot_ext + 0.6, -1.80), z_seam + 0.5,
        1.6, round_top=False,
    )

    base_body = (base_body + base_adds) - base_usb_boot_cut
    base_body = _safe_z_face_chamfer(base_body, z_bot_ext, -1.0, min(0.4, p.bottom_t * 0.35), (out_x1, out_y1, out_x_east, out_y2))

    # =========================================================================
    # 3. TOP LID (Seamless full-length shell X = out_x1 .. out_x_east, Z = z_seam .. z_top_ext)
    # =========================================================================
    top_body = _asym_rounded_box(out_x1, out_y1, out_x_east, out_y2, z_seam, z_top_ext, out_r, east_r)

    # LED1 light-baffle collar (merged before through-bore cut)
    led_cx, led_cy = px(8.80), py(32.00)
    led_baffle_z1 = min(2.20, z_top_cav - 2.0)
    led_baffle = _cyl_z(led_cx, led_cy, led_baffle_z1, z_top_cav + 0.3, p.led_hole_d / 2.0 + 1.0)

    # Compliant push-button plunger over SW1 (3.80, 40.50)
    btn_cx, btn_cy = px(3.80), py(40.50)
    plunger_bot_z = min(z_top_cav - 1.0, p.sw_height + 0.25)
    plunger_stem = _cyl_z(btn_cx, btn_cy, plunger_bot_z, z_top_ext - 0.1, 1.30)
    plunger_collar = _cyl_z(btn_cx, btn_cy, z_top_cav - 0.9, z_top_cav + 0.3, 1.80)

    # 2 bare-PCB hold-down bosses (SW title block & NW corner), pairing with East inner wall
    boss_z_bot = 0.20
    bosses = [
        _rounded_box(px(1.5), py(1.5), px(6.5), py(5.5), boss_z_bot, z_top_cav + 0.3, 0.5),
        _rounded_box(px(12.4), py(43.0), px(14.2), py(44.4), boss_z_bot, z_top_cav + 0.3, 0.3),
    ]

    # West inner retaining wall (1.15 mm solid inner wall behind 0.25 mm West flex slots, arched over C12/Q1)
    west_c12_q1_relief = _box_corners(cav_x1 - 0.10, py(18.4), -0.50, cav_x1 + 1.60, py(25.8), 1.80)
    west_inner_wall = (
        _box_corners(cav_x1 - 0.50, py(3.0), 0.20, cav_x1 + 1.40, py(37.2), z_top_cav + 0.30)
        - west_c12_q1_relief
    )

    cavity_cuts: list[Shape] = [
        # Open-top & open-East terminal bay between inward-stepped East cheeks
        _box_corners(lid_x2, cav_y1 + p.cheek_inset, z_seam - 0.5, out_x_east + 0.5, cav_y2 - p.cheek_inset, z_top_ext + 0.5),
        # Bottom 0.20 mm PCB clearance relief under East cheeks & inner East wall (support-free face-down)
        _box_corners(lid_cav_x2 - 0.1, cav_y1, z_seam - 0.5, out_x_east + 0.5, cav_y2, 0.20),
        # Main internal electronics cavity ending at inner East wall (lid_cav_x2)
        _asym_rounded_box(cav_x1, cav_y1, lid_cav_x2, cav_y2, z_seam - 1.0, z_top_cav, inner_r, 0.6),
    ]

    def _make_snap_pocket(side: str, c1: float, c2: float, with_detent: bool = True, in_clear: float = 0.20) -> Shape:
        w_pad = max(0.15, p.snap_clear)
        c_lo, c_hi = c1 - w_pad, c2 + w_pad
        z_bot = z_seam - 0.5
        z_ceil = (tab_top_z + 0.35) if with_detent else (guide_top_z + 0.35)
        z_taper = z_ceil + pocket_depth + 0.15

        # Detent groove keeps >= 0.05 mm clearance in latched position
        g_depth = pocket_depth + detent_out - p.snap_clear + 0.08
        g_z1 = detent_z_low - detent_out - 0.12
        g_z2 = detent_z_low - 0.04
        g_z3 = detent_z_high + 0.04
        g_z4 = detent_z_high + detent_out + 0.12

        if side in ("L", "R"):
            s = 1.0 if side == "R" else -1.0
            x_in = (cav_x2 if side == "R" else cav_x1) - s * in_clear
            x_pkt = (cav_x2 if side == "R" else cav_x1) + s * pocket_depth
            x_grv = (cav_x2 if side == "R" else cav_x1) + s * g_depth
            if with_detent:
                pts = [
                    (x_in, z_bot), (x_pkt, z_bot),
                    (x_pkt, g_z1), (x_grv, g_z2), (x_grv, g_z3), (x_pkt, g_z4),
                    (x_pkt, z_ceil), (x_in, z_taper),
                ]
            else:
                pts = [(x_in, z_bot), (x_pkt, z_bot), (x_pkt, z_ceil), (x_in, z_taper)]
            with BuildPart() as bp:
                with BuildSketch(Plane.XZ.offset(-c_hi)):
                    Polygon(*pts, align=None)
                extrude(amount=c_hi - c_lo)
            return bp.part
        else:
            s = 1.0 if side == "T" else -1.0
            y_in = (cav_y2 if side == "T" else cav_y1) - s * in_clear
            y_pkt = (cav_y2 if side == "T" else cav_y1) + s * pocket_depth
            y_grv = (cav_y2 if side == "T" else cav_y1) + s * g_depth
            if with_detent:
                pts = [
                    (y_in, z_bot), (y_pkt, z_bot),
                    (y_pkt, g_z1), (y_grv, g_z2), (y_grv, g_z3), (y_pkt, g_z4),
                    (y_pkt, z_ceil), (y_in, z_taper),
                ]
            else:
                pts = [(y_in, z_bot), (y_pkt, z_bot), (y_pkt, z_ceil), (y_in, z_taper)]
            with BuildPart() as bp:
                with BuildSketch(Plane.YZ.offset(c_lo)):
                    Polygon(*pts, align=None)
                extrude(amount=c_hi - c_lo)
            return bp.part

    snap_cuts: list[Shape] = []
    east_in_clear = 0.35 if p.cheek_inset >= 0.85 else (p.cheek_inset + 0.20)
    for side, c1, c2 in tab_specs:
        is_east_cheek = side in ("T", "B") and c1 >= lid_x2
        if is_east_cheek:
            ic = east_in_clear
        elif side == "L":
            ic = 0.25
        else:
            ic = 0.20
        snap_cuts.append(_make_snap_pocket(side, c1, c2, with_detent=True, in_clear=ic))
    for side, c1, c2 in guide_specs:
        snap_cuts.append(_make_snap_pocket(side, c1, c2, with_detent=False))

    # South USB-C U-notch & stepped cable-boot recess (rounded top corners)
    cavity_cuts.extend([
        _rounded_u_cut(usb_cx - 4.9, usb_cx + 4.9, out_y1 - 0.5, cav_y1 + 0.5, z_seam - 0.5, 3.90, 1.2, round_top=True),
        _rounded_u_cut(usb_cx - 6.3, usb_cx + 6.3, out_y1 - 0.5, out_y1 + boot_recess_depth, z_seam - 0.5, 4.90, 1.6, round_top=True),
    ])

    # Carve shell cavity + wall openings first, then merge internal bosses/baffle/plunger & West wall
    top_body = (top_body - cavity_cuts) + [west_inner_wall, led_baffle, plunger_stem, plunger_collar, *bosses]

    # Cut LED1 through-bore + 45-deg bottom-entry filament guide chamfer (flush crisp top)
    led_r = p.led_hole_d / 2.0
    led_chamf = 0.60
    with BuildPart() as led_chamf_bp:
        with BuildSketch(Plane.XY.offset(led_baffle_z1 - 0.15)):
            Circle(led_r + led_chamf + 0.15)
        with BuildSketch(Plane.XY.offset(led_baffle_z1 + led_chamf + 0.05)):
            Circle(led_r - 0.05)
        loft()
    led_cuts = [
        _cyl_z(led_cx, led_cy, led_baffle_z1 - 0.5, z_top_ext + 0.3, led_r),
        led_chamf_bp.part.translate((led_cx, led_cy, 0.0)),
    ]

    # Cut compliant lollipop push-button slot & underside cantilever thinning relief
    head_r = p.btn_head_d / 2.0
    arm_half_w = min(1.20, head_r * 0.60)
    arm_end_x = btn_cx + 10.5

    ring_outer = _cyl_z(btn_cx, btn_cy, z_top_cav - 0.05, z_top_ext + 0.3, head_r + p.btn_gap)
    arm_outer = _box_corners(
        btn_cx, btn_cy - arm_half_w - p.btn_gap, z_top_cav - 0.05,
        arm_end_x, btn_cy + arm_half_w + p.btn_gap, z_top_ext + 0.3,
    )
    head_keep = _cyl_z(btn_cx, btn_cy, z_top_cav - 0.5, z_top_ext + 0.6, head_r)
    neck_keep = _box_corners(
        btn_cx, btn_cy - arm_half_w, z_top_cav - 0.5,
        arm_end_x + 0.5, btn_cy + arm_half_w, z_top_ext + 0.6,
    )
    lollipop_slot = (ring_outer + arm_outer) - (head_keep + neck_keep)

    # Underside relief thins cantilever arm (east of circular cap) to 0.8 mm for smooth flex
    arm_thk = min(0.80, p.top_t * 0.70)
    arm_relief = _box_corners(
        btn_cx + head_r + 0.1, btn_cy - arm_half_w - p.btn_gap - 0.2, z_top_cav - 0.2,
        arm_end_x + 0.5, btn_cy + arm_half_w + p.btn_gap + 0.2, z_top_ext - arm_thk,
    )

    btn_cuts = [lollipop_slot, arm_relief]

    top_body = top_body - (snap_cuts + led_cuts + btn_cuts)
    top_body = _safe_z_face_chamfer(
        top_body, z_top_ext, 1.0, chamf_w, (out_x1, out_y1, out_x_east, out_y2)
    )

    # =========================================================================
    # 4. PRINT LAYOUT OR REFERENCE HARDWARE
    # =========================================================================
    if p.print_layout:
        offset_x = max(abs(out_x1), abs(out_x_east)) + 4.0
        base_body = base_body.translate((-offset_x, 0.0, -z_bot_ext))
        top_body = top_body.rotate(Axis.X, 180).translate((offset_x, 0.0, z_top_ext))

    results = [
        PartResult(name="Base", shape=base_body, color="#bfc4cc"),
        PartResult(name="Top Lid", shape=top_body, color="#5f94c2"),
    ]

    if p.show_hardware and not p.print_layout:
        hw_pcb = _rounded_box(-half_w, -half_h, half_w, half_h, z_pcb_bot, 0.0, p.pcb_r)
        hw_u1_pcb = _box_corners(px(15.30), py(18.60), 0.0, px(33.30), py(44.10), 0.80)
        hw_u1_shield = _box_corners(px(16.50), py(19.60), 0.80, px(32.10), py(36.80), 3.10)
        hw_cn1 = _box_corners(px(37.83), py(23.20), 0.0, px(50.79), py(43.20), 8.30)
        hw_cn1_pins = _box_corners(px(39.50), py(25.00), -3.50, px(40.50), py(41.40), z_pcb_bot)
        hw_cn2 = _box_corners(px(37.83), py(1.40), 0.0, px(50.79), py(21.40), 8.30)
        hw_cn2_pins = _box_corners(px(39.50), py(3.20), -3.50, px(40.50), py(19.60), z_pcb_bot)
        hw_usb = _box_corners(px(17.68), py(0.00), 0.0, px(27.32), py(8.07), 3.16)
        sw_body_h = min(1.55, max(0.70, p.sw_height - 0.40))
        hw_sw1 = _box_corners(px(1.85), py(39.05), 0.0, px(5.75), py(41.95), sw_body_h)
        hw_sw1_btn = _cyl_z(px(3.80), py(40.50), sw_body_h, p.sw_height, 0.90)
        hw_led = _box_corners(px(7.80), py(31.00), 0.0, px(9.80), py(33.00), 0.84)
        hw_l1 = _box_corners(px(6.60), py(13.60), 0.0, px(10.60), py(17.60), 3.00)
        hw_u3 = _box_corners(px(28.80), py(4.20), 0.0, px(34.80), py(14.20), 1.75)
        hw_u5 = _box_corners(px(0.52), py(0.47), z_pcb_bot - 2.60, px(17.25), py(25.13), z_pcb_bot)

        results.extend([
            PartResult(name=f"REF: PCB ({p.pcb_w:.1f}x{p.pcb_h:.1f}x{p.pcb_t:.1f})", shape=hw_pcb, color="#1b4d89"),
            PartResult(name="REF: ESP32-S3 (U1)", shape=hw_u1_pcb + hw_u1_shield, color="#b8c0c8"),
            PartResult(name="REF: Terminal CN1 (C8443)", shape=hw_cn1 + hw_cn1_pins, color="#2e9e4b"),
            PartResult(name="REF: Terminal CN2 (C8443)", shape=hw_cn2 + hw_cn2_pins, color="#2e9e4b"),
            PartResult(name="REF: USB-C (USB1)", shape=hw_usb, color="#aeb4bc"),
            PartResult(name="REF: Boot SW1", shape=hw_sw1 + hw_sw1_btn, color="#3b3f46"),
            PartResult(name="REF: LED1", shape=hw_led, color="#ffb830"),
            PartResult(name="REF: Inductor (L1)", shape=hw_l1, color="#58606a"),
            PartResult(name="REF: RS232 (U3)", shape=hw_u3, color="#2c3036"),
            PartResult(name="REF: EWN-8258 (U5)", shape=hw_u5, color="#9aa4b0"),
        ])

    return results
