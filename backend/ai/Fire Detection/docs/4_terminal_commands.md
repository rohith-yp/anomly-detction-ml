# Terminal Commands

Run these commands from your VS Code terminal.
Ensure your Python virtual environment is activated before running.

## 1. Setup & Validation
Verify CUDA and create necessary folders:
```bash
python yolov8_fire_pipeline/01_setup/verify_env.py
```

Clean dataset and generate `data.yaml`:
```bash
python yolov8_fire_pipeline/02_data_processing/validate_dataset.py
```

## 2. Data Processing
Extract frames from your `pos videos` and `neg videos`:
```bash
python yolov8_fire_pipeline/02_data_processing/extract_frames.py
```

Run auto-labeling on extracted frames using a baseline model:
```bash
python yolov8_fire_pipeline/02_data_processing/auto_label.py
```

## 3. Training
Start a new training run:
```bash
python yolov8_fire_pipeline/03_training/train_fire_model.py
```

Resume an interrupted training run:
```bash
python yolov8_fire_pipeline/03_training/train_fire_model.py --resume
```

*(Optional)* Run advanced offline Albumentations:
```bash
python yolov8_fire_pipeline/03_training/custom_augmentations.py
```

## 4. Evaluation
Evaluate the `best.pt` model on the test set:
```bash
python yolov8_fire_pipeline/04_evaluation/evaluate_model.py
```

## 5. Inference
Run real-time inference on webcam:
```bash
python yolov8_fire_pipeline/05_inference/run_inference.py --source 0
```

Run inference on a video file and save the output:
```bash
python yolov8_fire_pipeline/05_inference/run_inference.py --source "s:\Fire Datasets\pos videos\sample.mp4" --output "result.mp4"
```
