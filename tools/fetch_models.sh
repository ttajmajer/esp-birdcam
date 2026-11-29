#!/usr/bin/env bash
# Downloads the models into backend/models/ (not in git).
#  - detector.tflite: EfficientDet-Lite0 with NMS and COCO labels (TensorFlow, Apache-2.0)
#  - birds_classifier.tflite + birds_labels.csv: Google AIY birds_V1 (Apache-2.0)
set -euo pipefail
dest="$(cd "$(dirname "$0")/.." && pwd)/backend/models"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$dest"

fetch_tar() {  # url, target name
  curl -sSfL -o "$tmp/m.tar.gz" "$1"
  mkdir -p "$tmp/x" && tar xzf "$tmp/m.tar.gz" -C "$tmp/x"
  install -m 644 "$(find "$tmp/x" -name '*.tflite' | head -1)" "$dest/$2"
  rm -rf "$tmp/x" "$tmp/m.tar.gz"
}

fetch_tar "https://www.kaggle.com/api/v1/models/tensorflow/efficientdet/tfLite/lite0-detection-metadata/1/download" detector.tflite
fetch_tar "https://www.kaggle.com/api/v1/models/google/aiy/tfLite/vision-classifier-birds-v1/3/download" birds_classifier.tflite
curl -sSfL -o "$dest/birds_labels.csv" "https://www.gstatic.com/aihub/tfhub/labelmaps/aiy_birds_V1_labelmap.csv"
ls -la "$dest"
