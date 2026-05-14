# YOLOv8 Fire Detection Model - Training Report

## 1. Project Overview
This document outlines the dataset composition, model architecture, hyperparameter configurations, and final validation metrics for the real-time CCTV fire detection system. The model is optimized for rapid inference and robust detection in varying environmental conditions.

## 2. Dataset Specifications

The model was trained on the [Fire Detection Dataset by ironwolf437 on Kaggle](https://www.kaggle.com/datasets/ironwolf437/fire-detection-dataset), carefully curated to focus on robust fire detection across varying environments.

* **Total Images:** 17,344
* **Classes:** 1 (`fire`)

### Data Splits
To ensure the model generalizes well to unseen data, the dataset was strictly partitioned:
* **Training Set:** `13,883` images (80%) - Used for backpropagation and weight updating.
* **Validation Set:** `1,712` images (10%) - Used during training to monitor loss, tune hyperparameters, and trigger early stopping.
* **Test Set:** `1,749` images (10%) - An isolated hold-out set used solely for final objective metric evaluation.

## 3. Model Architecture & Environment
* **Base Architecture:** YOLOv8s (Ultralytics Small Model)
* **Framework:** PyTorch with CUDA (NVIDIA GeForce RTX 3050)
* **Optimization:** Mixed Precision Training (AMP) enabled for accelerated VRAM computation.

## 4. Hyperparameters and Augmentations
To simulate the harsh visual conditions of CCTV cameras (e.g., night-time footage, distance, compression artifacts), aggressive augmentations were applied to the training set dynamically via the DataLoader.

* **Epochs:** 50
* **Batch Size:** 16
* **Image Size (`imgsz`):** 640x640
* **Optimizer:** Auto-selected by Ultralytics (typically SGD or AdamW)
* **Early Stopping Patience:** 15 epochs

### Key Augmentations
| Augmentation | Value | Purpose |
| :--- | :--- | :--- |
| **Mosaic** | `1.0` | Stitches 4 images into 1. Crucial for forcing the model to detect tiny fires in the distance. |
| **HSV-Value** | `0.4` | Introduces heavy brightness variance to simulate daytime and nighttime conditions. |
| **HSV-Saturation**| `0.7` | Randomly desaturates or oversaturates images to prevent over-reliance on exact RGB hex codes. |
| **Scale** | `0.5` | Randomly zooms out to simulate camera distance. |
| **FlipLR** | `0.5` | 50% probability to horizontally flip images, improving spatial robustness. |

*(Note: Vertical flips (`FlipUD`) and extreme rotations (`degrees`) were set to `0.0` as fire is bound by gravity and rarely appears upside down).*

## 5. Final Validation Metrics
After successfully completing 50 training epochs, the model achieved the following performance metrics on the validation set:

* **Precision (P):** `0.887` (88.7%) - When the model predicts fire, it is correct 88.7% of the time.
* **Recall (R):** `0.769` (76.9%) - The model successfully detects 76.9% of all actual fires in the dataset.
* **F1-Score:** `0.824` (82.4%) - The harmonic mean of Precision and Recall, providing a single metric for overall model balance.
* **mAP@50 (Accuracy equivalent):** `0.861` (86.1%) - Excellent baseline accuracy for bounding box intersection over union at 50%.
* **mAP@50-95:** `0.529` (52.9%) - Strict metric requiring highly precise bounding box borders.

*Weights automatically saved to: `runs/detect/fire_model/weights/best.pt`*
