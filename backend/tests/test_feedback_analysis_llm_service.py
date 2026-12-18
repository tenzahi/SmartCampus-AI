"""Tests unitaires du parsing/récupération JSON du service LLM FB-02.

Aucun appel réel à Ollama : `chat` est systématiquement faussé (monkeypatch).
Scénarios couverts : JSON valide, malformé récupérable, tronqué (jamais accepté),
irrécupérable, retry réussi, retry épuisé, LLMUnavailable non réessayé.
"""

import json
from datetime import datetime, timezone

import pytest

from app.schemas.feedback_analysis import PreparedContextMessage, PreparedFeedbackItem
from app.services.feedback_analysis_llm_service import (
    analyze_feedback_batch,
    build_analysis_messages,
    recover_json_object,
)
from app.services.llm_client import LLMUnavailableError


def _item(fid=1):
    return PreparedFeedbackItem(
        feedback_id=fid,
        message_id=10 + fid,
        conversation_id="11111111-1111-1111-1111-111111111111",
        feedback_user_id=99,
        reason_code="incorrect",
        candidate_comment="Commentaire",
        assistant_message="Réponse assistant",
        conversation_context=[PreparedContextMessage(role="user", content="Question")],
        source_feedback_updated_at=datetime.now(timezone.utc),
        source_content_hash="a" * 64,
    )


def _valid_content(*fids):
    items = [
        {
            "feedback_id": fid,
            "category": "incorrect_information",
            "problem_summary": "Résumé du problème",
            "improvement_suggestion": "Piste d'amélioration",
        }
        for fid in fids
    ]
    return json.dumps(
        {
            "items": items,
            "global_summary": "Global",
            "global_recommendations": ["Rec"],
            "recurring_problems": [
                {
                    "category": "incorrect_information",
                    "count": len(items),
                    "summary": "R",
                    "recommended_action": "A",
                }
            ],
        },
        ensure_ascii=False,
    )


def _unknown_id_content(fid=999):
    return json.dumps(
        {
            "items": [
                {
                    "feedback_id": fid,
                    "category": "other",
                    "problem_summary": "R",
                    "improvement_suggestion": "S",
                }
            ],
            "global_summary": "Global",
            "global_recommendations": [],
            "recurring_problems": [],
        },
        ensure_ascii=False,
    )


def _fake_chat(monkeypatch, outcomes):
    """Fausse `chat` qui compte les appels et sert `outcomes` (exception ou dict).

    Accepte `num_predict` (keyword-only) pour compatibilité avec l'appel réel
    `chat(messages, tools=None, num_predict=ANALYSIS_NUM_PREDICT)`.
    """
    state = {"calls": 0, "num_predicts": []}

    def fake_chat(messages, tools=None, *, num_predict=None):
        state["calls"] += 1
        state["num_predicts"].append(num_predict)
        idx = min(state["calls"] - 1, len(outcomes) - 1)
        outcome = outcomes[idx]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr("app.services.feedback_analysis_llm_service.chat", fake_chat)
    return state


# --- build_analysis_messages (inchangé, régression) -------------------------


def test_build_analysis_messages_contains_json_payload():
    msgs = build_analysis_messages([_item(1)])
    assert msgs[0]["role"] == "system"
    assert "JSON" in msgs[0]["content"]
    assert msgs[1]["role"] == "user"
    assert '"feedback_id":1' in msgs[1]["content"]
    assert '"conversation_context"' in msgs[1]["content"]


# --- T1 : JSON valide -------------------------------------------------------


def test_analyze_feedback_batch_parses_valid_json(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": _valid_content(1)}])
    res = analyze_feedback_batch([_item(1)])
    assert res.items[0].feedback_id == 1
    assert res.items[0].category == "incorrect_information"
    assert res.global_summary == "Global"
    assert state["calls"] == 1


# --- T2 : JSON malformé mais récupérable ------------------------------------


def test_recover_json_object_extracts_complete_object_with_trailing_junk():
    text = '{"items":[],"global_summary":"ok"} remarque {"parasite": }'
    assert recover_json_object(text) == {"items": [], "global_summary": "ok"}


def test_recover_json_object_strips_code_fences():
    text = "```json\n" + json.dumps({"items": [], "global_summary": "ok"}) + "\n```"
    assert recover_json_object(text)["global_summary"] == "ok"


def test_analyze_feedback_batch_recovers_trailing_junk(monkeypatch):
    junk = _valid_content(1) + '  remarque de clôture {"parasite": }'
    state = _fake_chat(monkeypatch, [{"content": junk}])
    res = analyze_feedback_batch([_item(1)])
    assert res.items[0].feedback_id == 1
    assert state["calls"] == 1


def test_analyze_feedback_batch_recovers_code_fenced_json(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": "```json\n" + _valid_content(1) + "\n```"}])
    res = analyze_feedback_batch([_item(1)])
    assert res.items[0].feedback_id == 1
    assert state["calls"] == 1


def test_recover_json_object_repairs_missing_comma():
    text = (
        '{"items":['
        '{"feedback_id":1,"category":"other","problem_summary":"a","improvement_suggestion":"b"}'
        '{"feedback_id":2,"category":"other","problem_summary":"c","improvement_suggestion":"d"}'
        '],"global_summary":"g"}'
    )
    d = recover_json_object(text)
    assert [i["feedback_id"] for i in d["items"]] == [1, 2]


def test_recover_comma_repair_is_bounded_at_two_insertions():
    # 4 objets sans virgule exigent 3 insertions : au-delà de la borne → rejet.
    objs = "".join('{"feedback_id":1}' for _ in range(4))
    text = '{"items":[' + objs + '],"global_summary":"g"}'
    with pytest.raises(ValueError):
        recover_json_object(text)


def test_analyze_feedback_batch_recovers_missing_comma(monkeypatch):
    text = (
        '{"items":['
        '{"feedback_id":1,"category":"other","problem_summary":"a","improvement_suggestion":"b"}'
        '{"feedback_id":2,"category":"other","problem_summary":"c","improvement_suggestion":"d"}'
        '],"global_summary":"g","global_recommendations":[],"recurring_problems":[]}'
    )
    state = _fake_chat(monkeypatch, [{"content": text}])
    res = analyze_feedback_batch([_item(1), _item(2)])
    assert sorted(i.feedback_id for i in res.items) == [1, 2]
    assert state["calls"] == 1


# --- T2c/T3 : JSON tronqué — JAMAIS accepté comme complet --------------------


def test_recover_json_object_rejects_truncated_even_if_closable():
    # Tronquée (sortie coupée par num_predict) : refermer la chaîne/les crochets
    # produirait un JSON syntaxiquement valide — ce qui doit rester refusé.
    truncated = '{"items":[],"global_summary":"abc'
    json.loads(truncated + '"}')  # preuve que le refermement serait syntaxiquement valide
    with pytest.raises(ValueError, match="tronqu"):
        recover_json_object(truncated)


def test_analyze_batch_truncated_response_never_accepted(monkeypatch):
    truncated = (
        '{"items":[{"feedback_id":1,"category":"other",'
        '"problem_summary":"x","improvement_suggestion":"y"}],'
        '"global_summary":"abc'
    )
    state = _fake_chat(monkeypatch, [{"content": truncated}])
    with pytest.raises(ValueError, match="tronqu"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2  # le retry ne réinvente pas : même rejet


def test_analyze_batch_truncated_mid_item_never_accepted(monkeypatch):
    truncated = '{"items":[{"feedback_id":1,"category":"other","problem_summar'
    state = _fake_chat(monkeypatch, [{"content": truncated}])
    with pytest.raises(ValueError, match="tronqu"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


# --- T3 : JSON irrécupérable --------------------------------------------------


def test_analyze_batch_rejects_invalid_json(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": "not json"}])
    with pytest.raises(ValueError):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


def test_analyze_batch_rejects_schema_nonconformant_json(monkeypatch):
    # JSON valide mais schéma non respecté (items absents) : jamais accepté.
    state = _fake_chat(monkeypatch, [{"content": '{"global_summary":"ok"}'}])
    with pytest.raises(ValueError):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


def test_analyze_batch_rejects_unknown_feedback_id(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": _unknown_id_content(999)}])
    with pytest.raises(ValueError, match="inconnus"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


# --- T4 : réponse incomplète --------------------------------------------------


def test_analyze_batch_rejects_missing_content(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": None}])
    with pytest.raises(ValueError, match="contenu manquant"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


def test_analyze_batch_rejects_empty_content(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": ""}])
    with pytest.raises(ValueError, match="vide"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


def test_analyze_batch_rejects_non_dict_response(monkeypatch):
    state = _fake_chat(monkeypatch, ["unexpected-string-response"])
    with pytest.raises(ValueError, match="contenu manquant"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2


# --- T5/T6 : retry ------------------------------------------------------------


def test_analyze_batch_retry_succeeds_on_second_call(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": "not json"}, {"content": _valid_content(1)}])
    res = analyze_feedback_batch([_item(1)])
    assert res.items[0].feedback_id == 1
    assert state["calls"] == 2  # au plus un retry


def test_analyze_batch_retry_exhausted(monkeypatch):
    state = _fake_chat(monkeypatch, [{"content": "garbage"}, {"content": "still garbage"}])
    with pytest.raises(ValueError, match="retry"):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 2  # jamais 3 appels


# --- T7 : LLMUnavailableError — jamais réessayé -------------------------------


def test_analyze_batch_propagates_ollama_unavailable_without_retry(monkeypatch):
    state = _fake_chat(monkeypatch, [LLMUnavailableError("down")])
    with pytest.raises(LLMUnavailableError):
        analyze_feedback_batch([_item(1)])
    assert state["calls"] == 1


# --- Plan D : tests ciblés ----------------------------------------------------


def test_plan_d_batch_size_capped_at_two():
    """MAX_ITEMS_PER_BATCH == 2 (Plan D : batch 3→2)."""
    from app.services.feedback_analysis_llm_service import MAX_ITEMS_PER_BATCH, PROMPT_VERSION

    assert MAX_ITEMS_PER_BATCH == 2
    assert PROMPT_VERSION == "fb02-v2"


def test_plan_d_batch_rejects_three_items(monkeypatch):
    """Lot de 3 items → ValueError 'Lot trop grand', aucun appel LLM."""
    state = _fake_chat(monkeypatch, [{"content": "ignored"}])
    with pytest.raises(ValueError, match="Lot trop grand"):
        analyze_feedback_batch([_item(1), _item(2), _item(3)])
    assert state["calls"] == 0


def test_plan_d_batch_passes_analysis_num_predict(monkeypatch):
    """L'appel à `chat` transmet `num_predict=1024` (ANALYSIS_NUM_PREDICT)."""
    from app.services.feedback_analysis_llm_service import ANALYSIS_NUM_PREDICT

    state = _fake_chat(monkeypatch, [{"content": _valid_content(1)}])
    analyze_feedback_batch([_item(1)])
    assert state["calls"] == 1
    assert state["num_predicts"][0] == ANALYSIS_NUM_PREDICT == 1024


def test_plan_d_schema_accepts_response_without_global_keys(monkeypatch):
    """Réponse sans champs globaux → acceptée (champs optionnels)."""
    content = json.dumps(
        {
            "items": [
                {
                    "feedback_id": 1,
                    "category": "other",
                    "problem_summary": "Résumé",
                    "improvement_suggestion": "Suggestion",
                }
            ]
        },
        ensure_ascii=False,
    )
    state = _fake_chat(monkeypatch, [{"content": content}])
    res = analyze_feedback_batch([_item(1)])
    assert res.items[0].feedback_id == 1
    assert res.global_summary == ""
    assert res.global_recommendations == []
    assert res.recurring_problems == []


def test_plan_d_build_analysis_messages_prompt_v2_omits_globals(monkeypatch):
    """Prompt système v2 : pas de global_summary/recurring_problems, borne 300 car."""
    msgs = build_analysis_messages([_item(1), _item(2)])
    system = msgs[0]["content"]
    assert "global_summary" not in system
    assert "recurring_problems" not in system
    assert "global_recommendations" not in system
    assert "maximum 300 caractères" in system
    # payload contient les deux feedbacks
    assert '"feedback_id":1' in msgs[1]["content"] and '"feedback_id":2' in msgs[1]["content"]
