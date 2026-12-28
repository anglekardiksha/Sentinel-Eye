import os
import cv2
import numpy as np

from detector import extract_frames, predict_video, model, MODEL_PATH

# Use the same normal video for every test
VIDEO_PATH = r"C:\Users\Riya\Downloads\PROJECTS\Sentinel-eye-main\uploads\NV_4.mp4"

print("\n========== SENTINEL EYE DIAGNOSTIC ==========")

# 1. Check video file
print("\n1. VIDEO CHECK")

print("Video exists:", os.path.exists(VIDEO_PATH))
print("Model exists:", os.path.exists(MODEL_PATH))
print("Model loaded:", model is not None)

# 2. Check video frame count
cap = cv2.VideoCapture(VIDEO_PATH)

print("Total video frames:", int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))

cap.release()

# 3. Extract frames
print("\n2. FRAME EXTRACTION")

frames = extract_frames(VIDEO_PATH)

print("Extracted frames shape:", frames.shape)
print("Frame 0 mean:", frames[0].mean())
print("Frame 0 first pixel:", frames[0][0][0])

# 4. Check pixel range
print("\n3. PREPROCESSING CHECK")

print("Minimum pixel value:", frames.min())
print("Maximum pixel value:", frames.max())
print("Average pixel value:", frames.mean())

# 5. Run model prediction
print("\n4. MODEL PREDICTION")

result = predict_video(VIDEO_PATH)

print("\nFINAL RESULT:")
print(result)

print("\n========== END DIAGNOSTIC ==========")