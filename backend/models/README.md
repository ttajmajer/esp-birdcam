# Models

Model files are not in git. Download them with `tools/fetch_models.sh`.

| File | Model | License |
|---|---|---|
| `detector.tflite` | EfficientDet-Lite0 (COCO, NMS built in); we use the `bird` class | Apache-2.0 |
| `birds_classifier.tflite` | Google AIY Vision `birds_V1` (MobileNet, 964 species + background) | Apache-2.0 |
| `birds_labels.csv` | AIY labels (`id,name`, Latin names) | Apache-2.0 |

Without the files, or without the runtime (`uv sync --extra ml`), the backend still works: photos then
have `has_bird = null`, and you pick the species by hand.
