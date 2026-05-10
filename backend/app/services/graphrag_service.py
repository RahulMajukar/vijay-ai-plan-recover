from __future__ import annotations

import json
from pathlib import Path

import networkx as nx

from backend.app.schemas.intake import IntakeData
from backend.app.schemas.scoring import AssessmentResult
from backend.app.scoring.pillar_mapping import INSURANCE_LINE_BY_PILLAR


class GraphRAGService:
    def build_graph(
        self,
        intake: IntakeData,
        result: AssessmentResult,
        output_path: Path,
        standards_context: list[dict[str, str]] | None = None,
    ) -> dict:
        graph = nx.MultiDiGraph()
        company = f"company:{intake.company_id}"
        graph.add_node(company, type="company", label=intake.profile.company_name)

        for process in intake.critical_processes:
            node = f"process:{process.process}"
            graph.add_node(node, type="process", label=process.process)
            graph.add_edge(company, node, label="HAS_PROCESS")
            if process.target_rto_hours is not None:
                rto = f"rto:{process.process}:{process.target_rto_hours}"
                graph.add_node(rto, type="rto", label=f"{process.target_rto_hours} hours")
                graph.add_edge(node, rto, label="HAS_RTO")

        for app in intake.applications:
            node = f"application:{app.application}"
            graph.add_node(node, type="application", label=app.application)
            graph.add_edge(company, node, label="USES_APPLICATION")
            for process in intake.critical_processes:
                if app.application.lower() in process.process.lower() or process.category:
                    graph.add_edge(f"process:{process.process}", node, label="DEPENDS_ON")
            if app.target_rpo_hours is not None:
                rpo = f"rpo:{app.application}:{app.target_rpo_hours}"
                graph.add_node(rpo, type="rpo", label=f"{app.target_rpo_hours} hours")
                graph.add_edge(node, rpo, label="HAS_RPO")

        for supplier in intake.suppliers:
            node = f"supplier:{supplier.supplier}"
            graph.add_node(node, type="supplier", label=supplier.supplier)
            graph.add_edge(company, node, label="DEPENDS_ON")
            if (supplier.criticality or "").lower() == "high":
                for process in intake.critical_processes:
                    graph.add_edge(f"process:{process.process}", node, label="DEPENDS_ON")

        for item in result.risk_registry:
            risk = f"risk:{item.risk}"
            pillar = f"pillar:{item.pillar}"
            insurance = f"insurance:{INSURANCE_LINE_BY_PILLAR.get(item.pillar, 'Business Interruption')}"
            control = f"control:{item.recommended_mitigation[:80]}"
            graph.add_node(risk, type="risk", label=item.risk)
            graph.add_node(pillar, type="pillar", label=item.pillar)
            graph.add_node(insurance, type="insurance_line", label=insurance.split(":", 1)[1])
            graph.add_node(control, type="control", label=item.recommended_mitigation)
            graph.add_edge(risk, pillar, label="AFFECTS")
            graph.add_edge(control, risk, label="MITIGATES")
            graph.add_edge(risk, control, label="HAS_RECOMMENDED_CONTROL")

        for pillar in result.pillar_scores:
            score = f"score:{pillar.pillar}:{pillar.score}"
            insurance = f"insurance:{INSURANCE_LINE_BY_PILLAR.get(pillar.pillar, 'Business Interruption')}"
            graph.add_node(score, type="score", label=f"{pillar.pillar} {pillar.score}")
            graph.add_edge(score, insurance, label="SUPPORTS")
            graph.add_edge(f"pillar:{pillar.pillar}", score, label="HAS_SCORE")

        for row in result.standards_alignment:
            standard = f"standard:{row.get('standard')}:{row.get('clause')}"
            graph.add_node(
                standard,
                type="standard_clause",
                label=f"{row.get('standard')} {row.get('clause')}",
                alignment=row.get("alignment", ""),
            )
            graph.add_edge(standard, company, label="SUPPORTS_EVIDENCE")

        for chunk in standards_context or []:
            standard = f"standard_context:{chunk.get('source')}:{chunk.get('heading')}"
            graph.add_node(
                standard,
                type="standard_context",
                label=f"{chunk.get('source')} - {chunk.get('heading')}",
                score=chunk.get("score"),
            )
            graph.add_edge(standard, company, label="SUPPORTS_EVIDENCE")

        payload = nx.node_link_data(graph, edges="edges")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload
