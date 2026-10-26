from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# ============================================================
# Yahoo 搜尋自動化：搜尋 "music" 並抓取前 3 個結果的網址
# 依賴：selenium 4.50.0
# ============================================================


def search_google_and_print_links():
    """啟動 Chrome → 開啟 Yahoo → 輸入 music → 等待結果 → 印出前 3 個連結網址"""
    # 建立 Chrome 瀏覽器實例
    driver = webdriver.Firefox()

    try:
        # 開啟 Yahoo 首頁
        driver.get("https://www.yahoo.com")

        # 顯式等待，直到搜尋輸入框出現且可輸入
        search_box = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.NAME, "p"))
        )

        # 在輸入框中鍵入 "music"
        search_box.send_keys("music")

        # 送出搜尋（按下 Enter）
        search_box.send_keys(Keys.RETURN)

        # 等待搜尋結果載入完成：直到結果區出現標題元素
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div.algo h3"))
        )

        # 抓取前 3 個自然搜尋結果的 <a> 連結（Yahoo 的連結是 h3 的父元素）
        result_links = driver.find_elements(
            By.XPATH, "//div[contains(@class,'algo')]//h3/ancestor::a[@href]"
        )

        print("=" * 60)
        print("前 3 個搜尋結果網址：")
        for i, link in enumerate(result_links[:3], start=1):
            print(f"{i}. {link.get_attribute('href')}")
        print("=" * 60)

    finally:
        # 關閉瀏覽器，釋放資源
        driver.quit()


if __name__ == "__main__":
    search_google_and_print_links()
