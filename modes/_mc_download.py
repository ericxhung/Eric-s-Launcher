"""下載 Minecraft Java 版官方檔案（不含畫面）。檔名以 _ 開頭，所以不會被當成模式。

全部網址都來自 Mojang 官方；每個檔案下載完會比對 SHA-1（檔案指紋），確認沒壞掉。
"""

import hashlib
import json
import os
import platform
import queue
import sys
import threading
import urllib.request

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
ASSET_URL = "https://resources.download.minecraft.net/"
TIMEOUT = 20      # 連線多久沒回應就放棄（秒）
WORKERS = 8       # 同時下載幾個檔案
RETRIES = 3       # 單一檔案失敗時最多試幾次


class Cancelled(Exception):
  """使用者按了取消。"""


def fetch_bytes(url):
  req = urllib.request.Request(url, headers={"User-Agent": "MyMCLauncher/1"})
  with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
    return r.read()


def get_versions():
  """回傳官方版本清單，每一項有 id、type、url、sha1、releaseTime。"""
  return json.loads(fetch_bytes(MANIFEST_URL))["versions"]


def safe_join(root, *parts):
  """組路徑，並擋掉跑出下載資料夾的路徑。"""
  root = os.path.abspath(root)
  path = os.path.abspath(os.path.join(root, *parts))
  if os.path.commonpath([root, path]) != root:
    raise ValueError("不安全的檔案路徑：" + path)
  return path


def file_ok(path, sha1):
  """檔案存在而且指紋相同。"""
  if not os.path.isfile(path):
    return False
  h = hashlib.sha1()
  with open(path, "rb") as f:
    for block in iter(lambda: f.read(1 << 20), b""):
      h.update(block)
  return h.hexdigest() == sha1


def download_file(url, path, sha1, cancel):
  """下載一個檔案；已經下載好的直接跳過。先寫到 .part，確認沒壞才改成正式檔名。"""
  if file_ok(path, sha1):
    return
  os.makedirs(os.path.dirname(path), exist_ok=True)
  part = f"{path}.{threading.get_ident()}.part"
  error = None
  for _ in range(RETRIES):
    if cancel.is_set():
      raise Cancelled()
    try:
      h = hashlib.sha1()
      req = urllib.request.Request(url, headers={"User-Agent": "MyMCLauncher/1"})
      with urllib.request.urlopen(req, timeout=TIMEOUT) as r, open(part, "wb") as f:
        while True:
          if cancel.is_set():
            raise Cancelled()
          block = r.read(1 << 16)
          if not block:
            break
          h.update(block)
          f.write(block)
      if h.hexdigest() != sha1:
        raise IOError("檔案指紋不符（下載不完整）")
      os.replace(part, path)
      return
    except Cancelled:
      _remove(part)
      raise
    except Exception as e:
      error = e
      _remove(part)
  raise IOError(f"下載失敗：{os.path.basename(path)}（{error}）")


def _remove(path):
  try:
    os.remove(path)
  except OSError:
    pass


def os_name():
  return {"win32": "windows", "darwin": "osx"}.get(sys.platform, "linux")


def allowed(rules):
  """版本資料裡的 rules：判斷某個函式庫這台電腦需不需要。"""
  if not rules:
    return True
  result = False
  for rule in rules:
    cond = rule.get("os", {})
    if "name" in cond and cond["name"] != os_name():
      continue
    if cond.get("arch") == "x86" and platform.machine().lower() not in ("x86", "i386", "i686"):
      continue
    if "features" in rule:
      continue
    result = rule["action"] == "allow"
  return result


def library_files(info, root):
  for lib in info.get("libraries", []):
    if not allowed(lib.get("rules")):
      continue
    dl = lib.get("downloads", {})
    items = []
    if "artifact" in dl:
      items.append(dl["artifact"])
    # 舊版本的「原生函式庫」放在 classifiers
    key = lib.get("natives", {}).get(os_name())
    if key:
      key = key.replace("${arch}", "64" if sys.maxsize > 2**32 else "32")
      if key in dl.get("classifiers", {}):
        items.append(dl["classifiers"][key])
    for a in items:
      yield (a["url"], safe_join(root, "libraries", a["path"]), a["sha1"], a["size"])


def plan_version(version, root, cancel):
  """讀某個版本的資料，回傳要下載的清單 [(網址, 存放路徑, sha1, 大小), ...]。"""
  vid = version["id"]
  json_path = safe_join(root, "versions", vid, vid + ".json")
  download_file(version["url"], json_path, version["sha1"], cancel)
  with open(json_path, encoding="utf-8") as f:
    info = json.load(f)

  files = []
  client = info["downloads"]["client"]
  files.append((client["url"], safe_join(root, "versions", vid, vid + ".jar"),
                client["sha1"], client["size"]))
  files.extend(library_files(info, root))

  index = info["assetIndex"]
  index_path = safe_join(root, "assets", "indexes", index["id"] + ".json")
  download_file(index["url"], index_path, index["sha1"], cancel)
  with open(index_path, encoding="utf-8") as f:
    objects = json.load(f)["objects"]
  for obj in objects.values():
    h = obj["hash"]
    files.append((ASSET_URL + h[:2] + "/" + h,
                  safe_join(root, "assets", "objects", h[:2], h), h, obj["size"]))

  log = info.get("logging", {}).get("client", {}).get("file")
  if log:
    files.append((log["url"], safe_join(root, "assets", "log_configs", log["id"]),
                  log["sha1"], log["size"]))

  # 不同素材名稱可能指向同一個檔案，去掉重複
  return list({item[1]: item for item in files}.values())


def download_all(files, cancel, progress, workers=WORKERS):
  """多執行緒下載。progress(完成數, 總數, 完成位元組, 總位元組)。"""
  jobs = queue.Queue()
  for item in files:
    jobs.put(item)
  total = len(files)
  total_bytes = sum(item[3] for item in files)
  done = [0, 0]
  errors = []
  lock = threading.Lock()

  def work():
    while not cancel.is_set() and not errors:
      try:
        url, path, sha1, size = jobs.get_nowait()
      except queue.Empty:
        return
      try:
        download_file(url, path, sha1, cancel)
      except Cancelled:
        return
      except Exception as e:
        errors.append(e)
        return
      with lock:
        done[0] += 1
        done[1] += size
        progress(done[0], total, done[1], total_bytes)

  # daemon=True：關掉視窗時，下載執行緒會跟著結束
  threads = [threading.Thread(target=work, daemon=True) for _ in range(workers)]
  for t in threads:
    t.start()
  for t in threads:
    t.join()
  if cancel.is_set():
    raise Cancelled()
  if errors:
    raise errors[0]
