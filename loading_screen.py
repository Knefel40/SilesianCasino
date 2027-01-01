"""Lightweight themed loading overlays shared by the casino games."""

from __future__ import annotations

import math
import time
import tkinter as tk


THEMES = {
    "blackjack": {
        "background": "#071c18", "panel": "#0c4938", "accent": "#e4bd70",
        "soft": "#a9c2b7", "title": "BLACKJACK",
        "subtitle": "STÓŁ 21  ·  PRZYGOTOWUJĘ ROZDANIE", "symbol": "♠",
    },
    "double_exposure": {
        "background": "#071a1f", "panel": "#0d3d44", "accent": "#f0c869",
        "soft": "#8ad4d0", "title": "DOUBLE EXPOSURE",
        "subtitle": "STÓŁ 21  ·  OBIE KARTY KRUPIERA ODKRYTE", "symbol": "♦",
    },
    "baccarat": {
        "background": "#11090e", "panel": "#2a0e19", "accent": "#f0c869",
        "soft": "#d98996", "title": "BACCARAT",
        "subtitle": "PUNTO BANCO  ·  TASUJĘ BUT Z 8 TALII", "symbol": "♛",
    },
    "craps": {
        "background": "#071814", "panel": "#0d3528", "accent": "#f5dc93",
        "soft": "#72dfb3", "title": "CRAPS",
        "subtitle": "STÓŁ KOŚCIANY  ·  PRZYGOTOWUJĘ KOŚCI I TOR RZUTU", "symbol": "⚄",
    },
    "roulette": {
        "background": "#071c18", "panel": "#0d2b24", "accent": "#e4bd70",
        "soft": "#79a38e", "title": "RULETKA EUROPEJSKA",
        "subtitle": "PRZYGOTOWUJĘ KOŁO I STÓŁ", "symbol": "◉",
    },
    "astral": {
        "background": "#0b0c1e", "panel": "#12132b", "accent": "#d8c9ff",
        "soft": "#83d8f3", "title": "ASTRAL VAULT",
        "subtitle": "ŁADUJĘ KOSMICZNE BĘBNY", "symbol": "✦",
    },
    "golden_seam": {
        "background": "#101216", "panel": "#191a1d", "accent": "#f6d68b",
        "soft": "#b58a43", "title": "THE GOLDEN SEAM",
        "subtitle": "ROZGRZEWAM ZŁOTĄ ŻYŁĘ", "symbol": "⚒",
    },
    "poker": {
        "background": "#071c18", "panel": "#0d2b24", "accent": "#e4bd70",
        "soft": "#85aa9a", "title": "SILESIAN POKER",
        "subtitle": "PRZYGOTOWUJĘ STÓŁ TEXAS HOLD’EM", "symbol": "♠",
    },
    "mines": {
        "background": "#090d1c", "panel": "#151b32", "accent": "#72e8ff",
        "soft": "#a394ff", "title": "MINY",
        "subtitle": "SKANUJĘ POLE KRYPT I MIN", "symbol": "✥",
    },
    "crash": {
        "background": "#07101b", "panel": "#122036", "accent": "#56e6d3",
        "soft": "#6aa8ff", "title": "CRASH",
        "subtitle": "PRZYGOTOWUJĘ WYKRES LOTU", "symbol": "↗",
    },
    "horse_racing": {
        "background": "#09150f", "panel": "#15261a", "accent": "#e1bd69",
        "soft": "#67c99a", "title": "WYŚCIGI KONNE",
        "subtitle": "OTWIERAM PADOK I USTAWIAM KURSY", "symbol": "♞",
    },
    "plinko": {
        "background": "#07101b", "panel": "#122036", "accent": "#56e6d3",
        "soft": "#6aa8ff", "title": "PLINKO",
        "subtitle": "USTAWIAM PIRAMIDĘ I KIESZENIE", "symbol": "◉",
    },
    "lobby": {
        "background": "#080f1c", "panel": "#14243a", "accent": "#e4bd70",
        "soft": "#75d6b3", "title": "SILESIAN CASINO",
        "subtitle": "OTWIERAM LOBBY  ·  PRZYGOTOWUJĘ WSPÓLNY PORTFEL", "symbol": "♠",
    },
}


def show_loading_screen(root: tk.Misc, theme_name: str, *, duration_ms: int = 1350,
                        on_complete=None) -> tk.Frame:
    """Place an animated game-specific splash over a fully built Tk window."""
    theme = THEMES[theme_name]
    splash = tk.Frame(root, bg=theme["background"])
    splash.place(relx=0, rely=0, relwidth=1, relheight=1)
    canvas = tk.Canvas(splash, bg=theme["background"], highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    started = time.perf_counter()

    def render(progress: float, phase: float) -> None:
        if not splash.winfo_exists():
            return
        width = max(320, canvas.winfo_width(), root.winfo_width(), root.winfo_reqwidth())
        height = max(240, canvas.winfo_height(), root.winfo_height(), root.winfo_reqheight())
        cx, cy = width/2, height*.35
        canvas.delete("all")
        canvas.create_rectangle(0, 0, width, height, fill=theme["background"], outline="")
        for index in range(22):
            y = height*index/22
            canvas.create_line(0, y, width, y, fill=theme["panel"], width=1)
        for index in range(42):
            x = (index*7919 % 997)/997*width
            y = (index*3571 % 991)/991*height
            radius = 1 if index % 4 else 2
            glow = theme["accent"] if (index+int(phase*10)) % 7 == 0 else theme["soft"]
            canvas.create_oval(x-radius, y-radius, x+radius, y+radius,
                               fill=glow, outline="")

        radius = min(95, height*.14)
        if theme_name == "blackjack":
            card_w, card_h = radius*1.03, radius*1.36
            drift = math.sin(phase*math.tau)*8
            for offset, suit, color, tilt in ((-1, "♠", "#fffdf7", -.18),
                                               (1, "♥", "#e77a7e", .18)):
                card_x, card_y = cx+offset*radius*.32, cy+drift
                angle = tilt+math.sin(phase*math.tau)*.035
                ca, sa = math.cos(angle), math.sin(angle)
                corners = []
                for dx, dy in ((-card_w/2, -card_h/2), (card_w/2, -card_h/2),
                               (card_w/2, card_h/2), (-card_w/2, card_h/2)):
                    corners.extend((card_x+dx*ca-dy*sa, card_y+dx*sa+dy*ca))
                canvas.create_polygon(*corners, fill="#162620", outline=theme["accent"], width=2)
                canvas.create_text(card_x, card_y, text=suit, fill=color,
                                   font=("Segoe UI Symbol", 42, "bold"))
                canvas.create_text(card_x-card_w*.32, card_y-card_h*.32,
                                   text="A" if offset < 0 else "K", fill=color,
                                   font=("Segoe UI", 11, "bold"))
            canvas.create_oval(cx-8, cy-8+drift, cx+8, cy+8+drift,
                               fill=theme["accent"], outline="#fff0c1")
        elif theme_name == "double_exposure":
            card_w, card_h = radius*.94, radius*1.30
            spread = .24+.42*min(1.0, phase*1.45)
            drift = math.sin(phase*math.tau)*6
            halo = radius*(.92+.08*math.sin(phase*math.tau*2))
            canvas.create_oval(cx-halo*1.25, cy-halo*.78+drift, cx+halo*1.25, cy+halo*.78+drift,
                               outline=theme["soft"], width=1)
            for side, rank, suit, color in ((-1, "A", "♦", "#d64550"),
                                            (1, "Q", "♠", "#15262b")):
                card_x = cx+side*radius*spread
                card_y = cy+drift
                angle = side*(.08+.06*min(1.0, phase*1.45))
                ca, sa = math.cos(angle), math.sin(angle)
                corners = []
                for dx, dy in ((-card_w/2, -card_h/2), (card_w/2, -card_h/2),
                               (card_w/2, card_h/2), (-card_w/2, card_h/2)):
                    corners.extend((card_x+dx*ca-dy*sa, card_y+dx*sa+dy*ca))
                canvas.create_polygon(*corners, fill="#fffdf7", outline=theme["accent"], width=2)
                canvas.create_text(card_x-card_w*.27, card_y-card_h*.32, text=rank, fill=color,
                                   font=("Segoe UI", 12, "bold"))
                canvas.create_text(card_x, card_y+4, text=suit, fill=color,
                                   font=("Segoe UI Symbol", 38, "bold"))
            canvas.create_oval(cx-9, cy-9+drift, cx+9, cy+9+drift,
                               fill=theme["panel"], outline=theme["accent"], width=2)
            canvas.create_text(cx, cy+drift, text="♦", fill=theme["accent"],
                               font=("Segoe UI Symbol", 11, "bold"))
        elif theme_name == "baccarat":
            card_w, card_h = radius*.88, radius*1.24
            drift = math.sin(phase*math.tau)*5
            reach = radius*(.95-.24*min(1.0, phase*1.35))
            ring = radius*(.94+.07*math.sin(phase*math.tau*2))
            canvas.create_oval(cx-ring*1.35, cy-ring*.84+drift, cx+ring*1.35, cy+ring*.84+drift,
                               outline="#6e2e43", width=2)
            for side, rank, suit, card_color, glow in (
                (-1, "9", "♥", "#c23542", "#4e9af7"),
                (1, "8", "♠", "#1a1f24", "#e85a68"),
            ):
                card_x = cx+side*reach
                card_y = cy+drift
                canvas.create_rectangle(card_x-card_w/2-3, card_y-card_h/2-3,
                                        card_x+card_w/2+3, card_y+card_h/2+3,
                                        outline=glow, width=2)
                canvas.create_rectangle(card_x-card_w/2, card_y-card_h/2,
                                        card_x+card_w/2, card_y+card_h/2,
                                        fill="#fffdf7", outline=theme["accent"], width=2)
                canvas.create_text(card_x-card_w*.28, card_y-card_h*.32, text=rank,
                                   fill=card_color, font=("Segoe UI", 12, "bold"))
                canvas.create_text(card_x, card_y+4, text=suit,
                                   fill=card_color, font=("Segoe UI Symbol", 34, "bold"))
            canvas.create_oval(cx-24, cy-24+drift, cx+24, cy+24+drift,
                               fill="#2b0f1b", outline=theme["accent"], width=2)
            canvas.create_text(cx, cy+drift, text="♛", fill=theme["accent"],
                               font=("Segoe UI Symbol", 21, "bold"))
        elif theme_name == "craps":
            die_size = radius*.68
            pips_map = {
                5: ((-.25, -.25), (.25, -.25), (0, 0), (-.25, .25), (.25, .25)),
                2: ((-.25, -.25), (.25, .25)),
                6: ((-.25, -.27), (.25, -.27), (-.25, 0), (.25, 0), (-.25, .27), (.25, .27)),
                4: ((-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25)),
            }
            arc_r = radius*1.32
            canvas.create_oval(cx-arc_r, cy-radius*.78, cx+arc_r, cy+radius*.78,
                               outline="#235c47", width=2)
            for idx, (offset_x, face_seq) in enumerate(((-.56, (2, 4, 5)), (.56, (6, 4, 2)))):
                bounce = abs(math.sin(phase*math.tau*1.5+idx*.7))*(1.0-.45*phase)
                dx = cx+offset_x*radius*(1.15-.25*phase)
                dy = cy-bounce*radius*.52
                ang = (1.0-phase)*(3.2 if idx == 0 else -3.2)+(idx*2-1)*.12
                ca, sa = math.cos(ang), math.sin(ang)
                half = die_size/2
                sh_r = half*(.92-.18*bounce)
                canvas.create_oval(dx-sh_r+4, cy+half*.62-sh_r*.36,
                                   dx+sh_r+4, cy+half*.62+sh_r*.36,
                                   fill="#04120d", outline="")
                corners = []
                for px, py in ((-half, -half), (half, -half), (half, half), (-half, half)):
                    corners.extend((dx+px*ca-py*sa, dy+px*sa+py*ca))
                canvas.create_polygon(*corners, fill="#c92434", outline=theme["accent"], width=2)
                face = face_seq[min(len(face_seq)-1, int(phase*len(face_seq)))]
                pr = max(3.0, die_size*.085)
                for ox, oy in pips_map[face]:
                    px, py = dx+(ox*die_size)*ca-(oy*die_size)*sa, dy+(ox*die_size)*sa+(oy*die_size)*ca
                    canvas.create_oval(px-pr, py-pr, px+pr, py+pr, fill="#fffaf0", outline="")
        elif theme_name == "roulette":
            canvas.create_oval(cx-radius-12, cy-radius-12, cx+radius+12, cy+radius+12,
                               fill="#472b19", outline=theme["accent"], width=3)
            for index in range(18):
                angle = math.radians(index*20+phase*260)
                x, y = cx+math.cos(angle)*radius*.76, cy+math.sin(angle)*radius*.76
                color = "#1a1b1b" if index % 2 else "#9d3039"
                canvas.create_oval(x-12, y-12, x+12, y+12, fill=color,
                                   outline=theme["accent"], width=1)
            orbit = phase*math.tau
            bx, by = cx+math.cos(orbit)*radius*.96, cy+math.sin(orbit)*radius*.96
            canvas.create_oval(bx-5, by-5, bx+5, by+5, fill="#fff7d6", outline="")
            canvas.create_oval(cx-31, cy-31, cx+31, cy+31,
                               fill=theme["panel"], outline=theme["accent"], width=2)
            canvas.create_text(cx, cy, text="0", fill="#fffdf7",
                               font=("Segoe UI", 23, "bold"))
        elif theme_name == "astral":
            canvas.create_oval(cx-radius*1.1, cy-radius*.5, cx+radius*1.1, cy+radius*.5,
                               outline=theme["soft"], width=2)
            canvas.create_oval(cx-radius*.76, cy-radius*.76, cx+radius*.76, cy+radius*.76,
                               outline=theme["accent"], width=2)
            canvas.create_oval(cx-radius*.43, cy-radius*.43, cx+radius*.43, cy+radius*.43,
                               fill="#483f80", outline=theme["accent"], width=2)
            canvas.create_text(cx, cy, text="✦", fill=theme["accent"],
                               font=("Segoe UI Symbol", 32, "bold"))
            for orbit, orbit_radius in enumerate((radius*.52, radius*1.1)):
                angle = phase*math.tau*(1 if orbit == 0 else -.65)+orbit*1.4
                px, py = cx+math.cos(angle)*orbit_radius, cy+math.sin(angle)*orbit_radius*.48
                planet_r = 6 if orbit == 0 else 8
                canvas.create_oval(px-planet_r, py-planet_r, px+planet_r, py+planet_r,
                                   fill=theme["soft"], outline=theme["accent"])
        elif theme_name == "golden_seam":
            canvas.create_oval(cx-radius, cy-radius, cx+radius, cy+radius,
                               fill="#17191b", outline=theme["soft"], width=7)
            canvas.create_oval(cx-radius*.72, cy-radius*.72, cx+radius*.72, cy+radius*.72,
                               fill="#202123", outline=theme["accent"], width=2)
            for tooth in range(12):
                angle = math.tau*tooth/12+phase*math.tau
                x1, y1 = cx+math.cos(angle)*radius*.2, cy+math.sin(angle)*radius*.2
                x2, y2 = cx+math.cos(angle)*radius*.68, cy+math.sin(angle)*radius*.68
                canvas.create_line(x1, y1, x2, y2, fill=theme["soft"],
                                   width=5, capstyle="round")
            canvas.create_oval(cx-radius*.22, cy-radius*.22, cx+radius*.22, cy+radius*.22,
                               fill="#8d672a", outline=theme["accent"], width=2)
            canvas.create_text(cx, cy, text="✦", fill=theme["accent"],
                               font=("Segoe UI Symbol", 18, "bold"))
        elif theme_name == "mines":
            tile = min(30, radius*.31)
            spacing = tile*1.35
            for row in range(5):
                for column in range(5):
                    x = cx+(column-2)*spacing
                    y = cy+(row-2)*spacing+math.sin(phase*math.tau+row*.7+column*.35)*4
                    reveal = (row*5+column+int(phase*25)) % 11 == 0
                    canvas.create_rectangle(x-tile/2, y-tile/2, x+tile/2, y+tile/2,
                                            fill="#1a2440" if reveal else theme["panel"],
                                            outline=theme["accent"] if reveal else "#2c3657", width=2)
                    if reveal:
                        glyph = "✥" if (row+column) % 2 else "◆"
                        color = "#ff7585" if glyph == "✥" else theme["accent"]
                        canvas.create_text(x, y, text=glyph, fill=color,
                                           font=("Segoe UI Symbol", 15, "bold"))
        elif theme_name == "crash":
            left, right = cx-radius*1.65, cx+radius*1.65
            bottom, top = cy+radius*.95, cy-radius*.95
            for index in range(5):
                y = top+(bottom-top)*index/4
                canvas.create_line(left, y, right, y, fill=theme["panel"], width=1)
            points = []
            extent = .18+.78*phase
            for index in range(18):
                t = index/17*extent
                x = left+(right-left)*t
                y = bottom-(bottom-top)*(t**1.55)
                points.extend((x, y))
            if len(points) >= 4:
                canvas.create_line(*points, fill="#164c56", width=12, smooth=True,
                                   splinesteps=18, capstyle="round")
                canvas.create_line(*points, fill=theme["accent"], width=4, smooth=True,
                                   splinesteps=18, capstyle="round")
                px, py = points[-2], points[-1]
                canvas.create_oval(px-7, py-7, px+7, py+7,
                                   fill="#effffb", outline=theme["accent"], width=2)
                canvas.create_text(px+12, py-12, text="↗", fill=theme["accent"],
                                   font=("Segoe UI Symbol", 20, "bold"))
        elif theme_name == "horse_racing":
            track_left, track_right = cx-radius*1.65, cx+radius*1.65
            lane_top, lane_bottom = cy-radius*.72, cy+radius*.72
            for lane in range(4):
                y = lane_top+(lane_bottom-lane_top)*lane/3
                canvas.create_line(track_left, y, track_right, y,
                                   fill=theme["soft"] if lane == 3 else theme["panel"], width=2)
            finish_x = track_right-radius*.1
            canvas.create_line(finish_x, lane_top-12, finish_x, lane_bottom+12,
                               fill=theme["accent"], width=3)
            for horse in range(3):
                progress = min(.91, phase*(.52+horse*.16))
                x = track_left+(finish_x-track_left)*progress
                y = lane_top+(lane_bottom-lane_top)*(horse+.5)/3
                bounce = math.sin(phase*math.tau*2+horse)*4
                canvas.create_oval(x-20, y-9+bounce, x+12, y+9+bounce,
                                   fill=("#9b5838", "#48414a", "#aeb9c4")[horse], outline="#1c211c")
                canvas.create_polygon(x+5, y-3+bounce, x+13, y-18+bounce,
                                      x+22, y-15+bounce, x+16, y-1+bounce,
                                      fill=("#9b5838", "#48414a", "#aeb9c4")[horse], outline="#1c211c")
                canvas.create_text(x, y-23+bounce, text="♞", fill=theme["accent"],
                                   font=("Segoe UI Symbol", 20, "bold"))
        elif theme_name == "plinko":
            rows = 7
            gap = radius*.34
            top = cy-radius*.72
            for level in range(rows):
                y = top+level*radius*.20
                for column in range(level+1):
                    x = cx+(2*column-level)*gap/2
                    canvas.create_oval(x-3, y-3, x+3, y+3,
                                       fill=theme["soft"], outline=theme["accent"])
            step = min(rows, int(phase*rows)+1)
            rights = int((phase*17) % (step+1))
            ball_x = cx+(2*rights-step)*gap/2
            ball_y = top+step*radius*.20
            glow = 7+3*math.sin(phase*math.tau*2)
            canvas.create_oval(ball_x-glow, ball_y-glow, ball_x+glow, ball_y+glow,
                               fill=theme["accent"], outline="#effffb", width=2)
            for pocket in range(rows+1):
                x = cx+(2*pocket-rows)*gap/2
                canvas.create_rectangle(x-9, top+rows*radius*.20+8,
                                        x+9, top+rows*radius*.20+22,
                                        fill=theme["panel"], outline=theme["soft"])
        elif theme_name == "lobby":
            card_w, card_h = min(43, radius*.47), min(37, radius*.4)
            gap_x, gap_y = card_w*1.27, card_h*1.35
            start_x, start_y = cx-gap_x, cy-gap_y
            symbols = ("♠", "◉", "✦", "⚒", "♞", "↗", "✥", "♦", "♣")
            active_index = int(phase*9) % 9
            for index, symbol in enumerate(symbols):
                row, column = divmod(index, 3)
                x, y = start_x+column*gap_x, start_y+row*gap_y
                active = index == active_index
                outline = theme["accent"] if active else "#2a3c53"
                fill = "#1c3045" if active else theme["panel"]
                canvas.create_rectangle(x-card_w/2, y-card_h/2, x+card_w/2, y+card_h/2,
                                        fill=fill, outline=outline, width=2 if active else 1)
                canvas.create_text(x, y, text=symbol,
                                   fill=theme["accent"] if active else theme["soft"],
                                   font=("Segoe UI Symbol", 17, "bold"))
            shimmer_x = cx-radius*1.3+phase*radius*2.6
            canvas.create_line(shimmer_x, start_y-card_h*.8, shimmer_x,
                               start_y+2*gap_y+card_h*.8, fill="#ffffff", width=2)
        else:
            card_w, card_h = radius*.82, radius*1.14
            drift = math.sin(phase*math.tau)*7
            for offset, label, suit, color, tilt in ((-.48, "A", "♠", "#fffdf7", -.14),
                                                       (.48, "K", "♥", "#e77a7e", .14)):
                x, y = cx+offset*radius, cy+drift
                canvas.create_rectangle(x-card_w/2, y-card_h/2, x+card_w/2, y+card_h/2,
                                        fill="#f5f0e2", outline=theme["accent"], width=2)
                canvas.create_text(x-card_w*.27, y-card_h*.32, text=label,
                                   fill=color, font=("Segoe UI", 11, "bold"))
                canvas.create_text(x, y, text=suit, fill=color,
                                   font=("Segoe UI Symbol", 33, "bold"))

        canvas.create_text(cx, height*.56, text=theme["title"], fill="#fffdf7",
                           font=("Segoe UI", 27, "bold"))
        canvas.create_text(cx, height*.56+35, text=theme["subtitle"], fill=theme["soft"],
                           font=("Segoe UI", 9, "bold"))
        footer_text = ("SILESIAN CASINO  ·  ŁADUJĘ STÓŁ I SALDO" if theme_name == "lobby"
                       else "SILESIAN CASINO  ·  PRZYGOTOWUJĘ GRĘ")
        canvas.create_text(cx, height*.72, text=footer_text,
                           fill="#9a968d", font=("Segoe UI", 8, "bold"))
        bar_width = min(350, width*.36)
        bar_x, bar_y = cx-bar_width/2, height*.76
        canvas.create_rectangle(bar_x, bar_y, bar_x+bar_width, bar_y+6,
                                fill=theme["panel"], outline=theme["soft"], width=1)
        canvas.create_rectangle(bar_x+1, bar_y+1, bar_x+1+(bar_width-2)*progress, bar_y+5,
                                fill=theme["accent"], outline="")
        canvas.create_text(cx, bar_y+22, text=f"{int(progress*100):02d}%",
                           fill=theme["accent"], font=("Segoe UI", 8, "bold"))

    def tick() -> None:
        if not splash.winfo_exists():
            return
        progress = min(1.0, (time.perf_counter()-started)*1000/max(1, duration_ms))
        render(progress, progress)
        if progress >= 1:
            splash.destroy()
            if on_complete:
                on_complete()
        else:
            root.after(32, tick)

    tick()
    return splash
