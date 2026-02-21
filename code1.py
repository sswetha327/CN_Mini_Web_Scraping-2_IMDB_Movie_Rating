import time
import re
import requests
from bs4 import BeautifulSoup
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
from tabulate import tabulate

# --------------------------------------------------
# Driver setup
# --------------------------------------------------
def get_driver(headless=False):
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")

    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/99.0.4844.51 Safari/537.36")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option('excludeSwitches', ['enable-automation'])
    options.add_experimental_option('useAutomationExtension', False)

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })
    return driver


def accept_cookies(driver):
    candidates = [
        "#onetrust-accept-btn-handler",
        "#sp-cc-accept",
        "#consent-banner-accept",
        "button[aria-label='Agree']",
        "button[aria-label='Accept all']",
        "button[aria-label='Accept']",
    ]
    # Top-level attempt
    for sel in candidates:
        try:
            WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.CSS_SELECTOR, sel))).click()
            time.sleep(0.5)
            return
        except Exception:
            pass
    # Try inside iframes
    try:
        iframes = driver.find_elements(By.TAG_NAME, 'iframe')
        for f in iframes:
            try:
                driver.switch_to.frame(f)
                for sel in candidates:
                    try:
                        WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.CSS_SELECTOR, sel))).click()
                        time.sleep(0.5)
                        driver.switch_to.default_content()
                        return
                    except Exception:
                        continue
                driver.switch_to.default_content()
            except Exception:
                try:
                    driver.switch_to.default_content()
                except Exception:
                    pass
    except Exception:
        pass

def scrape_imdb_requests():
    url = "https://www.imdb.com/search/title/?groups=top_250&count=250&sort=user_rating,desc"
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
    except Exception:
        return pd.DataFrame(columns=["Rank", "Movie Title", "Year", "IMDb Rating"])
    soup = BeautifulSoup(resp.text, 'html.parser')
    items = soup.select('div.lister div.lister-list div.lister-item')
    if not items:
        items = soup.select('div.lister-item')
    data = []
    for idx, item in enumerate(items, start=1):
        try:
            title = item.select_one('h3.lister-item-header a').get_text(strip=True)
            year_text = item.select_one('h3.lister-item-header span.lister-item-year')
            year_text = year_text.get_text(strip=True) if year_text else item.get_text(" ", strip=True)
            m = re.search(r"(19|20)\d{2}", year_text)
            year = m.group(0) if m else ""
            rating_el = item.select_one('div.ratings-bar strong')
            rating = rating_el.get_text(strip=True) if rating_el else ""
            data.append([idx, title, year, rating])
        except Exception:
            continue
    return pd.DataFrame(data, columns=["Rank", "Movie Title", "Year", "IMDb Rating"])


# --------------------------------------------------
# Scrape IMDb Top 250
# --------------------------------------------------
def scrape_imdb(driver):
    print("Opening IMDb website...")
    driver.get("https://www.imdb.com/chart/top/")
    accept_cookies(driver)
    wait = WebDriverWait(driver, 20)

    try:
        rows = wait.until(
            EC.presence_of_all_elements_located(
                (By.CSS_SELECTOR, "ul.ipc-metadata-list > li")
            )
        )
    except TimeoutException:
        print("Could not find movie rows. The website layout may have changed.")
        # Fallback to requests
        return scrape_imdb_requests()

    print(f"Rows found: {len(rows)}")
    data = []
    for index, row in enumerate(rows, start=1):
        try:
            title_element = row.find_element(By.CSS_SELECTOR, "h3.ipc-title__text")
            title = re.sub(r'^\d+\.\s*', '', title_element.text)

            metadata_elements = row.find_elements(By.CSS_SELECTOR, "div.cli-title-metadata > span")
            year = metadata_elements[0].text if len(metadata_elements) > 0 else ""

            rating_element = row.find_element(By.CSS_SELECTOR, "span.ipc-rating-star--rating")
            rating = rating_element.text.split()[0]

            data.append([index, title, year, rating])
        except Exception as e:
            print(f"Skipping a row due to an error: {e}")

    return pd.DataFrame(data, columns=["Rank", "Movie Title", "Year", "IMDb Rating"])


# --------------------------------------------------
# Save CSV
# --------------------------------------------------
def save_to_csv(df, filename="imdb_top_250_movies.csv", overwrite=False):
    if df.empty:
        print("❌ No data to save. CSV not created.")
        return

    mode = 'w' if overwrite else 'a'
    header = overwrite or not pd.io.common.file_exists(filename)

    df.to_csv(filename, index=False, mode=mode, header=header)
    print(f"✔ Data saved successfully to {filename}")


# --------------------------------------------------
# Menu
# --------------------------------------------------
def menu():
    print("\n=========== IMDb Movie Rating Scraper ===========")
    print("1. Scrape IMDb Top 250 Movies")
    print("2. Scrape in Headless Mode")
    print("3. Exit")
    return input("Enter your choice: ")


# --------------------------------------------------
# Main
# --------------------------------------------------
def save_menu():
    print("\n--- Save Options ---")
    print("1. Append data to imdb_top_250_movies.csv")
    print("2. Overwrite imdb_top_250_movies.csv")
    print("3. Save to a new custom file")
    return input("Enter your choice: ")

def main():
    while True:
        choice = menu()

        if choice in ["1", "2"]:
            headless = choice == "2"
            driver = get_driver(headless=headless)
            try:
                df = scrape_imdb(driver)
                print(f"\nMovies scraped: {len(df)}")
                if not df.empty:
                    print(tabulate(df.head(15), headers="keys", tablefmt="psql"))
                    
                    save_choice = save_menu()
                    if save_choice == '1':
                        save_to_csv(df, overwrite=False)
                    elif save_choice == '2':
                        save_to_csv(df, overwrite=True)
                    elif save_choice == '3':
                        custom_filename = input("Enter filename (e.g., my_movies.csv): ")
                        if not custom_filename.endswith('.csv'):
                            custom_filename += '.csv'
                        save_to_csv(df, filename=custom_filename, overwrite=True)
                    else:
                        print("Invalid save option. Data not saved.")
                else:
                    print("❌ No data scraped.")
            finally:
                driver.quit()

        elif choice == "3":
            print("Exiting program.")
            break

        else:
            print("Invalid option.")


if __name__ == "__main__":
    main()