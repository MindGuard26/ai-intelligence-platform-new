
from datetime import datetime, timezone
from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from app.agents.content_evaluator import ContentEvaluator
from app.config.settings import settings
from app.evaluation.policy import EvaluationResult
from app.schemas.content import (
    ClaimExtraction,
    ContentEvaluationInput,
    ContentEvaluationOutput,
)
from app.schemas.evidence import (
    RAGRecord,
    WebSearchResult,
)
from app.schemas.handoff import Agent2Handoff


class ContentGraphState(TypedDict, total=False):
    input: dict[str, Any]
    user_id: str | None

    claims: list[dict[str, Any]]

    rag_records: list[dict[str, Any]]
    rag_errors: list[str]
    rag_used: bool

    rag_sufficient: bool
    rag_sufficiency_reason: str

    web_results: list[dict[str, Any]]
    web_errors: list[str]
    web_search_used: bool

    evaluation: dict[str, Any]
    handoff: dict[str, Any] | None

    error: str | None
    
    rag_diagnostics: list[dict[str, Any]]
    web_diagnostics: list[dict[str, Any]]


class ContentEvaluationGraph:

    def __init__(
        self,
        evaluator: ContentEvaluator | None = None,
    ):
        self.evaluator = evaluator or ContentEvaluator()
        self.graph = self._build_graph()

    def _build_graph(self):

        workflow = StateGraph(ContentGraphState)

        workflow.add_node(
            "extract_claims",
            self.extract_claims,
        )

        workflow.add_node(
            "retrieve_rag",
            self.retrieve_rag,
        )

        workflow.add_node(
            "assess_rag_sufficiency",
            self.assess_rag_sufficiency,
        )

        workflow.add_node(
            "search_web",
            self.search_web,
        )

        workflow.add_node(
            "evaluate_content",
            self.evaluate_content,
        )

        workflow.add_node(
            "reuse_assessment",
            self.reuse_assessment,
        )

        workflow.add_node(
            "create_handoff",
            self.create_handoff,
        )

        workflow.add_edge(START, "extract_claims")

        workflow.add_edge(
            "extract_claims",
            "retrieve_rag",
        )

        workflow.add_conditional_edges(
            "retrieve_rag",
            self.route_after_rag,
            {
                "reuse": "reuse_assessment",
                "assess": "assess_rag_sufficiency",
                "evaluate": "evaluate_content",
            },
        )

        workflow.add_conditional_edges(
            "assess_rag_sufficiency",
            self.route_after_sufficiency,
            {
                "evaluate": "evaluate_content",
                "web": "search_web",
            },
        )

        workflow.add_edge(
            "search_web",
            "evaluate_content",
        )

        workflow.add_conditional_edges(
            "evaluate_content",
            self.route_after_evaluation,
            {
                "handoff": "create_handoff",
                "finish": END,
            },
        )

        workflow.add_edge(
            "reuse_assessment",
            "create_handoff",
        )

        workflow.add_edge(
            "create_handoff",
            END,
        )

        return workflow.compile()

    async def extract_claims(
        self,
        state: ContentGraphState,
    ) -> dict:

        payload = ContentEvaluationInput.model_validate(
            state["input"]
        )

        result = await self.evaluator.extract_claims(
            payload.content
        )

        return {
            "claims": [
                claim.model_dump()
                for claim in result.claims
            ]
        }

    async def retrieve_rag(
        self,
        state: ContentGraphState,
    ) -> dict:

        claims = [
            item["claim"]
            for item in state.get("claims", [])
            if item.get("is_factual")
        ]

        if not claims:
            return {
                "rag_records": [],
                "rag_errors": [],
                "rag_diagnostics": [],
                "rag_used": False,
            }

        try:
            records, errors = (
                await self.evaluator.retrieve_rag_evidence(claims)
            )

            diagnostics = [
                {
                    "status": "partial_failure" if errors else "success",
                    "retrieved_records": len(records),
                    "error_count": len(errors),
                }
            ]

            return {
                "rag_records": [
                    record.model_dump()
                    for record in records
                ],
                "rag_errors": errors,
                "rag_diagnostics": diagnostics,
                "rag_used": bool(records),
            }

        except Exception as exc:
            return {
                "rag_records": [],
                "rag_errors": [
                    f"RAG retrieval failed: {type(exc).__name__}"
                ],
                "rag_diagnostics": [
                    {
                        "status": "failed",
                        "error_type": type(exc).__name__,
                    }
                ],
                "rag_used": False,
            }
            
    def route_after_rag(
        self,
        state: ContentGraphState,
    ) -> str:

        payload = ContentEvaluationInput.model_validate(
            state["input"]
        )

        records = [
            RAGRecord.model_validate(item)
            for item in state.get("rag_records", [])
        ]

        exact = self.evaluator.find_exact_reusable_assessment(
            payload.content,
            records,
        )

        if exact:
            return "reuse"

        factual_claims = [
            item
            for item in state.get("claims", [])
            if item.get("is_factual")
        ]

        if not factual_claims:
            return "evaluate"

        return "assess"

    async def assess_rag_sufficiency(
        self,
        state: ContentGraphState,
    ) -> dict:

        claims = [
            item["claim"]
            for item in state.get("claims", [])
            if item.get("is_factual")
        ]

        records = [
            RAGRecord.model_validate(item)
            for item in state.get("rag_records", [])
        ]

        try:
            sufficient, reason = (
                await self.evaluator.assess_rag_sufficiency(
                    claims,
                    records,
                )
            )

            return {
                "rag_sufficient": sufficient,
                "rag_sufficiency_reason": reason,
            }

        except Exception as exc:
            return {
                "rag_sufficient": False,
                "rag_sufficiency_reason": (
                    "RAG sufficiency assessment failed: "
                    f"{type(exc).__name__}"
                ),
            }

    def route_after_sufficiency(
        self,
        state: ContentGraphState,
    ) -> str:

        if state.get("rag_sufficient", False):
            return "evaluate"

        return "web"

    async def search_web(
        self,
        state: ContentGraphState,
    ) -> dict:

        claims = [
            item["claim"]
            for item in state.get("claims", [])
            if item.get("is_factual")
        ]

        if not claims or not settings.WEB_SEARCH_ENABLED:
            return {
                "web_results": [],
                "web_errors": [],
                "web_diagnostics": [],
                "web_search_used": False,
            }

        try:
            results, errors = await self.evaluator.search_web(
                claims
            )

            diagnostics = [
                {
                    "status": "partial_failure" if errors else "success",
                    "retrieved_results": len(results),
                    "error_count": len(errors),
                }
            ]

            return {
                "web_results": [
                    result.model_dump()
                    for result in results
                ],
                "web_errors": errors,
                "web_diagnostics": diagnostics,
                "web_search_used": bool(results),
            }

        except Exception as exc:
            return {
                "web_results": [],
                "web_errors": [
                    f"Web search failed: {type(exc).__name__}"
                ],
                "web_diagnostics": [
                    {
                        "status": "failed",
                        "error_type": type(exc).__name__,
                    }
                ],
                "web_search_used": False,
            }
            
    async def evaluate_content(
        self,
        state: ContentGraphState,
    ) -> dict:

        payload = ContentEvaluationInput.model_validate(
            state["input"]
        )

        claims = ClaimExtraction.model_validate(
            {
                "claims": state.get("claims", [])
            }
        )

        records = [
            RAGRecord.model_validate(item)
            for item in state.get("rag_records", [])
        ]

        web_results = [
            WebSearchResult.model_validate(item)
            for item in state.get("web_results", [])
        ]

        errors = list(state.get("rag_errors", []))
        errors.extend(state.get("web_errors", []))

        if state.get("rag_sufficiency_reason"):
            errors.append(
                "RAG sufficiency: "
                + state["rag_sufficiency_reason"]
            )

        result = await self.evaluator.evaluate(
            evaluation_input=payload,
            claims=claims,
            rag_records=records,
            web_results=web_results,
            rag_used=state.get("rag_used", False),
            web_search_used=state.get(
                "web_search_used",
                False,
            ),
            additional_errors=errors,
        )

        return {
            "evaluation": result.model_dump(mode="json")
        }

    def route_after_evaluation(
        self,
        state: ContentGraphState,
    ) -> str:

        evaluation = state.get("evaluation")

        if not evaluation:
            return "finish"

        if (
            evaluation["result"] == EvaluationResult.HIT.value
            and evaluation.get("handoff_required")
        ):
            return "handoff"

        return "finish"

    async def reuse_assessment(
        self,
        state: ContentGraphState,
    ) -> dict:

        payload = ContentEvaluationInput.model_validate(
            state["input"]
        )

        records = [
            RAGRecord.model_validate(item)
            for item in state.get("rag_records", [])
        ]

        record = self.evaluator.find_exact_reusable_assessment(
            payload.content,
            records,
        )

        if not record or not record.assessment:
            raise RuntimeError(
                "Reusable assessment failed validation."
            )

        result = ContentEvaluationOutput.model_validate(
            record.assessment
        )

        if (
            result.evaluation_version
            != settings.EVALUATION_VERSION
        ):
            raise RuntimeError(
                "Stored assessment version is incompatible."
            )

        result = result.model_copy(
            update={
                "content_id": payload.content_id,
                "rag_used": True,
                "web_search_used": False,
                "reusable_assessment": True,
                "model_name": "reused-rag-assessment",
                "handoff_required": (
                    result.result == EvaluationResult.HIT
                ),
            }
        )

        return {
            "evaluation": result.model_dump(mode="json")
        }

    async def create_handoff(
        self,
        state: ContentGraphState,
    ) -> dict:

        evaluation = state.get("evaluation")

        if not evaluation:
            raise RuntimeError(
                "Cannot create handoff without an evaluation."
            )

        if evaluation["result"] != EvaluationResult.HIT.value:
            return {"handoff": None}

        user_id = state.get("user_id")

        if not user_id:
            return {"handoff": None}

        event = Agent2Handoff(
            event_id=str(uuid4()),
            user_id=user_id,
            content_id=evaluation["content_id"],
            evaluation=evaluation,
            reason="Agent 1 returned HIT.",
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
        )

        return {
            "handoff": event.model_dump(mode="json")
        }

    async def ainvoke(
        self,
        payload: dict,
        user_id: str | None = None,
    ) -> dict:

        ContentEvaluationInput.model_validate(payload)

        return await self.graph.ainvoke(
            {
                "input": payload,
                "user_id": user_id,
                "rag_records": [],
                "rag_errors": [],
                "rag_diagnostics": [],
                "web_results": [],
                "web_errors": [],
                "web_diagnostics": [],
                "rag_used": False,
                "web_search_used": False,
                "rag_sufficient": False,
                "handoff": None,
            }
        )