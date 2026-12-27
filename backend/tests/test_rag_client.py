"""Isolated contract tests for the optional RAG HTTP client."""

from dataclasses import replace
from unittest.mock import Mock

import httpx
import pytest

from app.core.config import settings
from app.services import rag_client


@pytest.fixture
def mocked_rag_post(monkeypatch):
    """Replace the only HTTP entry point so tests cannot make network calls."""
    monkeypatch.setattr(settings, "rag_service_url", "https://rag.example.test/api/")
    monkeypatch.setattr(settings, "rag_timeout_seconds", 17)
    monkeypatch.setattr(settings, "rag_top_k", 6)
    monkeypatch.setattr(settings, "rag_min_score", 0.35)
    post = Mock()
    monkeypatch.setattr(rag_client.httpx, "post", post)
    return post


def response_with(payload):
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


def valid_passage(**overrides):
    return {
        "document": "admissions.pdf",
        "page": 4,
        "etablissement": "IIT",
        "programme": "Génie informatique",
        "score": 0.82,
        "contenu": "Conditions d'admission.",
        **overrides,
    }


def test_retrieve_passages_when_rag_disabled_returns_empty_without_http(
    mocked_rag_post, monkeypatch
):
    monkeypatch.setattr(settings, "rag_service_url", "  ")

    assert rag_client.rag_enabled() is False
    assert rag_client.retrieve_passages("conditions d'admission") == []
    mocked_rag_post.assert_not_called()


def test_retrieve_passages_posts_configured_request_and_maps_passages(
    mocked_rag_post,
):
    mocked_rag_post.return_value = response_with(
        {
            "passages": [
                valid_passage(document_id=23, chunk_id=91),
                valid_passage(
                    document="tarifs.pdf",
                    page=None,
                    etablissement="ISB",
                    programme=None,
                    score=0.4,
                    contenu="Frais publiés.",
                ),
            ]
        }
    )

    passages = rag_client.retrieve_passages(
        "Quels sont les critères ?", etablissement="IIT"
    )

    mocked_rag_post.assert_called_once_with(
        "https://rag.example.test/api/rag/search",
        json={
            "question": "Quels sont les critères ?",
            "top_k": 6,
            "min_score": 0.35,
            "etablissement": "IIT",
        },
        timeout=17,
    )
    assert passages == [
        rag_client.Passage(
            numero=1,
            document="admissions.pdf",
            page=4,
            etablissement="IIT",
            programme="Génie informatique",
            score=0.82,
            contenu="Conditions d'admission.",
            document_id=23,
            chunk_id=91,
        ),
        rag_client.Passage(
            numero=2,
            document="tarifs.pdf",
            page=None,
            etablissement="ISB",
            programme=None,
            score=0.4,
            contenu="Frais publiés.",
            document_id=None,
            chunk_id=None,
        ),
    ]


def test_retrieve_passages_truncates_question_to_500_characters(
    mocked_rag_post,
):
    mocked_rag_post.return_value = response_with({"passages": []})
    question = "q" * 650

    assert rag_client.retrieve_passages(question) == []

    assert mocked_rag_post.call_args.kwargs["json"]["question"] == "q" * 500


@pytest.mark.parametrize("payload", [None, [], "invalid", 12])
def test_retrieve_passages_rejects_non_object_top_level_response(
    mocked_rag_post, payload
):
    mocked_rag_post.return_value = response_with(payload)

    assert rag_client.retrieve_passages("question") == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"passages": None},
        {"passages": {}},
        {"passages": "not a list"},
    ],
)
def test_retrieve_passages_rejects_missing_or_non_list_passages(
    mocked_rag_post, payload
):
    mocked_rag_post.return_value = response_with(payload)

    assert rag_client.retrieve_passages("question") == []


@pytest.mark.parametrize(
    "updates",
    [
        pytest.param(None, id="entry-not-an-object"),
        pytest.param({"__missing__": "contenu"}, id="required-field-missing"),
        pytest.param({"document": "  "}, id="blank-document"),
        pytest.param({"page": True}, id="boolean-page"),
        pytest.param({"page": "4"}, id="non-integer-page"),
        pytest.param({"etablissement": " "}, id="blank-establishment"),
        pytest.param({"programme": 7}, id="invalid-programme"),
        pytest.param({"contenu": "  "}, id="blank-content"),
        pytest.param({"contenu": 7}, id="non-string-content"),
        pytest.param({"score": "not-a-score"}, id="non-numeric-score"),
        pytest.param({"score": "0.8"}, id="numeric-string-score"),
        pytest.param({"score": True}, id="boolean-score"),
        pytest.param({"score": float("nan")}, id="nan-score"),
        pytest.param({"score": float("inf")}, id="infinite-score"),
        pytest.param({"document_id": "23"}, id="invalid-document-id"),
        pytest.param({"chunk_id": False}, id="boolean-chunk-id"),
    ],
)
def test_retrieve_passages_rejects_malformed_passage_entries(
    mocked_rag_post, updates
):
    if updates is None:
        invalid = "not an object"
    elif "__missing__" in updates:
        invalid = valid_passage()
        invalid.pop(updates["__missing__"])
    else:
        invalid = valid_passage(**updates)
    mocked_rag_post.return_value = response_with(
        {"passages": [valid_passage(), invalid]}
    )

    # The client rejects the response as a whole rather than returning a
    # partially validated list.
    assert rag_client.retrieve_passages("question") == []


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(httpx.ConnectError("connection refused"), id="connection-error"),
        pytest.param(httpx.TimeoutException("request timed out"), id="timeout"),
    ],
)
def test_retrieve_passages_returns_empty_on_http_failure(mocked_rag_post, failure):
    mocked_rag_post.side_effect = failure

    assert rag_client.retrieve_passages("question") == []
    mocked_rag_post.assert_called_once()


def test_retrieve_passages_does_not_log_credentials_from_endpoint_url(
    monkeypatch, caplog
):
    monkeypatch.setattr(
        settings, "rag_service_url", "https://test-user:test-password@rag.example.test"
    )
    post = Mock(side_effect=httpx.ConnectError("connection refused"))
    monkeypatch.setattr(rag_client.httpx, "post", post)

    with caplog.at_level("ERROR", logger="app.services.rag_client"):
        assert rag_client.retrieve_passages("question") == []

    assert "test-password" not in caplog.text
    assert "test-user" not in caplog.text


def test_retrieve_passages_returns_empty_on_non_success_http_status(
    mocked_rag_post,
):
    request = httpx.Request("POST", "https://rag.example.test/api/rag/search")
    response = response_with({"passages": []})
    response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "server error",
        request=request,
        response=httpx.Response(503, request=request),
    )
    mocked_rag_post.return_value = response

    assert rag_client.retrieve_passages("question") == []
    mocked_rag_post.assert_called_once()
    response.raise_for_status.assert_called_once_with()


def test_retrieve_passages_returns_empty_on_invalid_json(mocked_rag_post):
    mocked_rag_post.return_value = response_with(None)
    mocked_rag_post.return_value.json.side_effect = ValueError("invalid JSON")

    assert rag_client.retrieve_passages("question") == []
    mocked_rag_post.assert_called_once()


def test_merge_passages_keeps_turn_wide_numbers_and_deduplicates_chunks():
    first = rag_client.Passage(
        numero=1,
        document="admissions.pdf",
        page=4,
        etablissement="IIT",
        programme="Génie informatique",
        score=0.8,
        contenu="Conditions.",
        document_id=23,
        chunk_id=91,
    )
    new = replace(first, numero=1, document="tarifs.pdf", chunk_id=92)
    duplicate = replace(first, numero=8, contenu="Same chunk from another search")

    aggregate, selected = rag_client.merge_passages([first], [new, duplicate])

    assert [passage.numero for passage in aggregate] == [1, 2]
    assert [passage.numero for passage in selected] == [2, 1]
    assert selected[1] == first


def test_sources_from_answer_returns_only_cited_passages_and_limits_excerpt():
    cited = rag_client.Passage(
        numero=1,
        document="admissions.pdf",
        page=4,
        etablissement="IIT",
        programme="Génie informatique",
        score=0.8,
        contenu="x" * 350,
    )
    uncited = replace(cited, numero=2, document="other.pdf")

    sources = rag_client.sources_from_answer("Détails dans [1].", [cited, uncited])

    assert sources == [
        {
            "numero": 1,
            "document": "admissions.pdf",
            "page": 4,
            "etablissement": "IIT",
            "programme": "Génie informatique",
            "score": 0.8,
            "extrait": "x" * 300,
        }
    ]
