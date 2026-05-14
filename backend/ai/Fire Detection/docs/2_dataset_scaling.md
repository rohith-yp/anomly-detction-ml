# Dataset Scaling Strategy

When building a robust machine learning system, the size of your dataset dictates how long it takes to iterate. 

## 1. When to use Subsampled Datasets (Fast Iteration)

Do not use your massive 100k+ image dataset when experimenting with pipeline changes. Use a subsample (e.g., 2,000 images) when:
- **Testing new augmentations:** Does adding high HSV augmentation break learning? Test it on a 5-epoch run with 2,000 images.
- **Tuning Hyperparameters:** Testing different batch sizes, learning rates, or image sizes (`imgsz`).
- **Debugging:** If the model predicts zero bounding boxes suddenly, you want to find the bug in 5 minutes, not 15 hours.

**How to subsample:**
Randomly select 10% of your `train` images and their corresponding labels. Ensure you keep the same ratio of positive to negative samples.

## 2. When to use Full Datasets (Production Training)

Use the entire dataset when:
- You have locked in your hyperparameters and augmentations.
- You are training the final weights (`best.pt`) to deploy to edge devices.
- You are trying to squeeze out the last 2-3% of mAP.

## 3. How to Iterate Quickly Without Hurting Final Performance

**The "Progressive Resizing" Technique:**
1. **Phase 1:** Train on the full dataset, but use a small image size (e.g., `imgsz=320`). This trains very fast and teaches the model the basic color/shape features of fire. (20 epochs)
2. **Phase 2:** Resume training, but increase the image size to `imgsz=640`. The model refines its bounding boxes on higher resolution data. (30 epochs)

**The "Transfer Learning" Technique:**
1. Start with `yolov8n.pt` or `yolov8s.pt` (pre-trained on COCO). COCO contains general knowledge about edges, shapes, and objects.
2. Never train from scratch (random initialization) unless your dataset is absolutely massive (>500,000 images).

**Caching:**
If your dataset fits in your computer's RAM, set `cache: true` in `config.yaml`. This dramatically speeds up epoch times by removing disk I/O bottlenecks.
