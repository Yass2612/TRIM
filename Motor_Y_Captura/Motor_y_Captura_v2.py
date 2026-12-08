import cv2
import numpy as np
from collections import deque
import threading
import time


class VideoEngineThreaded:
    def __init__(self, src=0, width=640, height=480, buffer_size=30):
        """
        Motor de captura de vídeo multi-hilo optimizado para tiempo real.
        """
        self.cap = cv2.VideoCapture(src)

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not self.cap.isOpened():
            self.cap.release()
            raise ValueError("[ERROR] No se pudo acceder a la webcam.")

        self.buffer = deque(maxlen=buffer_size)
        self.lock = threading.Lock()
        self.running = False
        self.current_frame = None
        self.frame_id = 0

        ret, frame = self.cap.read()
        if ret:
            self.current_frame = frame
            self.buffer.append(frame.copy())
            self.frame_id += 1

    def start(self):
        """Inicia el hilo secundario de captura continua."""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._update, daemon=True)
            self.thread.start()
        return self

    def _update(self):
        """Bucle interno que se ejecuta en el hilo secundario."""
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                print("[AVISO] Pérdida de frame de la cámara.")
                continue

            with self.lock:
                self.current_frame = frame
                self.buffer.append(frame.copy())
                self.frame_id += 1

            time.sleep(0.005)

    def get_latest_frame(self):
        """Devuelve el frame actual limpio."""
        with self.lock:
            return self.current_frame.copy() if self.current_frame is not None else None

    def get_latest_frame_with_id(self):
        """Devuelve el identificador y una copia del frame actual."""
        with self.lock:
            frame = self.current_frame.copy() if self.current_frame is not None else None
            return self.frame_id, frame

    def get_buffer_size(self):
        """Devuelve el tamaño del buffer sin copiar la lista de fotogramas."""
        with self.lock:
            return len(self.buffer)

    def get_buffer_as_array(self):
        """Devuelve una copia de la lista de frames del buffer."""
        with self.lock:
            if len(self.buffer) == 0:
                return []
            return list(self.buffer)

    def stop(self):
        """Detiene el hilo de lectura y libera los recursos de hardware."""
        self.running = False
        if hasattr(self, "thread") and self.thread.is_alive():
            self.thread.join()
        self.cap.release()
        print("[INFO] Motor de captura detenido correctamente.")


if __name__ == "__main__":
    engine = VideoEngineThreaded(src=0, width=640, height=480, buffer_size=30).start()
    fps_counter = 0
    start_time = time.time()
    fps_display = "0 FPS"

    print("--- MOTOR DE CAPTURA EN EJECUCIÓN ---")
    print("Presiona 'q' para salir.")

    try:
        while True:
            frame = engine.get_latest_frame()
            if frame is None:
                continue

            fps_counter += 1
            if time.time() - start_time >= 1.0:
                fps_display = f"FPS: {fps_counter}"
                fps_counter = 0
                start_time = time.time()

            buffer_len = engine.get_buffer_size()
            info_text = f"{fps_display} | Buffer cargado: {buffer_len}/30 frames"
            cv2.putText(frame, info_text, (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            cv2.imshow("Test Motor - Miembro 1 (Yassir)", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        engine.stop()
        cv2.destroyAllWindows()