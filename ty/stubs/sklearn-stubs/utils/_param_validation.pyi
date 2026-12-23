from collections.abc import Callable
from typing import Any, TypeVar

F = TypeVar("F")

def validate_params(parameter_constraints: Any, *, prefer_skip_nested_validation: bool) -> Callable[[F], F]: ...
def __getattr__(name: str) -> Any: ...
