"""Parametric 3D-Printable PCB Solder Paste Stencil (comfoair-v2-stencil).

Auto-generated from Gerber files (ComfoAir_v2_Gerber.zip) using pcb-stencil.
Print flat on the build plate (Z = 0 is the flat bottom squeegee face).
For top-side soldering (side="top"), the stencil Y-mirrors the top paste mask
so flipping the printed stencil 180 deg around X onto the PCB drops the PCB
face-down into the pocket and aligns every aperture with its SMD pad.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby
import json
import math
from pathlib import Path

import build123d as bd
from cad_studio.sdk import PartResult, param

_DATA_PATH = Path(__file__).resolve().with_name("stencil_data.json")
_DATA_CACHE: dict[str, object] = {"mtime": None, "data": None}


@dataclass
class Params:
    # --- Stencil Dimensions ---
    pcb_thickness: float = param(
        1.0,
        min=0.4,
        max=3.2,
        step=0.2,
        unit="mm",
        group="Stencil Dimensions",
        description="PCB thickness / pocket depth",
    )
    stencil_thickness: float = param(
        0.3,
        min=0.1,
        max=1.0,
        step=0.05,
        unit="mm",
        group="Stencil Dimensions",
        description="Bottom stencil membrane thickness (0.15 resin, 0.2 standard, 0.3 FDM)",
    )
    frame_width: float = param(
        12.0,
        min=4.0,
        max=30.0,
        step=0.5,
        unit="mm",
        group="Stencil Dimensions",
        description="Outer frame border width around PCB pocket",
    )
    corner_radius: float = param(
        3.0,
        min=0.0,
        max=15.0,
        step=0.5,
        unit="mm",
        group="Stencil Dimensions",
        description="Outer frame corner radius",
    )

    # --- Pocket & Notch ---
    pocket_clearance: float = param(
        0.2,
        min=0.05,
        max=0.6,
        step=0.05,
        unit="mm",
        group="Pocket & Notch",
        description="Per-side clearance around PCB outline inside pocket",
    )
    frame_shape: str = param(
        "rect",
        choices=["rect", "outline"],
        group="Pocket & Notch",
        description="Outer frame shape: rounded rectangle (exact corner radius) or follow board outline",
    )
    pry_notch_side: str = param(
        "top",
        choices=["top", "bottom", "left", "right", "none"],
        group="Pocket & Notch",
        description="Pick-and-place finger notch side (in print orientation)",
    )
    pry_notch_scale: float = param(
        1.0,
        min=0.5,
        max=1.5,
        step=0.1,
        group="Pocket & Notch",
        description="Pick-and-place notch width multiplier",
    )
    pocket_chamfer: float = param(
        0.2,
        min=0.0,
        max=0.5,
        step=0.05,
        unit="mm",
        group="Pocket & Notch",
        description="Top entry lead-in chamfer around PCB pocket rim",
    )

    # --- Apertures & Filtering ---
    side: str = param(
        "top",
        choices=["top", "bottom"],
        group="Apertures & Filtering",
        description="PCB paste layer (top mirrors Y so flipping onto PCB aligns pads)",
    )
    pad_shrink_pct: float = param(
        0.0,
        min=0.0,
        max=40.0,
        step=1.0,
        unit="%",
        group="Apertures & Filtering",
        description="Uniform aperture shrink percentage (e.g. 10% for thick FDM)",
    )
    exclude_thru_holes: bool = param(
        True,
        group="Apertures & Filtering",
        description="Exclude paste pads overlapping PTH/NPTH holes & slots (e.g. USB-C shield legs)",
    )
    exclude_test_points: bool = param(
        True,
        group="Apertures & Filtering",
        description="Exclude isolated circular test-point pads",
    )
    square_complex_pads: bool = param(
        True,
        group="Apertures & Filtering",
        description="Convert notched/obround SMD paste polygons into clean printable rectangles",
    )

    # --- Preview ---
    show_pcb_ghost: bool = param(
        False,
        group="Preview",
        description="Show translucent reference PCB inside the pocket for fit verification",
    )


def _load_data() -> dict:
    mtime = _DATA_PATH.stat().st_mtime
    if _DATA_CACHE["data"] is None or _DATA_CACHE["mtime"] != mtime:
        _DATA_CACHE["data"] = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
        _DATA_CACHE["mtime"] = mtime
    return _DATA_CACHE["data"]  # type: ignore[return-value]


def _clean_ccw(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if len(pts) < 3:
        return []
    out = [pts[0]]
    for x, y in pts[1:]:
        if math.hypot(x - out[-1][0], y - out[-1][1]) > 1e-4:
            out.append((x, y))
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= 1e-4:
        out.pop()
    if len(out) < 3:
        return []
    area = 0.5 * sum(
        out[i][0] * out[(i + 1) % len(out)][1] - out[(i + 1) % len(out)][0] * out[i][1]
        for i in range(len(out))
    )
    if abs(area) < 1e-6:
        return []
    if area < 0:
        out.reverse()
    return out


def _make_face(pts: list[tuple[float, float]]) -> bd.Face | None:
    clean = _clean_ccw(pts)
    if len(clean) < 3:
        return None
    wire = bd.Wire.make_polygon([bd.Vector(x, y, 0.0) for x, y in clean])
    face = bd.Face(wire)
    return face if face.is_valid and face.area > 1e-6 else None


def _scale_centroid(pts: list[tuple[float, float]], factor: float) -> list[tuple[float, float]]:
    if abs(factor - 1.0) < 1e-6:
        return pts
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    return [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in pts]


def _build_frame_face(pocket_face: bd.Face, p: Params) -> bd.Face:
    bb = pocket_face.bounding_box()
    if p.frame_shape == "outline":
        try:
            frame = bd.offset(pocket_face, amount=p.frame_width, kind=bd.Kind.INTERSECTION)
        except Exception:
            frame = bd.offset(pocket_face, amount=p.frame_width, kind=bd.Kind.ARC)
        r = max(0.0, min(p.corner_radius, min(bb.size.X, bb.size.Y) * 0.45))
        if r > 0.05:
            try:
                inner = bd.offset(frame, amount=-r, kind=bd.Kind.INTERSECTION)
                if inner.area > 1e-3:
                    rounded = bd.offset(inner, amount=r, kind=bd.Kind.ARC)
                    if rounded.is_valid and rounded.area > 1e-3:
                        frame = rounded
            except Exception:
                pass
        return frame

    fw = bb.size.X + 2.0 * p.frame_width
    fh = bb.size.Y + 2.0 * p.frame_width
    cx, cy = bb.center().X, bb.center().Y
    frame = bd.Rectangle(fw, fh).locate(bd.Location((cx, cy, 0.0)))
    safe_r = max(0.0, min(p.corner_radius, min(fw, fh) * 0.45))
    if safe_r > 0.05:
        frame = bd.fillet(frame.vertices(), radius=safe_r)
    return frame


def _build_pry_notch(pocket_face: bd.Face, p: Params) -> bd.Face | None:
    if p.pry_notch_side == "none":
        return None
    bb = pocket_face.bounding_box()
    minx, maxx = bb.min.X, bb.max.X
    miny, maxy = bb.min.Y, bb.max.Y
    if p.pry_notch_side in ("top", "bottom"):
        cu = 0.5 * (minx + maxx)
        span = maxx - minx
        edge = maxy if p.pry_notch_side == "top" else miny
        sgn = 1.0 if p.pry_notch_side == "top" else -1.0
    else:
        cu = 0.5 * (miny + maxy)
        span = maxy - miny
        edge = maxx if p.pry_notch_side == "right" else minx
        sgn = 1.0 if p.pry_notch_side == "right" else -1.0

    depth = min(4.0, p.frame_width * 0.5)
    v_in = edge - sgn * 0.1
    v_out = edge + sgn * depth
    run = abs(v_out - v_in)
    if run < 1.0:
        return None

    scale = max(0.5, min(1.5, p.pry_notch_scale))
    auto_w = max(12.0, min(24.0, max(span * 0.15, run * 0.9)))
    w_s = max(span * 0.06, min(min(30.0, span * 0.5), auto_w * scale))
    w_l = w_s + 2.0 * min(4.0, run * 0.35)
    sc = min(1.0, (span * 0.5 - 2.0) / max(w_l * 0.5, 1e-6))
    if sc < 1.0:
        w_s *= sc
        w_l *= sc
    if w_s < 5.0:
        return None

    if p.pry_notch_side in ("top", "bottom"):
        pts = [
            (cu - w_s * 0.5, v_out),
            (cu + w_s * 0.5, v_out),
            (cu + w_l * 0.5, v_in),
            (cu - w_l * 0.5, v_in),
        ]
    else:
        pts = [
            (v_out, cu - w_s * 0.5),
            (v_out, cu + w_s * 0.5),
            (v_in, cu + w_l * 0.5),
            (v_in, cu - w_l * 0.5),
        ]
    notch = _make_face(pts)
    if notch is None:
        return None
    r_n = min(1.5, w_s * 0.25, run * 0.25)
    if r_n >= 0.4:
        try:
            rounded = bd.fillet(notch.vertices(), radius=r_n)
            if rounded.is_valid and rounded.area > 1e-3:
                notch = rounded
        except Exception:
            pass
    return notch


def _collect_pad_exposures(
    pads_list: list[dict], pocket_face: bd.Face, p: Params
) -> list[tuple[str, bd.Face]]:
    bb = pocket_face.bounding_box()
    px1, py1, px2, py2 = bb.min.X, bb.min.Y, bb.max.X, bb.max.Y
    factor = max(0.05, 1.0 - p.pad_shrink_pct / 100.0) if p.pad_shrink_pct > 0 else 1.0
    mirror_y = p.side == "top"

    exposures: list[tuple[str, bd.Face]] = []
    for pad in pads_list:
        if p.exclude_thru_holes and pad.get("is_thru_hole"):
            continue
        if p.exclude_test_points and pad.get("is_test_point"):
            continue
        for part in pad.get("parts", []):
            raw_pts = (
                part["rect_points"]
                if (p.square_complex_pads and "rect_points" in part)
                else part["points"]
            )
            pts = [(pt[0], -pt[1]) for pt in raw_pts] if mirror_y else [(pt[0], pt[1]) for pt in raw_pts]
            pts = _scale_centroid(pts, factor)
            xs = [pt[0] for pt in pts]
            ys = [pt[1] for pt in pts]
            if max(xs) < px1 or min(xs) > px2 or max(ys) < py1 or min(ys) > py2:
                continue
            face = _make_face(pts)
            if face is None:
                continue
            if min(xs) < px1 or max(xs) > px2 or min(ys) < py1 or max(ys) > py2:
                clipped = face & pocket_face
                if clipped.is_empty or clipped.area < 1e-6:
                    continue
                for cf in clipped.faces():
                    if cf.area > 1e-6:
                        exposures.append((part.get("polarity", "D"), cf))
            else:
                exposures.append((part.get("polarity", "D"), face))
    return exposures


def _cut_stencil_face(frame_face: bd.Face, exposures: list[tuple[str, bd.Face]]) -> bd.Face | bd.Shape:
    if not exposures:
        return frame_face
    if all(pol == "D" for pol, _ in exposures):
        return frame_face - [face for _, face in exposures]

    # Sequential dark/clear exposure composition
    res: bd.Shape = frame_face
    for pol, grp in groupby(exposures, key=lambda item: item[0]):
        faces = [face for _, face in grp]
        if pol == "D":
            res = res - faces
        else:
            restored = [f & frame_face for f in faces]
            valid_r = [rf for rf in restored if not rf.is_empty and rf.area > 1e-6]
            if valid_r:
                res = res + valid_r
    return res


def _apply_pocket_chamfer(ring_solid: bd.Shape, total_h: float, ch: float) -> bd.Shape:
    if ch <= 0.02:
        return ring_solid
    try:
        top_faces = [f for f in ring_solid.faces() if abs(f.center().Z - total_h) < 0.01]
        inner_edges = [e for tf in top_faces for w in tf.inner_wires() for e in w.edges()]
        if inner_edges:
            chamfered = bd.chamfer(inner_edges, length=ch)
            if chamfered.is_valid:
                return chamfered
    except Exception:
        pass
    return ring_solid


def build(p: Params) -> list[PartResult]:
    data = _load_data()
    outline = data["outline"]
    board_pts = [(pt[0], -pt[1]) for pt in outline] if p.side == "top" else [(pt[0], pt[1]) for pt in outline]
    board_face = _make_face(board_pts)
    if board_face is None:
        raise ValueError("Invalid PCB outline geometry")

    if p.pocket_clearance > 1e-4:
        try:
            pocket_face = bd.offset(board_face, amount=p.pocket_clearance, kind=bd.Kind.ARC)
        except Exception:
            pocket_face = bd.offset(board_face, amount=p.pocket_clearance, kind=bd.Kind.INTERSECTION)
    else:
        pocket_face = board_face

    frame_face = _build_frame_face(pocket_face, p)
    ring_face = frame_face - pocket_face
    notch_face = _build_pry_notch(pocket_face, p)
    if notch_face is not None:
        ring_face = ring_face - notch_face

    pads_key = "top_pads" if p.side == "top" else "bottom_pads"
    exposures = _collect_pad_exposures(data.get(pads_key, []), pocket_face, p)
    stencil_face = _cut_stencil_face(frame_face, exposures)

    stencil_solid = bd.extrude(stencil_face, p.stencil_thickness)
    ring_solid = bd.extrude(ring_face, p.pcb_thickness).translate((0.0, 0.0, p.stencil_thickness))

    total_h = p.stencil_thickness + p.pcb_thickness
    safe_ch = min(p.pocket_chamfer, p.pcb_thickness * 0.4, p.frame_width * 0.25)
    ring_solid = _apply_pocket_chamfer(ring_solid, total_h, safe_ch)

    if len(exposures) <= 400:
        try:
            combined = stencil_solid + ring_solid
            if combined.is_valid:
                stencil_part: bd.Shape = combined
            else:
                stencil_part = bd.Compound([stencil_solid, ring_solid])
        except Exception:
            stencil_part = bd.Compound([stencil_solid, ring_solid])
    else:
        stencil_part = bd.Compound([stencil_solid, ring_solid])

    results = [PartResult(name="PCB_Stencil", shape=stencil_part, color="#b87d3b")]
    if p.show_pcb_ghost:
        pcb_solid = bd.extrude(board_face, p.pcb_thickness).translate(
            (0.0, 0.0, p.stencil_thickness + 0.01)
        )
        results.append(
            PartResult(name="PCB_Reference", shape=pcb_solid, color="#2e7d32", opacity=0.45)
        )
    return results
