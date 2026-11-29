from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional

from openai import OpenAI


@dataclass
class SaleCommand:
    customer_name: str
    product_name: str
    quantity: float
    note: str


class SaleCommandParser:
    def __init__(self, client: Optional[OpenAI], model: str) -> None:
        self.client = client
        self.model = model

    def parse(self, text: str) -> Optional[SaleCommand]:
        # Önce lokal/heuristic parser dene; dış API bağımlılığını azaltır.
        local = self._parse_with_rules(text)
        if local:
            return local

        if not self.client:
            return None

        prompt = (
            "Kullanıcının Türkçe metninden satış komutu çıkar.\n"
            "Mutlaka JSON dön:\n"
            '{ "customer_name": "", "product_name": "", "quantity": 0, "note": "" }\n'
            "Eğer net satış komutu yoksa sadece null dön.\n"
            "Örnek komut: '2 adet kalem Ahmet Yılmaz'a satış yapıldı, açıklama peşin'."
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                temperature=0,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": text},
                ],
            )
        except Exception:
            return None

        raw = (response.choices[0].message.content or "").strip()
        if raw.lower() == "null":
            return None

        data = json.loads(raw)
        return SaleCommand(
            customer_name=data["customer_name"],
            product_name=data["product_name"],
            quantity=float(data["quantity"]),
            note=data.get("note", ""),
        )

    def _parse_with_rules(self, text: str) -> Optional[SaleCommand]:
        source = " ".join(text.strip().split())
        if not source:
            return None

        note = ""
        note_match = re.search(r"(?:açıklama|aciklama)\s*[:\-]?\s*(.+)$", source, re.I)
        if note_match:
            note = note_match.group(1).strip()
            source = source[: note_match.start()].strip(" ,.-")

        qty_match = re.search(r"(\d+(?:[.,]\d+)?)", source)
        quantity = float(qty_match.group(1).replace(",", ".")) if qty_match else 1.0

        clean = source.lower()
        for token in [
            "satış yapıldı",
            "satış yap",
            "satis yapildi",
            "satis yap",
            "çıkış yap",
            "cikis yap",
            "çıkış",
            "cikis",
            "adet",
            "tane",
        ]:
            clean = clean.replace(token, " ")
        clean = re.sub(r"\s+", " ", clean).strip()

        # "X'e/ya satış yap" kalıbından müşteri çıkar.
        customer_match = re.search(r"(.+?)\s+(?:e|a|ye|ya)$", clean)
        if customer_match:
            customer_name = customer_match.group(1).strip()
            left_part = clean[: customer_match.start()].strip()
        else:
            # Alternatif: son kelime müşteri kabul edilir.
            parts = clean.split()
            if len(parts) < 2:
                return None
            customer_name = parts[-1].strip()
            left_part = " ".join(parts[:-1]).strip()

        # Ürün bilgisini soldan çıkarırken adet sayısını at.
        if qty_match:
            qty_text = qty_match.group(1).replace(",", ".")
            left_part = left_part.replace(qty_text, " ", 1).strip()
        product_name = re.sub(r"\s+", " ", left_part).strip(" ,.-")

        if not product_name or not customer_name:
            return None

        return SaleCommand(
            customer_name=customer_name,
            product_name=product_name,
            quantity=quantity,
            note=note,
        )
