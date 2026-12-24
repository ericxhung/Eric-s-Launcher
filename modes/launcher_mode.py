"""啟動器模式：讀取版本清單、下載官方檔案。"""

import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ui_core import (Mode, ScrollTree, add_home_button, load_json,
                     open_file, save_json)
from ui_core.paths import app_dir

from . import _mc_download as mc

# config.json 固定放在 main.py 旁邊（打包成 exe 時放在 exe 旁邊），跟從哪裡執行無關
BASE_DIR = (app_dir() if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SETTING_FILE = os.path.join(BASE_DIR, "config.json")
OLD_SETTING_FILE = "launcher_setting.json"   # 第 1 版的設定檔
TYPE_NAMES = {"release": "正式版", "snapshot": "快照",
              "old_beta": "舊 Beta", "old_alpha": "舊 Alpha"}


class LauncherMode(Mode):
  title = "⛏ Minecraft 啟動器"
  order = 10

  def __init__(self, app):
    super().__init__(app)
    # 依序找：新位置 → 第 2、3 版的位置 → 第 1 版的設定檔
    setting = (load_json(SETTING_FILE) or load_json("config.json")
               or load_json(OLD_SETTING_FILE) or {})
    if not isinstance(setting, dict):
      setting = {}
    default_dir = os.path.join(app_dir(), "minecraft_files")
    self.dir_var = tk.StringVar(master=app, value=setting.get("folder", default_dir))
    self.snap_var = tk.BooleanVar(master=app, value=setting.get("snapshot", False))
    try:
      self.workers = min(max(int(setting.get("workers", mc.WORKERS)), 1), 32)
    except (TypeError, ValueError):
      self.workers = mc.WORKERS
    self.search_var = tk.StringVar(master=app, value="")
    self.search_var.trace_add("write", self.on_search)
    self.status_var = tk.StringVar(master=app, value="")
    self.progress_var = tk.DoubleVar(master=app, value=0)
    self.versions = []
    self.selected = None
    self.busy = None          # None、"list"（讀清單中）、"download"（下載中）
    self.cancel = threading.Event()
    self.messages = queue.Queue()   # 背景執行緒 → 畫面
    self.polling = False
    self.tree_box = None
    if not os.path.exists(SETTING_FILE):
      self.save_setting()     # 第一次執行就建立 config.json

  # ---------- 畫面 ----------
  def start(self):
    app = self.app
    app.clear_container()
    box = app.container

    ttk.Label(box, text="Minecraft Java 版下載器", style="H2.TLabel").pack(pady=(8, 2))
    ttk.Label(box, text="選一個版本，下載 Mojang 官方檔案（這一版還不能啟動遊戲）",
              style="Hint.TLabel").pack()

    top = ttk.Frame(box)
    top.pack(fill="x", padx=10, pady=(8, 4))
    ttk.Checkbutton(top, text="顯示快照版", variable=self.snap_var,
                    command=self.on_snapshot).pack(side="left")
    self.reload_btn = ttk.Button(top, text="重新讀取清單", command=self.load_list)
    self.reload_btn.pack(side="right")
    add_home_button(top, app, side="right", padx=4)

    search = ttk.Frame(box)
    search.pack(fill="x", padx=10, pady=(0, 4))
    ttk.Label(search, text="搜尋版本").pack(side="left")
    ttk.Entry(search, textvariable=self.search_var).pack(
        side="left", fill="x", expand=True, padx=6)
    ttk.Button(search, text="清除", command=lambda: self.search_var.set("")).pack(
        side="left")

    # 下半部先固定在底部，視窗縮小時按鈕才不會被表格擠掉
    bottom = ttk.Frame(box)
    bottom.pack(side="bottom", fill="x", padx=10, pady=(4, 10))

    folder = ttk.Frame(bottom)
    folder.pack(fill="x")
    ttk.Label(folder, text="存放資料夾").pack(side="left")
    self.folder_entry = ttk.Entry(folder, textvariable=self.dir_var)
    self.folder_entry.pack(side="left", fill="x", expand=True, padx=6)
    self.browse_btn = ttk.Button(folder, text="選擇…", command=self.choose_folder)
    self.browse_btn.pack(side="left")
    ttk.Button(folder, text="開啟", command=self.open_folder).pack(side="left", padx=(4, 0))

    ttk.Progressbar(bottom, variable=self.progress_var, maximum=100).pack(
        fill="x", pady=(8, 2))
    ttk.Label(bottom, textvariable=self.status_var, style="Hint.TLabel").pack(anchor="w")

    row = ttk.Frame(bottom)
    row.pack(pady=(6, 0))
    self.download_btn = ttk.Button(row, text="下載選取的版本", style="Accent.TButton",
                                   command=self.start_download)
    self.download_btn.pack(side="left", padx=6)
    self.cancel_btn = ttk.Button(row, text="取消", command=self.cancel_download)
    self.cancel_btn.pack(side="left", padx=6)

    self.tree_box = ScrollTree(
        box, [("id", "版本", 220), ("type", "類型", 100), ("date", "發布日期", 130)],
        app=app, selectmode="browse", height=8)
    self.tree_box.pack(fill="both", expand=True, padx=10)
    self.tree_box.tree.bind("<<TreeviewSelect>>", self.on_select)

    self.fill_tree()
    self.update_buttons()
    if not self.versions and self.busy is None:
      self.load_list()

  def fill_tree(self):
    tree = self.tree_box.tree
    self.tree_box.clear()
    wanted = {"release", "snapshot"} if self.snap_var.get() else {"release"}
    word = self.search_var.get().strip().lower()
    for v in self.versions:
      # 有輸入搜尋字時找全部版本（含快照、舊 Beta、舊 Alpha）
      if (word in v["id"].lower()) if word else (v["type"] in wanted):
        tree.insert("", "end", iid=v["id"], values=(
            v["id"], TYPE_NAMES.get(v["type"], v["type"]), v["releaseTime"][:10]))
    rows = tree.get_children()
    if rows:
      pick = self.selected if self.selected in rows else rows[0]
      self.selected = pick
      tree.selection_set(pick)
      tree.see(pick)

  def update_buttons(self):
    idle = self.busy is None
    self.reload_btn.configure(state="normal" if idle else "disabled")
    self.browse_btn.configure(state="normal" if idle else "disabled")
    self.folder_entry.configure(state="normal" if idle else "disabled")
    self.download_btn.configure(
        state="normal" if idle and self.tree_box.tree.get_children() else "disabled")
    self.cancel_btn.configure(
        state="normal" if self.busy == "download" else "disabled")

  def alive(self):
    return self.tree_box is not None and self.tree_box.winfo_exists()

  # ---------- 操作 ----------
  def on_search(self, *_):
    if self.alive():
      self.fill_tree()
      self.update_buttons()

  def on_select(self, _event=None):
    chosen = self.tree_box.tree.selection()
    if chosen:
      self.selected = chosen[0]

  def save_setting(self):
    data = {"folder": self.dir_var.get(), "snapshot": self.snap_var.get(),
            "workers": self.workers}
    if not save_json(SETTING_FILE, data, indent=2):
      print("無法寫入設定檔：" + SETTING_FILE)

  def on_snapshot(self):
    self.fill_tree()
    self.update_buttons()
    self.save_setting()

  def choose_folder(self):
    path = filedialog.askdirectory(parent=self.app, title="選擇存放資料夾")
    if path:
      self.dir_var.set(path)
      self.save_setting()

  def open_folder(self):
    path = self.dir_var.get().strip()
    if os.path.isdir(path):
      open_file(path)
    else:
      self.app.toast("資料夾還不存在，下載後才會建立", kind="info")

  def load_list(self):
    if self.busy:
      return
    self.busy = "list"
    self.status_var.set("正在讀取版本清單…")
    self.update_buttons()

    def work():
      try:
        self.messages.put(("list", mc.get_versions()))
      except Exception as e:
        self.messages.put(("error", f"讀取版本清單失敗：{e}"))

    threading.Thread(target=work, daemon=True).start()
    self.start_polling()

  def start_download(self):
    chosen = self.tree_box.tree.selection()
    version = next((v for v in self.versions if chosen and v["id"] == chosen[0]), None)
    root = self.dir_var.get().strip()
    if self.busy or version is None:
      return
    if not root:
      messagebox.showwarning("提醒", "請先選擇存放資料夾", parent=self.app)
      return
    self.save_setting()
    self.busy = "download"
    self.cancel.clear()
    self.progress_var.set(0)
    self.status_var.set(f"正在整理 {version['id']} 的檔案清單…")
    self.update_buttons()

    def progress(done, total, done_bytes, total_bytes):
      self.messages.put(("progress", (done, total, done_bytes, total_bytes)))

    def work():
      try:
        files = mc.plan_version(version, root, self.cancel)
        mc.download_all(files, self.cancel, progress, self.workers)
        self.messages.put(("done", version["id"]))
      except mc.Cancelled:
        self.messages.put(("cancelled", None))
      except Exception as e:
        self.messages.put(("error", f"下載失敗：{e}"))

    threading.Thread(target=work, daemon=True).start()
    self.start_polling()

  def cancel_download(self):
    self.cancel.set()
    self.status_var.set("正在取消…")

  # ---------- 接收背景執行緒的訊息（只有這裡更新畫面） ----------
  def start_polling(self):
    if not self.polling:
      self.polling = True
      self.app.after(100, self.poll)

  def poll(self):
    while True:
      try:
        kind, data = self.messages.get_nowait()
      except queue.Empty:
        break
      self.handle(kind, data)
    if self.busy or not self.messages.empty():
      self.app.after(100, self.poll)
    else:
      self.polling = False

  def handle(self, kind, data):
    if kind == "progress":
      if self.cancel.is_set():
        return
      done, total, done_bytes, total_bytes = data
      self.progress_var.set(done_bytes * 100 / max(total_bytes, 1))
      self.status_var.set(f"下載中：{done}/{total} 個檔案，"
                          f"{done_bytes / 1048576:.0f}/{total_bytes / 1048576:.0f} MB")
      return
    self.busy = None
    if kind == "list":
      self.versions = data
      self.status_var.set(f"清單讀取完成，共 {len(data)} 個版本")
      if self.alive():
        self.fill_tree()
    elif kind == "done":
      self.progress_var.set(100)
      self.status_var.set(f"{data} 下載完成")
      self.app.toast(f"{data} 下載完成", kind="ok")
    elif kind == "cancelled":
      self.status_var.set("已取消；下次下載會跳過已完成的檔案")
    elif kind == "error":
      self.status_var.set(data)
      messagebox.showerror("錯誤", data, parent=self.app)
    if self.alive():
      self.update_buttons()
