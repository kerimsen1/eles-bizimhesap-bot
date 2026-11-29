from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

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

    def _get_products(self) -> list[dict[str, Any]]:
        url = f"{self.cfg.base_url}/api/b2b/products"
        res = requests.get(url, headers=self._headers(), timeout=30)
        res.raise_for_status()
        data = res.json()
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

        url = f"{self.cfg.base_url}/api/b2b/addinvoice"
        res = requests.post(url, headers=self._headers(), json=body, timeout=30)
        if res.status_code >= 400:
            raise RuntimeError(f"API hata {res.status_code}: {res.text[:400]}")
        data = res.json()
        if data.get("error"):
            raise RuntimeError(f"API hata: {data.get('error')}")
        return data
