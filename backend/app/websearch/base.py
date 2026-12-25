from dataclasses import dataclass
from typing import Protocol


@dataclass
class WebResult:
    title: str
    url: str
    snippet: str


class WebSearchProvider(Protocol):
    def search(self, query: str, max_results: int = 5) -> list[WebResult]: ...
