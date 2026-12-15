/**
 * Browser client for the data mining platform API.
 *
 * Every request is same-origin and includes credentials so the HttpOnly
 * JupyterHub OAuth cookie written by the Task 2 browser flow is sent
 * automatically. OAuth tokens are never read or exposed by this client.
 */

export const SERVICE_PREFIX = "/services/dm-platform-api";
export const DEFAULT_API_BASE = `${SERVICE_PREFIX}/api`;

export type ProjectAccess = "owner" | "edit" | "view";

export interface ProjectSummary {
  id: string;
  name: string;
  owner_id: string;
  access: ProjectAccess;
}

export interface ConnectionSummary {
  id: string;
  name: string;
  engine: string;
  host?: string | null;
  port?: number | null;
  database?: string | null;
  username?: string | null;
}

export interface ConnectionCreateRequest {
  name: string;
  engine: string;
  host?: string | null;
  port?: number | null;
  database?: string | null;
  username?: string | null;
  password?: string | null;
}

export interface SqlResult {
  columns: string[];
  rows: unknown[][];
  row_count: number;
  truncated: boolean;
}

export interface SqlExecuteRequest {
  connection_id: string;
  project_id: string;
  statement: string;
  params?: Record<string, unknown> | null;
}

export interface DatasetReference {
  id: string;
  project_id: string;
  name: string;
  size_bytes?: number | null;
  content_type?: string | null;
}

export class PlatformApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "PlatformApiError";
    this.status = status;
  }
}

export interface ConnectionClientOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  navigate?: (url: string) => void;
  currentPath?: () => string;
}

export class ConnectionClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly navigate: (url: string) => void;
  private readonly currentPath: () => string;
  private redirectPending = false;

  constructor(options: ConnectionClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? DEFAULT_API_BASE).replace(/\/+$/, "");
    this.fetchImpl =
      options.fetchImpl ??
      ((input: RequestInfo | URL, init?: RequestInit) => fetch(input, init));
    this.navigate =
      options.navigate ?? ((url: string) => window.location.assign(url));
    this.currentPath =
      options.currentPath ??
      (() => window.location.pathname + window.location.search);
  }

  listProjects(signal?: AbortSignal): Promise<ProjectSummary[]> {
    return this.requestJson<ProjectSummary[]>("/projects", { signal });
  }

  listConnections(signal?: AbortSignal): Promise<ConnectionSummary[]> {
    return this.requestJson<ConnectionSummary[]>("/connections", { signal });
  }

  createConnection(
    payload: ConnectionCreateRequest
  ): Promise<ConnectionSummary> {
    return this.requestJson<ConnectionSummary>("/connections", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  executeSql(
    request: SqlExecuteRequest,
    signal?: AbortSignal
  ): Promise<SqlResult> {
    return this.requestJson<SqlResult>("/sql/execute", {
      method: "POST",
      body: JSON.stringify(request),
      signal,
    });
  }

  getDataset(datasetId: string): Promise<DatasetReference> {
    return this.requestJson<DatasetReference>(
      `/datasets/${encodeURIComponent(datasetId)}`
    );
  }

  getDatasetContent(datasetId: string): Promise<string> {
    return this.requestText(
      `/datasets/${encodeURIComponent(datasetId)}/content`
    );
  }

  saveSql(
    projectId: string,
    filename: string,
    content: string
  ): Promise<DatasetReference> {
    const form = new FormData();
    form.append("file", new File([content], filename, { type: "text/plain" }));
    return this.requestJson<DatasetReference>(
      `/projects/${encodeURIComponent(projectId)}/datasets`,
      { method: "POST", body: form }
    );
  }

  protected requestJsonPublic<T>(path: string, init?: RequestInit): Promise<T> {
    return this.requestJson<T>(path, init);
  }

  private async requestJson<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await this.send(path, init);
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  }

  private async requestText(path: string, init?: RequestInit): Promise<string> {
    const response = await this.send(path, init);
    return response.text();
  }

  private async send(path: string, init?: RequestInit): Promise<Response> {
    const headers = new Headers(init?.headers);
    const isJsonBody = typeof init?.body === "string";
    if (isJsonBody && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

    const response = await this.fetchImpl(this.baseUrl + path, {
      ...init,
      headers,
      credentials: "same-origin",
    });

    if (response.status === 401) {
      this.redirectToLogin();
      throw new PlatformApiError(401, "authentication required");
    }
    if (!response.ok) {
      throw new PlatformApiError(response.status, await this.readError(response));
    }
    return response;
  }

  private async readError(response: Response): Promise<string> {
    const text = await response.text();
    if (!text) {
      return `request failed with status ${response.status}`;
    }
    try {
      const parsed = JSON.parse(text) as { detail?: unknown };
      if (typeof parsed.detail === "string") {
        return parsed.detail;
      }
    } catch {
      // Return the raw body when it is not JSON.
    }
    return text;
  }

  private redirectToLogin(): void {
    if (this.redirectPending) {
      return;
    }
    this.redirectPending = true;
    const current = this.currentPath();
    let next: string;
    if (current.startsWith("/user/") && current.length > "/user/".length) {
      next = `${SERVICE_PREFIX}/oauth_return?path=${encodeURIComponent(current)}`;
    } else if (
      current === SERVICE_PREFIX ||
      current.startsWith(`${SERVICE_PREFIX}/`)
    ) {
      next = current;
    } else {
      next = `${SERVICE_PREFIX}/`;
    }
    const url = `${SERVICE_PREFIX}/oauth_login?next=${encodeURIComponent(next)}`;
    this.navigate(url);
  }
}
