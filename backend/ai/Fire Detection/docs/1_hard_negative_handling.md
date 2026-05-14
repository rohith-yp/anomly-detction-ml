# Hard Negative Handling in YOLOv8

"Hard negatives" are images that do not contain the target class (fire), but look very similar to it, causing the model to generate False Positives. Common examples in fire detection include:
- Sunsets and sunrises
- Headlights and taillights
- Streetlamps
- Explosions (if not classified as fire)
- Bright reflections on water or glass
- People wearing bright orange clothing

## How to use Negative Samples

YOLOv8 automatically uses "background images" (images with no bounding boxes) during training to learn what is *not* the target class. 

### 1. Adding Background Images
To add background images to your YOLO dataset:
1. Add the image file (e.g., `sunset_01.jpg`) to your `train/images/` directory.
2. Ensure there is **no corresponding `.txt` label file**, or create an empty `.txt` file (e.g., `sunset_01.txt` with 0 bytes) in `train/labels/`. YOLO interprets an empty label file or a missing label file (as long as the image is listed in the dataset) as a background image.
*(Note: `validate_dataset.py` is configured to clean up completely missing labels to prevent errors, so creating an **empty** `.txt` file for negatives is the safest approach in this pipeline).*

### 2. Strategy for Reducing False Positives

**Iterative Hard Negative Mining:**
1. Train a baseline model.
2. Run inference on hours of "normal" CCTV footage or YouTube videos containing sunsets/lights.
3. Use a low confidence threshold (e.g., `0.1`).
4. Whenever the model falsely detects a fire, extract that specific frame.
5. Add that frame to your training dataset with an **empty** label file.
6. Retrain the model.

### 3. Balancing Background Images
- **Too few negatives:** Model will trigger on any bright light.
- **Too many negatives:** Model may become overly conservative and miss actual small fires.
- **Rule of Thumb:** Background images should make up about **10% to 20%** of your total training dataset.

### 4. Mosaic Augmentation
YOLOv8's `mosaic` augmentation is excellent for hard negatives. It will stitch 4 images together. If one of those images is a background image, it forces the model to ignore the bright light in the corner while detecting the fire in the other quadrant.
