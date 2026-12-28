"""! @brief Runtime checks for the JSON types used by graphics contracts."""

from types import UnionType
from typing import Literal, Protocol, TypeVar, cast, get_args, get_origin, is_typeddict

_T = TypeVar("_T")


class _TypedDictMetadata(Protocol):
    """! @brief Runtime metadata exposed by a TypedDict schema."""

    __required_keys__: frozenset[str]
    __annotations__: dict[str, object]


def _validate(value: object, schema: object, path: str) -> None:
    """! @brief Walk concrete version-one annotations, retaining additive fields.
    @param value Decoded JSON subtree.
    @param schema Expected annotation from a graphics contract.
    @param path Diagnostic location in the original document.
    @exception ValueError Missing field or incompatible JSON value.
    """
    origin = get_origin(schema)
    args = get_args(schema)
    if is_typeddict(schema):
        if not isinstance(value, dict):
            raise ValueError(f"{path}: expected object")
        metadata = cast(_TypedDictMetadata, schema)
        required_keys = metadata.__required_keys__
        for key, annotation in metadata.__annotations__.items():
            if key in value:
                _validate(value[key], annotation, f"{path}.{key}")
            elif key in required_keys:
                raise ValueError(f"{path}.{key}: missing required field")
        return
    if origin is dict and isinstance(value, dict):
        for key, item in value.items():
            _validate(key, args[0], f"{path}.{key}")
            _validate(item, args[1], f"{path}.{key}")
        return
    if origin is list and isinstance(value, list):
        for index, item in enumerate(value):
            _validate(item, args[0], f"{path}[{index}]")
        return
    if origin is UnionType:
        for option in args:
            try:
                _validate(value, option, path)
            except ValueError:
                continue
            return
        raise ValueError(f"{path}: expected one of {args}")
    if origin is Literal:
        if any(type(value) is type(option) and value == option for option in args):
            return
        raise ValueError(f"{path}: unsupported value, expected one of {args}")
    if schema is float and type(value) is int:
        return
    if type(value) is not schema:
        raise ValueError(f"{path}: expected {schema}")


def checked(value: object, schema: type[_T], path: str) -> _T:
    """! @brief Narrow a decoded record after checking its nested contract.
    @param value Untrusted record.
    @param schema Concrete graphics TypedDict with evaluated annotations.
    @param path Root name for error messages.
    @return The original record with validated field types.
    @exception ValueError A contract field is missing or malformed.
    """
    _validate(value, schema, path)
    return cast(_T, value)
