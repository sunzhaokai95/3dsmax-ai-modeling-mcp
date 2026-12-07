"""Set-of-Mark (SoM) spatial annotation overlay for 3ds Max viewport captures.

Projects 3D scene object bounding boxes into 2D image coordinates (using the native
C++ `agent_viewport(action="project")` bridge when capturing the agent panel, or
`gw.wTransPoint` / view matrix in the active viewport), then renders:
  1. Numbered high-contrast `[#id Name]` badges with simple overlap repulsion
  2. Crisp 2D screen-space bounding boxes + center reticles
  3. Normalized (0.0..1.0) border ticks matching `pick_component` / `mx.pick` coordinates
  4. Bottom-left World XYZ orientation triad (+X red, +Y green, +Z blue)
"""

from __future__ import annotations

import json
import math
import os
from typing import Any, Sequence

from ...core.maxscript import safe_string

_PALETTE: tuple[tuple[int, int, int], ...] = (
    (255, 82, 82),    # Coral Red
    (64, 196, 255),   # Sky Blue
    (105, 240, 174),  # Mint Green
    (255, 215, 64),   # Amber Gold
    (224, 64, 251),   # Orchid Purple
    (255, 171, 64),   # Warm Orange
    (24, 255, 255),   # Cyan
    (178, 255, 89),   # Lime
)


def _bbox_corners(bmin: Sequence[float], bmax: Sequence[float]) -> list[list[float]]:
    x0, y0, z0 = float(bmin[0]), float(bmin[1]), float(bmin[2])
    x1, y1, z1 = float(bmax[0]), float(bmax[1]), float(bmax[2])
    return [
        [x0, y0, z0], [x1, y0, z0], [x0, y1, z0], [x1, y1, z0],
        [x0, y0, z1], [x1, y0, z1], [x0, y1, z1], [x1, y1, z1],
    ]


def _camera_basis_from_look(eye: Sequence[float], target: Sequence[float]) -> tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    tuple[float, float, float],
] | None:
    """Return (right, up, forward) world unit vectors for camera looking from `eye` to `target` (Z-up)."""
    fx = float(target[0]) - float(eye[0])
    fy = float(target[1]) - float(eye[1])
    fz = float(target[2]) - float(eye[2])
    flen = math.sqrt(fx * fx + fy * fy + fz * fz)
    if flen < 1e-7:
        return None
    fx, fy, fz = fx / flen, fy / flen, fz / flen
    # World up is +Z unless looking nearly straight up/down
    ux, uy, uz = (0.0, 1.0, 0.0) if abs(fz) > 0.995 else (0.0, 0.0, 1.0)
    # right = normalize(cross(forward, up))
    rx = fy * uz - fz * uy
    ry = fz * ux - fx * uz
    rz = fx * uy - fy * ux
    rlen = math.sqrt(rx * rx + ry * ry + rz * rz)
    if rlen < 1e-7:
        return None
    rx, ry, rz = rx / rlen, ry / rlen, rz / rlen
    # cam_up = cross(right, forward)
    cx = ry * fz - rz * fy
    cy = rz * fx - rx * fz
    cz = rx * fy - ry * fx
    return (rx, ry, rz), (cx, cy, cz), (fx, fy, fz)


def _fetch_scene_boxes(client: Any, names_filter: list[str] | None, limit: int = 160) -> list[dict[str, Any]]:
    """Fetch visible renderable scene objects and their world AABBs via a fast read-only query."""
    want_names = ""
    if names_filter:
        escaped = ",".join(f'"{safe_string(n)}"' for n in names_filter)
        want_names = f"local allow = #({escaped}); "
        cond = "(findItem allow o.name) > 0"
    else:
        cond = (
            "(not o.isHidden) and (superClassOf o == GeometryClass or "
            "(superClassOf o == shape and (try(o.render_renderable)catch(false))))"
        )

    script = f"""(
        {want_names}
        fn esc s = (
            s = substituteString s "\\\\" "\\\\\\\\"
            s = substituteString s "\\"" "\\\\\\""
            s = substituteString s "\\n" "\\\\n"
            s = substituteString s "\\r" "\\\\r"
            s = substituteString s "\\t" "\\\\t"
            s
        )
        fn fnum v = formattedPrint (v as float) format:".4f"
        local items = #()
        for o in objects where ({cond}) while items.count < {int(limit)} do (
            try (
                local bmin = o.min
                local bmax = o.max
                local h = formattedPrint ((getHandleByAnim o) as integer64) format:"d"
                local entry = "{{\\"name\\":\\"" + (esc o.name) + "\\",\\"handle\\":" + h + \
                    ",\\"class\\":\\"" + (esc ((classOf o) as string)) + \
                    "\\",\\"min\\":[" + (fnum bmin.x) + "," + (fnum bmin.y) + "," + (fnum bmin.z) + "]" + \
                    ",\\"max\\":[" + (fnum bmax.x) + "," + (fnum bmax.y) + "," + (fnum bmax.z) + "]}}"
                append items entry
            ) catch ()
        )
        local out = "["
        for i = 1 to items.count do (
            if i > 1 do out += ","
            out += items[i]
        )
        out + "]"
    )"""
    raw = client.send_command(script, cmd_type="maxscript").get("result", "[]")
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    return parsed if isinstance(parsed, list) else []


def _project_via_agent_viewport(
    client: Any,
    boxes: list[dict[str, Any]],
    view_state: dict[str, Any],
) -> tuple[list[dict[str, Any]], tuple[int, int], tuple[tuple[float, float, float], ...] | None, str]:
    """Project object centers & 8 corners through native C++ agent_viewport(action='project')."""
    view_token = str(view_state.get("view_token") or "")
    # Each object gets 9 points (center + 8 corners); 2000 max points -> cap at 220 objects.
    capped = boxes[:220]
    points: list[list[float]] = []
    for obj in capped:
        bmin, bmax = obj["min"], obj["max"]
        center = [(bmin[i] + bmax[i]) * 0.5 for i in range(3)]
        points.append(center)
        points.extend(_bbox_corners(bmin, bmax))

    basis = None
    if isinstance(view_state.get("eye"), list) and isinstance(view_state.get("target"), list):
        basis = _camera_basis_from_look(view_state["eye"], view_state["target"])

    if not points:
        w = int(view_state.get("width") or 1)
        h = int(view_state.get("height") or 1)
        return [], (w, h), basis, view_token

    payload: dict[str, Any] = {"action": "project", "source": "agent", "points": points}
    if view_token:
        payload["expected_view"] = view_token
    resp = json.loads(client.send_command(json.dumps(payload), cmd_type="native:agent_viewport")["result"])
    native_w = int(resp.get("width") or view_state.get("width") or 1)
    native_h = int(resp.get("height") or view_state.get("height") or 1)
    view_token = str(resp.get("view_token") or view_token)
    if basis is None and isinstance(resp.get("eye"), list) and isinstance(resp.get("target"), list):
        basis = _camera_basis_from_look(resp["eye"], resp["target"])

    projs = resp.get("projections") or []
    projected_items: list[dict[str, Any]] = []
    for idx, obj in enumerate(capped):
        chunk = projs[idx * 9:(idx + 1) * 9]
        if len(chunk) < 9:
            break
        center_p = chunk[0]
        front_pts: list[tuple[float, float]] = []
        for entry in chunk:
            px = entry.get("pixel")
            if entry.get("in_front") and isinstance(px, list) and len(px) == 2:
                front_pts.append((float(px[0]), float(px[1])))
        if not front_pts:
            continue
        c_px = center_p.get("pixel") if center_p.get("in_front") else None
        projected_items.append({
            "obj": obj,
            "center_px": (float(c_px[0]), float(c_px[1])) if isinstance(c_px, list) and len(c_px) == 2 else None,
            "points_px": front_pts,
            "depth": float(center_p.get("depth") or 0.0),
        })
    return projected_items, (native_w, native_h), basis, view_token


def _project_via_active_viewport(
    client: Any,
    names_filter: list[str] | None,
    limit: int = 160,
) -> tuple[list[dict[str, Any]], tuple[int, int], tuple[tuple[float, float, float], ...] | None, str]:
    """Project visible objects in the active viewport via MAXScript `gw.wTransPoint`."""
    want_names = ""
    if names_filter:
        escaped = ",".join(f'"{safe_string(n)}"' for n in names_filter)
        want_names = f"local allow = #({escaped}); "
        cond = "(findItem allow o.name) > 0"
    else:
        cond = (
            "(not o.isHidden) and (superClassOf o == GeometryClass or "
            "(superClassOf o == shape and (try(o.render_renderable)catch(false))))"
        )

    script = f"""(
        {want_names}
        fn esc s = (
            s = substituteString s "\\\\" "\\\\\\\\"
            s = substituteString s "\\"" "\\\\\\""
            s = substituteString s "\\n" "\\\\n"
            s = substituteString s "\\r" "\\\\r"
            s = substituteString s "\\t" "\\\\t"
            s
        )
        fn fnum v = formattedPrint (v as float) format:".3f"
        gw.setTransform (Matrix3 1)
        local vs = getViewSize()
        local vtm = viewport.getTM()
        local isPersp = viewport.IsPerspView()
        local items = #()
        for o in objects where ({cond}) while items.count < {int(limit)} do (
            try (
                local bmin = o.min
                local bmax = o.max
                local ctr = (bmin + bmax) * 0.5
                local camC = ctr * vtm
                if (not isPersp) or (camC.z < -0.001) do (
                    local sc = gw.wTransPoint ctr
                    local pts = #()
                    for ax in #(bmin.x, bmax.x) do
                        for ay in #(bmin.y, bmax.y) do
                            for az in #(bmin.z, bmax.z) do (
                                local wp = [ax, ay, az]
                                local cp = wp * vtm
                                if (not isPersp) or (cp.z < -0.001) do (
                                    local sp = gw.wTransPoint wp
                                    append pts ("[" + (fnum sp.x) + "," + (fnum sp.y) + "]")
                                )
                            )
                    if pts.count > 0 do (
                        local pstr = "["
                        for k = 1 to pts.count do (if k > 1 do pstr += ","; pstr += pts[k])
                        pstr += "]"
                        local h = formattedPrint ((getHandleByAnim o) as integer64) format:"d"
                        local entry = "{{\\"name\\":\\"" + (esc o.name) + "\\",\\"handle\\":" + h + \
                            ",\\"class\\":\\"" + (esc ((classOf o) as string)) + \
                            "\\",\\"min\\":[" + (fnum bmin.x) + "," + (fnum bmin.y) + "," + (fnum bmin.z) + "]" + \
                            ",\\"max\\":[" + (fnum bmax.x) + "," + (fnum bmax.y) + "," + (fnum bmax.z) + "]" + \
                            ",\\"center_px\\":[" + (fnum sc.x) + "," + (fnum sc.y) + "]" + \
                            ",\\"points_px\\":" + pstr + \
                            ",\\"depth\\":" + (fnum (-camC.z)) + "}}"
                        append items entry
                    )
                )
            ) catch ()
        )
        local r1 = vtm.row1
        local r2 = vtm.row2
        local r3 = vtm.row3
        local basisJson = "[[" + (fnum r1.x) + "," + (fnum r2.x) + "," + (fnum r3.x) + "]," + \
            "[" + (fnum r1.y) + "," + (fnum r2.y) + "," + (fnum r3.y) + "]," + \
            "[" + (fnum (-r1.z)) + "," + (fnum (-r2.z)) + "," + (fnum (-r3.z)) + "]]"
        local arr = "["
        for i = 1 to items.count do (if i > 1 do arr += ","; arr += items[i])
        arr += "]"
        "{{\\"width\\":" + ((vs.x as integer) as string) + ",\\"height\\":" + ((vs.y as integer) as string) + \
            ",\\"basis\\":" + basisJson + ",\\"items\\":" + arr + "}}"
    )"""
    raw = client.send_command(script, cmd_type="maxscript").get("result", "{}")
    data = json.loads(raw) if isinstance(raw, str) else {}
    native_w = max(1, int(data.get("width") or 1))
    native_h = max(1, int(data.get("height") or 1))
    basis = None
    b_raw = data.get("basis")
    if isinstance(b_raw, list) and len(b_raw) == 3:
        basis = tuple((float(v[0]), float(v[1]), float(v[2])) for v in b_raw)  # type: ignore[assignment]

    projected_items: list[dict[str, Any]] = []
    for entry in data.get("items") or []:
        c_px = entry.get("center_px")
        pts = [(float(p[0]), float(p[1])) for p in (entry.get("points_px") or []) if len(p) == 2]
        if not pts:
            continue
        projected_items.append({
            "obj": {
                "name": entry["name"],
                "handle": entry["handle"],
                "class": entry["class"],
                "min": entry["min"],
                "max": entry["max"],
            },
            "center_px": (float(c_px[0]), float(c_px[1])) if isinstance(c_px, list) and len(c_px) == 2 else None,
            "points_px": pts,
            "depth": float(entry.get("depth") or 0.0),
        })
    return projected_items, (native_w, native_h), basis, ""


def render_som_overlay(
    image_path: str,
    projected_items: list[dict[str, Any]],
    native_size: tuple[int, int],
    *,
    camera_basis: tuple[tuple[float, float, float], ...] | None = None,
    max_marks: int = 24,
    output_path: str | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Render Set-of-Mark annotations, border rulers, and XYZ triad onto `image_path`.

    Returns `(annotated_image_path, marks_metadata_list)`.
    """
    from PIL import Image, ImageDraw, ImageFont

    with Image.open(image_path) as src_img:
        base = src_img.convert("RGBA")
    img_w, img_h = base.size
    nat_w = max(1, int(native_size[0] or img_w))
    nat_h = max(1, int(native_size[1] or img_h))
    sx = img_w / float(nat_w)
    sy = img_h / float(nat_h)

    # Filter to visible in-frame objects and rank by visual area / proximity
    candidates: list[dict[str, Any]] = []
    for item in projected_items:
        scaled_pts = [(px * sx, py * sy) for px, py in item["points_px"]]
        xs = [p[0] for p in scaled_pts]
        ys = [p[1] for p in scaled_pts]
        x1 = max(0.0, min(xs))
        y1 = max(0.0, min(ys))
        x2 = min(float(img_w - 1), max(xs))
        y2 = min(float(img_h - 1), max(ys))
        if x2 - x1 < 3.0 or y2 - y1 < 3.0:
            continue
        c_raw = item.get("center_px")
        if c_raw is not None:
            cx, cy = c_raw[0] * sx, c_raw[1] * sy
        else:
            cx, cy = (x1 + x2) * 0.5, (y1 + y2) * 0.5
        cx = max(x1, min(x2, cx))
        cy = max(y1, min(y2, cy))
        area = (x2 - x1) * (y2 - y1)
        candidates.append({
            "obj": item["obj"],
            "bbox_px": (int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2))),
            "anchor_px": (int(round(cx)), int(round(cy))),
            "area": area,
            "depth": float(item.get("depth") or 0.0),
        })

    # Sort: medium/large foreground objects first so tiny distant clutter doesn't steal IDs
    candidates.sort(key=lambda c: (-math.sqrt(c["area"]), c["depth"]))
    selected = candidates[:max(1, min(int(max_marks), 60))]
    # Re-order selected left-to-right, top-to-bottom for intuitive human/LLM reading (#1, #2, ...)
    selected.sort(key=lambda c: (c["anchor_px"][1] // max(40, img_h // 8), c["anchor_px"][0]))

    overlay = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(11, min(16, img_w // 80))
    font = None
    for font_name in ("msyh.ttc", "simhei.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            font = ImageFont.truetype(font_name, font_size)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()

    # 1. Normalized 0.0..1.0 coordinate ticks along top and left borders
    ruler_bg = (16, 18, 24, 150)
    draw.rectangle([0, 0, img_w, 18], fill=ruler_bg)
    draw.rectangle([0, 18, 30, img_h], fill=ruler_bg)
    for step in range(1, 10):
        frac = step * 0.1
        rx = int(round(frac * img_w))
        ry = int(round(frac * img_h))
        tick_color = (220, 225, 235, 210) if step % 2 == 0 else (150, 160, 175, 150)
        draw.line([(rx, 0), (rx, 6 if step % 2 else 10)], fill=tick_color, width=1)
        draw.line([(0, ry), (6 if step % 2 else 10, ry)], fill=tick_color, width=1)
        if step % 2 == 0:
            draw.text((rx + 2, 1), f"{frac:.1f}", fill=(235, 240, 248, 220), font=font)
            if ry > 22 and ry < img_h - 80:
                draw.text((2, ry - 7), f"{frac:.1f}", fill=(235, 240, 248, 220), font=font)

    # 2. Draw bounding boxes, anchor reticles, and non-overlapping Set-of-Mark badges
    placed_rects: list[tuple[int, int, int, int]] = [(0, 0, img_w, 20), (0, 0, 32, img_h)]
    if camera_basis is not None:
        placed_rects.append((0, max(0, img_h - 110), 120, img_h))

    def overlaps(r: tuple[int, int, int, int]) -> bool:
        for p in placed_rects:
            if not (r[2] + 3 < p[0] or r[0] - 3 > p[2] or r[3] + 3 < p[1] or r[1] - 3 > p[3]):
                return True
        return False

    marks: list[dict[str, Any]] = []
    for idx, item in enumerate(selected, start=1):
        color = _PALETTE[(idx - 1) % len(_PALETTE)]
        obj = item["obj"]
        x1, y1, x2, y2 = item["bbox_px"]
        ax, ay = item["anchor_px"]

        # Subtle 2D AABB outline + corner ticks
        draw.rectangle([x1, y1, x2, y2], outline=(*color, 135), width=1)
        corner_len = min(8, max(3, (x2 - x1) // 5, (y2 - y1) // 5))
        for bx, by, dx, dy in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
            draw.line([(bx, by), (bx + dx * corner_len, by)], fill=(*color, 230), width=2)
            draw.line([(bx, by), (bx, by + dy * corner_len)], fill=(*color, 230), width=2)

        # Anchor reticle
        draw.ellipse([ax - 3, ay - 3, ax + 3, ay + 3], fill=(*color, 255), outline=(15, 15, 20, 230))

        short_name = str(obj["name"])
        if len(short_name) > 18:
            short_name = short_name[:16] + ".."
        label = f"#{idx} {short_name}"
        tb = draw.textbbox((0, 0), label, font=font)
        tw = (tb[2] - tb[0]) + 10
        th = (tb[3] - tb[1]) + 6

        # Candidate positions around anchor / top-left of bbox
        offsets = (
            (ax - tw // 2, ay - th - 6),
            (x1, max(22, y1 - th - 2)),
            (ax + 8, ay - th // 2),
            (ax - tw // 2, ay + 8),
            (max(34, ax - tw - 8), ay - th // 2),
            (x1 + 4, y1 + 4),
        )
        chosen = None
        for lx, ly in offsets:
            lx = max(34, min(img_w - tw - 4, lx))
            ly = max(22, min(img_h - th - 4, ly))
            cand_rect = (lx, ly, lx + tw, ly + th)
            if not overlaps(cand_rect):
                chosen = cand_rect
                break
        if chosen is None:
            # Spiral nudge downward
            lx = max(34, min(img_w - tw - 4, ax - tw // 2))
            ly = max(22, min(img_h - th - 4, ay - th // 2))
            for nudge in range(1, 14):
                ny = max(22, min(img_h - th - 4, ly + nudge * (th + 3) * (1 if nudge % 2 else -1)))
                cand_rect = (lx, ny, lx + tw, ny + th)
                if not overlaps(cand_rect):
                    chosen = cand_rect
                    break
            if chosen is None:
                chosen = (lx, ly, lx + tw, ly + th)

        placed_rects.append(chosen)
        lx1, ly1, lx2, ly2 = chosen
        lcx, lcy = (lx1 + lx2) // 2, (ly1 + ly2) // 2
        if math.hypot(lcx - ax, lcy - ay) > max(tw, th) * 0.75:
            draw.line([(ax, ay), (lcx, lcy)], fill=(*color, 180), width=1)

        draw.rectangle([lx1, ly1, lx2, ly2], fill=(15, 18, 24, 215), outline=(*color, 245), width=1)
        draw.text((lx1 + 5, ly1 + 2 - tb[1]), label, fill=(250, 252, 255, 255), font=font)

        bmin, bmax = obj["min"], obj["max"]
        marks.append({
            "id": idx,
            "name": obj["name"],
            "handle": obj["handle"],
            "class": obj["class"],
            "norm_xy": [round(ax / float(img_w), 4), round(ay / float(img_h), 4)],
            "pixel_xy": [ax, ay],
            "pixel_bbox": [x1, y1, x2, y2],
            "world_center": [round((bmin[k] + bmax[k]) * 0.5, 3) for k in range(3)],
            "world_bbox": [[round(float(v), 3) for v in bmin], [round(float(v), 3) for v in bmax]],
        })

    # 3. Bottom-left World XYZ orientation triad (+X red, +Y green, +Z blue)
    if camera_basis is not None and len(camera_basis) == 3 and img_w >= 200 and img_h >= 160:
        right, cam_up, forward = camera_basis
        gx, gy = 62, img_h - 52
        radius = 34
        draw.ellipse([gx - radius - 10, gy - radius - 10, gx + radius + 10, gy + radius + 10],
                     fill=(15, 18, 24, 175), outline=(90, 100, 118, 160), width=1)
        axes = [
            ("X", (1.0, 0.0, 0.0), (255, 85, 85, 255)),
            ("Y", (0.0, 1.0, 0.0), (95, 235, 125, 255)),
            ("Z", (0.0, 0.0, 1.0), (85, 170, 255, 255)),
        ]
        # Painter's order: draw axis pointing away from camera first
        scored_axes = []
        for name, vec, col in axes:
            sx_dir = vec[0] * right[0] + vec[1] * right[1] + vec[2] * right[2]
            sy_dir = -(vec[0] * cam_up[0] + vec[1] * cam_up[1] + vec[2] * cam_up[2])
            sz_depth = vec[0] * forward[0] + vec[1] * forward[1] + vec[2] * forward[2]
            scored_axes.append((sz_depth, name, sx_dir, sy_dir, col))
        scored_axes.sort(key=lambda a: -a[0])
        for _, name, dx, dy, col in scored_axes:
            ex = int(round(gx + dx * radius))
            ey = int(round(gy + dy * radius))
            draw.line([(gx, gy), (ex, ey)], fill=col, width=2)
            draw.ellipse([ex - 2, ey - 2, ex + 2, ey + 2], fill=col)
            tx = int(round(gx + dx * (radius + 9))) - 4
            ty = int(round(gy + dy * (radius + 9))) - 6
            draw.text((tx, ty), name, fill=col, font=font)
        draw.ellipse([gx - 2, gy - 2, gx + 2, gy + 2], fill=(240, 240, 245, 255))

    composited = Image.alpha_composite(base, overlay).convert("RGB")
    if not output_path:
        stem, ext = os.path.splitext(image_path)
        output_path = f"{stem}_som{ext or '.png'}"
    composited.save(output_path, format="PNG")
    return output_path, marks


def annotate_viewport_capture(
    client: Any,
    capture_result: dict[str, Any],
    *,
    max_marks: int = 24,
    annotate_names: list[str] | None = None,
) -> dict[str, Any]:
    """Attach Set-of-Mark annotated image + `marks` table to a `capture_viewport` result dict."""
    raw_file = capture_result.get("file")
    if not raw_file or not os.path.isfile(raw_file):
        return capture_result

    agent_state = capture_result.get("agent_viewport")
    use_agent = (capture_result.get("source") == "agent") or isinstance(agent_state, dict)
    if use_agent and client.native_available:
        if not isinstance(agent_state, dict):
            resp = client.send_command('{"action":"status","source":"agent"}', cmd_type="native:agent_viewport")
            agent_state = json.loads(resp.get("result", "{}"))
        boxes = _fetch_scene_boxes(client, annotate_names)
        projected, native_size, basis, view_token = _project_via_agent_viewport(client, boxes, agent_state)
    else:
        projected, native_size, basis, view_token = _project_via_active_viewport(client, annotate_names)

    annotated_path, marks = render_som_overlay(
        raw_file,
        projected,
        native_size,
        camera_basis=basis,
        max_marks=max_marks,
    )
    enriched = dict(capture_result)
    enriched["raw_file"] = raw_file
    enriched["file"] = os.path.normpath(annotated_path)
    enriched["size_bytes"] = os.path.getsize(annotated_path)
    enriched["annotated"] = True
    enriched["marks"] = marks
    if view_token:
        enriched["view_token"] = view_token
    return enriched
