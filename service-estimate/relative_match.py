import cv2
import numpy as np


MIN_OVERLAP_SIZE = 64
MIN_PHASE_PEAK = 0.05
MAX_PHASE_CANDIDATES = 8
MAX_DIFFERENT_PIXELS = 64
PIXELS_PER_DIFFERENCE = 5_000
EDGE_TOLERANCE = 16
MAX_INTERIOR_DIFFERENT_PIXELS = 16
INTERIOR_PIXELS_PER_DIFFERENCE = 1_000_000


def overlap(reference, target, dx, dy, min_size=MIN_OVERLAP_SIZE):
    left = max(0, dx)
    top = max(0, dy)
    right = min(reference.shape[1], dx + target.shape[1])
    bottom = min(reference.shape[0], dy + target.shape[0])
    if right - left < min_size or bottom - top < min_size:
        return None
    return (
        reference[top:bottom, left:right],
        target[top - dy:bottom - dy, left - dx:right - dx],
    )


def compare_overlap(reference, target, dx, dy):
    """Limit pixel differences, requiring interior differences to be isolated."""
    images = overlap(reference, target, dx, dy, min_size=1)
    if images is None:
        return None, None
    ref, tgt = images
    area = ref.shape[0] * ref.shape[1]
    limit = min(MAX_DIFFERENT_PIXELS, area // PIXELS_PER_DIFFERENCE)
    interior_limit = min(MAX_INTERIOR_DIFFERENT_PIXELS, area // INTERIOR_PIXELS_PER_DIFFERENCE)
    differences = 0
    interior = set()
    top, left = max(0, dy), max(0, dx)
    for row in range(0, ref.shape[0], 256):
        ref_block, tgt_block = ref[row:row + 256], tgt[row:row + 256]
        if np.array_equal(ref_block, tgt_block):
            continue
        if not limit:
            return False, None
        differing = np.any(ref_block != tgt_block, axis=2)
        differences += np.count_nonzero(differing)
        if differences > limit:
            return False, None
        ys, xs = np.nonzero(differing)
        for y, x in zip(ys, xs):
            reference_y, reference_x = int(y) + row + top, int(x) + left
            target_y, target_x = reference_y - dy, reference_x - dx
            if min(
                reference_x, reference_y,
                reference.shape[1] - reference_x - 1,
                reference.shape[0] - reference_y - 1,
                target_x, target_y,
                target.shape[1] - target_x - 1,
                target.shape[0] - target_y - 1,
            ) < EDGE_TOLERANCE:
                continue
            point = (reference_y, reference_x)
            if len(interior) >= interior_limit or any(
                (point[0] + oy, point[1] + ox) in interior
                for oy in (-1, 0, 1)
                for ox in (-1, 0, 1)
            ):
                return False, None
            interior.add(point)
    return True, int(differences)


def pixels_match(reference, target, dx, dy):
    return compare_overlap(reference, target, dx, dy)[0]


def match_relative_candidates(reference, target, hint_x, hint_y, max_shift_x, max_shift_y):
    """Return pixel-verified offsets without assuming the match is unique."""
    images = overlap(reference, target, hint_x, hint_y)
    if images is None:
        return []

    candidates = []
    seen = set()

    def add_candidate(dx, dy, peak):
        if (dx, dy) in seen or overlap(reference, target, dx, dy) is None:
            return
        seen.add((dx, dy))
        matches, differences = compare_overlap(reference, target, dx, dy)
        if matches:
            ref, _ = overlap(reference, target, dx, dy)
            agreement = 1.0 - differences / (ref.shape[0] * ref.shape[1])
            candidates.append({'x': dx, 'y': dy, 'agreement': agreement, 'peak': peak})

    add_candidate(hint_x, hint_y, None)
    ref, tgt = images
    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY).astype(np.float32)
    tgt_gray = cv2.cvtColor(tgt, cv2.COLOR_BGR2GRAY).astype(np.float32)
    if ref_gray.std() < 1 or tgt_gray.std() < 1:
        return candidates

    ref_fft = cv2.dft(ref_gray, flags=cv2.DFT_COMPLEX_OUTPUT)
    tgt_fft = cv2.dft(tgt_gray, flags=cv2.DFT_COMPLEX_OUTPUT)
    spectrum = cv2.mulSpectrums(ref_fft, tgt_fft, 0, conjB=True)
    magnitude = cv2.magnitude(spectrum[:, :, 0], spectrum[:, :, 1])
    spectrum /= np.maximum(magnitude[:, :, None], 1e-9)
    correlation = cv2.idft(spectrum, flags=cv2.DFT_SCALE | cv2.DFT_REAL_OUTPUT)

    height, width = correlation.shape
    correlation[:, max_shift_x + 1:width - max_shift_x] = 0
    correlation[max_shift_y + 1:height - max_shift_y, :] = 0
    for _ in range(MAX_PHASE_CANDIDATES):
        peak_y, peak_x = np.unravel_index(np.argmax(correlation), correlation.shape)
        peak = float(correlation[peak_y, peak_x])
        if peak < MIN_PHASE_PEAK:
            break
        shift_x = int(peak_x if peak_x <= width // 2 else peak_x - width)
        shift_y = int(peak_y if peak_y <= height // 2 else peak_y - height)
        if abs(shift_x) <= max_shift_x and abs(shift_y) <= max_shift_y:
            add_candidate(hint_x + shift_x, hint_y + shift_y, peak)
        for y in range(peak_y - 2, peak_y + 3):
            for x in range(peak_x - 2, peak_x + 3):
                correlation[y % height, x % width] = 0
    return candidates
