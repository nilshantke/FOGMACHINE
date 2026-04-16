from dataclasses import dataclass, field
from uuid import uuid4

@dataclass
class Order:
    id: str = field(init=False, default_factory=lambda: str(uuid4()))
    destination: str
