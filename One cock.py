import time
import tkinter as tk
import math
from tkinter import font as tkfont

WIDTH, HEIGHT = 500, 500         # размер окна (видимая рамка)
R = 14                           # радиус шара
REST = 0.3                       # упругость (0..1)
WALL_V_NOISE_THR = 15.0          # фильтр "шума" скорости стенки (px/s)

G_ACCEL = 400.0                  # модуль гравитации (px/s^2)
GRAVITY_ON = True                # старт: гравитация ВЫКЛ
B_DRAG = 0.8                     # коэффициент линейного сопротивления (Н·с/px)

F_STEP = 120.0                   # сила за одно нажатие
F_DECAY_TAU = 0.9                # время эксп. затухания силы к 0 (с)

VEL_SCALE = 0.06                 # масштаб стрелки скорости
ACC_SCALE = 0.02                 # масштаб стрелки ускорения

UI_FONT = ("TkDefaultFont", 9)

def nonbreaking(s: str) -> str:
    s = s.replace(" — ", "\u00A0—\u00A0")
    s = s.replace("Q/E", "Q\u00A0/\u00A0E")
    return s

CONTROL_ITEMS = [
    nonbreaking("WASD — сила (раскладка не важна)"),
    nonbreaking("Q/E — масса −/+ (шаг 0.5)"),
    nonbreaking("F — гравитация вкл/выкл"),
    nonbreaking("R — ресет"),
    nonbreaking("Space — пауза"),
]

def layout_controls_line(items, max_width_px, tk_font) -> str:
    lines = []
    current = ""
    for i, item in enumerate(items):
        sep = "; " if current else ""
        candidate = current + sep + item
        if tk_font.measure(candidate) <= max_width_px:
            current = candidate
        else:
            if current:
                lines.append(current + ";")
            current = item
    if current:
        lines.append(current)
    return "\n".join(lines)

# ===== Состояние =====
state = {
    "x": None, "y": None,
    "vx": 160.0, "vy": -60.0,
    "Fx": 0.0, "Fy": 0.0,
    "m": 50.0,
    "paused": False,
    "gravity": GRAVITY_ON,
}

# ===== Границы =====
bounds = {
    "xmin": None, "xmax": None, "ymin": None, "ymax": None,
    "vx_left": 0.0, "vx_right": 0.0, "vy_top": 0.0, "vy_bottom": 0.0,
}
_prev_bounds = None

# ===== UI =====
root = tk.Tk()
root.title("One cock")
root.resizable(False, False)

canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg="#111")
canvas.pack()
canvas.create_rectangle(1, 1, WIDTH-1, HEIGHT-1, outline="#444")

ball = canvas.create_oval(0, 0, 0, 0, fill="#25c2ff", outline="#0aa0dd", width=2)
vel_arrow = canvas.create_line(0, 0, 0, 0, arrow=tk.LAST, fill="#02fa07", width=2)
acc_arrow = canvas.create_line(0, 0, 0, 0, arrow=tk.LAST, fill="#ff7a7a", width=2)

info_label = canvas.create_text(8, 12, text="", anchor="w", fill="#02fa07", font=UI_FONT)
acc_label  = canvas.create_text(8, 28, text="", anchor="w", fill="#ff7a7a", font=UI_FONT)

font_obj = tkfont.Font(root=root, font=UI_FONT)
controls_text_wrapped = layout_controls_line(CONTROL_ITEMS, WIDTH - 16, font_obj)
controls_label = canvas.create_text(
    WIDTH//2, HEIGHT-10,
    text=controls_text_wrapped,
    anchor="s",
    fill="#aaa",
    font=UI_FONT,
    justify="center",
    width=WIDTH - 16
)

# ===== Геометрия экрана и стены =====
def screen_bounds_for_ball_center():
    cx0, cy0 = canvas.winfo_rootx(), canvas.winfo_rooty()
    xmin = cx0 + R
    xmax = cx0 + WIDTH - R
    ymin = cy0 + R
    ymax = cy0 + HEIGHT - R
    return xmin, xmax, ymin, ymax, cx0, cy0

def _filter_noise(v, thr=WALL_V_NOISE_THR):
    return 0.0 if abs(v) < thr else v

def update_bounds_and_wall_speeds(dt):
    global _prev_bounds
    xmin, xmax, ymin, ymax, _, _ = screen_bounds_for_ball_center()

    if _prev_bounds is None or dt <= 1e-6:
        vx_l = vx_r = vy_t = vy_b = 0.0
    else:
        vx_l = _filter_noise((xmin - _prev_bounds["xmin"]) / dt)
        vx_r = _filter_noise((xmax - _prev_bounds["xmax"]) / dt)
        vy_t = _filter_noise((ymin - _prev_bounds["ymin"]) / dt)
        vy_b = _filter_noise((ymax - _prev_bounds["ymax"]) / dt)

    bounds.update(dict(xmin=xmin, xmax=xmax, ymin=ymin, ymax=ymax,
                       vx_left=vx_l, vx_right=vx_r, vy_top=vy_t, vy_bottom=vy_b))
    _prev_bounds = dict(xmin=xmin, xmax=xmax, ymin=ymin, ymax=ymax)

# ===== Рендер =====
def draw(ax_total, ay_total):
    cx0, cy0 = canvas.winfo_rootx(), canvas.winfo_rooty()
    cx = state["x"] - cx0
    cy = state["y"] - cy0
    canvas.coords(ball, cx - R, cy - R, cx + R, cy + R)

    vx_end_x = state["x"] + state["vx"] * VEL_SCALE
    vx_end_y = state["y"] + state["vy"] * VEL_SCALE
    ax_end_x = state["x"] + ax_total * ACC_SCALE
    ax_end_y = state["y"] + ay_total * ACC_SCALE

    canvas.coords(vel_arrow, cx, cy, vx_end_x - cx0, vx_end_y - cy0)
    canvas.coords(acc_arrow,  cx, cy, ax_end_x - cx0, ax_end_y - cy0)

    vmag = int(round(math.hypot(state["vx"], state["vy"])))
    amag = int(round(math.hypot(ax_total, ay_total)))
    canvas.itemconfigure(
        info_label,
        text=f"v = ({int(round(state['vx'])):+d}, {int(round(state['vy'])):+d})  |v|={vmag}   m={state['m']:.1f}"
    )
    canvas.itemconfigure(
        acc_label,
        text=f"a = ({int(round(ax_total)):+d}, {int(round(ay_total)):+d})  |a|={amag}"
    )

# ===== Столкновения с двигающейся стенкой =====
def bounce_with_moving_wall(normal, wall_v):
    nx, ny = normal
    wx, wy = wall_v
    vrel_n = (state["vx"] - wx) * nx + (state["vy"] - wy) * ny
    state["vx"] -= (1.0 + REST) * vrel_n * nx
    state["vy"] -= (1.0 + REST) * vrel_n * ny

_last_t = time.perf_counter()

# ===== Главный тик =====
def tick():
    global _last_t
    now = time.perf_counter()
    dt_raw = now - _last_t
    _last_t = now

    update_bounds_and_wall_speeds(max(dt_raw, 1e-6))

    dt = min(dt_raw, 1/30)  # ограничиваем шаг интегрирования
    # вычисляем силы всегда (даже на паузе), но обновляем состояние только если не пауза
    m = max(0.1, float(state["m"]))

    # сопротивление
    Fdx = -B_DRAG * state["vx"]
    Fdy = -B_DRAG * state["vy"]

    # гравитация (вниз по +Y)
    Fgx = 0.0
    Fgy = m * (G_ACCEL if state["gravity"] else 0.0)

    # эксп. затухание пользовательской силы (мягкое отпускание)
    if F_DECAY_TAU > 1e-6:
        k = math.exp(-dt / F_DECAY_TAU)
        state["Fx"] *= k
        state["Fy"] *= k

    # итоговые ускорения
    ax_total = (state["Fx"] + Fdx + Fgx) / m
    ay_total = (state["Fy"] + Fdy + Fgy) / m

    # обновляем движение только если не пауза
    if not state["paused"]:
        state["vx"] += ax_total * dt
        state["vy"] += ay_total * dt
        state["x"]  += state["vx"] * dt
        state["y"]  += state["vy"] * dt

    # обработка столкновений со стенками
    xmin, xmax, ymin, ymax = bounds["xmin"], bounds["xmax"], bounds["ymin"], bounds["ymax"]

    if state["x"] < xmin:
        state["x"] = xmin
        bounce_with_moving_wall(normal=(+1.0, 0.0), wall_v=(bounds["vx_left"], 0.0))
    elif state["x"] > xmax:
        state["x"] = xmax
        bounce_with_moving_wall(normal=(-1.0, 0.0), wall_v=(bounds["vx_right"], 0.0))

    if state["y"] < ymin:
        state["y"] = ymin
        bounce_with_moving_wall(normal=(0.0, +1.0), wall_v=(0.0, bounds["vy_top"]))
    elif state["y"] > ymax:
        state["y"] = ymax
        bounce_with_moving_wall(normal=(0.0, -1.0), wall_v=(0.0, bounds["vy_bottom"]))

    draw(ax_total, ay_total)
    root.after(1000 // 60, tick)

# ===== Клавиши =====
VK = {
    "A": 65, "D": 68, "W": 87, "S": 83,
    "Q": 81, "E": 69, "R": 82, "SPACE": 32,
    "F": 70
}

SYM = {
    "left":  {"a", "ф"},
    "right": {"d", "в"},
    "up":    {"w", "ц"},
    "down":  {"s", "ы", "і"},
    "massm": {"q", "й"},
    "massp": {"e", "у"},
    "reset": {"r", "к"},
    "pause": {"space"},
    "gravity": {"f", "а"}  # F на RU/UA — это кириллическая "а"
}

def is_action(event, *, keycodes=(), symbols=()):
    ksym = event.keysym.lower()
    if event.keycode in keycodes:
        return True
    if ksym in symbols:
        return True
    return False

def on_key(event):
    # сила WASD
    if is_action(event, keycodes=(VK["A"],), symbols=SYM["left"]):
        state["Fx"] -= F_STEP
    elif is_action(event, keycodes=(VK["D"],), symbols=SYM["right"]):
        state["Fx"] += F_STEP
    elif is_action(event, keycodes=(VK["W"],), symbols=SYM["up"]):
        state["Fy"] -= F_STEP
    elif is_action(event, keycodes=(VK["S"],), symbols=SYM["down"]):
        state["Fy"] += F_STEP

    # пауза
    elif is_action(event, keycodes=(VK["SPACE"],), symbols=SYM["pause"]):
        state["paused"] = not state["paused"]

    # ресет
    elif is_action(event, keycodes=(VK["R"],), symbols=SYM["reset"]):
        cx0, cy0 = canvas.winfo_rootx(), canvas.winfo_rooty()
        state["x"] = cx0 + WIDTH/2
        state["y"] = cy0 + HEIGHT/2
        state["vx"], state["vy"] = 160.0, -60.0
        state["Fx"], state["Fy"] = 0.0, 0.0

    # масса −/+
    elif is_action(event, keycodes=(VK["Q"],), symbols=SYM["massm"]):
        state["m"] = max(0.1, round(state["m"] - 0.5, 1))
    elif is_action(event, keycodes=(VK["E"],), symbols=SYM["massp"]):
        state["m"] = round(state["m"] + 0.5, 1)

    # гравитация вкл/выкл (F)
    elif is_action(event, keycodes=(VK["F"],), symbols=SYM["gravity"]):
        state["gravity"] = not state["gravity"]

root.bind("<Key>", on_key)

# ===== Инициализация =====
root.update_idletasks()
cx0, cy0 = canvas.winfo_rootx(), canvas.winfo_rooty()
state["x"] = cx0 + WIDTH/2
state["y"] = cy0 + HEIGHT/2

update_bounds_and_wall_speeds(1e-3)

tick()
root.mainloop()
