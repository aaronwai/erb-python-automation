"""
網絡請求自動化範例（第 25 課）

本檔案包含：
1. NetworkAutomation：用 requests.Session 封裝 GET / POST / PUT / DELETE
2. 重試策略與共用請求頭，集中在一處設定
3. 大文件下載（串流寫入）與文件上傳（multipart/form-data）
4. 輔助方法：文件大小格式化

執行方式：
    python "25. web_request.py"

示範會連線 api.github.com、httpbin.org 與 example.com，需要網絡連線。
"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from pathlib import Path

class NetworkAutomation:
    """網絡自動化類

    以單一 Session 封裝所有 HTTP 方法，統一處理：
    - 請求頭合併（共用請求頭 + 本次請求頭）
    - 逾時與重試設定
    - 例外捕捉

    約定：成功回傳 Response 物件，失敗回傳 None，
    呼叫端用 `if response:` 判斷即可，不需自行 try/except。
    """
    def __init__(self, timeout=30, max_retries=3):
        # Session 會重用連線池與 cookie，比每次建立新連線更有效率
        self.session = requests.Session()
        self.timeout = timeout
        # 重試策略：預設不重試POST/PUT等非冪等請求
        retry_strategy = Retry(
            total=max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"]
        )
        # 把重試策略掛到 http 與 https 兩種協定，之後所有請求都會自動套用
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        # 預設請求頭：模擬瀏覽器，並宣告可接受的內容類型與語言
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-TW,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br'
        })

    def get(self, url, params=None, headers=None, **kwargs):
        """安全的 GET 請求"""
        try:
            # 步驟 1：合併共用請求頭與本次自訂請求頭（本次設定優先）
            merged_headers = {**self.session.headers}
            if headers:
                merged_headers.update(headers)

            # 步驟 2：送出請求，params 會被自動組成 URL 查詢字串
            response = self.session.get(
                url,
                params=params,
                headers=merged_headers,
                timeout=self.timeout,
                **kwargs
            )

            # 步驟 3：狀態碼為 4xx / 5xx 時拋出例外，轉交下方 except 處理
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            # 網絡或 HTTP 錯誤：印出訊息並回傳 None，讓呼叫端自行判斷
            print(f"GET 請求失敗: {url}")
            print(f"錯誤: {str(e)}")
            return None

    def post(self, url, data=None, json_data=None, headers=None, **kwargs):
        """安全的 POST 請求"""
        try:
            # 步驟 1：合併共用請求頭與本次自訂請求頭
            merged_headers = {**self.session.headers}
            if headers:
                merged_headers.update(headers)

            # 步驟 2：有 json_data 就走 JSON 分支，否則視為表單／原始資料
            if json_data:
                # 只有不存在時才設定Content-Type，避免覆蓋自訂header
                if "Content-Type" not in merged_headers:
                    merged_headers['Content-Type'] = 'application/json'
                response = self.session.post(
                    url,
                    json=json_data,
                    headers=merged_headers,
                    timeout=self.timeout,
                    **kwargs
                )
            else:
                response = self.session.post(
                    url,
                    data=data,
                    headers=merged_headers,
                    timeout=self.timeout,** kwargs
                )

            # 步驟 3：檢查狀態碼，失敗時由下方 except 統一處理
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            print(f"POST 請求失敗: {url}")
            print(f"錯誤: {str(e)}")
            return None

    def put(self, url, data=None, json_data=None, headers=None, **kwargs):
        """PUT 請求"""
        try:
            # 步驟 1：合併請求頭，做法與 POST 相同
            merged_headers = {**self.session.headers}
            if headers:
                merged_headers.update(headers)

            # 步驟 2：依傳入型別選擇 JSON 或表單／原始資料
            if json_data:
                if "Content-Type" not in merged_headers:
                    merged_headers['Content-Type'] = 'application/json'
                response = self.session.put(url, json=json_data, headers=merged_headers, timeout=self.timeout, **kwargs)
            else:
                response = self.session.put(url, data=data, headers=merged_headers, timeout=self.timeout,** kwargs)

            # 步驟 3：檢查狀態碼
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            print(f"PUT 請求失敗: {str(e)}")
            return None

    def delete(self, url, headers=None, **kwargs):
        """DELETE 請求"""
        try:
            # 步驟 1：合併請求頭
            merged_headers = {**self.session.headers}
            if headers:
                merged_headers.update(headers)

            # 步驟 2：DELETE 不帶 body，僅用 URL 指定要刪除的資源
            response = self.session.delete(url, headers=merged_headers, timeout=self.timeout, **kwargs)

            # 步驟 3：檢查狀態碼
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            print(f"DELETE 請求失敗: {str(e)}")
            return None

    def download_file(self, url, save_path, chunk_size=8192, headers=None,
                      progress_callback=None):
        """
        下載大文件
        Args:
            progress_callback: 進度回調函數，接收 (downloaded, total) 參數
        """
        try:
            # 步驟 1：合併請求頭
            merged_headers = {**self.session.headers}
            if headers:
                merged_headers.update(headers)

            # 步驟 2：以 stream=True 開啟，內容邊下載邊處理，不會一次佔滿記憶體
            response = self.session.get(url, stream=True, headers=merged_headers, timeout=self.timeout)
            response.raise_for_status()

            # 步驟 3：讀取總大小供進度計算；伺服器未提供時為 0
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0

            # 步驟 4：確保目標資料夾存在（含多層），再以二進位模式開檔
            save_path = Path(save_path)
            save_path.parent.mkdir(parents=True, exist_ok=True)

            # 步驟 5：逐個 chunk 寫入磁碟，並在累計後回報下載進度
            with open(save_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=chunk_size):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress_callback and total_size > 0:
                            progress_callback(downloaded, total_size)
            print(f"文件已下載: {save_path} ({self._format_size(downloaded)})")
            return save_path
        except requests.exceptions.RequestException as e:
            # 連線中斷、逾時或 HTTP 錯誤
            print(f"下載網絡錯誤: {str(e)}")
            return None
        except IOError as e:
            # 磁碟相關錯誤：路徑無權限、空間不足等
            print(f"文件寫入錯誤: {str(e)}")
            return None

    def _format_size(self, size_bytes):
        """格式化文件大小"""
        # 每除一次 1024 就升一級單位，直到數值小於 1024 為止
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} PB"

    def upload_file(self, url, file_path, field_name='file',
                    extra_data=None, headers=None, timeout=None):
        """上傳文件"""
        try:
            # 步驟 1：先確認檔案存在，避免送出無效請求
            path = Path(file_path)
            if not path.exists():
                print(f"上傳失敗，文件不存在: {path}")
                return None

            # 步驟 2：合併請求頭；上傳通常較久，允許本次自訂逾時
            merged_headers = {**self.session.headers}
            if headers:
                merged_headers.update(headers)
            use_timeout = timeout or self.timeout

            # 步驟 3：以 multipart/form-data 上傳，檔案控制代碼在 with 區塊內保持開啟
            with open(path, 'rb') as f:
                files = {field_name: (path.name, f, 'application/octet-stream')}
                response = self.session.post(
                    url,
                    files=files,
                    data=extra_data,
                    headers=merged_headers,
                    timeout=use_timeout
                )
                response.raise_for_status()
                return response
        except requests.exceptions.RequestException as e:
            print(f"上傳請求失敗: {str(e)}")
            return None
        except IOError as e:
            # 開啟或讀取檔案失敗（權限、檔案被鎖定等）
            print(f"讀取上傳文件失敗: {str(e)}")
            return None

# 使用示例
if __name__ == "__main__":
    # 建立共用實例：以下所有請求都沿用同一組逾時、重試與請求頭設定
    net = NetworkAutomation()

    # 示例 1：GET —— 讀取 GitHub 公開使用者資訊（回傳 None 代表失敗）
    response = net.get("https://api.github.com/users/github")
    if response:
        data = response.json()
        print(f"用戶: {data['login']}")
        print(f"公開倉庫: {data['public_repos']}")
        print(f"追隨者: {data['followers']}")

    # 示例 2：POST —— 送出 JSON，httpbin 會回傳它實際收到的內容
    response = net.post(
        "https://httpbin.org/post",
        json_data={
            "name": "測試",
            "value": 123
        }
    )
    if response:
        print(f"POST 響應: {response.json()['json']}")

    # 示例 3：下載文件 —— 用回調函式即時顯示下載百分比
    def show_progress(downloaded, total):
        percent = (downloaded / total) * 100
        print(f"\r下載進度: {percent:.1f}% ({downloaded}/{total})", end="")

    net.download_file(
        "https://example.com/large_file.zip",
        "downloads/file.zip",
        progress_callback=show_progress
    )

    # 示例 4：上傳文件 —— 預設註解，需自備 document.pdf 才能執行
    # net.upload_file(
    #     "https://httpbin.org/post",
    #     "document.pdf",
    #     extra_data={"description": "測試上傳"}
    # )
