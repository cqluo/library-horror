#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""市立图书馆规则怪谈 · 完整修正版 v11（全屏图片结局 + 可点击彩蛋 + 档案室）"""

import sys
import json
import random
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont

# ================= 路径配置 =================
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).resolve().parent

STORY_DIR = BASE_DIR / "story"
IMAGE_DIR = BASE_DIR / "images"
SOUND_DIR = BASE_DIR / "sounds"

SAVE_FILE = BASE_DIR / "save.json"
RECORD_FILE = BASE_DIR / "record.json"
ARCHIVE_FILE = BASE_DIR / "archive.json"

ENV_DIR = STORY_DIR / "env"
THOUGHT_DIR = STORY_DIR / "thought"
ACTION_DIR = STORY_DIR / "action"
ENDING_DIR = STORY_DIR / "ending"
DOC_DIR = STORY_DIR

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import winsound
    HAS_SOUND = True
except ImportError:
    HAS_SOUND = False

state = {
    "corruption": 0,
    "sanity": 100,
    "flags": set(),
    "alive": True,
    "collected_docs": set(),
    "current_node": "gate",
    "is_ngp": False,
    "death_history": []
}

ENDING_CATEGORIES = {
    "逃离者名录": ["clean_0", "clean", "fake_smile"],
    "失踪者档案": ["index", "redcoat", "redcoat_child", "extra_child", "look_back",
                   "forget", "mop", "third_floor", "third_escape", "jump", "crawl"],
    "深渊记录": ["fake", "erode", "abyss"]
}

ABYSS_ENDINGS = {"abyss", "fake", "erode"}


# ================= 文本引擎 =================
def load_json(filepath, default):
    if filepath.exists():
        try:
            return json.loads(filepath.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def read_txt(folder, filename):
    path = folder / filename
    if not path.exists():
        return None
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return None


def _load_leveled(folder, key, suffixes):
    for suf in suffixes:
        text = read_txt(folder, f"{key}{suf}.txt")
        if text:
            return text
    return None


def load_env(node_id):
    c = state["corruption"]
    ngp = "_ngp" if state["is_ngp"] else ""
    candidates = []
    if c >= 80:
        candidates += [f"{node_id}{ngp}_high", f"{node_id}_high"]
    if c >= 40:
        candidates += [f"{node_id}{ngp}_mid", f"{node_id}_mid"]
    candidates += [f"{node_id}{ngp}", f"{node_id}"]
    for name in candidates:
        text = read_txt(ENV_DIR, f"{name}.txt")
        if text:
            lines = text.splitlines()
            if len(lines) > 1:
                return lines[0].strip(), "\n".join(lines[1:]).strip()
            return node_id, text
    return f"【缺失环境：{node_id}】", "请检查 env 文件夹。"


def load_thought(node_id):
    c = state["corruption"]
    order = ["_high"] if c >= 80 else (["_mid", "_low"] if c >= 40 else ["_low"])
    ngp = "_ngp" if state["is_ngp"] else ""
    if node_id == "redcoat" and "flipped_book" in state["flags"]:
        t = _load_leveled(THOUGHT_DIR, f"{node_id}_flipped", order)
        if t:
            return t
    if node_id == "child_wait" and "silent" in state["flags"]:
        t = _load_leveled(THOUGHT_DIR, f"{node_id}_silent", order)
        if t:
            return t
    return _load_leveled(THOUGHT_DIR, f"{node_id}{ngp}", order)


def load_action(action_key, viewed=False):
    c = state["corruption"]
    order = ["_high"] if c >= 80 else (["_mid", "_low"] if c >= 40 else ["_low"])
    if viewed:
        t = _load_leveled(ACTION_DIR, f"{action_key}_viewed", order)
        if t:
            return t
        return load_action(action_key, viewed=False)
    t = _load_leveled(ACTION_DIR, action_key, order)
    return t or f"【缺失行为：{action_key}】"


def load_ending(ending_key):
    text = read_txt(ENDING_DIR, f"{ending_key}.txt")
    if not text:
        return f"【缺失结局：{ending_key}】", "请检查 ending 文件夹。"
    lines = text.splitlines()
    return lines[0].strip(), "\n".join(lines[1:]).strip()


def load_doc(filename):
    text = read_txt(DOC_DIR, filename)
    if not text:
        return "（缺失文件）", f"未找到 {filename}"
    lines = text.splitlines()
    return lines[0].strip(), "\n".join(lines[1:]).strip()


def play_sound(name):
    if not HAS_SOUND:
        return
    path = SOUND_DIR / f"{name}.wav"
    if path.exists():
        try:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except Exception:
            pass
    else:
        try:
            winsound.Beep(600, 30) if name == "click" else winsound.Beep(1000, 50)
        except Exception:
            pass


class GameApp:
    def __init__(self, root):
        self.root = root
        self.root.title("市立图书馆规则怪谈")
        self.root.geometry("900x850")
        self.root.configure(bg="#000000")
        self.root.minsize(750, 700)

        self.photo = None
        self.ending_bg_photo = None
        self.green_bg_photo = None
        self._last_node = "gate"
        self._current_dialog_cb = None
        self._current_scene_config = {}
        self._doc_viewed = False
        self._dialog_open = False
        self.previous_location = "gate"
        self._pending_ending = None

        self.text_font = tkfont.Font(family="Microsoft YaHei", size=12)
        self.title_font = tkfont.Font(family="Microsoft YaHei", size=24, weight="bold")
        self.dialog_font = tkfont.Font(family="Microsoft YaHei", size=14, slant="italic")
        self.small_font = tkfont.Font(family="Microsoft YaHei", size=10)
        self.menu_font = tkfont.Font(family="Microsoft YaHei", size=14)

        self.bg_canvas = tk.Canvas(root, bg="#000000", highlightthickness=0)
        self.bg_canvas.pack(fill="both", expand=True)

        self.top_bar = tk.Frame(root, bg="#000000")
        self.ui_panel = tk.Frame(root, bg="#000000",
                                 highlightbackground="#333333", highlightthickness=1)
        self.center_frame = tk.Frame(root, bg="#000000")
        self.menu_frame = tk.Frame(root, bg="#000000")
        self.intro_frame = tk.Frame(root, bg="#000000")
        self.archive_frame = tk.Frame(root, bg="#000000")
        self.memo_frame = tk.Frame(root, bg="#000000")
        self.death_overlay = tk.Frame(root, bg="#8b0000")
        self.green_overlay = tk.Frame(root, bg="#071507")
        self.toast_frame = tk.Frame(root, bg="#1a1a1a", bd=2, relief="solid",
                                    highlightbackground="#444444")
        self.option_frame = tk.Frame(self.center_frame, bg="#000000")

        self.status = tk.Label(self.top_bar, text="", bg="#000000", fg="#aaaaaa",
                               font=self.small_font, anchor="w")
        self.status.pack(side="left", padx=20)
        self.btn_memo = tk.Button(self.top_bar, text="📁 备忘录 (0)",
                                  command=self._click_memo, bg="#222", fg="#aaa",
                                  font=self.small_font, relief="flat",
                                  cursor="hand2", padx=10)
        self.btn_memo.pack(side="right", padx=10)

        self.title_label = tk.Label(self.ui_panel, text="", bg="#000000", fg="#e8e8e8",
                                    font=tkfont.Font(family="Microsoft YaHei", size=16,
                                                     weight="bold"), anchor="w")
        self.title_label.pack(fill="x", padx=20, pady=(10, 5))
        self.text = tk.Text(self.ui_panel, wrap="word", bg="#000000", fg="#dddddd",
                            font=self.text_font, relief="flat", padx=20, pady=5,
                            height=4, highlightthickness=0)
        self.text.pack(fill="x", expand=False)
        self.text.configure(state="disabled")
        self.doc_btn_frame = tk.Frame(self.ui_panel, bg="#000000")
        self.doc_btn_frame.pack(fill="x", padx=20, pady=(0, 10))

        self.toast_icon = tk.Label(self.toast_frame, text="💭",
                                   font=("Microsoft YaHei", 32),
                                   bg="#1a1a1a", fg="#888888")
        self.toast_icon.pack(pady=(15, 5))
        self.toast_text = tk.Text(self.toast_frame, wrap="word", bg="#1a1a1a",
                                  fg="#cccccc", font=self.dialog_font, relief="flat",
                                  padx=30, pady=10, height=4, highlightthickness=0)
        self.toast_text.pack(fill="both", expand=True, padx=20, pady=10)
        self.toast_text.configure(state="disabled")
        self.toast_btn = tk.Label(self.toast_frame, text="(点击此弹窗继续)",
                                  font=self.small_font, bg="#1a1a1a", fg="#666666",
                                  cursor="hand2")
        self.toast_btn.pack(pady=(0, 15))

        for w in (self.toast_frame, self.toast_icon, self.toast_text, self.toast_btn):
            w.bind("<Button-1>", lambda e: self.close_toast())

        self.death_label = tk.Label(self.death_overlay, text="", bg="#8b0000",
                                    fg="#ffffff",
                                    font=tkfont.Font(family="Microsoft YaHei", size=32,
                                                     weight="bold"), justify="center")
        self.death_label.pack(expand=True)

        self.load_records()
        self.show_main_menu()

    # ================= 基础工具 =================
    def load_records(self):
        record = load_json(RECORD_FILE, {"ngp": False, "deaths": []})
        state["is_ngp"] = record.get("ngp", False)
        state["death_history"] = record.get("deaths", [])

    def save_record(self):
        RECORD_FILE.write_text(
            json.dumps({"ngp": state["is_ngp"], "deaths": state["death_history"]}),
            encoding="utf-8")

    def hide_all_ui(self):
        for w in (self.top_bar, self.ui_panel, self.toast_frame, self.center_frame,
                  self.death_overlay, self.green_overlay, self.intro_frame,
                  self.archive_frame, self.memo_frame, self.menu_frame):
            try:
                w.place_forget()
            except tk.TclError:
                pass
        self._dialog_open = False

    def clear_frame(self, frame):
        if frame is None:
            return
        try:
            if not frame.winfo_exists():
                return
            for w in frame.winfo_children():
                try:
                    w.destroy()
                except tk.TclError:
                    pass
        except tk.TclError:
            pass

    def ensure_option_frame(self):
        if not hasattr(self, "option_frame") or self.option_frame is None:
            self.option_frame = tk.Frame(self.center_frame, bg="#000000")
        else:
            try:
                if not self.option_frame.winfo_exists():
                    self.option_frame = tk.Frame(self.center_frame, bg="#000000")
            except tk.TclError:
                self.option_frame = tk.Frame(self.center_frame, bg="#000000")
        return self.option_frame

    def set_image(self, filename, is_ending=False):
        try:
            self.bg_canvas.delete("all")
        except tk.TclError:
            return
        if not filename:
            return
        path = IMAGE_DIR / filename
        if not path.exists():
            return
        try:
            if HAS_PIL:
                img = Image.open(path).convert("RGBA")
                img.thumbnail((900, 850))
                if state["is_ngp"] and not is_ending:
                    eye_path = IMAGE_DIR / "eye.png"
                    if eye_path.exists():
                        eye = Image.open(eye_path).convert("RGBA")
                        alpha = int(255 * (0.1 + (state["corruption"] / 100) * 0.7))
                        if state["corruption"] >= 60:
                            r, g, b, a = eye.split()
                            r = r.point(lambda i: i * 2)
                            eye = Image.merge('RGBA', (r, g, b, a))
                        w, h = img.size
                        for _ in range(1 + state["corruption"] // 40):
                            ex = random.randint(0, max(0, w - 50))
                            ey = random.randint(0, max(0, h - 50))
                            eye_copy = eye.copy()
                            eye_copy.putalpha(alpha)
                            img.paste(eye_copy, (ex, ey), eye_copy)
                self.photo = ImageTk.PhotoImage(img)
            else:
                if path.suffix.lower() not in (".png", ".gif"):
                    return
                self.photo = tk.PhotoImage(file=str(path))
            self.bg_canvas.create_image(450, 425, image=self.photo, anchor="center")
        except Exception as e:
            print(f"[set_image 出错] {e}")

    def update_status(self):
        state["corruption"] = max(0, min(100, state["corruption"]))
        state["sanity"] = 100 - state["corruption"]
        s, c = state["sanity"], state["corruption"]
        bar_s = "█" * (s // 10) + "░" * (10 - s // 10)
        bar_c = "█" * (c // 10) + "░" * (10 - c // 10)
        if c >= 80:
            self.status.config(
                text=f"理智 {bar_s} {s:>3}    污染 {bar_c} {c:>3}  (它*们在*看你)",
                fg="#ff6666")
        elif c >= 40:
            self.status.config(
                text=f"理智 {bar_s} {s:>3}    污染 {bar_c} {c:>3}  (有些不对劲)",
                fg="#d8d8a8")
        else:
            self.status.config(
                text=f"理智 {bar_s} {s:>3}    污染 {bar_c} {c:>3}", fg="#888888")
        self.btn_memo.config(text=f"📁 备忘录 ({len(state['collected_docs'])})")

    def make_btn(self, parent, text, command, width=None, state="normal"):
        def wrapped():
            play_sound("click")
            command()

        return tk.Button(parent, text=text, command=wrapped, font=self.menu_font,
                         bg="#222", fg="#fff", relief="flat", cursor="hand2",
                         width=width, pady=10, state=state)

    # ================= 结局背景绘制 =================
    def _paint_overlay_bg(self, overlay, filename, fallback_color):
        w = max(self.root.winfo_width(), 900)
        h = max(self.root.winfo_height(), 850)
        path = IMAGE_DIR / filename

        for child in overlay.winfo_children():
            try:
                child.destroy()
            except tk.TclError:
                pass

        canvas = tk.Canvas(overlay, bg=fallback_color, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)

        if path.exists():
            try:
                if HAS_PIL:
                    img = Image.open(path).convert("RGBA").resize((w, h))
                    photo = ImageTk.PhotoImage(img)
                else:
                    photo = tk.PhotoImage(file=str(path))
                self.ending_bg_photo = photo
                canvas.create_image(0, 0, image=photo, anchor="nw")
                return canvas
            except Exception as e:
                print(f"[_paint_overlay_bg 图片失败] {e}")

        canvas.create_rectangle(0, 0, w, h, fill=fallback_color, outline="")
        if filename == "abyss_bg.png":
            cx, cy = w // 2, int(h * 0.42)
            for i in range(28):
                ratio = i / 28
                r = int(max(w, h) * 0.75 * (1 - ratio))
                red = int(8 + 120 * ratio)
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                   fill=f"#{red:02x}0202", outline="")
        return canvas

    # ================= 主菜单 / 档案室 =================
    def show_main_menu(self):
        try:
            self.archive_frame.unbind_all("<MouseWheel>")
        except tk.TclError:
            pass
        self.hide_all_ui()
        for f in (self.menu_frame, self.center_frame,
                  self.intro_frame, self.archive_frame, self.memo_frame,
                  self.doc_btn_frame):
            self.clear_frame(f)
        self.ensure_option_frame()
        self.set_image("welcome.png")
        self.menu_frame.place(relx=0.5, rely=0.5, anchor="center")

        title = "市立图书馆\n规则怪谈"
        color = "#e8e8e8"
        if state["is_ngp"]:
            title = "市立图书馆\n规则怪谈\n(你本不该回来)"
            color = "#ff6666"
        tk.Label(self.menu_frame, text=title, bg="#000000", fg=color,
                 font=self.title_font, justify="center").pack(pady=(0, 20))

        if SAVE_FILE.exists() and state["alive"]:
            self.make_btn(self.menu_frame, "继续游戏", self.load_game, width=15).pack(pady=10)
        btn_text = "再次进入" if state["is_ngp"] else "开始游戏"
        self.make_btn(self.menu_frame, btn_text, self.start_game, width=15).pack(pady=10)
        self.make_btn(self.menu_frame, "📖 档案室", self.show_archive, width=15).pack(pady=10)
        self.make_btn(self.menu_frame, "🔄 重置所有数据", self.reset_all_data, width=15).pack(pady=10)
        self.make_btn(self.menu_frame, "退出游戏", self.root.destroy, width=15).pack(pady=10)

    def reset_all_data(self):
        for f in (SAVE_FILE, RECORD_FILE, ARCHIVE_FILE):
            if f.exists():
                f.unlink()
        state.update({"is_ngp": False, "death_history": [], "alive": True,
                      "corruption": 0, "sanity": 100, "collected_docs": set()})
        self.show_main_menu()

    def show_archive(self):
        self.menu_frame.place_forget()
        self.clear_frame(self.archive_frame)
        self.archive_frame.place(relx=0.5, rely=0.5, anchor="center",
                                 relwidth=0.85, relheight=0.9)

        unlocked = load_json(ARCHIVE_FILE, [])

        tk.Label(self.archive_frame, text="📖 档案室", bg="#000000", fg="#e8e8e8",
                 font=tkfont.Font(family="Microsoft YaHei", size=26, weight="bold")
                 ).pack(pady=(10, 10))

        scroll_wrap = tk.Frame(self.archive_frame, bg="#000000")
        scroll_wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        canvas = tk.Canvas(scroll_wrap, bg="#000000", highlightthickness=0)
        scrollbar = tk.Scrollbar(scroll_wrap, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg="#000000")
        canvas.create_window((0, 0), window=inner, anchor="nw")

        for cat_name, items in ENDING_CATEGORIES.items():
            count = sum(1 for i in items if i in unlocked)
            tk.Label(inner, text=f"📁 {cat_name} ({count}/{len(items)})",
                     bg="#000000", fg="#aaaaaa",
                     font=tkfont.Font(family="Microsoft YaHei", size=18, weight="bold"),
                     anchor="w").pack(fill="x", pady=(15, 8))

            for item in items:
                if item in unlocked:
                    try:
                        title, _ = load_ending(item)
                    except Exception:
                        title = item
                    row = tk.Frame(inner, bg="#000000")
                    row.pack(fill="x", padx=30, pady=2)
                    btn = tk.Button(
                        row, text=f"  ✅ {title}", bg="#000000", fg="#a8d8a8",
                        activebackground="#1a2a1a", activeforeground="#d8ffd8",
                        font=tkfont.Font(family="Microsoft YaHei", size=14),
                        relief="flat", anchor="w", cursor="hand2",
                        command=lambda it=item: self.show_ending_detail(it))
                    btn.pack(side="left", fill="x", expand=True)
                else:
                    tk.Label(inner, text="  ❓ 尚未解锁", bg="#000000",
                             fg="#555555",
                             font=tkfont.Font(family="Microsoft YaHei", size=14),
                             anchor="w").pack(fill="x", padx=40, pady=2)

            if count == len(items):
                if cat_name == "逃离者名录":
                    egg_text = (
                        "逃离者名录 · 隐藏档案\n\n"
                        "你确实离开了这座图书馆。\n"
                        "但借阅证上的名字，还没有被划掉。\n\n"
                        "——档案室保留意见：逃离是否成立，存疑。"
                    )
                elif cat_name == "失踪者档案":
                    egg_text = (
                        "失踪者档案 · 隐藏档案\n\n"
                        "他们都不在了。\n"
                        "可每晚闭馆后，自习区依然有人翻书。"
                    )
                else:
                    egg_text = (
                        "深渊记录 · 隐藏档案\n\n"
                        "你看完了所有深渊结局。\n"
                        "现在轮到深渊看你了。"
                    )

                tk.Button(
                    inner, text="  🌟 [已收集齐，点击查看彩蛋]",
                    bg="#000000", fg="#d8d8a8",
                    activebackground="#1a1a1a", activeforeground="#fff",
                    font=tkfont.Font(family="Microsoft YaHei", size=14),
                    relief="flat", anchor="w", cursor="hand2",
                    command=lambda t=egg_text: self.show_egg(t)
                ).pack(fill="x", padx=40, pady=(0, 10))

        def on_inner_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        inner.bind("<Configure>", on_inner_configure)

        def on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", on_mousewheel)

        btn_bar = tk.Frame(self.archive_frame, bg="#000000")
        btn_bar.pack(fill="x", pady=(0, 10))
        self.make_btn(btn_bar, "返回主菜单", self.show_main_menu).pack()

    def show_ending_detail(self, ending_key):
        title, body = load_ending(ending_key)

        popup = tk.Toplevel(self.root)
        popup.title(f"结局回顾 · {title}")
        popup.geometry("700x600")
        popup.configure(bg="#000000")
        popup.transient(self.root)
        popup.grab_set()

        tk.Label(popup, text=title, bg="#000000", fg="#e8e8e8",
                 font=tkfont.Font(family="Microsoft YaHei", size=20, weight="bold")
                 ).pack(pady=(20, 10))

        frame = tk.Frame(popup, bg="#000000")
        frame.pack(fill="both", expand=True, padx=20, pady=10)
        txt = tk.Text(frame, wrap="word", bg="#111111", fg="#dddddd",
                      font=tkfont.Font(family="Microsoft YaHei", size=13),
                      relief="flat", padx=14, pady=12)
        txt.insert("1.0", body)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)

        tk.Button(popup, text="关闭", command=popup.destroy,
                  font=self.menu_font, bg="#222", fg="#fff", relief="flat",
                  width=12, pady=8, cursor="hand2").pack(pady=15)

    def show_egg(self, text):
        popup = tk.Toplevel(self.root)
        popup.title("彩蛋")
        popup.geometry("600x400")
        popup.configure(bg="#000000")
        popup.transient(self.root)
        popup.grab_set()

        tk.Label(popup, text="🌟 隐藏档案", bg="#000000", fg="#d8d8a8",
                 font=tkfont.Font(family="Microsoft YaHei", size=18, weight="bold")
                 ).pack(pady=(20, 10))

        frame = tk.Frame(popup, bg="#000000")
        frame.pack(fill="both", expand=True, padx=20, pady=10)
        txt = tk.Text(frame, wrap="word", bg="#111111", fg="#dddddd",
                      font=tkfont.Font(family="Microsoft YaHei", size=13),
                      relief="flat", padx=14, pady=12)
        txt.insert("1.0", text)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)

        tk.Button(popup, text="关闭", command=popup.destroy,
                  font=self.menu_font, bg="#222", fg="#fff", relief="flat",
                  width=12, pady=8, cursor="hand2").pack(pady=15)

    # ================= 前情提要 =================
    def start_game(self):
        self.hide_all_ui()
        self.clear_frame(self.intro_frame)
        self.set_image(None)
        self.intro_frame.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)

        intro_text = (
            "你收到了一张不请自来的借阅证。\n\n"
            "上面印着你的照片，和一行用血写成的字：\n\n"
            "“去查《索引》，划掉你的名字。”\n\n"
            "朋友说，那位大师或许能帮你。\n\n"
            "但你等不了了。\n\n"
            "今晚，你推开了市立图书馆的大门。"
        )

        if state["is_ngp"]:
            tk.Button(self.intro_frame, text="跳过前情提要 ▶", bg="#111111",
                      fg="#888888", font=self.small_font, relief="flat",
                      cursor="hand2",
                      command=self.begin_actual_game).place(x=20, y=20)

        center_frame = tk.Frame(self.intro_frame, bg="#000000")
        center_frame.place(relx=0.5, rely=0.4, anchor="center")
        self.intro_label = tk.Label(
            center_frame, text="", bg="#000000", fg="#ff4444",
            font=tkfont.Font(family="Microsoft YaHei", size=18, weight="bold"),
            justify="left")
        self.intro_label.pack()

        self.intro_text = intro_text
        self.intro_index = 0
        self.intro_skipped = False
        play_sound("confirm")
        self.type_effect()

        self.intro_frame.bind("<Button-1>", lambda e: self.begin_actual_game())

    def type_effect(self):
        if self.intro_index < len(self.intro_text):
            if not self.intro_skipped:
                self.intro_label.config(text=self.intro_text[:self.intro_index + 1])
            self.intro_index += 1
            self.root.after(100, self.type_effect)
        else:
            tk.Label(self.intro_frame, text="(点击屏幕任意位置继续)",
                     bg="#000000", fg="#555",
                     font=self.small_font).place(relx=0.5, rely=0.85, anchor="center")

    def begin_actual_game(self):
        self.intro_frame.unbind("<Button-1>")
        self.hide_all_ui()
        self.clear_frame(self.intro_frame)
        state.update({"corruption": 10 if state["is_ngp"] else 0,
                      "sanity": 100, "flags": set(), "alive": True,
                      "collected_docs": set(), "current_node": "gate"})
        self.top_bar.place(relx=0, rely=0, relwidth=1.0, height=40)
        self.show_node("gate")

    # ================= 存档 =================
    def load_game(self):
        data = load_json(SAVE_FILE, {})
        if not data:
            return
        self.hide_all_ui()
        state.update({
            "corruption": data.get("corruption", 0),
            "flags": set(data.get("flags", [])),
            "alive": data.get("alive", True),
            "collected_docs": set(data.get("collected_docs", [])),
            "current_node": data.get("current_node", "gate")
        })
        self.top_bar.place(relx=0, rely=0, relwidth=1.0, height=40)
        self.show_node(state["current_node"])

    def auto_save(self):
        if not state["alive"]:
            return
        data = {
            "corruption": state["corruption"],
            "flags": list(state["flags"]),
            "alive": state["alive"],
            "collected_docs": list(state["collected_docs"]),
            "current_node": self._last_node
        }
        SAVE_FILE.write_text(json.dumps(data), encoding="utf-8")

    # ================= 核心节点渲染 =================
    def close_toast(self):
        if not self._dialog_open:
            return
        self._dialog_open = False
        try:
            self.toast_frame.place_forget()
        except tk.TclError:
            pass
        if self._current_dialog_cb:
            cb = self._current_dialog_cb
            self._current_dialog_cb = None
            try:
                cb()
            except Exception as e:
                print(f"[close_toast 回调出错] {e}")
                traceback.print_exc()

    def show_node(self, node_id):
        self.center_frame.place_forget()
        self.memo_frame.place_forget()
        self.clear_frame(self.doc_btn_frame)
        self._last_node = node_id
        state["current_node"] = node_id
        self.update_status()
        self.auto_save()
        render = getattr(self, f"node_{node_id}", None)
        if render:
            render()

    def show_scene(self, node_id, image=None, options=None, doc=None):
        self.update_status()
        self.set_image(image)
        self._current_scene_config = {"options": options or [], "doc": doc}
        self.ui_panel.place_forget()
        self.center_frame.place_forget()
        self.toast_frame.place_forget()
        self.memo_frame.place_forget()
        self.green_overlay.place_forget()
        self.death_overlay.place_forget()
        self._dialog_open = False
        self._doc_viewed = False

        title, body = load_env(node_id)
        self.title_label.config(text=title, fg="#ffffff")
        self.text.configure(state="normal", height=4)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", body)
        self.text.configure(state="disabled")

        self.clear_frame(self.doc_btn_frame)
        self.ui_panel.place(relx=0.5, rely=0.72, anchor="center",
                            relwidth=0.8, height=200)

        def _after_delay():
            try:
                self._show_ui_and_dialog(node_id, options, doc)
            except Exception as e:
                print(f"[show_scene after 出错] {e}")
                traceback.print_exc()
                try:
                    self._show_center_options(options, doc)
                except Exception as e2:
                    print(f"[兜底也出错] {e2}")
                    traceback.print_exc()

        self.root.after(2000, _after_delay)

    def _show_ui_and_dialog(self, node_id, options, doc):
        try:
            th_text = load_thought(node_id)
        except Exception as e:
            print(f"[load_thought 出错] {e}")
            th_text = None

        if th_text and th_text.strip() and not th_text.strip().startswith("【缺失"):
            is_evil = state["corruption"] >= 40
            self.toast_text.configure(state="normal")
            self.toast_text.delete("1.0", "end")
            self.toast_text.insert("1.0", f"（{th_text}）")
            self.toast_text.configure(state="disabled")

            self._current_dialog_cb = lambda: self._show_center_options(options, doc)
            if is_evil:
                play_sound("glitch")
                self.toast_icon.config(text="👁️", fg="#ff4444")
                self.toast_text.config(fg="#ff6666")
                self.toast_frame.config(highlightbackground="#ff4444", bg="#1f1414")
            else:
                self.toast_icon.config(text="💭", fg="#888888")
                self.toast_text.config(fg="#cccccc")
                self.toast_frame.config(highlightbackground="#444444", bg="#1a1a1a")
            self._dialog_open = True
            self.toast_frame.place(relx=0.5, rely=0.45, anchor="center",
                                   relwidth=0.8, height=220)
            self.toast_frame.lift()
        else:
            self._show_center_options(options, doc)

    def _show_center_options(self, options, doc):
        option_frame = self.ensure_option_frame()
        self.clear_frame(option_frame)

        try:
            self.center_frame.place(relx=0.5, rely=0.45, anchor="center")
            option_frame.pack()
        except tk.TclError:
            self.center_frame = tk.Frame(self.root, bg="#000000")
            self.center_frame.place(relx=0.5, rely=0.45, anchor="center")
            self.option_frame = tk.Frame(self.center_frame, bg="#000000")
            self.option_frame.pack()
            option_frame = self.option_frame

        options = list(options or [])
        if self._last_node == "gate" and self._doc_viewed:
            options = [
                ("不读了，直接进借阅区", "read", self.node_borrow, None),
                ("去服务台问路", "ask_desk", self.node_desk, None),
                ("放下须知，转身离开图书馆", "leave_library",
                 lambda: self.trigger_ending("clean_0"), None)
            ]
            self._current_scene_config["options"] = options

        if doc:
            dt = "📄 重新查看文件" if self._doc_viewed else "📄 查看并收集文件"
            tk.Button(option_frame, text=dt,
                      command=lambda: self.show_document(doc),
                      font=self.menu_font, bg="#1a1a1a", fg="#fff",
                      relief="flat", padx=20, pady=12,
                      cursor="hand2", width=30).pack(pady=8)

        if not options and not doc:
            tk.Label(option_frame,
                     text="【此处没有可用选项，请检查 story/env 与节点配置】",
                     bg="#000000", fg="#ff6666", font=self.small_font).pack(pady=10)

        dynamic_labels = {
            ("borrow", "ignore_book"): {
                "flipped_book": "（你已经翻正过一本书，这次真的不看吗）",
                "knows_index": "（你知道《索引》存在，还要绕开吗）",
            },
            ("study", "answer_him"): {
                "silent": "（你刚才已经沉默过一次了）",
            },
            ("exit", "leave_building"): {
                "knows_index": "（你知道《索引》还没找到，真的走吗）",
            },
        }

        for label, action_key, cb, required_flag in options:
            if required_flag and required_flag not in state["flags"]:
                continue
            display_label = label
            btn_state = "normal"

            dyn_key = (self._last_node, action_key)
            if dyn_key in dynamic_labels:
                for flag, new_label in dynamic_labels[dyn_key].items():
                    if flag in state["flags"]:
                        display_label = new_label
                        break

            if self._doc_viewed and label == "不读了，直接进借阅区":
                display_label = "放下手中的《读者须知》，进入借阅区"
            if action_key in state["death_history"]:
                display_label = f"☠️ {label} (你记得这有多痛)"
                btn_state = "disabled"
            if state["corruption"] >= 80 and label == "当作没看见，推门出去":
                display_label = "（疯狂）从三楼跳下去"
                cb = lambda: self.trigger_ending("jump")

            def on_click(callback=cb, a_key=action_key):
                play_sound("confirm")
                self.center_frame.place_forget()
                try:
                    act_text = load_action(a_key, viewed=self._doc_viewed)
                except Exception as e:
                    print(f"[load_action 出错] {e}")
                    act_text = "（行动文本缺失）"

                self.toast_icon.config(text="👉", fg="#888888")
                self.toast_text.configure(state="normal")
                self.toast_text.delete("1.0", "end")
                self.toast_text.insert("1.0", act_text)
                self.toast_text.configure(state="disabled")

                self._current_dialog_cb = callback
                self._dialog_open = True
                self.toast_frame.place(relx=0.5, rely=0.45, anchor="center",
                                       relwidth=0.8, height=220)
                self.toast_frame.lift()

            tk.Button(option_frame, text=display_label, command=on_click,
                      font=self.menu_font, bg="#1a1a1a", fg="#fff",
                      relief="flat", padx=20, pady=12, cursor="hand2",
                      width=30, state=btn_state).pack(pady=8)

    # ================= 文件查看 =================
    def show_document(self, filename):
        state["collected_docs"].add(filename)
        self._doc_viewed = True
        self.update_status()
        self.center_frame.place_forget()
        self.memo_frame.place_forget()

        title, body = load_doc(filename)
        self.set_image("doc_paper.png")
        self.title_label.config(text=f"📄 {title}")
        self.text.configure(state="normal", height=12)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", body)
        self.text.configure(state="disabled")

        self.ui_panel.place(relx=0.5, rely=0.5, anchor="center",
                            relwidth=0.85, height=450)
        self.clear_frame(self.doc_btn_frame)

        def on_close():
            self.clear_frame(self.doc_btn_frame)
            title2, body2 = load_env(self._last_node)
            self.title_label.config(text=title2)
            self.text.configure(state="normal", height=4)
            self.text.delete("1.0", "end")
            self.text.insert("1.0", body2)
            self.text.configure(state="disabled")
            self.ui_panel.place(relx=0.5, rely=0.72, anchor="center",
                                relwidth=0.8, height=200)
            self._show_center_options(
                self._current_scene_config.get("options") or [],
                self._current_scene_config.get("doc"))

        tk.Button(self.doc_btn_frame, text="← 收起文件", command=on_close,
                  font=self.menu_font, bg="#222", fg="#fff", relief="flat",
                  padx=20, pady=8, cursor="hand2", width=15).pack()

    def _click_memo(self):
        self.center_frame.place_forget()
        self.ui_panel.place_forget()
        self.clear_frame(self.memo_frame)
        self.memo_frame.place(relx=0.5, rely=0.5, anchor="center",
                              width=350, height=400)
        tk.Label(self.memo_frame, text="📁 备忘录", bg="#111", fg="#fff",
                 font=self.menu_font).pack(pady=10)
        if not state["collected_docs"]:
            tk.Label(self.memo_frame, text="空空如也", bg="#111", fg="#555",
                     font=self.small_font).pack(pady=20)
        else:
            for doc_file in sorted(state["collected_docs"]):
                title, _ = load_doc(doc_file)
                tk.Button(self.memo_frame, text=f"📄 {title}",
                          command=lambda f=doc_file: self.show_document(f),
                          font=self.small_font, bg="#222", fg="#fff",
                          relief="flat", width=25, pady=5).pack(pady=4)
        tk.Button(self.memo_frame, text="关闭",
                  command=lambda: self.memo_frame.place_forget(),
                  font=self.small_font, bg="#332222", fg="#fff",
                  relief="flat", width=10, pady=5).pack(pady=15)
        self.memo_frame.lift()

    # ================= 结局 =================
    def trigger_ending(self, ending_key):
        state["alive"] = False
        self.hide_all_ui()
        self.clear_frame(self.doc_btn_frame)

        if ending_key not in ["clean_0", "clean", "fake_smile"]:
            if self._last_node and self._last_node != "gate":
                if self._last_node not in state["death_history"]:
                    state["death_history"].append(self._last_node)
            state["is_ngp"] = True
            self.save_record()

        unlocked = load_json(ARCHIVE_FILE, [])
        if ending_key not in unlocked:
            unlocked.append(ending_key)
            ARCHIVE_FILE.write_text(json.dumps(unlocked), encoding="utf-8")
        if SAVE_FILE.exists():
            SAVE_FILE.unlink()

        title, body = load_ending(ending_key)
        is_green = ending_key in ["clean_0", "clean", "fake_smile"]
        self._pending_ending = (ending_key, title, body, is_green)

        self.ui_panel.place_forget()
        self.center_frame.place_forget()
        self.toast_frame.place_forget()

        def show_verdict():
            self.ui_panel.place_forget()
            self.center_frame.place_forget()
            self.toast_frame.place_forget()

            if is_green:
                self.death_overlay.place_forget()
                self.green_overlay.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
                self.green_overlay.lift()

                self._paint_overlay_bg(self.green_overlay, "green_bg.png", "#071507")

                self.toast_icon.config(text="🌿", fg="#a8d8a8")
                self.toast_text.configure(state="normal", fg="#a8d8a8")
                self.toast_text.delete("1.0", "end")
                self.toast_text.insert(
                    "1.0",
                    "你似乎真的逃离了这里。\n\n是否要彻底清除这段可怕的记忆，重归无知？")
                self.toast_text.configure(state="disabled")
                self.toast_frame.config(highlightbackground="#a8d8a8", bg="#0d1f0d")
                self.toast_btn.config(text="(点击此弹窗：抹除记忆，重置游戏)")

                def reset_ngp():
                    if RECORD_FILE.exists():
                        RECORD_FILE.unlink()
                    state["is_ngp"] = False
                    state["death_history"] = []
                    self.show_main_menu()

                self._current_dialog_cb = reset_ngp
                self._dialog_open = True
                self.toast_frame.place(relx=0.5, rely=0.35, anchor="center",
                                       relwidth=0.7)
                self.toast_frame.lift()

                self.clear_frame(self.center_frame)
                self.option_frame = tk.Frame(self.center_frame, bg="#000000")
                self.option_frame.pack()

                btn_view = tk.Button(
                    self.option_frame, text="查看结局正文",
                    command=self._show_ending_text,
                    font=self.menu_font, bg="#1a2a1a", fg="#c8f0c8",
                    relief="flat", padx=20, pady=8, cursor="hand2", width=18)
                btn_view.pack(pady=(0, 8))

                btn_loop = self.make_btn(
                    self.option_frame, "带着记忆，继续轮回",
                    self.show_main_menu, width=18)
                btn_loop.pack(pady=8)

                tk.Label(self.option_frame,
                         text=f"（可前往档案室查询「{title}」结局）",
                         bg="#000000", fg="#666666",
                         font=self.small_font).pack(pady=(4, 0))

                self.center_frame.place(relx=0.5, rely=0.72, anchor="center")
                self.center_frame.lift()
            else:
                play_sound("glitch")
                self.green_overlay.place_forget()
                self.death_overlay.configure(bg="#050000")
                self.death_overlay.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
                self.death_overlay.lift()

                canvas = self._paint_overlay_bg(self.death_overlay,
                                                "abyss_bg.png", "#050000")

                verdicts = {
                    "jump": "你已死亡。\n下坠的尽头是深渊。",
                    "crawl": "你已死亡。\n你成为了养分。",
                    "fake": "你已死亡。\n这不是现实。",
                    "erode": "你已死亡。\n你不再是你。",
                    "abyss": "你已死亡。\n你连自己都忘了。",
                    "index": "你已死亡。\n借阅中。",
                    "redcoat": "你已死亡。\n换班了。",
                    "redcoat_child": "你已死亡。\n故事开始了。",
                    "extra_child": "你已死亡。\n你从未离开。",
                    "look_back": "你已死亡。\n你不该回头。",
                    "forget": "你已死亡。\n名字被抹除了。",
                    "mop": "你已死亡。\n你是谁？",
                    "third_floor": "你已死亡。\n欢迎回家。",
                    "third_escape": "你已死亡。\n循环继续。"
                }
                text = verdicts.get(ending_key, "你已死亡。\n你被吞噬了。")

                w = max(self.root.winfo_width(), 900)
                h = max(self.root.winfo_height(), 850)
                canvas.create_text(
                    w // 2, int(h * 0.40),
                    text=text,
                    fill="#ff5555" if ending_key in ABYSS_ENDINGS else "#ffffff",
                    font=("Microsoft YaHei", 34, "bold"),
                    justify="center"
                )

                self.clear_frame(self.center_frame)
                self.option_frame = tk.Frame(self.center_frame, bg="#050000")
                self.option_frame.pack()

                btn_view = tk.Button(
                    self.option_frame, text="查看结局正文",
                    command=self._show_ending_text,
                    font=self.menu_font, bg="#2a1a1a", fg="#f0c8c8",
                    relief="flat", padx=20, pady=8, cursor="hand2", width=18)
                btn_view.pack(pady=(0, 8))

                btn_again = self.make_btn(
                    self.option_frame, "重新面对深渊",
                    self.show_main_menu, width=18)
                btn_again.pack(pady=8)

                tk.Label(self.option_frame,
                         text=f"（可前往档案室查询「{title}」结局）",
                         bg="#050000", fg="#666666",
                         font=self.small_font).pack(pady=(4, 0))

                self.center_frame.place(relx=0.5, rely=0.76, anchor="center")
                self.center_frame.lift()

        self.root.after(2000, show_verdict)

    def _show_ending_text(self):
        if not self._pending_ending:
            return
        ending_key, title, body, is_green = self._pending_ending
        self.title_label.config(text=title)
        self.text.configure(state="normal", height=4)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", body)
        self.text.configure(state="disabled")
        self.ui_panel.place(relx=0.5, rely=0.30, anchor="center",
                            relwidth=0.8, height=220)
        self.ui_panel.lift()

    # ================= 剧情节点 =================
    def node_gate(self):
        self._last_node = "gate"
        opts = [
            ("不读了，直接进借阅区", "read", self.node_borrow, None),
            ("去服务台问路", "ask_desk", self.node_desk, None)
        ]
        self.show_scene("gate", image="welcome.png",
                        doc="01_读者须知.txt", options=opts)

    def node_desk(self):
        state["corruption"] += 10
        self._last_node = "desk"
        self.show_scene("desk", options=[
            ("问“三楼怎么走”", "ask_third", self.node_ask_third, None),
            ("问《索引》在哪", "ask_index", self.node_ask_index, None),
            ("说声谢谢，自己走开", "leave_desk", self.node_borrow, None)
        ])

    def node_ask_third(self):
        state["corruption"] += 20
        self._last_node = "ask_third"
        self.show_scene("ask_third", options=[
            ("坚持说“可是有楼梯”", "insist_stair", self.node_ask_third_insist, None),
            ("改口说“我记错了”", "admit_wrong", self.node_borrow, None)
        ])

    def node_ask_third_insist(self):
        state["corruption"] += 30
        state["flags"].add("insisted_third")
        self._last_node = "ask_third_insist"
        self.show_scene("ask_third_insist", doc="02_馆员手册.txt",
                        options=[("读完手册，去借阅区", "read_manual",
                                  self.node_borrow, None)])

    def node_ask_index(self):
        state["corruption"] += 20
        self._last_node = "ask_index"
        self.show_scene("ask_index", options=[
            ("说“那算了”", "drop_index", self.node_borrow, None),
            ("追问“可是书架上明明有”", "push_index", self.node_index_push, None)
        ])

    def node_index_push(self):
        state["corruption"] += 40
        state["flags"].add("knows_index")
        self._last_node = "index_push"
        self.show_scene("index_push", options=[
            ("离开服务台", "leave_desk", self.node_borrow, None)
        ])

    def node_borrow(self):
        self._last_node = "borrow"
        self.show_scene("borrow", image="borrow.png", options=[
            ("抽出那本朝内的书", "pull_book", self.node_pull_book, None),
            ("把书翻正", "flip_book", self.node_flip_book, None),
            ("当作没看见，往自习区走", "ignore_book", self.node_study, None),
            ("先问问旁边那个读者", "ask_reader", self.node_ask_reader, None)
        ])

    def node_pull_book(self):
        self._last_node = "pull_book"
        self.show_scene("pull_book", options=[
            ("回头", "look_back", lambda: self.trigger_ending("index"), None),
            ("把书塞回去，装作没事", "put_back", self.node_borrow_calm, None)
        ])

    def node_borrow_calm(self):
        state["corruption"] += 20
        self._last_node = "borrow_calm"
        self.show_scene("borrow_calm", options=[
            ("快步走向自习区", "run_study", self.node_study, None)
        ])

    def node_flip_book(self):
        state["corruption"] += 30
        state["flags"].add("flipped_book")
        self._last_node = "flip_book"
        self.show_scene("flip_book", options=[
            ("走过去看看", "go_redcoat", self.node_redcoat, None),
            ("赶紧离开", "run_study", self.node_study, None)
        ])

    def node_ask_reader(self):
        state["corruption"] += 20
        self._last_node = "ask_reader"
        self.show_scene("ask_reader", options=[
            ("说“没有，我随便问问”", "deny_third", self.node_study, None),
            ("说“对，三楼怎么走”", "ask_third_reader",
             self.node_ask_third_reader, None)
        ])

    def node_ask_third_reader(self):
        state["corruption"] += 35
        state["flags"].add("met_third_reader")
        self._last_node = "ask_third_reader"
        self.show_scene("ask_third_reader", options=[
            ("往自习区走", "go_study", self.node_study, None)
        ])

    def node_redcoat(self):
        self._last_node = "redcoat"
        self.show_scene("redcoat", options=[
            ("微笑，从他身边走开", "smile_leave", self.node_study, None),
            ("盯着他看", "stare_redcoat",
             lambda: self.trigger_ending("redcoat"), None),
            ("问他《索引》在哪", "ask_index_redcoat",
             self.node_redcoat_index, None),
            ("问他“你是新来的吗”", "ask_new", self.node_redcoat_ask, None)
        ])

    def node_redcoat_index(self):
        state["corruption"] += 35
        state["flags"].add("asked_index")
        self._last_node = "redcoat_index"
        self.show_scene("redcoat_index", options=[
            ("去地下室", "go_basement", self.node_basement, None),
            ("不去，离开借阅区", "leave_borrow", self.node_study, None)
        ])

    def node_redcoat_ask(self):
        self._last_node = "redcoat_ask"
        self.show_scene("redcoat_ask", options=[
            ("说“没有”", "deny_song", self.node_study, None),
            ("说“还没”", "admit_song", self.node_redcoat_index, None)
        ])

    def node_basement(self):
        state["corruption"] += 30
        self._last_node = "basement"
        self.show_scene("basement", options=[
            ("翻开它", "open_book",
             lambda: self.trigger_ending("forget"), None),
            ("不碰它，原路返回", "leave_basement", self.node_study, None)
        ])

    def node_study(self):
        self._last_node = "study"
        self.show_scene("study", image="study.png", options=[
            ("回答他", "answer_him",
             lambda: self.trigger_ending("fake"), None),
            ("保持沉默，继续看书", "keep_silent",
             self.node_study_silent, None),
            ("抬头看他", "look_up", self.node_study_look, None),
            ("起身离开", "leave_study", self.node_closing, None)
        ])

    def node_study_silent(self):
        state["flags"].add("silent")
        self._last_node = "study_silent"
        self.show_scene("study_silent", options=[
            ("继续待着", "stay_longer", self.node_child_area, None)
        ])

    def node_study_look(self):
        state["corruption"] += 25
        self._last_node = "study_look"
        self.show_scene("study_look", doc="03_揉皱的纸条.txt", options=[
            ("不碰纸条，离开", "ignore_note", self.node_closing, None),
            ("去少儿区", "go_child", self.node_child_area, None)
        ])

    def node_child_area(self):
        self._last_node = "child"
        self.show_scene("child", image="child.png", doc="05_少儿区告示.txt",
                        options=[
            ("继续听下去", "keep_listen",
             self.node_child_listen, None),
            ("数一数这里有几个孩子", "count_child",
             self.node_child_count, None),
            ("翻开那本封面在哭的书", "read_crying_book",
             lambda: self.trigger_ending("forget"), None),
            ("走向书架最里面那一排", "go_inner_shelf",
             lambda: self.trigger_ending("look_back"), None),
            ("离开，去闭馆音乐那边", "leave_child",
             self.node_closing, None)
        ])

    def node_child_listen(self):
        state["corruption"] += 20
        self._last_node = "child_listen"
        self.show_scene("child_listen", options=[
            ("移开视线", "look_away", self.node_child_count, None),
            ("和她对视", "look_eye",
             lambda: self.trigger_ending("redcoat_child"), None)
        ])

    def node_child_count(self):
        state["corruption"] += 20
        self._last_node = "child_count"
        self.show_scene("child_count", options=[
            ("走过去看看", "walk_child",
             lambda: self.trigger_ending("extra_child"), None),
            ("面朝门站着，等它离开", "face_door",
             self.node_child_wait, None),
            ("赶紧走", "leave_quick", self.node_closing, None)
        ])

    def node_child_wait(self):
        state["flags"].add("waited_child")
        self._last_node = "child_wait"
        self.show_scene("child_wait", options=[
            ("离开少儿区", "leave_child_area", self.node_closing, None)
        ])

    def node_closing(self):
        self._last_node = "closing"
        self.show_scene("closing", image="closing.png", doc="04_闭馆广播.txt",
                        options=[
            ("立刻往大门走", "go_exit", self.node_exit, None),
            ("去走廊看看是谁在拖地", "go_cleaning",
             self.node_cleaning, None),
            ("去自习区看看还有没有人", "go_closing_study",
             self.node_closing_study, None),
            ("回头看一眼", "look_back",
             lambda: self.trigger_ending("look_back"), None),
            ("站在原地，听完第二首曲子", "listen_second",
             lambda: self.node_listen_second, None),
            ("听见有人喊我的名字，答应一声", "answer_name",
             lambda: self.trigger_ending("redcoat"), None)
        ])

    def node_listen_second(self):
        state["flags"].add("heard_second_song")
        state["corruption"] += 30
        self._last_node = "listen_second"
        self.show_scene("listen_second", options=[
            ("继续走向大门", "go_exit", self.node_exit, None)
        ])

    def node_cleaning(self):
        self._last_node = "cleaning"
        self.show_scene("cleaning", image="cleaning.png",
                        doc="06_保洁交接记录.txt", options=[
            ("问他“第二首放了会怎样”", "ask_second",
             self.node_cleaning_ask, None),
            ("说声谢谢，赶紧走", "thank_leave", self.node_exit, None),
            ("问他“三楼有什么”", "ask_third_clean",
             self.node_cleaning_third, None)
        ])

    def node_cleaning_ask(self):
        state["corruption"] += 20
        self._last_node = "cleaning_ask"
        self.show_scene("cleaning_ask", options=[
            ("去拖把间躲一躲", "hide_mop", self.node_mop_room, None),
            ("还是赶紧走", "leave_quick", self.node_exit, None)
        ])

    def node_cleaning_third(self):
        state["corruption"] += 35
        self._last_node = "cleaning_third"
        self.show_scene("cleaning_third", options=[
            ("不再问，离开", "stop_ask", self.node_exit, None),
            ("问他“那现在说话的是哪个你”", "ask_which",
             lambda: self.trigger_ending("mop"), None)
        ])

    def node_mop_room(self):
        state["flags"].add("hid_mop")
        self._last_node = "mop_room"
        self.show_scene("mop_room", options=[
            ("等音乐停了再出去", "wait_music", self.node_exit_late, None),
            ("忍不住推开门缝看一眼", "open_crack",
             lambda: self.trigger_ending("mop"), None)
        ])

    def node_exit(self):
        self._last_node = "exit"
        if state["corruption"] >= 30:
            self.show_scene("exit", image="exit.png", options=[
                ("上楼看看", "go_third", self.node_third_floor, None),
                ("看看铁门上的刻字", "read_door",
                 lambda: self.show_document("08_铁门刻字.txt"), None),
                ("冲着三楼大喊一声“有人吗？”", "shout_third",
                 lambda: self.trigger_ending("crawl"), None),
                ("当作没看见，推门出去", "leave_building",
                 self.node_final_door, None)
            ])
        else:
            self.show_scene("exit", image="exit.png", options=[
                ("推门出去", "leave_building", self.node_final_door, None)
            ])

    def node_final_door(self):
        c = state["corruption"]
        if c >= 100:
            self.trigger_ending("abyss")
        elif c >= 60:
            self.trigger_ending("fake")
        elif ("knows_index" in state["flags"]
              or "heard_second_song" in state["flags"]):
            self.trigger_ending("erode")
        elif c >= 30:
            self.trigger_ending("fake_smile")
        else:
            self.trigger_ending("clean")

    def node_exit_late(self):
        self._last_node = "exit_late"
        self.show_scene("exit_late", options=[
            ("走出去", "leave_room", self.node_final_door, None)
        ])

    def node_third_floor(self):
        self._last_node = "third_floor"
        self.show_scene("third_floor", options=[
            ("找个位置坐下", "sit_down",
             lambda: self.trigger_ending("third_floor"), None),
            ("转身下楼", "turn_down",
             lambda: self.trigger_ending("third_escape"), None)
        ])

    def node_closing_study(self):
        self._last_node = "closing_study"
        self.show_scene("closing_study", options=[
            ("微笑，走开", "smile_walk", self.node_exit, None),
            ("盯着他看", "stare_him",
             lambda: self.trigger_ending("redcoat"), None),
            ("问他“你是最后一个走的人吗”", "ask_last",
             lambda: self.trigger_ending("redcoat_child"), None),
            ("去自习区看看是谁在翻书", "check_study",
             lambda: self.trigger_ending("redcoat"), None)
        ])


# ================= 启动 =================
def _tk_exception_handler(exc, val, tb):
    print("=" * 60)
    print("Tkinter 回调异常：")
    traceback.print_exception(exc, val, tb)
    print("=" * 60)


if __name__ == "__main__":
    root = tk.Tk()
    root.report_callback_exception = _tk_exception_handler
    app = GameApp(root)
    root.mainloop()