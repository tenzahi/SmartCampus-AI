"""Chat-to-RAG integration coverage using isolated application fixtures."""

import json
import uuid
from copy import deepcopy

import httpx
from sqlalchemy import select

from app.agent import orchestrator, tools_formations
from app.core.config import settings
from app.db.models import Message
from app.services import rag_client
from epic23_test_support import (
    create_guest_session,
    guest_headers,
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)


def test_chat_turn_uses_rag_and_persists_cited_sources(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis, sqlite_sessions)
    guest_session = create_guest_session(client)

    # The in-memory Redis fixture intentionally omits incr; supply its small
    # counter operation so the real agent guard can execute without a service.
    rate_counts = {}

    def increment(key):
        rate_counts[key] = rate_counts.get(key, 0) + 1
        return rate_counts[key]

    monkeypatch.setattr(fake_redis, "incr", increment, raising=False)

    rag_http_calls = []

    def mock_rag_post(url, *, json, timeout):
        rag_http_calls.append(
            {"url": url, "json": json, "timeout": timeout}
        )
        return httpx.Response(
            200,
            json={
                "passages": [
                    {
                        "document": "conditions_iit.pdf",
                        "page": 7,
                        "etablissement": "IIT",
                        "programme": "Licence en informatique",
                        "score": 0.91,
                        "contenu": "Seuil minimal de moyenne : 12/20.",
                        "document_id": 31,
                        "chunk_id": 804,
                    }
                ]
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(settings, "rag_service_url", "https://rag.example.test/api/")
    monkeypatch.setattr(rag_client.httpx, "post", mock_rag_post)

    def fail_if_local_search_runs(*args, **kwargs):
        raise AssertionError("valid RAG results should bypass local document search")

    # Keep the real formation tool and RAG client in the flow while guarding
    # against accidentally invoking the local embedding/pgvector path.
    monkeypatch.setattr(
        tools_formations,
        "rechercher_passages",
        fail_if_local_search_runs,
    )

    llm_calls = []
    expected_answer = "Le seuil minimal indiqué est de 12/20 [1]."

    def mock_llm_chat(messages, tools=None):
        llm_calls.append({"messages": messages, "tools": tools})
        if len(llm_calls) == 1:
            assert tools is not None
            assert "rechercher_documents" in {
                item["function"]["name"] for item in tools
            }
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "rechercher_documents",
                            "arguments": {
                                "question": "Quel est le seuil de moyenne ?",
                                "etablissement": "IIT",
                            },
                        }
                    }
                ],
            }

        assert len(llm_calls) == 2
        assert tools is None
        tool_messages = [message for message in messages if message["role"] == "tool"]
        assert len(tool_messages) == 1
        assert tool_messages[0]["tool_name"] == "rechercher_documents"
        tool_payload = json.loads(tool_messages[0]["content"])
        assert tool_payload["resultat"] == {
            "statut": "ok",
            "passages": [
                {
                    "numero": 1,
                    "source": "conditions_iit.pdf",
                    "page": 7,
                    "etablissement": "IIT",
                    "programme": "Licence en informatique",
                    "contenu": "Seuil minimal de moyenne : 12/20.",
                }
            ],
        }
        return {"role": "assistant", "content": expected_answer}

    monkeypatch.setattr(orchestrator.llm_client, "chat", mock_llm_chat)

    response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Quel est le seuil officiel de moyenne ?"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == expected_answer
    assert body["rag_used"] is True
    assert body["needs_clarification"] is False
    assert body["clarification_questions"] == []
    assert body["degraded"] is False
    expected_sources = [
        {
            "numero": 1,
            "document": "conditions_iit.pdf",
            "page": 7,
            "etablissement": "IIT",
            "programme": "Licence en informatique",
            "score": 0.91,
            "extrait": "Seuil minimal de moyenne : 12/20.",
        }
    ]
    assert body["sources"] == expected_sources

    assert len(rag_http_calls) == 1
    assert rag_http_calls[0]["url"] == "https://rag.example.test/api/rag/search"
    assert rag_http_calls[0]["json"] == {
        "question": "Quel est le seuil de moyenne ?",
        "top_k": settings.rag_top_k,
        "min_score": settings.rag_min_score,
        "etablissement": "IIT",
    }
    assert rag_http_calls[0]["timeout"] == settings.rag_timeout_seconds
    assert len(llm_calls) == 2

    conversation_id = uuid.UUID(body["conversation_id"])
    with sqlite_sessions() as db:
        assistant_messages = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        ).all()

    assert len(assistant_messages) == 1
    assistant_message = assistant_messages[0]
    assert assistant_message.content == expected_answer
    assert assistant_message.metadata_["sources"] == expected_sources
    assert assistant_message.metadata_["rag_used"] is True
    assert assistant_message.metadata_["clarification_questions"] == []
    assert assistant_message.metadata_["degraded"] is False


def test_multiple_rag_tool_calls_dedupe_citations_and_reset_numbers_next_turn(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis, sqlite_sessions)
    guest_session = create_guest_session(client)

    rate_counts = {}

    def increment(key):
        rate_counts[key] = rate_counts.get(key, 0) + 1
        return rate_counts[key]

    monkeypatch.setattr(fake_redis, "incr", increment, raising=False)
    monkeypatch.setattr(settings, "rag_service_url", "https://rag.example.test/api/")

    passage_a = {
        "document": "admissions_iit.pdf",
        "page": 2,
        "etablissement": "IIT",
        "programme": "Data Analytics",
        "score": 0.94,
        "contenu": "Passage A: admission sur dossier.",
        "document_id": 101,
        "chunk_id": 1001,
    }
    passage_b = {
        "document": "admissions_iit.pdf",
        "page": 3,
        "etablissement": "IIT",
        "programme": "Data Analytics",
        "score": 0.89,
        "contenu": "Passage B: moyenne minimale de 12/20.",
        "document_id": 101,
        "chunk_id": 1002,
    }
    duplicate_b = {
        **passage_b,
        "score": 0.99,
        "contenu": "Duplicate B text from the later search.",
    }
    passage_c = {
        "document": "tarifs_isb.pdf",
        "page": 8,
        "etablissement": "ISB",
        "programme": "Business Administration",
        "score": 0.84,
        "contenu": "Passage C: frais annuels publiés.",
        "document_id": 202,
        "chunk_id": 2001,
    }
    passage_d = {
        "document": "inscription_iit.pdf",
        "page": 11,
        "etablissement": "IIT",
        "programme": "Data Analytics",
        "score": 0.92,
        "contenu": "Passage D: calendrier des inscriptions.",
        "document_id": 303,
        "chunk_id": 3001,
    }
    rag_responses = [
        {"passages": [passage_a, passage_b]},
        {"passages": [duplicate_b, passage_c]},
        {"passages": [passage_d]},
    ]
    rag_http_calls = []

    def mock_rag_post(url, *, json, timeout):
        rag_http_calls.append(
            {"url": url, "json": json, "timeout": timeout}
        )
        payload = rag_responses.pop(0)
        return httpx.Response(
            200,
            json=payload,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(rag_client.httpx, "post", mock_rag_post)

    def fail_if_local_search_runs(*args, **kwargs):
        raise AssertionError("valid RAG results should bypass local document search")

    monkeypatch.setattr(
        tools_formations,
        "rechercher_passages",
        fail_if_local_search_runs,
    )

    first_answer = "Les conditions et frais figurent dans [1], [2] et [3]."
    second_answer = "Le calendrier complémentaire figure dans [1]."
    llm_calls = []

    first_tool_requests = [
        {
            "function": {
                "name": "rechercher_documents",
                "arguments": {"question": "Conditions d'admission IIT"},
            }
        },
        {
            "function": {
                "name": "rechercher_documents",
                "arguments": {"question": "Frais ISB"},
            }
        },
    ]
    second_turn_tool_request = {
        "function": {
            "name": "rechercher_documents",
            "arguments": {"question": "Calendrier inscriptions IIT"},
        }
    }

    def tool_results(messages):
        result_messages = [message for message in messages if message["role"] == "tool"]
        assert all(message["tool_name"] == "rechercher_documents" for message in result_messages)
        return [json.loads(message["content"]) for message in result_messages]

    def mock_llm_chat(messages, tools=None):
        llm_calls.append({"messages": messages, "tools": tools})
        call_number = len(llm_calls)

        if call_number == 1:
            assert tools is not None
            assert "rechercher_documents" in {
                item["function"]["name"] for item in tools
            }
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": first_tool_requests,
            }

        if call_number == 2:
            assert tools is None
            results = tool_results(messages)
            assert len(results) == 2
            assert results[0]["resultat"] == {
                "statut": "ok",
                "passages": [
                    {
                        "numero": 1,
                        "source": "admissions_iit.pdf",
                        "page": 2,
                        "etablissement": "IIT",
                        "programme": "Data Analytics",
                        "contenu": "Passage A: admission sur dossier.",
                    },
                    {
                        "numero": 2,
                        "source": "admissions_iit.pdf",
                        "page": 3,
                        "etablissement": "IIT",
                        "programme": "Data Analytics",
                        "contenu": "Passage B: moyenne minimale de 12/20.",
                    },
                ],
            }
            assert results[1]["resultat"] == {
                "statut": "ok",
                "passages": [
                    {
                        "numero": 2,
                        "source": "admissions_iit.pdf",
                        "page": 3,
                        "etablissement": "IIT",
                        "programme": "Data Analytics",
                        "contenu": "Passage B: moyenne minimale de 12/20.",
                    },
                    {
                        "numero": 3,
                        "source": "tarifs_isb.pdf",
                        "page": 8,
                        "etablissement": "ISB",
                        "programme": "Business Administration",
                        "contenu": "Passage C: frais annuels publiés.",
                    },
                ],
            }
            return {"role": "assistant", "content": first_answer}

        if call_number == 3:
            assert tools is not None
            assert "rechercher_documents" in {
                item["function"]["name"] for item in tools
            }
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [second_turn_tool_request],
            }

        if call_number == 4:
            assert tools is None
            results = tool_results(messages)
            assert len(results) == 1
            assert results[0]["resultat"] == {
                "statut": "ok",
                "passages": [
                    {
                        "numero": 1,
                        "source": "inscription_iit.pdf",
                        "page": 11,
                        "etablissement": "IIT",
                        "programme": "Data Analytics",
                        "contenu": "Passage D: calendrier des inscriptions.",
                    }
                ],
            }
            return {"role": "assistant", "content": second_answer}

        raise AssertionError(f"unexpected LLM call number: {call_number}")

    monkeypatch.setattr(orchestrator.llm_client, "chat", mock_llm_chat)

    first_response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Quelles sont les conditions et les frais ?"},
    )

    assert first_response.status_code == 200, first_response.text
    first_body = first_response.json()
    assert first_body["answer"] == first_answer
    assert first_body["rag_used"] is True
    assert first_body["conversation_id"]
    expected_first_sources = [
        {
            "numero": 1,
            "document": "admissions_iit.pdf",
            "page": 2,
            "etablissement": "IIT",
            "programme": "Data Analytics",
            "score": 0.94,
            "extrait": "Passage A: admission sur dossier.",
        },
        {
            "numero": 2,
            "document": "admissions_iit.pdf",
            "page": 3,
            "etablissement": "IIT",
            "programme": "Data Analytics",
            "score": 0.89,
            "extrait": "Passage B: moyenne minimale de 12/20.",
        },
        {
            "numero": 3,
            "document": "tarifs_isb.pdf",
            "page": 8,
            "etablissement": "ISB",
            "programme": "Business Administration",
            "score": 0.84,
            "extrait": "Passage C: frais annuels publiés.",
        },
    ]
    assert first_body["sources"] == expected_first_sources

    conversation_id = uuid.UUID(first_body["conversation_id"])
    with sqlite_sessions() as db:
        first_assistants = db.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
            .order_by(Message.id.asc())
        ).all()
    assert len(first_assistants) == 1
    first_message_metadata = deepcopy(first_assistants[0].metadata_)
    assert first_assistants[0].content == first_answer
    assert first_message_metadata["sources"] == expected_first_sources
    assert first_message_metadata["rag_used"] is True

    second_response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Et le calendrier des inscriptions ?"},
    )

    assert second_response.status_code == 200, second_response.text
    second_body = second_response.json()
    assert second_body["conversation_id"] == first_body["conversation_id"]
    assert second_body["answer"] == second_answer
    assert second_body["rag_used"] is True
    expected_second_sources = [
        {
            "numero": 1,
            "document": "inscription_iit.pdf",
            "page": 11,
            "etablissement": "IIT",
            "programme": "Data Analytics",
            "score": 0.92,
            "extrait": "Passage D: calendrier des inscriptions.",
        }
    ]
    assert second_body["sources"] == expected_second_sources
    assert not any(
        document in json.dumps(second_body)
        for document in ("admissions_iit.pdf", "tarifs_isb.pdf")
    )

    with sqlite_sessions() as db:
        assistant_messages = db.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
            .order_by(Message.id.asc())
        ).all()

    assert len(assistant_messages) == 2
    first_persisted, second_persisted = assistant_messages
    assert first_persisted.content == first_answer
    assert first_persisted.metadata_ == first_message_metadata
    assert first_persisted.metadata_["sources"] == expected_first_sources
    assert second_persisted.content == second_answer
    assert second_persisted.metadata_["sources"] == expected_second_sources
    assert second_persisted.metadata_["rag_used"] is True
    assert not any(
        source["document"] in {"admissions_iit.pdf", "tarifs_isb.pdf"}
        for source in second_persisted.metadata_["sources"]
    )

    assert len(rag_http_calls) == 3
    assert [call["json"]["question"] for call in rag_http_calls] == [
        "Conditions d'admission IIT",
        "Frais ISB",
        "Calendrier inscriptions IIT",
    ]
    assert len(llm_calls) == 4
    assert rag_responses == []


def _run_chat_with_local_document_fallback(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
    *,
    rag_service_url,
    rag_payload=None,
):
    client = epic23_app(fake_redis, sqlite_sessions)
    guest_session = create_guest_session(client)

    rate_counts = {}

    def increment(key):
        rate_counts[key] = rate_counts.get(key, 0) + 1
        return rate_counts[key]

    monkeypatch.setattr(fake_redis, "incr", increment, raising=False)
    monkeypatch.setattr(settings, "rag_service_url", rag_service_url)

    rag_http_calls = []

    def mock_rag_post(url, *, json, timeout):
        rag_http_calls.append({"url": url, "json": json, "timeout": timeout})
        return httpx.Response(
            200,
            json=rag_payload,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(rag_client.httpx, "post", mock_rag_post)

    local_passage = {
        "titre_document": "local_admissions_iit.pdf",
        "page": 4,
        "etablissement": "IIT",
        "programme": "Licence en informatique",
        "score": 0.87,
        "contenu": "Le dossier comprend les relevés de notes du candidat.",
    }
    local_search_calls = []

    def mock_local_search(db, question, *, top_k, etablissement=None):
        local_search_calls.append(
            {
                "db": db,
                "question": question,
                "top_k": top_k,
                "etablissement": etablissement,
            }
        )
        return [local_passage]

    monkeypatch.setattr(
        tools_formations,
        "rechercher_passages",
        mock_local_search,
    )

    expected_answer = "Le dossier comprend les relevés de notes [1]."
    expected_tool_result = {
        "statut": "ok",
        "passages": [
            {
                "numero": 1,
                "source": "local_admissions_iit.pdf",
                "page": 4,
                "etablissement": "IIT",
                "programme": "Licence en informatique",
                "contenu": "Le dossier comprend les relevés de notes du candidat.",
            }
        ],
    }
    expected_sources = [
        {
            "numero": 1,
            "document": "local_admissions_iit.pdf",
            "page": 4,
            "etablissement": "IIT",
            "programme": "Licence en informatique",
            "score": 0.87,
            "extrait": "Le dossier comprend les relevés de notes du candidat.",
        }
    ]
    llm_calls = []

    def mock_llm_chat(messages, tools=None):
        llm_calls.append({"messages": messages, "tools": tools})
        if len(llm_calls) == 1:
            assert tools is not None
            assert "rechercher_documents" in {
                item["function"]["name"] for item in tools
            }
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "rechercher_documents",
                            "arguments": {
                                "question": "Quels documents faut-il fournir ?",
                                "etablissement": "IIT",
                            },
                        }
                    }
                ],
            }

        assert len(llm_calls) == 2
        assert tools is None
        tool_messages = [message for message in messages if message["role"] == "tool"]
        assert len(tool_messages) == 1
        assert tool_messages[0]["tool_name"] == "rechercher_documents"
        tool_payload = json.loads(tool_messages[0]["content"])
        assert tool_payload["resultat"] == expected_tool_result
        return {"role": "assistant", "content": expected_answer}

    monkeypatch.setattr(orchestrator.llm_client, "chat", mock_llm_chat)

    response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Quelles sont les conditions d'admission ?"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == expected_answer
    assert body["sources"] == expected_sources
    assert body["rag_used"] is True
    assert body["degraded"] is False
    assert len(llm_calls) == 2
    assert len(local_search_calls) == 1
    assert local_search_calls[0]["question"] == "Quels documents faut-il fournir ?"
    assert local_search_calls[0]["top_k"] == tools_formations.TOP_K_PASSAGES
    assert local_search_calls[0]["etablissement"] == "IIT"
    assert local_search_calls[0]["db"] is not None

    conversation_id = uuid.UUID(body["conversation_id"])
    with sqlite_sessions() as db:
        assistant_messages = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        ).all()

    assert len(assistant_messages) == 1
    assistant_message = assistant_messages[0]
    assert assistant_message.content == expected_answer
    assert assistant_message.metadata_["sources"] == expected_sources
    assert assistant_message.metadata_["rag_used"] is True
    assert assistant_message.metadata_["degraded"] is False

    return {"rag_http_calls": rag_http_calls, "local_search_calls": local_search_calls}


def test_chat_falls_back_to_local_search_when_rag_disabled(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    result = _run_chat_with_local_document_fallback(
        epic23_app,
        fake_redis,
        sqlite_sessions,
        monkeypatch,
        rag_service_url="",
    )

    assert result["rag_http_calls"] == []
    assert len(result["local_search_calls"]) == 1


def test_chat_falls_back_to_local_search_after_empty_rag_response(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    result = _run_chat_with_local_document_fallback(
        epic23_app,
        fake_redis,
        sqlite_sessions,
        monkeypatch,
        rag_service_url="https://rag.example.test/api/",
        rag_payload={"passages": []},
    )

    assert len(result["rag_http_calls"]) == 1
    assert result["rag_http_calls"][0]["url"] == (
        "https://rag.example.test/api/rag/search"
    )
    assert len(result["local_search_calls"]) == 1


def test_chat_falls_back_to_local_search_after_invalid_rag_response(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    result = _run_chat_with_local_document_fallback(
        epic23_app,
        fake_redis,
        sqlite_sessions,
        monkeypatch,
        rag_service_url="https://rag.example.test/api/",
        rag_payload={
            "passages": [
                {
                    "document": "malformed_remote.pdf",
                    "page": 9,
                    "etablissement": "IIT",
                    "programme": "Licence en informatique",
                    "score": "not-a-number",
                    "contenu": "This passage has an invalid score.",
                }
            ]
        },
    )

    assert len(result["rag_http_calls"]) == 1
    assert len(result["local_search_calls"]) == 1


def test_rag_citations_survive_guest_claim_and_history_enforces_ownership(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis, sqlite_sessions)
    guest_session = create_guest_session(client)

    rate_counts = {}

    def increment(key):
        rate_counts[key] = rate_counts.get(key, 0) + 1
        return rate_counts[key]

    monkeypatch.setattr(fake_redis, "incr", increment, raising=False)
    monkeypatch.setattr(settings, "rag_service_url", "https://rag.example.test/api/")

    rag_http_calls = []

    def mock_rag_post(url, *, json, timeout):
        rag_http_calls.append({"url": url, "json": json, "timeout": timeout})
        return httpx.Response(
            200,
            json={
                "passages": [
                    {
                        "document": "admissions_iit.pdf",
                        "page": 6,
                        "etablissement": "IIT",
                        "programme": "Licence en informatique",
                        "score": 0.93,
                        "contenu": "Le dossier exige les relevés de notes du candidat.",
                        "document_id": 410,
                        "chunk_id": 6401,
                    }
                ]
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(rag_client.httpx, "post", mock_rag_post)

    expected_answer = "Le dossier exige les relevés de notes du candidat [1]."
    expected_sources = [
        {
            "numero": 1,
            "document": "admissions_iit.pdf",
            "page": 6,
            "etablissement": "IIT",
            "programme": "Licence en informatique",
            "score": 0.93,
            "extrait": "Le dossier exige les relevés de notes du candidat.",
        }
    ]
    llm_calls = []

    def mock_llm_chat(messages, tools=None):
        llm_calls.append({"messages": messages, "tools": tools})
        if len(llm_calls) == 1:
            assert tools is not None
            assert "rechercher_documents" in {
                item["function"]["name"] for item in tools
            }
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "rechercher_documents",
                            "arguments": {
                                "question": "Quelles pièces sont exigées pour l'admission ?",
                                "etablissement": "IIT",
                            },
                        }
                    }
                ],
            }

        assert len(llm_calls) == 2
        assert tools is None
        tool_messages = [message for message in messages if message["role"] == "tool"]
        assert len(tool_messages) == 1
        assert tool_messages[0]["tool_name"] == "rechercher_documents"
        tool_payload = json.loads(tool_messages[0]["content"])
        assert tool_payload["resultat"] == {
            "statut": "ok",
            "passages": [
                {
                    "numero": 1,
                    "source": "admissions_iit.pdf",
                    "page": 6,
                    "etablissement": "IIT",
                    "programme": "Licence en informatique",
                    "contenu": "Le dossier exige les relevés de notes du candidat.",
                }
            ],
        }
        return {"role": "assistant", "content": expected_answer}

    monkeypatch.setattr(orchestrator.llm_client, "chat", mock_llm_chat)

    response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Quelles sont les pièces d'admission ?"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == expected_answer
    assert body["sources"] == expected_sources
    assert body["rag_used"] is True
    assert len(llm_calls) == 2
    assert len(rag_http_calls) == 1
    assert rag_http_calls[0]["url"] == "https://rag.example.test/api/rag/search"
    assert rag_http_calls[0]["json"]["question"] == (
        "Quelles pièces sont exigées pour l'admission ?"
    )

    conversation_id = uuid.UUID(body["conversation_id"])
    with sqlite_sessions() as db:
        assistant_before_claim = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        ).one()
        expected_metadata = deepcopy(assistant_before_claim.metadata_)
        assert assistant_before_claim.content == expected_answer
        assert expected_metadata == {
            "sources": expected_sources,
            "clarification_questions": [],
            "degraded": False,
            "rag_used": True,
        }

    owner_email = "rag-claim-owner@example.com"
    register_candidate(client, owner_email)
    owner_token = login_candidate(client, owner_email)["access_token"]
    claim_response = client.post(
        f"/api/chat/sessions/{guest_session['guest_session_id']}/claim",
        headers=jwt_headers(owner_token),
        json={"guest_token": guest_session["guest_token"], "consent": True},
    )

    assert claim_response.status_code == 200, claim_response.text
    assert claim_response.json()["status"] == "claimed"
    assert str(conversation_id) in claim_response.json()["conversation_ids"]

    owner_history = client.get(
        f"/api/conversations/{conversation_id}",
        headers=jwt_headers(owner_token),
    )
    assert owner_history.status_code == 200, owner_history.text
    assistant_history = [
        message
        for message in owner_history.json()["messages"]
        if message["role"] == "assistant"
    ]
    assert len(assistant_history) == 1
    assert assistant_history[0]["content"] == expected_answer
    assert assistant_history[0]["sources"] == expected_sources
    assert assistant_history[0]["clarification_questions"] == []
    assert assistant_history[0]["degraded"] is False

    other_email = "rag-claim-other@example.com"
    register_candidate(client, other_email)
    other_token = login_candidate(client, other_email)["access_token"]
    other_history = client.get(
        f"/api/conversations/{conversation_id}",
        headers=jwt_headers(other_token),
    )
    assert other_history.status_code == 404

    with sqlite_sessions() as db:
        assistant_after_claim = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        ).one()
        assert assistant_after_claim.content == expected_answer
        assert assistant_after_claim.metadata_ == expected_metadata


def test_chat_handles_local_search_failure_after_rag_fallback(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis, sqlite_sessions)
    guest_session = create_guest_session(client)

    rate_counts = {}

    def increment(key):
        rate_counts[key] = rate_counts.get(key, 0) + 1
        return rate_counts[key]

    monkeypatch.setattr(fake_redis, "incr", increment, raising=False)
    monkeypatch.setattr(settings, "rag_service_url", "https://rag.example.test/api/")

    rag_http_calls = []

    def mock_rag_post(url, *, json, timeout):
        rag_http_calls.append({"url": url, "json": json, "timeout": timeout})
        return httpx.Response(
            200,
            json={"passages": []},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(rag_client.httpx, "post", mock_rag_post)

    local_search_calls = []

    def fail_local_search(db, question, *, top_k, etablissement=None):
        local_search_calls.append(
            {
                "db": db,
                "question": question,
                "top_k": top_k,
                "etablissement": etablissement,
            }
        )
        raise RuntimeError("local embedding service unavailable")

    # Inject the local-search failure handled by the real formation tool.
    monkeypatch.setattr(
        tools_formations,
        "rechercher_passages",
        fail_local_search,
    )

    expected_answer = "Je ne peux pas confirmer les pièces requises à partir des documents disponibles."
    llm_calls = []

    def mock_llm_chat(messages, tools=None):
        llm_calls.append({"messages": messages, "tools": tools})
        if len(llm_calls) == 1:
            assert tools is not None
            assert "rechercher_documents" in {
                item["function"]["name"] for item in tools
            }
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "rechercher_documents",
                            "arguments": {
                                "question": "Quelles pièces sont requises ?",
                                "etablissement": "IIT",
                            },
                        }
                    }
                ],
            }

        assert len(llm_calls) == 2
        assert tools is None
        tool_messages = [message for message in messages if message["role"] == "tool"]
        assert len(tool_messages) == 1
        assert tool_messages[0]["tool_name"] == "rechercher_documents"
        tool_payload = json.loads(tool_messages[0]["content"])
        assert tool_payload["resultat"] == {
            "statut": "non_disponible",
            "raison": "recherche documentaire indisponible",
        }
        return {"role": "assistant", "content": expected_answer}

    monkeypatch.setattr(orchestrator.llm_client, "chat", mock_llm_chat)

    response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Quelles pièces sont requises pour l'admission ?"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == expected_answer
    assert body["sources"] == []
    assert body["rag_used"] is False
    assert body["degraded"] is False
    assert body["clarification_questions"] == []
    assert body["needs_clarification"] is False
    assert len(llm_calls) == 2
    assert len(rag_http_calls) == 1
    assert rag_http_calls[0]["url"] == "https://rag.example.test/api/rag/search"
    assert len(local_search_calls) == 1
    assert local_search_calls[0]["db"] is not None
    assert local_search_calls[0]["question"] == "Quelles pièces sont requises ?"
    assert local_search_calls[0]["top_k"] == tools_formations.TOP_K_PASSAGES
    assert local_search_calls[0]["etablissement"] == "IIT"

    conversation_id = uuid.UUID(body["conversation_id"])
    with sqlite_sessions() as db:
        assistant_message = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        ).one()

    expected_metadata = {
        "sources": [],
        "clarification_questions": [],
        "degraded": False,
        "rag_used": False,
    }
    assert assistant_message.content == expected_answer
    assert assistant_message.metadata_ == expected_metadata


def test_admin_disabled_document_search_prevents_rag_call_through_chat_api(
    epic23_app,
    fake_redis,
    sqlite_sessions,
    monkeypatch,
):
    client = epic23_app(fake_redis, sqlite_sessions)

    rate_counts = {}

    def increment(key):
        rate_counts[key] = rate_counts.get(key, 0) + 1
        return rate_counts[key]

    monkeypatch.setattr(fake_redis, "incr", increment, raising=False)
    monkeypatch.setattr(settings, "rag_service_url", "https://rag.example.test/api/")

    admin_email = "rag-tool-admin@example.com"
    admin = register_candidate(client, admin_email)
    set_user_role(sqlite_sessions, admin["user_id"], "admin")
    admin_token = login_candidate(client, admin_email)["access_token"]
    admin_headers = jwt_headers(admin_token)

    disabled_tool = client.put(
        "/api/admin/agent-tools/rechercher_documents",
        headers=admin_headers,
        json={
            "enabled": False,
            "roles": ["visiteur", "candidate"],
            "max_calls_per_hour": 10,
        },
    )
    assert disabled_tool.status_code == 200, disabled_tool.text
    assert disabled_tool.json()["name"] == "rechercher_documents"
    assert disabled_tool.json()["enabled"] is False
    assert disabled_tool.json()["roles"] == ["visiteur", "candidate"]

    configured_tools = {
        tool["name"]: tool
        for tool in client.get(
            "/api/admin/agent-tools",
            headers=admin_headers,
        ).json()
    }
    assert configured_tools["rechercher_documents"]["enabled"] is False
    assert configured_tools["lister_programmes"]["enabled"] is True
    assert configured_tools["detail_formation"]["enabled"] is True

    candidate_email = "rag-tool-candidate@example.com"
    register_candidate(client, candidate_email)
    candidate_token = login_candidate(client, candidate_email)["access_token"]
    guest_session = create_guest_session(client)

    rag_http_calls = []

    def mock_rag_post(url, *, json, timeout):
        rag_http_calls.append({"url": url, "json": json, "timeout": timeout})
        return httpx.Response(
            200,
            json={"passages": []},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(rag_client.httpx, "post", mock_rag_post)

    llm_calls = []
    expected_answer = "Je peux répondre sans rechercher les documents désactivés."

    def mock_llm_chat(messages, tools=None):
        llm_calls.append({"messages": messages, "tools": tools})
        call_number = len(llm_calls)

        if call_number == 1:
            assert tools is not None
            offered_names = {item["function"]["name"] for item in tools}
            assert "rechercher_documents" not in offered_names
            assert "lister_programmes" in offered_names
            return {"role": "assistant", "content": "Bonjour."}

        if call_number == 2:
            assert tools is not None
            offered_names = {item["function"]["name"] for item in tools}
            assert "rechercher_documents" not in offered_names
            assert "lister_programmes" in offered_names
            # Simulate a stale model request so the real execution guard is tested.
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "rechercher_documents",
                            "arguments": {
                                "question": "Quelles sont les conditions d'admission ?"
                            },
                        }
                    }
                ],
            }

        assert call_number == 3
        assert tools is None
        tool_messages = [message for message in messages if message["role"] == "tool"]
        assert len(tool_messages) == 1
        assert tool_messages[0]["tool_name"] == "rechercher_documents"
        tool_payload = json.loads(tool_messages[0]["content"])
        assert tool_payload["resultat"]["statut"] == "outil_desactive"
        return {"role": "assistant", "content": expected_answer}

    monkeypatch.setattr(orchestrator.llm_client, "chat", mock_llm_chat)

    first_response = client.post(
        "/api/chat",
        headers=guest_headers(guest_session),
        json={"message": "Bonjour"},
    )
    assert first_response.status_code == 200, first_response.text
    assert first_response.json()["answer"] == "Bonjour."

    claim_response = client.post(
        f"/api/chat/sessions/{guest_session['guest_session_id']}/claim",
        headers=jwt_headers(candidate_token),
        json={"guest_token": guest_session["guest_token"], "consent": True},
    )
    assert claim_response.status_code == 200, claim_response.text

    candidate_response = client.post(
        "/api/chat",
        headers={
            **guest_headers(guest_session),
            **jwt_headers(candidate_token),
        },
        json={"message": "Quelles sont les conditions d'admission ?"},
    )

    assert candidate_response.status_code == 200, candidate_response.text
    body = candidate_response.json()
    assert body["answer"] == expected_answer
    assert body["sources"] == []
    assert body["rag_used"] is False
    assert body["degraded"] is False
    assert len(llm_calls) == 3
    assert rag_http_calls == []
