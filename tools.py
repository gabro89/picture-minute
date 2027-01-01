"""The tools that run a neural network on the photo: face detection (which way is up), eraser, face sharpening."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

import config
import progress
from cropping import WORK_SIZE, downscale

FACE_MODEL = config.MODELS / "face_detection_yunet_2023mar.onnx"


class FaceOrienter:
    def __init__(self, model: Path):
        self.detector = cv2.FaceDetectorYN.create(  # from memory: OpenCV can't open accented paths
            "onnx", np.fromfile(model, np.uint8), np.empty(0, np.uint8), (320, 320), 0.6, 0.3, 5000)

    def detect(self, bgr: np.ndarray, long_side: int = 800) -> tuple[np.ndarray, float]:
        """Faces as YuNet's rows (box, five landmarks, confidence) and the scale they were found at."""
        small, scale = downscale(np.ascontiguousarray(bgr), long_side)
        self.detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.detector.detect(small)
        return np.empty((0, 15), np.float32) if faces is None else faces, scale

    def face_confidences(self, bgr: np.ndarray) -> list[float]:
        return [float(f[-1]) for f in self.detect(bgr)[0]]

    def best_rotation(self, bgr: np.ndarray) -> int:
        """Return 0, 90, 180 or 270 (clockwise) — whichever shows the most upright faces.

        Sideways faces sometimes give weak false detections, so confident faces count far
        more (conf^4) and a rotation is applied only when it clearly wins.
        """
        scores, top = {}, {}
        for k in range(4):
            conf = self.face_confidences(np.rot90(bgr, -k))
            scores[k * 90] = sum(c ** 4 for c in conf if c >= 0.75)
            top[k * 90] = max(conf, default=0.0)
        ranked = sorted(scores, key=scores.get, reverse=True)
        best, runner_up = ranked[0], ranked[1]
        if (best == 0 or top[best] < 0.78
                or scores[best] < 1.3 * scores[0] + 0.05
                or scores[best] < 1.2 * scores[runner_up]):
            return 0
        return best


@lru_cache(maxsize=1)
def face_orienter() -> FaceOrienter | None:
    if FACE_MODEL.exists():
        return FaceOrienter(FACE_MODEL)
    print(f"! face model missing ({FACE_MODEL}), automatic rotation is off")
    return None


@lru_cache(maxsize=None)
def tool_net(tool: str):
    path = config.model_path(tool)
    if not path.exists():
        raise RuntimeError(f"{config.TOOL_MODELS[tool]['label']} is not installed yet: download it in Settings")
    import onnxruntime  # imported here: slow to load and rarely needed
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3  # errors only
    return onnxruntime.InferenceSession(path.read_bytes(), options, providers=["CPUExecutionProvider"])


def mirrored(start: int, size: int, end: int) -> np.ndarray:
    """Indexes start..start+size, reflected back into 0..end at both edges."""
    i = np.abs(np.arange(start, start + size)) % (2 * end - 2)
    return np.minimum(i, 2 * end - 2 - i)


def erase(bgr: np.ndarray, strokes: list) -> np.ndarray:
    """Fill the painted spots from their surroundings; everything else keeps its exact pixels."""
    h, w = bgr.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    for stroke in strokes:
        points = np.rint(np.array(stroke["points"]) * (w, h)).astype(np.int32)
        radius = max(1, round(stroke["r"] * w))
        cv2.polylines(mask, [points], False, 255, 2 * radius)
        for x, y in points.tolist():
            cv2.circle(mask, (x, y), radius, 255, -1)
    soft = max(3, w // 400)  # width of the blend at the edge of a spot
    near = cv2.dilate(mask, np.ones((8 * soft + 1, 8 * soft + 1), np.uint8))  # close spots are filled together
    count, labels, boxes, _ = cv2.connectedComponentsWithStats(near)
    rounds = [], []  # neighbouring pieces go in different rounds, so the second one continues the first
    for i in range(1, count):
        x, y, bw, bh = boxes[i][:4]
        blob = cv2.copyMakeBorder((labels[y:y + bh, x:x + bw] == i).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        piece = max(512, int(6 * cv2.distanceTransform(blob, cv2.DIST_L2, 3).max()))  # three times its thickness
        if max(bw, bh) <= piece:
            # four times the spot: with less around it, the model invents strange colours
            columns, rows, size = [x, x + bw], [y, y + bh], min(max(512, 4 * max(bw, bh)), 2 * max(h, w))
        else:  # a long scratch goes in pieces: shrunk into one 512x512 picture it would come back blurred
            columns = np.linspace(x, x + bw, -(-bw // piece) + 1).astype(int).tolist()
            rows = np.linspace(y, y + bh, -(-bh // piece) + 1).astype(int).tolist()
            size = 2 * piece
        for row, (top, bottom) in enumerate(zip(rows, rows[1:])):
            for column, (left, right) in enumerate(zip(columns, columns[1:])):
                part = np.s_[top:bottom, left:right]
                spot = np.where(labels[part] == i, mask[part], 0).astype(np.uint8)
                if spot.any():
                    rounds[(row + column) % 2].append((spot, (left, top), size, soft))
    out = bgr.copy()
    if any(rounds):
        tool_net("eraser")  # loaded once, before the threads need it
    painted_before = 0
    for spots in rounds:
        painted = []
        with ThreadPoolExecutor(4) as pool:  # four at once take half the time of one after another
            for picture in pool.map(lambda args: paint_spot(out, mask, *args), spots):
                painted.append(picture)
                progress.at("erase", painted_before + len(painted), sum(map(len, rounds)))
        painted_before += len(spots)
        for picture, (spot, (left, top), *rest) in zip(painted, spots):
            blend_spot(out, picture, spot, (left, top), *rest)
            mask[top:top + spot.shape[0], left:left + spot.shape[1]][spot > 0] = 0
    return out


@lru_cache(maxsize=128)  # about 4 MB each, and a badly scratched photo has 80; the model takes seconds, so an unchanged spot is not computed again
def run_eraser(image: bytes, hole: bytes) -> np.ndarray:
    """What the model paints for a 512x512 BGR picture and its mask, as float BGR."""
    picture = np.frombuffer(image, np.uint8).reshape(512, 512, 3)[..., ::-1]
    filled = tool_net("eraser").run(None, {
        "image": (picture.transpose(2, 0, 1)[None] / 255).astype(np.float32),
        "mask": (np.frombuffer(hole, np.uint8).reshape(1, 1, 512, 512) > 0).astype(np.float32)})[0][0]
    return np.ascontiguousarray(filled.transpose(1, 2, 0)[..., ::-1]).clip(0, 255)


def paint_spot(bgr: np.ndarray, mask: np.ndarray, spot: np.ndarray, corner: tuple, size: int, soft: int) -> np.ndarray:
    """The model's picture of the square of this size around a spot. corner: where the spot's top left is."""
    progress.check()  # a cancelled photo leaves many spots waiting in the pool
    h, w = mask.shape
    x0, y0 = corner[0] + spot.shape[1] // 2 - size // 2, corner[1] + spot.shape[0] // 2 - size // 2
    window = np.ix_(mirrored(y0, size, h), mirrored(x0, size, w))
    image = cv2.resize(bgr[window], (512, 512), interpolation=cv2.INTER_AREA)
    hole = cv2.resize(cv2.dilate(mask[window], np.ones((2 * soft + 1, 2 * soft + 1), np.uint8)), (512, 512))
    return run_eraser(image.tobytes(), hole.tobytes())


def blend_spot(out: np.ndarray, painted: np.ndarray, spot: np.ndarray, corner: tuple, size: int, soft: int) -> None:
    """Put the spot from paint_spot's picture into out; soft: width of the blend at its edge."""
    h, w = out.shape[:2]
    (left, top), (bh, bw) = corner, spot.shape
    x0, y0 = left + bw // 2 - size // 2, top + bh // 2 - size // 2
    painted = cv2.resize(painted, (size, size), interpolation=cv2.INTER_CUBIC)
    rim = 2 * soft + 1  # how far the blend reaches
    y1, x1, y2, x2 = max(top - rim, 0), max(left - rim, 0), min(top + bh + rim, h), min(left + bw + rim, w)
    around = np.zeros((y2 - y1, x2 - x1), np.uint8)
    around[top - y1:top - y1 + bh, left - x1:left - x1 + bw] = spot
    grow = np.ones((2 * soft + 1, 2 * soft + 1), np.uint8)
    alpha = cv2.blur(cv2.dilate(around, grow), grow.shape)[..., None] / 255
    real = np.s_[y1:y2, x1:x2]
    out[real] = np.rint(out[real] * (1 - alpha) + painted[y1 - y0:y2 - y0, x1 - x0:x2 - x0] * alpha).clip(0, 255).astype(np.uint8)


SCRATCH_SIZE = 768  # long side; at 1024 it takes twice as long and marks more things that are not scratches


def find_scratches(bgr: np.ndarray) -> list:
    """Suggested eraser strokes, one for each scratch, as fractions of the photo. Faces are left out:
    the eraser would invent new features for them."""
    h, w = bgr.shape[:2]
    scale = SCRATCH_SIZE / max(h, w)
    size = [max(16, round(side * scale / 16) * 16) for side in (w, h)]  # the model needs multiples of 16
    gray = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), size, interpolation=cv2.INTER_AREA)
    found = tool_net("scratches").run(None, {"input": gray[None, None].astype(np.float32) / 127.5 - 1})[0][0, 0]
    mask = (found >= 0.4).astype(np.uint8)  # the limit its authors use
    detector = face_orienter()
    if detector is not None:
        faces, found_at = detector.detect(bgr, WORK_SIZE)
        for face in faces:
            x, y, fw, fh = face[:4] / found_at * np.tile(np.array(size) / (w, h), 2)
            cv2.ellipse(mask, ((float(x + fw / 2), float(y + fh / 2)), (float(fw), float(fh)), 0), 0, -1)
    # cells of 2x2 pixels: a brush going through their centres covers everything found
    cells = cv2.dilate(mask, np.ones((3, 3), np.uint8)).reshape(size[1] // 2, 2, size[0] // 2, 2).max(axis=(1, 3))
    left = set(zip(*(axis.tolist() for axis in np.nonzero(cells))))
    strokes = []
    while left:
        path = walk(left)
        strokes.append({"r": 1.5 / size[0], "points": [
            [round((2 * x + 1) / size[0], 4), round((2 * y + 1) / size[1], 4)] for y, x in path]})
    return strokes


def walk(left: set) -> list:
    """Take one connected group of cells out of left. Returns a path through all of them that only
    steps between neighbours, going back where it has to."""
    trail = [left.pop()]
    path = trail[:]
    end = 1  # length of the path at the last new cell
    while trail:
        y, x = trail[-1]
        step = next(((y + dy, x + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (y + dy, x + dx) in left), None)
        if step:
            left.remove(step)
            trail.append(step)
            path.append(step)
            end = len(path)
        else:
            trail.pop()
            path += trail[-1:]
    return path[:end]


def find_faces(bgr: np.ndarray) -> list[dict]:
    """Circles around the faces, as fractions of the photo (r: of its width)."""
    if (detector := face_orienter()) is None:
        return []
    faces, scale = detector.detect(bgr, WORK_SIZE)
    height, width = bgr.shape[:2]
    return [{"x": round(float(x + w / 2) / scale / width, 5), "y": round(float(y + h / 2) / scale / height, 5),
             "r": round(float(max(w, h)) / 2 / scale / width, 5)} for x, y, w, h in faces[:, :4]]


# where GFPGAN expects the eyes, nose and mouth corners in its 512x512 picture
FACE_POINTS = np.float32([[193, 240], [319, 240], [257, 314], [201, 371], [313, 371]])
MIN_FACE_SCALE = 0.5  # a face this much larger than the model's picture has more detail than it can give back
MAX_FACE_SCALE = 2.5  # smaller faces are guesswork: the model gave people glasses they never wore


def sharpen_faces(bgr: np.ndarray, strength: float) -> tuple[np.ndarray, int]:
    """Mix faces redrawn by GFPGAN into the photo; also returns how many. Only the lightness comes
    from the model, so the photo keeps its own colours (and grey photos stay grey)."""
    detector = face_orienter()
    if detector is None:
        raise RuntimeError("the face detection model is missing")
    faces, found_at = detector.detect(bgr, WORK_SIZE)
    out, count = bgr.copy(), 0
    soft = np.zeros((512, 512), np.float32)
    cv2.ellipse(soft, (256, 270), (175, 205), 0, 0, 360, 1, -1)
    soft = cv2.GaussianBlur(soft, (0, 0), 20)
    for i, face in enumerate(faces):
        progress.at("faces", i, len(faces))
        points = (face[4:14].reshape(5, 2) / found_at).astype(np.float32)
        matrix, _ = cv2.estimateAffinePartial2D(points, FACE_POINTS, method=cv2.LMEDS)
        if matrix is None:
            continue
        scale = float(np.hypot(matrix[0, 0], matrix[1, 0]))
        if not MIN_FACE_SCALE <= scale <= MAX_FACE_SCALE:
            continue
        aligned = cv2.warpAffine(bgr, matrix, (512, 512), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        drawn = tool_net("faces").run(None, {
            "input": aligned[..., ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 127.5 - 1})[0][0]
        drawn = np.ascontiguousarray(drawn.transpose(1, 2, 0)[..., ::-1]).clip(-1, 1) / 2 + 0.5
        light = cv2.cvtColor(drawn, cv2.COLOR_BGR2LAB)[..., 0]
        back = cv2.invertAffineTransform(matrix)
        square = cv2.transform(np.float32([[[0, 0], [512, 0], [512, 512], [0, 512]]]), back)[0]
        x0, y0 = np.maximum(np.floor(square.min(axis=0)), 0).astype(int)
        x1, y1 = np.minimum(np.ceil(square.max(axis=0)), bgr.shape[1::-1]).astype(int)
        back[:, 2] -= (x0, y0)
        size = (int(x1 - x0), int(y1 - y0))
        weight = cv2.warpAffine(soft, back, size) * strength
        lab = cv2.cvtColor(out[y0:y1, x0:x1].astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
        lab[..., 0] += (cv2.warpAffine(light, back, size) - lab[..., 0]) * weight
        mixed = np.rint(cv2.cvtColor(lab, cv2.COLOR_LAB2BGR).clip(0, 1) * 255).astype(np.uint8)
        out[y0:y1, x0:x1] = np.where(weight[..., None] > 0, mixed, out[y0:y1, x0:x1])
        count += 1
    return out, count
