import cv2
import numpy as np


MIN_OVERLAP_SIZE = 64
MIN_PHASE_PEAK = 0.05
MAX_SECOND_PEAK_RATIO = 0.8
MIN_PIXEL_AGREEMENT = 0.99


def overlap(reference, target, dx, dy):
    left = max(0, dx)
    top = max(0, dy)
    right = min(reference.shape[1], dx + target.shape[1])
    bottom = min(reference.shape[0], dy + target.shape[0])
    if right - left < MIN_OVERLAP_SIZE or bottom - top < MIN_OVERLAP_SIZE:
        return None
    return (
        reference[top:bottom, left:right],
        target[top - dy:bottom - dy, left - dx:right - dx],
    )


def match_relative(reference, target, hint_x, hint_y, max_shift_x, max_shift_y):
    """Return target's integer offset from reference, or None if ambiguous."""
    images = overlap(reference, target, hint_x, hint_y)
    if images is None:
        return None

    ref, tgt = images
    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY).astype(np.float32)
    tgt_gray = cv2.cvtColor(tgt, cv2.COLOR_BGR2GRAY).astype(np.float32)
    if ref_gray.std() < 1 or tgt_gray.std() < 1:
        return None

    ref_fft = cv2.dft(ref_gray, flags=cv2.DFT_COMPLEX_OUTPUT)
    tgt_fft = cv2.dft(tgt_gray, flags=cv2.DFT_COMPLEX_OUTPUT)
    spectrum = cv2.mulSpectrums(ref_fft, tgt_fft, 0, conjB=True)
    magnitude = cv2.magnitude(spectrum[:, :, 0], spectrum[:, :, 1])
    spectrum /= np.maximum(magnitude[:, :, None], 1e-9)
    correlation = cv2.idft(spectrum, flags=cv2.DFT_SCALE | cv2.DFT_REAL_OUTPUT)

    peak_y, peak_x = np.unravel_index(np.argmax(correlation), correlation.shape)
    peak = float(correlation[peak_y, peak_x])
    if peak < MIN_PHASE_PEAK:
        return None

    height, width = correlation.shape
    shift_x = int(peak_x if peak_x <= width // 2 else peak_x - width)
    shift_y = int(peak_y if peak_y <= height // 2 else peak_y - height)
    if abs(shift_x) > max_shift_x or abs(shift_y) > max_shift_y:
        return None

    for y in range(peak_y - 2, peak_y + 3):
        for x in range(peak_x - 2, peak_x + 3):
            correlation[y % height, x % width] = 0
    if float(correlation.max()) >= peak * MAX_SECOND_PEAK_RATIO:
        return None

    dx, dy = hint_x + shift_x, hint_y + shift_y
    aligned = overlap(reference, target, dx, dy)
    if aligned is None:
        return None
    ref, tgt = aligned
    matching = 0
    for row in range(0, ref.shape[0], 256):
        matching += np.count_nonzero(np.all(
            ref[row:row + 256] == tgt[row:row + 256], axis=2
        ))
    agreement = matching / (ref.shape[0] * ref.shape[1])
    if agreement < MIN_PIXEL_AGREEMENT:
        return None
    return {'x': dx, 'y': dy, 'agreement': float(agreement), 'peak': peak}
