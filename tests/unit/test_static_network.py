from dataclasses import FrozenInstanceError

import pytest

from edgepilot.domain.models import DestinationInstance, ExecutionDestination
from edgepilot.networking import LinkConfig, LinkDirection, LinkKey, StaticNetwork

DEVICE = DestinationInstance(ExecutionDestination.LOCAL, "a")
OTHER_DEVICE = DestinationInstance(ExecutionDestination.LOCAL, "b")
EDGE = DestinationInstance(ExecutionDestination.EDGE, "remote")
CLOUD = DestinationInstance(ExecutionDestination.CLOUD, "remote")
EDGE_KEY = LinkKey("a", EDGE)
CLOUD_KEY = LinkKey("a", CLOUD)
EDGE_LINK = LinkConfig(EDGE_KEY, LinkDirection(80, 1), LinkDirection(40, 0))
CLOUD_LINK = LinkConfig(CLOUD_KEY, LinkDirection(40, 1), LinkDirection(20, 1))


@pytest.mark.parametrize(
    ("link", "input_bits", "output_bits", "expected"),
    [
        pytest.param(EDGE_LINK, 80, 40, (2, 1), id="A-edge"),
        pytest.param(CLOUD_LINK, 80, 40, (3, 3), id="B-cloud"),
        pytest.param(
            LinkConfig(EDGE_KEY, LinkDirection(160, 0), LinkDirection(20, 0)),
            80,
            80,
            (0.5, 4),
            id="C-asymmetric",
        ),
        pytest.param(
            LinkConfig(EDGE_KEY, LinkDirection(40, 1), LinkDirection(20, 0)),
            80,
            40,
            (3, 2),
            id="E-reduced-rates",
        ),
        pytest.param(EDGE_LINK, 0, 0, (1, 0), id="K-zero-payload"),
        pytest.param(
            LinkConfig(EDGE_KEY, LinkDirection(80, 0), LinkDirection(40, 0)),
            0,
            0,
            (0, 0),
            id="K-zero-propagation",
        ),
    ],
)
def test_analytical_durations(
    link: LinkConfig, input_bits: float, output_bits: float, expected: tuple[float, float]
) -> None:
    network = StaticNetwork([DEVICE, EDGE, CLOUD], [link])
    assert (
        network.upload_duration_s(link.key, input_bits),
        network.download_duration_s(link.key, output_bits),
    ) == expected


def test_case_f_interleaved_queries_do_not_change_same_route_durations() -> None:
    network = StaticNetwork([DEVICE, EDGE, CLOUD], [EDGE_LINK, CLOUD_LINK])
    for _ in range(3):
        assert network.upload_duration_s(EDGE_KEY, 80) == 2
        assert network.upload_duration_s(EDGE_KEY, 160) == 3
        assert network.download_duration_s(CLOUD_KEY, 40) == 3
        assert network.download_duration_s(EDGE_KEY, 40) == 1


def test_route_identity_includes_origin_and_destination_kind() -> None:
    other_link = LinkConfig(LinkKey("b", EDGE), LinkDirection(10, 0), LinkDirection(5, 0))
    network = StaticNetwork(
        [DEVICE, OTHER_DEVICE, EDGE, CLOUD], [other_link, CLOUD_LINK, EDGE_LINK]
    )

    assert network.is_reachable(LinkKey("b", EDGE))
    assert network.upload_duration_s(other_link.key, 80) == 8
    assert network.upload_duration_s(EDGE_KEY, 80) == 2
    assert network.upload_duration_s(CLOUD_KEY, 80) == 3
    assert not network.is_reachable(LinkKey("b", CLOUD))


def test_absent_route_is_unreachable_even_with_zero_payload() -> None:
    network = StaticNetwork([DEVICE, EDGE], [])
    assert network.route(EDGE_KEY) is None
    assert not network.is_reachable(EDGE_KEY)
    with pytest.raises(KeyError, match="no configured route"):
        network.upload_duration_s(EDGE_KEY, 0)
    with pytest.raises(KeyError, match="no configured route"):
        network.download_duration_s(EDGE_KEY, 0)


@pytest.mark.parametrize(
    ("destinations", "links", "message"),
    [
        ([EDGE, CLOUD], [EDGE_LINK], "unknown origin device"),
        ([DEVICE, CLOUD], [EDGE_LINK], "unknown remote destination"),
        ([DEVICE, EDGE], [EDGE_LINK, EDGE_LINK], "duplicate link"),
        ([DEVICE, DEVICE, EDGE], [EDGE_LINK], "duplicate destination"),
        ([DEVICE, "edge"], [EDGE_LINK], "destinations must contain"),
        ([DEVICE, EDGE], [EDGE_KEY], "links must contain"),
    ],
)
def test_invalid_network_configuration(
    destinations: list[DestinationInstance], links: list[LinkConfig], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        StaticNetwork(destinations, links)


@pytest.mark.parametrize("remote", [DEVICE, "edge"])
def test_remote_endpoint_must_be_an_edge_or_cloud_instance(remote: DestinationInstance) -> None:
    with pytest.raises(ValueError, match="edge or cloud"):
        LinkKey("a", remote)


@pytest.mark.parametrize("origin", [" ", None])
def test_origin_must_be_a_nonblank_string(origin: str) -> None:
    with pytest.raises(ValueError, match="origin_device_id"):
        LinkKey(origin, EDGE)


@pytest.mark.parametrize(
    ("upload", "download"), [(None, EDGE_LINK.download), (EDGE_LINK.upload, None)]
)
def test_link_requires_both_directions(upload: LinkDirection, download: LinkDirection) -> None:
    with pytest.raises(ValueError, match="both be LinkDirection"):
        LinkConfig(EDGE_KEY, upload, download)


def test_configuration_and_queries_require_a_link_key() -> None:
    with pytest.raises(ValueError, match="key must be a LinkKey"):
        LinkConfig(("a", EDGE), EDGE_LINK.upload, EDGE_LINK.download)
    with pytest.raises(ValueError, match="key must be a LinkKey"):
        StaticNetwork([DEVICE, EDGE], [EDGE_LINK]).route(("a", EDGE))


def test_network_owns_ordered_immutable_configuration() -> None:
    destinations = [CLOUD, DEVICE, EDGE]
    links = [CLOUD_LINK, EDGE_LINK]
    network = StaticNetwork(destinations, links)
    destinations.reverse()
    links.clear()

    assert network.destinations == (CLOUD, DEVICE, EDGE)
    assert tuple(network.routes) == (CLOUD_KEY, EDGE_KEY)
    route = network.route(LinkKey("a", EDGE))
    assert route == EDGE_LINK
    with pytest.raises(FrozenInstanceError):
        network.destinations = ()
    with pytest.raises(TypeError):
        network.routes[EDGE_KEY] = CLOUD_LINK
    with pytest.raises(FrozenInstanceError):
        route.key.origin_device_id = "b"
    with pytest.raises(FrozenInstanceError):
        route.upload = CLOUD_LINK.upload
    with pytest.raises(FrozenInstanceError):
        route.upload.rate_bits_per_s = 20


INVALID_NUMBERS = [
    pytest.param(True, id="boolean"),
    pytest.param("1", id="string"),
    pytest.param(None, id="none"),
    pytest.param(10**400, id="conversion-overflow"),
    pytest.param(float("nan"), id="nan"),
    pytest.param(float("inf"), id="infinity"),
    pytest.param(float("-inf"), id="negative-infinity"),
]


@pytest.mark.parametrize("rate", [0, -1, *INVALID_NUMBERS])
def test_invalid_rates(rate: float) -> None:
    with pytest.raises(ValueError, match="rate_bits_per_s"):
        LinkDirection(rate, 0)


@pytest.mark.parametrize("delay", [-1, *INVALID_NUMBERS])
def test_invalid_propagation_delays(delay: float) -> None:
    with pytest.raises(ValueError, match="propagation_delay_s"):
        LinkDirection(1, delay)


@pytest.mark.parametrize("payload", [-1, *INVALID_NUMBERS])
def test_invalid_payloads(payload: float) -> None:
    with pytest.raises(ValueError, match="payload_bits"):
        LinkDirection(1, 0).duration_s(payload)


@pytest.mark.parametrize(
    ("direction", "payload", "message"),
    [
        (LinkDirection(1e-308, 0), 1e308, "serialization duration must be finite"),
        (LinkDirection(1e308, 1), 5e-324, "underflows to zero"),
        (LinkDirection(1, 1e308), 1e308, "transfer duration must be finite"),
    ],
)
def test_case_l_unrepresentable_arithmetic(
    direction: LinkDirection, payload: float, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        direction.duration_s(payload)


def test_binary64_normalization_and_ordinary_rounding() -> None:
    direction = LinkDirection(2**53 + 1, 0)
    assert direction.rate_bits_per_s == 2**53
    assert type(direction.propagation_delay_s) is float
    assert direction.duration_s(2**53 + 1) == 1.0
    assert LinkDirection(10, 0.2).duration_s(1) == 0.30000000000000004
    assert LinkDirection(1, 0).duration_s(5e-324) == 5e-324


def test_positive_serialization_can_round_away_when_added_to_propagation() -> None:
    assert LinkDirection(1, 0).duration_s(1) == 1.0
    assert LinkDirection(1, 2**53).duration_s(1) == float(2**53)
