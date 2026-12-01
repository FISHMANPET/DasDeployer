from typing import Literal, get_args

EnvKey = Literal["Dev", "Test", "Stage", "Prod"]
ENVS: tuple[EnvKey, ...] = get_args(EnvKey)
ENV_ATTRS = tuple(e.lower() for e in ENVS)

_KEY_BY_ATTR: dict[str, EnvKey] = dict(zip(ENV_ATTRS, ENVS))


def to_env_key(name: str) -> EnvKey:
  try:
    return _KEY_BY_ATTR[name.lower()]
  except KeyError:
    raise ValueError(f"unknown environment {name!r}") from None
