from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from threading import Event

from .lifecycle import runtime_alias


class TenantAccessError(RuntimeError):
    """A tenant operation has no live, authorized scope."""


@dataclass(frozen=True)
class _Selection:
    name: str
    alias: str
    authorized: bool
    expired: Event


_selection = ContextVar("django_tenant_alias_selection", default=None)


@contextmanager
def _scope(name, alias, *, authorized):
    expired = Event()
    selection = _Selection(name, alias, authorized, expired) if name else None
    token = _selection.set(selection)
    try:
        yield
    finally:
        expired.set()  # Includes detached tasks that inherited a copy of this context.
        _selection.reset(token)


def current_tenant():
    state = _selection.get()
    return state.name if state and not state.expired.is_set() else None


def _set_access(granted):
    state = _selection.get()
    if not current_tenant():
        raise TenantAccessError("Tenant context is absent or expired")
    _selection.set(replace(state, authorized=granted))


def require_alias():
    state = _selection.get()
    if not current_tenant() or not state.authorized:
        raise TenantAccessError("An authorized tenant context is required")
    return state.alias


@contextmanager
def tenant_context(name):
    """Start a trusted unit of work after checking current catalog status."""
    with _scope(name, runtime_alias(name), authorized=True):
        yield


def tenant_iterator(iterable):
    """Capture an authorized unit of work for a streaming response body."""
    alias = require_alias()
    name = current_tenant()
    if hasattr(iterable, "__aiter__"):

        async def async_chunks():
            with _scope(name, alias, authorized=True):
                iterator = aiter(iterable)
            try:
                while True:
                    with _scope(name, alias, authorized=True):
                        try:
                            chunk = await anext(iterator)
                        except StopAsyncIteration:
                            return
                    yield chunk
            finally:
                if close := getattr(iterator, "aclose", None):
                    with _scope(name, alias, authorized=True):
                        await close()

        return async_chunks()

    def chunks():
        with _scope(name, alias, authorized=True):
            iterator = iter(iterable)
        try:
            while True:
                with _scope(name, alias, authorized=True):
                    try:
                        chunk = next(iterator)
                    except StopIteration:
                        return
                yield chunk
        finally:
            if close := getattr(iterator, "close", None):
                with _scope(name, alias, authorized=True):
                    close()

    return chunks()
