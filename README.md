# Sentinel Eye — Violence Detection System

Real-time violence detection for smart city / physical security surveillance, using deep learning on video sequences. Academic project (a.k.a. "Smart City: Violence Detection System").

## Overview

Sentinel Eye classifies short video clips as violent or non-violent using a CNN-LSTM architecture, deployed as a full-stack web app with a Flask backend and React frontend.

## Model Architecture

- Input: 16-frame sampled sequences, resized to 64x64
- `TimeDistributed(Conv2D)` (32 filters) + `MaxPooling` for per-frame spatial features
- `LSTM(64)` for temporal modeling across the frame sequence
- `Dense(32)` → `Dense(softmax)` classifier
- Training: 10 epochs, batch size 8, 80/20 train/val split

> Note: YOLOv8 weapon detection and optical-flow features are proposed future extensions, not part of the current trained model.

## Results

- 100% validation accuracy on the original 11-video dataset
- Dataset has since grown to 350 videos

## Tech Stack

**Backend:** Flask (`app.py`, `detector.py`)
- Single `POST /upload` endpoint
- CORS enabled
- File-type whitelist
- Preprocessing mirrors training exactly (no BGR→RGB conversion; short clips padded by repeating the last frame)

**Frontend:** React 19 + Vite 8, using Axios to call the API

## Project Structure

```
sentinel-eye/
├── app.py                 # Flask entry point
├── detector.py             # Model loading & inference
├── Violence_Detection.ipynb # Model training notebook
├── main.tex                 # IEEE-format research paper
└── frontend/                # React + Vite app
```

## Setup

### Backend
```bash
pip install -r requirements.txt
python app.py
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## API

**POST** `/upload`
Accepts a video file, returns violence/non-violence classification.

## Team

- Riya Motghare
- Diksha Anglekar
- Ankita Vishwakarma

Advisor: Prof. Poonam Dharpawar

## Paper

IEEE-format technical paper (`main.tex`, IEEEtran) documenting the system and the real Flask/React deployment.
