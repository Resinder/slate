"""Slate Studio — motion: what the video model is told about a scene. It sees the first picture, so words about the place, the looks and the
light only take its attention from what should happen. A scene's `action` says what moves; the writer writes it and the user can change it."""
import os
from config import ANGLES, SHOTS, STARTS, WIDE

ON = os.getenv("SLATE_MOTION_WORDS")!="0"  # 0: the whole description, as before
TAIL = ", cinematic, smooth motion, highly detailed"  # what is added to a clip's words when they are the whole description

def action(s):
    """What moves in the scene, or "" when nobody said it, or said it of another description (acted: the one it was written for, kept when the description changes)."""
    return s["action"].rstrip(" .,") if ON and s.get("acted",s["visual"])==s["visual"] else ""

def changed(was, s, again):
    """The scene was edited. again: the user says that the words about movement still fit."""
    if again or was["action"]!=s["action"]: s.pop("acted",None)
    elif was["visual"]!=s["visual"] and s["action"]: s.setdefault("acted",was["visual"])

def words(camera, act, end="", rest=""):
    """camera: its move, a sentence. rest: the whole description, for a model that makes things up when it is told little.
    shortcut: a clip of several pieces is told all of it in each; divide it when people see things happen twice."""
    return " ".join(x for x in (camera,act+".",rest and rest+".",end and f"In the end: {end}.") if x)

def begins(move, shot, angle):
    """The words for the first picture's shot and angle: a move that needs room begins wide, unless somebody asked for a closer shot."""
    if move not in STARTS or shot not in ("",*WIDE): return SHOTS.get(shot,""),ANGLES.get(angle,"")
    return SHOTS[shot or "wide"],(angle not in ("high","overhead") and STARTS[move]) or ANGLES.get(angle,"")

def tail(s, whole): return "" if action(s) and not whole else TAIL
