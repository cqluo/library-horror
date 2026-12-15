import json
import random
from pathlib import Path
import streamlit as st
from PIL import Image, ImageOps

BASE_DIR = Path(__file__).resolve().parent
STORY_DIR = BASE_DIR / "story"
IMAGE_DIR = BASE_DIR / "images"

ENV_DIR = STORY_DIR / "env"
THOUGHT_DIR = STORY_DIR / "thought"
ACTION_DIR = STORY_DIR / "action"
ENDING_DIR = STORY_DIR / "ending"
DOC_DIR = STORY_DIR

st.set_page_config(page_title="市立图书馆规则怪谈", page_icon="📖",
                   layout="centered", initial_sidebar_state="collapsed")

ENDING_CATEGORIES = {
    "逃离者名录": ["clean_0", "clean", "fake_smile"],
    "失踪者档案": ["index", "redcoat", "redcoat_child", "extra_child", "look_back",
                   "forget", "mop", "third_floor", "third_escape", "jump", "crawl"],
    "深渊记录": ["fake", "erode", "abyss"]
}

# ---------------- 文本引擎 ----------------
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
    c = st.session_state.get("corruption", 0)
    ngp = "_ngp" if st.session_state.get("is_ngp", False) else ""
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
    c = st.session_state.get("corruption", 0)
    order = ["_high"] if c >= 80 else (["_mid", "_low"] if c >= 40 else ["_low"])
    ngp = "_ngp" if st.session_state.get("is_ngp", False) else ""
    flags = st.session_state.get("flags", set())
    if node_id == "redcoat" and "flipped_book" in flags:
        t = _load_leveled(THOUGHT_DIR, f"{node_id}_flipped", order)
        if t:
            return t
    if node_id == "child_wait" and "silent" in flags:
        t = _load_leveled(THOUGHT_DIR, f"{node_id}_silent", order)
        if t:
            return t
    return _load_leveled(THOUGHT_DIR, f"{node_id}{ngp}", order)

def load_action(action_key, viewed=False):
    c = st.session_state.get("corruption", 0)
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

# ---------------- 状态初始化 ----------------
def init_state():
    defaults = {
        "page": "menu",
        "corruption": 0,
        "flags": set(),
        "alive": True,
        "collected_docs": set(),
        "current_node": "gate",
        "is_ngp": False,
        "death_history": [],
        "archive": [],
        "doc_viewed": False,
        "pending_action": None,
        "pending_cb": None,
        "last_node": "gate",
        "show_doc": None,
        "ending_key": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

init_state()

def goto_node(node_id):
    st.session_state.current_node = node_id
    st.session_state.page = "scene"
    st.session_state.pending_action = None
    st.session_state.pending_cb = None
    st.session_state.doc_viewed = False
    st.session_state.show_doc = None
    st.session_state.last_node = node_id

def trigger_ending(key):
    st.session_state.alive = False
    st.session_state.ending_key = key
    st.session_state.page = "ending"
    if key not in ["clean_0", "clean", "fake_smile"]:
        if st.session_state.last_node and st.session_state.last_node != "gate":
            if st.session_state.last_node not in st.session_state.death_history:
                st.session_state.death_history.append(st.session_state.last_node)
        st.session_state.is_ngp = True
    if key not in st.session_state.archive:
        st.session_state.archive.append(key)

def start_game():
    st.session_state.update({
        "corruption": 10 if st.session_state.is_ngp else 0,
        "flags": set(),
        "alive": True,
        "collected_docs": set(),
        "current_node": "gate",
        "page": "scene",
        "pending_action": None,
        "pending_cb": None,
        "doc_viewed": False,
        "show_doc": None,
        "ending_key": None,
    })
    st.session_state.last_node = "gate"

def back_to_menu():
    st.session_state.page = "menu"

def reset_all():
    st.session_state.update({
        "corruption": 0, "flags": set(), "alive": True,
        "collected_docs": set(), "current_node": "gate",
        "is_ngp": False, "death_history": [], "archive": [],
        "doc_viewed": False, "pending_action": None,
        "pending_cb": None, "ending_key": None, "page": "menu",
    })

# ---------------- 节点渲染配置 ----------------
NODE_OPTIONS = {
    "gate": [
        ("不读了，直接进借阅区", "read", "borrow", None),
        ("去服务台问路", "ask_desk", "desk", None),
    ],
    "desk": [
        ("问“三楼怎么走”", "ask_third", "ask_third", None),
        ("问《索引》在哪", "ask_index", "ask_index", None),
        ("说声谢谢，自己走开", "leave_desk", "borrow", None),
    ],
    "ask_third": [
        ("坚持说“可是有楼梯”", "insist_stair", "ask_third_insist", None),
        ("改口说“我记错了”", "admit_wrong", "borrow", None),
    ],
    "ask_third_insist": [
        ("读完手册，去借阅区", "read_manual", "borrow", None),
    ],
    "ask_index": [
        ("说“那算了”", "drop_index", "borrow", None),
        ("追问“可是书架上明明有”", "push_index", "index_push", None),
    ],
    "index_push": [
        ("离开服务台", "leave_desk", "borrow", None),
    ],
    "borrow": [
        ("抽出那本朝内的书", "pull_book", "pull_book", None),
        ("把书翻正", "flip_book", "flip_book", None),
        ("当作没看见，往自习区走", "ignore_book", "study", None),
        ("先问问旁边那个读者", "ask_reader", "ask_reader", None),
    ],
    "pull_book": [
        ("回头", "look_back", "ENDING:index", None),
        ("把书塞回去，装作没事", "put_back", "borrow_calm", None),
    ],
    "borrow_calm": [
        ("快步走向自习区", "run_study", "study", None),
    ],
    "flip_book": [
        ("走过去看看", "go_redcoat", "redcoat", None),
        ("赶紧离开", "run_study", "study", None),
    ],
    "ask_reader": [
        ("说“没有，我随便问问”", "deny_third", "study", None),
        ("说“对，三楼怎么走”", "ask_third_reader", "ask_third_reader", None),
    ],
    "ask_third_reader": [
        ("往自习区走", "go_study", "study", None),
    ],
    "redcoat": [
        ("微笑，从他身边走开", "smile_leave", "study", None),
        ("盯着他看", "stare_redcoat", "ENDING:redcoat", None),
        ("问他《索引》在哪", "ask_index_redcoat", "redcoat_index", None),
        ("问他“你是新来的吗”", "ask_new", "redcoat_ask", None),
    ],
    "redcoat_index": [
        ("去地下室", "go_basement", "basement", None),
        ("不去，离开借阅区", "leave_borrow", "study", None),
    ],
    "redcoat_ask": [
        ("说“没有”", "deny_song", "study", None),
        ("说“还没”", "admit_song", "redcoat_index", None),
    ],
    "basement": [
        ("翻开它", "open_book", "ENDING:forget", None),
        ("不碰它，原路返回", "leave_basement", "study", None),
    ],
    "study": [
        ("回答他", "answer_him", "ENDING:fake", None),
        ("保持沉默，继续看书", "keep_silent", "study_silent", None),
        ("抬头看他", "look_up", "study_look", None),
        ("起身离开", "leave_study", "closing", None),
    ],
    "study_silent": [
        ("继续待着", "stay_longer", "child", None),
    ],
    "study_look": [
        ("不碰纸条，离开", "ignore_note", "closing", None),
        ("去少儿区", "go_child", "child", None),
    ],
    "child": [
        ("继续听下去", "keep_listen", "child_listen", None),
        ("数一数这里有几个孩子", "count_child", "child_count", None),
        ("翻开那本封面在哭的书", "read_crying_book", "ENDING:forget", None),
        ("走向书架最里面那一排", "go_inner_shelf", "ENDING:look_back", None),
        ("离开，去闭馆音乐那边", "leave_child", "closing", None),
    ],
    "child_listen": [
        ("移开视线", "look_away", "child_count", None),
        ("和她对视", "look_eye", "ENDING:redcoat_child", None),
    ],
    "child_count": [
        ("走过去看看", "walk_child", "ENDING:extra_child", None),
        ("面朝门站着，等它离开", "face_door", "child_wait", None),
        ("赶紧走", "leave_quick", "closing", None),
    ],
    "child_wait": [
        ("离开少儿区", "leave_child_area", "closing", None),
    ],
    "closing": [
        ("立刻往大门走", "go_exit", "exit", None),
        ("去走廊看看是谁在拖地", "go_cleaning", "cleaning", None),
        ("去自习区看看还有没有人", "go_closing_study", "closing_study", None),
        ("回头看一眼", "look_back", "ENDING:look_back", None),
        ("站在原地，听完第二首曲子", "listen_second", "ENDING:erode", None),
        ("听见有人喊我的名字，答应一声", "answer_name", "ENDING:redcoat", None),
    ],
    "cleaning": [
        ("问他“第二首放了会怎样”", "ask_second", "cleaning_ask", None),
        ("说声谢谢，赶紧走", "thank_leave", "exit", None),
        ("问他“三楼有什么”", "ask_third_clean", "cleaning_third", None),
    ],
    "cleaning_ask": [
        ("去拖把间躲一躲", "hide_mop", "mop_room", None),
        ("还是赶紧走", "leave_quick", "exit", None),
    ],
    "cleaning_third": [
        ("不再问，离开", "stop_ask", "exit", None),
        ("问他“那现在说话的是哪个你”", "ask_which", "ENDING:mop", None),
    ],
    "mop_room": [
        ("等音乐停了再出去", "wait_music", "exit_late", None),
        ("忍不住推开门缝看一眼", "open_crack", "ENDING:mop", None),
    ],
    "exit_late": [
        ("走出去", "leave_room", "final_door", None),
    ],
    "third_floor": [
        ("找个位置坐下", "sit_down", "ENDING:third_floor", None),
        ("转身下楼", "turn_down", "ENDING:third_escape", None),
    ],
    "closing_study": [
        ("微笑，走开", "smile_walk", "exit", None),
        ("盯着他看", "stare_him", "ENDING:redcoat", None),
        ("问他“你是最后一个走的人吗”", "ask_last", "ENDING:redcoat_child", None),
        ("去自习区看看是谁在翻书", "check_study", "ENDING:redcoat_child", None),
    ],
}

NODE_DOCS = {
    "gate": "01_读者须知.txt",
    "ask_third_insist": "02_馆员手册.txt",
    "study_look": "03_揉皱的纸条.txt",
    "child": "05_少儿区告示.txt",
    "closing": "04_闭馆广播.txt",
    "cleaning": "06_保洁交接记录.txt",
}

NODE_IMAGES = {
    "gate": "welcome.png",
    "borrow": "borrow.png",
    "study": "study.png",
    "child": "child.png",
    "closing": "closing.png",
    "cleaning": "cleaning.png",
    "exit": "exit.png",
}

# ---------------- 动态选项文字 ----------------
DYNAMIC_LABELS = {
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

# ---------------- 页面渲染 ----------------
def render_image(filename):
    if not filename:
        return
    path = IMAGE_DIR / filename
    if not path.exists():
        return
    try:
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)
        st.image(img, use_column_width=True)
    except Exception:
        pass

def render_menu():
    st.title("市立图书馆规则怪谈")
    if st.session_state.is_ngp:
        st.caption("你本不该回来")
    render_image("welcome.png")
    st.write("——")
    if st.button("开始游戏 / 再次进入", use_container_width=True):
        start_game()
        st.rerun()
    if st.button("📖 档案室", use_container_width=True):
        st.session_state.page = "archive"
        st.rerun()
    if st.button("🔄 重置所有数据", use_container_width=True):
        reset_all()
        st.rerun()

def render_archive():
    st.title("📖 档案室")
    unlocked = st.session_state.archive
    for cat_name, items in ENDING_CATEGORIES.items():
        count = sum(1 for i in items if i in unlocked)
        st.subheader(f"📁 {cat_name} ({count}/{len(items)})")
        for item in items:
            if item in unlocked:
                title, body = load_ending(item)
                with st.expander(f"✅ {title}"):
                    st.write(body)
            else:
                st.write("❓ 尚未解锁")
    if st.button("返回主菜单", use_container_width=True):
        back_to_menu()
        st.rerun()

def render_scene():
    node_id = st.session_state.current_node

    # 顶部状态
    c = st.session_state.corruption
    st.progress(max(0, min(100, c)) / 100)
    st.caption(f"污染度 {c} / 100")

    # 文档查看
    if st.session_state.show_doc:
        filename = st.session_state.show_doc
        title, body = load_doc(filename)
        st.subheader(f"📄 {title}")
        st.write(body)
        if st.button("← 收起文件"):
            st.session_state.show_doc = None
            st.rerun()
        return

    # 场景图 + 文本
    render_image(NODE_IMAGES.get(node_id))
    title, body = load_env(node_id)
    st.subheader(title)
    st.write(body)

    # 文档按钮
    doc_file = NODE_DOCS.get(node_id)
    if doc_file:
        label = "📄 重新查看文件" if st.session_state.doc_viewed else "📄 查看并收集文件"
        if st.button(label, use_container_width=True):
            st.session_state.collected_docs.add(doc_file)
            st.session_state.doc_viewed = True
            st.session_state.show_doc = doc_file
            st.rerun()

    # 心理独白
    th_text = load_thought(node_id)
    if th_text:
        st.info(f"（{th_text}）")

    # 选项
    options = NODE_OPTIONS.get(node_id, [])

    if node_id == "gate" and st.session_state.doc_viewed:
        options = [
            ("不读了，直接进借阅区", "read", "borrow", None),
            ("去服务台问路", "ask_desk", "desk", None),
            ("放下须知，转身离开图书馆", "leave_library", "ENDING:clean_0", None),
        ]

    for label, action_key, target, required_flag in options:
        if required_flag and required_flag not in st.session_state.flags:
            continue
        display_label = label
        dyn_key = (node_id, action_key)
        if dyn_key in DYNAMIC_LABELS:
            for flag, new_label in DYNAMIC_LABELS[dyn_key].items():
                if flag in st.session_state.flags:
                    display_label = new_label
                    break

        if st.button(display_label, key=f"opt_{action_key}", use_container_width=True):
            act_text = load_action(action_key, viewed=st.session_state.doc_viewed)
            st.session_state.pending_action = act_text
            st.session_state.pending_cb = (action_key, target)
            st.rerun()

    # 待执行动作反馈
    if st.session_state.pending_action:
        st.warning(st.session_state.pending_action)
        if st.button("继续", key="pending_continue", use_container_width=True):
            action_key, target = st.session_state.pending_cb
            st.session_state.pending_action = None
            st.session_state.pending_cb = None
            if target.startswith("ENDING:"):
                trigger_ending(target.split(":", 1)[1])
            elif target == "final_door":
                c = st.session_state.corruption
                if c >= 100:
                    trigger_ending("abyss")
                elif c >= 60:
                    trigger_ending("fake")
                elif c >= 30:
                    trigger_ending("fake_smile")
                elif ("knows_index" in st.session_state.flags
                      or "heard_second_song" in st.session_state.flags):
                    trigger_ending("erode")
                else:
                    trigger_ending("clean")
            else:
                goto_node(target)
            st.rerun()

def render_ending():
    key = st.session_state.ending_key
    title, body = load_ending(key)
    st.title(title)
    st.write(body)
    if st.button("回到主菜单", use_container_width=True):
        back_to_menu()
        st.rerun()

# ---------------- 主流程 ----------------
page = st.session_state.page
if page == "menu":
    render_menu()
elif page == "archive":
    render_archive()
elif page == "scene":
    render_scene()
elif page == "ending":
    render_ending()