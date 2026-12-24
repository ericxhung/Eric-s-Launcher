"""範例模式（複製自 _template_mode.py）：讓主頁一開始就有一個按鈕可以測試。不需要的話直接刪掉這個檔案。"""

import tkinter as tk
from tkinter import messagebox, ttk

from ui_core import Mode, add_home_button


class HelloMode(Mode):
  title = "👋 打招呼範例"  # 主頁按鈕上的文字
  order = 90  # 排序：數字小的排在前面

  def __init__(self, app):
    super().__init__(app)
    # 這個模式自己的狀態放在這裡。tk.StringVar 要指定 master=app
    self.name_var = tk.StringVar(master=app, value="")

  def start(self):
    """主頁按下按鈕時會來到這裡。"""
    app = self.app
    app.clear_container()  # 先把畫面清空

    ttk.Label(app.container, text="打招呼範例", style="H2.TLabel").pack(pady=(10, 6))
    ttk.Label(
        app.container, text="輸入名字，按「打招呼」。", style="Hint.TLabel"
    ).pack()
    ttk.Entry(app.container, textvariable=self.name_var, width=24).pack(pady=14)

    row = ttk.Frame(app.container)
    row.pack()
    ttk.Button(
        row, text="打招呼", style="Accent.TButton", command=self.say_hello
    ).pack(side="left", padx=6)
    ttk.Button(
        row, text="顯示提示", command=lambda: app.toast("這是右下角的提示訊息", kind="ok")
    ).pack(side="left", padx=6)
    # 「返回主選單」按鈕：不走首頁時會自動隱藏
    add_home_button(row, app, side="left", padx=6)

  def say_hello(self):
    name = self.name_var.get().strip() or "朋友"
    # 對話框要指定 parent=self.app，才會顯示在主視窗上面
    messagebox.showinfo("你好", f"你好，{name}！", parent=self.app)
