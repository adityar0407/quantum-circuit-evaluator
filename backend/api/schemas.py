from __future__ import annotations

from typing import Any
from typing import Literal
from typing import Optional

from pydantic import BaseModel, Field


class CircuitQasmRequest(BaseModel):
    qasm: str = Field(..., min_length=1)


class CircuitSummaryResponse(BaseModel):
    num_qubits: int
    num_clbits: int
    depth: int
    gate_count: int
    operation_counts: dict[str, int]


class CircuitPreviewResponse(CircuitSummaryResponse):
    format: str
    diagram: str
    warnings: list[str] = Field(default_factory=list)


class TargetPreviewRequest(BaseModel):
    config: dict[str, Any]


class GraphNode(BaseModel):
    id: int
    block: int
    x: Optional[float] = None
    y: Optional[float] = None


class GraphEdge(BaseModel):
    source: int
    target: int
    local: bool


class TargetPreviewResponse(BaseModel):
    topology_type: str
    total_qubits: int
    total_edges: int
    n_block: int
    n_blocks_row: Optional[int] = None
    n_blocks_col: Optional[int] = None
    qubits_per_block: Optional[int] = None
    qubit_count_formula: Optional[str] = None
    k_intra: Optional[int] = None
    k_intra_semantics: Optional[str] = None
    compiler_node_semantics: str = "logical_qubit"
    compiler_node_count: Optional[int] = None
    physical_qubit_count: Optional[int] = None
    topology_layers: dict[str, Any] = Field(default_factory=dict)
    architecture_limitations: list[str] = Field(default_factory=list)
    operation_names: list[str]
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class TranspileRequest(BaseModel):
    qasm: str = Field(..., min_length=1)
    target_config: dict[str, Any]
    compiler_backend: str = "auto"
    resource_estimator: Literal["microsoft_qre", "auto"] = "microsoft_qre"
    estimation_profiles: Optional[dict[str, Any]] = None


class TranspileResponse(BaseModel):
    compiler: str = "auto"
    resource_estimator: Literal["microsoft_qre"] = "microsoft_qre"
    original: CircuitSummaryResponse
    transpiled: CircuitSummaryResponse
    compiled: Optional[CircuitSummaryResponse] = None
    metrics: dict[str, Any]
    artifacts: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
