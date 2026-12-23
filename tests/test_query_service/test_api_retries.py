from threading import Semaphore
from unittest.mock import MagicMock, patch

import httpx
import pytest

from bigdata_briefs.exceptions import TooManyAPIRetriesError
from bigdata_briefs.query_service.api import APIQueryService


def make_service(responses: list[object]) -> APIQueryService:
    service = APIQueryService.__new__(APIQueryService)
    service.semaphore = Semaphore(1)
    service._client = MagicMock()
    service.rate_limit_controller = MagicMock(side_effect=responses)
    return service


def ok_response() -> MagicMock:
    response = MagicMock()
    response.json.return_value = {"results": []}
    return response


@pytest.mark.parametrize(
    "transient_error",
    [
        httpx.ReadTimeout("read timed out"),
        httpx.ConnectTimeout("connect timed out"),
        httpx.ConnectError("nodename nor servname provided"),
    ],
)
def test_call_api_retries_transient_transport_errors(
    transient_error: httpx.TransportError,
) -> None:
    service = make_service([transient_error, ok_response()])

    with patch("bigdata_briefs.query_service.api.sleep_with_backoff"):
        result = service._call_api("/v1/search", "POST", {}, {})

    assert result == {"results": []}
    assert service.rate_limit_controller.call_count == 2


def test_call_api_raises_after_exhausting_retries() -> None:
    service = make_service([httpx.ReadTimeout("read timed out")] * 3)

    with (
        patch("bigdata_briefs.query_service.api.sleep_with_backoff"),
        pytest.raises(TooManyAPIRetriesError, match="read timed out"),
    ):
        service._call_api("/v1/search", "POST", {}, {})
