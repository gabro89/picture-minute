"""Finding the print in a phone photo and cutting it out."""

import cv2
import numpy as np

WORK_SIZE = 1000  # long side of the downscaled copy used for detection


def downscale(bgr: np.ndarray, long_side: int = WORK_SIZE) -> tuple[np.ndarray, float]:
    scale = long_side / max(bgr.shape[:2])
    small = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return small, scale


def order_corners(pts: np.ndarray) -> np.ndarray:
    pts = pts.reshape(4, 2).astype(np.float32)
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]],
                    dtype=np.float32)  # tl, tr, br, bl


MAX_TILT = np.deg2rad(15)   # prints are photographed roughly straight
MAX_SKEW = np.deg2rad(4)    # max angle difference between the four sides
LINES_PER_AXIS = 18
MIN_SIDE_SUPPORT = 0.35     # every side must be backed by an edge at least this much
EDGE_STRENGTH = 60       # Sobel response that counts as a real edge (on blurred 8-bit)
PAGE_FLATNESS = 0.65        # share of a skipped strip that must have one brightness (rest: photo corners)
PAGE_EDGE_SUPPORT = 0.6     # stricter than MIN_SIDE_SUPPORT: curtains and furniture have edges too
BORDER_SUPPORT = 0.4        # credit for a side that is the frame edge (print runs off-frame)


def classify(rho: float, theta: float) -> tuple[str | None, float, float]:
    """Sort a line into 'h' / 'v' (or None if too tilted), normalising vertical ones."""
    if abs(theta - np.pi / 2) < MAX_TILT:
        return "h", rho, theta
    if theta < MAX_TILT or theta > np.pi - MAX_TILT:
        if theta > np.pi / 2:  # one parameterisation for all near-vertical lines
            rho, theta = -rho, theta - np.pi
        return "v", rho, theta
    return None, rho, theta


def add_unique(bucket: list, rho: float, theta: float) -> None:
    if not any(abs(rho - r) < 8 and abs(theta - t) < np.deg2rad(2) for r, t in bucket):
        bucket.append((float(rho), float(theta)))


def find_lines(edges: np.ndarray) -> tuple[list, list]:
    """Candidate border lines from two detectors.

    Plain Hough finds faint but complete edges; segment-based Hough finds long continuous
    edges that the plain one misses when busy textures (carpets, lace) flood it.
    """
    horizontal, vertical = [], []
    buckets = {"h": horizontal, "v": vertical}
    for rho, theta in hough_votes(edges) + hough_segments(edges):
        key, rho, theta = classify(rho, theta)
        if key is not None:
            add_unique(buckets[key], rho, theta)
    return horizontal, vertical


def hough_votes(edges: np.ndarray) -> list:
    found = cv2.HoughLines(edges, 1, np.pi / 360, threshold=int(min(edges.shape) * 0.18))
    if found is None:
        return []
    out, counts = [], {"h": 0, "v": 0}
    for rho, theta in found.reshape(-1, 2):
        key, r, t = classify(float(rho), float(theta))
        if key is None or counts[key] >= LINES_PER_AXIS:
            continue
        if any(abs(r - r2) < 12 and abs(t - t2) < np.deg2rad(4)
               for r2, t2 in (classify(*o)[1:] for o in out if classify(*o)[0] == key)):
            continue
        counts[key] += 1
        out.append((float(rho), float(theta)))
    return out


def hough_segments(edges: np.ndarray) -> list:
    min_len = int(min(edges.shape) * 0.10)
    segments = cv2.HoughLinesP(edges, 1, np.pi / 360, threshold=40, minLineLength=min_len,
                               maxLineGap=10)
    groups = {"h": [], "v": []}  # each entry: [rho, theta, total_length]
    if segments is None:
        return []
    for x1, y1, x2, y2 in segments.reshape(-1, 4).astype(np.float64):
        length = np.hypot(x2 - x1, y2 - y1)
        theta = np.arctan2(x1 - x2, y2 - y1) % np.pi  # direction of the normal
        rho = x1 * np.cos(theta) + y1 * np.sin(theta)
        key, rho, theta = classify(rho, theta)
        if key is None:
            continue
        for g in groups[key]:
            if abs(rho - g[0]) < 8 and abs(theta - g[1]) < np.deg2rad(2):
                w_old = g[2]
                g[0] = (g[0] * w_old + rho * length) / (w_old + length)
                g[1] = (g[1] * w_old + theta * length) / (w_old + length)
                g[2] += length
                break
        else:
            groups[key].append([rho, theta, length])

    return [(float(r), float(t)) for lines in groups.values()
            for r, t, _ in sorted(lines, key=lambda g: -g[2])[:LINES_PER_AXIS]]


def intersect(l1: tuple, l2: tuple) -> np.ndarray:
    (r1, t1), (r2, t2) = l1, l2
    a = np.array([[np.cos(t1), np.sin(t1)], [np.cos(t2), np.sin(t2)]])
    return np.linalg.solve(a, np.array([r1, r2]))


def side_support(p: np.ndarray, q: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> float:
    """Fraction of the segment p→q that sits on a strong edge running along it.

    A point counts only if, within 2 px across the line, the gradient is strong and points
    across the line (not along it), so textures and crossing lines don't count.
    """
    h, w = gx.shape
    d = (q - p) / max(np.linalg.norm(q - p), 1e-6)
    normal = np.array([-d[1], d[0]])
    n = max(int(np.linalg.norm(q - p) / 2), 8)
    t = np.linspace(0.06, 0.94, n)[:, None]  # skip the corners (often dog-eared)
    base = p + (q - p) * t

    def sample(img: np.ndarray, off: float) -> np.ndarray:
        pts = base + normal * off
        xs = np.clip(np.rint(pts[:, 0]).astype(int), 0, w - 1)
        ys = np.clip(np.rint(pts[:, 1]).astype(int), 0, h - 1)
        return img[ys, xs]

    hit = np.zeros(n, bool)
    for off in (-2, -1, 0, 1, 2):
        sx, sy = sample(gx, off), sample(gy, off)
        g_across = np.abs(sx * normal[0] + sy * normal[1])
        g_along = np.abs(sx * d[0] + sy * d[1])
        hit |= (g_across > EDGE_STRENGTH) & (g_across > 2 * g_along)
    return float(hit.mean())


def frame_lines(shape: tuple[int, int]) -> tuple[list, list]:
    h, w = shape
    return [(1.0, np.pi / 2), (h - 2.0, np.pi / 2)], [(1.0, 0.0), (w - 2.0, 0.0)]


def strip_values(gray: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray
                 ) -> np.ndarray:
    mask = np.zeros(gray.shape, np.uint8)
    cv2.fillConvexPoly(mask, np.array([a, b, c, d], np.float32).round().astype(np.int32), 1)
    return gray[mask > 0]


def skip_album_page(quad: np.ndarray, gray: np.ndarray, horizontal: list, vertical: list,
                    gx: np.ndarray, gy: np.ndarray, max_frac: float = 0.25) -> np.ndarray:
    """Move sides that sit on the album page's edge inwards, onto the print's own edge.

    A side moves to a detected line further in only if everything it skips is flat and dark
    like an empty page, and the picture gets clearly brighter right behind the new line.
    """
    h, w = gray.shape
    quad = quad.astype(np.float64)
    for side in range(4):  # top, right, bottom, left
        i, j = side, (side + 1) % 4            # the corners of this side
        i2, j2 = (side + 3) % 4, (side + 2) % 4  # where its neighbours lead to
        best, best_depth = None, 0.0
        for line in horizontal if side % 2 == 0 else vertical:
            normal = np.array([np.cos(line[1]), np.sin(line[1])])
            corners, depths = [], []
            for near, far in ((quad[i], quad[i2]), (quad[j], quad[j2])):
                along = (far - near) @ normal
                depth = (line[0] - near @ normal) / along if abs(along) > 1e-6 else -1.0
                depths.append(depth)
                corners.append(near + (far - near) * depth)
            if min(depths) < -0.005 or max(depths) > max_frac or np.mean(depths) <= best_depth + 0.005:
                continue
            p, q = corners
            skipped = strip_values(gray, quad[i], quad[j], q, p)
            if skipped.size < 50:
                continue
            level = np.median(skipped)
            page = (np.abs(skipped.astype(np.float32) - level) < 20).mean()
            if level > 70 or page < PAGE_FLATNESS:
                continue
            inward = (quad[i2] + quad[j2] - quad[i] - quad[j]) / 2
            inward /= np.linalg.norm(inward)
            behind = np.median(strip_values(gray, p + inward * 3, q + inward * 3,
                                            q + inward * 12, p + inward * 12))
            if behind < level + 25 or side_support(p, q, gx, gy) < PAGE_EDGE_SUPPORT:
                continue
            best, best_depth = (p, q), np.mean(depths)
        if best is not None:
            quad[i], quad[j] = best
    return quad.astype(np.float32)


def find_print(small: np.ndarray) -> np.ndarray | None:
    h, w = small.shape[:2]
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.Canny(gray, 20, 60)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)

    horizontal, vertical = find_lines(edges)
    frame_h, frame_v = frame_lines((h, w))
    horizontal_all = [(l, False) for l in horizontal] + [(l, True) for l in frame_h]
    vertical_all = [(l, False) for l in vertical] + [(l, True) for l in frame_v]

    def y_at_centre(line):
        return (line[0] - (w / 2) * np.cos(line[1])) / np.sin(line[1])

    def x_at_centre(line):
        return (line[0] - (h / 2) * np.sin(line[1])) / np.cos(line[1])

    horizontal_all.sort(key=lambda item: y_at_centre(item[0]))
    vertical_all.sort(key=lambda item: x_at_centre(item[0]))

    def tilt(line, is_frame, base):
        return None if is_frame else line[1] - base

    def consistent(*tilts) -> bool:
        """Opposite sides parallel and corners square, allowing a little perspective."""
        known = [t for t in tilts if t is not None]
        return not known or max(known) - min(known) < MAX_SKEW

    # A side's support depends only on its own line and the two lines that cut it off,
    # so it is computed once per such triple and reused across all rectangles.
    support_cache: dict[tuple, float] = {}

    def support_of(key: tuple, is_frame: bool, p: np.ndarray, q: np.ndarray) -> float:
        if is_frame:
            return BORDER_SUPPORT
        if key not in support_cache:
            support_cache[key] = side_support(p, q, gx, gy)
        return support_cache[key]

    best, best_score = None, 0.0
    for i, (top, top_frame) in enumerate(horizontal_all):
        for i2 in range(i + 1, len(horizontal_all)):
            bottom, bottom_frame = horizontal_all[i2]
            if y_at_centre(bottom) - y_at_centre(top) < 0.25 * h:
                continue
            t_top, t_bottom = tilt(top, top_frame, np.pi / 2), tilt(bottom, bottom_frame, np.pi / 2)
            if not consistent(t_top, t_bottom):
                continue
            for j, (left, left_frame) in enumerate(vertical_all):
                for j2 in range(j + 1, len(vertical_all)):
                    right, right_frame = vertical_all[j2]
                    if x_at_centre(right) - x_at_centre(left) < 0.25 * w:
                        continue
                    if not consistent(t_top, t_bottom, tilt(left, left_frame, 0.0),
                                      tilt(right, right_frame, 0.0)):
                        continue
                    quad = np.array([intersect(top, left), intersect(top, right),
                                     intersect(bottom, right), intersect(bottom, left)], np.float32)
                    if (quad[:, 0].min() < -0.02 * w or quad[:, 0].max() > 1.02 * w or
                            quad[:, 1].min() < -0.02 * h or quad[:, 1].max() > 1.02 * h):
                        continue
                    area_frac = cv2.contourArea(quad) / (h * w)
                    if area_frac < 0.15 or area_frac <= best_score:  # can't win even at full support
                        continue
                    tl, tr, br, bl = quad
                    width = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
                    height = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
                    if max(width, height) / max(min(width, height), 1) > 2.0:
                        continue
                    support = []
                    for key, is_frame, p, q in ((("h", i, j, j2), top_frame, tl, tr),
                                                (("v", j2, i, i2), right_frame, tr, br),
                                                (("h", i2, j, j2), bottom_frame, br, bl),
                                                (("v", j, i, i2), left_frame, bl, tl)):
                        s = support_of(key, is_frame, p, q)
                        if s < MIN_SIDE_SUPPORT:
                            break
                        support.append(s)
                    else:
                        score = area_frac * float(np.mean(support)) * min(support)
                        if score > best_score:
                            best, best_score = quad, score
    if best is None:
        return None
    best = skip_album_page(best, gray, horizontal, vertical, gx, gy)
    if cv2.contourArea(best) > 0.97 * h * w:  # the whole frame is not a crop
        return None
    return best


SCAN_SIZE = 2000       # finer than WORK_SIZE: the prints are only a part of a scan
SCAN_DIFFERENCE = 10   # how far from the colour of the lid a print has to be
SCAN_TINT = 6          # how much yellower than the lid: old paper is, even where it is as bright
SCAN_MIN_SIDE = 0.05   # of the scan's long side; anything narrower is not a print
SCAN_STRIP = 25        # px; narrower is dust, or the shadow along the edge of the glass
PRINT_FILL = 0.93      # how much of its rectangle a single print fills
CUT_SUPPORT = 0.6      # how much of the line between two touching prints must be an edge


def outline(mask: np.ndarray) -> np.ndarray:
    return max(cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)


def fill_of(contour: np.ndarray) -> float:
    return cv2.contourArea(contour) / max(np.prod(cv2.minAreaRect(contour)[1]), 1)


def components(mask: np.ndarray) -> list[np.ndarray]:
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    return [(labels == n).astype(np.uint8) for n in range(1, count) if stats[n, 2:4].min() >= SCAN_STRIP]


def split_touching(mask: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> list[np.ndarray]:
    """Prints that touch make a shape with notches; cut it from a notch, where an edge runs right across it."""
    contour = outline(mask)
    if fill_of(contour) > PRINT_FILL:
        return [contour]
    defects = cv2.convexityDefects(contour, cv2.convexHull(contour, returnPoints=False))
    best, best_support = None, CUT_SUPPORT
    for *_, far, depth in defects.reshape(-1, 4) if defects is not None else []:
        if depth / 256 < SCAN_STRIP:
            continue
        x, y = contour[far][0]
        for upright in True, False:
            inside = np.flatnonzero(mask[:, x] if upright else mask[y])
            for tilt in np.deg2rad(np.arange(-6, 6.5, 0.5)):
                for off in range(-8, 9, 2):
                    ends = [(x + off + (v - y) * np.tan(tilt), v) if upright else (v, y + off + (v - x) * np.tan(tilt))
                            for v in (inside[0], inside[-1])]
                    support = side_support(*np.array(ends, float), gx, gy)
                    if support <= best_support:
                        continue
                    cut = cv2.line(mask.copy(), *(tuple(int(round(c)) for c in end) for end in ends), 0, 3)
                    parts = components(cut)
                    if len(parts) > 1 and all(fill_of(outline(part)) > fill_of(contour) for part in parts):
                        best, best_support = parts, support
    return [contour] if best is None else [c for part in best for c in split_touching(part, gx, gy)]


def find_prints(bgr: np.ndarray) -> list[np.ndarray]:
    """The corners (tl, tr, br, bl) of every print on a flatbed scan, row by row.

    The background must have one colour."""
    small, scale = downscale(bgr, SCAN_SIZE)
    small = cv2.GaussianBlur(small, (5, 5), 0)
    rim = SCAN_SIZE // 50
    frame = np.concatenate([part.reshape(-1, 3) for part in (small[:rim], small[-rim:], small[:, :rim], small[:, -rim:])])
    # the most common colour, not that of each channel: white paper along the edges would mix into it
    _, which, counts = np.unique(frame // 4 @ np.array([1, 64, 4096]), return_inverse=True, return_counts=True)
    difference = small.astype(np.int16) - np.median(frame[which == counts.argmax()], axis=0).astype(np.int16)
    mask = ((np.abs(difference).max(axis=2) > SCAN_DIFFERENCE)
            | (difference[..., 2] - difference[..., 0] > SCAN_TINT)).astype(np.uint8)
    wide = {"kernel": np.ones((SCAN_STRIP, SCAN_STRIP), np.uint8), "borderType": cv2.BORDER_CONSTANT, "borderValue": 0}
    inner = np.s_[SCAN_STRIP:-SCAN_STRIP, SCAN_STRIP:-SCAN_STRIP]
    cleaned = cv2.morphologyEx(mask, cv2.MORPH_OPEN, **wide)
    cleaned[inner] = mask[inner]  # a shadow along the edge of the glass would join the prints
    cv2.drawContours(cleaned, cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], -1, 1, -1)
    mask = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, **wide)

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gx, gy = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    parts = [contour for part in components(mask) for contour in split_touching(part, gx, gy)]
    prints = []
    while parts:  # parts whose rectangles overlap are one print: a white sky may cut it into pieces
        part = parts.pop()
        other = next((n for n, p in enumerate(prints) if overlap(p, part) > 0.2), None)
        if other is None:
            prints.append(part)
        else:
            parts.append(np.vstack([prints.pop(other), part]))

    quads = []
    for centre, size, angle in map(cv2.minAreaRect, prints):
        if min(size) < SCAN_MIN_SIDE * SCAN_SIZE:
            continue
        box = cv2.boxPoints((centre, (size[0] - 8, size[1] - 8), angle))  # without the blurred edge
        quads.append(np.roll(box, -int(box.sum(axis=1).argmin()), axis=0) / scale)  # clockwise already
    rows = []  # prints next to each other are rarely at exactly the same height
    for quad in sorted(quads, key=lambda q: q[:, 1].mean()):
        if rows and quad[:, 1].mean() < rows[-1][0][:, 1].max():
            rows[-1].append(quad)
        else:
            rows.append([quad])
    return [quad for row in rows for quad in sorted(row, key=lambda q: q[:, 0].mean())]


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    """How much of the smaller one's rectangle is in the other's."""
    a, b = cv2.minAreaRect(a), cv2.minAreaRect(b)
    shared = cv2.rotatedRectangleIntersection(a, b)[1]
    return 0.0 if shared is None else cv2.contourArea(cv2.convexHull(shared)) / max(min(np.prod(a[1]), np.prod(b[1])), 1)


def album_margin(gray: np.ndarray, max_frac: float = 0.35) -> int:
    """Rows of empty album page left along the top edge of a crop (0 if none).

    Album page shows up as flat, dark rows (photo-corner mounts aside, hence the robust
    statistics on the central 60%) followed by a sharp step up in brightness where the
    print begins. Without that step nothing is trimmed, so dark photo content stays.
    """
    h, w = gray.shape
    band = gray[:, int(w * 0.1):int(w * 0.9)].astype(np.float32)
    med = np.median(band, axis=1)
    near_median = (np.abs(band - med[:, None]) < 20).mean(axis=1)
    album_like = (med < 95) & (near_median > 0.6)
    best = 0
    for k in range(4, int(h * max_frac)):
        if not album_like[k - 1] or album_like[:k].mean() < 0.7:
            continue
        before = np.median(med[max(0, k - 6):k])
        after = np.median(med[k:k + 6])
        if after > 1.5 * before and after - before > 40:
            best = k
    return best


def trim_album_margins(bgr: np.ndarray) -> tuple[np.ndarray, int, int]:
    """Also returns how much was cut from the left and the top."""
    small, scale = downscale(bgr)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    top = album_margin(gray)
    bottom = album_margin(gray[::-1])
    left = album_margin(gray.T)
    right = album_margin(gray.T[::-1])
    h, w = bgr.shape[:2]
    pad = 3  # a few extra pixels so the edge line itself goes too
    y0 = int((top + pad) / scale) if top else 0
    y1 = h - int((bottom + pad) / scale) if bottom else h
    x0 = int((left + pad) / scale) if left else 0
    x1 = w - int((right + pad) / scale) if right else w
    return bgr[y0:y1, x0:x1], x0, y0


def warp_quad(bgr: np.ndarray, quad: np.ndarray, inset: float = 0.004) -> tuple[np.ndarray, np.ndarray]:
    """Also returns the matrix from the photo's pixels to the crop's."""
    tl, tr, br, bl = quad
    width = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    height = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    dst = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], np.float32)
    m = cv2.getPerspectiveTransform(quad, dst)
    out = cv2.warpPerspective(bgr, m, (width, height), flags=cv2.INTER_CUBIC)
    dx, dy = int(width * inset), int(height * inset)  # trim the edge so no album page shows
    return out[dy:height - dy, dx:width - dx], shift(-dx, -dy) @ m


def shift(dx: float, dy: float) -> np.ndarray:
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float)
