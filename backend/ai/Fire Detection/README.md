# 🔥 YOLOv8 Real-Time CCTV Fire Detection

This repository contains a custom-trained YOLOv8 object detection model specifically optimized for detecting fires in real-time CCTV streams. It is designed to be highly robust against false positives and capable of running at high FPS on edge devices or central servers.

## 📊 Model Performance Metrics
The model was trained on the [Kaggle Fire Detection Dataset (ironwolf437)](https://www.kaggle.com/datasets/ironwolf437/fire-detection-dataset) consisting of **17,344 images** and evaluated on a strict, unseen holdout test set.

* **mAP@50 (Accuracy):** 86.1%
* **Precision:** 88.7%
* **Recall:** 76.9%
* **F1-Score:** 82.4%

*For the complete breakdown of the dataset split, hyperparameter tuning, and augmentation strategies used to simulate CCTV environments, please see the `docs/5_training_report.md` file.*

## 🚀 Quick Start

### 1. Install Dependencies
Ensure you have Python 3.8+ installed, then run:
```bash
pip install -r requirements.txt
```

### 2. Run Inference
We have included a highly-commented `inference.py` script so you can immediately test the model on your hardware.

**Test on the included sample image:**
```bash
python inference.py
```

**Test on your own webcam:**
```bash
python inference.py --source 0
```

**Test on an RTSP CCTV Stream:**
```bash
python inference.py --source "rtsp://admin:password@192.168.1.100/stream"
```

### 🎛️ Tuning the Confidence Threshold
The model's sensitivity is fully adjustable. By default, it is set to a balanced `0.40`. 
If you are deploying this to a highly sensitive environment (where missing a fire is catastrophic), you can lower the threshold to increase Recall. If you are getting false alarms from streetlights, you can raise it to increase Precision.

```bash
# High Sensitivity (Will catch tiny fires, but may false alarm)
python inference.py --conf 0.25

# High Precision (Zero false alarms, but might miss small fires)
python inference.py --conf 0.65
```

## 📁 Repository Structure
* `weights/best.pt`: The compiled, trained PyTorch model weights.
* `inference.py`: Production-ready inference script.
* `yolov8_fire_pipeline.ipynb`: Interactive Jupyter Notebook mirroring the entire training pipeline.
* `sample_data/`: Sample imagery to test the model.
* `docs/`: Technical documentation and handling guides.
