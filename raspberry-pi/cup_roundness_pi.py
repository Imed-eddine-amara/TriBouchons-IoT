"""
Cup / bottle-cap roundness checker (ellipse / circle fitting) for Raspberry Pi.

Adapted from cup_roundness.py (PC version):
  * Uses the Raspberry Pi camera via Picamera2 instead of cv2.VideoCapture
  * Locks exposure (fast shutter against motion blur) and white balance
  * Headless mode (--no-gui) for running without a display / over SSH
  * FPS counter, optional ROI crop, optional CSV logging
  * Works with the pip OpenCV (Qt) build under Wayland (forces XWayland)

Usage:
    python3 cup_roundness_pi.py                          # same as --camera (Thonny Run button)
    python3 cup_roundness_pi.py --camera                 # live Pi camera with window
    python3 cup_roundness_pi.py --camera --no-gui        # live, print results only
    python3 cup_roundness_pi.py --camera --roi 100 0 440 480   # x y w h crop
    python3 cup_roundness_pi.py --camera --auto-exposure # setup without strong LEDs
    python3 cup_roundness_pi.py --image cup.jpg          # single image
    python3 cup_roundness_pi.py --image cup.jpg --no-gui

Keys in live mode (GUI):  q = quit,  s = save current frame
"""
import argparse
import csv
import os
import time

# The pip opencv-python build uses Qt, which cannot open a window natively on
# Wayland (Raspberry Pi OS default). Fall back to XWayland.
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import cv2
import numpy as np

# ---------------- Tunable thresholds (calibrate with your own cups) ----------------
MIN_AREA = 2000            # ignore blobs smaller than this (pixels)
MAX_AREA_FRAC = 0.40       # ignore blobs bigger than 40% of the frame (background/noise)
MIN_CIRCULARITY = 0.80     # 4*pi*A / P^2        (1.0 = perfect circle)
MIN_AXIS_RATIO = 0.80      # minor / major axis  (1.0 = perfect circle)
MAX_RADIAL_DEV = 0.10      # (rmax - rmin) / r   (0.0 = perfect circle)
# -----------------------------------------------------------------------------------

# ---------------- Segmentation (background-independent) ----------------------------
SEG_L_WEIGHT = 0.35        # weight of brightness vs color difference. Lower = more
                           # shadow/glare robust; raise (to ~1.0) for white/grey/black caps
SEG_MIN_DIFF = 12.0        # min Lab color distance cap<->background (else "no cup")
SEG_BORDER_PX = 8          # border strip used to measure the background color
# -----------------------------------------------------------------------------------

# ---------------- Color classification (HSV, OpenCV hue range is 0..179) -----------
# Each color = list of (hue_min, hue_max) ranges. Red wraps around 0, so it has two.
# Tune these with the H/S/V values shown on screen (or in the --log CSV).
COLOR_HUES = {
    "red":   [(0, 10), (165, 179)],
    "green": [(40, 85)],
    "blue":  [(95, 130)],
}
MIN_SATURATION = 70        # below this a pixel is grey/white/black -> not a color
MIN_VALUE = 40             # below this a pixel is too dark to judge
MIN_COLOR_FRACTION = 0.50  # winning color must cover >= 50% of the cap, else "unknown"
EDGE_ERODE_PX = 4          # ignore this many pixels at the cap edge (belt / shadow)

# BGR colors used to draw the label of each class
DRAW_COLORS = {"red": (0, 0, 255), "green": (0, 200, 0), "blue": (255, 80, 0),
               "unknown": (200, 200, 200)}
# -----------------------------------------------------------------------------------

# ---------------- Camera settings -------------------------------------------------
FRAME_SIZE = (640, 480)    # IMX219 has a fast native 640x480 mode
EXPOSURE_US = 3000         # fast shutter = no motion blur on the belt (needs bright LEDs)
ANALOGUE_GAIN = 4.0        # raise if image is too dark, lower if too noisy
# -----------------------------------------------------------------------------------


def segment(frame):
    """Return a clean binary mask where the cup is white.

    Works on any background (black belt, white table, ...): the background
    color is estimated from the image border, and every pixel is scored by how
    far its color is from it in Lab space. Lightness differences are weighted
    down by SEG_L_WEIGHT so shadows (on white) and glare (on black) - which
    change brightness but not color - are not mistaken for the cap.
    """
    blur = cv2.GaussianBlur(frame, (7, 7), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_BGR2LAB)

    b = SEG_BORDER_PX
    border = np.concatenate([lab[:b:2, ::4].reshape(-1, 3), lab[-b::2, ::4].reshape(-1, 3),
                             lab[::4, :b:2].reshape(-1, 3), lab[::4, -b::2].reshape(-1, 3)])
    bg = np.median(border, axis=0)

    d = lab.astype(np.float32)
    d -= bg.astype(np.float32)
    d *= d                                                    # squared differences
    w = np.array([[SEG_L_WEIGHT ** 2, 1.0, 1.0]], np.float32)
    dist = cv2.sqrt(cv2.transform(d, w))                      # weighted Lab distance
    dmax = max(float(dist.max()), 1e-6)
    dist = cv2.convertScaleAbs(dist, alpha=255.0 / dmax)

    otsu, mask = cv2.threshold(dist, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Empty belt: Otsu always splits *something*; require a real color difference.
    if otsu * dmax / 255.0 < SEG_MIN_DIFF:
        mask[:] = 0

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    return mask


def fit_circle(points):
    """Least-squares circle fit. Returns (cx, cy, r)."""
    x, y = points[:, 0].astype(float), points[:, 1].astype(float)
    A = np.column_stack([2 * x, 2 * y, np.ones_like(x)])
    b = x ** 2 + y ** 2
    (a, c, d), *_ = np.linalg.lstsq(A, b, rcond=None)
    r = np.sqrt(d + a ** 2 + c ** 2)
    return a, c, r


def classify_color(frame, contour):
    """Classify the cap color from the pixels inside its contour.

    Every pixel inside the (slightly shrunk) cap votes for red/green/blue if its
    hue is in that range and it is saturated and bright enough. The color with
    the most votes wins if it covers at least MIN_COLOR_FRACTION of the cap;
    otherwise the cap is "unknown" (other color, white, black, grey, mixed...).

    Returns (color_name, fraction, (median_h, median_s, median_v)).
    """
    x, y, w, h = cv2.boundingRect(contour)
    roi = frame[y:y + h, x:x + w]                    # only work on the cap's box (fast)
    mask = np.zeros((h, w), np.uint8)
    cv2.drawContours(mask, [contour - [x, y]], -1, 255, -1)
    if EDGE_ERODE_PX > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.erode(mask, k, iterations=EDGE_ERODE_PX)

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    pix = hsv[mask > 0]                              # N x 3 array of the cap pixels
    if len(pix) == 0:
        return "unknown", 0.0, (0, 0, 0)

    hue, sat, val = pix[:, 0], pix[:, 1], pix[:, 2]
    colored = (sat >= MIN_SATURATION) & (val >= MIN_VALUE)

    best_name, best_frac = "unknown", 0.0
    for name, ranges in COLOR_HUES.items():
        in_range = np.zeros(len(pix), bool)
        for lo, hi in ranges:
            in_range |= (hue >= lo) & (hue <= hi)
        frac = float(np.count_nonzero(in_range & colored)) / len(pix)
        if frac > best_frac:
            best_name, best_frac = name, frac

    # Median HSV is shown on screen / logged to help you tune the ranges.
    # (Hue median of red can look odd because red wraps around 0/179.)
    median = tuple(int(v) for v in np.median(pix, axis=0))
    if best_frac < MIN_COLOR_FRACTION:
        best_name = "unknown"
    return best_name, best_frac, median


def analyze(frame, draw=True):
    """Measure roundness. Returns (result_dict or None, annotated_frame)."""
    out = frame.copy() if draw else frame
    mask = segment(frame)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    H, W = mask.shape
    max_area = MAX_AREA_FRAC * H * W

    def valid(c):
        if len(c) < 5 or not (MIN_AREA <= cv2.contourArea(c) <= max_area):
            return False
        # A cap cut by the frame edge cannot be judged -> wait until fully visible
        x, y, w, h = cv2.boundingRect(c)
        return x > 1 and y > 1 and x + w < W - 1 and y + h < H - 1

    contours = [c for c in contours if valid(c)]
    if not contours:
        if draw:
            cv2.putText(out, "No cup found", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        return None, out

    c = max(contours, key=cv2.contourArea)
    pts = c.reshape(-1, 2)

    # 1) Circularity
    area = cv2.contourArea(c)
    # approxPolyDP removes the pixel 'staircase' that inflates the perimeter
    perimeter = cv2.arcLength(cv2.approxPolyDP(c, 1.5, True), True)
    circularity = 4 * np.pi * area / (perimeter ** 2)

    # 2) Ellipse fit -> axis ratio
    ellipse = cv2.fitEllipse(c)
    (ex, ey), (d1, d2), angle = ellipse
    axis_ratio = min(d1, d2) / max(d1, d2)

    # 3) Circle fit -> radial deviation
    cx, cy, r = fit_circle(pts)
    dist = np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)
    radial_dev = (dist.max() - dist.min()) / r

    good = bool(
        circularity >= MIN_CIRCULARITY
        and axis_ratio >= MIN_AXIS_RATIO
        and radial_dev <= MAX_RADIAL_DEV
    )

    # 4) Color
    cap_color, color_frac, (mh, ms, mv) = classify_color(frame, c)

    if draw:
        color = (0, 200, 0) if good else (0, 0, 255)
        cv2.drawContours(out, [c], -1, color, 2)
        cv2.ellipse(out, ellipse, (255, 160, 0), 1)
        cv2.circle(out, (int(cx), int(cy)), int(r), (255, 0, 255), 1)
        lines = [
            "GOOD" if good else "BAD",
            f"circularity : {circularity:.3f}",
            f"axis ratio  : {axis_ratio:.3f}",
            f"radial dev  : {radial_dev * 100:.1f}%",
            f"color       : {cap_color.upper()} ({color_frac:.0%})",
            f"HSV median  : {mh} {ms} {mv}",
        ]
        for i, text in enumerate(lines):
            if i == 0:
                txt_color = color
            elif i == 4:
                txt_color = DRAW_COLORS[cap_color]
            else:
                txt_color = (255, 255, 255)
            cv2.putText(out, text, (20, 40 + 32 * i), cv2.FONT_HERSHEY_SIMPLEX,
                        0.9 if i == 0 else 0.7, txt_color, 2)
        # color name next to the cap itself
        cv2.putText(out, cap_color, (int(cx) - 30, int(cy - r) - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, DRAW_COLORS[cap_color], 2)

    result = dict(good=good, color=cap_color, color_frac=round(color_frac, 3),
                  circularity=round(float(circularity), 4),
                  axis_ratio=round(float(axis_ratio), 4),
                  radial_dev=round(float(radial_dev), 4),
                  hsv=(mh, ms, mv),
                  area=int(area), center=(int(cx), int(cy)))
    return result, out


def crop_roi(frame, roi):
    if roi is None:
        return frame
    x, y, w, h = roi
    return frame[y:y + h, x:x + w]


def run_image(path, gui, roi):
    frame = cv2.imread(path)
    if frame is None:
        raise SystemExit(f"Could not read image: {path}")
    frame = crop_roi(frame, roi)
    result, out = analyze(frame, draw=gui)
    print(result if result else "No cup found")
    if gui:
        cv2.imshow("Cup roundness", out)
        cv2.waitKey(0)
        cv2.destroyAllWindows()


def open_pi_camera(exposure_us, gain, auto_exposure=False):
    from picamera2 import Picamera2

    picam2 = Picamera2()
    # "RGB888" in Picamera2 is stored B,G,R in memory -> directly usable by OpenCV.
    config = picam2.create_video_configuration(
        main={"size": FRAME_SIZE, "format": "RGB888"},
        buffer_count=4,
    )
    picam2.configure(config)
    picam2.start()

    # Let auto white balance settle, then freeze its gains so colors stay constant.
    time.sleep(2.0)
    meta = picam2.capture_metadata()
    colour_gains = meta.get("ColourGains", (1.8, 1.5))
    controls = {"AwbEnable": False, "ColourGains": tuple(colour_gains)}
    if auto_exposure:
        print(f"Auto exposure ON (setup only). Camera chose: "
              f"exposure={meta.get('ExposureTime')}us, gain={meta.get('AnalogueGain', 0):.2f}")
    else:
        controls.update({"AeEnable": False, "ExposureTime": int(exposure_us),
                         "AnalogueGain": float(gain)})
    picam2.set_controls(controls)
    time.sleep(0.5)  # let the new controls take effect
    print(f"Camera ready: {FRAME_SIZE[0]}x{FRAME_SIZE[1]}, "
          f"exposure={'auto' if auto_exposure else str(exposure_us) + 'us'}, "
          f"gain={'auto' if auto_exposure else gain}, colour gains locked at ({colour_gains[0]:.2f}, {colour_gains[1]:.2f})")
    return picam2


# ---------------- Library API (used by mqtt_publisher.py) -------------------------
# The camera is opened once on first use and reused by every call, because
# opening Picamera2 takes ~2.5 s (white-balance settling).
_camera = None
_camera_roi = None


def init_camera(roi=None, exposure_us=EXPOSURE_US, gain=ANALOGUE_GAIN, auto_exposure=False):
    """Open the Pi camera (only once). Call it yourself to change the settings,
    otherwise detect()/detectcolor() open it with the defaults."""
    global _camera, _camera_roi
    if _camera is None:
        _camera = open_pi_camera(exposure_us, gain, auto_exposure)
    _camera_roi = roi
    return _camera


def close_camera():
    """Release the camera (call this when your program exits)."""
    global _camera
    if _camera is not None:
        _camera.stop()
        _camera.close()
        _camera = None


def detect(frame=None):
    """Analyze one frame and return the full result dict (or None if no cap).

    If frame is None, a fresh frame is grabbed from the Pi camera.
    Result keys: good, color, color_frac, circularity, axis_ratio, radial_dev,
    hsv, area, center.
    """
    if frame is None:
        frame = crop_roi(init_camera(_camera_roi).capture_array("main"), _camera_roi)
    result, _ = analyze(frame, draw=False)
    return result


def detect_and_draw(frame=None):
    """Like detect(), but also returns the annotated image for display.

    Returns (result_dict or None, annotated_frame).
    """
    if frame is None:
        frame = crop_roi(init_camera(_camera_roi).capture_array("main"), _camera_roi)
    return analyze(frame, draw=True)


def detectcolor(frame=None, only_good=False):
    """Return the cap color as an MQTT command: "RED", "GREEN" or "BLUE".

    Returns None if no cap is visible, the color is unknown, or (with
    only_good=True) the cap failed the roundness test.
    """
    result = detect(frame)
    if result is None or result["color"] == "unknown":
        return None
    if only_good and not result["good"]:
        return None
    return result["color"].upper()
# -----------------------------------------------------------------------------------


def run_camera(gui, roi, exposure_us, gain, log_path, auto_exposure=False):
    picam2 = open_pi_camera(exposure_us, gain, auto_exposure)

    log_file = writer = None
    if log_path:
        log_file = open(log_path, "w", newline="")
        writer = csv.writer(log_file)
        writer.writerow(["time", "good", "color", "color_frac", "circularity", "axis_ratio",
                         "radial_dev", "area", "hue", "sat", "val"])

    n = 0
    fps = 0.0
    t_prev = time.perf_counter()
    last_print = 0.0
    try:
        while True:
            frame = picam2.capture_array("main")
            frame = crop_roi(frame, roi)
            result, out = analyze(frame, draw=gui)
            if gui and frame.mean() < 25:
                cv2.putText(out, "TOO DARK: more light or --exposure/--gain",
                            (20, out.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

            # FPS (smoothed)
            t_now = time.perf_counter()
            fps = 0.9 * fps + 0.1 * (1.0 / max(t_now - t_prev, 1e-6))
            t_prev = t_now

            if writer and result:
                writer.writerow([f"{time.time():.3f}", result["good"], result["color"],
                                 result["color_frac"], result["circularity"],
                                 result["axis_ratio"], result["radial_dev"], result["area"],
                                 *result["hsv"]])

            if gui:
                cv2.putText(out, f"{fps:.1f} FPS", (out.shape[1] - 130, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                cv2.imshow("Cup roundness (q=quit, s=save)", out)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                if key == ord("s"):
                    name = f"cup_{n:03d}.png"
                    cv2.imwrite(name, out)
                    cv2.imwrite(f"cup_{n:03d}_raw.png", frame)
                    print("saved", name, result)
                    n += 1
            elif t_now - last_print > 0.5:   # don't flood the terminal
                last_print = t_now
                print(f"[{fps:5.1f} FPS] {result if result else 'No cup found'}")
    except KeyboardInterrupt:
        pass
    finally:
        picam2.stop()
        picam2.close()
        if log_file:
            log_file.close()
        if gui:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", help="path to an image")
    ap.add_argument("--camera", action="store_true", help="use the Raspberry Pi camera")
    ap.add_argument("--no-gui", action="store_true", help="no window, print only")
    ap.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                    help="only analyze this region of the frame (belt lane)")
    ap.add_argument("--exposure", type=int, default=EXPOSURE_US, help="exposure time in µs")
    ap.add_argument("--gain", type=float, default=ANALOGUE_GAIN, help="analogue gain")
    ap.add_argument("--auto-exposure", action="store_true",
                    help="let the camera choose exposure (for setup; may blur moving caps)")
    ap.add_argument("--log", help="write measurements to this CSV file (for calibration)")
    args = ap.parse_args()

    if args.image:
        run_image(args.image, gui=not args.no_gui, roi=args.roi)
    elif args.camera:
        run_camera(gui=not args.no_gui, roi=args.roi, exposure_us=args.exposure,
                   gain=args.gain, log_path=args.log, auto_exposure=args.auto_exposure)
    else:
        # No arguments (e.g. Run button in Thonny): live camera with window,
        # auto exposure so the image is visible without strong LED lighting
        run_camera(gui=not args.no_gui, roi=args.roi, exposure_us=args.exposure,
                   gain=args.gain, log_path=args.log, auto_exposure=True)
