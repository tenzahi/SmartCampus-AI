from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import FeedbackAnalysisItem, FeedbackAnalysisRun
from app.db.session import SessionLocal
from app.schemas.feedback_analysis import (
    FeedbackAnalysisRunCreate,
    LLMFeedbackAnalysisResponse,
    PreparedFeedbackItem,
)
from app.services.feedback_analysis_llm_service import (
    ANALYSIS_NUM_PREDICT,
    MAX_ITEMS_PER_BATCH,
    PROMPT_VERSION,
    analyze_feedback_batch as _llm_analyze_feedback_batch,
    build_analysis_messages,
    recover_json_object,
)


def analyze_feedback_batch(items):
    """Wrapper kept at module level for test monkeypatching."""
    return _llm_analyze_feedback_batch(items)
from app.services.feedback_analysis_preparation_service import (
    PreparedBatch,
    prepare_negative_feedback_batch,
)
from app.services.llm_client import LLMUnavailableError, chat

ACTIVE_RUN_STATUSES = ("pending", "running")
MAX_FEEDBACKS_HARD_LIMIT = 50


class FeedbackAnalysisConflictError(ValueError):
    pass


class FeedbackAnalysisNotFoundError(ValueError):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_run(db: Session, run_id: int) -> FeedbackAnalysisRun | None:
    return db.get(FeedbackAnalysisRun, run_id)


def list_runs(db: Session, *, skip: int = 0, limit: int = 20) -> tuple[list[FeedbackAnalysisRun], int]:
    total = db.scalar(select(func.count()).select_from(FeedbackAnalysisRun)) or 0
    items = db.execute(
        select(FeedbackAnalysisRun).order_by(FeedbackAnalysisRun.created_at.desc(), FeedbackAnalysisRun.id.desc()).offset(skip).limit(limit)
    ).scalars().all()
    return list(items), int(total)


def list_run_items(db: Session, run_id: int) -> list[FeedbackAnalysisItem]:
    return list(
        db.execute(
            select(FeedbackAnalysisItem)
            .where(FeedbackAnalysisItem.run_id == run_id)
            .order_by(FeedbackAnalysisItem.id.asc())
        ).scalars().all()
    )


def _ensure_no_active_run(db: Session) -> None:
    active = db.scalar(
        select(FeedbackAnalysisRun.id)
        .where(FeedbackAnalysisRun.status.in_(ACTIVE_RUN_STATUSES))
        .order_by(FeedbackAnalysisRun.created_at.desc())
        .limit(1)
    )
    if active is not None:
        raise FeedbackAnalysisConflictError("Une analyse des feedbacks est d?j? en cours.")


def _chunk(items: list[PreparedFeedbackItem], size: int) -> list[list[PreparedFeedbackItem]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _build_item_snapshot(item: PreparedFeedbackItem) -> dict[str, Any]:
    import uuid as _uuid
    return {
        "source_feedback_id": item.feedback_id,
        "source_message_id": item.message_id,
        "source_conversation_id": item.conversation_id,
        "feedback_id": item.feedback_id,
        "message_id": item.message_id,
        "conversation_id": _uuid.UUID(item.conversation_id),
        "reason_code": item.reason_code,
        "candidate_comment": item.candidate_comment,
        "assistant_message_content": item.assistant_message,
        "context_messages_json": [m.model_dump() for m in item.conversation_context],
        "source_feedback_updated_at": item.source_feedback_updated_at,
        "source_content_hash": item.source_content_hash,
    }


def _deterministic_global_summary(analyzed: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    examples: dict[str, list[str]] = {}
    for item in analyzed:
        cat = item.get("ai_category") or "other"
        counts[cat] = counts.get(cat, 0) + 1
        summary = (item.get("problem_summary") or "").strip()
        if summary:
            examples.setdefault(cat, [])
            if len(examples[cat]) < 2:
                examples[cat].append(summary)

    recurring = []
    for cat, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if count < 1:
            continue
        recurring.append(
            {
                "category": cat,
                "count": count,
                "summary": "; ".join(examples.get(cat, []))[:400] or f"Probl?mes r?currents d?tect?s pour {cat}.",
                "recommended_action": "Prioriser la correction de ce type de probl?me dans les r?ponses du chatbot.",
            }
        )

    top = recurring[0]["category"] if recurring else None
    if not analyzed:
        global_summary = "Aucun feedback n?gatif ?ligible ? analyser."
    elif top:
        global_summary = f"{len(analyzed)} feedback(s) n?gatif(s) analys?(s). Probl?me principal: {top}."
    else:
        global_summary = f"{len(analyzed)} feedback(s) n?gatif(s) analys?(s)."

    recommendations = []
    for r in recurring[:3]:
        recommendations.append(r["recommended_action"])
    if not recommendations and analyzed:
        recommendations = ["Analyser les retours n?gatifs r?currents et mettre ? jour les r?ponses officielles du chatbot."]

    return {
        "global_summary": global_summary,
        "global_recommendations": recommendations[:10],
        "recurring_problems": recurring,
    }


def _synthesize_global_with_llm(analyzed: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not analyzed:
        return None
    compact = {
        "task": "synthesize_feedback_analysis",
        "language": "fr",
        "analyzed_items": [
            {
                "feedback_id": a["source_feedback_id"],
                "category": a.get("ai_category"),
                "problem_summary": (a.get("problem_summary") or "")[:200],
                "improvement_suggestion": (a.get("improvement_suggestion") or "")[:200],
                "reason_code": a.get("reason_code"),
            }
            for a in analyzed[:30]
        ],
    }
    system = (
        "Tu synth?tises des r?sultats d'analyse de feedbacks n?gatifs chatbot. "
        "R?ponds UNIQUEMENT en JSON valide, sans markdown. "
        "Sch?ma: {\"global_summary\":str,\"global_recommendations\":[str],\"recurring_problems\":[{\"category\":\"incorrect_information|incomplete_answer|irrelevant_answer|unclear_or_unhelpful_tone|missing_official_source|other\",\"count\":int,\"summary\":str,\"recommended_action\":str}]} . "
        "N'invente pas d'informations absentes."
    )
    try:
        resp = chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(compact, ensure_ascii=False, separators=(",", ":"))},
            ],
            tools=None,
            num_predict=ANALYSIS_NUM_PREDICT,
        )
        content = resp.get("content") if isinstance(resp, dict) else None
        if not isinstance(content, str):
            return None
        try:
            parsed = recover_json_object(content)
        except ValueError:
            # Réponse non récupérable (JSON invalide ou tronquée) : repli déterministe.
            return None
        summary = str(parsed.get("global_summary") or "").strip()
        recs = parsed.get("global_recommendations") or []
        recurring = parsed.get("recurring_problems") or []
        if not summary:
            return None
        clean_recs = [str(x).strip() for x in recs if str(x).strip()][:10]
        clean_recurring = []
        allowed = {
            "incorrect_information","incomplete_answer","irrelevant_answer",
            "unclear_or_unhelpful_tone","missing_official_source","other",
        }
        for r in recurring:
            if not isinstance(r, dict):
                continue
            cat = str(r.get("category") or "")
            if cat not in allowed:
                continue
            count = int(r.get("count") or 0)
            if count < 1:
                continue
            rs = str(r.get("summary") or "").strip()
            ra = str(r.get("recommended_action") or "").strip()
            if not rs or not ra:
                continue
            clean_recurring.append({"category": cat, "count": count, "summary": rs[:500], "recommended_action": ra[:500]})
        if not clean_recurring:
            return None
        return {
            "global_summary": summary[:1000],
            "global_recommendations": clean_recs,
            "recurring_problems": clean_recurring,
        }
    except Exception:
        return None


def _mark_run_failed(db: Session, run: FeedbackAnalysisRun, message: str) -> None:
    run.status = "failed"
    run.error_message = message[:1000]
    run.completed_at = _utcnow()
    run.updated_at = _utcnow()
    db.add(run)
    db.commit()


def create_analysis_run(
    db: Session,
    *,
    triggered_by_user_id: int | None,
    payload: FeedbackAnalysisRunCreate,
) -> FeedbackAnalysisRun:
    _ensure_no_active_run(db)
    max_feedbacks = min(payload.max_feedbacks, MAX_FEEDBACKS_HARD_LIMIT)
    run = FeedbackAnalysisRun(
        status="pending",
        triggered_by_user_id=triggered_by_user_id,
        model_name=settings.ollama_model,
        prompt_version=PROMPT_VERSION,
        input_feedback_count=0,
        analyzed_count=0,
        failed_count=0,
        skipped_count=0,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    # store requested max in error_message? no. We'll pass via execution args.
    return run


def execute_analysis_run(run_id: int, *, max_feedbacks: int = 20, force: bool = False) -> None:
    db = SessionLocal()
    try:
        run = db.get(FeedbackAnalysisRun, run_id)
        if run is None:
            return
        # guard against concurrent execution
        active_other = db.scalar(
            select(FeedbackAnalysisRun.id).where(
                FeedbackAnalysisRun.status == "running",
                FeedbackAnalysisRun.id != run_id,
            ).limit(1)
        )
        if active_other is not None:
            run.status = "failed"
            run.error_message = "Une autre analyse est d?j? en cours."
            run.completed_at = _utcnow()
            db.commit()
            return

        run.status = "running"
        run.started_at = _utcnow()
        run.error_message = None
        db.commit()
        db.refresh(run)

        max_feedbacks = min(max(1, int(max_feedbacks)), MAX_FEEDBACKS_HARD_LIMIT)
        batch: PreparedBatch = prepare_negative_feedback_batch(db, max_feedbacks=max_feedbacks, force=force)
        run.input_feedback_count = len(batch.eligible)
        run.skipped_count = len(batch.skipped)
        db.commit()

        # Skipped items are counted for traceability in run counters.
        # We avoid inserting synthetic DB rows with fake source IDs.
        run.skipped_count = len(batch.skipped)
        db.commit()

        if not batch.eligible:
            run.status = "completed"
            run.global_summary = "Aucun feedback n?gatif ?ligible ? analyser."
            run.global_recommendations_json = []
            run.recurring_problems_json = []
            run.completed_at = _utcnow()
            db.commit()
            return

        analyzed_rows: list[dict[str, Any]] = []
        failed_count = 0

        for lot in _chunk(batch.eligible, MAX_ITEMS_PER_BATCH):
            lot_by_id = {item.feedback_id: item for item in lot}
            try:
                result = analyze_feedback_batch(lot)
                returned = {i.feedback_id: i for i in result.items}
                for item in lot:
                    snapshot = _build_item_snapshot(item)
                    analysis = returned.get(item.feedback_id)
                    if analysis is None:
                        failed_count += 1
                        db.add(FeedbackAnalysisItem(
                            run_id=run.id,
                            **snapshot,
                            status="failed",
                            error_message="R?ponse LLM incompl?te: feedback manquant dans le r?sultat.",
                        ))
                        continue
                    row = FeedbackAnalysisItem(
                        run_id=run.id,
                        **snapshot,
                        status="analyzed",
                        ai_category=analysis.category,
                        problem_summary=analysis.problem_summary,
                        improvement_suggestion=analysis.improvement_suggestion,
                        analyzed_at=_utcnow(),
                    )
                    db.add(row)
                    db.flush()
                    analyzed_rows.append({
                        "source_feedback_id": item.feedback_id,
                        "reason_code": item.reason_code,
                        "ai_category": analysis.category,
                        "problem_summary": analysis.problem_summary,
                        "improvement_suggestion": analysis.improvement_suggestion,
                    })
                db.commit()
            except (LLMUnavailableError, ValueError, json.JSONDecodeError, Exception) as exc:
                db.rollback()
                # reload run after rollback
                run = db.get(FeedbackAnalysisRun, run_id)
                if run is None:
                    return
                msg = str(exc)
                if isinstance(exc, LLMUnavailableError):
                    msg = f"Ollama indisponible: {exc}"
                for item in lot:
                    snapshot = _build_item_snapshot(item)
                    exists = db.scalar(select(FeedbackAnalysisItem.id).where(
                        FeedbackAnalysisItem.run_id == run.id,
                        FeedbackAnalysisItem.source_feedback_id == item.feedback_id,
                    ))
                    if exists:
                        continue
                    db.add(FeedbackAnalysisItem(
                        run_id=run.id,
                        **snapshot,
                        status="failed",
                        error_message=msg[:1000],
                    ))
                    failed_count += 1
                db.commit()

        # Global synthesis across all analyzed items
        run = db.get(FeedbackAnalysisRun, run_id)
        if run is None:
            return
        global_data = _synthesize_global_with_llm(analyzed_rows) or _deterministic_global_summary(analyzed_rows)
        run.global_summary = global_data["global_summary"]
        run.global_recommendations_json = global_data.get("global_recommendations") or []
        run.recurring_problems_json = global_data.get("recurring_problems") or []
        run.analyzed_count = len(analyzed_rows)
        run.failed_count = failed_count
        # skipped_count already includes pre-skips; keep as-is
        if analyzed_rows and failed_count > 0:
            run.status = "completed_with_errors"
        elif analyzed_rows:
            run.status = "completed"
        elif failed_count > 0:
            run.status = "failed"
            run.error_message = run.error_message or "Aucun feedback n'a pu ?tre analys?."
        else:
            run.status = "completed"
        run.completed_at = _utcnow()
        run.updated_at = _utcnow()
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
            run = db.get(FeedbackAnalysisRun, run_id)
            if run is not None:
                _mark_run_failed(db, run, f"Erreur interne: {exc}")
        except Exception:
            pass
    finally:
        db.close()
