import cv2
import numpy as np
from ultralytics import YOLO
import threading
import time


class TrafficSignDetector:
    def __init__(self):
        self.model = None
        self.model_path = None
        self.confidence = 0.5
        self.is_running = False
        self.camera = None
        self.current_frame = None
        self.detections = []
        self.lock = threading.Lock()
        self.capture_thread = None
        self.fps = 0
        self._last_fps_time = time.time()
        self._fps_counter = 0

    def load_model(self, model_path: str) -> bool:
        try:
            self.model = YOLO(model_path)
            self.model_path = model_path
            return True
        except Exception as e:
            print(f"Model yüklenemedi: {e}")
            return False

    def get_class_names(self) -> list:
        if self.model is None:
            return []
        try:
            return list(self.model.names.values())
        except Exception:
            return []

    def set_confidence(self, conf: float):
        self.confidence = max(0.1, min(1.0, conf))

    def start_camera(self, camera_index: int = 0) -> bool:
        if self.is_running:
            self.stop_camera()

        self.camera = cv2.VideoCapture(camera_index)
        if not self.camera.isOpened():
            return False

        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.camera.set(cv2.CAP_PROP_FPS, 30)
        self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.is_running = True
        self.capture_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.capture_thread.start()
        return True

    def stop_camera(self):
        self.is_running = False
        if self.capture_thread:
            self.capture_thread.join(timeout=2)
        if self.camera:
            self.camera.release()
            self.camera = None
        self.current_frame = None
        self.detections = []

    def _capture_loop(self):
        while self.is_running:
            if self.camera is None or not self.camera.isOpened():
                break

            ret, frame = self.camera.read()
            if not ret:
                time.sleep(0.01)
                continue

            annotated, dets = self._run_detection(frame)

            with self.lock:
                self.current_frame = annotated
                self.detections = dets

            # FPS hesapla
            self._fps_counter += 1
            now = time.time()
            elapsed = now - self._last_fps_time
            if elapsed >= 1.0:
                self.fps = self._fps_counter / elapsed
                self._fps_counter = 0
                self._last_fps_time = now

    def _run_detection(self, frame: np.ndarray):
        if self.model is None:
            return frame, []

        results = self.model(frame, conf=self.confidence, verbose=False)
        detections = []

        for result in results:
            boxes = result.boxes
            if boxes is None:
                continue
            for box in boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = self.model.names.get(cls_id, str(cls_id))

                detections.append({
                    "class_id": cls_id,
                    "class_name": cls_name,
                    "confidence": round(conf, 3),
                    "bbox": [x1, y1, x2, y2]
                })

                # Bounding box çiz
                color = self._get_color(cls_id)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

                label = f"{cls_name} {conf:.2f}"
                (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                cv2.rectangle(frame, (x1, y1 - lh - 8), (x1 + lw + 4, y1), color, -1)
                cv2.putText(frame, label, (x1 + 2, y1 - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # FPS göster
        cv2.putText(frame, f"FPS: {self.fps:.1f}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

        # Tespit sayısı
        cv2.putText(frame, f"Tespitler: {len(detections)}", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

        return frame, detections

    def _get_color(self, class_id: int) -> tuple:
        """Her sınıf için tutarlı renk üretir."""
        np.random.seed(class_id * 17 + 3)
        color = tuple(int(c) for c in np.random.randint(50, 230, 3))
        return color

    def get_frame_jpeg(self) -> bytes | None:
        with self.lock:
            frame = self.current_frame
        if frame is None:
            return None
        _, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return jpeg.tobytes()

    def get_detections(self) -> list:
        with self.lock:
            return list(self.detections)

    def get_status(self) -> dict:
        return {
            "model_loaded": self.model is not None,
            "model_path": self.model_path,
            "camera_active": self.is_running,
            "confidence": self.confidence,
            "fps": round(self.fps, 1),
            "detection_count": len(self.detections),
            "class_names": self.get_class_names(),
        }
