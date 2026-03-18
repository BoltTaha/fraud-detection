#!/usr/bin/env python3
"""
Cafeteria scanner: webcam loop.

- Spacebar: capture current frame, run fraud pipeline. Q: quit.

Camera (USB = no WiFi): set FRAUD_CAMERA_SOURCE to device index (e.g. 2 for DroidCam USB)
or a URL (e.g. http://192.168.1.29:8080/video). Default: 0.
"""
from __future__ import annotations

import os
import sys

import cv2
import numpy as np

# Ensure project root is on path so "src" and "config" import
if __name__ == "__main__":
    sys.path.insert(0, str(__file__).rsplit("/", 1)[0] if "/" in __file__ else ".")

from src.bootstrap import build_container


def main() -> int:
    use_case, handlers = build_container(use_mock_ocr=False)

    # Warm up OCR so the first Spacebar scan doesn’t freeze for 3–5 seconds.
    print("Warming up AI models (this takes a few seconds)...")
    dummy = np.zeros((100, 100, 3), dtype=np.uint8)
    handlers._ocr.extract(dummy)
    print("System ready.")

    raw = os.environ.get("FRAUD_CAMERA_SOURCE", "0")
    source = int(raw) if raw.isdigit() else raw.strip()
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"Could not open camera (source={source}).")
        return 1
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    window = "Cafeteria Scanner"
    cv2.namedWindow(window, cv2.WINDOW_NORMAL)
    print("Spacebar = scan this frame | Q = quit")

    try:
        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                print("Camera signal lost! Please check the USB connection.")
                cv2.waitKey(500)
                continue

            # Use the raw frame directly. If text appears mirrored on your machine, you can toggle
            # to fixed = cv2.flip(frame, 1) instead, but for this laptop the raw feed is correct.
            fixed = frame
            cv2.imshow(window, fixed)

            key = cv2.waitKey(1) & 0xFF
            if key == ord(" "):
                # Show "Processing..." so the cashier knows the app is working during the blocking OCR.
                cv2.putText(
                    fixed, "PROCESSING... PLEASE WAIT", (50, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3,
                )
                cv2.imshow(window, fixed)
                cv2.waitKey(1)

                # Pass full-res color image; pipeline shrinks only for OCR and keeps high-res for forensics.
                use_case.execute(fixed)
                result = handlers.last_result

                if result is not None:
                    decision = getattr(result, "decision", None) or (result.get("decision") if isinstance(result, dict) else "N/A")
                    print(
                        f"Decision: {decision} | "
                        f"Score: {getattr(result, 'score', result.get('score') if isinstance(result, dict) else 'N/A')} | "
                        f"Confidence: {getattr(result, 'confidence', result.get('confidence') if isinstance(result, dict) else 'N/A')}"
                    )
                    if hasattr(result, "breakdown") and result.breakdown:
                        print("Breakdown:", result.breakdown)

                    # Show decision on screen so cashier sees it without reading the terminal.
                    w = fixed.shape[1]
                    if decision == "APPROVE":
                        color_bg = (0, 255, 0)
                        display_text = "APPROVED"
                    elif decision == "REJECT":
                        color_bg = (0, 0, 255)
                        display_text = "REJECTED - DUPLICATE"
                    else:
                        color_bg = (0, 165, 255)
                        display_text = "MANUAL REVIEW"
                    cv2.rectangle(fixed, (0, 0), (w, 80), color_bg, -1)
                    cv2.putText(fixed, display_text, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
                    cv2.imshow(window, fixed)
                    cv2.waitKey(3000)
                else:
                    print("(No result – e.g. incomplete screenshot, no transaction ID)")
                    w = fixed.shape[1]
                    cv2.rectangle(fixed, (0, 0), (w, 80), (0, 0, 255), -1)
                    cv2.putText(fixed, "NO RECEIPT DETECTED", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
                    cv2.imshow(window, fixed)
                    cv2.waitKey(2000)
            elif key == ord("q") or key == ord("Q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    sys.exit(main())
