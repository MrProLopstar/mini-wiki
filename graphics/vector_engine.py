# -*- coding: utf-8 -*-
"""
Universal Micro-Vector Engine for Mini-Wiki.

Compiles a compact, human-readable vector DSL (~150-350 bytes per diagram) into:
1. High-detail ANSI/Unicode Terminal Art (smart box chars, line intersections, arrows, braille curves).
2. Modern, responsive dark-theme SVG with tooltips, gradients, and crisp vector paths.
"""

import math
import re
from typing import List, Tuple, Dict, Any, Optional

# ANSI Color codes for Terminal
ANSI_COLORS = {
    "cyan": "\033[36m",
    "yellow": "\033[33m",
    "green": "\033[32m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "red": "\033[31m",
    "white": "\033[37m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "gray": "\033[90m",
    "reset": "\033[0m"
}

# Matching Dark Theme SVG Colors
HEX_COLORS = {
    "cyan": "#58a6ff",
    "yellow": "#e3b341",
    "green": "#3fb950",
    "blue": "#1f6feb",
    "magenta": "#bc8cff",
    "red": "#f85149",
    "white": "#f0f6fc",
    "gray": "#8b949e",
    "dim": "#484f58",
    "dark": "#161b22",
    "bg": "#0d1117"
}

BOX_STYLES = {
    "single":  {"tl": "┌", "tr": "┐", "bl": "└", "br": "┘", "h": "─", "v": "│"},
    "double":  {"tl": "╔", "tr": "╗", "bl": "╚", "br": "╝", "h": "═", "v": "║"},
    "rounded": {"tl": "╭", "tr": "╮", "bl": "╰", "br": "╯", "h": "─", "v": "│"},
    "heavy":   {"tl": "┏", "tr": "┓", "bl": "┗", "br": "┛", "h": "━", "v": "┃"},
    "dashed":  {"tl": "┌", "tr": "┐", "bl": "└", "br": "┘", "h": "╌", "v": "╎"}
}

# Braille 2x4 sub-pixel matrix offsets
BRAILLE_BASE = 0x2800
BRAILLE_MAP = [
    [0x01, 0x08],  # row 0 (y%4 == 0)
    [0x02, 0x10],  # row 1 (y%4 == 1)
    [0x04, 0x20],  # row 2 (y%4 == 2)
    [0x40, 0x80]   # row 3 (y%4 == 3)
]

def xml_escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


class VectorCanvas:
    """Виртуальный двухмерный растровый буфер с поддержкой Unicode и пересечений"""
    def __init__(self, width: int = 75, height: int = 24):
        self.width = width
        self.height = height
        self.grid = [[' ' for _ in range(width)] for _ in range(height)]
        self.colors = [['' for _ in range(width)] for _ in range(height)]
        # Braille subpixel buffer: width*2, height*4
        self.braille_buf = [[0 for _ in range(width)] for _ in range(height)]

    def set_pixel(self, x: int, y: int, char: str, color_name: str = ''):
        if 0 <= x < self.width and 0 <= y < self.height:
            # Разрешение пересечений ортогональных линий
            prev = self.grid[y][x]
            new_char = char
            if prev in ('─', '═', '━') and char in ('│', '║', '┃'):
                new_char = '┼'
            elif prev in ('│', '║', '┃') and char in ('─', '═', '━'):
                new_char = '┼'
            
            self.grid[y][x] = new_char
            if color_name:
                self.colors[y][x] = color_name

    def draw_braille_dot(self, sub_x: int, sub_y: int, color_name: str = ''):
        cx = sub_x // 2
        cy = sub_y // 4
        if 0 <= cx < self.width and 0 <= cy < self.height:
            bit = BRAILLE_MAP[sub_y % 4][sub_x % 2]
            self.braille_buf[cy][cx] |= bit
            self.grid[cy][cx] = chr(BRAILLE_BASE + self.braille_buf[cy][cx])
            if color_name:
                self.colors[cy][cx] = color_name

    def draw_text(self, x: int, y: int, text: str, color_name: str = '', align: str = 'left'):
        if y < 0 or y >= self.height:
            return
        
        t_len = len(text)
        start_x = x
        if align == 'center':
            start_x = x - (t_len // 2)
        elif align == 'right':
            start_x = x - t_len

        for i, ch in enumerate(text):
            px = start_x + i
            if 0 <= px < self.width:
                self.grid[y][px] = ch
                if color_name:
                    self.colors[y][px] = color_name

    def draw_box(self, x: int, y: int, w: int, h: int, title: str = '', style: str = 'single', color_name: str = ''):
        if w < 2 or h < 2:
            return
        b = BOX_STYLES.get(style, BOX_STYLES['single'])

        # Углы
        self.set_pixel(x, y, b['tl'], color_name)
        self.set_pixel(x + w - 1, y, b['tr'], color_name)
        self.set_pixel(x, y + h - 1, b['bl'], color_name)
        self.set_pixel(x + w - 1, y + h - 1, b['br'], color_name)

        # Горизонтальные рёбра
        for i in range(x + 1, x + w - 1):
            self.set_pixel(i, y, b['h'], color_name)
            self.set_pixel(i, y + h - 1, b['h'], color_name)

        # Вертикальные рёбра
        for j in range(y + 1, y + h - 1):
            self.set_pixel(x, j, b['v'], color_name)
            self.set_pixel(x + w - 1, j, b['v'], color_name)

        # Заголовок блока
        if title:
            avail = w - 4
            t_cut = title[:avail] if len(title) > avail else title
            tx = x + max(1, (w - len(t_cut)) // 2)
            ty = y + (h // 2)
            self.draw_text(tx, ty, t_cut, color_name)

    def draw_line(self, x1: int, y1: int, x2: int, y2: int, arrow: bool = False, double_arrow: bool = False, color_name: str = ''):
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy

        curr_x, curr_y = x1, y1
        while True:
            # Определение символа линии
            if dy == 0:
                char = '─'
            elif dx == 0:
                char = '│'
            elif (sx > 0 and sy > 0) or (sx < 0 and sy < 0):
                char = '╲'
            else:
                char = '╱'

            # Начальная стрелка
            if double_arrow and curr_x == x1 and curr_y == y1:
                char = '◄' if sx > 0 else '►'
            # Конечная стрелка
            elif (arrow or double_arrow) and curr_x == x2 and curr_y == y2:
                if dx >= dy:
                    char = '►' if sx > 0 else '◄'
                else:
                    char = '▼' if sy > 0 else '▲'

            self.set_pixel(curr_x, curr_y, char, color_name)

            if curr_x == x2 and curr_y == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                curr_x += sx
            if e2 < dx:
                err += dx
                curr_y += sy

    def draw_bond(self, x1: int, y1: int, x2: int, y2: int, bond_type: str = 'single', color_name: str = ''):
        """Химическая связь: одинарная, двойная, тройная"""
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        char = '─'
        if bond_type == 'double':
            char = '═' if dy == 0 else '║'
        elif bond_type == 'triple':
            char = '≡'
        elif bond_type == 'wedge':
            char = '▲'
        elif bond_type == 'dash':
            char = '╍'

        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy
        cx, cy = x1, y1
        while True:
            self.set_pixel(cx, cy, char, color_name)
            if cx == x2 and cy == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                cx += sx
            if e2 < dx:
                err += dx
                cy += sy

    def draw_curve_braille(self, points: List[Tuple[int, int]], color_name: str = ''):
        """Плавная кривая через Unicode Braille subpixels (2x4 точки на символ)"""
        for i in range(len(points) - 1):
            x1, y1 = points[i]
            x2, y2 = points[i + 1]
            sx1, sy1 = x1 * 2, y1 * 4
            sx2, sy2 = x2 * 2, y2 * 4
            
            dx = abs(sx2 - sx1)
            dy = abs(sy2 - sy1)
            step_x = 1 if sx1 < sx2 else -1
            step_y = 1 if sy1 < sy2 else -1
            err = dx - dy

            cx, cy = sx1, sy1
            while True:
                self.draw_braille_dot(cx, cy, color_name)
                if cx == sx2 and cy == sy2:
                    break
                e2 = 2 * err
                if e2 > -dy:
                    err -= dy
                    cx += step_x
                if e2 < dx:
                    err += dx
                    cy += step_y

    def render_ansi(self) -> str:
        """Рендеринг в терминальный вывод с ANSI подсветкой"""
        lines = []
        for y in range(self.height):
            line_parts = []
            curr_col = ''
            for x in range(self.width):
                ch = self.grid[y][x]
                col = self.colors[y][x]
                if col != curr_col:
                    if curr_col:
                        line_parts.append(ANSI_COLORS['reset'])
                    if col and col in ANSI_COLORS:
                        line_parts.append(ANSI_COLORS[col])
                    curr_col = col
                line_parts.append(ch)
            if curr_col:
                line_parts.append(ANSI_COLORS['reset'])

            raw_str = "".join(line_parts).rstrip()
            lines.append(raw_str)

        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()

        return "\n".join(lines)


def compile_vector_to_ascii(dsl_code: str, width: int = 76, height: int = 24) -> str:
    """Компилирует DSL в терминальный арт"""
    canvas = VectorCanvas(width, height)

    for raw_line in dsl_code.strip().splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue

        tokens = re.findall(r'(?:[^\s"]+|"[^"]*"+)+', line)
        if not tokens:
            continue

        cmd = tokens[0].upper()

        try:
            # BOX x y w h [title] [style] [color]
            if cmd == 'BOX':
                x, y, w, h = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                title = ""
                style = "single"
                color = "cyan"
                for t in tokens[5:]:
                    t_clean = t.strip('"\'')
                    if t_clean in BOX_STYLES:
                        style = t_clean
                    elif t_clean in ANSI_COLORS or t_clean in HEX_COLORS:
                        color = t_clean
                    elif not title:
                        title = t_clean
                canvas.draw_box(x, y, w, h, title, style, color)

            # LINE x1 y1 x2 y2 [color]
            elif cmd == 'LINE':
                x1, y1, x2, y2 = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                col = tokens[5].strip('"\'') if len(tokens) > 5 else "gray"
                canvas.draw_line(x1, y1, x2, y2, arrow=False, color_name=col)

            # ARROW x1 y1 x2 y2 [color]
            elif cmd in ('ARROW', 'ARR'):
                x1, y1, x2, y2 = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                col = tokens[5].strip('"\'') if len(tokens) > 5 else "green"
                canvas.draw_line(x1, y1, x2, y2, arrow=True, color_name=col)

            # DOUBLE_ARROW / DARR x1 y1 x2 y2 [color]
            elif cmd in ('DARR', 'DOUBLE_ARROW'):
                x1, y1, x2, y2 = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                col = tokens[5].strip('"\'') if len(tokens) > 5 else "yellow"
                canvas.draw_line(x1, y1, x2, y2, double_arrow=True, color_name=col)

            # BOND x1 y1 x2 y2 [single|double|triple|wedge] [color]
            elif cmd == 'BOND':
                x1, y1, x2, y2 = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                b_type = tokens[5].strip('"\'') if len(tokens) > 5 else "single"
                col = tokens[6].strip('"\'') if len(tokens) > 6 else "white"
                canvas.draw_bond(x1, y1, x2, y2, b_type, col)

            # NODE / CIRCLE cx cy [label] [symbol] [color]
            elif cmd in ('NODE', 'CIRCLE'):
                cx, cy = int(tokens[1]), int(tokens[2])
                label = ""
                sym = "●"
                col = "yellow"
                for t in tokens[3:]:
                    t_clean = t.strip('"\'')
                    if t_clean in ("●", "○", "◉", "⊗", "⊕", "■", "▲"):
                        sym = t_clean
                    elif t_clean in ANSI_COLORS:
                        col = t_clean
                    elif not label:
                        label = t_clean
                canvas.set_pixel(cx, cy, sym, col)
                if label:
                    canvas.draw_text(cx + 2, cy, label, col)

            # TEXT x y "текст" [color] [align=left|center|right]
            elif cmd == 'TEXT':
                x, y = int(tokens[1]), int(tokens[2])
                txt = tokens[3].strip('"\'')
                col = "white"
                align = "left"
                for t in tokens[4:]:
                    t_clean = t.strip('"\'')
                    if t_clean in ('left', 'center', 'right'):
                        align = t_clean
                    elif t_clean in ANSI_COLORS:
                        col = t_clean
                canvas.draw_text(x, y, txt, col, align)

            # GRID x y cols rows w h [color]
            elif cmd == 'GRID':
                gx, gy, cols, rows, cw, ch = [int(v) for v in tokens[1:7]]
                col = tokens[7].strip('"\'') if len(tokens) > 7 else "gray"
                for r in range(rows):
                    for c in range(cols):
                        canvas.draw_box(gx + c * (cw - 1), gy + r * (ch - 1), cw, ch, style="single", color_name=col)

            # CURVE x1,y1 x2,y2 x3,y3... [color]
            elif cmd == 'CURVE':
                pts = []
                col = "cyan"
                for t in tokens[1:]:
                    if ',' in t:
                        px, py = map(int, t.split(','))
                        pts.append((px, py))
                    elif t in ANSI_COLORS:
                        col = t
                if len(pts) >= 2:
                    canvas.draw_curve_braille(pts, col)

            # POLY x1,y1 x2,y2 x3,y3... [color]
            elif cmd == 'POLY':
                pts = []
                col = "cyan"
                for t in tokens[1:]:
                    if ',' in t:
                        px, py = map(int, t.split(','))
                        pts.append((px, py))
                    elif t in ANSI_COLORS:
                        col = t
                for i in range(len(pts)):
                    p1 = pts[i]
                    p2 = pts[(i + 1) % len(pts)]
                    canvas.draw_line(p1[0], p1[1], p2[0], p2[1], color_name=col)

        except Exception:
            continue

    return canvas.render_ansi()


def compile_vector_to_svg(dsl_code: str, title: str = "Схема", width: int = 800, height: int = 360) -> str:
    """Компилирует компактный DSL в масштабируемый SVG"""
    elements = []
    defs = ["""
    <marker id="arr-green" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 8 5 L 0 9 z" fill="#3fb950"/>
    </marker>
    <marker id="arr-cyan" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 8 5 L 0 9 z" fill="#58a6ff"/>
    </marker>
    <marker id="arr-yellow" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 8 5 L 0 9 z" fill="#e3b341"/>
    </marker>
    """]

    sx = width / 75.0
    sy = height / 24.0

    for raw_line in dsl_code.strip().splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue

        tokens = re.findall(r'(?:[^\s"]+|"[^"]*"+)+', line)
        if not tokens:
            continue

        cmd = tokens[0].upper()

        try:
            if cmd == 'BOX':
                x, y, w, h = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                title_txt = ""
                col = "cyan"
                for t in tokens[5:]:
                    t_clean = t.strip('"\'')
                    if t_clean in HEX_COLORS:
                        col = t_clean
                    elif not title_txt and t_clean not in BOX_STYLES:
                        title_txt = t_clean

                stroke_c = HEX_COLORS.get(col, HEX_COLORS['cyan'])
                px, py, pw, ph = x * sx, y * sy, w * sx, h * sy
                elements.append(f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="6" fill="#161b22" stroke="{stroke_c}" stroke-width="2"/>')
                if title_txt:
                    elements.append(f'<text x="{px + pw/2:.1f}" y="{py + ph/2 + 5:.1f}" fill="#f0f6fc" font-family="system-ui, sans-serif" font-size="12" font-weight="600" text-anchor="middle">{xml_escape(title_txt)}</text>')

            elif cmd in ('LINE', 'ARROW', 'ARR', 'DARR', 'DOUBLE_ARROW'):
                x1, y1, x2, y2 = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                col = tokens[5].strip('"\'') if len(tokens) > 5 else "green"
                stroke_c = HEX_COLORS.get(col, HEX_COLORS['green'])
                px1, py1, px2, py2 = x1 * sx, y1 * sy, x2 * sx, y2 * sy
                
                marker = ''
                if cmd in ('ARROW', 'ARR'):
                    marker = f' marker-end="url(#arr-{col if col in ("green", "cyan", "yellow") else "green"})"'
                elif cmd in ('DARR', 'DOUBLE_ARROW'):
                    marker = ' marker-start="url(#arr-yellow)" marker-end="url(#arr-yellow)"'

                elements.append(f'<line x1="{px1:.1f}" y1="{py1:.1f}" x2="{px2:.1f}" y2="{py2:.1f}" stroke="{stroke_c}" stroke-width="2"{marker}/>')

            elif cmd == 'BOND':
                x1, y1, x2, y2 = int(tokens[1]), int(tokens[2]), int(tokens[3]), int(tokens[4])
                b_type = tokens[5].strip('"\'') if len(tokens) > 5 else "single"
                col = tokens[6].strip('"\'') if len(tokens) > 6 else "cyan"
                stroke_c = HEX_COLORS.get(col, HEX_COLORS['cyan'])
                px1, py1, px2, py2 = x1 * sx, y1 * sy, x2 * sx, y2 * sy

                if b_type == 'double':
                    dx = px2 - px1
                    dy = py2 - py1
                    length = math.hypot(dx, dy) or 1
                    ox = -dy / length * 3.0
                    oy = dx / length * 3.0
                    elements.append(f'<line x1="{px1+ox:.1f}" y1="{py1+oy:.1f}" x2="{px2+ox:.1f}" y2="{py2+oy:.1f}" stroke="{stroke_c}" stroke-width="1.8"/>')
                    elements.append(f'<line x1="{px1-ox:.1f}" y1="{py1-oy:.1f}" x2="{px2-ox:.1f}" y2="{py2-oy:.1f}" stroke="{stroke_c}" stroke-width="1.8"/>')
                else:
                    elements.append(f'<line x1="{px1:.1f}" y1="{py1:.1f}" x2="{px2:.1f}" y2="{py2:.1f}" stroke="{stroke_c}" stroke-width="2"/>')

            elif cmd in ('NODE', 'CIRCLE'):
                cx, cy = int(tokens[1]), int(tokens[2])
                label = ""
                col = "yellow"
                for t in tokens[3:]:
                    t_clean = t.strip('"\'')
                    if t_clean in HEX_COLORS:
                        col = t_clean
                    elif not label and t_clean not in ("●", "○", "◉", "⊗", "⊕"):
                        label = t_clean
                
                stroke_c = HEX_COLORS.get(col, HEX_COLORS['yellow'])
                pcx, pcy = cx * sx, cy * sy
                elements.append(f'<circle cx="{pcx:.1f}" cy="{pcy:.1f}" r="8" fill="#21262d" stroke="{stroke_c}" stroke-width="2.5"/>')
                if label:
                    elements.append(f'<text x="{pcx + 14:.1f}" y="{pcy + 4:.1f}" fill="#f0f6fc" font-family="system-ui, sans-serif" font-size="12">{xml_escape(label)}</text>')

            elif cmd == 'TEXT':
                x, y = int(tokens[1]), int(tokens[2])
                txt = tokens[3].strip('"\'')
                col = tokens[4].strip('"\'') if len(tokens) > 4 else "white"
                fill_c = HEX_COLORS.get(col, HEX_COLORS['white'])
                px, py = x * sx, y * sy
                elements.append(f'<text x="{px:.1f}" y="{py:.1f}" fill="{fill_c}" font-family="ui-monospace, monospace" font-size="12">{xml_escape(txt)}</text>')

            elif cmd == 'POLY':
                pts = []
                col = "cyan"
                for t in tokens[1:]:
                    if ',' in t:
                        px, py = map(int, t.split(','))
                        pts.append(f"{px * sx:.1f},{py * sy:.1f}")
                    elif t in HEX_COLORS:
                        col = t
                stroke_c = HEX_COLORS.get(col, HEX_COLORS['cyan'])
                pts_str = " ".join(pts)
                elements.append(f'<polygon points="{pts_str}" fill="none" stroke="{stroke_c}" stroke-width="2"/>')

            elif cmd == 'CURVE':
                pts = []
                col = "cyan"
                for t in tokens[1:]:
                    if ',' in t:
                        px, py = map(int, t.split(','))
                        pts.append((px * sx, py * sy))
                    elif t in HEX_COLORS:
                        col = t
                if len(pts) >= 2:
                    stroke_c = HEX_COLORS.get(col, HEX_COLORS['cyan'])
                    d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
                    for pt in pts[1:]:
                        d += f" L {pt[0]:.1f} {pt[1]:.1f}"
                    elements.append(f'<path d="{d}" fill="none" stroke="{stroke_c}" stroke-width="2"/>')

        except Exception:
            continue

    body = "\n  ".join(elements)
    defs_str = "\n".join(defs)

    return f"""<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
  <defs>
    {defs_str}
  </defs>
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="20" y="28" fill="#58a6ff" font-family="system-ui, sans-serif" font-size="15" font-weight="bold">{xml_escape(title)}</text>
  {body}
</svg>"""
