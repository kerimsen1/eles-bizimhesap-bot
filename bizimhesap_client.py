from __future__ import annotations

from dataclasses import dataclass
import os
from time import sleep
from typing import Iterable, Tuple
from urllib.parse import urljoin, urlparse

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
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
        parsed = urlparse(cfg.url)
        self.base_url = f"{parsed.scheme}://{parsed.netloc}" if parsed.netloc else cfg.url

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

        if not chromedriver_path:
            raise RuntimeError(
                "CHROMEDRIVER_PATH tanimli degil. Railway Variables'a "
                "/usr/bin/chromedriver girilmeli."
            )

        service = Service(chromedriver_path)
        driver = webdriver.Chrome(service=service, options=opts)
        # Panel tarafinda uzun/belirsiz beklemeleri engelle.
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(30)
        driver.implicitly_wait(0)
        return driver

    def _find_first(
        self, driver: webdriver.Chrome, selectors: Iterable[Tuple[str, str]]
    ) -> WebElement:
        for by, value in selectors:
            elements = driver.find_elements(by, value)
            if elements:
                return elements[0]
        raise RuntimeError(f"Element bulunamadı: {list(selectors)}")

    def _wait_find_first(
        self,
        driver: webdriver.Chrome,
        wait: WebDriverWait,
        selectors: Iterable[Tuple[str, str]],
    ) -> WebElement:
        last_error: Exception | None = None
        for by, value in selectors:
            try:
                return wait.until(EC.presence_of_element_located((by, value)))
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Beklenen element bulunamadı: {list(selectors)}") from last_error

    def _login_and_select_company(self, driver: webdriver.Chrome, wait: WebDriverWait) -> None:
        driver.get(self.cfg.url)

        email_input = self._wait_find_first(
            driver,
            wait,
            [
                (By.NAME, "email"),
                (By.NAME, "username"),
                (By.ID, "email"),
                (By.CSS_SELECTOR, "input[type='email']"),
            ],
        )
        password_input = self._wait_find_first(
            driver,
            wait,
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

        self._wait_find_first(
            driver,
            wait,
            [
                (By.CSS_SELECTOR, "button[type='submit']"),
                (By.CSS_SELECTOR, "button.login-btn"),
                (By.XPATH, "//button[contains(., 'Giriş')]"),
            ],
        ).click()

        wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        sleep(1.5)

        if self.cfg.company_name:
            try:
                company_element = self._wait_find_first(
                    driver,
                    wait,
                    [
                        (
                            By.XPATH,
                            f"//*[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZÇĞİÖŞÜ', 'abcdefghijklmnopqrstuvwxyzçğiöşü'), '{self.cfg.company_name.lower()}')]",
                        ),
                    ],
                )
                company_element.click()
            except Exception:
                # Bazı oturumlarda firma zaten seçili geliyor.
                pass

        wait.until(EC.url_contains("uygulama.bizimhesap.com"))

    def _go_sales_page(self, driver: webdriver.Chrome, wait: WebDriverWait) -> None:
        candidate_paths = [
            "/satislar/yeni",
            "/web/ngn/satislar/yeni",
            "/web/ngn/sales/new",
        ]
        for path in candidate_paths:
            driver.get(urljoin(self.base_url, path))
            try:
                self._wait_find_first(
                    driver,
                    WebDriverWait(driver, 6),
                    [
                        (By.NAME, "customer"),
                        (By.NAME, "cari"),
                        (By.CSS_SELECTOR, "input[name*='customer']"),
                        (By.XPATH, "//input[contains(@placeholder,'Müşteri')]"),
                    ],
                )
                return
            except Exception:
                continue
        raise RuntimeError("Satış formuna ulaşılamadı. Sayfa yolu/selector kontrolü gerekli.")

    def create_sale(self, payload: SalePayload) -> None:
        driver = self._build_driver()
        wait = WebDriverWait(driver, 20)
        try:
            self._login_and_select_company(driver, wait)
            self._go_sales_page(driver, wait)

            customer_input = self._wait_find_first(
                driver,
                wait,
                [
                    (By.NAME, "customer"),
                    (By.NAME, "cari"),
                    (By.CSS_SELECTOR, "input[name*='customer']"),
                    (By.XPATH, "//input[contains(@placeholder,'Müşteri')]"),
                ],
            )
            product_input = self._wait_find_first(
                driver,
                wait,
                [
                    (By.NAME, "product"),
                    (By.NAME, "stock"),
                    (By.CSS_SELECTOR, "input[name*='product']"),
                    (By.XPATH, "//input[contains(@placeholder,'Ürün')]"),
                ],
            )
            qty = self._wait_find_first(
                driver,
                wait,
                [
                    (By.NAME, "quantity"),
                    (By.NAME, "amount"),
                    (By.CSS_SELECTOR, "input[name*='quantity']"),
                    (By.CSS_SELECTOR, "input[type='number']"),
                ],
            )
            desc = self._wait_find_first(
                driver,
                wait,
                [
                    (By.NAME, "description"),
                    (By.NAME, "note"),
                    (By.CSS_SELECTOR, "textarea[name*='description']"),
                    (By.CSS_SELECTOR, "textarea"),
                ],
            )

            customer_input.send_keys(payload.customer_name)
            product_input.send_keys(payload.product_name)
            qty.clear()
            qty.send_keys(str(payload.quantity))
            desc.send_keys(payload.note)

            self._wait_find_first(
                driver,
                wait,
                [
                    (By.CSS_SELECTOR, "button.save-sale"),
                    (By.XPATH, "//button[contains(., 'Kaydet')]"),
                    (By.XPATH, "//button[contains(., 'Satış')]"),
                ],
            ).click()
            sleep(1)
        except Exception as exc:
            raise RuntimeError(
                f"Satis otomasyonu hatasi: {type(exc).__name__} | "
                f"url={driver.current_url}"
            ) from exc
        finally:
            driver.quit()
