"""啟動檔：執行這個檔案即可。要改標題、署名，改下面 App 類別裡的設定就好。"""

VERSION = 4

from ui_core import AppShell, enable_high_dpi


class App(AppShell):
  APP_TITLE = "我的 Minecraft 啟動器"
  HOME_SUBTITLE = "請選擇要使用的功能"
  SIGNATURE = ""  # 想要右下角署名就填，例如 "By 你的名字"
  # APP_ID = "mycompany.myapp"  # 工作列用的程式識別碼（可省略，有 ICON 時自動產生；英文數字和點，不要空格）
  # ICON = "app.ico"  # 視窗圖示：.ico（只有 Windows）或 .png，檔案放在 main.py 旁邊；打包 exe 見 README
  # FALLBACK_MODE_NAMES = ("hello_mode",)  # 打包成 exe 時才需要，見 README.md
  # 優先載入項（startup 資料夾）的啟動畫面設定：
  # SPLASH_DELAY = 0  # 啟動畫面預設馬上顯示；設 0.3 的話，很快就開好時不會閃一下
  # ANIMATIONS = False  # 關掉所有裝飾性動畫（視窗淡入、主頁按鈕滑入、進度條平滑），預設 True
  # SPLASH_ANIMATION = "slide"  # 啟動動畫改成「圖檔滑入→停住→滑出→重複」（預設 "spin" 轉圈）
  # SPLASH_IMAGE = "app.ico"  # 滑動用的圖檔（.ico／.png／.gif）；.ico 建議含 128 或 256 的畫面
  # SPLASH_SLIDE = {"in": 0.3, "hold": 0.8, "out": 0.3, "gap": 0}  # 時間（秒）；另有 "from"/"to"（"left" 或 "right"）
  # SPLASH_MIN_SECONDS = 2  # 啟動畫面至少停留 2 秒，動畫才看得完整
  # THREADED_LOADING = False  # 若有模式因「載入時碰 tkinter」而載入失敗，才需要改成 False
  # FALLBACK_STARTUP_NAMES = ("check_env_startup",)  # 打包成 exe 時才需要
  START_MODE = "launcher_mode"  # 不走首頁：程式一開就直接進這個模式（模式檔名，不含 .py）

  # 全部模式共用的資料放這裡建立，模式裡用 self.app.xxx 取用。例如：
  # def init_shared_state(self):
  #   self.my_cache = {}


if __name__ == "__main__":
  # 【UI 美化】必須在建立視窗之前呼叫，高 DPI 設定才會生效
  enable_high_dpi()
  App().mainloop()
