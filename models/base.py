from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
from db import DB, DatabaseError

class CRUDModel(ABC):
    def __init__(self, db: DB):
        self.db = db

    @abstractmethod
    def create(self, data: Dict[str, Any]) -> int:
        ...

    @abstractmethod
    def update(self, entity_id: int, data: Dict[str, Any]) -> int:
        ...

    @abstractmethod
    def delete(self, entity_id: int) -> int:
        ...

    @abstractmethod
    def list(self) -> list:
        ...

class PersonModel(CRUDModel):
    """Common helper for name/email/phone-based entities."""
    def _normalize_person(self, data: Dict[str, Any]) -> Dict[str, Any]:
        # Example normalization
        if "full_name" in data and isinstance(data["full_name"], str):
            data["full_name"] = " ".join(data["full_name"].split())
        if "email" in data and isinstance(data["email"], str):
            data["email"] = data["email"].lower().strip()
        if "phone" in data and isinstance(data["phone"], str):
            data["phone"] = data["phone"].replace(" ", "")
        return data
