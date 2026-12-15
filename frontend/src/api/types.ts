export interface Session {
  id: string;
  username: string;
  is_admin: boolean;
  notebook_url: string;
}

export interface Project {
  id: string;
  name: string;
  owner_id: string;
  access: 'owner' | 'edit' | 'view';
}

export interface Dataset {
  id: string;
  project_id: string;
  name: string;
  size_bytes: number;
  content_type: string | null;
  created_by: string;
  created_at: string;
}

export interface Connection {
  id: string;
  name: string;
  engine: string;
  host: string | null;
  port: number | null;
  database: string;
  username: string | null;
}

export interface SqlResult {
  columns: string[];
  rows: unknown[][];
  row_count: number;
  truncated: boolean;
}

export interface WorkflowNode {
  id: string;
  operator_id: string;
  operator_version: string;
  parameters: Record<string, unknown>;
  position?: { x: number; y: number };
}

export interface WorkflowEdge {
  source_node: string;
  source_port: string;
  target_node: string;
  target_port: string;
}

export interface WorkflowSpec {
  id: string;
  version: string;
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
}

export interface Workflow {
  id: string;
  project_id: string;
  name: string;
  version: string;
  spec: WorkflowSpec;
  created_at: string;
}

export interface Port {
  name: string;
  data_type: string;
  required: boolean;
}

export interface Operator {
  id: string;
  version: string;
  display_name: string;
  description: string;
  inputs: Port[];
  outputs: Port[];
  parameters: Record<string, unknown>;
}

export interface Job {
  id: string;
  workflow_id: string | null;
  project_id: string;
  kind: string;
  status: string;
  airflow_run_id: string | null;
  yarn_application_id: string | null;
  error: string | null;
  created_at: string;
}

export interface Schedule {
  id: string;
  workflow_id: string;
  project_id: string;
  cron: string;
  airflow_dag_id: string;
  enabled: boolean;
  created_at: string;
}

export interface WorkflowRun {
  id: string;
  workflow_id: string;
  project_id: string;
  status: string;
  node_results: Record<string, unknown>;
  error: string | null;
  created_at: string;
}

export interface DatasetFieldProfile {
  name: string;
  type: 'string' | 'number' | 'boolean' | 'empty' | string;
  missing_count: number;
  missing_ratio: number;
}

export interface DatasetPreview {
  columns: string[];
  rows: string[][];
  sampled_rows: number;
  truncated: boolean;
  fields: DatasetFieldProfile[];
}
