from __future__ import annotations

import math
import sys
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import TYPE_CHECKING

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if TYPE_CHECKING:
    import cv2
    from PIL import Image, ImageDraw, ImageTk
    from Motor_Y_Captura.Motor_y_Captura_v2 import VideoEngineThreaded
    from combinador_efectos import EffectPipeline


_runtime_dependencies_loaded = False


def _load_runtime_dependencies():
    global cv2, Image, ImageDraw, ImageTk, VideoEngineThreaded, _runtime_dependencies_loaded
    if _runtime_dependencies_loaded:
        return

    import cv2
    from PIL import Image, ImageDraw, ImageTk
    from Motor_Y_Captura.Motor_y_Captura_v2 import VideoEngineThreaded

    _runtime_dependencies_loaded = True


class CameraChannel:
    """Encapsula una cámara física o IP/Wi-Fi, su motor multihilo y su propia cadena de efectos."""

    def __init__(self, channel_id: int, name: str, cam_index: int | str = 0):
        self.channel_id = channel_id
        self.name = name
        self.cam_index = cam_index
        self.engine: VideoEngineThreaded | None = None
        self.pipeline: EffectPipeline | None = None

        self.mirror_enabled = False
        self.opacities: dict[str, float] = {}
        self.last_frame_id = None
        self.current_frame = None

    def get_pipeline(self) -> EffectPipeline:
        if self.pipeline is None:
            from combinador_efectos import EffectPipeline
            self.pipeline = EffectPipeline()
        return self.pipeline

    def start(self):
        _load_runtime_dependencies()
        if self.engine is None:
            self.engine = VideoEngineThreaded(
                src=self.cam_index, width=640, height=480, buffer_size=30
            ).start()
            self.last_frame_id = None
            self.current_frame = None
            if self.pipeline is not None:
                self.pipeline.reset()

    def stop(self):
        if self.engine is not None:
            self.engine.stop()
            self.engine = None
        self.current_frame = None

    def is_running(self) -> bool:
        return self.engine is not None

    def apply_effects(self, frame):
        if self.pipeline is None or not self.pipeline.slots:
            out = frame
        else:
            out = self.pipeline.apply(frame)[:, :, :3]
        if self.mirror_enabled:
            out = cv2.flip(out, 1)
        return out


class FloatingOutputWindow:
    """Ventana flotante limpia sin bordes ni controles para proyección o captura externa."""

    def __init__(self, parent_root: tk.Tk, title: str = "SALIDA ESCENARIO"):
        self.win = tk.Toplevel(parent_root)
        self.win.title(title)
        self.win.configure(bg="#000000")
        self.win.geometry("1280x720+80+80")
        self.win.overrideredirect(True)

        self.is_fullscreen = False
        self._drag_x = 0
        self._drag_y = 0
        self._photo = None

        self.label = tk.Label(self.win, bg="#000000", bd=0, highlightthickness=0)
        self.label.pack(fill="both", expand=True)

        # Arrastrar ventana sin barra de título
        self.label.bind("<ButtonPress-1>", self._start_drag)
        self.label.bind("<B1-Motion>", self._do_drag)

        # Doble clic o F11 -> pantalla completa | ESC -> ventana flotante
        self.label.bind("<Double-Button-1>", self.toggle_fullscreen)
        self.win.bind("<F11>", self.toggle_fullscreen)
        self.win.bind("<Escape>", self.exit_fullscreen)

    def _start_drag(self, event):
        if not self.is_fullscreen:
            self._drag_x = event.x
            self._drag_y = event.y

    def _do_drag(self, event):
        if not self.is_fullscreen:
            x = self.win.winfo_x() + (event.x - self._drag_x)
            y = self.win.winfo_y() + (event.y - self._drag_y)
            self.win.geometry(f"+{x}+{y}")

    def toggle_fullscreen(self, _event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.win.overrideredirect(not self.is_fullscreen)
        self.win.attributes("-fullscreen", self.is_fullscreen)

    def exit_fullscreen(self, _event=None):
        if self.is_fullscreen:
            self.is_fullscreen = False
            self.win.attributes("-fullscreen", False)
            self.win.overrideredirect(True)

    def update_frame(self, frame_bgr):
        if not self.exists():
            return
        w = self.win.winfo_width()
        h = self.win.winfo_height()
        if w < 10 or h < 10:
            w, h = 1280, 720

        fh, fw = frame_bgr.shape[:2]
        scale = min(w / fw, h / fh)
        nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))

        resized = cv2.resize(frame_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        self._photo = ImageTk.PhotoImage(image=Image.fromarray(rgb))
        self.label.configure(image=self._photo)

    def exists(self) -> bool:
        try:
            return self.win is not None and self.win.winfo_exists()
        except tk.TclError:
            return False

    def close(self):
        if self.exists():
            self.win.destroy()


class VideoInterface:
    BACKGROUND = "#10131c"
    PANEL = "#191e2a"
    MUTED = "#929bad"
    ACCENT = "#7c6cff"
    CAMERA_LOADING_FRAMES = ("◐", "◓", "◑", "◒")

    EFFECT_ITEMS = [
        ("Estela", "estela"),
        ("Neón", "neon"),
        ("Triplicada", "triple"),
        ("Inversión", "inversion"),
        ("Calor", "calor"),
        ("Cómic", "comic"),
        ("Desfase Temporal", "desfase"),
        ("Chispas / Partículas", "particulas"),
        ("Retrato Bokeh", "bokeh"),
        ("Pixelado", "pixel"),
        ("Aura Energía", "aura"),
    ]

    def __init__(self, root):
        _load_runtime_dependencies()
        self.root = root
        self.root.title("VIDEO LAB · Multicámara")
        self.root.geometry("1240x880")
        self.root.minsize(1060, 820)
        self.root.configure(bg=self.BACKGROUND)

        # Gestión dinámica de X cámaras
        self.channels: dict[int, CameraChannel] = {}
        self.next_channel_id = 1
        self.editing_channel_id: int | None = None
        self.floating_window: FloatingOutputWindow | None = None
        self._camera_starting_channels: set[int] = set()
        self._camera_start_results: Queue[
            tuple[int, VideoEngineThreaded | None, Exception | None]
        ] = Queue()
        self._camera_start_lock = threading.Lock()
        self._camera_loading_frame = 0
        self._closing = False

        self.preview_image = None
        self.video_writer = None
        self.recording_fps = 30.0
        self._recording_started_at: float | None = None
        self._recording_frames_written = 0
        self._recording_path = ""

        self.key_to_label = {k: v for v, k in self.EFFECT_ITEMS if k is not None}

        # Variables de interfaz vinculadas al canal activo
        self.edit_channel_var = tk.StringVar()
        self.live_channel_var = tk.StringVar()
        self.selected_camera = tk.StringVar(value="0")
        self.mirror_enabled = tk.BooleanVar(value=False)
        self.target_zone = tk.StringVar(value="body")

        self.camera_status = tk.StringVar(value="Conectando con la cámara...")
        self.fps_text = tk.StringVar(value="-- FPS · -- × --")
        self.selected_effect_text = tk.StringVar(value="Selecciona un efecto para ver sus ajustes")
        self.recording_status = tk.StringVar(value="Grabación detenida")
        self.performance_text = tk.StringVar(value="Buffer: --/30")

        self.chain_vars: dict[str, tk.BooleanVar] = {}
        self.effect_opacities: dict[str, tk.DoubleVar] = {}
        self.selected_effect: str | None = None

        self._fps_frames = 0
        self._fps_started = 0.0
        self._display_fps = 0.0

        self._configure_style()
        self._build_layout()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        # Atajos 1-9 para cambiar qué cámara se proyecta en la ventana flotante
        # (solo si no estás escribiendo texto dentro de una caja de URL)
        for num in range(1, 10):
            self.root.bind(str(num), lambda e, idx=num - 1: self._on_number_key(e, idx))

        # Crear y arrancar Cámara 1 por defecto
        self._add_camera_channel(cam_index=0, auto_start=True)
        self.root.after(1, self._update_preview)

    def _on_number_key(self, event, idx: int):
        # Evitar cambiar de cámara si el usuario está escribiendo una IP con números
        if isinstance(event.widget, (ttk.Combobox, tk.Entry)):
            return
        self._switch_live_by_index(idx)

    def _configure_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Test.Horizontal.TScale",
            background=self.PANEL,
            troughcolor="#303747",
            sliderthickness=16,
        )

    def _build_layout(self):
        content = tk.Frame(self.root, bg=self.BACKGROUND)
        content.pack(fill="both", expand=True, padx=28, pady=(12, 20))
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        # --- PANEL IZQUIERDO: MONITOR DE CONTROL + SALIDA FLOTANTE ---
        preview_panel = tk.Frame(content, bg=self.PANEL, padx=16, pady=16)
        preview_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        preview_panel.rowconfigure(1, weight=1)
        preview_panel.columnconfigure(0, weight=1)

        preview_header = tk.Frame(preview_panel, bg=self.PANEL)
        preview_header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        tk.Label(preview_header, text="VISTA DE CONTROL", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 10, "bold")).pack(side="left")

        # Controles de Ventana Flotante en la cabecera del monitor
        floating_controls = tk.Frame(preview_header, bg=self.PANEL)
        floating_controls.pack(side="right")

        tk.Label(floating_controls, text="Flotante:", bg=self.PANEL, fg="#bcb4ff", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
        self.live_channel_selector = ttk.Combobox(
            floating_controls, textvariable=self.live_channel_var, state="readonly", width=18
        )
        self.live_channel_selector.pack(side="left", padx=(0, 8))
        self.live_channel_selector.bind("<<ComboboxSelected>>", self._on_live_channel_selected)

        self.floating_button = tk.Button(
            floating_controls,
            text="Proyectar Flotante",
            command=self._toggle_floating_window,
            bg=self.ACCENT,
            fg="white",
            activebackground="#6757eb",
            activeforeground="white",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            cursor="hand2",
        )
        self.floating_button.pack(side="left", padx=(0, 10))

        tk.Label(floating_controls, textvariable=self.fps_text, bg="#252b39", fg="#bcb4ff", padx=10, pady=5, font=("Segoe UI", 9, "bold")).pack(side="left")

        self.preview = tk.Label(preview_panel, text="Esperando señal de vídeo...", bg="#0b0e14", fg=self.MUTED, font=("Segoe UI", 12))
        self.preview.grid(row=1, column=0, sticky="nsew")
        self.record_indicator = tk.Label(
            self.preview,
            text="●",
            bg="#0b0e14",
            fg="#ff3b4e",
            font=("Segoe UI", 16, "bold"),
        )
        self.record_indicator.place(x=12, y=8)
        self.record_indicator.place_forget()

        # Barra de conmutación rápida de cámaras para la ventana flotante
        quick_switch_row = tk.Frame(preview_panel, bg=self.PANEL)
        quick_switch_row.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        tk.Label(quick_switch_row, text="En vivo (1-9):", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 8))
        self.quick_live_buttons = tk.Frame(quick_switch_row, bg=self.PANEL)
        self.quick_live_buttons.pack(side="left", fill="x", expand=True)

        status_row = tk.Frame(preview_panel, bg=self.PANEL)
        status_row.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.status_dot = tk.Label(status_row, text="●", bg=self.PANEL, fg="#e8b451", font=("Segoe UI", 10))
        self.status_dot.pack(side="left", padx=(0, 7))
        tk.Label(status_row, textvariable=self.camera_status, bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 9), anchor="w").pack(side="left", fill="x", expand=True)

        camera_info = tk.Frame(preview_panel, bg=self.PANEL)
        camera_info.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        camera_info.columnconfigure(0, weight=1)
        camera_info.columnconfigure(1, weight=1)
        tk.Label(
            camera_info,
            textvariable=self.recording_status,
            bg=self.PANEL,
            fg="#ee6b72",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            wraplength=320,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        tk.Label(
            camera_info,
            textvariable=self.performance_text,
            bg=self.PANEL,
            fg=self.MUTED,
            font=("Segoe UI", 8),
            anchor="e",
        ).grid(row=0, column=1, sticky="e")
        self.effect_note = tk.Label(
            camera_info,
            text="Modo original · señal sin filtros",
            bg=self.PANEL,
            fg="#bcb4ff",
            font=("Segoe UI", 8),
            wraplength=620,
            justify="left",
            anchor="w",
        )
        self.effect_note.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))

        self._create_action_icons()
        action_buttons = tk.Frame(preview_panel, bg=self.PANEL)
        action_buttons.grid(row=5, column=0, pady=(12, 0))
        button_style = {
            "width": 52,
            "height": 52,
            "bg": "#303747",
            "activebackground": "#41495b",
            "relief": "flat",
            "bd": 0,
            "padx": 0,
            "pady": 0,
            "cursor": "hand2",
        }
        self.camera_button = tk.Button(
            action_buttons,
            image=self._camera_stop_icon,
            command=self._toggle_camera,
            **button_style,
        )
        self.camera_button.pack(side="left", padx=7)
        self.record_button = tk.Button(
            action_buttons,
            image=self._record_icon,
            command=self._toggle_recording,
            **button_style,
        )
        self.record_button.pack(side="left", padx=7)
        self.capture_button = tk.Button(
            action_buttons,
            image=self._snapshot_icon,
            command=self._save_snapshot,
            **button_style,
        )
        self.capture_button.pack(side="left", padx=7)
        tk.Checkbutton(
            action_buttons,
            text="Espejo horizontal",
            variable=self.mirror_enabled,
            command=self._on_mirror_toggled,
            bg=self.PANEL,
            fg="#e5e8f0",
            activebackground=self.PANEL,
            activeforeground="white",
            selectcolor="#303747",
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="left", padx=(16, 0))

        # --- PANEL DERECHO: GESTIÓN DE X CÁMARAS Y EFECTOS POR CANAL ---
        controls = tk.Frame(content, bg=self.PANEL, width=330, padx=18, pady=16)
        controls.grid(row=0, column=1, sticky="nsew")
        controls.grid_propagate(False)

        controls_view = tk.Frame(controls, bg=self.PANEL)
        controls_view.pack(fill="both", expand=True)
        controls_view.grid_rowconfigure(0, weight=1)
        controls_view.grid_columnconfigure(0, weight=1)
        self.controls_canvas = tk.Canvas(controls_view, bg=self.PANEL, highlightthickness=0)
        self.controls_canvas.grid(row=0, column=0, sticky="nsew")
        self.controls_scrollbar = ttk.Scrollbar(
            controls_view,
            orient="vertical",
            command=self.controls_canvas.yview,
        )
        self.controls_scrollbar.grid(row=0, column=1, sticky="ns")
        controls_view.grid_columnconfigure(1, minsize=self.controls_scrollbar.winfo_reqwidth())
        self.controls_canvas.configure(yscrollcommand=self._update_controls_scrollbar)
        self.controls_body = tk.Frame(self.controls_canvas, bg=self.PANEL)
        controls_window = self.controls_canvas.create_window((0, 0), window=self.controls_body, anchor="nw")
        self.controls_body.bind(
            "<Configure>",
            lambda _event: self.controls_canvas.configure(scrollregion=self.controls_canvas.bbox("all")),
        )
        self.controls_canvas.bind(
            "<Configure>",
            lambda event: self.controls_canvas.itemconfigure(controls_window, width=event.width),
        )
        self.controls_canvas.bind(
            "<MouseWheel>",
            lambda event: self.controls_canvas.yview_scroll(int(-event.delta / 120), "units"),
        )

        body = self.controls_body

        # Bloque Multicámara (Añadir / Quitar / Seleccionar Canal / Índice USB o URL Wi-Fi)
        cam_header = tk.Frame(body, bg=self.PANEL)
        cam_header.pack(fill="x", pady=(6, 4))
        tk.Label(cam_header, text="CANALES DE CÁMARA", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Button(
            cam_header, text="- Quitar", command=self._remove_current_channel,
            bg="#303747", fg="#ee6b72", relief="flat", font=("Segoe UI", 8, "bold"), padx=6, pady=2, cursor="hand2"
        ).pack(side="right", padx=(4, 0))
        tk.Button(
            cam_header, text="+ Añadir", command=lambda: self._add_camera_channel(auto_start=True),
            bg=self.ACCENT, fg="white", relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=2, cursor="hand2"
        ).pack(side="right")

        self.edit_channel_selector = ttk.Combobox(body, textvariable=self.edit_channel_var, state="readonly")
        self.edit_channel_selector.pack(fill="x", pady=(0, 6))
        self.edit_channel_selector.bind("<<ComboboxSelected>>", self._on_edit_channel_selected)

        usb_row = tk.Frame(body, bg=self.PANEL)
        usb_row.pack(fill="x", pady=(0, 10))
        tk.Label(usb_row, text="Origen (USB o IP):", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.camera_selector = ttk.Combobox(
            usb_row, textvariable=self.selected_camera, values=tuple(str(i) for i in range(8)), state="normal", width=18
        )
        self.camera_selector.pack(side="right")
        self.camera_selector.bind("<<ComboboxSelected>>", self._change_camera)
        self.camera_selector.bind("<Return>", self._change_camera)

        # Lista de efectos
        effects_frame = tk.Frame(body, bg=self.PANEL)
        effects_frame.pack(fill="x", pady=(2, 6))
        tk.Label(effects_frame, text="EFECTOS DEL CANAL", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 3))
        tk.Label(effects_frame, text="Marca para activar · pulsa el nombre para ajustar", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 7)).pack(anchor="w", pady=(0, 3))
        effect_grid = tk.Frame(effects_frame, bg=self.PANEL)
        effect_grid.pack(fill="x")
        effect_grid.columnconfigure(0, weight=1)
        effect_grid.columnconfigure(1, weight=1)

        combinable_items = [(lbl, key) for lbl, key in self.EFFECT_ITEMS if key not in (None, "pipeline")]
        for idx, (label, key) in enumerate(combinable_items):
            var = tk.BooleanVar(value=False)
            self.chain_vars[key] = var
            self.effect_opacities[key] = tk.DoubleVar(value=100)
            row = tk.Frame(effect_grid, bg=self.PANEL)
            row.grid(row=idx // 2, column=idx % 2, sticky="ew")
            check = tk.Checkbutton(
                row, variable=var, command=lambda k=key: self._toggle_pipeline_effect(k),
                bg=self.PANEL, fg="#e5e8f0", activebackground=self.PANEL, activeforeground="white",
                selectcolor="#303747", padx=0
            )
            check.pack(side="left")
            tk.Button(
                row, text=label, command=lambda k=key: self._select_effect(k),
                bg=self.PANEL, fg="#e5e8f0", activebackground="#303747", activeforeground="white",
                relief="flat", font=("Segoe UI", 8), anchor="w", padx=0, cursor="hand2"
            ).pack(side="left", fill="x", expand=True)

        tk.Label(body, text="ORDEN DE LA CADENA", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 3))
        self.chain_list = tk.Listbox(
            body, height=4, bg="#222837", fg="#e5e8f0", selectbackground=self.ACCENT,
            selectforeground="white", highlightthickness=0, borderwidth=0, font=("Segoe UI", 9)
        )
        self.chain_list.pack(fill="x")
        self.chain_list.bind("<<ListboxSelect>>", self._on_chain_select)
        order_buttons = tk.Frame(body, bg=self.PANEL)
        order_buttons.pack(fill="x", pady=(3, 5))
        tk.Button(order_buttons, text="Subir", command=lambda: self._move_selected_effect(-1), bg="#303747", fg="white", relief="flat", font=("Segoe UI", 8), pady=3).pack(side="left", expand=True, fill="x", padx=(0, 2))
        tk.Button(order_buttons, text="Bajar", command=lambda: self._move_selected_effect(1), bg="#303747", fg="white", relief="flat", font=("Segoe UI", 8), pady=3).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(order_buttons, text="Vaciar", command=self._clear_pipeline, bg="#303747", fg="white", relief="flat", font=("Segoe UI", 8), pady=3).pack(side="left", expand=True, fill="x", padx=(2, 0))

        tk.Label(body, text="AJUSTES DEL EFECTO", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(3, 2))
        self.settings_title = tk.Label(body, textvariable=self.selected_effect_text, bg=self.PANEL, fg="#bcb4ff", font=("Segoe UI", 8, "bold"), anchor="w")
        self.settings_title.pack(fill="x", pady=(0, 2))
        self.settings_frame = tk.Frame(body, bg=self.PANEL)
        self.settings_frame.pack(fill="x")
        self._show_effect_settings(None)

    def _update_controls_scrollbar(self, first: str, last: str):
        self.controls_scrollbar.set(first, last)
        if float(first) <= 0.0 and float(last) >= 1.0:
            if self.controls_scrollbar.winfo_manager() == "grid":
                self.controls_scrollbar.grid_remove()
        elif self.controls_scrollbar.winfo_manager() != "grid":
            self.controls_scrollbar.grid()

    def _create_action_icons(self):
        record_icon = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(record_icon).ellipse((4, 4, 28, 28), fill="#ff3b4e")
        self._record_icon = ImageTk.PhotoImage(record_icon)

        stop_icon = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(stop_icon).rectangle((8, 8, 24, 24), fill="#ffffff")
        self._stop_icon = ImageTk.PhotoImage(stop_icon)

        camera_icon = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        camera_draw = ImageDraw.Draw(camera_icon)
        camera_draw.rounded_rectangle((3, 8, 22, 24), radius=3, fill="#e5e8f0")
        camera_draw.polygon(((22, 12), (30, 8), (30, 24), (22, 20)), fill="#e5e8f0")
        camera_draw.ellipse((8, 11, 20, 23), fill="#303747")
        camera_draw.ellipse((11, 14, 17, 20), fill=self.ACCENT)

        camera_stop_icon = camera_icon.copy()
        ImageDraw.Draw(camera_stop_icon).rectangle((21, 21, 30, 30), fill="#ff3b4e")
        self._camera_stop_icon = ImageTk.PhotoImage(camera_stop_icon)

        camera_start_icon = camera_icon.copy()
        ImageDraw.Draw(camera_start_icon).polygon(
            ((22, 21), (30, 25), (22, 30)),
            fill="#61d095",
        )
        self._camera_start_icon = ImageTk.PhotoImage(camera_start_icon)

        snapshot_icon = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        snapshot_draw = ImageDraw.Draw(snapshot_icon)
        snapshot_draw.rounded_rectangle((3, 4, 29, 28), radius=3, outline="#e5e8f0", width=2)
        snapshot_draw.ellipse((8, 8, 13, 13), fill="#bcb4ff")
        snapshot_draw.polygon(((5, 25), (13, 15), (18, 20), (22, 16), (28, 25)), fill="#7c6cff")
        self._snapshot_icon = ImageTk.PhotoImage(snapshot_icon)

    # -------------------------------------------------------------------------
    # GESTIÓN DE CANALES (X CÁMARAS)
    # -------------------------------------------------------------------------
    def _current_channel(self) -> CameraChannel | None:
        if self.editing_channel_id is None:
            return None
        return self.channels.get(self.editing_channel_id)

    def _parse_camera_source(self, raw: str) -> int | str:
        val = str(raw).strip()
        return int(val) if val.isdigit() else val

    def _channel_label(self, ch: CameraChannel) -> str:
        src_text = f"USB {ch.cam_index}" if isinstance(ch.cam_index, int) else "Wi-Fi"
        return f"#{ch.channel_id} · {ch.name} ({src_text})"

    def _parse_channel_id(self, label: str) -> int | None:
        if not label or not label.startswith("#"):
            return None
        try:
            return int(label.split("·")[0].replace("#", "").strip())
        except ValueError:
            return None

    def _get_live_channel_id(self) -> int | None:
        return self._parse_channel_id(self.live_channel_var.get())

    def _add_camera_channel(self, cam_index: int | str | None = None, auto_start: bool = True):
        cid = self.next_channel_id
        self.next_channel_id += 1

        if cam_index is None:
            used_indices = {ch.cam_index for ch in self.channels.values() if isinstance(ch.cam_index, int)}
            cam_index = next((i for i in range(8) if i not in used_indices), 0)

        ch = CameraChannel(channel_id=cid, name=f"Cámara {cid}", cam_index=cam_index)
        for _lbl, key in self.EFFECT_ITEMS:
            if key not in (None, "pipeline"):
                ch.opacities[key] = 100.0

        self.channels[cid] = ch
        self._refresh_channel_selectors()

        if len(self.channels) == 1:
            self.live_channel_var.set(self._channel_label(ch))

        self._select_editing_channel(cid)
        if auto_start:
            self._start_camera()

    def _remove_current_channel(self):
        if len(self.channels) <= 1:
            messagebox.showinfo("Multicámara", "Debe mantenerse al menos 1 canal de cámara.")
            return

        cid = self.editing_channel_id
        if cid is None:
            return
        self._stop_recording()
        self._camera_starting_channels.discard(cid)
        ch = self.channels.pop(cid, None)
        if ch is not None:
            ch.stop()

        first_id = next(iter(self.channels))
        self._refresh_channel_selectors()
        if self._get_live_channel_id() is None:
            self.live_channel_var.set(self._channel_label(self.channels[first_id]))
        self._select_editing_channel(first_id)

    def _refresh_channel_selectors(self):
        labels = [self._channel_label(ch) for ch in self.channels.values()]
        self.edit_channel_selector["values"] = labels
        self.live_channel_selector["values"] = labels

        for w in self.quick_live_buttons.winfo_children():
            w.destroy()

        live_id = self._get_live_channel_id()
        for idx, ch in enumerate(self.channels.values(), start=1):
            is_live = ch.channel_id == live_id
            btn = tk.Button(
                self.quick_live_buttons,
                text=f"[{idx}] {ch.name}",
                command=lambda c_id=ch.channel_id: self._set_live_channel(c_id),
                bg=self.ACCENT if is_live else "#252b39",
                fg="white" if is_live else "#e5e8f0",
                activebackground="#6757eb",
                activeforeground="white",
                relief="flat",
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=2,
                cursor="hand2",
            )
            btn.pack(side="left", padx=(0, 5))

    def _select_editing_channel(self, cid: int):
        ch = self.channels.get(cid)
        if ch is None:
            return

        self.editing_channel_id = cid
        self.edit_channel_var.set(self._channel_label(ch))
        self.selected_camera.set(str(ch.cam_index))
        self.mirror_enabled.set(ch.mirror_enabled)

        # Restaurar opacidades y estado de la cadena de este canal en la UI
        for key, var in self.effect_opacities.items():
            var.set(ch.opacities.get(key, 100.0))

        self._refresh_chain()
        self._show_effect_settings(None)

        if cid in self._camera_starting_channels:
            symbol = self.CAMERA_LOADING_FRAMES[self._camera_loading_frame]
            self.preview.configure(
                image="",
                text=f"{ch.name} · Cargando cámara... {symbol}",
                fg="#bcb4ff",
            )
            self.camera_status.set(f"{ch.name} · Conectando con la cámara...")
            self.status_dot.configure(fg="#e8b451")
            self.camera_button.configure(state=tk.DISABLED)
            self.camera_selector.configure(state=tk.DISABLED)
        elif ch.is_running():
            self.camera_status.set(f"{ch.name} ({ch.cam_index}) · captura en tiempo real")
            self.status_dot.configure(fg="#61d095")
            self.camera_button.configure(state=tk.NORMAL, image=self._camera_stop_icon)
            self.camera_selector.configure(state="normal")
        else:
            self.preview.configure(image="", text=f"{ch.name} detenida", fg=self.MUTED)
            self.preview_image = None
            self.camera_status.set(f"{ch.name} detenida")
            self.status_dot.configure(fg="#929bad")
            self.fps_text.set("-- FPS · -- × --")
            self.performance_text.set("Buffer: --/30")
            self.camera_button.configure(state=tk.NORMAL, image=self._camera_start_icon)
            self.camera_selector.configure(state="normal")

        self._fps_frames = 0
        self._fps_started = 0.0

    def _on_edit_channel_selected(self, _event=None):
        cid = self._parse_channel_id(self.edit_channel_var.get())
        if cid is not None:
            self._select_editing_channel(cid)

    def _set_live_channel(self, cid: int):
        ch = self.channels.get(cid)
        if ch is not None:
            self.live_channel_var.set(self._channel_label(ch))
            self._refresh_channel_selectors()

    def _on_live_channel_selected(self, _event=None):
        self._refresh_channel_selectors()

    def _switch_live_by_index(self, idx: int):
        ch_list = list(self.channels.values())
        if 0 <= idx < len(ch_list):
            self._set_live_channel(ch_list[idx].channel_id)

    def _on_mirror_toggled(self):
        ch = self._current_channel()
        if ch is not None:
            ch.mirror_enabled = bool(self.mirror_enabled.get())

    # -------------------------------------------------------------------------
    # VENTANA FLOTANTE LIMPIA (SIN INTERFAZ)
    # -------------------------------------------------------------------------
    def _toggle_floating_window(self):
        if self.floating_window is not None and self.floating_window.exists():
            self.floating_window.close()
            self.floating_window = None
            self.floating_button.configure(text="Proyectar Flotante", bg=self.ACCENT)
            ch = self._current_channel()
            if ch is not None:
                if ch.channel_id in self._camera_starting_channels:
                    status = f"{ch.name} · Conectando con la cámara..."
                elif ch.is_running():
                    status = f"{ch.name} ({ch.cam_index}) · captura en tiempo real"
                else:
                    status = f"{ch.name} detenida"
                self.camera_status.set(status)
        else:
            self.floating_window = FloatingOutputWindow(self.root, title="VIDEO LAB · SALIDA FLOTANTE")
            self.floating_button.configure(text="Cerrar Flotante", bg="#e8873a")
            self.camera_status.set("Flotante activa (Arrastra para mover · Doble clic / F11 pantalla completa)")

    # -------------------------------------------------------------------------
    # EFECTOS POR CANAL
    # -------------------------------------------------------------------------
    def _get_pipeline(self) -> EffectPipeline:
        ch = self._current_channel()
        assert ch is not None
        return ch.get_pipeline()

    def _show_effect_settings(self, key: str | None):
        for child in self.settings_frame.winfo_children():
            child.destroy()

        self.selected_effect = key
        if key is None:
            self.selected_effect_text.set("Selecciona un efecto para ver sus ajustes")
            return

        label = self.key_to_label[key]
        self.selected_effect_text.set(label)
        try:
            effect = self._get_pipeline().get(key)
        except Exception as error:
            self.selected_effect_text.set(f"No se pudo cargar {label}")
            messagebox.showerror("Error al cargar efecto", str(error))
            return

        tk.Label(self.settings_frame, text="MEZCLA DEL EFECTO", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(2, 0))
        opacity_text = tk.StringVar(value=f"{self.effect_opacities[key].get():.0f} %")
        opacity_scale = ttk.Scale(
            self.settings_frame, from_=0, to=100, variable=self.effect_opacities[key],
            style="Test.Horizontal.TScale",
            command=lambda value, k=key, text=opacity_text: self._update_opacity(k, value, text),
        )
        opacity_scale.pack(fill="x")
        tk.Label(self.settings_frame, textvariable=opacity_text, bg=self.PANEL, fg="#bcb4ff", font=("Segoe UI", 8, "bold")).pack(anchor="e")

        if key == "triple":
            self._add_effect_slider("Separación de clones", "offset_x", 0, 300, "px", integer=True)
            self._add_effect_slider("Persistencia", "decay", 0.3, 0.95, "", integer=False)
        elif key in ("pixel", "inversion"):
            self.target_zone.set(effect.mode)
            tk.Label(self.settings_frame, text="ZONA DE APLICACIÓN", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(4, 2))
            zone_buttons = tk.Frame(self.settings_frame, bg=self.PANEL)
            zone_buttons.pack(fill="x")
            for zone_label, zone in (("Cuerpo", "body"), ("Fondo", "background")):
                tk.Radiobutton(
                    zone_buttons, text=zone_label, value=zone, variable=self.target_zone,
                    command=lambda value=zone: self._set_effect_attribute("mode", value),
                    indicatoron=False, padx=8, pady=4, bg="#222837", fg="#e5e8f0",
                    selectcolor=self.ACCENT, activebackground="#30374a",
                    activeforeground="white", font=("Segoe UI", 8), relief="flat",
                ).pack(side="left", expand=True, fill="x", padx=2)
            if key == "pixel":
                self._add_effect_slider("Tamaño del píxel", "pixel_size", 2, 40, "px", integer=True)
            else:
                self._add_effect_slider("Grosor del contorno", "line_thickness", 0, 12, "px", integer=True)
        elif key == "estela":
            self._add_effect_slider("Longitud de estela", "trail_length", 2, 40, "frames", integer=True)
            self._add_effect_slider("Desvanecimiento", "decay", 0.3, 0.98, "", integer=False)
            self._add_effect_slider("Sombra silueta", "silhouette_shadow", 0.0, 1.0, "", integer=False)
            self._add_effect_slider("Sombra rastro", "trail_shadow", 0.0, 1.0, "", integer=False)
        elif key == "neon":
            self._add_effect_slider("Grosor del neón", "line_thickness", 1, 12, "px", integer=True)
            self._add_effect_slider("Relleno", "fill_strength", 0, 0.4, "", integer=False)
        elif key == "calor":
            self._add_effect_slider("Suavizado térmico", "thermal_blur", 1, 31, "px", integer=True)
            self._add_effect_slider("Grosor del contorno", "line_thickness", 0, 12, "px", integer=True)
        elif key == "comic":
            self._add_effect_slider("Niveles de color", "color_levels", 2, 16, "", integer=True)
            self._add_effect_slider("Grosor de línea", "line_thickness", 0, 12, "px", integer=True)
            self._add_effect_slider("Brillo del fondo", "dim_bg", 0.2, 1.0, "", integer=False)
        elif key == "desfase":
            self._add_effect_slider("Retraso", "delay_frames", 1, 60, "frames", integer=True)
            self._add_effect_slider("Grosor del contorno", "line_thickness", 0, 12, "px", integer=True)
        elif key == "particulas":
            self._add_effect_slider("Partículas por movimiento", "spawn_rate", 1, 150, "", integer=True)
            self._add_effect_slider("Máximo en pantalla", "max_particles", 50, 1500, "", integer=True)
            color_row = tk.Frame(self.settings_frame, bg=self.PANEL)
            color_row.pack(fill="x", pady=(4, 0))
            tk.Label(color_row, text="Color de partículas", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 8)).pack(side="left")
            color = tuple(int(channel) for channel in effect.particle_color)
            color_hex = "#{:02x}{:02x}{:02x}".format(*reversed(color))
            self.particle_color_button = tk.Button(
                color_row, text="Elegir", command=self._choose_particle_color,
                bg=color_hex, fg="white", relief="flat", font=("Segoe UI", 8), padx=8,
            )
            self.particle_color_button.pack(side="right")
        elif key == "bokeh":
            self._add_effect_slider("Desenfoque del fondo", "blur_strength", 3, 65, "px", integer=True)
        elif key == "aura":
            self._add_effect_slider("Tamaño del aura", "aura_size", 3, 61, "px", integer=True)

    def _add_effect_slider(self, label: str, attribute: str, minimum: int, maximum: int, unit: str, integer: bool = False):
        effect = self._get_pipeline().get(self.selected_effect)
        value = getattr(effect, attribute)
        initial = int(value) if integer else float(value)
        value_text = tk.StringVar()

        def display(current):
            formatted = f"{current:.0f}" if integer else f"{current:.2f}"
            value_text.set(f"{formatted} {unit}".rstrip())

        display(initial)
        tk.Label(self.settings_frame, text=label, bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(4, 0))
        ttk.Scale(
            self.settings_frame, from_=minimum, to=maximum, value=initial,
            style="Test.Horizontal.TScale",
            command=lambda raw: self._update_effect_slider(attribute, raw, integer, display),
        ).pack(fill="x")
        tk.Label(self.settings_frame, textvariable=value_text, bg=self.PANEL, fg="#bcb4ff", font=("Segoe UI", 8)).pack(anchor="e")

    def _update_effect_slider(self, attribute: str, raw_value: str, integer: bool, display):
        value = int(round(float(raw_value))) if integer else float(raw_value)
        if attribute in ("thermal_blur", "edge_block_size") and value % 2 == 0:
            value += 1
        self._set_effect_attribute(attribute, value)
        display(value)

    def _set_effect_attribute(self, attribute: str, value):
        if self.selected_effect is None:
            return
        effect = self._get_pipeline().get(self.selected_effect)
        setattr(effect, attribute, value)
        if attribute == "trail_length":
            effect.trail_length = max(2, int(value))
        elif attribute == "delay_frames":
            effect.delay_frames = max(1, int(value))
            effect.history = deque(effect.history, maxlen=effect.delay_frames + 1)
        elif attribute == "max_particles" and len(effect.particles) > value:
            effect.particles = effect.particles[-value:]

    def _choose_particle_color(self):
        if self.selected_effect != "particulas":
            return
        effect = self._get_pipeline().get("particulas")
        current = tuple(int(channel) for channel in reversed(effect.particle_color))
        selected = colorchooser.askcolor(color="#{:02x}{:02x}{:02x}".format(*current), parent=self.root)[0]
        if selected is None:
            return
        rgb = tuple(int(channel) for channel in selected)
        effect.particle_color = tuple(reversed(rgb))
        self.particle_color_button.configure(bg="#{:02x}{:02x}{:02x}".format(*rgb))

    def _update_opacity(self, key: str, value: str, text: tk.StringVar):
        opacity = float(value)
        text.set(f"{opacity:.0f} %")
        ch = self._current_channel()
        if ch is not None:
            ch.opacities[key] = opacity
            if ch.pipeline is not None and key in ch.pipeline.chain:
                ch.pipeline.set_opacity(key, opacity / 100.0)

    def _toggle_pipeline_effect(self, key: str):
        ch = self._current_channel()
        if ch is None:
            return
        try:
            pipe = ch.get_pipeline()
            if pipe.toggle(key):
                pipe.set_opacity(key, self.effect_opacities[key].get() / 100.0)
                self._show_effect_settings(key)
            elif self.selected_effect == key:
                self._show_effect_settings(key)
            self._refresh_chain(key)
        except Exception as error:
            self.chain_vars[key].set(key in (ch.pipeline.chain if ch.pipeline else []))
            messagebox.showerror("Error en combinador", f"No se pudo activar '{key}': {error}")

    def _select_effect(self, key: str):
        ch = self._current_channel()
        self._show_effect_settings(key)
        if ch and ch.pipeline and key in ch.pipeline.chain:
            self._select_chain_row(key)

    def _on_chain_select(self, _event=None):
        ch = self._current_channel()
        selection = self.chain_list.curselection()
        if selection and ch and ch.pipeline is not None:
            self._show_effect_settings(ch.pipeline.chain[selection[0]])

    def _select_chain_row(self, key: str):
        ch = self._current_channel()
        if ch is None or ch.pipeline is None or key not in ch.pipeline.chain:
            return
        index = ch.pipeline.chain.index(key)
        self.chain_list.selection_clear(0, tk.END)
        self.chain_list.selection_set(index)
        self.chain_list.activate(index)

    def _refresh_chain(self, selected_key: str | None = None):
        ch = self._current_channel()
        self.chain_list.delete(0, tk.END)
        chain = ch.pipeline.chain if (ch and ch.pipeline is not None) else []
        for key in chain:
            self.chain_list.insert(tk.END, self.key_to_label[key])
        for key, variable in self.chain_vars.items():
            variable.set(key in chain)
        if selected_key in chain:
            self._select_chain_row(selected_key)
        self.effect_note.configure(
            text=f"{ch.name} · Cadena: {ch.pipeline.describe()}" if (ch and chain) else f"{ch.name if ch else ''} · Modo original (sin filtros)"
        )

    def _move_selected_effect(self, direction: int):
        ch = self._current_channel()
        selection = self.chain_list.curselection()
        if not selection or ch is None or ch.pipeline is None:
            return
        old_index = selection[0]
        new_index = old_index + direction
        if not 0 <= new_index < len(ch.pipeline.chain):
            return
        key = ch.pipeline.chain[old_index]
        ch.pipeline.move(key, new_index)
        self._refresh_chain(key)

    def _clear_pipeline(self):
        ch = self._current_channel()
        if ch is not None and ch.pipeline is not None:
            ch.pipeline.clear()
        self._refresh_chain()

    # -------------------------------------------------------------------------
    # CONTROL DE CÁMARA, GRABACIÓN Y CAPTURA
    # -------------------------------------------------------------------------
    def _start_camera(self):
        ch = self._current_channel()
        if ch is None or ch.channel_id in self._camera_starting_channels or self._closing:
            return

        try:
            source = self._parse_camera_source(self.selected_camera.get())
            ch.cam_index = source
            ch.current_frame = None
            ch.last_frame_id = None
            if ch.pipeline is not None:
                ch.pipeline.reset()

            self._camera_starting_channels.add(ch.channel_id)
            self._camera_loading_frame = 0
            self.preview_image = None
            self.preview.configure(
                image="",
                text=f"{ch.name} · Cargando cámara... {self.CAMERA_LOADING_FRAMES[0]}",
                fg="#bcb4ff",
            )
            self.camera_status.set(f"{ch.name} · Conectando con la cámara...")
            self.status_dot.configure(fg="#e8b451")
            self.camera_button.configure(state=tk.DISABLED)
            self.camera_selector.configure(state=tk.DISABLED)

            threading.Thread(
                target=self._open_camera,
                args=(ch.channel_id, source),
                daemon=True,
            ).start()
        except Exception as error:
            self._handle_camera_start_failure(ch, error)

    def _open_camera(self, channel_id: int, source: int | str):
        engine = None
        try:
            engine = VideoEngineThreaded(
                src=source, width=640, height=480, buffer_size=30
            ).start()
            result = (channel_id, engine, None)
        except Exception as error:
            result = (channel_id, None, error)

        with self._camera_start_lock:
            if self._closing:
                engine_to_stop = engine
            else:
                self._camera_start_results.put(result)
                engine_to_stop = None

        if engine_to_stop is not None:
            engine_to_stop.stop()

    def _finish_camera_starts(self):
        while True:
            try:
                channel_id, engine, error = self._camera_start_results.get_nowait()
            except Empty:
                return

            ch = self.channels.get(channel_id)
            if ch is None:
                self._camera_starting_channels.discard(channel_id)
                if engine is not None:
                    engine.stop()
                continue

            if error is not None or engine is None:
                self._handle_camera_start_failure(
                    ch,
                    error or RuntimeError("No se pudo iniciar la cámara."),
                )
                continue

            ch.engine = engine
            ch.last_frame_id = None
            ch.current_frame = None
            if ch.pipeline is not None:
                ch.pipeline.reset()

    def _handle_camera_start_failure(self, ch: CameraChannel, error: Exception):
        self._camera_starting_channels.discard(ch.channel_id)
        self.camera_status.set(f"Error de cámara ({ch.name}): {error}")
        self.status_dot.configure(fg="#ee6b72")
        if self.editing_channel_id == ch.channel_id:
            self.camera_button.configure(state=tk.NORMAL, image=self._camera_start_icon)
            self.camera_selector.configure(state="normal")
            self.preview.configure(
                image="",
                text=f"No se pudo iniciar {ch.name}",
                fg="#ee6b72",
            )

        self._fps_frames = 0
        self._fps_started = 0.0

    def _stop_camera(self):
        self._stop_recording()
        ch = self._current_channel()
        if ch is not None:
            ch.stop()
        self.preview.configure(image="", text="Cámara detenida", fg=self.MUTED)
        self.preview_image = None
        self.camera_status.set("Cámara detenida")
        self.status_dot.configure(fg="#929bad")
        self.fps_text.set("-- FPS · -- × --")
        self.performance_text.set("Buffer: --/30")
        self.camera_button.configure(state=tk.NORMAL, image=self._camera_start_icon)
        self.camera_selector.configure(state="normal")

    def _toggle_camera(self):
        ch = self._current_channel()
        if ch is None or not ch.is_running():
            self._start_camera()
        else:
            self._stop_camera()

    def _change_camera(self, _event=None):
        ch = self._current_channel()
        if ch is None:
            return
        if ch.is_running():
            self._stop_camera()
        ch.cam_index = self._parse_camera_source(self.selected_camera.get())
        self._refresh_channel_selectors()
        self.edit_channel_var.set(self._channel_label(ch))
        if self._get_live_channel_id() == ch.channel_id:
            self.live_channel_var.set(self._channel_label(ch))
        self._start_camera()

    def _save_snapshot(self):
        ch = self._current_channel()
        if ch is None or ch.current_frame is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".jpg", filetypes=(("Imagen JPEG", "*.jpg"), ("Imagen PNG", "*.png")))
        if path and cv2.imwrite(path, ch.current_frame):
            self.camera_status.set(f"Captura guardada: {Path(path).name}")

    def _toggle_recording(self):
        if self.video_writer is not None:
            self._stop_recording()
            return
        ch = self._current_channel()
        if ch is None or ch.current_frame is None:
            return

        output_dir = PROJECT_ROOT / "Grabaciones"
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            messagebox.showerror("Error de grabación", f"No se pudo crear la carpeta de grabaciones: {error}")
            return

        filename = f"grabacion_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.mp4"
        path = output_dir / filename
        h, w = ch.current_frame.shape[:2]
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), self.recording_fps, (w, h))
        if writer.isOpened():
            self.video_writer = writer
            self._recording_path = path
            self._recording_started_at = time.perf_counter()
            self._recording_frames_written = 0
            self.recording_status.set(f"● Grabando ({ch.name})")
            self._set_recording_ui(True)
            self._write_recording_frame(ch.current_frame)
        else:
            writer.release()
            messagebox.showerror("Error de grabación", "No se pudo crear el archivo de vídeo.")

    def _stop_recording(self):
        if self.video_writer is not None:
            self.video_writer.release()
            self.video_writer = None
            self._recording_started_at = None
            self._recording_frames_written = 0
            self.recording_status.set(f"Grabada: {Path(self._recording_path).name}")
            self._set_recording_ui(False)

    def _set_recording_ui(self, is_recording: bool):
        if is_recording:
            self.record_button.configure(image=self._stop_icon, bg="#7f3039")
            self.record_indicator.place(x=12, y=8)
        else:
            self.record_button.configure(image=self._record_icon, bg="#303747")
            self.record_indicator.place_forget()

    def _write_recording_frame(self, frame):
        if self.video_writer is None or frame is None or self._recording_started_at is None:
            return

        elapsed = max(0.0, time.perf_counter() - self._recording_started_at)
        target_frames = max(1, math.ceil(elapsed * self.recording_fps - 1e-9))
        frames_due = target_frames - self._recording_frames_written
        for _ in range(frames_due):
            self.video_writer.write(frame)
        self._recording_frames_written = target_frames

    # -------------------------------------------------------------------------
    # BUCLE DE ACTUALIZACIÓN MULTICÁMARA
    # -------------------------------------------------------------------------
    def _update_preview(self):
        t0 = time.perf_counter()
        self._finish_camera_starts()
        edit_id = self.editing_channel_id
        live_id = self._get_live_channel_id()
        floating_active = self.floating_window is not None and self.floating_window.exists()

        for cid, ch in list(self.channels.items()):
            if ch.engine is None:
                continue

            frame_id, frame = ch.engine.get_latest_frame_with_id()
            if frame is None or frame_id == ch.last_frame_id:
                continue

            if cid in self._camera_starting_channels:
                self._camera_starting_channels.discard(cid)
                if cid == self.editing_channel_id:
                    self.camera_status.set(f"{ch.name} ({ch.cam_index}) · captura en tiempo real")
                    self.status_dot.configure(fg="#61d095")
                    self.camera_button.configure(state=tk.NORMAL, image=self._camera_stop_icon)
                    self.camera_selector.configure(state="normal")

            is_edit = cid == edit_id
            is_live = cid == live_id and floating_active

            # Si una cámara no se está viendo ni en el editor ni en la flotante ahora mismo,
            # procesa 1 de cada 4 frames para mantener sus estelas vivas sin gastar CPU extra.
            if not is_edit and not is_live and (frame_id % 4 != 0):
                ch.last_frame_id = frame_id
                continue

            try:
                processed = ch.apply_effects(frame)
            except Exception:
                processed = cv2.flip(frame, 1) if ch.mirror_enabled else frame

            ch.current_frame = processed
            ch.last_frame_id = frame_id

            # 1. Monitor de control (canal que estamos editando)
            if is_edit:
                self._fps_frames += 1
                now = time.perf_counter()
                if self._fps_started == 0.0:
                    self._fps_started = now
                elif now - self._fps_started >= 1.0:
                    self._display_fps = self._fps_frames / (now - self._fps_started)
                    self._fps_frames = 0
                    self._fps_started = now

                if hasattr(ch.engine, "get_buffer_size"):
                    buf_len = ch.engine.get_buffer_size()
                else:
                    with ch.engine.lock:
                        buf_len = len(ch.engine.buffer)
                self.performance_text.set(f"Buffer: {buf_len}/30")
                self.fps_text.set(f"{self._display_fps:.0f} FPS · {processed.shape[1]} × {processed.shape[0]}")

                rgb = cv2.cvtColor(processed, cv2.COLOR_BGR2RGB)
                self.preview_image = ImageTk.PhotoImage(image=Image.fromarray(rgb))
                self.preview.configure(image=self.preview_image, text="")
                self._write_recording_frame(processed)

            # 2. Ventana flotante limpia (canal seleccionado en vivo)
            if is_live:
                self.floating_window.update_frame(processed)

        ch = self._current_channel()
        if ch is not None and ch.channel_id in self._camera_starting_channels:
            symbol = self.CAMERA_LOADING_FRAMES[self._camera_loading_frame]
            self.preview.configure(
                image="",
                text=f"{ch.name} · Cargando cámara... {symbol}",
                fg="#bcb4ff",
            )
            self._camera_loading_frame = (self._camera_loading_frame + 1) % len(self.CAMERA_LOADING_FRAMES)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        next_delay = max(1, int(33.3 - elapsed_ms))
        self.root.after(next_delay, self._update_preview)

    def _close(self):
        pending_engines = []
        with self._camera_start_lock:
            self._closing = True
            while True:
                try:
                    result = self._camera_start_results.get_nowait()
                except Empty:
                    break
                engine = result[1]
                if engine is not None:
                    pending_engines.append(engine)

        self._stop_recording()
        if self.floating_window is not None:
            self.floating_window.close()
        for ch in self.channels.values():
            ch.stop()
        for engine in pending_engines:
            engine.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    root.title("VIDEO LAB")
    root.overrideredirect(True)
    root.configure(bg=VideoInterface.BACKGROUND)

    splash_width, splash_height = 420, 320
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    splash_x = (screen_width - splash_width) // 2
    splash_y = (screen_height - splash_height) // 2
    root.geometry(f"{splash_width}x{splash_height}+{splash_x}+{splash_y}")

    splash = tk.Frame(root, bg=VideoInterface.BACKGROUND)
    splash.pack(fill="both", expand=True)
    splash_content = tk.Frame(splash, bg=VideoInterface.BACKGROUND)
    splash_content.place(relx=0.5, rely=0.5, anchor="center")

    logo = tk.Canvas(
        splash_content,
        width=96,
        height=96,
        bg=VideoInterface.BACKGROUND,
        highlightthickness=0,
    )
    logo.create_rectangle(8, 24, 66, 72, fill="#e5e8f0", outline="")
    logo.create_polygon(66, 37, 88, 25, 88, 71, 66, 59, fill=VideoInterface.ACCENT, outline="")
    logo.create_oval(20, 30, 60, 70, fill="#303747", outline="")
    logo.create_oval(29, 39, 51, 61, fill=VideoInterface.ACCENT, outline="")
    logo.create_oval(36, 46, 44, 54, fill="#f4f5fa", outline="")
    logo.pack(pady=(0, 16))

    tk.Label(
        splash_content,
        text="VIDEO LAB",
        bg=VideoInterface.BACKGROUND,
        fg="#f4f5fa",
        font=("Segoe UI", 18, "bold"),
    ).pack()
    tk.Label(
        splash_content,
        text="Preparando tu espacio creativo...",
        bg=VideoInterface.BACKGROUND,
        fg=VideoInterface.MUTED,
        font=("Segoe UI", 9),
    ).pack(pady=(8, 0))

    def show_main_interface():
        try:
            _load_runtime_dependencies()
        except ImportError as error:
            splash.destroy()
            root.overrideredirect(False)
            messagebox.showerror(
                "Error al iniciar",
                f"No se pudieron cargar las dependencias de la aplicación: {error}",
            )
            root.destroy()
            return

        splash.destroy()
        root.overrideredirect(False)
        VideoInterface(root)

    root.after(2000, show_main_interface)
    root.mainloop()


if __name__ == "__main__":
    main()