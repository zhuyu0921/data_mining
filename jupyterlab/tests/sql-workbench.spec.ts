import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ConnectionClient,
  PlatformApiError,
  type ConnectionSummary,
  type DatasetReference,
  type ProjectSummary,
  type SqlExecuteRequest,
  type SqlResult,
} from "../extension/src/connection-client";
import { SqlResults } from "../extension/src/sql-results";
import { SqlWorkbench, sanitizeFilename } from "../extension/src/sql-workbench";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function fakeResponse(status: number, body: string | object): Response {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return {
    status,
    ok: status >= 200 && status < 300,
    json: async () => JSON.parse(text),
    text: async () => text,
  } as Response;
}

const ownerProject: ProjectSummary = {
  id: "p1",
  name: "Sales",
  owner_id: "u1",
  access: "owner",
};

const viewProject: ProjectSummary = {
  id: "p2",
  name: "ReadOnly",
  owner_id: "u2",
  access: "view",
};

const demoConnection: ConnectionSummary = {
  id: "c1",
  name: "Demo warehouse",
  engine: "sqlite",
};

interface FetchRoutes {
  projects?: ProjectSummary[];
  connections?: ConnectionSummary[];
  sql?: (request: SqlExecuteRequest) => SqlResult | Promise<SqlResult>;
  sqlError?: { status: number; detail: string };
  saveResult?: DatasetReference;
  datasets?: Record<string, { meta: DatasetReference; content: string }>;
}

type FetchImpl = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

function makeFetch(routes: FetchRoutes): FetchImpl {
  return async (input, init) => {
    const url = String(input);

    if (url.endsWith("/projects") && routes.projects) {
      return fakeResponse(200, routes.projects);
    }
    if (url.endsWith("/connections") && routes.connections) {
      return fakeResponse(200, routes.connections);
    }
    if (url.endsWith("/sql/execute")) {
      if (routes.sqlError) {
        return fakeResponse(routes.sqlError.status, {
          detail: routes.sqlError.detail,
        });
      }
      const body = JSON.parse(String(init?.body)) as SqlExecuteRequest;
      return fakeResponse(200, await routes.sql!(body));
    }

    const contentMatch = url.match(/\/datasets\/([^/]+)\/content$/);
    if (contentMatch && routes.datasets) {
      const entry = routes.datasets[decodeURIComponent(contentMatch[1])];
      if (!entry) {
        return fakeResponse(404, { detail: "dataset not found" });
      }
      return fakeResponse(200, entry.content);
    }

    const datasetMatch = url.match(/\/datasets\/([^/]+)$/);
    if (datasetMatch && routes.datasets) {
      const entry = routes.datasets[decodeURIComponent(datasetMatch[1])];
      if (!entry) {
        return fakeResponse(404, { detail: "dataset not found" });
      }
      return fakeResponse(200, entry.meta);
    }

    if (url.match(/\/projects\/[^/]+\/datasets$/) && routes.saveResult) {
      return fakeResponse(201, routes.saveResult);
    }

    return fakeResponse(404, { detail: "not found" });
  };
}

function makeClient(
  fetchImpl: FetchImpl,
  navigate: ReturnType<typeof vi.fn>,
  currentPath: () => string = () => "/user/alice/lab/tree/sales?tab=sql"
): ConnectionClient {
  return new ConnectionClient({
    fetchImpl: fetchImpl as unknown as typeof fetch,
    navigate,
    currentPath,
  });
}

describe("ConnectionClient", () => {
  it("uses same-origin credentials and the service prefix", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse(200, []));
    const client = new ConnectionClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    await client.listConnections();

    expect(fetchImpl).toHaveBeenCalledWith(
      "/services/dm-platform-api/api/connections",
      expect.objectContaining({ credentials: "same-origin" })
    );
  });

  it("redirects to OAuth login via oauth_return exactly once on 401", async () => {
    const navigate = vi.fn();
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(fakeResponse(401, { detail: "unauthorized" }));
    const client = makeClient(fetchImpl as unknown as FetchImpl, navigate);

    await expect(client.listProjects()).rejects.toBeInstanceOf(PlatformApiError);
    await expect(client.listProjects()).rejects.toBeInstanceOf(PlatformApiError);

    const expectedReturn =
      "/services/dm-platform-api/oauth_return?path=" +
      encodeURIComponent("/user/alice/lab/tree/sales?tab=sql");
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledWith(
      `/services/dm-platform-api/oauth_login?next=${encodeURIComponent(expectedReturn)}`
    );
  });

  it("falls back to service root on 401 when currentPath is not a /user/ path", async () => {
    const navigate = vi.fn();
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(fakeResponse(401, { detail: "unauthorized" }));
    const client = makeClient(
      fetchImpl as unknown as FetchImpl,
      navigate,
      () => "/lab/tree/sales"
    );

    await expect(client.listProjects()).rejects.toBeInstanceOf(PlatformApiError);

    expect(navigate).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledWith(
      `/services/dm-platform-api/oauth_login?next=${encodeURIComponent("/services/dm-platform-api/")}`
    );
  });

  it("does not redirect on 403 and surfaces the server detail", async () => {
    const navigate = vi.fn();
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(fakeResponse(403, { detail: "read-only access" }));
    const client = makeClient(fetchImpl as unknown as FetchImpl, navigate);

    const error = await client.listConnections().catch((caught) => caught);

    expect(error).toBeInstanceOf(PlatformApiError);
    expect((error as PlatformApiError).status).toBe(403);
    expect(navigate).not.toHaveBeenCalled();
  });

  it("posts a JSON SQL execute body and forwards the abort signal", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(
        fakeResponse(200, {
          columns: [],
          rows: [],
          row_count: 0,
          truncated: false,
        })
      );
    const client = new ConnectionClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });
    const controller = new AbortController();
    const request: SqlExecuteRequest = {
      project_id: "p1",
      connection_id: "c1",
      statement: "SELECT 1",
      params: {},
    };

    await client.executeSql(request, controller.signal);

    expect(fetchImpl).toHaveBeenCalledWith(
      "/services/dm-platform-api/api/sql/execute",
      expect.objectContaining({
        method: "POST",
        credentials: "same-origin",
        signal: controller.signal,
        body: JSON.stringify(request),
      })
    );
  });

  it("uploads saved SQL as multipart form data without a JSON content type", async () => {
    const saved: DatasetReference = {
      id: "d1",
      project_id: "p1",
      name: "report.sql",
    };
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse(201, saved));
    const client = new ConnectionClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    const result = await client.saveSql("p1", "report.sql", "SELECT 1");

    expect(result).toEqual(saved);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    const [url, init] = fetchImpl.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/services/dm-platform-api/api/projects/p1/datasets");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.headers as Headers).get("Content-Type")).toBeNull();
  });
});

describe("sanitizeFilename", () => {
  it("normalizes user-provided SQL file names", () => {
    expect(sanitizeFilename("")).toBe("query.sql");
    expect(sanitizeFilename("sales/by region")).toBe("sales_by region.sql");
    expect(sanitizeFilename("report.SQL")).toBe("report.SQL");
    expect(sanitizeFilename("a/b\\c:d")).toBe("a_b_c_d.sql");
  });
});

describe("SqlResults", () => {
  it("pages rows and renders a truncation indicator", async () => {
    const user = userEvent.setup();
    const rows = Array.from({ length: 120 }, (_, index) => [index + 1]);
    const result: SqlResult = {
      columns: ["id"],
      rows,
      row_count: 120,
      truncated: true,
    };

    render(React.createElement(SqlResults, { result, pageSize: 50 }));

    expect(screen.getByText("120 rows")).toBeInTheDocument();
    expect(screen.getByText("Preview truncated")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.queryByText("51")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByText("51")).toBeInTheDocument();
    expect(screen.queryByText("1")).not.toBeInTheDocument();
  });
});

describe("SqlWorkbench", () => {
  it("executes a query and renders the result rows", async () => {
    const user = userEvent.setup();
    const result: SqlResult = {
      columns: ["id"],
      rows: [[1], [2], [3]],
      row_count: 3,
      truncated: false,
    };
    const client = makeClient(
      makeFetch({
        projects: [ownerProject],
        connections: [demoConnection],
        sql: async () => result,
      }),
      vi.fn()
    );

    render(React.createElement(SqlWorkbench, { client }));
    await screen.findByLabelText("SQL statement");
    await user.type(screen.getByLabelText("SQL statement"), "SELECT 1");
    await user.click(screen.getByRole("button", { name: "Run query" }));

    await screen.findByText("3 rows");
    expect(screen.getByText("id")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
  });

  it("cancels an in-flight query and clears the busy state", async () => {
    const user = userEvent.setup();
    let aborted = false;
    const fetchImpl: FetchImpl = async (input, init) => {
      const url = String(input);
      if (url.endsWith("/projects")) {
        return fakeResponse(200, [ownerProject]);
      }
      if (url.endsWith("/connections")) {
        return fakeResponse(200, [demoConnection]);
      }
      if (url.endsWith("/sql/execute")) {
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener(
            "abort",
            () => {
              aborted = true;
              reject(new DOMException("Aborted", "AbortError"));
            },
            { once: true }
          );
        });
      }
      return fakeResponse(404, { detail: "not found" });
    };
    const client = makeClient(fetchImpl, vi.fn());

    render(React.createElement(SqlWorkbench, { client }));
    await screen.findByLabelText("SQL statement");
    await user.type(screen.getByLabelText("SQL statement"), "SELECT 1");
    await user.click(screen.getByRole("button", { name: "Run query" }));

    const cancelButton = await screen.findByRole("button", { name: "Cancel" });
    await user.click(cancelButton);

    await waitFor(() => expect(aborted).toBe(true));
    expect(screen.queryByRole("button", { name: "Cancel" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("renders a query error without redirecting", async () => {
    const user = userEvent.setup();
    const navigate = vi.fn();
    const client = makeClient(
      makeFetch({
        projects: [ownerProject],
        connections: [demoConnection],
        sqlError: {
          status: 400,
          detail: "only a single SELECT is allowed",
        },
      }),
      navigate
    );

    render(React.createElement(SqlWorkbench, { client }));
    await screen.findByLabelText("SQL statement");
    await user.type(screen.getByLabelText("SQL statement"), "DELETE FROM t");
    await user.click(screen.getByRole("button", { name: "Run query" }));

    await screen.findByRole("alert");
    expect(screen.getByText("only a single SELECT is allowed")).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it("disables execute and save for a view-only project", async () => {
    const client = makeClient(
      makeFetch({
        projects: [viewProject],
        connections: [demoConnection],
      }),
      vi.fn()
    );

    render(React.createElement(SqlWorkbench, { client }));
    await screen.findByLabelText("SQL statement");

    expect(screen.getByRole("button", { name: "Run query" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save SQL" })).toBeDisabled();
    expect(screen.getByText(/read-only/i)).toBeInTheDocument();
  });

  it("saves a query as a dataset and reopens it from the content endpoint", async () => {
    const user = userEvent.setup();
    const saved: DatasetReference = {
      id: "d1",
      project_id: "p1",
      name: "report.sql",
    };
    const client = makeClient(
      makeFetch({
        projects: [ownerProject],
        connections: [demoConnection],
        saveResult: saved,
        datasets: { d1: { meta: saved, content: "SELECT 42" } },
      }),
      vi.fn()
    );

    render(React.createElement(SqlWorkbench, { client }));
    await screen.findByLabelText("SQL statement");
    await user.type(screen.getByLabelText("SQL statement"), "SELECT 1");
    await user.type(screen.getByLabelText("SQL file name"), "report.sql");
    await user.click(screen.getByRole("button", { name: "Save SQL" }));

    await screen.findByText(/Saved as report\.sql/);

    await user.type(screen.getByLabelText("Saved SQL dataset ID"), "d1");
    await user.click(screen.getByRole("button", { name: "Load saved SQL" }));

    await waitFor(() => {
      expect(screen.getByLabelText("SQL statement")).toHaveValue("SELECT 42");
    });
  });
});
