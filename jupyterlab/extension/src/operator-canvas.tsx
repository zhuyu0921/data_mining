import * as React from "react";

import type { PlatformApiClient } from "./api-client";
import type { ProjectSummary } from "./connection-client";
import {
  OperatorPalette,
  type OperatorDefinition,
} from "./operator-palette";
import { canEditProject } from "./project-access";

export interface WorkflowNodeItem {
  id: string;
  operator_id: string;
  operator_version: string;
  parameters: Record<string, unknown>;
}

export interface WorkflowEdgeItem {
  source_node: string;
  source_port: string;
  target_node: string;
  target_port: string;
}

export interface WorkflowSpecPayload {
  id: string;
  version: string;
  nodes: WorkflowNodeItem[];
  edges: WorkflowEdgeItem[];
}

export interface OperatorCanvasProps {
  client: PlatformApiClient;
}

export const OperatorCanvas: React.FC<OperatorCanvasProps> = ({ client }) => {
  const [projects, setProjects] = React.useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = React.useState<string>("");
  const [operators, setOperators] = React.useState<OperatorDefinition[]>([]);
  const [workflowName, setWorkflowName] = React.useState<string>("Untitled Workflow");
  const [nodes, setNodes] = React.useState<WorkflowNodeItem[]>([]);
  const [edges, setEdges] = React.useState<WorkflowEdgeItem[]>([]);
  const [selectedNodeId, setSelectedNodeId] = React.useState<string>("");
  const [sourceNodeId, setSourceNodeId] = React.useState<string>("");
  const [targetNodeId, setTargetNodeId] = React.useState<string>("");
  const [statusMessage, setStatusMessage] = React.useState<string | null>(null);
  const [errorMessage, setErrorMessage] = React.useState<string | null>(null);

  React.useEffect(() => {
    let active = true;
    Promise.all([client.listProjects(), client.listOperators()])
      .then(([projList, opList]) => {
        if (!active) {
          return;
        }
        setProjects(projList);
        if (projList.length > 0) {
          setProjectId((prev) => prev || projList[0].id);
        }
        setOperators(opList);
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : "Failed to initialize canvas"
        );
      });
    return () => {
      active = false;
    };
  }, [client]);

  const activeProject = projects.find((p) => p.id === projectId) ?? null;
  const editable = canEditProject(activeProject?.access);

  const handleAddOperator = (op: OperatorDefinition) => {
    const nextId = `node_${nodes.length + 1}`;
    const newNode: WorkflowNodeItem = {
      id: nextId,
      operator_id: op.id,
      operator_version: op.version,
      parameters: {},
    };
    setNodes((prev) => [...prev, newNode]);
    setSelectedNodeId(nextId);
    setErrorMessage(null);
  };

  const handleConnect = () => {
    if (!sourceNodeId || !targetNodeId) {
      return;
    }
    setEdges((prev) => [
      ...prev,
      {
        source_node: sourceNodeId,
        source_port: "table",
        target_node: targetNodeId,
        target_port: "table",
      },
    ]);
    setErrorMessage(null);
  };

  const handleParamChange = (nodeId: string, key: string, value: string) => {
    setNodes((prev) =>
      prev.map((node) =>
        node.id === nodeId
          ? { ...node, parameters: { ...node.parameters, [key]: value } }
          : node
      )
    );
  };

  const handleSave = async () => {
    if (!projectId || !editable) {
      return;
    }
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const saved = await client.createWorkflow({
        project_id: projectId,
        name: workflowName.trim() || "Untitled Workflow",
        spec: {
          id: `wf-${Date.now()}`,
          version: "1.0.0",
          nodes,
          edges,
        },
      });
      setStatusMessage(`Saved workflow ${saved.name} (${saved.id})`);
    } catch (err: unknown) {
      setErrorMessage(
        err instanceof Error ? err.message : "Workflow validation failed"
      );
    }
  };

  const selectedNode = nodes.find((n) => n.id === selectedNodeId) ?? null;
  const selectedDef = selectedNode
    ? operators.find(
        (op) =>
          op.id === selectedNode.operator_id &&
          op.version === selectedNode.operator_version
      ) ?? null
    : null;
  const paramProps = (selectedDef?.parameters?.properties ?? {}) as Record<
    string,
    { type?: string }
  >;

  return (
    <div style={{ display: "flex", height: "100%", fontFamily: "sans-serif" }}>
      <OperatorPalette
        operators={operators}
        onAddOperator={handleAddOperator}
        disabled={!editable}
      />
      <main style={{ flex: 1, padding: 12 }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 12 }}>
          <label>
            Project{" "}
            <select
              aria-label="Workflow project"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.access})
                </option>
              ))}
            </select>
          </label>
          <input
            aria-label="Workflow name"
            type="text"
            value={workflowName}
            disabled={!editable}
            onChange={(e) => setWorkflowName(e.target.value)}
          />
          <button
            type="button"
            disabled={!editable || nodes.length === 0}
            onClick={() => void handleSave()}
          >
            Save Workflow
          </button>
        </div>

        {statusMessage && <div role="status">{statusMessage}</div>}
        {errorMessage && (
          <div role="alert" style={{ color: "#b91c1c", marginBottom: 8 }}>
            {errorMessage}
          </div>
        )}

        <section aria-label="Canvas nodes" style={{ marginBottom: 12 }}>
          <h4>Nodes ({nodes.length})</h4>
          <ul style={{ listStyle: "none", padding: 0 }}>
            {nodes.map((node) => (
              <li key={node.id} style={{ marginBottom: 6 }}>
                <button
                  type="button"
                  onClick={() => setSelectedNodeId(node.id)}
                  style={{
                    fontWeight: node.id === selectedNodeId ? 700 : 400,
                  }}
                >
                  {node.id}: {node.operator_id}@{node.operator_version}
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section aria-label="Connect nodes" style={{ marginBottom: 12 }}>
          <h4>Edges ({edges.length})</h4>
          <div style={{ display: "flex", gap: 6, marginBottom: 6 }}>
            <select
              aria-label="Source node"
              value={sourceNodeId}
              onChange={(e) => setSourceNodeId(e.target.value)}
            >
              <option value="">Source node</option>
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.id}
                </option>
              ))}
            </select>
            <select
              aria-label="Target node"
              value={targetNodeId}
              onChange={(e) => setTargetNodeId(e.target.value)}
            >
              <option value="">Target node</option>
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.id}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!editable || !sourceNodeId || !targetNodeId}
              onClick={handleConnect}
            >
              Connect
            </button>
          </div>
          <ul>
            {edges.map((edge, idx) => (
              <li key={idx}>
                {edge.source_node}.{edge.source_port} → {edge.target_node}.
                {edge.target_port}
              </li>
            ))}
          </ul>
        </section>

        {selectedNode && (
          <section aria-label="Node parameters">
            <h4>Parameters for {selectedNode.id}</h4>
            {Object.keys(paramProps).map((paramKey) => (
              <div key={paramKey} style={{ marginBottom: 6 }}>
                <label>
                  {paramKey}{" "}
                  <input
                    aria-label={`Parameter ${paramKey}`}
                    type="text"
                    disabled={!editable}
                    value={String(selectedNode.parameters[paramKey] ?? "")}
                    onChange={(e) =>
                      handleParamChange(selectedNode.id, paramKey, e.target.value)
                    }
                  />
                </label>
              </div>
            ))}
          </section>
        )}
      </main>
    </div>
  );
};
