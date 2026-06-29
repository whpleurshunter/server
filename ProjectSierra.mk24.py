import base64
import json
import math
import zlib
import tkinter as tk
from tkinter import ttk, filedialog
from copy import deepcopy
from pathlib import Path

BIOME_COLORS = {
    "Meadow": "#C1E1A6",
    "Grass Field": "#E1E8B7",
    "River": "#2B6CB0",
    "Lake": "#1E4D7A",
    "Mountain": "#717D7E",
    "Snowy Mountain": "#EBF8FF",
    "Shadow Plateau": "#3D4A41",
    "Swamp": "#5B7C3E",
    "Scorched Earth": "#8B4513",
    "Road": "#9CA09F",
    "Forest": "#4A7C59",
}

STRUCT_CONFIG = {
    "Facility Entrance": {"color": "#FFCC00", "marker": "F"},
    "Tunnel Entrance": {"color": "#FFCC00", "marker": "T"},
    "Cave Entrance": {"color": "#FFCC00", "marker": "C"},
    "Ex Battlefield": {"color": "#FFCC00", "marker": "X"},
}

BIOME_IDS = {name: i for i, name in enumerate(BIOME_COLORS.keys())}
BIOME_NAMES = list(BIOME_COLORS.keys())
STRUCT_IDS = {name: i for i, name in enumerate(STRUCT_CONFIG.keys())}
STRUCT_NAMES = list(STRUCT_CONFIG.keys())

ALPHA_LEGACY_PREFIX = "ALPHA:"
OPTIMIZED_NAME = "Alpha Legacy Optimized"
BETA_NAME = "Beta Legacy"

SAVE_EXTENSIONS = {
    "Alpha Legacy": ".αL.txt",
    OPTIMIZED_NAME: ".αL+.txt",
    BETA_NAME: ".βL.txt",
}

RULER_COLOR = "#7FDBFF"
RULER_WIDTH = 3
RULER_HIT_TOLERANCE = 14
RULER_PIXELS_PER_KM = 4.0
ROAD_MAX_THICKNESS_KM = 5


def _compact_json_bytes(data):
    return json.dumps(data, separators=(",", ":")).encode("utf-8")


def _pack_varint(n):
    n = int(n)
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _unpack_varint(data, offset):
    shift = 0
    n = 0
    while True:
        if offset >= len(data):
            raise ValueError("Truncated varint")
        b = data[offset]
        offset += 1
        n |= (b & 0x7F) << shift
        if not (b & 0x80):
            return n, offset
        shift += 7
        if shift > 63:
            raise ValueError("Varint too large")


def _normalize_biome_name(name):
    return "Mountain" if name in ("Mountain", "Snowy Mountain") else name


def _text_from_item(item):
    name = item.get("name", "").strip()
    desc = item.get("description", "").strip()
    if name and desc:
        return f"{name}\n{desc}"
    if name:
        return name
    if desc:
        return desc
    return ""


def _seed_system_from_filename(path):
    name = Path(path).name
    for system, ext in SAVE_EXTENSIONS.items():
        if name.endswith(ext):
            return system
    return None


def _save_seed_dialog_kwargs(system):
    ext = SAVE_EXTENSIONS.get(system, ".txt")
    return {
        "defaultextension": ext,
        "filetypes": [("Text files", "*.txt"), ("All files", "*.*")],
        "title": "Save Seed as .txt",
        "initialfile": f"seed{ext}",
    }


def _hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _blend_with_white(hex_color, amount):
    r, g, b = _hex_to_rgb(hex_color)
    amount = max(0.0, min(1.0, amount))
    nr = int(r + (255 - r) * amount)
    ng = int(g + (255 - g) * amount)
    nb = int(b + (255 - b) * amount)
    return _rgb_to_hex((nr, ng, nb))


def _blend_with_black(hex_color, amount):
    r, g, b = _hex_to_rgb(hex_color)
    amount = max(0.0, min(1.0, amount))
    nr = int(r * (1 - amount))
    ng = int(g * (1 - amount))
    nb = int(b * (1 - amount))
    return _rgb_to_hex((nr, ng, nb))


def encode_map_to_seed(width, height, default_biome, brushes, structures):
    map_data = {
        "w": width,
        "h": height,
        "d": default_biome,
        "b": [[b["x"], b["y"], b["r"], b["type"]] for b in brushes],
        "s": [[s["x"], s["y"], s["type"]] for s in structures],
    }
    return ALPHA_LEGACY_PREFIX + base64.urlsafe_b64encode(
        zlib.compress(_compact_json_bytes(map_data))
    ).decode("utf-8")


def decode_seed_to_map(seed_code):
    if seed_code.startswith(ALPHA_LEGACY_PREFIX):
        seed_code = seed_code[len(ALPHA_LEGACY_PREFIX):]
    map_data = json.loads(
        zlib.decompress(base64.urlsafe_b64decode(seed_code.encode("utf-8"))).decode("utf-8")
    )
    brushes = [{"x": b[0], "y": b[1], "r": b[2], "type": b[3], "name": "", "description": ""} for b in map_data.get("b", [])]
    structures = [{"x": s[0], "y": s[1], "type": s[2], "name": "", "description": ""} for s in map_data.get("s", [])]
    return map_data.get("w", 1920), map_data.get("h", 1080), map_data.get("d", "Meadow"), brushes, structures


def encode_map_to_seed_optimized(width, height, default_biome, brushes, structures):
    parts = [
        _pack_varint(width),
        _pack_varint(height),
        _pack_varint(BIOME_IDS.get(default_biome, 0)),
        _pack_varint(len(brushes)),
    ]
    for b in brushes:
        parts.append(_pack_varint(b["x"]))
        parts.append(_pack_varint(b["y"]))
        parts.append(_pack_varint(b["r"]))
        parts.append(_pack_varint(BIOME_IDS.get(b["type"], 0)))
    parts.append(_pack_varint(len(structures)))
    for s in structures:
        parts.append(_pack_varint(s["x"]))
        parts.append(_pack_varint(s["y"]))
        parts.append(_pack_varint(STRUCT_IDS.get(s["type"], 0)))
    return base64.b85encode(zlib.compress(b"".join(parts), level=9)).decode("ascii")


def decode_seed_to_map_optimized(seed_code):
    raw = zlib.decompress(base64.b85decode(seed_code.encode("ascii")))
    offset = 0
    width, offset = _unpack_varint(raw, offset)
    height, offset = _unpack_varint(raw, offset)
    biome_id, offset = _unpack_varint(raw, offset)
    brush_count, offset = _unpack_varint(raw, offset)

    brushes = []
    for _ in range(brush_count):
        x, offset = _unpack_varint(raw, offset)
        y, offset = _unpack_varint(raw, offset)
        r, offset = _unpack_varint(raw, offset)
        t, offset = _unpack_varint(raw, offset)
        brushes.append({
            "x": x,
            "y": y,
            "r": r,
            "type": BIOME_NAMES[t] if t < len(BIOME_NAMES) else "Meadow",
            "name": "",
            "description": "",
        })

    struct_count, offset = _unpack_varint(raw, offset)
    structures = []
    for _ in range(struct_count):
        x, offset = _unpack_varint(raw, offset)
        y, offset = _unpack_varint(raw, offset)
        t, offset = _unpack_varint(raw, offset)
        structures.append({
            "x": x,
            "y": y,
            "type": STRUCT_NAMES[t] if t < len(STRUCT_NAMES) else "Facility Entrance",
            "name": "",
            "description": "",
        })

    default_biome = BIOME_NAMES[biome_id] if biome_id < len(BIOME_NAMES) else "Meadow"
    return width, height, default_biome, brushes, structures


def encode_map_to_seed_beta(width, height, default_biome, brushes, structures, biome_summary):
    payload = {
        "v": 1,
        "w": width,
        "h": height,
        "d": default_biome,
        "b": [[b["x"], b["y"], b["r"], b["type"], b.get("name", ""), b.get("description", "")] for b in brushes],
        "s": [[s["x"], s["y"], s["type"], s.get("name", ""), s.get("description", "")] for s in structures],
        "m": biome_summary,
    }
    return base64.urlsafe_b64encode(
        zlib.compress(_compact_json_bytes(payload), level=9)
    ).decode("utf-8")


def decode_seed_to_map_beta(seed_code):
    payload = json.loads(
        zlib.decompress(base64.urlsafe_b64decode(seed_code.encode("utf-8"))).decode("utf-8")
    )
    brushes = [
        {
            "x": b[0],
            "y": b[1],
            "r": b[2],
            "type": b[3],
            "name": b[4] if len(b) > 4 else "",
            "description": b[5] if len(b) > 5 else "",
        }
        for b in payload.get("b", [])
    ]
    structures = [
        {
            "x": s[0],
            "y": s[1],
            "type": s[2],
            "name": s[3] if len(s) > 3 else "",
            "description": s[4] if len(s) > 4 else "",
        }
        for s in payload.get("s", [])
    ]
    return (
        payload.get("w", 1920),
        payload.get("h", 1080),
        payload.get("d", "Meadow"),
        brushes,
        structures,
        payload.get("m", {}),
    )


def _brushes_to_mask(width, height, brushes):
    cells = []
    for brush in brushes:
        biome = _normalize_biome_name(brush["type"])
        if biome == "Road" and brush.get("r", 0) <= ROAD_MAX_THICKNESS_KM:
            continue
        cells.append({
            "x": brush["x"],
            "y": brush["y"],
            "r": brush.get("r", 0),
            "biome": biome,
        })
    return cells


def compute_biome_summary(width, height, default_biome, brushes):
    effective = _brushes_to_mask(width, height, brushes)
    groups = {}
    for brush in effective:
        groups.setdefault(brush["biome"], 0)
        groups[brush["biome"]] += 1
    if _normalize_biome_name(default_biome) not in groups:
        groups[_normalize_biome_name(default_biome)] = 0
    return {
        "biomes": groups,
        "rules": {
            "mountain_grouped": True,
            "road_max_thickness_km": ROAD_MAX_THICKNESS_KM,
        },
    }


class EditDataDialog(tk.Toplevel):
    def __init__(self, master, item_name, initial_name="", initial_description=""):
        super().__init__(master)
        self.result = None
        self.title(f"Project Sierra - Edit: {item_name}")
        self.transient(master)
        self.grab_set()
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        self.name_var = tk.StringVar(value=initial_name)
        self.desc_var = tk.StringVar(value=initial_description)

        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)

        row1 = ttk.Frame(outer)
        row1.pack(fill="x", pady=(0, 8))
        ttk.Label(row1, text="Name:").pack(side="left", padx=(0, 6))
        ttk.Entry(row1, textvariable=self.name_var, width=42).pack(side="left", fill="x", expand=True)

        row2 = ttk.Frame(outer)
        row2.pack(fill="x", pady=(0, 8))
        ttk.Label(row2, text="Description:").pack(side="left", padx=(0, 6))
        ttk.Entry(row2, textvariable=self.desc_var, width=42).pack(side="left", fill="x", expand=True)

        row3 = ttk.Frame(outer)
        row3.pack(fill="x")
        ttk.Button(row3, text="Save", command=self.save).pack(side="right", padx=4)
        ttk.Button(row3, text="Cancel", command=self.cancel).pack(side="right", padx=4)

        self.bind("<Return>", lambda e: self.save())
        self.bind("<Escape>", lambda e: self.cancel())

    def save(self):
        self.result = (self.name_var.get().strip(), self.desc_var.get().strip())
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()


class SeedDialog(tk.Toplevel):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title("ProjectSierra - Seed Manager")
        self.transient(master)
        self.grab_set()
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.system_var = tk.StringVar(value=self.app.current_seed_system.get())

        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)

        row1 = ttk.Frame(outer)
        row1.pack(fill="x", pady=(0, 8))
        ttk.Label(row1, text="Seed Format:").pack(side="left", padx=(0, 6))
        ttk.OptionMenu(row1, self.system_var, self.system_var.get(), "Alpha Legacy", OPTIMIZED_NAME, BETA_NAME).pack(side="left", fill="x", expand=True)

        row2 = ttk.Frame(outer)
        row2.pack(fill="x", pady=(0, 8))
        ttk.Label(row2, text="Seed:").pack(side="left", padx=(0, 6))
        ttk.Entry(row2, textvariable=self.app.seed_var, width=70).pack(side="left", fill="x", expand=True)

        row3 = ttk.Frame(outer)
        row3.pack(fill="x", pady=(0, 8))
        ttk.Button(row3, text="Import Text Seed", command=self.import_text_seed).pack(side="left", padx=2)
        ttk.Button(row3, text="Export Text Seed", command=self.export_text_seed).pack(side="left", padx=2)
        ttk.Button(row3, text="Clear Text Box", command=self.clear_text_box).pack(side="left", padx=2)
        ttk.Button(row3, text="Copy Text Box", command=self.copy_text_box).pack(side="left", padx=2)
        ttk.Button(row3, text="Import .txt", command=self.import_txt_seed).pack(side="left", padx=2)
        ttk.Button(row3, text="Export .txt", command=self.export_txt_seed).pack(side="left", padx=2)

        row4 = ttk.Frame(outer)
        row4.pack(fill="x")
        ttk.Button(row4, text="Close", command=self.close).pack(side="right")

    def close(self):
        self.grab_release()
        self.destroy()

    def clear_text_box(self):
        self.app.seed_var.set("")

    def copy_text_box(self):
        seed = self.app.seed_var.get().strip()
        if not seed:
            return
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(seed)

    def import_text_seed(self):
        self.app.current_seed_system.set(self.system_var.get())
        self.app.load_seed_from_text()

    def export_text_seed(self):
        self.app.current_seed_system.set(self.system_var.get())
        self.app.export_seed()

    def import_txt_seed(self):
        self.app.current_seed_system.set(self.system_var.get())
        self.app.load_seed_from_txt()

    def export_txt_seed(self):
        self.app.current_seed_system.set(self.system_var.get())
        self.app.save_seed_to_txt()


class MapEditorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("ProjectSierra")
        self.root.geometry("1920x1080")

        self.map_width = 1920
        self.map_height = 1080
        self.default_biome = "Meadow"

        self.brushes = []
        self.structures = []
        self.biome_summary = {}

        self.current_mode = tk.StringVar(value="brush")
        self.current_biome = tk.StringVar(value="Meadow")
        self.current_struct = tk.StringVar(value="Facility Entrance")
        self.current_seed_system = tk.StringVar(value="Alpha Legacy")
        self.info_position_mode = tk.StringVar(value="Next to cursor")

        self.brush_radius = tk.IntVar(value=40)
        self.seed_var = tk.StringVar()
        self.hover_var = tk.StringVar(value="Hover over the map to inspect a spot.")

        self.undo_history = []
        self.MAX_UNDO_STEPS = 5

        self.seed_dialog = None
        self.info_box = None
        self.info_box_label = None
        self.info_label = None
        self.info_selector = None

        self._ruler_start = None
        self._ruler_preview_id = None
        self._ruler_fixed_coords = None
        self._ruler_dragging = False

        self.mode_frames = {}
        self._setup_ui()
        self._update_mode_visibility()
        self.redraw()

    def _push_undo_state(self):
        self.undo_history.append({
            "brushes": deepcopy(self.brushes),
            "structures": deepcopy(self.structures),
            "default_biome": self.default_biome,
            "map_width": self.map_width,
            "map_height": self.map_height,
            "biome_summary": deepcopy(self.biome_summary),
        })
        if len(self.undo_history) > self.MAX_UNDO_STEPS:
            self.undo_history.pop(0)

    def undo(self):
        if not self.undo_history:
            return
        state = self.undo_history.pop()
        self.brushes = state["brushes"]
        self.structures = state["structures"]
        self.default_biome = state["default_biome"]
        self.map_width = state["map_width"]
        self.map_height = state["map_height"]
        self.biome_summary = state.get("biome_summary", {})
        self.canvas.config(width=self.map_width, height=self.map_height, bg=BIOME_COLORS.get(self.default_biome, "white"))
        self.redraw()

    def _setup_ui(self):
        toolbar = ttk.Frame(self.root)
        toolbar.pack(side="top", fill="x")

        ttk.Label(toolbar, text="Mode:").pack(side="left", padx=4)
        for label, value in [
            ("Brush", "brush"),
            ("Ruler", "ruler"),
            ("Structure", "structure"),
            ("Hover Info", "hover"),
            ("Set Data", "set_data"),
        ]:
            ttk.Radiobutton(toolbar, text=label, variable=self.current_mode, value=value, command=self._update_mode_visibility).pack(side="left")

        self.mode_frames["brush"] = ttk.Frame(toolbar)
        self.mode_frames["structure"] = ttk.Frame(toolbar)
        self.mode_frames["ruler"] = ttk.Frame(toolbar)
        self.mode_frames["set_data"] = ttk.Frame(toolbar)

        brush_frame = self.mode_frames["brush"]
        ttk.Label(brush_frame, text="Biome:").pack(side="left", padx=(15, 4))
        ttk.OptionMenu(brush_frame, self.current_biome, self.current_biome.get(), *BIOME_COLORS.keys()).pack(side="left")
        ttk.Label(brush_frame, text="Radius:").pack(side="left", padx=(8, 4))
        ttk.Spinbox(brush_frame, from_=5, to=800, textvariable=self.brush_radius, width=6).pack(side="left")

        structure_frame = self.mode_frames["structure"]
        ttk.Label(structure_frame, text="Structure:").pack(side="left", padx=(15, 4))
        ttk.OptionMenu(structure_frame, self.current_struct, self.current_struct.get(), *STRUCT_CONFIG.keys()).pack(side="left")

        ruler_frame = self.mode_frames["ruler"]
        ttk.Label(ruler_frame, text="Ruler tool active.").pack(side="left", padx=(15, 4))

        set_data_frame = self.mode_frames["set_data"]
        ttk.Label(set_data_frame, text="Click a map item to edit its data.").pack(side="left", padx=(15, 4))

        self.info_label = ttk.Label(toolbar, text="Info Box:")
        self.info_selector = ttk.OptionMenu(toolbar, self.info_position_mode, self.info_position_mode.get(), "Next to cursor", "Upper left corner")

        ttk.Button(toolbar, text="Seed", command=self.open_seed_dialog).pack(side="right", padx=4)
        ttk.Button(toolbar, text="Undo", command=self.undo).pack(side="right", padx=4)
        ttk.Button(toolbar, text="Clear", command=self.clear_map).pack(side="right", padx=4)

        self.canvas = tk.Canvas(self.root, width=self.map_width, height=self.map_height, highlightthickness=0, bg=BIOME_COLORS[self.default_biome])
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<Leave>", self.on_mouse_leave)

        self.info_box = tk.Frame(self.root, bg="#111111", bd=1, relief="solid")
        self.info_box_label = tk.Label(self.info_box, textvariable=self.hover_var, bg="#111111", fg="white", justify="left", anchor="w")
        self.info_box_label.pack(padx=6, pady=4)

    def _update_info_selector_visibility(self):
        if self.current_mode.get() in ("hover", "ruler"):
            if not self.info_label.winfo_ismapped():
                self.info_label.pack(side="left", padx=(15, 4))
            if not self.info_selector.winfo_ismapped():
                self.info_selector.pack(side="left")
        else:
            self.info_label.pack_forget()
            self.info_selector.pack_forget()

    def _update_mode_visibility(self):
        for frame in self.mode_frames.values():
            frame.pack_forget()
        mode = self.current_mode.get()
        if mode in self.mode_frames:
            self.mode_frames[mode].pack(side="left", padx=4)
        self._update_info_selector_visibility()

    def open_seed_dialog(self):
        if self.seed_dialog and self.seed_dialog.winfo_exists():
            self.seed_dialog.lift()
            self.seed_dialog.focus_force()
            return
        self.seed_dialog = SeedDialog(self.root, self)

    def clear_map(self):
        self._push_undo_state()
        self.brushes.clear()
        self.structures.clear()
        self.biome_summary = {}
        self._remove_ruler()
        self.redraw()

    def export_seed(self):
        system = self.current_seed_system.get()
        if system == OPTIMIZED_NAME:
            seed = encode_map_to_seed_optimized(self.map_width, self.map_height, self.default_biome, self.brushes, self.structures)
        elif system == BETA_NAME:
            self.biome_summary = compute_biome_summary(self.map_width, self.map_height, self.default_biome, self.brushes)
            seed = encode_map_to_seed_beta(self.map_width, self.map_height, self.default_biome, self.brushes, self.structures, self.biome_summary)
        else:
            seed = encode_map_to_seed(self.map_width, self.map_height, self.default_biome, self.brushes, self.structures)
        self.seed_var.set(seed)
        self.root.clipboard_clear()
        self.root.clipboard_append(seed)

    def load_seed_from_text(self):
        seed = self.seed_var.get().strip()
        if seed:
            self._load_seed(seed)

    def save_seed_to_txt(self):
        seed = self.seed_var.get().strip()
        if not seed:
            self.export_seed()
            seed = self.seed_var.get().strip()
        if not seed:
            return
        system = self.current_seed_system.get()
        path = filedialog.asksaveasfilename(**_save_seed_dialog_kwargs(system))
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(seed)

    def load_seed_from_txt(self):
        path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("All files", "*.*")], title="Load Seed from .txt")
        if path:
            system = _seed_system_from_filename(path)
            if system is not None:
                self.current_seed_system.set(system)
                if self.seed_dialog and self.seed_dialog.winfo_exists():
                    self.seed_dialog.system_var.set(system)
            with open(path, "r", encoding="utf-8") as f:
                self.seed_var.set(f.read().strip())
            self._load_seed(self.seed_var.get().strip())

    def _load_seed(self, seed):
        try:
            system = self.current_seed_system.get()
            if system == OPTIMIZED_NAME:
                w, h, bg, brushes, structures = decode_seed_to_map_optimized(seed)
                self.biome_summary = {}
            elif system == BETA_NAME:
                w, h, bg, brushes, structures, biome_summary = decode_seed_to_map_beta(seed)
                self.biome_summary = biome_summary
            else:
                w, h, bg, brushes, structures = decode_seed_to_map(seed)
                self.biome_summary = {}

            self._push_undo_state()
            self.map_width = w
            self.map_height = h
            self.default_biome = bg
            self.brushes = brushes
            self.structures = structures
            self._remove_ruler()
            self.canvas.config(width=w, height=h, bg=BIOME_COLORS.get(bg, "white"))
            self.redraw()
        except Exception as e:
            self.seed_var.set(f"Error: {e}")

    def on_click(self, event):
        mode = self.current_mode.get()
        if mode == "ruler":
            if self._ruler_fixed_coords is not None and self._clicked_ruler_handle(event.x, event.y):
                self._remove_ruler()
                self.redraw()
                return
            self._remove_ruler_preview()
            self._ruler_start = (event.x, event.y)
            self._ruler_dragging = True
            self._ruler_preview_id = self.canvas.create_line(event.x, event.y, event.x, event.y, fill=RULER_COLOR, width=RULER_WIDTH, capstyle=tk.ROUND, smooth=True, splinesteps=12, tags=("ruler_preview",))
            return

        if mode in ("brush", "structure"):
            self.apply_edit(event.x, event.y)
        elif mode == "set_data":
            self.set_data_at(event.x, event.y)

    def on_drag(self, event):
        mode = self.current_mode.get()
        if mode == "ruler" and self._ruler_dragging and self._ruler_preview_id is not None and self._ruler_start is not None:
            sx, sy = self._ruler_start
            self.canvas.coords(self._ruler_preview_id, sx, sy, event.x, event.y)
            self._update_hover_info(event.x, event.y)
        elif mode == "hover":
            self._update_hover_info(event.x, event.y)
        elif mode in ("brush", "structure"):
            self.apply_edit(event.x, event.y)

    def on_release(self, event):
        if self.current_mode.get() == "ruler" and self._ruler_dragging and self._ruler_preview_id is not None and self._ruler_start is not None:
            sx, sy = self._ruler_start
            self.canvas.coords(self._ruler_preview_id, sx, sy, event.x, event.y)
            self._ruler_fixed_coords = (sx, sy, event.x, event.y)
            self._ruler_preview_id = None
            self._ruler_dragging = False
            self._ruler_start = None

    def _remove_ruler_preview(self):
        if self._ruler_preview_id is not None:
            self.canvas.delete(self._ruler_preview_id)
            self._ruler_preview_id = None

    def _remove_ruler(self):
        self._remove_ruler_preview()
        self._ruler_fixed_coords = None

    def _clicked_ruler_handle(self, x, y):
        if self._ruler_fixed_coords is None:
            return False
        x1, y1, x2, y2 = self._ruler_fixed_coords
        return self._point_near_line(x, y, {"x1": x1, "y1": y1, "x2": x2, "y2": y2}, tolerance=RULER_HIT_TOLERANCE)

    def apply_edit(self, x, y):
        mode = self.current_mode.get()
        if mode == "brush":
            self._push_undo_state()
            self.brushes.append({"x": x, "y": y, "r": int(self.brush_radius.get()), "type": self.current_biome.get(), "name": "", "description": ""})
        elif mode == "structure":
            self._push_undo_state()
            self.structures.append({"x": x, "y": y, "type": self.current_struct.get(), "name": "", "description": ""})
        self.redraw()

    def set_data_at(self, x, y):
        for idx in range(len(self.structures) - 1, -1, -1):
            struct = self.structures[idx]
            if abs(x - struct["x"]) <= 10 and abs(y - struct["y"]) <= 10:
                current = struct.get("name", "").strip() or struct["type"]
                dlg = EditDataDialog(self.root, current, struct.get("name", ""), struct.get("description", ""))
                self.root.wait_window(dlg)
                if dlg.result is not None:
                    self._push_undo_state()
                    name, desc = dlg.result
                    self.structures[idx]["name"] = name
                    self.structures[idx]["description"] = desc
                    self.redraw()
                return

        for idx in range(len(self.brushes) - 1, -1, -1):
            brush = self.brushes[idx]
            dx = x - brush["x"]
            dy = y - brush["y"]
            if dx * dx + dy * dy <= brush["r"] * brush["r"]:
                current = brush.get("name", "").strip() or brush["type"]
                dlg = EditDataDialog(self.root, current, brush.get("name", ""), brush.get("description", ""))
                self.root.wait_window(dlg)
                if dlg.result is not None:
                    self._push_undo_state()
                    name, desc = dlg.result
                    self.brushes[idx]["name"] = name
                    self.brushes[idx]["description"] = desc
                    self.redraw()
                return

    def on_mouse_move(self, event):
        if self.current_mode.get() not in ("hover", "ruler"):
            self._hide_info_box()
            return
        self._update_hover_info(event.x, event.y)

    def on_mouse_leave(self, event):
        if self.current_mode.get() in ("hover", "ruler"):
            self.hover_var.set("Hover over the map to inspect a spot.")
            self._hide_info_box()

    def _update_hover_info(self, x, y):
        if self.current_mode.get() == "ruler" and self._ruler_dragging and self._ruler_preview_id is not None and self._ruler_start is not None:
            sx, sy = self._ruler_start
            self.canvas.coords(self._ruler_preview_id, sx, sy, x, y)
            horizontal_km = math.hypot(x - sx, y - sy) / RULER_PIXELS_PER_KM
            info = f"Ruler\nStart: ({sx}, {sy})\nEnd: ({x}, {y})\nHorizontal: {horizontal_km:.1f} km"
        elif self.current_mode.get() == "ruler" and self._ruler_fixed_coords is not None:
            x1, y1, x2, y2 = self._ruler_fixed_coords
            horizontal_km = math.hypot(x2 - x1, y2 - y1) / RULER_PIXELS_PER_KM
            info = f"Ruler\nStart: ({int(x1)}, {int(y1)})\nEnd: ({int(x2)}, {int(y2)})\nHorizontal: {horizontal_km:.1f} km"
        else:
            info = self.get_spot_info(x, y)
        self._show_info_box(info, x, y)

    def _show_info_box(self, text, x, y):
        self.hover_var.set(text)
        self.info_box.update_idletasks()
        self.info_box_label.configure(wraplength=340 if text.count("\n") >= 2 else 220)
        self.info_box.update_idletasks()

        if self.info_position_mode.get() == "Upper left corner":
            self.info_box.place(x=10, y=10)
        else:
            bw = self.info_box.winfo_reqwidth()
            bh = self.info_box.winfo_reqheight()
            px, py = x + 16, y + 16
            if px + bw > self.map_width:
                px = max(10, x - bw - 16)
            if py + bh > self.map_height:
                py = max(10, y - bh - 16)
            self.info_box.place(x=px, y=py)
        self.info_box.lift()

    def _hide_info_box(self):
        self.info_box.place_forget()

    def get_spot_info(self, x, y):
        for struct in reversed(self.structures):
            if abs(x - struct["x"]) <= 10 and abs(y - struct["y"]) <= 10:
                detail = _text_from_item(struct)
                return f"Structure: {struct['type']}" + (f"\n{detail}" if detail else "")
        for brush in reversed(self.brushes):
            dx = x - brush["x"]
            dy = y - brush["y"]
            if dx * dx + dy * dy <= brush["r"] * brush["r"]:
                detail = _text_from_item(brush)
                return f"Biome: {brush['type']}" + (f"\n{detail}" if detail else "")
        horizontal_km = math.hypot(x, y) / RULER_PIXELS_PER_KM
        return f"Biome: {self.default_biome}\nHorizontal: {horizontal_km:.1f} km"

    def _point_near_line(self, x, y, line, tolerance=14):
        x1, y1, x2, y2 = line["x1"], line["y1"], line["x2"], line["y2"]
        dx = x2 - x1
        dy = y2 - y1
        if dx == 0 and dy == 0:
            return (x - x1) ** 2 + (y - y1) ** 2 <= tolerance ** 2
        t = ((x - x1) * dx + (y - y1) * dy) / float(dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        nx = x1 + t * dx
        ny = y1 + t * dy
        return (x - nx) ** 2 + (y - ny) ** 2 <= tolerance ** 2

    def redraw(self):
        self.canvas.delete("all")
        self.canvas.config(bg=BIOME_COLORS.get(self.default_biome, "white"))
        self.canvas.create_rectangle(0, 0, self.map_width, self.map_height, fill=BIOME_COLORS.get(self.default_biome, "white"), outline="")

        for brush in self.brushes:
            self.canvas.create_oval(
                brush["x"] - brush["r"],
                brush["y"] - brush["r"],
                brush["x"] + brush["r"],
                brush["y"] + brush["r"],
                fill=BIOME_COLORS.get(brush["type"], "white"),
                outline="",
            )

        for struct in self.structures:
            cfg = STRUCT_CONFIG.get(struct["type"], {"color": "black", "marker": "?"})
            self.canvas.create_text(
                struct["x"],
                struct["y"],
                text=cfg["marker"],
                fill=cfg["color"],
                font=("Arial", 18, "bold"),
            )

        if self._ruler_fixed_coords is not None:
            self.canvas.create_line(
                *self._ruler_fixed_coords,
                fill=RULER_COLOR,
                width=RULER_WIDTH,
                capstyle=tk.ROUND,
                smooth=True,
                splinesteps=12,
                tags=("ruler_fixed",),
            )

        if self.current_seed_system.get() in (BETA_NAME,):
            self.biome_summary = compute_biome_summary(self.map_width, self.map_height, self.default_biome, self.brushes)


def _autodetect_and_decode(seed):
    seed = seed.strip()
    if seed.startswith(ALPHA_LEGACY_PREFIX):
        return "Alpha Legacy", decode_seed_to_map(seed)

    for name, decoder in (
        (BETA_NAME, decode_seed_to_map_beta),
        (OPTIMIZED_NAME, decode_seed_to_map_optimized),
    ):
        try:
            decoded = decoder(seed)
            return name, decoded
        except Exception:
            pass

    return "Alpha Legacy", decode_seed_to_map(seed)


if __name__ == "__main__":
    root = tk.Tk()
    app = MapEditorApp(root)
    root.mainloop()
