from __future__ import annotations

import math
import sys
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import TYPE_CHECKING

import cv2
from PIL import Image, ImageDraw, ImageTk

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Motor_Y_Captura.Motor_y_Captura_v2 import VideoEngineThreaded

if TYPE_CHECKING:
    from combinador_efectos import EffectPipeline


class VideoInterface:
    BACKGROUND = "#10131c"
    PANEL = "#191e2a"
    MUTED = "#929bad"
    ACCENT = "#7c6cff"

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
        self.root = root
        self.root.title("VIDEO LAB")
        self.root.geometry("1220x860")
        self.root.minsize(1040, 820)
        self.root.configure(bg=self.BACKGROUND)

        self.engine = None
        self.preview_image = None
        self.current_frame = None
        self.video_writer = None
        self.recording_fps = 30.0
        self._recording_started_at: float | None = None
        self._recording_frames_written = 0
        self._last_frame_id = None

        self.key_to_label = {k: v for v, k in self.EFFECT_ITEMS if k is not None}

        self.selected_camera = tk.StringVar(value="0")
        self.mirror_enabled = tk.BooleanVar(value=False)

        self.target_zone = tk.StringVar(value="body")

        self.camera_status = tk.StringVar(value="Conectando con la cámara...")
        self.fps_text = tk.StringVar(value="-- FPS · -- × --")
        self.selected_effect_text = tk.StringVar(value="Selecciona un efecto para ver sus ajustes")
        self.recording_status = tk.StringVar(value="Grabación detenida")
        self.performance_text = tk.StringVar(value="Buffer: --/30")

        self.pipeline: EffectPipeline | None = None
        self.chain_vars: dict[str, tk.BooleanVar] = {}
        self.effect_opacities: dict[str, tk.DoubleVar] = {}
        self.selected_effect: str | None = None

        self._fps_frames = 0
        self._fps_started = 0.0
        self._display_fps = 0.0

        self._configure_style()
        self._build_layout()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self._start_camera()
        self.root.after(1, self._update_preview)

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
        content.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        # Panel Izquierdo
        preview_panel = tk.Frame(content, bg=self.PANEL, padx=16, pady=16)
        preview_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        preview_panel.rowconfigure(1, weight=1)
        preview_panel.columnconfigure(0, weight=1)

        preview_header = tk.Frame(preview_panel, bg=self.PANEL)
        preview_header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        tk.Label(preview_header, text="VISTA DE CÁMARA", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(preview_header, textvariable=self.fps_text, bg="#252b39", fg="#bcb4ff", padx=10, pady=5, font=("Segoe UI", 9, "bold")).pack(side="right")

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

        status_row = tk.Frame(preview_panel, bg=self.PANEL)
        status_row.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self.status_dot = tk.Label(status_row, text="●", bg=self.PANEL, fg="#e8b451", font=("Segoe UI", 10))
        self.status_dot.pack(side="left", padx=(0, 7))
        tk.Label(status_row, textvariable=self.camera_status, bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 9), anchor="w").pack(side="left", fill="x", expand=True)

        camera_info = tk.Frame(preview_panel, bg=self.PANEL)
        camera_info.grid(row=3, column=0, sticky="ew", pady=(5, 0))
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
        action_buttons.grid(row=4, column=0, pady=(12, 0))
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
            bg=self.PANEL,
            fg="#e5e8f0",
            activebackground=self.PANEL,
            activeforeground="white",
            selectcolor="#303747",
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="left", padx=(16, 0))

        # Panel Derecho
        controls = tk.Frame(content, bg=self.PANEL, width=320, padx=18, pady=16)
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
        tk.Label(body, text="CÁMARA", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 4))
        self.camera_selector = ttk.Combobox(body, textvariable=self.selected_camera, values=tuple(str(i) for i in range(6)), state="readonly")
        self.camera_selector.pack(fill="x", pady=(0, 10))
        self.camera_selector.bind("<<ComboboxSelected>>", self._change_camera)

        effects_frame = tk.Frame(body, bg=self.PANEL)
        effects_frame.pack(fill="x", pady=(2, 6))
        tk.Label(effects_frame, text="EFECTOS", bg=self.PANEL, fg="#f4f5fa", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 3))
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

    def _get_pipeline(self) -> EffectPipeline:
        if self.pipeline is None:
            from combinador_efectos import EffectPipeline
            self.pipeline = EffectPipeline()
        return self.pipeline

    def _reset_all_effects(self):
        if self.pipeline is not None:
            self.pipeline.reset()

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
        if self.pipeline is not None and key in self.pipeline.chain:
            self.pipeline.set_opacity(key, opacity / 100.0)

    def _toggle_pipeline_effect(self, key: str):
        try:
            pipe = self._get_pipeline()
            if pipe.toggle(key):
                pipe.set_opacity(key, self.effect_opacities[key].get() / 100.0)
                self._show_effect_settings(key)
            elif self.selected_effect == key:
                self._show_effect_settings(key)
            self._refresh_chain(key)
        except Exception as error:
            self.chain_vars[key].set(key in (self.pipeline.chain if self.pipeline else []))
            messagebox.showerror("Error en combinador", f"No se pudo activar '{key}': {error}")

    def _select_effect(self, key: str):
        self._show_effect_settings(key)
        if key in (self.pipeline.chain if self.pipeline else []):
            self._select_chain_row(key)

    def _on_chain_select(self, _event=None):
        selection = self.chain_list.curselection()
        if selection and self.pipeline is not None:
            self._show_effect_settings(self.pipeline.chain[selection[0]])

    def _select_chain_row(self, key: str):
        if self.pipeline is None or key not in self.pipeline.chain:
            return
        index = self.pipeline.chain.index(key)
        self.chain_list.selection_clear(0, tk.END)
        self.chain_list.selection_set(index)
        self.chain_list.activate(index)

    def _refresh_chain(self, selected_key: str | None = None):
        self.chain_list.delete(0, tk.END)
        chain = self.pipeline.chain if self.pipeline is not None else []
        for key in chain:
            self.chain_list.insert(tk.END, self.key_to_label[key])
        for key, variable in self.chain_vars.items():
            variable.set(key in chain)
        if selected_key in chain:
            self._select_chain_row(selected_key)
        self.effect_note.configure(
            text=f"Cadena activa: {self.pipeline.describe()}" if chain else "Modo original · señal sin filtros"
        )

    def _move_selected_effect(self, direction: int):
        selection = self.chain_list.curselection()
        if not selection or self.pipeline is None:
            return
        old_index = selection[0]
        new_index = old_index + direction
        if not 0 <= new_index < len(self.pipeline.chain):
            return
        key = self.pipeline.chain[old_index]
        self.pipeline.move(key, new_index)
        self._refresh_chain(key)

    def _clear_pipeline(self):
        if self.pipeline is not None:
            self.pipeline.clear()
        self._refresh_chain()

    def _apply_effect(self, frame):
        if self.pipeline is None or not self.pipeline.slots:
            return frame
        return self.pipeline.apply(frame)[:, :, :3]

    def _start_camera(self):
        try:
            self.engine = VideoEngineThreaded(src=int(self.selected_camera.get()), width=640, height=480, buffer_size=30).start()
        except Exception as error:
            self.engine = None
            self.camera_status.set(f"Error de cámara: {error}")
            self.status_dot.configure(fg="#ee6b72")
            self.camera_button.configure(image=self._camera_start_icon)
            return

        self.camera_status.set("Cámara conectada · captura en tiempo real")
        self.status_dot.configure(fg="#61d095")
        self.camera_button.configure(image=self._camera_stop_icon)
        self._last_frame_id = None
        self.current_frame = None
        self._reset_all_effects()
        self._fps_frames = 0
        self._fps_started = 0.0

    def _stop_camera(self):
        self._stop_recording()
        if self.engine is not None:
            self.engine.stop()
            self.engine = None
        self.preview.configure(image="", text="Cámara detenida")
        self.preview_image = None
        self.current_frame = None
        self.camera_status.set("Cámara detenida")
        self.status_dot.configure(fg="#929bad")
        self.fps_text.set("-- FPS · -- × --")
        self.performance_text.set("Buffer: --/30")
        self.camera_button.configure(image=self._camera_start_icon)

    def _toggle_camera(self):
        if self.engine is None:
            self._start_camera()
        else:
            self._stop_camera()

    def _change_camera(self, _event=None):
        if self.engine is not None:
            self._stop_camera()
        self._start_camera()

    def _save_snapshot(self):
        if self.current_frame is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".jpg", filetypes=(("Imagen JPEG", "*.jpg"), ("Imagen PNG", "*.png")))
        if path and cv2.imwrite(path, self.current_frame):
            self.camera_status.set(f"Captura guardada: {Path(path).name}")

    def _toggle_recording(self):
        if self.video_writer is not None:
            self._stop_recording()
            return
        if self.current_frame is None:
            return

        path = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=(("Vídeo MP4", "*.mp4"),))
        if not path:
            return

        h, w = self.current_frame.shape[:2]
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), self.recording_fps, (w, h))
        if writer.isOpened():
            self.video_writer = writer
            self._recording_path = path
            self._recording_started_at = time.perf_counter()
            self._recording_frames_written = 0
            self.recording_status.set("● Grabando")
            self._set_recording_ui(True)
            self._write_recording_frame()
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

    def _write_recording_frame(self):
        if self.video_writer is None or self.current_frame is None or self._recording_started_at is None:
            return

        elapsed = max(0.0, time.perf_counter() - self._recording_started_at)
        target_frames = max(1, math.ceil(elapsed * self.recording_fps - 1e-9))
        frames_due = target_frames - self._recording_frames_written
        for _ in range(frames_due):
            self.video_writer.write(self.current_frame)
        self._recording_frames_written = target_frames

    def _update_preview(self):
        t0 = time.perf_counter()
        if self.engine is not None:
            frame_id, frame = self.engine.get_latest_frame_with_id()
            if frame is not None and frame_id != self._last_frame_id:
                try:
                    processed = self._apply_effect(frame)
                except Exception:
                    processed = frame

                if self.mirror_enabled.get():
                    processed = cv2.flip(processed, 1)

                self.current_frame = processed
                self._last_frame_id = frame_id

                self._fps_frames += 1
                now = time.perf_counter()
                if self._fps_started == 0.0:
                    self._fps_started = now
                elif now - self._fps_started >= 1.0:
                    self._display_fps = self._fps_frames / (now - self._fps_started)
                    self._fps_frames = 0
                    self._fps_started = now

                if hasattr(self.engine, "get_buffer_size"):
                    buf_len = self.engine.get_buffer_size()
                else:
                    with self.engine.lock:
                        buf_len = len(self.engine.buffer)
                self.performance_text.set(f"Buffer: {buf_len}/30")
                self.fps_text.set(f"{self._display_fps:.0f} FPS · {processed.shape[1]} × {processed.shape[0]}")

                # Renderizado directo BGR -> RGB -> ImageTk (elimina ~11-15 ms de PNG+Base64)
                rgb = cv2.cvtColor(processed, cv2.COLOR_BGR2RGB)
                self.preview_image = ImageTk.PhotoImage(image=Image.fromarray(rgb))
                self.preview.configure(image=self.preview_image, text="")

            self._write_recording_frame()

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        next_delay = max(1, int(33.3 - elapsed_ms))
        self.root.after(next_delay, self._update_preview)

    def _close(self):
        self._stop_recording()
        if self.engine is not None:
            self.engine.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    VideoInterface(root)
    root.mainloop()


if __name__ == "__main__":
    main()