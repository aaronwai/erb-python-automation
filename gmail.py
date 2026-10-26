from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time

# -------------------------- CONFIG --------------------------
SENDER_EMAIL = "evanade.ss@gmail.com"  # the junk sender you want to delete
SEARCH_QUERY = f"from:{SENDER_EMAIL} in:inbox"
# ------------------------------------------------------------

chrome_options = Options()
# Try to reduce bot detection (not guaranteed to bypass Google)
chrome_options.add_argument("--start-maximized")
chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
chrome_options.add_experimental_option("useAutomationExtension", False)

driver = webdriver.Chrome(options=chrome_options)
wait = WebDriverWait(driver, 15)

try:
    driver.get("https://mail.google.com")
    print("👉 Please log in manually in the browser window, then press ENTER here after login...")
    input()  # pause for you to finish Google login / 2FA manually

    # Locate Gmail search box
    search_box = wait.until(EC.presence_of_element_located((By.NAME, "q")))
    search_box.clear()
    search_box.send_keys(SEARCH_QUERY)
    search_box.send_keys(Keys.ENTER)
    time.sleep(3)

    # Click the master checkbox to select all on current page
    select_all_checkbox = wait.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, "div[role='button'][aria-label='Select all']"))
    )
    select_all_checkbox.click()
    time.sleep(2)

    # If exists: click "Select all X conversations that match this search"
    try:
        select_all_link = driver.find_element(By.CSS_SELECTOR, "span[role='link']")
        if "Select all" in select_all_link.text:
            select_all_link.click()
            print("✅ Selected ALL matching spam conversations")
            time.sleep(2)
    except Exception:
        print("ℹ️ Only emails on current page selected (no bulk-all link)")

    # Click Delete / Trash button
    trash_btn = wait.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, "div[aria-label='Delete']"))
    )
    trash_btn.click()
    print("🗑️ Deletion triggered")

    time.sleep(3)

finally:
    driver.quit()
