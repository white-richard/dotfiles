from typing import TypeVar

from .std import tqdm as std_tqdm

__all__ = ["tqdm", "trange"]

_T = TypeVar("_T")

class tqdm(std_tqdm[_T]):
    @classmethod
    def as_completed(cls, fs, *, loop=None, timeout=None, total=None, **tqdm_kwargs): ...
    @classmethod
    async def gather(cls, *fs, loop=None, timeout=None, total=None, **tqdm_kwargs): ...

def trange(*args: int, **kwargs) -> tqdm[int]: ...
