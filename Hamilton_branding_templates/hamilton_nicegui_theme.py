"""One Hamilton software theme for NiceGUI (light and dark mode).

Copy this file, ``hamilton-tokens.css`` and the ``fonts`` folder into a NiceGUI project:

    from nicegui import ui
    import hamilton_nicegui_theme as ham

    def root():
        dark = ham.apply_theme(dark=None)        # False = light, True = dark, None = follow OS
        with ham.nav_drawer([("Inputs", "file-import", "/"), ("Settings", "gear", "/settings")]):
            pass
        ham.title("Wiring Diagram Builder")
        ham.button("Generate", "primary", icon="file-export", on_click=...)

    ui.run(root, native=True)                     # native=True: desktop window (pywebview)

Requires: ``pip install nicegui`` (+ ``pywebview`` for ``native=True``).
Values come from the One Hamilton "Software Style Guide"; see HAMILTON_SOFTWARE_UI_GUIDE.md.

Fonts are served locally from ``fonts/`` and Font Awesome 6 Free from ``fontawesome/``
(falls back to the CDN if that folder is missing), so it works offline.
Icons: ``ham.icon_name("folder-open")`` -> "fa-regular fa-folder-open" (Quasar syntax).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from nicegui import app, ui

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"
TOKENS_CSS = HERE / "hamilton-tokens.css"
FA_DIR = HERE / "fontawesome"
FONT_AWESOME_CSS = ("/ham-fa/css/all.min.css" if (FA_DIR / "css" / "all.min.css").is_file()
                    else "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.7.2/css/all.min.css")
FA_REGULAR = {p.stem for p in (FA_DIR / "svgs" / "regular").glob("*.svg")}

SEMANTIC_CSS = """
:root, body {
  --ham-bg: #FFFFFF; --ham-surface: #F2F2F2; --ham-border: #DBDBDB; --ham-border-strong: #BABABA;
  --ham-fg: var(--ham-text-base2); --ham-fg-strong: var(--ham-text-base); --ham-fg-muted: var(--ham-text-base4);
  --ham-fg-label: #484848; --ham-select-bg: #D9EFF9;
  --ham-btn-primary: #1C2D57; --ham-btn-primary-hover: #495779; --ham-btn-primary-label: #FFFFFF;
  --ham-btn-primary-icon: #00F091; --ham-btn-stroke: #1C2D57; --ham-btn-label: #1C2D57;
  --ham-ghost-stroke: #A0A0A0;
  --ham-input-bg: var(--ham-tran-bw8); --ham-input-line: #1C2D57; --ham-input-focus: #009988;
  --ham-input-error: #D11313; --ham-input-text: #161616; --ham-placeholder: #636363;
  --ham-tab-hover: #1C2D57; --ham-tab-active: #00858F; --ham-check: #1C2D57;
  --ham-nav-bg: #1C2D57; --ham-nav-accent: #01C678; --ham-nav-hover: rgba(255, 255, 255, .15);
  --ham-error-text: #D11313; --ham-positive-text: #128000; --ham-warning-text: #996E00;
  --ham-negative-tint: #F9E0E0; --ham-positive-tint: #E4F8E0; --ham-warning-tint: #FFF3D6; --ham-info-tint: #E0F2FA;
}
body.body--dark {
  --ham-bg: #161616; --ham-surface: #222222; --ham-border: #393939; --ham-border-strong: #5C5C5C;
  --ham-fg-label: #DBDBDB; --ham-select-bg: #193B4B;
  --ham-btn-primary: #1FA9FF; --ham-btn-primary-hover: #4CBAFF; --ham-btn-primary-label: #1C2D57;
  --ham-btn-primary-icon: #1C2D57; --ham-btn-stroke: #1FA9FF; --ham-btn-label: #1FA9FF;
  --ham-input-bg: var(--ham-tran-bw15); --ham-input-line: #1FA9FF; --ham-input-focus: #00E0C6;
  --ham-input-error: #FF6E6E; --ham-input-text: #FFFFFF; --ham-placeholder: #A0A0A0;
  --ham-tab-hover: #1FA9FF; --ham-tab-active: #00BECC; --ham-check: #1FA9FF;
  --ham-error-text: #FF6E6E; --ham-positive-text: #21EC00; --ham-warning-text: #FFD600;
  --ham-negative-tint: #4B1A1A; --ham-positive-tint: #1C3F16; --ham-warning-tint: #48421A; --ham-info-tint: #183A4A;
}
"""

COMPONENT_CSS = """
@font-face { font-family: "Outfit"; src: url("/ham-fonts/Outfit.ttf") format("truetype"); font-weight: 100 900; }
@font-face { font-family: "Roboto Flex"; src: url("/ham-fonts/RobotoFlex.ttf") format("truetype"); font-weight: 100 1000; }

:root, body.body--dark { --q-primary: var(--ham-btn-primary) !important; --q-secondary: var(--ham-secondary-3) !important;
  --q-accent: var(--ham-secondary-1) !important; --q-positive: var(--ham-positive) !important;
  --q-negative: var(--ham-negative) !important; --q-warning: var(--ham-warning) !important;
  --q-info: var(--ham-secondary-2) !important; --q-dark: var(--ham-surface) !important;
  --q-dark-page: var(--ham-bg) !important; }
body { font-family: var(--ham-font-body); font-size: 14px; color: var(--ham-fg); background: var(--ham-bg); }
body.body--dark { background: var(--ham-bg); }
.q-field, .q-btn, .q-tab, .q-item, .q-table, .q-menu, .q-checkbox, .q-radio { font-family: var(--ham-font-body); }
.nicegui-content { padding: 20px 32px; gap: 16px; }

.ham-muted { color: var(--ham-fg-muted); }
.ham-input-label { font-size: 14px; font-weight: 500; color: var(--ham-fg-label); }
.ham-helper { font-size: 12px; font-weight: 500; color: var(--ham-fg-label); }
.ham-error { font-size: 12px; font-weight: 500; color: var(--ham-error-text); }
.ham-positive { color: var(--ham-positive-text); }
.ham-warning { color: var(--ham-warning-text); }
[class*="ham-title-"] { color: var(--ham-fg-strong); }

.q-btn.ham-btn { min-height: 36px; padding: 0 16px; border-radius: 6px; font-size: 15px; font-weight: 600;
  letter-spacing: .32px; text-transform: uppercase; box-shadow: none; background: transparent;
  color: var(--ham-btn-label); border: 2px solid var(--ham-btn-stroke); }
.q-btn.ham-btn:before { box-shadow: none; }
.q-btn.ham-btn .q-focus-helper { display: none; }
.q-btn.ham-btn:hover { background: var(--ham-tran-bw8); }
.q-btn.ham-btn--primary { background: var(--ham-btn-primary); color: var(--ham-btn-primary-label);
  border-color: var(--ham-btn-primary); }
.q-btn.ham-btn--primary:hover { background: var(--ham-btn-primary-hover); border-color: var(--ham-btn-primary-hover); }
.q-btn.ham-btn--primary .q-icon { color: var(--ham-btn-primary-icon); }
.q-btn.ham-btn--ghost { border-color: var(--ham-ghost-stroke); }
.q-btn.ham-btn--ghost:hover { background: var(--ham-tran-bw5); }
.q-btn.ham-btn--text { border-color: transparent; }
.q-btn.ham-btn--text:hover { background: var(--ham-tran-bw5); }
.q-btn.ham-btn--danger { color: var(--ham-error-text); border-color: var(--ham-error-text); }
.q-btn.ham-btn--danger:hover { background: var(--ham-negative-tint); }
.q-btn.ham-btn--large { min-height: 40px; border-radius: 8px; }
.q-btn.ham-btn--small { min-height: 32px; font-size: 13px; padding: 0 12px; }
.q-btn.ham-btn--tiny { min-height: 28px; font-size: 13px; padding: 0 12px; }
.q-btn.ham-btn .q-icon { font-size: 16px; margin-right: 8px; }
.q-btn.ham-btn.disabled { opacity: .4 !important; }

.ham-chip.q-chip { height: 28px; padding: 0 8px; margin: 0; border-radius: 6px; font-size: 14px; font-weight: 500;
  background: transparent; color: var(--ham-fg); border: 1px solid var(--ham-tran-bw25); }
.ham-chip.q-chip:hover { background: var(--ham-tran-bw5); }
.ham-chip .q-chip__icon { color: var(--ham-btn-label); font-size: 15px; }

.q-field--filled .q-field__control { background: var(--ham-input-bg); border-radius: 6px 6px 0 0; padding: 0 6px;
  min-height: 44px; height: 44px; }
.q-field--filled.q-textarea .q-field__control { height: auto; }
.q-field--filled .q-field__control:before { border-bottom: 2px solid var(--ham-input-line); opacity: 1; background: transparent; }
.q-field--filled .q-field__control:hover:before { border-bottom-color: var(--ham-input-line); }
.q-field--filled .q-field__control:after { height: 2px; background: var(--ham-input-focus); }
.q-field--filled.q-field--highlighted .q-field__control:before { opacity: 0; }
.q-field--error .q-field__control:before, .q-field--error .q-field__control:after { border-bottom-color: var(--ham-input-error); background: var(--ham-input-error); }
.q-field--error .q-field__bottom, .q-field--error .q-field__messages { color: var(--ham-error-text); }
.q-field__native, .q-field__input, .q-field__prefix, .q-field__suffix { font-size: 16px; font-weight: 500; color: var(--ham-input-text); }
.q-field__native::placeholder, .q-field__input::placeholder { color: var(--ham-placeholder); opacity: 1; }
.q-field__bottom { padding: 4px 0 0 0; font-size: 12px; font-weight: 500; color: var(--ham-fg-label); }
.q-field--readonly .q-field__control { background: transparent; }
.q-field--readonly .q-field__control:before { border-bottom-color: transparent; }
.q-field--disabled .q-field__control > div { opacity: .4 !important; }
.q-field__marginal { color: var(--ham-input-line); }

.q-checkbox__bg { border: 2px solid var(--ham-check) !important; border-radius: 3px; background: transparent !important; }
.q-checkbox__svg { color: var(--ham-check) !important; }
.q-radio__bg { color: var(--ham-check); }
.q-radio__outer-path { stroke: var(--ham-check); }
.q-checkbox__label, .q-radio__label { color: var(--ham-fg); font-size: 14px; }
.q-checkbox.disabled, .q-radio.disabled { opacity: .4 !important; }

.q-tabs { color: var(--ham-fg); }
.q-tabs .q-tab { min-height: 30px; padding: 0 20px; text-transform: uppercase; }
.q-tab__label { font-size: 15px; font-weight: 500; letter-spacing: .32px; padding-bottom: 8px; }
.q-tab--active .q-tab__label { font-weight: 700; }
.q-tab__indicator { height: 5px; color: var(--ham-tab-active); background: var(--ham-tab-active); opacity: 1; }
.q-tab:not(.q-tab--active):hover .q-tab__indicator { opacity: 1; transform: none; background: var(--ham-tab-hover); }
.q-tab:not(.q-tab--active) .q-tab__indicator { opacity: 0; }
.q-tab .q-focus-helper { display: none; }
.q-tabs.ham-tabs { padding-left: 16px; border-bottom: 1px solid var(--ham-border); }

.q-card { background: var(--ham-bg); color: var(--ham-fg); border: 1px solid var(--ham-border); border-radius: 12px; box-shadow: none; }
.q-card.ham-surface { background: var(--ham-surface); border: none; }
.q-separator { background: var(--ham-border); }

.q-table__container, .q-table__card { background: var(--ham-bg); color: var(--ham-fg); border: 1px solid var(--ham-border);
  border-radius: 6px; box-shadow: none; }
.q-table thead tr th { background: var(--ham-surface); color: var(--ham-fg-strong); font-size: 14px; font-weight: 600; }
.q-table tbody td { font-size: 14px; }
.q-table th, .q-table td, .q-table thead, .q-table tr { border-color: var(--ham-border); }
.q-table tbody tr.selected td, .q-table tbody tr.selected { background: var(--ham-select-bg); }
.q-table tbody tr:hover td { background: var(--ham-tran-bw5); }
td.ham-row-error, tr.ham-row-error td { background: var(--ham-negative-tint); }
td.ham-row-warning, tr.ham-row-warning td { background: var(--ham-warning-tint); }
td.ham-row-ok, tr.ham-row-ok td { background: var(--ham-positive-tint); }
td.ham-row-info, tr.ham-row-info td { background: var(--ham-info-tint); }

.q-menu, .q-select__dialog { background: var(--ham-bg); color: var(--ham-fg); border: 1px solid var(--ham-border); box-shadow: 0 4px 12px var(--ham-tran-bw15); }
.q-item.q-manual-focusable--focused > .q-focus-helper, .q-item--active { background: var(--ham-select-bg); color: var(--ham-fg-strong); }

.q-drawer:has(> .ham-nav), .q-drawer__content.ham-nav { background: var(--ham-nav-bg) !important; color: #FFFFFF; }
.ham-nav-logo { height: 70px; display: flex; align-items: center; padding-left: 18px; color: #FFFFFF;
  font-family: var(--ham-font-title); font-weight: 600; font-size: 20px; letter-spacing: 3px; }
.ham-nav-item { height: 70px; width: 100%; display: flex; align-items: center; gap: 12px; padding: 0 17px 0 15px; color: #FFFFFF !important;
  text-decoration: none; border-left: 3px solid transparent; font-size: 14px; font-weight: 600; letter-spacing: .32px;
  text-transform: uppercase; cursor: pointer; }
.ham-nav-item i { color: var(--ham-nav-accent); width: 30px; font-size: 22px; text-align: center; }
.ham-nav-item:hover { background: var(--ham-nav-hover); }
.ham-nav-item--active { background: var(--ham-nav-hover); border-left-color: var(--ham-nav-accent); }
.ham-nav-item--active i { color: #FFFFFF; }
"""

_installed = False


def _css() -> str:
    tokens = "\n".join(line for line in TOKENS_CSS.read_text(encoding="utf-8").splitlines()
                       if not line.lstrip().startswith("@import"))
    return tokens + SEMANTIC_CSS + COMPONENT_CSS


def _install_once() -> None:
    global _installed
    if _installed:
        return
    _installed = True
    if FONT_DIR.is_dir():
        app.add_static_files("/ham-fonts", FONT_DIR)
    if FA_DIR.is_dir():
        app.add_static_files("/ham-fa", FA_DIR)
    for cls in (ui.input, ui.number, ui.select, ui.textarea):
        cls.default_props("filled")
    ui.tabs.default_classes("ham-tabs w-full").default_props("align=left")


def apply_theme(dark: bool | None = False) -> ui.dark_mode:
    """Apply the theme to the current page. Call at the top of every page / the root function.

    ``dark``: False = light, True = dark, None = follow the OS. Returns the ``ui.dark_mode``
    element; call ``.toggle()``, ``.enable()`` or ``.disable()`` on it to switch at runtime.
    """
    _install_once()
    ui.add_head_html(f'<link rel="stylesheet" href="{FONT_AWESOME_CSS}">')
    ui.add_css(_css())
    return ui.dark_mode(dark)


def icon_name(name: str, style: str = "regular") -> str:
    """Quasar icon string for a Font Awesome 6 icon ('regular' falls back to 'solid' when not free)."""
    if name.startswith("fa-"):
        return name
    if style == "regular" and FA_REGULAR and name not in FA_REGULAR:
        style = "solid"
    return f"fa-{style} fa-{name}"


def button(text: str, variant: str = "secondary", *, icon: str | None = None, size: str = "medium",
           on_click: Callable | None = None) -> ui.button:
    """Brand button: variant = primary | secondary | ghost | text | danger; size = large | medium | small | tiny."""
    b = ui.button(text, on_click=on_click, color=None, icon=icon_name(icon) if icon else None)
    b.props("unelevated").classes(f"ham-btn ham-btn--{variant}")
    if size != "medium":
        b.classes(f"ham-btn--{size}")
    return b


def title(text: str, size: str = "xl") -> ui.label:
    """Page title in Outfit: size = xxl | xl | l | m | s."""
    return ui.label(text).classes(f"ham-title-{size}")


def field(label: str, element_factory: Callable[[], ui.element], helper: str = "") -> ui.element:
    """Label above the input (Inputs spec). Example: ham.field("Sales order", lambda: ui.input(placeholder="SO-..."))."""
    with ui.column().classes("gap-1 w-full"):
        ui.label(label).classes("ham-input-label")
        el = element_factory().classes("w-full")
        if helper:
            el.props(f'hint="{helper}"')
    return el


def chip(text: str, icon: str | None = "xmark", on_click: Callable | None = None) -> ui.chip:
    c = ui.chip(text, icon=icon_name(icon) if icon else None, on_click=on_click, color=None)
    return c.classes("ham-chip").props("square")


def nav_drawer(items: list[tuple[str, str, str]], active: str | None = None, logo: str = "HAMILTON",
               width: int = 220) -> ui.left_drawer:
    """Left global nav. ``items`` = [(label, fa_icon, path)]; ``active`` = path of the current page.

    Use the returned drawer as a context manager to add extra content below the items.
    """
    drawer = ui.left_drawer(value=True, fixed=True).classes("ham-nav p-0").props(f"width={width} :breakpoint=0")
    with drawer:
        ui.html(f'<div class="ham-nav-logo">{logo}</div>', sanitize=False)
        for label, icon, path in items:
            cls = "ham-nav-item ham-nav-item--active" if path == active else "ham-nav-item"
            with ui.link(target=path).classes(cls):
                ui.html(f'<i class="{icon_name(icon, "solid")}"></i>', sanitize=False)
                ui.label(label)
    return drawer


def dark_mode_button(dark: ui.dark_mode) -> ui.button:
    """Ghost button that toggles light/dark mode."""
    b = button("Light mode" if dark.value else "Dark mode", "ghost", icon="moon")

    def flip() -> None:
        dark.toggle()
        b.text = "Light mode" if dark.value else "Dark mode"

    b.on_click(flip)
    return b


def demo(dark: bool | None = False) -> None:
    def page(name: str) -> None:
        mode = apply_theme(dark)
        nav_drawer([("Inputs", "file-import", "/"), ("Review", "eye", "/review"),
                    ("Settings", "gear", "/settings")], active={"Inputs": "/"}.get(name, f"/{name.lower()}"))
        with ui.row().classes("w-full items-center"):
            title("Wiring Diagram Builder" if name == "Inputs" else name)
            ui.space()
            dark_mode_button(mode)
        if name != "Inputs":
            return
        with ui.card().classes("w-full p-5"):
            with ui.grid(columns=2).classes("w-full gap-x-5 gap-y-3"):
                field("Sales order", lambda: ui.input(placeholder="e.g. SO-283791"), "Required")
                field("Quantity", lambda: ui.input(value="abc").props('error error-message="Enter a whole number"'))
                field("Platform", lambda: ui.select(["Hamilton STAR", "Hamilton VANTAGE", "Microlab Prep"],
                                                    value="Hamilton STAR"))
                field("Circuits", lambda: ui.number(value=1, min=1, max=16))
                field("Read only", lambda: ui.input(value="Read only value").props("readonly"))
                field("Disabled", lambda: ui.input(value="Disabled").props("disable"))
            with ui.row().classes("gap-6"):
                ui.checkbox("Include UPS")
                ui.checkbox("Show labels", value=True)
                ui.checkbox("Disabled").props("disable")
                ui.radio(["Single phase", "Three phase"], value="Single phase").props("inline")
        with ui.tabs() as tabs:
            ui.tab("Devices")
            ui.tab("Circuits")
            ui.tab("Review")
        with ui.tab_panels(tabs, value="Devices").classes("w-full bg-transparent"):
            with ui.tab_panel("Devices").classes("p-0 pt-3"):
                rows = [{"device": "Pipetting arm", "circuit": "A1", "status": "OK"},
                        {"device": "Heater shaker", "circuit": "A2", "status": "Warning"},
                        {"device": "Chiller", "circuit": "B1", "status": "Overload"}]
                table = ui.table(rows=rows, columns=[{"name": k, "label": k.title(), "field": k, "align": "left"}
                                                     for k in ("device", "circuit", "status")]).classes("w-full")
                table.add_slot("body", r'''<q-tr :props="props" :class="props.row.status === 'Overload' ? 'ham-row-error'
                    : props.row.status === 'Warning' ? 'ham-row-warning' : ''">
                    <q-td v-for="col in props.cols" :key="col.name" :props="props">{{ col.value }}</q-td></q-tr>''')
        with ui.row().classes("gap-2"):
            chip("Platform: STAR")
            chip("Region: EU")
        with ui.row().classes("w-full justify-end gap-2"):
            button("Cancel", "text")
            button("Export CSV", "ghost", icon="file-csv")
            button("Validate", icon="circle-check")
            button("Disabled", "primary").disable()
            button("Generate", "primary", icon="file-export", on_click=lambda: ui.notify("Generated"))

    ui.page("/")(lambda: page("Inputs"))
    ui.page("/review")(lambda: page("Review"))
    ui.page("/settings")(lambda: page("Settings"))


if __name__ in {"__main__", "__mp_main__"}:
    import sys
    demo(True if "--dark" in sys.argv else False)
    ui.run(title="One Hamilton - NiceGUI theme demo", native="--native" in sys.argv, host="127.0.0.1",
           port=int(next((a.split("=")[1] for a in sys.argv if a.startswith("--port=")), 8080)),
           reload=False, show="--no-show" not in sys.argv)
