import cv2
import numpy as np

from Motor_Y_Captura.Motor_y_Captura_v2 import VideoEngineThreaded
from .silhouette_tracker import SilhouetteTracker


class SilhouetteTrailEffect:
    def __init__(
        self,
        trail_length=12,
        decay=0.78,
        silhouette_shadow=0.92,
        trail_shadow=0.0,
        trail_outline=0.75,
    ):
        """
        Efecto sombra a contraluz con estela fantasmal en los bordes en O(1),
        manteniendo intacto el fondo real de la cámara.
        """
        self.trail_length = trail_length
        self.decay = decay
        self.silhouette_shadow = silhouette_shadow
        self.trail_shadow = trail_shadow
        self.trail_outline = trail_outline
        self.acc_shadow = None
        self.acc_outline = None
        self._grad_kernel = np.ones((3, 3), np.uint8)
        self.tracker = SilhouetteTracker()

    def reset(self):
        """Reinicia el tracker y limpia el historial de estelas."""
        self.tracker.reset()
        self.acc_shadow = None
        self.acc_outline = None

    def apply(self, frame):
        # 1. Máscara suavizada de la silueta actual (0.0 a 1.0)
        foreground = self.tracker.process_frame(frame)
        current_alpha = foreground.astype(np.float32) * (1.0 / 255.0)

        # 2. Extraer el borde fino de la silueta actual para la estela etérea
        grad = cv2.morphologyEx(foreground, cv2.MORPH_GRADIENT, self._grad_kernel)
        grad = cv2.GaussianBlur(grad, (5, 5), 0).astype(np.float32) * (1.0 / 255.0)

        if self.acc_shadow is None or self.acc_shadow.shape != current_alpha.shape:
            self.acc_shadow = np.zeros_like(current_alpha)
            self.acc_outline = np.zeros_like(current_alpha)

        # 3. Decaimiento recursivo O(1) sin recorrer historial de N frames
        effective_decay = min(0.98, self.decay * (1.0 - 1.0 / max(2, self.trail_length * 2)))
        self.acc_shadow *= effective_decay
        self.acc_outline *= effective_decay

        ghost_shadow = self.acc_shadow * self.trail_shadow
        ghost_outline = self.acc_outline * self.trail_outline

        # Guardar fotograma actual en los acumuladores para el siguiente frame
        np.maximum(self.acc_shadow, current_alpha, out=self.acc_shadow)
        np.maximum(self.acc_outline, grad, out=self.acc_outline)

        # 4. Composición sobre el fondo real
        darkness = current_alpha * self.silhouette_shadow
        if self.trail_shadow > 0:
            np.maximum(darkness, ghost_shadow, out=darkness)
        np.clip(darkness, 0.0, 1.0, out=darkness)

        result = frame.astype(np.float32) * (1.0 - darkness[..., None])

        outline_mix = ghost_outline * 0.55
        ghost_tint = np.array([225.0, 230.0, 235.0], dtype=np.float32)
        result = result * (1.0 - outline_mix[..., None]) + ghost_tint * outline_mix[..., None]

        output_bgr = np.clip(result, 0, 255).astype(np.uint8)
        effect_mask = np.clip(np.maximum(darkness, ghost_outline), 0.0, 1.0)
        alpha = (effect_mask * 255.0).astype(np.uint8)

        return np.dstack((output_bgr, alpha))


def run_effect(engine):
    effect = SilhouetteTrailEffect()
    last_processed_frame = None
    processed = None

    cv2.namedWindow("Captura - Motor", cv2.WINDOW_NORMAL)
    cv2.namedWindow("Silueta con estela", cv2.WINDOW_NORMAL)
    print("[INFO] 's' sombra de la silueta | 'd' sombra del rastro | 'r' reiniciar | 'q' salir")

    try:
        while True:
            frames = engine.get_buffer_as_array()
            if frames:
                frame = frames[-1]
                if frame is not last_processed_frame:
                    processed = effect.apply(frame)
                    last_processed_frame = frame

                cv2.imshow("Captura - Motor", frame)
                if processed is not None:
                    cv2.imshow("Silueta con estela", processed[:, :, :3])

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                effect.reset()
                last_processed_frame = None
                processed = None
            if key == ord("s"):
                effect.silhouette_shadow = 0.0 if effect.silhouette_shadow > 0 else 0.92
                print(f"[INFO] Sombra de la silueta: {effect.silhouette_shadow}")
            if key == ord("d"):
                effect.trail_shadow = 0.0 if effect.trail_shadow > 0 else 0.35
                print(f"[INFO] Sombra del rastro: {effect.trail_shadow}")
    finally:
        cv2.destroyAllWindows()


def main():
    engine = VideoEngineThreaded(src=0, width=640, height=480, buffer_size=30).start()
    try:
        run_effect(engine)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()