from __future__ import annotations

from dataclasses import dataclass
import os
from time import sleep
from typing import Iterable, Tuple

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.remote.webelement import WebElement


@dataclass
class BizimHesapConfig:
    url: str
    email: str
    password: str
    company_name: str
    headless: bool


@dataclass
class SalePayload:
    customer_name: str
    product_name: str
    quantity: float
    note: str


class BizimHesapClient:
    """
    Not:
    - Aşağıdaki selector'lar örnek amaçlıdır.
    - İlk kurulumda HEADLESS=false yapıp doğru input/button selectorlarını
      kendi panel HTML yapına göre güncelle.
    """

    def __init__(self, cfg: BizimHesapConfig) -> None:
        self.cfg = cfg

    def _build_driver(self) -> webdriver.Chrome:
        opts = Options()
        chrome_binary = os.getenv("CHROME_BINARY", "").strip()
        chromedriver_path = os.getenv("CHROMEDRIVER_PATH", "").strip()

        if chrome_binary:
            opts.binary_location = chrome_binary
        if self.cfg.headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1600,1000")

        service = (
            Service(chromedriver_path)
            if chromedriver_path
            else Service(ChromeDriverManager().install())
        )
        return webdriver.Chrome(service=service, options=opts)

    def _find_first(
        self, driver: webdriver.Chrome, selectors: Iterable[Tuple[str, str]]
    ) -> WebElement:
        for by, value in selectors:
            elements = driver.find_elements(by, value)
            if elements:
                return elements[0]
        raise RuntimeError(f"Element bulunamadı: {list(selectors)}")

    def _login_and_select_company(self, driver: webdriver.Chrome, wait: WebDriverWait) -> None:
        driver.get(self.cfg.url)

        email_input = self._find_first(
            driver,
            [
                (By.NAME, "email"),
                (By.NAME, "username"),
                (By.ID, "email"),
                (By.CSS_SELECTOR, "input[type='email']"),
            ],
        )
        password_input = self._find_first(
            driver,
            [
                (By.NAME, "password"),
                (By.ID, "password"),
                (By.CSS_SELECTOR, "input[type='password']"),
            ],
        )
        email_input.clear()
        email_input.send_keys(self.cfg.email)
        password_input.clear()
        password_input.send_keys(self.cfg.password)

        self._find_first(
            driver,
            [
                (By.CSS_SELECTOR, "button[type='submit']"),
                (By.CSS_SELECTOR, "button.login-btn"),
                (By.XPATH, "//button[contains(., 'Giriş')]"),
            ],
        ).click()

        # Firma seçme adımı için kısa bekleme.
        wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        sleep(1)

        if self.cfg.company_name:
            company_element = self._find_first(
                driver,
                [
                    (
                        By.XPATH,
                        f"//*[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZÇĞİÖŞÜ', 'abcdefghijklmnopqrstuvwxyzçğiöşü'), '{self.cfg.company_name.lower()}')]",
                    ),
                ],
            )
            company_element.click()

        wait.until(EC.url_contains("uygulama.bizimhesap.com"))

    def create_sale(self, payload: SalePayload) -> None:
        driver = self._build_driver()
        wait = WebDriverWait(driver, 20)
        try:
            self._login_and_select_company(driver, wait)

            driver.get(f"{self.cfg.url}/satislar/yeni")
            wait.until(EC.presence_of_element_located((By.NAME, "customer")))

            driver.find_element(By.NAME, "customer").send_keys(payload.customer_name)
            driver.find_element(By.NAME, "product").send_keys(payload.product_name)
            qty = driver.find_element(By.NAME, "quantity")
            qty.clear()
            qty.send_keys(str(payload.quantity))
            driver.find_element(By.NAME, "description").send_keys(payload.note)

            driver.find_element(By.CSS_SELECTOR, "button.save-sale").click()
            sleep(1)
        finally:
            driver.quit()
