from collections.abc import Callable
from typing import Any, TypeVar

F = TypeVar("F")

def available_if(check: Any) -> Callable[[F], F]: ...
def __getattr__(name: str) -> Any: ...
