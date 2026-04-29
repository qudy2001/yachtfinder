from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Dict, Any


@dataclass
class Listing:
    source_id: str
    listing_id: str
    name: str
    model: str
    year: Optional[int]
    price: Optional[float]
    currency: Optional[str]
    price_gbp: Optional[float]
    location: Optional[str]
    url: str
    image_url: Optional[str]
    first_seen_date: Optional[str]
    retrieved_at: datetime
    source_timestamp: Optional[datetime]

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["retrieved_at"] = self.retrieved_at.isoformat()
        payload["source_timestamp"] = (
            self.source_timestamp.isoformat() if self.source_timestamp else None
        )
        return payload
