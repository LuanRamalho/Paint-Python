""" 
Paint Studio - editor de desenhos em Python

Tecnologias: Tkinter (interface) + Pillow (imagem/desenho).
Dependência externa: Pillow (pip install pillow)

Recursos principais:
- Lápis, caneta, marcador, giz de cera, spray e borracha.
- Balde de tinta, conta-gotas, texto e recorte.
- Linhas, setas, retângulos, retângulos arredondados, elipses,
  círculos, polígonos, estrelas, nuvem e coração.
- Preenchimento de formas, tamanho de pincel e fonte configuráveis.
- Zoom, ajuste à janela, barras de rolagem e grade opcional.
- Abrir, salvar, desfazer, refazer, girar e espelhar imagens.
- Histórico limitado para controlar o consumo de memória.

Compatível com versões recentes do Python 3 e Pillow.
"""

from __future__ import annotations

import math
import os
import random
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
except ImportError as exc:  # mensagem amigável caso o Pillow não esteja instalado
    raise SystemExit(
        "A biblioteca Pillow não está instalada.\n"
        "Instale com: python -m pip install pillow"
    ) from exc


# -----------------------------------------------------------------------------
# Configurações
# -----------------------------------------------------------------------------
DEFAULT_WIDTH = 1400
DEFAULT_HEIGHT = 900
HISTORY_LIMIT = 25
HISTORY_MEMORY_LIMIT = 160 * 1024 * 1024  # mantém o histórico sob controle em imagens grandes
MIN_ZOOM = 0.15
MAX_ZOOM = 4.0

BG_APP = "#edf2f7"
BG_PANEL = "#ffffff"
BG_HEADER = "#17243a"
BG_TOOL_ACTIVE = "#dbeafe"
ACCENT = "#2563eb"
TEXT_DARK = "#1e293b"
TEXT_MUTED = "#64748b"
BORDER = "#d7e0eb"
WORKSPACE = "#cbd5e1"

PALETTE = [
    "#000000", "#404040", "#808080", "#c0c0c0", "#ffffff",
    "#7f0000", "#ed1c24", "#ff7f27", "#ffc90e", "#fff200",
    "#efe4b0", "#b5e61d", "#22b14c", "#00a2e8", "#3f48cc",
    "#a349a4", "#ff00ff", "#ff006e", "#ffaec9", "#99d9ea",
    "#b97a57", "#c8bfe7", "#7092be", "#004080", "#004d00",
    "#99004c", "#7f3300", "#ffd966", "#00e0ff", "#ffffff",
]

TOOL_GROUPS = [
    ("PINCÉIS", [
        ("pencil", "Lápis"),
        ("pen", "Caneta"),
        ("marker", "Marcador"),
        ("crayon", "Giz de cera"),
        ("spray", "Spray"),
        ("eraser", "Borracha"),
    ]),
    ("EDIÇÃO", [
        ("fill", "Balde de tinta"),
        ("eyedropper", "Conta-gotas"),
        ("text", "Texto"),
        ("crop", "Recortar"),
    ]),
    ("FORMAS", [
        ("line", "Linha"),
        ("arrow", "Seta"),
        ("rectangle", "Retângulo"),
        ("rounded_rectangle", "Retângulo arred."),
        ("square", "Quadrado"),
        ("ellipse", "Elipse"),
        ("circle", "Círculo"),
        ("triangle", "Triângulo"),
        ("diamond", "Diamante"),
        ("pentagon", "Pentágono"),
        ("hexagon", "Hexágono"),
        ("octagon", "Octógono"),
        ("star5", "Estrela 5 pontas"),
        ("star6", "Estrela 6 pontas"),
        ("cloud", "Nuvem"),
        ("heart", "Coração"),
    ]),
]

TOOL_NAMES = {
    key: label for _, items in TOOL_GROUPS for key, label in items
}
SHAPE_TOOLS = {
    "line", "arrow", "rectangle", "rounded_rectangle", "square",
    "ellipse", "circle", "triangle", "diamond", "pentagon", "hexagon",
    "octagon", "star5", "star6", "cloud", "heart",
}
FREEHAND_TOOLS = {"pencil", "pen", "marker", "crayon", "eraser", "spray"}


class PaintApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Paint Studio — Editor de desenhos")
        self.root.minsize(980, 650)
        self.root.configure(bg=BG_APP)
        try:
            self.root.state("zoomed")
        except tk.TclError:
            pass

        # Estado do documento
        self.image = Image.new("RGB", (DEFAULT_WIDTH, DEFAULT_HEIGHT), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.current_path: Optional[str] = None
        self.history: list[Image.Image] = []
        self.redo_history: list[Image.Image] = []
        self._tk_image: Optional[ImageTk.PhotoImage] = None
        self._canvas_image_id: Optional[int] = None

        # Estado das ferramentas
        self.current_tool = "pencil"
        self.current_color = "#000000"
        self.brush_size = 4
        self.zoom = 1.0
        self.drawing = False
        self.start_x = 0.0
        self.start_y = 0.0
        self.last_x = 0.0
        self.last_y = 0.0
        self.temp_id: Optional[int] = None
        self.text_entry: Optional[tk.Entry] = None
        self.text_window_id: Optional[int] = None
        self.text_position = (0.0, 0.0)
        self.show_grid = False
        self._fit_pending = True

        # Variáveis Tk
        self.size_var = tk.IntVar(value=self.brush_size)
        self.fill_shapes_var = tk.BooleanVar(value=False)
        self.font_size_var = tk.IntVar(value=24)
        self.grid_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Pronto — selecione uma ferramenta")
        self.zoom_var = tk.StringVar(value="100%")

        self._build_menu()
        self._build_interface()
        self._bind_shortcuts()
        self._refresh_display()
        self.root.after(180, self.fit_to_window)

    # ------------------------------------------------------------------ UI
    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root, tearoff=0)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Novo", accelerator="Ctrl+N", command=self._new_canvas)
        file_menu.add_command(label="Abrir imagem...", accelerator="Ctrl+O", command=self._open_file)
        file_menu.add_separator()
        file_menu.add_command(label="Salvar", accelerator="Ctrl+S", command=self._save_file)
        file_menu.add_command(label="Salvar como...", accelerator="Ctrl+Shift+S",
                              command=lambda: self._save_file(save_as=True))
        file_menu.add_separator()
        file_menu.add_command(label="Sair", command=self.root.destroy)
        menubar.add_cascade(label="Arquivo", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Desfazer", accelerator="Ctrl+Z", command=self._undo)
        edit_menu.add_command(label="Refazer", accelerator="Ctrl+Y", command=self._redo)
        edit_menu.add_separator()
        edit_menu.add_command(label="Limpar tela", command=self._clear_canvas)
        menubar.add_cascade(label="Editar", menu=edit_menu)

        image_menu = tk.Menu(menubar, tearoff=0)
        image_menu.add_command(label="Girar 90° para a direita", command=lambda: self._rotate(90))
        image_menu.add_command(label="Girar 90° para a esquerda", command=lambda: self._rotate(-90))
        image_menu.add_separator()
        image_menu.add_command(label="Espelhar horizontalmente", command=lambda: self._flip("horizontal"))
        image_menu.add_command(label="Espelhar verticalmente", command=lambda: self._flip("vertical"))
        menubar.add_cascade(label="Imagem", menu=image_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Aumentar zoom", command=lambda: self._change_zoom(1.2))
        view_menu.add_command(label="Diminuir zoom", command=lambda: self._change_zoom(1 / 1.2))
        view_menu.add_command(label="Ajustar à janela", command=self.fit_to_window)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Mostrar grade", variable=self.grid_var,
                                  command=self._toggle_grid)
        menubar.add_cascade(label="Exibir", menu=view_menu)
        self.root.config(menu=menubar)

    def _build_interface(self) -> None:
        # Cabeçalho
        header = tk.Frame(self.root, bg=BG_HEADER, height=58)
        header.pack(side=tk.TOP, fill=tk.X)
        header.pack_propagate(False)

        brand = tk.Frame(header, bg=BG_HEADER)
        brand.pack(side=tk.LEFT, padx=18)
        tk.Label(brand, text="PAINT STUDIO", bg=BG_HEADER, fg="white",
                 font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(brand, text="Editor de desenhos em Python", bg=BG_HEADER,
                 fg="#b7c5d8", font=("Segoe UI", 8)).pack(anchor="w")

        actions = tk.Frame(header, bg=BG_HEADER)
        actions.pack(side=tk.RIGHT, padx=12)
        self._header_button(actions, "Novo", self._new_canvas, "#334155")
        self._header_button(actions, "Abrir", self._open_file, "#334155")
        self._header_button(actions, "Desfazer", self._undo, "#334155")
        self._header_button(actions, "Refazer", self._redo, "#334155")
        self._header_button(actions, "Salvar", self._save_file, ACCENT)

        # Barra de opções
        options = tk.Frame(self.root, bg=BG_PANEL, height=66,
                           highlightbackground=BORDER, highlightthickness=1)
        options.pack(side=tk.TOP, fill=tk.X, padx=10, pady=(8, 7))
        options.pack_propagate(False)

        self._option_label(options, "ESPESSURA")
        size_scale = tk.Scale(
            options, from_=1, to=60, orient=tk.HORIZONTAL, variable=self.size_var,
            command=self._on_size_change, length=145, showvalue=False,
            bg=BG_PANEL, fg=TEXT_DARK, troughcolor="#dbe4ef", highlightthickness=0,
            activebackground=ACCENT, bd=0, sliderlength=16,
        )
        size_scale.pack(side=tk.LEFT, padx=(4, 2), pady=7)
        self.size_label = tk.Label(options, text="4 px", bg=BG_PANEL, fg=TEXT_DARK,
                                   font=("Segoe UI", 9, "bold"), width=5)
        self.size_label.pack(side=tk.LEFT, padx=(0, 12))
        self._vertical_separator(options)

        fill_box = tk.Checkbutton(
            options, text="Preencher formas", variable=self.fill_shapes_var,
            bg=BG_PANEL, fg=TEXT_DARK, activebackground=BG_PANEL,
            selectcolor="#e8f0ff", font=("Segoe UI", 9), bd=0,
        )
        fill_box.pack(side=tk.LEFT, padx=10)
        self._vertical_separator(options)

        tk.Label(options, text="Fonte", bg=BG_PANEL, fg=TEXT_MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(10, 4))
        self.font_spin = tk.Spinbox(
            options, from_=8, to=120, width=5, textvariable=self.font_size_var,
            font=("Segoe UI", 9), relief=tk.FLAT, bd=0,
            highlightthickness=1, highlightbackground=BORDER,
        )
        self.font_spin.pack(side=tk.LEFT, padx=(0, 10), ipady=5)
        self._vertical_separator(options)

        tk.Label(options, text="COR", bg=BG_PANEL, fg=TEXT_MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(10, 5))
        self.color_preview = tk.Label(options, bg=self.current_color, width=4, height=1,
                                      relief=tk.FLAT, bd=0, highlightthickness=2,
                                      highlightbackground=BORDER, cursor="hand2")
        self.color_preview.pack(side=tk.LEFT, padx=(0, 5), ipady=7)
        self.color_preview.bind("<Button-1>", self._choose_color)
        self._small_button(options, "Escolher cor", self._choose_color).pack(side=tk.LEFT, padx=2)

        zoom_frame = tk.Frame(options, bg=BG_PANEL)
        zoom_frame.pack(side=tk.RIGHT, padx=10)
        self._small_button(zoom_frame, "−", lambda: self._change_zoom(1 / 1.2), width=3).pack(side=tk.LEFT, padx=2)
        tk.Label(zoom_frame, textvariable=self.zoom_var, bg=BG_PANEL, fg=TEXT_DARK,
                 width=6, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        self._small_button(zoom_frame, "+", lambda: self._change_zoom(1.2), width=3).pack(side=tk.LEFT, padx=2)
        self._small_button(zoom_frame, "Ajustar", self.fit_to_window).pack(side=tk.LEFT, padx=(5, 0))

        # Área central
        center = tk.Frame(self.root, bg=BG_APP)
        center.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 8))
        self._build_tools_panel(center)
        self._build_canvas_area(center)

        # Paleta e barra de estado
        self._build_palette()
        status = tk.Frame(self.root, bg=BG_HEADER, height=27)
        status.pack(side=tk.BOTTOM, fill=tk.X)
        status.pack_propagate(False)
        tk.Label(status, textvariable=self.status_var, bg=BG_HEADER, fg="#e2e8f0",
                 font=("Segoe UI", 8), anchor="w").pack(side=tk.LEFT, padx=12, fill=tk.Y)
        self.dimension_label = tk.Label(status, text="1400 × 900 px", bg=BG_HEADER,
                                        fg="#b7c5d8", font=("Segoe UI", 8))
        self.dimension_label.pack(side=tk.RIGHT, padx=12)

    def _header_button(self, parent, text, command, color) -> None:
        btn = tk.Button(parent, text=text, command=command, bg=color, fg="white",
                        activebackground="#475569", activeforeground="white",
                        font=("Segoe UI", 9, "bold"), relief=tk.FLAT,
                        padx=12, pady=6, cursor="hand2", bd=0)
        btn.pack(side=tk.LEFT, padx=3, pady=10)

    @staticmethod
    def _option_label(parent, text) -> None:
        tk.Label(parent, text=text, bg=BG_PANEL, fg=TEXT_MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(12, 3))

    @staticmethod
    def _vertical_separator(parent) -> None:
        tk.Frame(parent, bg=BORDER, width=1, height=34).pack(side=tk.LEFT, padx=5)

    @staticmethod
    def _small_button(parent, text, command, width=None) -> tk.Button:
        return tk.Button(
            parent, text=text, command=command, width=width,
            bg="#f1f5f9", fg=TEXT_DARK, activebackground="#dbeafe",
            activeforeground=TEXT_DARK, relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"), padx=8, pady=5,
            cursor="hand2", bd=0,
        )

    def _build_tools_panel(self, parent) -> None:
        outer = tk.Frame(parent, bg=BG_PANEL, width=224,
                         highlightbackground=BORDER, highlightthickness=1)
        outer.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 9))
        outer.pack_propagate(False)
        tk.Label(outer, text="FERRAMENTAS", bg=BG_PANEL, fg=TEXT_DARK,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=13, pady=(12, 7))

        tool_canvas = tk.Canvas(outer, bg=BG_PANEL, highlightthickness=0, bd=0)
        tool_scroll = tk.Scrollbar(outer, orient=tk.VERTICAL, command=tool_canvas.yview)
        tool_canvas.configure(yscrollcommand=tool_scroll.set)
        tool_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        tool_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        inner = tk.Frame(tool_canvas, bg=BG_PANEL)
        window_id = tool_canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: tool_canvas.configure(
            scrollregion=tool_canvas.bbox("all")))
        tool_canvas.bind("<Configure>", lambda e: tool_canvas.itemconfigure(
            window_id, width=e.width))
        tool_canvas.bind_all("<MouseWheel>", lambda e: self._tool_wheel(e, tool_canvas, inner), add="+")

        self.tool_buttons: dict[str, tk.Button] = {}
        for group_name, tools in TOOL_GROUPS:
            tk.Label(inner, text=group_name, bg=BG_PANEL, fg=TEXT_MUTED,
                     font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=12, pady=(9, 4))
            grid = tk.Frame(inner, bg=BG_PANEL)
            grid.pack(fill=tk.X, padx=8)
            for index, (key, label) in enumerate(tools):
                btn = tk.Button(
                    grid, text=label, command=lambda name=key: self._select_tool(name),
                    bg="#f8fafc", fg=TEXT_DARK, activebackground=BG_TOOL_ACTIVE,
                    activeforeground=TEXT_DARK, relief=tk.FLAT, bd=0,
                    font=("Segoe UI", 8), cursor="hand2", pady=7,
                    wraplength=92, justify=tk.CENTER,
                    highlightthickness=1, highlightbackground="#e2e8f0",
                )
                btn.grid(row=index // 2, column=index % 2, sticky="nsew", padx=3, pady=3)
                self.tool_buttons[key] = btn
            grid.grid_columnconfigure(0, weight=1)
            grid.grid_columnconfigure(1, weight=1)
        self._select_tool("pencil")

    @staticmethod
    def _tool_wheel(event, canvas, inner) -> None:
        # Só rola a lista quando o ponteiro está sobre ela ou sobre um de seus botões.
        try:
            widget_path = str(event.widget)
            inner_path = str(inner)
            if widget_path == inner_path or widget_path.startswith(inner_path + "."):
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except (AttributeError, tk.TclError):
            pass

    def _build_canvas_area(self, parent) -> None:
        workspace = tk.Frame(parent, bg=WORKSPACE,
                             highlightbackground=BORDER, highlightthickness=1)
        workspace.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        top = tk.Frame(workspace, bg="#e2e8f0", height=30)
        top.pack(side=tk.TOP, fill=tk.X)
        top.pack_propagate(False)
        tk.Label(top, text="ÁREA DE DESENHO", bg="#e2e8f0", fg=TEXT_MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=10, pady=6)
        grid_check = tk.Checkbutton(top, text="Grade", variable=self.grid_var,
                                    command=self._toggle_grid, bg="#e2e8f0", fg=TEXT_MUTED,
                                    activebackground="#e2e8f0", selectcolor="#dbeafe",
                                    font=("Segoe UI", 8), bd=0)
        grid_check.pack(side=tk.RIGHT, padx=9)

        canvas_frame = tk.Frame(workspace, bg=WORKSPACE)
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=7, pady=7)
        self.canvas = tk.Canvas(canvas_frame, bg=WORKSPACE, cursor="crosshair",
                                highlightthickness=0, bd=0)
        hbar = tk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        vbar = tk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=hbar.set, yscrollcommand=vbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_move)
        self.canvas.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        self.canvas.bind("<MouseWheel>", self._on_canvas_wheel)
        self.canvas.bind("<Button-4>", lambda _e: self._change_zoom(1.1))
        self.canvas.bind("<Button-5>", lambda _e: self._change_zoom(1 / 1.1))

    def _build_palette(self) -> None:
        palette_frame = tk.Frame(self.root, bg=BG_PANEL, height=75,
                                 highlightbackground=BORDER, highlightthickness=1)
        palette_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0, 8))
        palette_frame.pack_propagate(False)

        tk.Label(palette_frame, text="PALETA", bg=BG_PANEL, fg=TEXT_MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(12, 8))
        self.palette_current = tk.Label(palette_frame, bg=self.current_color, width=4,
                                       height=2, relief=tk.FLAT, cursor="hand2",
                                       highlightthickness=2, highlightbackground=BORDER)
        self.palette_current.pack(side=tk.LEFT, padx=(0, 5), pady=10)
        self.palette_current.bind("<Button-1>", self._choose_color)

        colors = tk.Frame(palette_frame, bg=BG_PANEL)
        colors.pack(side=tk.LEFT, padx=3, pady=7)
        for index, color in enumerate(PALETTE):
            swatch = tk.Button(
                colors, bg=color, activebackground=color, width=2, height=1,
                relief=tk.FLAT, bd=0, cursor="hand2",
                highlightthickness=1, highlightbackground="#cbd5e1",
                command=lambda c=color: self._set_color(c),
            )
            swatch.grid(row=index // 15, column=index % 15, padx=2, pady=2)

        self._small_button(palette_frame, "Mais cores...", self._choose_color).pack(
            side=tk.LEFT, padx=10)

    # ------------------------------------------------------------------ atalhos
    def _bind_shortcuts(self) -> None:
        self.root.bind_all("<Control-n>", lambda _e: self._new_canvas())
        self.root.bind_all("<Control-o>", lambda _e: self._open_file())
        self.root.bind_all("<Control-s>", lambda _e: self._save_file())
        self.root.bind_all("<Control-Shift-S>", lambda _e: self._save_file(save_as=True))
        self.root.bind_all("<Control-z>", lambda _e: self._undo())
        self.root.bind_all("<Control-y>", lambda _e: self._redo())
        self.root.bind_all("<Escape>", lambda _e: self._cancel_current_action())
        self.root.bind_all("<bracketleft>", lambda _e: self._change_brush_size(-1))
        self.root.bind_all("<bracketright>", lambda _e: self._change_brush_size(1))

    def _on_ctrl_wheel(self, event):
        self._change_zoom(1.1 if event.delta > 0 else 1 / 1.1)
        return "break"

    @staticmethod
    def _on_canvas_wheel(event):
        # A rolagem normal move o quadro verticalmente.
        widget = event.widget
        try:
            widget.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except tk.TclError:
            pass
        return "break"

    # ------------------------------------------------------------------ ferramentas
    def _select_tool(self, name: str) -> None:
        if name not in TOOL_NAMES:
            return
        if self.current_tool == "text" and name != "text":
            self._commit_text()
        self.current_tool = name
        for key, button in self.tool_buttons.items():
            active = key == name
            button.configure(
                bg=BG_TOOL_ACTIVE if active else "#f8fafc",
                fg=ACCENT if active else TEXT_DARK,
                highlightbackground=ACCENT if active else "#e2e8f0",
                highlightthickness=2 if active else 1,
                font=("Segoe UI", 8, "bold" if active else "normal"),
            )
        cursor = "xterm" if name == "text" else "crosshair"
        if name == "eyedropper":
            cursor = "tcross"
        elif name == "eraser":
            cursor = "dotbox"
        if hasattr(self, "canvas"):
            self.canvas.configure(cursor=cursor)
        self.status_var.set(f"Ferramenta: {TOOL_NAMES[name]}")

    def _on_size_change(self, value) -> None:
        try:
            self.brush_size = max(1, int(float(value)))
        except (TypeError, ValueError):
            self.brush_size = max(1, self.size_var.get())
        self.size_label.configure(text=f"{self.brush_size} px")

    def _change_brush_size(self, delta: int) -> None:
        value = max(1, min(60, self.size_var.get() + delta))
        self.size_var.set(value)
        self._on_size_change(value)

    def _choose_color(self, _event=None) -> None:
        result = colorchooser.askcolor(color=self.current_color, title="Escolher cor")
        if result and result[1]:
            self._set_color(result[1])

    def _set_color(self, color: str) -> None:
        self.current_color = color
        self.color_preview.configure(bg=color)
        self.palette_current.configure(bg=color)
        self.status_var.set(f"Cor selecionada: {color.upper()}")

    # ------------------------------------------------------------------ coordenadas / visualização
    def _canvas_xy(self, event) -> tuple[float, float]:
        return self.canvas.canvasx(event.x) / self.zoom, self.canvas.canvasy(event.y) / self.zoom

    def _inside_image(self, x: float, y: float) -> bool:
        return 0 <= x < self.image.width and 0 <= y < self.image.height

    def _refresh_display(self) -> None:
        """Redesenha a imagem do Pillow no Canvas considerando o zoom atual."""
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("all")
        display_w = max(1, int(round(self.image.width * self.zoom)))
        display_h = max(1, int(round(self.image.height * self.zoom)))
        if display_w == self.image.width and display_h == self.image.height:
            display = self.image
        else:
            resampling = getattr(Image, "Resampling", Image)
            display = self.image.resize((display_w, display_h), resampling.LANCZOS)
        self._tk_image = ImageTk.PhotoImage(display)
        self._canvas_image_id = self.canvas.create_image(0, 0, anchor=tk.NW,
                                                         image=self._tk_image, tags="image")
        if self.show_grid:
            self._draw_grid()
        self.canvas.configure(scrollregion=(0, 0, display_w, display_h))
        self.dimension_label.configure(text=f"{self.image.width} × {self.image.height} px")

    def _draw_grid(self) -> None:
        step = 50
        width = self.image.width * self.zoom
        height = self.image.height * self.zoom
        for x in range(step, self.image.width, step):
            sx = x * self.zoom
            self.canvas.create_line(sx, 0, sx, height, fill="#dce3ec", dash=(2, 4),
                                    tags="grid")
        for y in range(step, self.image.height, step):
            sy = y * self.zoom
            self.canvas.create_line(0, sy, width, sy, fill="#dce3ec", dash=(2, 4),
                                    tags="grid")

    def _toggle_grid(self) -> None:
        self.show_grid = self.grid_var.get()
        self._refresh_display()

    def _change_zoom(self, factor: float) -> None:
        self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom * factor))
        self.zoom_var.set(f"{round(self.zoom * 100)}%")
        self._refresh_display()

    def fit_to_window(self) -> None:
        if not hasattr(self, "canvas"):
            return
        self.root.update_idletasks()
        available_w = max(100, self.canvas.winfo_width() - 35)
        available_h = max(100, self.canvas.winfo_height() - 35)
        factor = min(available_w / self.image.width, available_h / self.image.height, 1.5)
        self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, factor))
        self.zoom_var.set(f"{round(self.zoom * 100)}%")
        self._refresh_display()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    # ------------------------------------------------------------------ histórico
    def _history_memory_usage(self) -> int:
        images = self.history + self.redo_history
        return sum(im.width * im.height * len(im.getbands()) for im in images)

    def _trim_history(self) -> None:
        while len(self.history) > HISTORY_LIMIT:
            self.history.pop(0)
        while len(self.redo_history) > HISTORY_LIMIT:
            self.redo_history.pop(0)
        # Preserva pelo menos um ponto de restauração, mesmo em imagens grandes.
        while self._history_memory_usage() > HISTORY_MEMORY_LIMIT and (
            len(self.history) > 1 or len(self.redo_history) > 1
        ):
            if len(self.history) > 1:
                self.history.pop(0)
            elif len(self.redo_history) > 1:
                self.redo_history.pop(0)

    def _push_history(self) -> None:
        self.history.append(self.image.copy())
        self.redo_history.clear()
        self._trim_history()

    def _undo(self) -> None:
        if not self.history:
            self.status_var.set("Não há ações para desfazer")
            return
        self._cancel_text()
        self.redo_history.append(self.image.copy())
        self.image = self.history.pop()
        self.draw = ImageDraw.Draw(self.image)
        self._trim_history()
        self._refresh_display()
        self.status_var.set("Última ação desfeita")

    def _redo(self) -> None:
        if not self.redo_history:
            self.status_var.set("Não há ações para refazer")
            return
        self.history.append(self.image.copy())
        if len(self.history) > HISTORY_LIMIT:
            self.history.pop(0)
        self.image = self.redo_history.pop()
        self.draw = ImageDraw.Draw(self.image)
        self._trim_history()
        self._refresh_display()
        self.status_var.set("Ação refeita")

    # ------------------------------------------------------------------ eventos do mouse
    def _on_press(self, event) -> None:
        x, y = self._canvas_xy(event)
        if not self._inside_image(x, y):
            return
        self.start_x = self.last_x = x
        self.start_y = self.last_y = y
        self.drawing = True
        tool = self.current_tool

        if tool == "text":
            self.drawing = False
            self._start_text(x, y)
        elif tool == "eyedropper":
            self._pick_color(x, y)
            self.drawing = False
        elif tool == "fill":
            self.drawing = False
            self._flood_fill(int(x), int(y))
        elif tool in FREEHAND_TOOLS:
            self._push_history()
            if tool == "spray":
                self._do_spray(x, y)
            else:
                self._draw_brush_segment(x, y, x, y)
        elif tool in SHAPE_TOOLS or tool == "crop":
            self.temp_id = None

    def _on_drag(self, event) -> None:
        if not self.drawing:
            return
        x, y = self._canvas_xy(event)
        x = max(0, min(self.image.width, x))
        y = max(0, min(self.image.height, y))
        tool = self.current_tool

        if tool in {"pencil", "pen", "marker", "crayon", "eraser"}:
            self._draw_brush_segment(self.last_x, self.last_y, x, y)
        elif tool == "spray":
            self._do_spray(x, y)
        elif tool in SHAPE_TOOLS or tool == "crop":
            self._preview_shape(x, y)
        self.last_x, self.last_y = x, y

    def _on_release(self, event) -> None:
        if not self.drawing:
            return
        x, y = self._canvas_xy(event)
        x = max(0, min(self.image.width, x))
        y = max(0, min(self.image.height, y))
        tool = self.current_tool

        if tool in SHAPE_TOOLS:
            if abs(x - self.start_x) + abs(y - self.start_y) >= 2:
                self._push_history()
                self._draw_shape_to_image(tool, self.start_x, self.start_y, x, y)
        elif tool == "crop":
            self._crop_to(self.start_x, self.start_y, x, y)

        self.drawing = False
        self.temp_id = None
        if tool in FREEHAND_TOOLS or tool in SHAPE_TOOLS or tool == "crop":
            self._refresh_display()

    def _on_move(self, event) -> None:
        x, y = self._canvas_xy(event)
        self.status_var.set(
            f"{TOOL_NAMES.get(self.current_tool, self.current_tool)}  |  "
            f"X: {int(x)}  Y: {int(y)}  |  Pincel: {self.brush_size}px  |  Zoom: {round(self.zoom * 100)}%"
        )

    def _cancel_current_action(self) -> None:
        if self.text_entry is not None:
            self._cancel_text()
        self.drawing = False
        self.temp_id = None
        self._refresh_display()
        self.status_var.set("Ação cancelada")

    # ------------------------------------------------------------------ desenho livre
    def _draw_brush_segment(self, x0: float, y0: float, x1: float, y1: float) -> None:
        tool = self.current_tool
        base = max(1, self.brush_size)
        color = self.current_color
        if tool == "pen":
            width = max(1, int(round(base * 1.8)))
            self._draw_solid_segment(x0, y0, x1, y1, color, width)
        elif tool == "marker":
            width = max(3, int(round(base * 3.2)))
            overlay = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
            odraw = ImageDraw.Draw(overlay)
            rgba = self._hex_to_rgba(color, 95)
            odraw.line((x0, y0, x1, y1), fill=rgba, width=width)
            radius = width / 2
            odraw.ellipse((x1 - radius, y1 - radius, x1 + radius, y1 + radius), fill=rgba)
            self.image = Image.alpha_composite(self.image.convert("RGBA"), overlay).convert("RGB")
            self.draw = ImageDraw.Draw(self.image)
            preview_color = self._blend_with_white(color, 0.42)
            self._draw_canvas_segment(x0, y0, x1, y1, preview_color, width, stipple="gray50")
        elif tool == "crayon":
            spread = max(1, base // 2)
            for _ in range(max(2, base)):
                ox = random.randint(-spread, spread)
                oy = random.randint(-spread, spread)
                self._draw_solid_segment(x0 + ox, y0 + oy, x1 + ox, y1 + oy,
                                         color, 1, draw_canvas=False)
            self._draw_canvas_segment(x0, y0, x1, y1, color, base, stipple="gray25")
        elif tool == "eraser":
            width = max(5, base * 2)
            self._draw_solid_segment(x0, y0, x1, y1, "#ffffff", width)
        else:  # lápis
            self._draw_solid_segment(x0, y0, x1, y1, color, base)

    def _draw_solid_segment(self, x0, y0, x1, y1, color, width, draw_canvas=True) -> None:
        self.draw.line((x0, y0, x1, y1), fill=color, width=width)
        radius = max(0.5, width / 2)
        self.draw.ellipse((x1 - radius, y1 - radius, x1 + radius, y1 + radius), fill=color)
        if draw_canvas:
            self._draw_canvas_segment(x0, y0, x1, y1, color, width)

    def _draw_canvas_segment(self, x0, y0, x1, y1, color, width, stipple=None) -> None:
        sx0, sy0, sx1, sy1 = (v * self.zoom for v in (x0, y0, x1, y1))
        options = {"fill": color, "width": max(1, int(width * self.zoom)),
                   "capstyle": tk.ROUND, "joinstyle": tk.ROUND, "smooth": True}
        if stipple == "gray50":
            options["dash"] = (1, 2)
        elif stipple == "gray25":
            options["dash"] = (2, 3)
        self.canvas.create_line(sx0, sy0, sx1, sy1, **options)

    def _do_spray(self, x: float, y: float) -> None:
        radius = max(7, self.brush_size * 4)
        dots = max(12, self.brush_size * 4)
        color = self.current_color
        for _ in range(dots):
            angle = random.uniform(0, math.tau)
            distance = random.uniform(0, radius)
            px = x + math.cos(angle) * distance
            py = y + math.sin(angle) * distance
            self.draw.ellipse((px, py, px + 1.2, py + 1.2), fill=color)
            sx, sy = px * self.zoom, py * self.zoom
            r = max(0.6, self.zoom)
            self.canvas.create_oval(sx, sy, sx + r, sy + r, fill=color, outline=color)

    def _pick_color(self, x: float, y: float) -> None:
        try:
            pixel = self.image.getpixel((int(x), int(y)))
            self._set_color("#%02x%02x%02x" % pixel[:3])
        except (IndexError, TypeError):
            return

    # ------------------------------------------------------------------ formas
    @staticmethod
    def _regular_polygon(sides: int, cx: float, cy: float, radius: float,
                         start_angle: float = -math.pi / 2) -> list[float]:
        points: list[float] = []
        for index in range(sides):
            angle = start_angle + (math.tau * index / sides)
            points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
        return points

    @staticmethod
    def _star_polygon(points_count: int, cx: float, cy: float,
                      radius: float, inner_ratio: float) -> list[float]:
        points: list[float] = []
        for index in range(points_count * 2):
            angle = -math.pi / 2 + math.pi * index / points_count
            radius_now = radius if index % 2 == 0 else radius * inner_ratio
            points.extend((cx + radius_now * math.cos(angle), cy + radius_now * math.sin(angle)))
        return points

    @staticmethod
    def _arrow_points(x0: float, y0: float, x1: float, y1: float, brush: int) -> list[float]:
        dx, dy = x1 - x0, y1 - y0
        length = max(1.0, math.hypot(dx, dy))
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        head_len = min(length * 0.42, max(12.0, length * 0.35))
        shaft_half = max(2.0, min(brush * 1.5, length * 0.10))
        head_half = max(shaft_half * 1.8, head_len * 0.48)
        bx, by = x1 - ux * head_len, y1 - uy * head_len
        points = [
            x0 + px * shaft_half, y0 + py * shaft_half,
            bx + px * shaft_half, by + py * shaft_half,
            bx + px * head_half, by + py * head_half,
            x1, y1,
            bx - px * head_half, by - py * head_half,
            bx - px * shaft_half, by - py * shaft_half,
            x0 - px * shaft_half, y0 - py * shaft_half,
        ]
        return points

    @staticmethod
    def _heart_points(x0: float, y0: float, x1: float, y1: float) -> list[float]:
        left, right = sorted((x0, x1))
        top, bottom = sorted((y0, y1))
        width, height = max(1.0, right - left), max(1.0, bottom - top)
        points: list[float] = []
        for index in range(80):
            t = math.tau * index / 80 - math.pi / 2
            hx = 16 * math.sin(t) ** 3 / 32 + 0.5
            hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t)
                   - math.cos(4 * t)) / 34 + 0.5
            points.extend((left + hx * width, top + hy * height))
        return points

    @staticmethod
    def _cloud_points(x0: float, y0: float, x1: float, y1: float) -> list[float]:
        left, right = sorted((x0, x1))
        top, bottom = sorted((y0, y1))
        width, height = max(1.0, right - left), max(1.0, bottom - top)
        points: list[float] = []
        # Contorno superior composto por arcos suaves e base reta.
        centers = [0.20, 0.43, 0.67, 0.84]
        radii = [0.20, 0.25, 0.22, 0.16]
        for center, radius in zip(centers, radii):
            for step in range(13):
                angle = math.pi + math.pi * step / 12
                px = left + width * center + width * radius * math.cos(angle)
                py = top + height * 0.60 + height * radius * math.sin(angle)
                points.extend((px, py))
        points.extend((right, bottom, left, bottom))
        return points

    def _shape_data(self, tool: str, x0: float, y0: float, x1: float, y1: float):
        left, right = sorted((x0, x1))
        top, bottom = sorted((y0, y1))
        width, height = right - left, bottom - top
        cx, cy = (left + right) / 2, (top + bottom) / 2
        radius = min(width, height) / 2

        if tool == "line":
            return "line", [x0, y0, x1, y1]
        if tool == "arrow":
            return "polygon", self._arrow_points(x0, y0, x1, y1, self.brush_size)
        if tool in {"rectangle", "rounded_rectangle", "ellipse"}:
            return tool, [left, top, right, bottom]
        if tool in {"square", "circle"}:
            side = min(width, height)
            sx = x0 + (side if x1 >= x0 else -side)
            sy = y0 + (side if y1 >= y0 else -side)
            l, r = sorted((x0, sx))
            t, b = sorted((y0, sy))
            return ("rectangle" if tool == "square" else "ellipse"), [l, t, r, b]
        if tool == "triangle":
            return "polygon", [cx, top, left, bottom, right, bottom]
        if tool == "diamond":
            return "polygon", [cx, top, right, cy, cx, bottom, left, cy]
        if tool == "pentagon":
            return "polygon", self._regular_polygon(5, cx, cy, radius)
        if tool == "hexagon":
            return "polygon", self._regular_polygon(6, cx, cy, radius, 0)
        if tool == "octagon":
            return "polygon", self._regular_polygon(8, cx, cy, radius, math.pi / 8)
        if tool == "star5":
            return "polygon", self._star_polygon(5, cx, cy, radius, 0.42)
        if tool == "star6":
            return "polygon", self._star_polygon(6, cx, cy, radius, 0.52)
        if tool == "cloud":
            return "polygon", self._cloud_points(x0, y0, x1, y1)
        if tool == "heart":
            return "polygon", self._heart_points(x0, y0, x1, y1)
        return "rectangle", [left, top, right, bottom]

    def _preview_shape(self, x: float, y: float) -> None:
        if self.temp_id is not None:
            self.canvas.delete(self.temp_id)
        if self.current_tool == "crop":
            x0, y0, x1, y1 = (v * self.zoom for v in
                              (self.start_x, self.start_y, x, y))
            self.temp_id = self.canvas.create_rectangle(
                x0, y0, x1, y1, outline=ACCENT, width=2, dash=(6, 3),
            )
            return

        kind, data = self._shape_data(self.current_tool, self.start_x, self.start_y, x, y)
        coords = [value * self.zoom for value in data]
        fill = self.current_color if self.fill_shapes_var.get() else ""
        outline = self.current_color
        width = max(1, int(self.brush_size * self.zoom))
        if kind == "line":
            self.temp_id = self.canvas.create_line(*coords, fill=outline, width=width,
                                                   dash=(5, 3), capstyle=tk.ROUND)
        elif kind == "ellipse":
            self.temp_id = self.canvas.create_oval(*coords, outline=outline,
                                                   fill=fill, width=width, dash=(5, 3))
        elif kind in {"rectangle", "rounded_rectangle"}:
            self.temp_id = self.canvas.create_rectangle(*coords, outline=outline,
                                                        fill=fill, width=width, dash=(5, 3))
        else:
            self.temp_id = self.canvas.create_polygon(*coords, outline=outline,
                                                       fill=fill, width=width, dash=(5, 3))

    def _draw_shape_to_image(self, tool: str, x0: float, y0: float,
                             x1: float, y1: float) -> None:
        kind, data = self._shape_data(tool, x0, y0, x1, y1)
        outline = self.current_color
        fill = self.current_color if self.fill_shapes_var.get() else None
        width = max(1, self.brush_size)

        if kind == "line":
            self.draw.line(data, fill=outline, width=width)
            radius = width / 2
            self.draw.ellipse((data[2] - radius, data[3] - radius,
                               data[2] + radius, data[3] + radius), fill=outline)
        elif kind == "rectangle":
            self.draw.rectangle(data, outline=outline, fill=fill, width=width)
        elif kind == "rounded_rectangle":
            radius = max(4, int(min(data[2] - data[0], data[3] - data[1]) * 0.12))
            if hasattr(self.draw, "rounded_rectangle"):
                self.draw.rounded_rectangle(data, radius=radius, outline=outline,
                                            fill=fill, width=width)
            else:
                self.draw.rectangle(data, outline=outline, fill=fill, width=width)
        elif kind == "ellipse":
            self.draw.ellipse(data, outline=outline, fill=fill, width=width)
        elif kind == "polygon":
            points = [(data[index], data[index + 1]) for index in range(0, len(data), 2)]
            self.draw.polygon(points, outline=outline, fill=fill)
            if width > 1 and points:
                closed = points + [points[0]]
                self.draw.line(closed, fill=outline, width=width, joint="curve")
        self.draw = ImageDraw.Draw(self.image)

    # ------------------------------------------------------------------ texto
    def _start_text(self, x: float, y: float) -> None:
        self._commit_text()
        self.text_position = (x, y)
        display_font = max(8, int(self.font_size_var.get() * self.zoom))
        entry = tk.Entry(
            self.canvas, font=("Segoe UI", display_font), fg=self.current_color,
            bg="white", relief=tk.SOLID, bd=1, insertbackground=self.current_color,
            width=24,
        )
        sx, sy = x * self.zoom, y * self.zoom
        self.text_window_id = self.canvas.create_window(sx, sy, window=entry,
                                                        anchor=tk.NW, tags="text-input")
        self.text_entry = entry
        entry.focus_set()
        entry.bind("<Return>", lambda _e: self._commit_text())
        entry.bind("<Escape>", lambda _e: self._cancel_text())
        entry.bind("<FocusOut>", lambda _e: self._commit_text())
        self.status_var.set("Digite o texto e pressione Enter para confirmar")

    def _load_font(self, size: int):
        candidates = [
            "arial.ttf", "Arial.ttf", "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        for path in candidates:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
        return ImageFont.load_default()

    def _commit_text(self) -> None:
        if self.text_entry is None:
            return
        entry = self.text_entry
        text = entry.get()
        x, y = self.text_position
        self.text_entry = None
        if self.text_window_id is not None:
            self.canvas.delete(self.text_window_id)
            self.text_window_id = None
        try:
            entry.destroy()
        except tk.TclError:
            pass
        if text:
            self._push_history()
            font = self._load_font(max(8, int(self.font_size_var.get())))
            self.draw.text((x, y), text, fill=self.current_color, font=font)
            self._refresh_display()
            self.status_var.set("Texto adicionado ao desenho")

    def _cancel_text(self) -> None:
        if self.text_window_id is not None:
            self.canvas.delete(self.text_window_id)
            self.text_window_id = None
        if self.text_entry is not None:
            try:
                self.text_entry.destroy()
            except tk.TclError:
                pass
            self.text_entry = None

    # ------------------------------------------------------------------ balde / recorte
    def _flood_fill(self, x: int, y: int) -> None:
        if not (0 <= x < self.image.width and 0 <= y < self.image.height):
            return
        replacement = self._hex_to_rgb(self.current_color)
        original = self.image.getpixel((x, y))[:3]
        if original == replacement:
            self.status_var.set("A região já possui essa cor")
            return
        self._push_history()
        try:
            ImageDraw.floodfill(self.image, (x, y), replacement, thresh=18)
            self.draw = ImageDraw.Draw(self.image)
            self._refresh_display()
            self.status_var.set("Preenchimento concluído")
        except Exception as exc:
            self._undo()
            messagebox.showerror("Erro no preenchimento", str(exc))

    def _crop_to(self, x0: float, y0: float, x1: float, y1: float) -> None:
        left = max(0, min(self.image.width, int(min(x0, x1))))
        top = max(0, min(self.image.height, int(min(y0, y1))))
        right = max(0, min(self.image.width, int(max(x0, x1))))
        bottom = max(0, min(self.image.height, int(max(y0, y1))))
        if right - left < 5 or bottom - top < 5:
            self.status_var.set("Selecione uma área maior para recortar")
            return
        self._push_history()
        self.image = self.image.crop((left, top, right, bottom)).convert("RGB")
        self.draw = ImageDraw.Draw(self.image)
        self._refresh_display()
        self.fit_to_window()
        self.status_var.set(f"Imagem recortada: {self.image.width} × {self.image.height}px")

    # ------------------------------------------------------------------ arquivo / documento
    def _new_canvas(self) -> None:
        if not messagebox.askyesno("Novo desenho", "Criar uma nova tela? O desenho atual será substituído."):
            return
        width = simpledialog.askinteger("Tamanho da tela", "Largura em pixels:",
                                        initialvalue=DEFAULT_WIDTH, minvalue=100, maxvalue=6000,
                                        parent=self.root)
        if width is None:
            return
        height = simpledialog.askinteger("Tamanho da tela", "Altura em pixels:",
                                         initialvalue=DEFAULT_HEIGHT, minvalue=100, maxvalue=6000,
                                         parent=self.root)
        if height is None:
            return
        self._push_history()
        self.image = Image.new("RGB", (width, height), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.current_path = None
        self._cancel_text()
        self.zoom = 1.0
        self.fit_to_window()
        self.status_var.set(f"Nova tela criada: {width} × {height}px")

    def _open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Abrir imagem",
            filetypes=[
                ("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not path:
            return
        try:
            with Image.open(path) as opened:
                if "A" in opened.getbands() or "transparency" in opened.info:
                    rgba = opened.convert("RGBA")
                    white_background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                    loaded = Image.alpha_composite(white_background, rgba).convert("RGB")
                else:
                    loaded = opened.convert("RGB")
            self._push_history()
            self.image = loaded
            self.draw = ImageDraw.Draw(self.image)
            self.current_path = path
            self._cancel_text()
            self.fit_to_window()
            self.status_var.set(f"Imagem aberta: {os.path.basename(path)}")
        except Exception as exc:
            messagebox.showerror("Não foi possível abrir", f"O arquivo não pôde ser aberto.\n\n{exc}")

    def _save_file(self, save_as: bool = False) -> None:
        self._commit_text()
        path = self.current_path if self.current_path and not save_as else None
        if not path:
            path = filedialog.asksaveasfilename(
                title="Salvar desenho",
                defaultextension=".png",
                filetypes=[
                    ("Imagem PNG", "*.png"),
                    ("Imagem JPEG", "*.jpg *.jpeg"),
                    ("Bitmap", "*.bmp"),
                    ("Imagem WebP", "*.webp"),
                ],
            )
        if not path:
            return
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension in {".jpg", ".jpeg"}:
                self.image.convert("RGB").save(path, "JPEG", quality=95, optimize=True)
            elif extension == ".bmp":
                self.image.convert("RGB").save(path, "BMP")
            elif extension == ".webp":
                self.image.save(path, "WEBP", quality=95)
            else:
                self.image.save(path, "PNG", optimize=True)
            self.current_path = path
            self.status_var.set(f"Salvo: {os.path.basename(path)}")
            messagebox.showinfo("Arquivo salvo", f"O desenho foi salvo com sucesso em:\n{path}")
        except Exception as exc:
            messagebox.showerror("Erro ao salvar", str(exc))

    def _clear_canvas(self) -> None:
        if not messagebox.askyesno("Limpar tela", "Deseja apagar todo o desenho?"):
            return
        self._push_history()
        self.image = Image.new("RGB", self.image.size, "white")
        self.draw = ImageDraw.Draw(self.image)
        self._refresh_display()
        self.status_var.set("Tela limpa")

    def _rotate(self, angle: int) -> None:
        self._push_history()
        if angle == 90:
            self.image = self.image.transpose(Image.Transpose.ROTATE_270)
        elif angle == -90:
            self.image = self.image.transpose(Image.Transpose.ROTATE_90)
        else:
            self.image = self.image.rotate(-angle, expand=True, resample=Image.Resampling.BICUBIC)
        self.draw = ImageDraw.Draw(self.image)
        self.fit_to_window()
        self.status_var.set(f"Imagem girada em {angle}°")

    def _flip(self, direction: str) -> None:
        self._push_history()
        transpose = Image.Transpose.FLIP_LEFT_RIGHT if direction == "horizontal" else Image.Transpose.FLIP_TOP_BOTTOM
        self.image = self.image.transpose(transpose)
        self.draw = ImageDraw.Draw(self.image)
        self._refresh_display()
        self.status_var.set("Imagem espelhada")

    # ------------------------------------------------------------------ utilitários
    @classmethod
    def _blend_with_white(cls, color: str, strength: float) -> str:
        rgb = cls._hex_to_rgb(color)
        blended = tuple(int(255 * (1 - strength) + channel * strength) for channel in rgb)
        return "#%02x%02x%02x" % blended

    @staticmethod
    def _hex_to_rgb(color: str) -> tuple[int, int, int]:
        value = color.lstrip("#")
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)

    @classmethod
    def _hex_to_rgba(cls, color: str, alpha: int) -> tuple[int, int, int, int]:
        return (*cls._hex_to_rgb(color), alpha)



def main() -> None:
    root = tk.Tk()
    try:
        root.iconbitmap("paint_icon.ico")
    except (tk.TclError, OSError):
        pass
    PaintApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
