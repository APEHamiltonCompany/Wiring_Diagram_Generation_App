# One Hamilton Software UI Guide (restyling template)

A self-contained reference for bringing any internal tool's UI in line with the
**One Hamilton Software Style Guide**. Give this file (plus the matching theme file)
to a developer or an AI assistant and it has everything needed to restyle an app.

| File | Use it for |
|---|---|
| `HAMILTON_SOFTWARE_UI_GUIDE.md` | This spec: rules, tokens, typography, icons, restyle checklist |
| `hamilton_qt_theme.py` | **PySide6 (recommended for desktop tools)**: `apply_theme(app, mode)`, light + dark, rounded corners, Font Awesome icons (section 8a) |
| `hamilton_nicegui_theme.py` | **NiceGUI** (web UI, or desktop window via `native=True`): `apply_theme(dark)`, light + dark (section 8b) |
| `hamilton_tk_theme.py` | Drop-in Tkinter/ttk theme: `apply_theme(root)`, light only (section 8) |
| `hamilton-tokens.css` | Web projects: CSS custom properties (light + dark) and title classes |
| `fonts/` | Outfit and Roboto Flex (SIL Open Font License, licence files included); loaded by the Qt and NiceGUI themes, so nothing needs installing |
| `fontawesome/` | Font Awesome Free 6.7.2: `css/all.min.css`, `webfonts/`, `svgs/regular` (163) and `svgs/solid` (1,402), `LICENSE.txt`. Served locally by the NiceGUI theme (works offline); SVGs usable in any toolkit |

Run any theme file directly for a demo (`python hamilton_qt_theme.py [--dark]`,
`python hamilton_nicegui_theme.py [--dark] [--native]`).

---

## 1. Sources and status

- Brand portal (Hamilton SSO): <https://one.hamiltoncompany.com/brands/5/one-hamilton>
  → Hamilton Brand Design Guideline → More → **Software Style Guide**
  (<https://one.hamiltoncompany.com/document/141#/-/software-style-guide>).
- One Hamilton UX MCP server (`one-ham-ux-mcp`): `https://onehamiltonuxmcp.hamiltoncompany.com`
  (SSO). Gives AI assistants exact component specs, design tokens and compliance reviews.
  Add in Abacus AI CLI with `/mcp add one-ham-ux-mcp https://onehamiltonuxmcp.hamiltoncompany.com`.
  When it is available, prefer it over this file for component details.
- Component gallery (rendered components, SSO): <https://nice-meadow-09acfa210.5.azurestaticapps.net>
- Icon questions: Brett Taylor (brett.taylor@hamiltoncompany.com), per the style guide.

Captured December 1, 2026 from the Colors, Typography, Icons, Components and MCP
Instructions pages. Colors page last modified Nov 18, 2025; Typography Nov 20, 2025;
Components Dec 18, 2025.

**Component coverage:** only **Button, Chips, Inputs - Forms, Navigation and Tabs** have
content (section 7). Accordions, Containers, Date Pickers, Filters, Menus, Message bars,
Modals - Popovers, Pagination, Statuses, Steppers and Toggle - Switch are empty placeholders
on the site ("Be patient as we build out the components"). For those, use the derived roles
in section 6. **Not captured:** Supporting colors (images only) and the full icon list.

---

## 2. Core rules (official)

1. Use only the palette below. Software colors are the brand colors plus an expanded set for UI needs.
2. Colors have light and dark variants. If a color has no dark variant, use it as is in both modes.
   Grayscale has no dark variant.
3. **Outfit** is for page titles only. Everything else uses **Roboto Flex**.
4. Icons come from **Font Awesome**, style **regular**. **Duotone** is allowed only in the left
   navigation and on large button cards, nowhere else.
5. **Do not** use icons from the general Hamilton Brand Guides in software; they were not made for it.
6. Supporting colors are for charts/graphs and rare places that must differ strongly from the core colors.

---

## 3. Color tokens

### 3.1 Core

| Token | Light | Dark |
|---|---|---|
| primary-blue | `#1C2D57` | `#0080CF` |
| hamilton-blue | `#1C2D57` | (none, use light) |
| ham-secondary-1 | `#0069AA` | `#0080CF` |
| ham-secondary-2 | `#0092D3` | `#0091D1` |
| ham-secondary-3 | `#00858F` | `#00ADBA` |
| ham-secondary-4 | `#009988` | `#00C2AC` |
| enable-green | `#00F091` | `#00F091` |

### 3.2 Grayscale (both modes)

| Token | Hex |
|---|---|
| Black | `#000000` |
| grayscale-900 | `#161616` |
| grayscale-800 | `#323232` |
| grayscale-700 | `#484848` |
| grayscale-600 | `#636363` |
| grayscale-500 | `#636363` (same as 600 in the guide) |
| grayscale-400 | `#A0A0A0` |
| grayscale-300 | `#BABABA` |
| grayscale-200 | `#DBDBDB` |
| grayscale-100 | `#F2F2F2` |
| White | `#FFFFFF` |

### 3.3 Status

| Token | Light | Dark |
|---|---|---|
| negative | `#D11313` | `#EF0B0B` |
| positive | `#1BC300` | `#21EC00` |
| warning | `#FFB800` | `#FFD600` |

Instrument states ("Voyager"):

| Token | Light | Dark |
|---|---|---|
| input-required | `#27656C` | `#56D1DF` |
| running | `#2E7922` | `#51D73B` |
| idle | `#636363` | `#A0A0A0` |
| offline | `#636363` | `#A0A0A0` |
| not-connected | `#808080` | `#A0A0A0` |
| maintenance | `#DE8F17` | `#FFA41B` |

### 3.4 Text

| Token | Light | Dark |
|---|---|---|
| base | `#000000` | `#FFFFFF` |
| base2 | `#161616` | `#DBDBDB` |
| base3 | `#323232` | `#BABABA` |
| base4 | `#636363` | `#A0A0A0` |
| white / inverse | `#FFFFFF` | `#000000` |
| text link | `#1C2D57` | `#0080CF` |

### 3.5 Transparency

Black overlays in light mode, white overlays in dark mode. Use them for hover, pressed,
dividers and scrims.

| Token | Light (black at) | Dark (white at) |
|---|---|---|
| tran-bw3 | 0.03 `#00000008` | 0.02 `#FFFFFF05` |
| tran-bw5 | 0.05 `#0000000D` | 0.05 `#FFFFFF0D` |
| tran-bw8 | 0.08 `#00000014` | 0.08 `#FFFFFF14` |
| tran-bw10 | 0.10 `#0000001A` | 0.10 `#FFFFFF1A` |
| tran-bw15 | 0.15 `#00000026` | 0.15 `#FFFFFF26` |
| tran-bw20 | 0.20 `#00000033` | 0.20 `#FFFFFF33` |
| tran-bw25 | 0.25 `#00000040` | 0.25 `#FFFFFF40` |
| tran-bw30 | 0.30 `#0000004D` | 0.30 `#FFFFFF4D` |
| tran-bw35 | 0.35 `#00000059` | 0.35 `#FFFFFF59` |
| tran-bw40 | 0.40 `#00000066` | 0.40 `#FFFFFF66` |
| tran-bw45 | 0.45 `#00000073` | 0.45 `#FFFFFF73` |
| tran-bw50 | 0.50 `#00000080` | 0.50 `#FFFFFF80` |
| tran-bw70 | 0.70 `#000000B3` | 0.70 `#FFFFFFB3` |
| tran-bw80 | 0.80 `#000000CC` | 0.80 `#FFFFFFCC` |

Hex with alpha is `#RRGGBBAA` (web). WPF/XAML uses `#AARRGGBB`, so swap the order there.
Toolkits without alpha (Tkinter) must flatten the overlay onto the background color;
`hamilton_tk_theme.blend()` does that.

---

## 4. Typography

### 4.1 Page titles: Outfit, weight 600, letter spacing 0.32px

| Size | Font size | Line height |
|---|---|---|
| XX Large | 30px | 40px |
| X Large | 24px | 32px |
| Large | 20px | 24px |
| Medium | 17px | 24px |
| Small | 15px | 20px |

Default title color: text base `#000000` on `#FFFFFF`.

### 4.2 Body: Roboto Flex

Weights: light 250, regular 400, medium 500, semibold 600, bold 700, heavy 800.
The guide does not give body sizes; the theme uses 14px body and 12px small (derived).

### 4.3 Getting the fonts

- Both are free Google Fonts: Outfit <https://fonts.google.com/specimen/Outfit>,
  Roboto Flex <https://fonts.google.com/specimen/Roboto+Flex>.
- Web: the `@import` in `hamilton-tokens.css`, or self-host.
- Desktop: install on the machine, or bundle with the app. Tkinter only sees installed
  fonts; `hamilton_tk_theme.py` falls back to Segoe UI if they are missing.
- Tkinter sizes: a negative size means pixels (`size=-24` = 24px). Positive is points.

---

## 5. Icons

- Font Awesome, **regular** style. **Duotone** only for left nav and large button cards.
- The approved set is on the Icons page (with a Download button). Examples from it:
  `arrow-down/up/left/right`, `chevron-*`, `bell`, `calendar-days`, `camera`,
  `circle-check`, `circle-info`, `circle-xmark`, `circle-play/pause/stop`, `close`,
  `copy`, `eye`, `file-csv`, `file-pdf`, `file-xls`, `file-export`, `file-import`,
  `folder`, `folder-open`, `gear` (duotone), `house`, `bars-filter`, `location-dot`,
  plus Hamilton custom icons such as `asset-labware`, `asset-plate`, `droplet`, `flask`.
- If an icon is missing, ask Brett Taylor rather than picking one from the brand guides.
- Font Awesome **Free** is bundled in `Hamilton_branding_templates/fontawesome/` (regular style has only 163 icons
  in the free set; the rest are solid). Duotone and the full regular set need Font Awesome Pro.
- Desktop: PySide6 uses qtawesome (bundles FA6 Free) or load `fontawesome/svgs/...` with `QIcon`;
  Tkinter: convert the SVGs to PNG at 1x/2x and load with `tk.PhotoImage`. Tint icons with text colors (base3/base4) or primary-blue.

---

## 6. Applying it: semantic roles

Map UI roles to tokens like this. Roles marked *derived* are not in the captured guide.

| UI role | Light-mode value |
|---|---|
| Window / page background | White `#FFFFFF` |
| Panel / surface / table header | grayscale-100 `#F2F2F2` |
| Divider, subtle border | grayscale-200 `#DBDBDB` |
| Input border | grayscale-300 `#BABABA` *derived* |
| Disabled text | grayscale-400 `#A0A0A0` *derived* |
| Primary text | base2 `#161616` |
| Secondary / helper text | base4 `#636363` |
| Titles | base `#000000`, Outfit |
| Primary action (fill) | `#1C2D57`, white label, hover `#495779` (section 7.1) |
| Secondary action | 2px `#1C2D57` stroke, no fill, hover black 8% (section 7.1) |
| Focus (inputs) | bottom border `#009988` (section 7.3) |
| Selection background | ham-secondary-2 at 15% *derived* |
| Hover / pressed overlay | tran-bw5 / tran-bw10 |
| App navigation | Left global nav in Hamilton blue (section 7.5); a top header bar is *derived* |
| Error | negative `#D11313` |
| Success | positive `#1BC300`; as text on white use a darker shade (theme: 35% black) for contrast *derived* |
| Warning | warning `#FFB800`; as text on white use a darker shade (theme: 40% black) *derived* |
| Row highlight (error / warning / ok / info) | status color at 12-18% over white *derived* |
| Accent / "enabled" indicator | enable-green `#00F091` (fills, not text: low contrast) |

**Dark mode** *derived*: the guide gives dark variants for colors and components but no page
background. The Qt and NiceGUI themes use grayscale-900 `#161616` for the page, white 5% for
surfaces and white 15% for borders; the left nav stays Hamilton blue (official).

### 6.1 Replacing typical hard-coded colors

| Commonly found | Replace with |
|---|---|
| `"gray"`, `#888`, `#666` helper text | base4 `#636363` (`Muted.TLabel`) |
| `#c62828`, `#d32f2f`, `red` | negative `#D11313` |
| `#2e7d32`, `green` | positive text shade (`Positive.TLabel`) |
| `#b26a00`, `#f57c00`, `orange` | warning text shade (`Warning.TLabel`) |
| `#1565c0`, `blue` | ham-secondary-1 `#0069AA` |
| `#6a1b9a`, purple | ham-secondary-3 `#00858F` (no purple in palette) |
| `#f8d7da` pink row | negative tint (`error` tree tag) |
| `#fff2cc`, `#ffe0b2` yellow/orange row | warning tint (`warning` tree tag) |
| `#e2f0d9` green row | positive tint (`ok` tree tag) |
| `Consolas` | keep monospace for logs/code (Cascadia Mono / Consolas); not specified by the guide |

---

## 7. Components (official specs)

### 7.1 Buttons

**General rules**
- Labels are **UPPERCASE**, weight 600, letter spacing 0.32px. Labels never wrap.
- **One primary button per screen.** Every screen with buttons needs a primary call to action;
  extra actions use secondary or ghost buttons.
- In forms, the primary button is **on the right**, other buttons float to its left.
- The primary button is at least as large as the other buttons.
- Desktop: natural width, never full width, never centered across the screen/container.
- Buttons are for actions, never for navigation, and never act as radio toggles.
- Icons are optional, go on the **left** by default, and must convey the action.
- Group many footer buttons logically; dividers can separate groups.

**Square button sizes** (apply to primary, secondary and ghost)

| Size | Height | Font | Radius |
|---|---|---|---|
| XX Large | 60px | 17px / 600 | 12px |
| X Large | 50px | 17px / 600 | 12px |
| Large | 40px | 15px / 600 | 8px |
| Medium (desktop default) | 36px | 15px / 600 | 6px |
| Small | 32px | 13px / 600 | 6px |
| Tiny | 28px | 13px / 600 | 6px |

**Colors**

| Variant | State | Light mode | Dark mode |
|---|---|---|---|
| Primary | default | surface `#1C2D57`, label `#FFFFFF`, icon `#00F091` | surface `#1FA9FF`, label/icon `#1C2D57` |
| Primary | hover | surface `#495779`, label `#FFFFFF`, icon `#00F091` | surface `#4CBAFF`, label/icon `#1C2D57` |
| Primary | disabled | everything at 40% opacity | everything at 40% opacity |
| Secondary | default | 2px stroke `#1C2D57`, label/icon `#1C2D57`, no background | stroke `#1FA9FF` (from image) |
| Secondary | hover | as default + surface black 8% | |
| Ghost | default | 2px stroke `#A0A0A0`, label/icon `#1C2D57`, no background | |
| Ghost | hover | as default + surface black 5% | |
| Secondary / Ghost | disabled | 40% opacity | |

Ghost = "less prominent than secondary, more than a text link".

**Other button types**
- **Round**: icon only (never a label); styles primary, soft, outline; sizes 60/50/40/36/32/28px.
  Used for favorites, header utilities and table-row actions. Prefer "soft" when many appear.
  Keep table-row actions few; put the rest in a menu. Pair with a tooltip.
- **Utility** buttons: single size, 40px.
- **Pill**: mobile only; same sizes as square buttons with rounded ends.
- **Card buttons**: large navigation cards (duotone icons, used in groups, navigation only);
  radio cards (2-3 options, max 5, radio indicator top-left); small navigation cards
  (regular icons, max 2 lines of text).

### 7.2 Chips

| Spec | Filter chip | Attribute chip |
|---|---|---|
| Purpose | Show selected filters in the filter bar | Non-actionable label for a value |
| Height | 28px | 28px |
| Padding | 8px | 8px |
| Gap (icon/text) | 6px | |
| Font | 14px / 500, spacing 0 | 14px / 500, spacing 0 |
| Icon | 15x15px `#1C2D57` | |
| Light default | 1px stroke black 25%, no background | (image only) |
| Light hover | stroke black 25%, background black 5% | |
| Dark | stroke white 25%; hover background white 5% | |
| Disabled | 40% opacity | 40% opacity |

Attribute chips may use different background colors to call out specific values.

### 7.3 Inputs and forms

**Text box**

| Spec | Value |
|---|---|
| Height | 44px |
| Border radius | 6px |
| Left/right padding | 6px |
| Label to box / box to helper gap | 4px |
| Label | 14px / 500, spacing 0, color `#484848` |
| Input text / placeholder | 16px / 500, spacing 0; text `#161616`, placeholder `#636363` |
| Helper text | 12px / 500, spacing 0, color `#484848` |

| State | Light mode | Dark mode |
|---|---|---|
| Default | background black 8%, **bottom border only** 2px `#1C2D57` | background white 15%, bottom 2px `#1FA9FF`; text/label `#DBDBDB` |
| Focus | bottom border 2px `#009988` | bottom 2px `#00E0C6`; no placeholder while focused |
| Active (filled) | bottom 2px `#1C2D57`, text `#161616` | bottom 2px `#1FA9FF`, text `#FFFFFF` |
| Error | bottom 2px `#D11313`, helper text and icon `#D11313` | bottom 2px `#FF6E6E`, helper `#FF6E6E` |
| Read only | no border, no background | no border, no background, text `#FFFFFF` |
| Disabled | 40% opacity | 40% opacity |

**Checkboxes** (sizes small, medium, large; always with a label to the right, middle aligned)

| State | Light mode | Dark mode |
|---|---|---|
| Default | 2px border `#1C2D57`, no background | 2px border `#1FA9FF` |
| Hover | border + background black 5% | border + background black 5% |
| Selected | border `#1C2D57`, **check icon `#1C2D57`, no fill** | border/icon `#1FA9FF` |
| Indeterminate | border + dash icon `#1C2D57` | |
| Disabled | 40% opacity | |

**Radio buttons** (medium = desktop, large = mobile)

| State | Light mode | Dark mode |
|---|---|---|
| Default | 3px stroke `#1C2D57`, no background | 3px stroke `#1FA9FF` |
| Hover | stroke + background black 8% | background white 15% |
| Selected | 3px stroke `#1C2D57`, dot `#1C2D57` | stroke/dot `#1FA9FF` |
| Disabled | 40% opacity | |

A "check radio" variant (checkmark instead of a dot) is used inside radio card buttons.

**Search box**: 40px high, fully rounded (pill), background black 8%, text 17px / 400,
spacing 0.32px, 16px left padding, round primary search button on the right (8px inset).
Placeholder "Search" disappears on focus; a clear (X) icon appears once a term is entered.

### 7.4 Tabs

**Underline tabs (primary)**
- Height 30px; 20px horizontal padding; 8px gap between label and underline.
- Labels UPPERCASE, 15px, weight 500 default/hover and **700 active**, spacing 0.32px, `#161616`.
- Underline 5px, drawn outside the label box: none (non-active), `#1C2D57` (hover),
  `#00858F` (active). Dark mode: hover `#1FA9FF`, active `#00BECC`.
- The tab bar must be attached to the container that shows its content, never floating.
- Indent the tab bar from the container's left edge by at least the container padding
  (16, 20 or 32px) because containers have rounded corners.
- The guide states primary tabs sit on the right side of the container; its own examples show
  them left-indented. Follow the examples (left, indented) unless the design says otherwise.

**Button tabs (secondary)**
- Only in a secondary position, paired with an underline tab group. Need not attach to a container.
- Left or center aligned, never right.
- Light: default 1px stroke `#1C2D57`; hover + background black 8%; active background `#00858F`.
- Dark: hover stroke `#1FA9FF` + white 15%; active background `#00BECC`.

### 7.5 Navigation (left global nav, desktop)

- The left nav is the primary navigation. It uses **Hamilton blue in both light and dark mode**.
- Expanded and collapsed (icon-only) states, with a round collapse toggle on the nav edge.
- Logo area 70px high (white HAMILTON logo); page name sits to the right as the page title.
- Items 70px high, labels UPPERCASE white.
- Icons 35x30px, Font Awesome **duotone**, color `#01C678`.
- Hover: background white 15%. Active: background white 15% + 3px left border `#01C678`, icon white.
- Item spacing from the spec drawing: 6px icon-to-label gap, 8px between groups, 17.5px padding.

Note: `#01C678` is used by the nav spec but is not in the core palette (closest is
enable-green `#00F091`). Use `#01C678` for the nav as specified.

---

## 8. Tkinter / ttk quick start

```python
import tkinter as tk
from tkinter import ttk
from hamilton_tk_theme import apply_theme, nav_rail, style_tree_tags, style_text

root = tk.Tk()
apply_theme(root)
nav_rail(root, ["Dashboard", "Settings"], command=lambda i, name: print(name)).pack(side="left", fill="y")
page = ttk.Frame(root, padding=20)
page.pack(side="left", fill="both", expand=True)
ttk.Label(page, text="Inputs", style="PageTitle.TLabel").pack(anchor="w", pady=(0, 12))
ttk.Button(page, text="GENERATE", style="Primary.TButton").pack(anchor="e")
```

Styles provided:

| Widget | Styles |
|---|---|
| Labels | `TLabel`, `PageTitle.TLabel` / `Title.TLabel` (Outfit 24), `Heading.TLabel` (20), `Subheading.TLabel` (17), `InputLabel.TLabel`, `Helper.TLabel`, `Error.TLabel`, `Muted.TLabel`, `Small.TLabel`, `Link.TLabel`, `Positive/Negative/Warning.TLabel`, `Surface.TLabel` |
| Buttons (36px Medium) | `Primary.TButton`, `Secondary.TButton` (= plain `TButton`), `Ghost.TButton`, `Danger.TButton` (derived), `Text.TButton` (derived); prefix `Small.` for 32px-class, e.g. `Small.Primary.TButton` |
| Inputs | `TEntry`, `TCombobox`, `TSpinbox`: grey fill + 2px bottom border, teal on focus; call `entry.state(["invalid"])` for the red error state |
| Choices | `TCheckbutton` (2px border, check mark, no fill), `TRadiobutton` |
| Tabs | `TNotebook`: uppercase labels, 5px underline (hover blue, active teal), bold active |
| Navigation | `nav_rail(parent, items, command)`: official left nav; `header_bar()` is a derived alternative |
| Frames | `TFrame`, `Surface.TFrame`, `Nav.TFrame`, `Header.TFrame`, `TLabelframe` |
| Data | `Treeview` (+ `style_tree_tags(tree)` for `error`, `warning`, `ok`, `info`, `muted`, `error_text`, `accent_text`) |
| Other | `TScrollbar`, `TPanedwindow`, `TSeparator`, `TProgressbar` |
| Classic tk | `style_text(widget, mono=False)` for `tk.Text` / `tk.Listbox`; option-database defaults for Listbox, Text, Menu |

Fonts are in `hamilton_tk_theme.FONTS`. Colors are in `CORE`, `GRAY`, `STATUS`, `TEXT`,
`BUTTON`, `INPUT`, `TABS`, `NAV` (official) and `C` (semantic, partly derived).

**Write button and tab labels in UPPERCASE in your code**; ttk cannot transform text.
(`nav_rail` uppercases its items for you.)

Tkinter limits: no rounded corners (radius 6-12px is not possible), no shadows, no real
transparency (40% disabled states are pre-blended), no letter spacing, no button icons
unless you supply images. Only light mode is implemented in the Tk theme.

---

## 8a. PySide6 (Qt) quick start

`pip install PySide6 qtawesome`. Copy `hamilton_qt_theme.py` and `fonts/`.

```python
import sys
from PySide6.QtWidgets import QApplication, QLineEdit, QMainWindow
import hamilton_qt_theme as ham

app = QApplication(sys.argv)
ham.apply_theme(app, mode="system")          # "light" | "dark" | "system"; ham.toggle_mode() at runtime
win = QMainWindow()
nav = ham.NavRail([("Inputs", "file-import"), ("Settings", "gear")])   # left global nav
ham.label("Inputs", "title-xl")                                         # Outfit page title
ham.field("Sales order", QLineEdit(), helper="Required")                # label / input / helper
ham.button("Generate", "primary", icon_name="file-export")              # one primary per screen
```

| Hook | Values |
|---|---|
| `QPushButton` property `variant` | `primary`, `secondary` (default for every QPushButton), `ghost`, `text`, `danger` (derived) |
| `QPushButton` property `size` | `large` 40px, `medium` 36px (default), `small` 32px, `tiny` 28px |
| `QPushButton` property `role="chip"` | filter chip |
| `QLabel` property `role` | `title-xxl`, `title-xl`, `title-l`, `title-m`, `title-s`, `muted`, `small`, `input-label`, `helper`, `error`, `positive`, `warning`, `link`, `mono` |
| Input property `error=True` | red bottom border; at runtime use `ham.set_prop(widget, "error", True)` |
| `QFrame` property `role` | `card` (border, radius 12), `surface` (grey panel), `divider` |
| Colors in code | `ham.colors()["negative_tint"]` etc. for table cells / QPainter (follows the current mode) |
| Icons | `ham.icon("folder-open")` or `ham.set_icon(button, name)` (re-tinted on mode switch); FA6 regular, falls back to solid when the free set lacks it |

Handled automatically: uppercase + 0.32px letter spacing on buttons and tabs, bold active
tab, Outfit titles, Roboto Flex body (bundled fonts), 6px radii, 2px bottom-border inputs with
teal focus, check-mark checkboxes, 3px radios, tables, menus, scrollbars, Fusion base style.
Duotone icons (nav spec) need Font Awesome Pro; the theme uses solid icons in the nav instead.

## 8b. NiceGUI quick start

`pip install nicegui pywebview`. Copy `hamilton_nicegui_theme.py`, `hamilton-tokens.css`, `fonts/`.

```python
from nicegui import ui
import hamilton_nicegui_theme as ham

def root():
    dark = ham.apply_theme(dark=None)                  # call on every page; None = follow OS
    ham.nav_drawer([("Inputs", "file-import", "/"), ("Settings", "gear", "/settings")], active="/")
    ham.title("Inputs")
    ham.field("Sales order", lambda: ui.input(placeholder="SO-..."), helper="Required")
    ham.button("Generate", "primary", icon="file-export", on_click=lambda: ui.notify("Done"))
    ham.dark_mode_button(dark)

ui.run(root, native=True)                              # native=True opens a desktop window
```

- Buttons: `ham.button(text, variant, icon=, size=)`; chips: `ham.chip(text)`;
  titles: `ham.title(text, "xl")` or class `ham-title-xl`.
- Inputs (`ui.input/number/select/textarea`) get the filled style automatically; errors via
  Quasar props `error error-message="..."`. `ui.tabs` get underline tabs automatically.
- Text classes: `ham-muted`, `ham-input-label`, `ham-helper`, `ham-error`, `ham-positive`,
  `ham-warning`. Row tints: `ham-row-error|warning|ok|info`. Cards: `ui.card()`; grey panel: class `ham-surface`.
- Everything uses `var(--ham-*)`, so dark mode switches with `dark.toggle()`.
- Font Awesome is served from `Hamilton_branding_templates/fontawesome/` (falls back to the CDN only if that folder is missing).
  `ham.icon_name()` uses regular when the free set has the icon, otherwise solid.

---

## 9. Other platforms

- **Web (any framework):** link `hamilton-tokens.css`, set `data-theme="dark"` on `<html>` for dark
  mode, use `var(--ham-*)` everywhere. Set up tokens before building components.
- **WPF / WinUI:** put the hex values in a `ResourceDictionary` as `Color`/`SolidColorBrush`
  resources named after the tokens (alpha first: `#14000000` for tran-bw8). One dictionary per mode.
- **WinForms / Qt / others:** define one constants module from section 3, map semantic roles
  from section 6, and never hard-code hex values in views.

---

## 10. Restyle checklist

1. Find every hard-coded color, font and icon (`grep` for `#[0-9a-fA-F]{3,6}`, `foreground=`,
   `background=`, `font=`, color names).
2. Apply the theme/tokens globally first, before touching individual screens.
3. Replace each hard-coded value with a token or named style (section 6.1).
4. Page titles: Outfit, one of the five title sizes. All other text: Roboto Flex.
5. One primary button per screen, on the right of its group; others secondary or ghost.
   Button and tab labels UPPERCASE.
6. Inputs: grey fill with bottom border; label above (14px), helper/error text below (12px).
7. Status only via negative / positive / warning (or the instrument-state tokens).
8. Icons: Font Awesome regular; duotone only in left nav / large cards.
9. Check contrast: no enable-green, positive or warning as text on white.
10. Check disabled (40%), hover, focus and selected states for every interactive widget.
11. Compare against the component gallery or MCP server when available.

## 11. Prompt for an AI assistant

> Restyle the UI in `<path>` to the One Hamilton Software Style Guide described in
> `HAMILTON_SOFTWARE_UI_GUIDE.md`. Use `<hamilton_qt_theme.py | hamilton_nicegui_theme.py |
> hamilton_tk_theme.py | hamilton-tokens.css>` for all
> colors and fonts. Replace every hard-coded color/font with a token or named style per
> section 6.1, apply the component rules in section 7 (button hierarchy and uppercase labels,
> input states, tabs), keep behavior unchanged, and list any value you had to approximate.
> If `one-ham-ux-mcp` is connected, use it for component specs and run a compliance review.
