import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


class SilhouetteTracker:
    def __init__(self, model_path=None, confidence=0.5, infer_size=(256, 192)):
        """
        Segmentación semántica de silueta humana basada en MediaPipe Tasks (RunningMode.VIDEO).
        """
        self.confidence = confidence
        self.infer_size = infer_size
        self._last_timestamp_ms = 0

        if model_path is None:
            model_path = Path(__file__).resolve().with_name("selfie_segmenter.tflite")
        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(
                f"No se encontró el archivo del modelo en '{model_path}'."
            )

        base_options = python.BaseOptions(model_asset_path=str(model_path))
        options = vision.ImageSegmenterOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            output_category_mask=True,
        )
        self.segmenter = vision.ImageSegmenter.create_from_options(options)

    def reset(self):
        """No requiere reinicio de modelo."""
        pass

    def process_frame(self, frame):
        h, w = frame.shape[:2]

        # 1. Reducir entrada antes de la red (selfie_segmenter reescala internamente a 256x256)
        if self.infer_size is not None and (w, h) != self.infer_size:
            small = cv2.resize(frame, self.infer_size, interpolation=cv2.INTER_AREA)
        else:
            small = frame

        rgb_frame = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        # 2. Timestamp estrictamente creciente requerido por RunningMode.VIDEO
        now_ms = int(time.perf_counter() * 1000.0)
        if now_ms <= self._last_timestamp_ms:
            now_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = now_ms

        # 3. Inferencia con continuidad temporal
        segmentation_result = self.segmenter.segment_for_video(mp_image, now_ms)
        category_mask = segmentation_result.category_mask.numpy_view()

        # 4. Binarizar y devolver a resolución original
        solid_mask = np.where(category_mask > 0, 255, 0).astype(np.uint8)
        if solid_mask.shape[:2] != (h, w):
            solid_mask = cv2.resize(solid_mask, (w, h), interpolation=cv2.INTER_LINEAR)

        return cv2.GaussianBlur(solid_mask, (5, 5), 0)