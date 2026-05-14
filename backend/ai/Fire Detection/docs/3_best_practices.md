# Best Practices for Fire Detection with YOLOv8

## 1. Avoiding Overfitting
Fire datasets often consist of many extracted frames from a single video. This leads to heavy overfitting because adjacent frames look identical.
- **Solution:** Extract frames at a low FPS (e.g., 1 frame every 3-5 seconds) using `extract_frames.py`.
- **Solution:** Use heavy augmentations (`mosaic`, `mixup`, `fliplr`).
- **Solution:** Monitor the Validation Loss. If Training Loss goes down but Validation Loss goes up, **stop training** (Early Stopping is configured in the pipeline via the `patience` parameter).

## 2. Choosing Image Sizes (`imgsz`)
- **640x640:** The standard for YOLOv8. Good balance of speed and accuracy.
- **1280x1280:** Use only if you need to detect extremely tiny fires in high-resolution 4K CCTV footage. Warning: This is very slow for real-time inference.
- **Rule of thumb:** Train at the same aspect ratio/resolution you plan to run inference on.

## 3. Choosing Epochs
- Do not blindly set `epochs=300`. 
- Set `epochs=100` and rely on `patience=15` (Early Stopping). The model will stop automatically if it hasn't improved in 15 epochs, saving you time and preventing overfitting.

## 4. Debugging No-Detection Issues
If your trained model detects absolutely nothing:
1. **Check labels:** Did `validate_dataset.py` accidentally delete your labels because of a path issue?
2. **Check normalization:** YOLO requires bounding boxes to be normalized between 0.0 and 1.0. If your `.txt` files have values like `[0 450 300 200 150]`, they are in pixels, not normalized.
3. **Check Class IDs:** Ensure `nc: 1` in `data.yaml` matches the class ID `0` in your text files.

## 5. Handling Tiny Fires and Smoke
- **Tiny Fires:** Increase `mosaic` augmentation to `1.0`. Mosaic shrinks 4 images into 1, forcing the network to learn smaller features.
- **Smoke:** Smoke is semi-transparent and amorphous. It is much harder to detect than fire. If detecting smoke, ensure you have a highly diverse dataset of backgrounds (sky, forest, buildings) so the model doesn't associate "grey clouds" with smoke.

## 6. Balancing Positive and Negative Samples
- A 10:1 ratio of positive (fire) to negative (background) images is a standard starting point.
- Ensure your negative images look like your deployment environment. If deploying in a forest, your negatives should be empty forests, not empty office buildings.
