"""Request dependencies and shared pagination for bounded responses."""
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import islice
from typing import Annotated, TypeVar

from fastapi import Depends, Query, Request

from .exceptions import ApiFailure
from .registry import ProjectRegistry
from .schemas import Collection

T = TypeVar("T")


def registry_for(request: Request) -> ProjectRegistry:
    return request.app.state.registry


Registry = Annotated[ProjectRegistry, Depends(registry_for)]


@dataclass(frozen=True, slots=True)
class PageRequest:
    offset: int
    limit: int | None

    def bounds(self, registry: ProjectRegistry, *, graph: bool = False) -> tuple[int, int]:
        settings = registry.settings
        maximum = min(settings.max_graph_page_size, settings.max_page_size) if graph else settings.max_page_size
        if self.limit is not None and self.limit > maximum:
            raise ApiFailure(422, "pagination_limit", f"Use a page limit of at most {maximum}.")
        return self.offset, self.limit if self.limit is not None else min(settings.page_size, maximum)


def pagination(
    offset: Annotated[int, Query(ge=0, le=1_000_000, description="Zero-based item offset.")] = 0,
    limit: Annotated[int | None, Query(ge=1, description="Page size within the server limit.")] = None,
) -> PageRequest:
    return PageRequest(offset, limit)


Page = Annotated[PageRequest, Depends(pagination)]


def collection(items: list[T], total: int, offset: int, limit: int) -> Collection[T]:
    following = offset + len(items)
    return Collection(items=items, total=total, offset=offset, limit=limit,
                      next_offset=following if following < total else None)


def paginate(values: Iterable[T], bounds: tuple[int, int]) -> Collection[T]:
    offset, limit = bounds
    if isinstance(values, Sequence):
        return collection(list(values[offset:offset + limit]), len(values), offset, limit)
    # Filtered collections retain only a page, even while counting matches.
    iterator = iter(values)
    skipped = sum(1 for _ in islice(iterator, offset))
    items = list(islice(iterator, limit))
    total = skipped + len(items) + sum(1 for _ in iterator)
    return collection(items, total, offset, limit)
