import cv2
import argparse
from ultralytics import YOLO

def main(source, weights, conf_thresh):
    """
    Run YOLOv8 inference on a video stream, image, or webcam.
    """
    print(f"🚀 Loading YOLOv8 Model: {weights}")
    print(f"🎛️  Confidence Threshold: {conf_thresh}")
    
    # Load the trained model
    model = YOLO(weights)
    
    # Open the video source (0 for webcam, string for video/image path)
    # Check if source is an integer (webcam index)
    if source.isdigit():
        source = int(source)
        
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"❌ ERROR: Cannot open source {source}")
        return

    print(f"🎥 Starting inference on {source}...")
    print("Press 'q' to quit.")

    while True:
        ret, frame = cap.read()
        if not ret:
            print("End of stream.")
            break

        # Run YOLOv8 inference on the frame
        # We set verbose=False to keep the terminal clean
        results = model(frame, conf=conf_thresh, verbose=False)

        # Draw the bounding boxes on the frame
        # The results[0].plot() method automatically draws the boxes and labels
        annotated_frame = results[0].plot()

        # Display the output
        cv2.imshow("Fire Detection (Press 'q' to quit)", annotated_frame)

        # Break the loop if 'q' is pressed
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    # Clean up
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Real-Time CCTV Fire Detection")
    parser.add_argument("--source", type=str, default="sample_data/sample_fire.jpg", help="Path to video/image file or '0' for webcam")
    parser.add_argument("--weights", type=str, default="weights/best.pt", help="Path to trained YOLOv8 weights")
    parser.add_argument("--conf", type=float, default=0.40, help="Confidence threshold (0.0 to 1.0)")
    
    args = parser.parse_args()
    
    main(args.source, args.weights, args.conf)
