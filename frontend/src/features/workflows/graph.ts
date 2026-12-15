import type { Edge, Node } from '@xyflow/react';
import type { Operator, WorkflowEdge, WorkflowNode, WorkflowSpec } from '../../api/types';

export interface OperatorNodeData extends Record<string, unknown> {
  definition: Operator;
  parameters: Record<string, unknown>;
  onParametersChange?: (parameters: Record<string, unknown>) => void;
}

export type WorkflowFlowNode = Node<OperatorNodeData, 'operator'>;
export type WorkflowFlowEdge = Edge;

const FALLBACK_SPACING = { x: 300, y: 80 };

export function fromWorkflowSpec(spec: WorkflowSpec): { nodes: WorkflowFlowNode[]; edges: WorkflowFlowEdge[] } {
  const nodes = spec.nodes.map((node, index) => ({
    id: node.id,
    type: 'operator' as const,
    position: node.position ?? { x: FALLBACK_SPACING.x + (index % 3) * 260, y: FALLBACK_SPACING.y + Math.floor(index / 3) * 190 },
    data: { definition: { id: node.operator_id, version: node.operator_version, display_name: node.operator_id, description: '', inputs: [], outputs: [], parameters: {} }, parameters: node.parameters },
  }));
  const edges = spec.edges.map((edge, index) => ({
    id: `${edge.source_node}:${edge.source_port}->${edge.target_node}:${edge.target_port}:${index}`,
    source: edge.source_node,
    sourceHandle: `out:${edge.source_port}`,
    target: edge.target_node,
    targetHandle: `in:${edge.target_port}`,
    animated: false,
  }));
  return { nodes, edges };
}

export function toWorkflowSpec(nodes: WorkflowFlowNode[], edges: WorkflowFlowEdge[], id: string, version = '1.0.0'): WorkflowSpec {
  const workflowNodes: WorkflowNode[] = nodes.map((node) => ({
    id: node.id,
    operator_id: node.data.definition.id,
    operator_version: node.data.definition.version,
    parameters: node.data.parameters,
    position: { x: node.position.x, y: node.position.y },
  }));
  const workflowEdges: WorkflowEdge[] = edges.map((edge) => ({
    source_node: edge.source,
    source_port: edge.sourceHandle?.replace(/^out:/, '') ?? '',
    target_node: edge.target,
    target_port: edge.targetHandle?.replace(/^in:/, '') ?? '',
  }));
  return { id, version, nodes: workflowNodes, edges: workflowEdges };
}

export function hydrateOperators(nodes: WorkflowFlowNode[], operators: Operator[]): WorkflowFlowNode[] {
  return nodes.map((node) => ({
    ...node,
    data: {
      ...node.data,
      definition: operators.find((operator) => operator.id === node.data.definition.id && operator.version === node.data.definition.version) ?? node.data.definition,
    },
  }));
}
