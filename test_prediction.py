from ultralytics import YOLO

model = YOLO("models/best.pt")

results = model.predict(
    source="test.jpg",  # Apni test image ka path
    conf=0.25,
    save=True
)

for result in results:
    for box in result.boxes:
        class_id = int(box.cls[0])
        confidence = float(box.conf[0])

        print(
            f"Class: {model.names[class_id]}, "
            f"Confidence: {confidence:.2f}"
        )