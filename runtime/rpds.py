"""Small copy-on-write adapter for the pinned schema libraries only."""
from collections.abc import Mapping
from types import MappingProxyType


class HashTrieMap(Mapping):
    def __init__(self, values=()):
        self._data = MappingProxyType(dict(values))

    @classmethod
    def convert(cls, value):
        return value if isinstance(value, cls) else cls(value)

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)

    def update(self, values):
        return type(self)({**self._data, **dict(values)})

    def insert(self, key, value):
        return self.update({key: value})

    def remove(self, key):
        data = dict(self)
        del data[key]
        return type(self)(data)

    def __hash__(self):
        return hash(frozenset(self.items()))


class HashTrieSet(frozenset):
    def update(self, values):
        return type(self)(self.union(values))

    def insert(self, value):
        return self.update((value,))

    def discard(self, value):
        return type(self)(self.difference((value,)))


class List(tuple):
    def push_front(self, value):
        return type(self)((value, *self))
