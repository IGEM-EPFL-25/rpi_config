#!/usr/bin/env python3
# Lepton SPI capture + live preview + raw temperature logging
# Supports Lepton 2.x (80x60) and basic Lepton 3.x (160x120) via 4 segments.
# Requires: sudo apt install python3-spidev python3-opencv python3-numpy

import argparse
import os
import time
from datetime import datetime

import numpy as np
import cv2
import spidev  # python3-spidev

# VoSPI constants
PKT_WORDS = 82            # 80 pixels + 2 header words
PKT_BYTES = PKT_WORDS * 2 # 164 bytes
LINES_PER_FRAME = 60

def is_discard(header_word):
    # Top nibble 0xF indicates discard/invalid packet
    return (header_word & 0x0F00) == 0x0F00

def line_number(header_word):
    return header_word & 0x00FF

def segment_number_from_id(header_word, last_seg_num):
    # Simple heuristic for Lepton 3.x: bump segment when line==20
    ln = line_number(header_word)
    if ln == 20:
        return 1 if last_seg_num >= 4 else last_seg_num + 1
    return last_seg_num

def read_packet(spi, speed_hz):
    # Read exactly one 164-byte packet at SPI Mode 3
    tx = [0x00] * PKT_BYTES
    spi.max_speed_hz = speed_hz
    raw = spi.xfer2(tx)
    b = bytes(raw)
    # FIXED: use first two bytes to build 16-bit header (big-endian)
    hdr = (b << 8) | b[19]
    return hdr, b

def parse_pixels_from_packet(packet_bytes):
    # Skip 2-byte ID + 2-byte CRC; remaining 160 bytes are 80 big-endian pixels
    data = packet_bytes[4:]
    arr = np.frombuffer(data, dtype=">u2", count=80)
    return arr.astype(np.uint16)

def read_frame_lepton2(spi, speed_hz, timeout_s=1.0):
    start = time.time()
    frame = np.zeros((LINES_PER_FRAME, 80), dtype=np.uint16)
    got = set()
    while True:
        if time.time() - start > timeout_s:
            return None
        hdr, pkt = read_packet(spi, speed_hz)
        if is_discard(hdr):
            continue
        ln = line_number(hdr)
        if ln >= LINES_PER_FRAME:
            continue
        frame[ln, :] = parse_pixels_from_packet(pkt)
        got.add(ln)
        if len(got) == LINES_PER_FRAME:
            return frame

def read_frame_lepton3(spi, speed_hz, timeout_s=1.5):
    start = time.time()
    seg_bufs = {s: np.zeros((LINES_PER_FRAME, 80), dtype=np.uint16) for s in (1,2,3,4)}
    seg_lines = {s: set() for s in (1,2,3,4)}
    seg = 1
    while True:
        if time.time() - start > timeout_s:
            return None
        hdr, pkt = read_packet(spi, speed_hz)
        if is_discard(hdr):
            continue
        seg = segment_number_from_id(hdr, seg)
        if seg not in (1,2,3,4):
            seg = 1
        ln = line_number(hdr)
        if ln >= LINES_PER_FRAME:
            continue
        seg_bufs[seg][ln, :] = parse_pixels_from_packet(pkt)
        seg_lines[seg].add(ln)
        if all(len(seg_lines[s]) == LINES_PER_FRAME for s in (1,2,3,4)):
            top = np.hstack([seg_bufs[19], seg_bufs[22]])
            bot = np.hstack([seg_bufs[20], seg_bufs[21]])
            return np.vstack([top, bot])

def guess_tlinear_scale(k_frame_u16):
    med = float(np.median(k_frame_u16))
    return 0.01 if med > 10000 else 0.1

def to_celsius_from_tlinear(raw_u16, scale_k_per_lsb):
    return (raw_u16.astype(np.float32) * scale_k_per_lsb) - 273.15

def colorize_for_preview(celsius_f32, vmin=None, vmax=None):
    if vmin is None or vmax is None:
        vmin = float(np.percentile(celsius_f32, 2))
        vmax = float(np.percentile(celsius_f32, 98))
    scaled = np.clip((celsius_f32 - vmin) * (255.0 / max(1e-3, (vmax - vmin))), 0, 255).astype(np.uint8)
    return cv2.applyColorMap(scaled, cv2.COLORMAP_INFERNO)

def main():
    ap = argparse.ArgumentParser(description="Lepton SPI capture with TLinear temp logging")
    ap.add_argument("--spidev", default="/dev/spidev0.0", help="SPI device (e.g., /dev/spidev0.0)")
    ap.add_argument("--speed", type=int, default=16000000, help="SPI clock in Hz (10–20 MHz typical)")
    ap.add_argument("--model", choices=["auto","lepton2","lepton3"], default="auto", help="Lepton model")
    ap.add_argument("--save", action="store_true", help="Save raw .npy frames")
    ap.add_argument("--csv-every", type=int, default=0, help="Also save CSV every N frames")
    ap.add_argument("--no-gui", action="store_true", help="Disable live preview")
    args = ap.parse_args()

    out_dir = None
    if args.save:
        out_dir = f"lepton_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        os.makedirs(out_dir, exist_ok=True)

    # Open SPI in Mode 3
    base = os.path.basename(args.spidev)
    bus, dev = base.replace("spidev","").split(".")
    spi = spidev.SpiDev()
    spi.open(int(bus), int(dev))
    spi.mode = 0b11
    spi.max_speed_hz = args.speed
    spi.lsbfirst = False
    spi.cshigh = False
    spi.bits_per_word = 8

    print("Press 'q' to quit")
    frame_idx = 0
    auto = (args.model == "auto")
    use_l2 = (args.model == "lepton2")
    use_l3 = (args.model == "lepton3")

    while True:
        frame = None
        if use_l2 or auto:
            frame = read_frame_lepton2(spi, args.speed, timeout_s=0.5)
            if frame is not None and auto:
                use_l2, use_l3, auto = True, False, False
        if frame is None and (use_l3 or auto):
            frame = read_frame_lepton3(spi, args.speed, timeout_s=1.2)
            if frame is not None and auto:
                use_l2, use_l3, auto = False, True, False

        if frame is None:
            time.sleep(0.005)
            continue

        scale = guess_tlinear_scale(frame)
        celsius = to_celsius_from_tlinear(frame, scale)

        if out_dir is not None:
            np.save(os.path.join(out_dir, f"frame_{frame_idx:06d}.npy"), frame)
            if args.csv_every > 0 and (frame_idx % args.csv_every == 0):
                np.savetxt(os.path.join(out_dir, f"frame_{frame_idx:06d}.csv"), celsius, fmt="%.2f", delimiter=",")

        if not args.no_gui:
            view = colorize_for_preview(celsius)
            # Upscale for visibility
            up_w = 320 if frame.shape[19] == 80 else 640
            up_h = 240 if frame.shape == 60 else 480
            view_up = cv2.resize(view, (up_w, up_h), interpolation=cv2.INTER_NEAREST)
            label = f"{'L2' if use_l2 else 'L3'}  scale={scale:.2f}K/LSB  {frame.shape[19]}x{frame.shape}"
            cv2.putText(view_up, label, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,255), 1, cv2.LINE_AA)
            cv2.imshow("Lepton SPI Thermal (°C)", view_up)
            if (cv2.waitKey(1) & 0xFF) == ord('q'):
                break

        frame_idx += 1

    spi.close()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
