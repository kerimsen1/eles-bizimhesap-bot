from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import requests


@dataclass
class BizimHesapApiConfig:
    base_url: str
    key: str
    token: str
    firm_id: str


@dataclass
class ApiSalePayload:
    customer_name: str
    product_query: str
    quantity: float
    note: str


class BizimHesapApiClient:
    def __init__(self, cfg: BizimHesapApiConfig) -> None:
        self.cfg = cfg

    def _headers(self) -> dict[str, str]:
        return {
            "Key": self.cfg.key,
            "Token": self.cfg.token,
            "Content-Type": "application/json",
        }

    def _base_urls(self) -> list[str]:
        raw = (self.cfg.base_url or "").strip()
        if not raw:
            raw = "https://bizimhesap.com"
        if "://" not in raw:
            raw = f"https://{raw}"
        parsed = urlparse(raw)
        host = parsed.netloc.lower()

        urls: list[str] = [raw.rstrip("/")]
        # Panel URL'si verilmişse resmi API hostuna otomatik fallback et.
        if "uygulama.bizimhesap.com" in host:
            urls.append("https://bizimhesap.com")
        elif "bizimhesap.com" in host and host != "bizimhesap.com":
            urls.append("https://bizimhesap.com")

        # Tekilleştir
        unique: list[str] = []
        for u in urls:
            if u not in unique:
                unique.append(u)
        return unique

    def _request_json(self, method: str, path: str, json_body: dict[str, Any] | None = None) -> Any:
        last_err: str = ""
        got_401 = False
        tried: list[str] = []
        for base in self._base_urls():
            url = f"{base}{path}"
            tried.append(url)
            try:
                res = requests.request(
                    method=method,
                    url=url,
                    headers=self._headers(),
                    json=json_body,
                    timeout=30,
                )
            except requests.RequestException as exc:
                last_err = str(exc)
                continue

            if res.status_code == 401:
                got_401 = True
                last_err = f"{res.status_code} {res.text[:300]}"
                continue

            if res.status_code >= 400:
                raise RuntimeError(f"API hata {res.status_code}: {res.text[:400]}")
            return res.json()

        if got_401:
            raise RuntimeError(
                "BizimHesap API kimlik doğrulama hatası (401). "
                "Key/Token geçersiz ya da bu API'ye yetkili değil. "
                f"Denenen adresler: {', '.join(tried)}"
            )
        raise RuntimeError(f"API baglanti hatasi: {last_err or 'bilinmeyen hata'}")

    def _get_products(self) -> list[dict[str, Any]]:
        data = self._request_json("GET", "/api/b2b/products")
        if isinstance(data, list):
            return data
        return data.get("data", [])

    def _pick_product(self, query: str) -> dict[str, Any]:
        products = self._get_products()
        q = query.strip().lower()

        for p in products:
            pid = str(p.get("id", "")).lower()
            code = str(p.get("stockCode", p.get("code", ""))).lower()
            name = str(p.get("name", p.get("title", ""))).lower()
            barcode = str(p.get("barcode", "")).lower()
            if q and (q == pid or q == code or q == barcode or q in name):
                return p
        raise RuntimeError(f"Urun bulunamadi: {query}")

    def create_sale(self, payload: ApiSalePayload) -> dict[str, Any]:
        product = self._pick_product(payload.product_query)
        now = datetime.now().isoformat()

        quantity = float(payload.quantity)
        unit_price = float(
            product.get("salePrice")
            or product.get("price")
            or product.get("unitPrice")
            or 0
        )
        tax_rate = float(product.get("taxRate") or product.get("vatRate") or 20)
        gross = quantity * unit_price
        tax = gross * (tax_rate / 100)
        total = gross + tax

        body = {
            "FirmID": self.cfg.firm_id,
            "InvoiceType": 3,
            "Note": payload.note or "Telegram otomatik satis",
            "Dates": {
                "InvoiceDate": now,
                "DueDate": now,
                "DeliveryDate": now,
            },
            "Customer": {
                "CustomerId": payload.customer_name,
                "Title": payload.customer_name,
                "Address": "",
            },
            "Details": [
                {
                    "ProductId": str(product.get("id", payload.product_query)),
                    "ProductName": str(
                        product.get("name", product.get("title", payload.product_query))
                    ),
                    "TaxRate": tax_rate,
                    "Quantity": quantity,
                    "UnitPrice": unit_price,
                    "GrossPrice": gross,
                    "Discount": 0,
                    "Net": gross,
                    "Tax": tax,
                    "Total": total,
                }
            ],
            "Amounts": {
                "Currency": "TL",
                "Gross": gross,
                "Discount": 0,
                "Net": gross,
                "Tax": tax,
                "Total": total,
            },
        }

        data = self._request_json("POST", "/api/b2b/addinvoice", json_body=body)
        if data.get("error"):
            raise RuntimeError(f"API hata: {data.get('error')}")
        return data
