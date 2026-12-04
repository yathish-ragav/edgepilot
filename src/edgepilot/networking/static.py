"""Static routes and deterministic transfer durations in virtual seconds."""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from edgepilot.domain.models import DestinationInstance, ExecutionDestination


def _finite_number(value: float, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{field_name} must be a finite number") from error
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


@dataclass(frozen=True, slots=True)
class LinkKey:
    """Identify a link by its originating device and remote instance."""

    origin_device_id: str
    remote: DestinationInstance

    def __post_init__(self) -> None:
        if not isinstance(self.origin_device_id, str) or not self.origin_device_id.strip():
            raise ValueError("origin_device_id must be a nonblank string")
        if not isinstance(self.remote, DestinationInstance) or self.remote.kind not in (
            ExecutionDestination.EDGE,
            ExecutionDestination.CLOUD,
        ):
            raise ValueError("remote must be an edge or cloud DestinationInstance")


@dataclass(frozen=True, slots=True)
class LinkDirection:
    """An independent transfer rate and one-way propagation delay."""

    rate_bits_per_s: float
    propagation_delay_s: float

    def __post_init__(self) -> None:
        rate = _finite_number(self.rate_bits_per_s, "rate_bits_per_s")
        delay = _finite_number(self.propagation_delay_s, "propagation_delay_s")
        if rate <= 0:
            raise ValueError("rate_bits_per_s must be positive")
        if delay < 0:
            raise ValueError("propagation_delay_s must be nonnegative")
        object.__setattr__(self, "rate_bits_per_s", rate)
        object.__setattr__(self, "propagation_delay_s", delay)

    def duration_s(self, payload_bits: float) -> float:
        """Return serialization plus propagation, in seconds."""
        payload = _finite_number(payload_bits, "payload_bits")
        if payload < 0:
            raise ValueError("payload_bits must be nonnegative")

        serialization_s = payload / self.rate_bits_per_s
        if not math.isfinite(serialization_s):
            raise ValueError("serialization duration must be finite")
        if payload > 0 and serialization_s == 0:
            raise ValueError("positive payload serialization duration underflows to zero")

        duration_s = serialization_s + self.propagation_delay_s
        if not math.isfinite(duration_s):
            raise ValueError("transfer duration must be finite")
        return duration_s


@dataclass(frozen=True, slots=True)
class LinkConfig:
    """Both directions of a configured route."""

    key: LinkKey
    upload: LinkDirection
    download: LinkDirection

    def __post_init__(self) -> None:
        if not isinstance(self.key, LinkKey):
            raise ValueError("key must be a LinkKey")
        if not isinstance(self.upload, LinkDirection) or not isinstance(
            self.download, LinkDirection
        ):
            raise ValueError("upload and download must both be LinkDirection values")


@dataclass(frozen=True, slots=True, init=False)
class StaticNetwork:
    """Own configured destinations and an immutable, insertion-ordered route table."""

    destinations: tuple[DestinationInstance, ...]
    routes: Mapping[LinkKey, LinkConfig]

    def __init__(
        self,
        destinations: Iterable[DestinationInstance],
        links: Iterable[LinkConfig],
    ) -> None:
        configured = tuple(destinations)
        known: set[DestinationInstance] = set()
        for destination in configured:
            if not isinstance(destination, DestinationInstance):
                raise ValueError("destinations must contain DestinationInstance values")
            if destination in known:
                raise ValueError(f"duplicate destination: {destination!r}")
            known.add(destination)

        routes: dict[LinkKey, LinkConfig] = {}
        for link in links:
            if not isinstance(link, LinkConfig):
                raise ValueError("links must contain LinkConfig values")
            key = link.key
            if DestinationInstance(ExecutionDestination.LOCAL, key.origin_device_id) not in known:
                raise ValueError(f"unknown origin device: {key.origin_device_id!r}")
            if key.remote not in known:
                raise ValueError(f"unknown remote destination: {key.remote!r}")
            if key in routes:
                raise ValueError(f"duplicate link: {key!r}")
            routes[key] = link

        object.__setattr__(self, "destinations", configured)
        object.__setattr__(self, "routes", MappingProxyType(routes))

    def route(self, key: LinkKey) -> LinkConfig | None:
        """Return the immutable route snapshot, or None for an absent route."""
        if not isinstance(key, LinkKey):
            raise ValueError("key must be a LinkKey")
        return self.routes.get(key)

    def is_reachable(self, key: LinkKey) -> bool:
        """Return whether this route is configured."""
        return self.route(key) is not None

    def upload_duration_s(self, key: LinkKey, payload_bits: float) -> float:
        """Return upload seconds, raising KeyError if the route is absent."""
        return self._require_route(key).upload.duration_s(payload_bits)

    def download_duration_s(self, key: LinkKey, payload_bits: float) -> float:
        """Return download seconds, raising KeyError if the route is absent."""
        return self._require_route(key).download.duration_s(payload_bits)

    def _require_route(self, key: LinkKey) -> LinkConfig:
        route = self.route(key)
        if route is None:
            raise KeyError(f"no configured route: {key!r}")
        return route
