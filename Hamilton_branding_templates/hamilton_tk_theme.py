"""One Hamilton software theme for Tkinter / ttk.

Drop this file into any Tkinter project and call ``apply_theme(root)`` once,
right after creating the ``tk.Tk()`` root and before building widgets.

Values come from the One Hamilton "Software Style Guide" (Colors, Typography,
Icons). See HAMILTON_SOFTWARE_UI_GUIDE.md for the full spec and for which
values are official vs. derived.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

CORE = {
    "primary_blue": "#1C2D57",
    "secondary_1": "#0069AA",
    "secondary_2": "#0092D3",
    "secondary_3": "#00858F",
    "secondary_4": "#009988",
    "enable_green": "#00F091",
}

GRAY = {
    "black": "#000000",
    "900": "#161616",
    "800": "#323232",
    "700": "#484848",
    "600": "#636363",
    "500": "#636363",
    "400": "#A0A0A0",
    "300": "#BABABA",
    "200": "#DBDBDB",
    "100": "#F2F2F2",
    "white": "#FFFFFF",
}

STATUS = {
    "negative": "#D11313",
    "positive": "#1BC300",
    "warning": "#FFB800",
}

TEXT = {
    "base": "#000000",
    "base2": "#161616",
    "base3": "#323232",
    "base4": "#636363",
    "white": "#FFFFFF",
    "link": "#1C2D57",
}


def blend(color: str, alpha: float, over: str = "#FFFFFF") -> str:
    """Flatten ``color`` at ``alpha`` opacity onto ``over`` (Tk has no alpha)."""
    c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(over[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(cc * alpha + bb * (1 - alpha)):02X}" for cc, bb in zip(c, b))


BUTTON = {
    "primary_surface": "#1C2D57",
    "primary_hover": "#495779",
    "primary_label": "#FFFFFF",
    "primary_icon": "#00F091",
    "primary_disabled_surface": blend("#1C2D57", 0.4),
    "primary_disabled_label": blend("#FFFFFF", 0.4, blend("#1C2D57", 0.4)),
    "secondary_stroke": "#1C2D57",
    "secondary_hover": blend("#000000", 0.08),
    "ghost_stroke": "#A0A0A0",
    "ghost_hover": blend("#000000", 0.05),
    "label": "#1C2D57",
    "disabled": blend("#1C2D57", 0.4),
}

INPUT = {
    "background": blend("#000000", 0.08),
    "border": "#1C2D57",
    "focus": "#009988",
    "error": "#D11313",
    "placeholder": "#636363",
    "label": "#484848",
    "helper": "#484848",
    "text": "#161616",
}

TABS = {
    "label": "#161616",
    "hover_line": "#1C2D57",
    "active_line": "#00858F",
}

NAV = {
    "background": "#1C2D57",
    "item_hover": blend("#FFFFFF", 0.15, "#1C2D57"),
    "item_active": blend("#FFFFFF", 0.15, "#1C2D57"),
    "active_border": "#01C678",
    "icon": "#01C678",
    "label": "#FFFFFF",
}

C = {
    "bg": GRAY["white"],
    "surface": GRAY["100"],
    "border": GRAY["200"],
    "border_strong": GRAY["300"],
    "disabled_fg": GRAY["400"],
    "fg": TEXT["base2"],
    "fg_muted": TEXT["base4"],
    "accent": CORE["primary_blue"],
    "accent_hover": BUTTON["primary_hover"],
    "accent_pressed": blend(GRAY["black"], 0.20, CORE["primary_blue"]),
    "focus": INPUT["focus"],
    "select_bg": blend(CORE["secondary_2"], 0.15),
    "hover_bg": blend(GRAY["black"], 0.05),
    "pressed_bg": blend(GRAY["black"], 0.10),
    "negative": STATUS["negative"],
    "positive_text": blend(GRAY["black"], 0.35, STATUS["positive"]),
    "warning_text": blend(GRAY["black"], 0.40, STATUS["warning"]),
    "negative_tint": blend(STATUS["negative"], 0.12),
    "positive_tint": blend(STATUS["positive"], 0.12),
    "warning_tint": blend(STATUS["warning"], 0.18),
    "info_tint": blend(CORE["secondary_2"], 0.12),
}

TREE_TAGS = {
    "error": {"background": C["negative_tint"]},
    "warning": {"background": C["warning_tint"]},
    "ok": {"background": C["positive_tint"]},
    "info": {"background": C["info_tint"]},
    "muted": {"foreground": C["fg_muted"]},
    "error_text": {"foreground": C["negative"]},
    "accent_text": {"foreground": CORE["secondary_1"]},
}

TITLE_FONTS = ("Outfit", "Segoe UI Semibold", "Segoe UI", "Helvetica")
BODY_FONTS = ("Roboto Flex", "Roboto", "Segoe UI", "Helvetica")
MONO_FONTS = ("Cascadia Mono", "Consolas", "Courier New")

TITLE_SIZES = {"xxl": 30, "xl": 24, "l": 20, "m": 17, "s": 15}
BODY_SIZE = 14
SMALL_SIZE = 12

FONTS: dict[str, tkfont.Font] = {}
_IMAGES: dict[str, tk.PhotoImage] = {}


def _pick(root: tk.Misc, candidates: tuple[str, ...]) -> str:
    available = set(tkfont.families(root))
    return next((f for f in candidates if f in available), "TkDefaultFont")


def _build_fonts(root: tk.Misc) -> None:
    title = _pick(root, TITLE_FONTS)
    body = _pick(root, BODY_FONTS)
    mono = _pick(root, MONO_FONTS)
    for key, px in TITLE_SIZES.items():
        FONTS[f"title_{key}"] = tkfont.Font(root, family=title, size=-px, weight="bold")
    FONTS["body"] = tkfont.Font(root, family=body, size=-BODY_SIZE)
    FONTS["body_bold"] = tkfont.Font(root, family=body, size=-BODY_SIZE, weight="bold")
    FONTS["small"] = tkfont.Font(root, family=body, size=-SMALL_SIZE)
    FONTS["button"] = tkfont.Font(root, family=body, size=-15, weight="bold")
    FONTS["button_small"] = tkfont.Font(root, family=body, size=-13, weight="bold")
    FONTS["input"] = tkfont.Font(root, family=body, size=-16)
    FONTS["input_label"] = tkfont.Font(root, family=body, size=-14)
    FONTS["helper"] = tkfont.Font(root, family=body, size=-12)
    FONTS["tab"] = tkfont.Font(root, family=body, size=-15)
    FONTS["tab_active"] = tkfont.Font(root, family=body, size=-15, weight="bold")
    FONTS["nav"] = tkfont.Font(root, family=body, size=-14, weight="bold")
    FONTS["mono"] = tkfont.Font(root, family=mono, size=-13)
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        tkfont.nametofont(name, root).configure(family=body, size=-BODY_SIZE)
    tkfont.nametofont("TkFixedFont", root).configure(family=mono, size=-13)


def _image(root: tk.Misc, key: str, w: int, h: int, fill: str,
           rects: tuple[tuple[str, int, int, int, int], ...] = ()) -> tk.PhotoImage:
    img = tk.PhotoImage(master=root, width=w, height=h)
    img.put(fill, to=(0, 0, w, h))
    for color, x1, y1, x2, y2 in rects:
        img.put(color, to=(x1, y1, x2, y2))
    _IMAGES[key] = img
    return img


def _swap_field(layout: list, new_field: str) -> list:
    out = []
    for name, opts in layout:
        opts = dict(opts)
        if "children" in opts:
            opts["children"] = _swap_field(opts["children"], new_field)
        out.append((new_field if name.endswith(".field") else name, opts))
    return out


def _create_elements(root: tk.Misc, s: ttk.Style) -> None:
    bg, line = INPUT["background"], 2
    off = blend(bg, 0.4)
    field_imgs = {k: _image(root, f"field_{k}", 12, 12, fill, (
        (color, 0, 12 - line, 12, 12),)) for k, fill, color in (
        ("default", bg, INPUT["border"]),
        ("focus", bg, INPUT["focus"]),
        ("error", bg, INPUT["error"]),
        ("disabled", off, blend(INPUT["border"], 0.4)),
        ("readonly", C["bg"], C["bg"]))}
    s.element_create("Ham.field", "image", field_imgs["default"],
                     ("disabled", field_imgs["disabled"]),
                     ("invalid", field_imgs["error"]),
                     ("focus", field_imgs["focus"]),
                     border=(6, 4, 6, 4), sticky="nsew")
    for w in ("TEntry", "TCombobox", "TSpinbox"):
        s.layout(w, _swap_field(s.layout(w), "Ham.field"))

    tab_h, bar = 30, 5
    tab_imgs = {k: _image(root, f"tab_{k}", 12, tab_h, C["bg"],
                          ((color, 0, tab_h - bar, 12, tab_h),) if color else ())
                for k, color in (("normal", None), ("hover", TABS["hover_line"]),
                                 ("active", TABS["active_line"]))}
    s.element_create("Ham.tab", "image", tab_imgs["normal"],
                     ("selected", tab_imgs["active"]), ("active", tab_imgs["hover"]),
                     border=(2, 2, 2, bar + 1), sticky="nsew")
    s.layout("TNotebook.Tab", [("Ham.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
            ("Notebook.label", {"side": "top", "sticky": ""})]})]})])


def apply_theme(root: tk.Tk) -> ttk.Style:
    """Apply the One Hamilton look to ``root`` and every ttk widget under it."""
    _build_fonts(root)
    root.configure(background=C["bg"])
    root.option_add("*Listbox.background", C["bg"])
    root.option_add("*Listbox.foreground", C["fg"])
    root.option_add("*Listbox.selectBackground", C["select_bg"])
    root.option_add("*Listbox.selectForeground", C["fg"])
    root.option_add("*Listbox.highlightColor", C["focus"])
    root.option_add("*Listbox.relief", "flat")
    root.option_add("*Text.background", C["bg"])
    root.option_add("*Text.foreground", C["fg"])
    root.option_add("*Text.selectBackground", C["select_bg"])
    root.option_add("*Text.insertBackground", C["fg"])
    root.option_add("*Text.relief", "flat")
    root.option_add("*Menu.background", C["bg"])
    root.option_add("*Menu.foreground", C["fg"])
    root.option_add("*Menu.activeBackground", C["select_bg"])
    root.option_add("*Menu.activeForeground", C["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["select_bg"])
    root.option_add("*TCombobox*Listbox.selectForeground", C["fg"])

    s = ttk.Style(root)
    s.theme_use("clam")
    body = FONTS["body"]

    s.configure(".", background=C["bg"], foreground=C["fg"], font=body,
                bordercolor=C["border_strong"], lightcolor=C["bg"], darkcolor=C["bg"],
                troughcolor=C["surface"], focuscolor=C["focus"],
                selectbackground=C["select_bg"], selectforeground=C["fg"],
                insertcolor=C["fg"], fieldbackground=C["bg"])
    s.map(".", foreground=[("disabled", C["disabled_fg"])])

    s.configure("TFrame", background=C["bg"])
    s.configure("Surface.TFrame", background=C["surface"])
    s.configure("Header.TFrame", background=CORE["primary_blue"])

    s.configure("TLabel", background=C["bg"], foreground=C["fg"])
    s.configure("Muted.TLabel", foreground=C["fg_muted"])
    s.configure("Small.TLabel", foreground=C["fg_muted"], font=FONTS["small"])
    s.configure("Surface.TLabel", background=C["surface"])
    s.configure("Title.TLabel", foreground=TEXT["base"], font=FONTS["title_xl"])
    s.configure("Heading.TLabel", foreground=TEXT["base"], font=FONTS["title_l"])
    s.configure("Subheading.TLabel", foreground=TEXT["base"], font=FONTS["title_m"])
    s.configure("Header.TLabel", background=CORE["primary_blue"], foreground=TEXT["white"],
                font=FONTS["title_l"])
    s.configure("HeaderMuted.TLabel", background=CORE["primary_blue"],
                foreground=GRAY["200"], font=FONTS["small"])
    s.configure("Link.TLabel", foreground=TEXT["link"])
    s.configure("Positive.TLabel", foreground=C["positive_text"])
    s.configure("Negative.TLabel", foreground=C["negative"])
    s.configure("Warning.TLabel", foreground=C["warning_text"])

    def outline(style: str, stroke: str, hover: str) -> None:
        s.configure(style, background=C["bg"], foreground=BUTTON["label"], bordercolor=stroke,
                    lightcolor=C["bg"], darkcolor=C["bg"], borderwidth=2, relief="flat",
                    padding=(16, 5), font=FONTS["button"], focuscolor=C["bg"])
        s.map(style,
              background=[("pressed", blend(GRAY["black"], 0.12)), ("active", hover)],
              lightcolor=[("pressed", blend(GRAY["black"], 0.12)), ("active", hover)],
              darkcolor=[("pressed", blend(GRAY["black"], 0.12)), ("active", hover)],
              bordercolor=[("disabled", blend(stroke, 0.4))],
              foreground=[("disabled", BUTTON["disabled"])])

    outline("TButton", BUTTON["secondary_stroke"], BUTTON["secondary_hover"])
    outline("Secondary.TButton", BUTTON["secondary_stroke"], BUTTON["secondary_hover"])
    outline("Ghost.TButton", BUTTON["ghost_stroke"], BUTTON["ghost_hover"])
    outline("Text.TButton", C["bg"], BUTTON["ghost_hover"])
    s.map("Text.TButton", bordercolor=[("active", BUTTON["ghost_hover"])])
    outline("Danger.TButton", C["negative"], C["negative_tint"])
    s.configure("Danger.TButton", foreground=C["negative"])

    ps, ph, pd = (BUTTON["primary_surface"], BUTTON["primary_hover"],
                  BUTTON["primary_disabled_surface"])
    s.configure("Primary.TButton", background=ps, foreground=BUTTON["primary_label"],
                bordercolor=ps, lightcolor=ps, darkcolor=ps, borderwidth=2, relief="flat",
                padding=(16, 5), font=FONTS["button"], focuscolor=ps)
    for opt in ("background", "lightcolor", "darkcolor", "bordercolor"):
        s.map("Primary.TButton", **{opt: [("disabled", pd), ("pressed", C["accent_pressed"]),
                                          ("active", ph)]})
    s.map("Primary.TButton", foreground=[("disabled", BUTTON["primary_disabled_label"])],
          focuscolor=[("active", ph)])
    for base in ("Primary", "Secondary", "Ghost", "Danger", "Text"):
        s.configure(f"Small.{base}.TButton", padding=(12, 4), font=FONTS["button_small"])
    s.configure("Small.TButton", padding=(12, 4), font=FONTS["button_small"])

    s.configure("TEntry", foreground=INPUT["text"], padding=(6, 9), insertcolor=INPUT["text"])
    s.configure("TCombobox", foreground=INPUT["text"], padding=(6, 9), arrowcolor=INPUT["border"],
                background=INPUT["background"], bordercolor=INPUT["background"],
                lightcolor=INPUT["background"], darkcolor=INPUT["background"])
    s.configure("TSpinbox", foreground=INPUT["text"], padding=(6, 9), arrowcolor=INPUT["border"],
                background=INPUT["background"], bordercolor=INPUT["background"],
                lightcolor=INPUT["background"], darkcolor=INPUT["background"])
    for w in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(w, font=FONTS["input"], selectbackground=C["select_bg"],
                    selectforeground=INPUT["text"])
        s.map(w, foreground=[("disabled", blend(INPUT["text"], 0.4))])
    s.map("TCombobox", selectbackground=[("readonly", INPUT["background"])],
          selectforeground=[("readonly", INPUT["text"])],
          background=[("active", blend(GRAY["black"], 0.12))])
    s.configure("InputLabel.TLabel", foreground=INPUT["label"], font=FONTS["input_label"])
    s.configure("Helper.TLabel", foreground=INPUT["helper"], font=FONTS["helper"])
    s.configure("Error.TLabel", foreground=INPUT["error"], font=FONTS["helper"])

    blue = CORE["primary_blue"]
    for w, hover in (("TCheckbutton", BUTTON["ghost_hover"]),
                     ("TRadiobutton", BUTTON["secondary_hover"])):
        s.configure(w, background=C["bg"], foreground=C["fg"], indicatorbackground=C["bg"],
                    indicatorforeground=blue, indicatormargin=(0, 0, 8, 0),
                    upperbordercolor=blue, lowerbordercolor=blue, indicatorsize=16,
                    padding=(2, 4), focuscolor=C["bg"])
        s.map(w, background=[("active", C["bg"])],
              indicatorbackground=[("disabled", C["bg"]), ("active", hover)],
              indicatorforeground=[("disabled", blend(blue, 0.4))],
              upperbordercolor=[("disabled", blend(blue, 0.4))],
              lowerbordercolor=[("disabled", blend(blue, 0.4))])

    s.configure("TLabelframe", background=C["bg"], bordercolor=C["border"],
                lightcolor=C["bg"], darkcolor=C["bg"], relief="solid", padding=10)
    s.configure("TLabelframe.Label", background=C["bg"], foreground=TEXT["base"],
                font=FONTS["body_bold"])

    s.configure("TNotebook", background=C["bg"], bordercolor=C["border"],
                tabmargins=(20, 4, 20, 0), lightcolor=C["bg"], darkcolor=C["bg"])
    s.configure("TNotebook.Tab", foreground=TABS["label"], padding=(20, 4, 20, 8),
                font=FONTS["tab"])
    s.map("TNotebook.Tab", font=[("selected", FONTS["tab_active"])])

    s.configure("Nav.TFrame", background=NAV["background"])
    s.configure("Nav.TLabel", background=NAV["background"], foreground=NAV["label"],
                font=FONTS["nav"])
    s.configure("NavLogo.TLabel", background=NAV["background"], foreground=NAV["label"],
                font=FONTS["title_l"])
    s.configure("PageTitle.TLabel", foreground=TEXT["base"], font=FONTS["title_xl"])
    _create_elements(root, s)

    s.configure("Treeview", background=C["bg"], fieldbackground=C["bg"], foreground=C["fg"],
                bordercolor=C["border"], lightcolor=C["bg"], darkcolor=C["bg"], rowheight=26)
    s.map("Treeview", background=[("selected", C["select_bg"])],
          foreground=[("selected", C["fg"])])
    s.configure("Treeview.Heading", background=C["surface"], foreground=TEXT["base3"],
                bordercolor=C["border"], lightcolor=C["surface"], darkcolor=C["surface"],
                relief="flat", padding=(8, 6), font=FONTS["body_bold"])
    s.map("Treeview.Heading", background=[("active", GRAY["200"])])

    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", background=GRAY["300"], troughcolor=C["surface"],
                    bordercolor=C["surface"], lightcolor=GRAY["300"], darkcolor=GRAY["300"],
                    arrowcolor=C["fg_muted"], gripcount=0, relief="flat")
        s.map(f"{orient}.TScrollbar", background=[("active", GRAY["400"])],
              lightcolor=[("active", GRAY["400"])], darkcolor=[("active", GRAY["400"])])

    s.configure("TPanedwindow", background=C["border"])
    s.configure("Sash", sashthickness=6, gripcount=0, background=C["border"])
    s.configure("TSeparator", background=C["border"])
    s.configure("TProgressbar", background=CORE["secondary_2"], troughcolor=C["surface"],
                bordercolor=C["surface"], lightcolor=CORE["secondary_2"],
                darkcolor=CORE["secondary_2"])
    return s


def style_tree_tags(tree: ttk.Treeview) -> None:
    """Register the standard status row tags (error, warning, ok, info, muted...)."""
    for tag, opts in TREE_TAGS.items():
        tree.tag_configure(tag, **opts)


def style_text(widget: tk.Text | tk.Listbox, mono: bool = False) -> None:
    """Give a classic tk Text/Listbox a flat, bordered One Hamilton look."""
    widget.configure(background=C["bg"], foreground=C["fg"], relief="flat", borderwidth=0,
                     highlightthickness=1, highlightbackground=C["border_strong"],
                     highlightcolor=C["focus"], selectbackground=C["select_bg"],
                     selectforeground=C["fg"],
                     font=FONTS["mono"] if mono else FONTS["body"])


def nav_rail(parent: tk.Misc, items: list[str], command=None, active: int = 0,
             logo: str = "HAMILTON", width: int = 220) -> tk.Frame:
    """Left global navigation (official spec): Hamilton-blue rail, 70px logo area,
    70px uppercase items, active = white 15% + 3px #01C678 left border, hover = white 15%.
    ``command(index, label)`` is called on click."""
    rail = tk.Frame(parent, background=NAV["background"], width=width)
    rail.pack_propagate(False)
    logo_box = tk.Frame(rail, background=NAV["background"], height=70)
    logo_box.pack(fill="x")
    logo_box.pack_propagate(False)
    ttk.Label(logo_box, text=logo, style="NavLogo.TLabel").pack(side="left", padx=18)
    rows: list[tuple[tk.Frame, tk.Frame, tk.Label]] = []

    def paint(i: int, hover: bool = False) -> None:
        row, bar, lbl = rows[i]
        on = i == state["active"]
        bg = NAV["item_active"] if on or hover else NAV["background"]
        for w in (row, lbl):
            w.configure(background=bg)
        bar.configure(background=NAV["active_border"] if on else bg)

    def select(i: int) -> None:
        old, state["active"] = state["active"], i
        paint(old)
        paint(i)
        if command:
            command(i, items[i])

    state = {"active": active}
    for i, text in enumerate(items):
        row = tk.Frame(rail, height=70, background=NAV["background"], cursor="hand2")
        row.pack(fill="x")
        row.pack_propagate(False)
        bar = tk.Frame(row, width=3, background=NAV["background"])
        bar.pack(side="left", fill="y")
        lbl = tk.Label(row, text=text.upper(), anchor="w", font=FONTS["nav"],
                       foreground=NAV["label"], background=NAV["background"])
        lbl.pack(side="left", fill="both", expand=True, padx=(15, 12))
        rows.append((row, bar, lbl))
        for w in (row, lbl):
            w.bind("<Button-1>", lambda _e, i=i: select(i))
            w.bind("<Enter>", lambda _e, i=i: paint(i, True))
            w.bind("<Leave>", lambda _e, i=i: paint(i))
    for i in range(len(items)):
        paint(i)
    return rail


def header_bar(parent: tk.Misc, title: str, subtitle: str = "") -> ttk.Frame:
    """A primary-blue header strip (derived; use for small single-window tools
    where a full ``nav_rail`` is overkill)."""
    bar = ttk.Frame(parent, style="Header.TFrame", padding=(20, 12))
    ttk.Label(bar, text=title, style="Header.TLabel").pack(side="left")
    if subtitle:
        ttk.Label(bar, text=subtitle, style="HeaderMuted.TLabel").pack(side="left", padx=(12, 0),
                                                                        pady=(6, 0))
    return bar


def demo() -> None:
    root = tk.Tk()
    root.title("One Hamilton ttk theme - demo")
    apply_theme(root)
    nav_rail(root, ["Dashboard", "Diagrams", "CPR check", "Settings"]).pack(side="left", fill="y")

    body = ttk.Frame(root, padding=20)
    body.pack(side="left", fill="both", expand=True)
    ttk.Label(body, text="Page title (Outfit 24/600)", style="PageTitle.TLabel").grid(
        row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(body, text="Body text uses Roboto Flex; muted helper text below.").grid(
        row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
    ttk.Label(body, text="Helper / secondary text", style="Muted.TLabel").grid(
        row=2, column=0, columnspan=3, sticky="w", pady=(0, 12))

    nb = ttk.Notebook(body)
    nb.grid(row=3, column=0, columnspan=3, sticky="nsew")
    tab = ttk.Frame(nb, padding=12)
    nb.add(tab, text="INPUTS")
    nb.add(ttk.Frame(nb), text="REVIEW")
    nb.add(ttk.Frame(nb), text="EXPORT")

    lf = ttk.LabelFrame(tab, text="Project")
    lf.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    ttk.Label(lf, text="Sales order", style="InputLabel.TLabel").grid(row=0, column=0, sticky="w")
    e = ttk.Entry(lf, width=24)
    e.insert(0, "SO-283791")
    e.grid(row=1, column=0, sticky="we", pady=(4, 0))
    ttk.Label(lf, text="Helper text", style="Helper.TLabel").grid(row=2, column=0, sticky="w")
    ttk.Label(lf, text="CPR file", style="InputLabel.TLabel").grid(row=3, column=0, sticky="w",
                                                                  pady=(8, 0))
    bad = ttk.Entry(lf, width=24)
    bad.insert(0, "missing.xlsx")
    bad.state(["invalid"])
    bad.grid(row=4, column=0, sticky="we", pady=(4, 0))
    ttk.Label(lf, text="File not found", style="Error.TLabel").grid(row=5, column=0, sticky="w")
    cb = ttk.Combobox(lf, values=["Standard", "Top-down"], state="readonly", width=22)
    cb.current(0)
    cb.grid(row=6, column=0, sticky="we", pady=(8, 8))
    ttk.Spinbox(lf, from_=1, to=10, width=8).grid(row=7, column=0, sticky="w", pady=(0, 8))
    v1, v2 = tk.BooleanVar(value=True), tk.StringVar(value="a")
    ttk.Checkbutton(lf, text="Include CPR check", variable=v1).grid(row=8, column=0, sticky="w")
    ttk.Radiobutton(lf, text="Option A", value="a", variable=v2).grid(row=9, column=0, sticky="w")
    ttk.Radiobutton(lf, text="Option B", value="b", variable=v2).grid(row=10, column=0, sticky="w")

    right = ttk.Frame(tab)
    right.grid(row=0, column=1, sticky="nsew")
    tree = ttk.Treeview(right, columns=("qty", "state"), height=5)
    tree.heading("#0", text="Device")
    tree.heading("qty", text="Qty")
    tree.heading("state", text="Status")
    tree.column("#0", width=180)
    tree.column("qty", width=50, anchor="center")
    tree.column("state", width=120)
    style_tree_tags(tree)
    tree.insert("", "end", text="HHS 5", values=(2, "OK"), tags=("ok",))
    tree.insert("", "end", text="ODTC", values=(1, "Qty mismatch"), tags=("warning",))
    tree.insert("", "end", text="Centrifuge", values=(0, "Missing on CPR"), tags=("error",))
    tree.insert("", "end", text="Note", values=("", "Info row"), tags=("info",))
    tree.insert("", "end", text="Unused", values=("", "Muted"), tags=("muted",))
    tree.pack(side="left", fill="both", expand=True)
    sb = ttk.Scrollbar(right, orient="vertical", command=tree.yview)
    sb.pack(side="left", fill="y")
    tree.configure(yscrollcommand=sb.set)

    status = ttk.Frame(body)
    status.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
    ttk.Label(status, text="Passed", style="Positive.TLabel").pack(side="left", padx=(0, 16))
    ttk.Label(status, text="2 warnings", style="Warning.TLabel").pack(side="left", padx=(0, 16))
    ttk.Label(status, text="1 error", style="Negative.TLabel").pack(side="left")

    btns = ttk.Frame(body)
    btns.grid(row=5, column=0, columnspan=3, sticky="e", pady=(16, 0))
    ttk.Button(btns, text="DELETE", style="Danger.TButton").pack(side="left", padx=(0, 8))
    ttk.Button(btns, text="DISABLED", state="disabled").pack(side="left", padx=(0, 8))
    ttk.Button(btns, text="CANCEL", style="Ghost.TButton").pack(side="left", padx=(0, 8))
    ttk.Button(btns, text="PREVIEW", style="Secondary.TButton").pack(side="left", padx=(0, 8))
    ttk.Button(btns, text="GENERATE", style="Primary.TButton").pack(side="left")
    root.mainloop()


if __name__ == "__main__":
    demo()
