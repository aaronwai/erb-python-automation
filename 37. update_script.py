#!/usr/bin/env python3
"""
自動化維護腳本範本
可用於定時任務（cron/TaskScheduler）

程式結構：
    FileLock                → 以 PID 檔避免同一個任務被重複執行
    AutomationScript        → 所有腳本的基類（日誌、設定、鎖、例外處理）
        ├─ BackupScript           → 備份 + 依保留天數清除舊備份
        ├─ DataSyncScript         → SQLite 指定資料表同步
        └─ ReportGenerationScript → 把 CSV/Excel/JSON 轉成 HTML/Excel/PDF/MD 報告
    main()                  → 命令列入口，解析子命令並執行對應腳本

執行流程（execute）：
    搶鎖 → run()（子類實作）→ 例外捕捉 → cleanup()（關日誌、放鎖）
"""
import argparse
import logging
import sys
import traceback
import json
import shutil
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any
import pandas as pd


class FileLock:
    """以「PID 檔」實作的簡易檔案鎖，防止同一個任務被同時執行兩次（例如 cron 重疊觸發）。

    運作方式：
        1. 鎖檔存在 → 讀出裡面的 PID，用 os.kill(pid, 0) 測試該進程是否還活著。
        2. 進程活著 → 代表任務仍在跑，取得鎖失敗。
        3. PID 已消失或內容損毀 → 視為殘留的舊鎖，刪掉後重新取得。
    """

    def __init__(self, lock_path: Path):
        """
        Args:
            lock_path (Path): 鎖檔的完整路徑（例如 /tmp/backup.lock）。
        """
        self.lock_path = lock_path

    def acquire(self) -> bool:
        """嘗試取得鎖。

        Returns:
            bool: True 表示成功取得鎖（可以開始執行任務）；
                  False 表示已有其他進程持有鎖（應直接退出）。
        """
        if self.lock_path.exists():
            try:
                pid = int(self.lock_path.read_text())
                # 檢查進程是否存在
                if sys.platform == "win32":
                    # Windows 不支援 os.kill(pid, 0) 的探測方式，保守視為仍在執行
                    return False
                os.kill(pid, 0)
                return False
            except (OSError, ValueError):
                # PID 不存在，清理舊鎖
                self.lock_path.unlink(missing_ok=True)
        # 寫入自己的 PID，代表由本進程持有鎖
        self.lock_path.write_text(str(os.getpid()))
        return True

    def release(self):
        """釋放鎖（刪除鎖檔），通常放在 finally 區塊中呼叫。"""
        self.lock_path.unlink(missing_ok=True)


class AutomationScript:
    """所有自動化腳本的基類（Template Method 模式）。

    統一處理各腳本共用的橫切關注點：
        - 啟動時間記錄
        - 設定檔載入（JSON）
        - 日誌初始化（同時輸出檔案 + 主控台）
        - 併發鎖
        - 例外捕捉與 exit code 回傳

    子類別只需要實作 run() 方法即可。
    """

    def __init__(self, name: str, config_file: Optional[str] = None, lock_file: Optional[str] = None):
        """
        Args:
            name (str): 腳本名稱，會用於日誌檔名與 logger 名稱。
            config_file (Optional[str]): JSON 設定檔路徑；None 表示不載入設定。
            lock_file (Optional[str]): 鎖檔路徑；None 表示不做「防重複執行」保護。
        """
        self.name = name
        self.start_time = datetime.now()
        # 先載入設定，因為 _setup_logging() 會讀取 config 中的 log_dir
        self.config = self._load_config(config_file) if config_file else {}
        self.lock = FileLock(Path(lock_file)) if lock_file else None
        # 設置日誌
        self.logger = self._setup_logging()
        self.logger.info(f"腳本 '{name}' 開始執行")
        self.logger.info(f"開始時間: {self.start_time.isoformat()}")

    def _load_config(self, config_file: str) -> Dict:
        """載入外部 JSON 設定檔。

        Args:
            config_file (str): 設定檔路徑。

        Returns:
            Dict: 設定內容；若檔案不存在或不是 .json 則回傳空字典。
        """
        path = Path(config_file)
        if not path.exists():
            self.logger.warning(f"配置文件不存在: {config_file}")
            return {}
        with open(path, 'r', encoding='utf-8') as f:
            if path.suffix == '.json':
                return json.load(f)
        return {}

    def _setup_logging(self) -> logging.Logger:
        """建立本次執行的 logger：同時輸出到「日誌檔」與「主控台」。

        日誌檔命名規則：{log_dir}/{name}_{YYYYmmdd_HHMMSS}.log
        log_dir 可由設定檔的 "log_dir" 指定，預設為 ./logs。

        Returns:
            logging.Logger: 已設定好 handler 的 logger 物件。
        """
        log_dir = Path(self.config.get("log_dir", "logs"))
        log_dir.mkdir(exist_ok=True)
        timestamp = self.start_time.strftime('%Y%m%d_%H%M%S')
        log_file = log_dir / f"{self.name}_{timestamp}.log"
        # 創建 logger
        logger = logging.getLogger(f"{self.name}_{timestamp}")
        logger.setLevel(logging.INFO)
        # 避免重複添加 handler
        if logger.handlers:
            return logger
        # 檔案 handler（記錄完整時間、模組、等級）
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.INFO)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        file_handler.setFormatter(file_formatter)
        # 控制台 handler（精簡輸出，只顯示等級與訊息）
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            '%(levelname)s: %(message)s'
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
        return logger

    def run(self):
        """子類別必須覆寫此方法，放入實際的業務邏輯。

        Raises:
            NotImplementedError: 若子類別未實作就直接呼叫。
        """
        raise NotImplementedError("子類必須實現 run 方法")

    def cleanup(self):
        """收尾工作：記錄總耗時、關閉日誌 handler、釋放鎖。

        由 execute() 的 finally 區塊保證一定會被呼叫。
        """
        duration = (datetime.now() - self.start_time).total_seconds()
        self.logger.info(f"腳本執行完成，耗時: {duration:.2f} 秒")
        # 關閉 handler（釋放檔案控制代碼，避免 Windows 上檔案被鎖住）
        for handler in self.logger.handlers:
            handler.close()
        # 釋放鎖
        if self.lock:
            self.lock.release()

    def execute(self):
        """執行腳本的入口：先搶鎖 → 呼叫 run() → 捕捉例外 → 呼叫 cleanup()。

        Returns:
            int: 0 表示成功；1 表示執行過程發生例外；2 表示已有相同任務在執行中。
        """
        # 若設定了鎖且搶不到，代表前一次任務還沒結束，直接結束避免重複執行
        if self.lock and not self.lock.acquire():
            self.logger.error("已有相同任務正在執行，退出")
            return 2
        exit_code = 0
        try:
            self.run()
            self.logger.info("腳本執行成功")
        except Exception as e:
            # 記錄錯誤訊息 + 完整 traceback，方便事後排查
            self.logger.error(f"執行出錯: {str(e)}")
            self.logger.error(traceback.format_exc())
            exit_code = 1
        finally:
            # 不論成功或失敗都要收尾（關日誌、放鎖）
            self.cleanup()
        return exit_code


class BackupScript(AutomationScript):
    """備份腳本：把指定檔案/目錄複製到備份目錄，並依保留天數清理舊備份。"""

    def __init__(self, source: str, destination: str,
                 retention_days: int = 30,
                 dry_run: bool = False,
                 **kwargs):
        """
        Args:
            source (str): 要備份的來源路徑（可以是檔案或整個目錄）。
            destination (str): 備份存放的根目錄。
            retention_days (int): 備份保留天數，超過此天數的舊備份會被刪除。
            dry_run (bool): True 只印出預計動作、不實際修改檔案（演練模式）。
            **kwargs: 透傳給父類別的 config_file / lock_file。
        """
        super().__init__("backup", kwargs.get('config_file'), kwargs.get('lock_file'))
        self.source = Path(source)
        self.destination = Path(destination)
        self.retention_days = retention_days
        self.dry_run = dry_run

    def run(self):
        """執行備份流程：驗證來源 → 建立帶時間戳的備份 → 複製 → 驗證 → 清理舊備份。"""
        # 來源不存在就沒有備份的意義，直接丟例外讓 execute() 回傳失敗
        if not self.source.exists():
            raise FileNotFoundError(f"源目錄不存在: {self.source}")
        # 確保備份根目錄存在（含多層父目錄）
        self.destination.mkdir(parents=True, exist_ok=True)
        # 創建帶時間戳的備份目錄
        backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        backup_path = self.destination / backup_name

        if self.dry_run:
            self.logger.info(f"【DryRun】準備備份 {self.source} -> {backup_path}")
        else:
            # 執行複製
            if self.source.is_file():
                # 單一檔案：copy2 會一併保留修改時間等 metadata
                shutil.copy2(self.source, backup_path)
                self.logger.info(f"檔案備份: {self.source} -> {backup_path}")
            else:
                # 整個目錄：遞迴複製，但忽略暫存檔與日誌檔（避免備份垃圾）
                shutil.copytree(self.source, backup_path,
                              ignore=shutil.ignore_patterns('*.tmp', '*.log'), symlinks=False)
                self.logger.info(f"目錄備份: {self.source} -> {backup_path}")
            # 驗證備份
            if backup_path.exists():
                self.logger.info("備份驗證通過")
            else:
                raise RuntimeError("備份驗證失敗")
        # 清理舊備份
        self._cleanup_old_backups()

    def _cleanup_old_backups(self):
        """刪除超過保留天數的舊備份（依目錄名稱中的時間戳判斷）。

        備份命名格式必須是 backup_YYYYmmdd_HHMMSS，無法解析的名稱會被略過並記警告。
        """
        # 只有早於 cutoff 的備份才會被刪除
        cutoff = datetime.now() - timedelta(days=self.retention_days)
        deleted_count = 0
        for backup_dir in self.destination.glob("backup_*"):
            try:
                # 從名稱解析日期，例如 backup_20260101_030000 -> 20260101_030000
                date_str = backup_dir.name.replace('backup_', '')
                backup_date = datetime.strptime(date_str, '%Y%m%d_%H%M%S')
                if backup_date < cutoff:
                    if self.dry_run:
                        self.logger.info(f"【DryRun】將刪除舊備份: {backup_dir.name}")
                    else:
                        # 可能是單一備份檔，也可能是整個備份目錄
                        if backup_dir.is_file():
                            backup_dir.unlink()
                        else:
                            shutil.rmtree(backup_dir)
                        deleted_count += 1
                        self.logger.info(f"刪除舊備份: {backup_dir.name}")
            except (ValueError, OSError) as e:
                # 名稱格式不符或刪除失敗：只記警告，不中斷整體清理流程
                self.logger.warning(f"處理備份時出錯 {backup_dir}: {str(e)}")
        self.logger.info(f"清理完成: 刪除 {deleted_count} 個舊備份")


class DataSyncScript(AutomationScript):
    """資料同步腳本：把來源 SQLite 資料庫中指定的表，複製（覆蓋）到目標資料庫。"""

    def __init__(self, source_db: str, target_db: str,
                 tables: Optional[list] = None,
                 dry_run: bool = False,
                 **kwargs):
        """
        Args:
            source_db (str): 來源 SQLite 檔案路徑。
            target_db (str): 目標 SQLite 檔案路徑。
            tables (Optional[list]): 要同步的表名清單；預設空清單（不做任何事）。
            dry_run (bool): True 只讀取並回報筆數，不寫入目標資料庫。
            **kwargs: 透傳給父類別的 config_file / lock_file。
        """
        super().__init__("data_sync", kwargs.get('config_file'), kwargs.get('lock_file'))
        self.source_db = source_db
        self.target_db = target_db
        self.tables = tables or []
        self.dry_run = dry_run

    def run(self):
        """逐表同步：讀取來源整張表 → 以 pandas DataFrame 覆寫目標表 → commit。"""
        import sqlite3
        # 連接資料庫（sqlite3 會在檔案不存在時自動建立目標檔）
        src_conn = sqlite3.connect(self.source_db)
        dst_conn = sqlite3.connect(self.target_db)
        try:
            for table in self.tables:
                self.logger.info(f"同步表: {table}")
                # 讀取源數據（整張表讀進 DataFrame）
                df = pd.read_sql(f"SELECT * FROM {table}", src_conn)
                self.logger.info(f"  讀取 {len(df)} 行")
                if not self.dry_run:
                    # 寫入目標（覆蓋模式：先 DROP 再 CREATE，結構也會被取代）
                    df.to_sql(table, dst_conn, if_exists='replace', index=False)
                    self.logger.info(f"  寫入目標庫完成")
            if not self.dry_run:
                dst_conn.commit()
            self.logger.info("數據同步完成")
        finally:
            # 無論成功或失敗都要關閉連線，避免資料庫被鎖住
            src_conn.close()
            dst_conn.close()


class ReportGenerationScript(AutomationScript):
    """報告生成腳本：把 CSV / Excel / JSON 資料轉成 HTML、Excel、PDF、Markdown 或 CSV 報告。"""

    def __init__(self, data_source: str, output_dir: str = ".", output_format: str = 'html',
                 template: Optional[str] = None,
                 **kwargs):
        """
        Args:
            data_source (str): 資料來源檔案，支援 .csv / .xlsx / .json。
            output_dir (str): 報告輸出目錄，預設為當前目錄。
            output_format (str): 輸出格式，支援 html / excel / pdf / md，其他值則輸出 CSV。
            template (Optional[str]): 自訂範本路徑（目前保留，未實際使用）。
            **kwargs: 透傳給父類別的 config_file / lock_file。
        """
        super().__init__("report_generation", kwargs.get('config_file'), kwargs.get('lock_file'))
        self.data_source = data_source
        self.output_dir = Path(output_dir)
        # 先確保輸出目錄存在，後面直接寫檔
        self.output_dir.mkdir(exist_ok=True)
        self.output_format = output_format
        self.template = template

    def run(self):
        """依副檔名讀取資料，再依 output_format 分派給對應的產生器。"""
        # 讀取數據
        if self.data_source.endswith('.csv'):
            # utf-8-sig 可正確處理 Excel 匯出的 BOM 檔頭
            df = pd.read_csv(self.data_source, encoding='utf-8-sig')
        elif self.data_source.endswith('.xlsx'):
            df = pd.read_excel(self.data_source)
        elif self.data_source.endswith('.json'):
            df = pd.read_json(self.data_source)
        else:
            raise ValueError(f"不支援的數據格式: {self.data_source}")
        # 生成報告：檔名帶時間戳，避免覆蓋舊報告
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = str(self.output_dir / f"report_{timestamp}.{self.output_format}")
        # 依格式分派到對應的私有方法；未知格式則直接輸出 CSV
        if self.output_format == 'html':
            self._generate_html_report(df, output_file)
        elif self.output_format == 'excel':
            self._generate_excel_report(df, output_file)
        elif self.output_format == 'pdf':
            self._generate_pdf_report(df, output_file)
        elif self.output_format == 'md':
            self._generate_markdown_report(df, output_file)
        else:
            df.to_csv(output_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"報告已生成: {output_file}")

    def _generate_html_report(self, df, output_file):
        """產生單檔 HTML 報告（內嵌 CSS，可直接用瀏覽器開啟或分享）。

        Args:
            df (pd.DataFrame): 要輸出的資料。
            output_file (str): HTML 檔案輸出路徑。

        Returns:
            None: 直接寫入檔案。
        """
        # 注意：f-string 中的 {{ }} 是為了在輸出中保留 CSS 的大括號
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>自動化報告</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; }}
                th {{ background: #4CAF50; color: white; }}
                tr:nth-child(even) {{ background: #f2f2f2; }}
            </style>
        </head>
        <body>
            <h1>數據報告</h1>
            <p>生成時間: {datetime.now().isoformat()}</p>
            <p>數據筆數: {len(df)}</p>
            <p>⚠️ 僅顯示前100筆</p>
            {df.head(100).to_html(index=False)}
        </body>
        </html>
        """
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html)

    def _generate_markdown_report(self, df, output_file):
        """產生 Markdown 報告，方便接續既有的分析 pipeline 或貼進文件。

        內容包含：生成時間、總行數、describe() 統計摘要、前 50 筆樣本。

        Args:
            df (pd.DataFrame): 要輸出的資料。
            output_file (str): .md 檔案輸出路徑。

        Returns:
            None: 直接寫入檔案。
        """
        md = f"""# 自動化數據報告
生成時間: {datetime.now().isoformat()}
總行數: {len(df)}

## 資料摘要
{df.describe().to_markdown()}

## 樣本數據（前50行）
{df.head(50).to_markdown(index=False)}
"""
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(md)

    def _generate_excel_report(self, df, output_file):
        """產生 Excel 報告，包含兩個工作表：原始資料 + 統計摘要。

        Args:
            df (pd.DataFrame): 要輸出的資料。
            output_file (str): .xlsx 檔案輸出路徑（需安裝 openpyxl）。

        Returns:
            None: 直接寫入檔案。
        """
        # with 區塊結束時會自動存檔並關閉
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Data', index=False)
            # 添加統計摘要
            summary = df.describe()
            summary.to_excel(writer, sheet_name='Summary')

    def _generate_pdf_report(self, df, output_file):
        """產生 PDF 報告（需要額外套件 weasyprint）。

        若環境沒有安裝 weasyprint，會自動降級改輸出 Markdown 檔，不會讓整個腳本失敗。

        Args:
            df (pd.DataFrame): 要輸出的資料。
            output_file (str): .pdf 檔案輸出路徑。

        Returns:
            None: 直接寫入檔案。
        """
        try:
            # 延遲匯入：只有真的要輸出 PDF 時才需要 weasyprint
            from weasyprint import HTML
            html_content = f"""
            <h1>數據報告</h1>
            <p>筆數: {len(df)}</p>
            <p>⚠️ 僅顯示前50筆</p>
            {df.head(50).to_html()}
            """
            HTML(string=html_content).write_pdf(output_file)
        except ImportError:
            self.logger.warning("weasyprint 未安裝，改用 Markdown 格式")
            self._generate_markdown_report(df, output_file.replace('.pdf', '.md'))


# 命令行接口
def main():
    """程式的 CLI 入口：解析子命令（backup / sync / report），建立對應腳本物件並執行。

    用法範例：
        python "37. update_script.py" backup --source ./data --dest ./backup --retention 7
        python "37. update_script.py" sync --source-db a.db --target-db b.db --tables users orders
        python "37. update_script.py" report --source sales.csv --format html

    Returns:
        None: 以 sys.exit(exit_code) 結束程式，回傳碼 0=成功 / 1=失敗 / 2=鎖被佔用。
    """
    # 建立頂層 parser 與子命令（dest='command' 會記住使用者選了哪個子命令）
    parser = argparse.ArgumentParser(description='自動化維護腳本')
    subparsers = parser.add_subparsers(dest='command', help='可用命令')
    # 備份命令
    backup_parser = subparsers.add_parser('backup', help='執行備份')
    backup_parser.add_argument('--source', required=True, help='源路徑')
    backup_parser.add_argument('--dest', required=True, help='目標路徑')
    backup_parser.add_argument('--retention', type=int, default=30,
                              help='保留天數')
    backup_parser.add_argument('--config', help='配置文件')
    backup_parser.add_argument('--lock', help='Lock檔路徑，防止重複執行')
    backup_parser.add_argument('--dry-run', action='store_true', help='模擬執行，不修改檔案')

    # 同步命令
    sync_parser = subparsers.add_parser('sync', help='執行數據同步')
    sync_parser.add_argument('--source-db', required=True, help='源資料庫')
    sync_parser.add_argument('--target-db', required=True, help='目標資料庫')
    sync_parser.add_argument('--tables', nargs='+', required=True,
                            help='要同步的表')
    sync_parser.add_argument('--config', help='配置文件')
    sync_parser.add_argument('--lock', help='Lock檔路徑')
    sync_parser.add_argument('--dry-run', action='store_true', help='模擬執行')

    # 報告命令
    report_parser = subparsers.add_parser('report', help='生成報告')
    report_parser.add_argument('--source', required=True, help='數據源')
    report_parser.add_argument('--output-dir', default='.', help='報告輸出目錄')
    report_parser.add_argument('--format', default='html',
                              choices=['html', 'excel', 'pdf', 'csv', 'md'],
                              help='輸出格式')
    report_parser.add_argument('--config', help='配置文件')
    report_parser.add_argument('--lock', help='Lock檔路徑')

    # 解析實際輸入的參數
    args = parser.parse_args()
    # 依子命令建立對應的腳本實例（未知命令則印出說明並以錯誤碼結束）
    if args.command == 'backup':
        script = BackupScript(
            source=args.source,
            destination=args.dest,
            retention_days=args.retention,
            dry_run=args.dry_run,
            config_file=args.config,
            lock_file=args.lock
        )
    elif args.command == 'sync':
        script = DataSyncScript(
            source_db=args.source_db,
            target_db=args.target_db,
            tables=args.tables,
            dry_run=args.dry_run,
            config_file=args.config,
            lock_file=args.lock
        )
    elif args.command == 'report':
        script = ReportGenerationScript(
            data_source=args.source,
            output_dir=args.output_dir,
            output_format=args.format,
            config_file=args.config,
            lock_file=args.lock
        )
    else:
        parser.print_help()
        sys.exit(1)
    exit_code = script.execute()
    sys.exit(exit_code)


if __name__ == "__main__":
    # 只有直接執行本檔案時才進入 CLI；被 import 時不會自動跑任務
    main()
