"""Координаты элементов на шаблоне. Меняй числа здесь, не в renderer.py."""

CANVAS = (1519, 1010)

COLOR_WHITE = (255, 255, 255)
COLOR_ACCENT = (46, 139, 255)
COLOR_MUTED = (150, 160, 175)

LAYOUT = {
    "name": {
        "xy": (700, 470),
        "size": 68,
        "color": COLOR_WHITE,
        "anchor": "mm",
        "max_width": 900,
    },
    "place": {
        "xy": (700, 545),
        "size": 34,
        "color": COLOR_MUTED,
        "anchor": "mm",
    },
    "minutes": {
        "xy": (700, 630),
        "size": 82,
        "color": COLOR_ACCENT,
        "anchor": "mm",
    },
    "club": {
        "xy": (700, 850),
        "size": 30,
        "color": COLOR_MUTED,
        "anchor": "mm",
    },
    "date": {
        "xy": (700, 895),
        "size": 26,
        "color": COLOR_MUTED,
        "anchor": "mm",
    },
    "public_id": {
        "xy": (1330, 960),
        "size": 20,
        "color": COLOR_MUTED,
        "anchor": "mm",
    },
}

QR = {
    "xy": (0, 590),
    "size": 400,
    "border": 8,
}