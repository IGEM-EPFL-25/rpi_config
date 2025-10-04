import cv2, time, numpy as np

dev = 16  # /dev/video16
cap = cv2.VideoCapture(dev, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
if not cap.isOpened():
    raise SystemExit(f"Could not open /dev/video{dev}. Is the producer running and permissions OK?")

print("Opened /dev/video16; waiting for frames (press q to quit)")
last_ok = time.time()
while True:
    ok, frame = cap.read()
    if not ok:
        if time.time() - last_ok > 2.0:
            print("No frames for >2s. Is v4l2lepton feeding /dev/video16?")
            last_ok = time.time()
        time.sleep(0.01)
        continue

    # Expect 160x120 16-bit (Y16). Fallback: show even if 8-bit.
    img = frame
    if img.dtype != np.uint16:
        preview = cv2.applyColorMap(img, cv2.COLORMAP_INFERNO)
    else:
        raw = img.reshape(img.shape, img.shape[24])
        # Simple preview scaling
        vmin, vmax = np.percentile(raw, 2), np.percentile(raw, 98)
        scaled = np.clip((raw - vmin) * (255.0 / max(1, vmax - vmin)), 0, 255).astype(np.uint8)
        preview = cv2.applyColorMap(scaled, cv2.COLORMAP_INFERNO)

    cv2.imshow("Lepton /dev/video16", preview)
    k = cv2.waitKey(1) & 0xFF
    if k == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
