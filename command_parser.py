from __future__ import annotations

import json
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
    def __init__(self, client: OpenAI, model: str) -> None:
        self.client = client
        self.model = model

    def parse(self, text: str) -> Optional[SaleCommand]:
        prompt = (
            "Kullanıcının Türkçe metninden satış komutu çıkar.\n"
            "Mutlaka JSON dön:\n"
            '{ "customer_name": "", "product_name": "", "quantity": 0, "note": "" }\n'
            "Eğer net satış komutu yoksa sadece null dön.\n"
            "Örnek komut: '2 adet kalem Ahmet Yılmaz'a satış yapıldı, açıklama peşin'."
        )

        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": text},
            ],
        )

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
