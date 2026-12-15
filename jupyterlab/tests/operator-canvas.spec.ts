import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PlatformApiClient } from "../extension/src/api-client";
import type { ProjectSummary } from "../extension/src/connection-client";
import { OperatorCanvas } from "../extension/src/operator-canvas";
import type { OperatorDefinition } from "../extension/src/operator-palette";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function fakeResponse(status: number, body: object): Response {
  const text = JSON.stringify(body);
  return {
    status,
    ok: status >= 200 && status < 300,
    json: async () => JSON.parse(text),
    text: async () => text,
  } as Response;
}

const sampleProjects: ProjectSummary[] = [
  { id: "p1", name: "Sales", owner_id: "u1", access: "owner" },
];

const sampleOperators: OperatorDefinition[] = [
  {
    id: "sample.load",
    version: "1.0.0",
    display_name: "Load Sample Table",
    inputs: [],
    outputs: [{ name: "table", data_type: "table", required: true }],
    parameters: { properties: { csv_path: { type: "string" } }, required: [] },
  },
  {
    id: "sample.filter",
    version: "1.0.0",
    display_name: "Filter Rows",
    inputs: [{ name: "table", data_type: "table", required: true }],
    outputs: [{ name: "table", data_type: "table", required: true }],
    parameters: {
      properties: { column: { type: "string" }, value: { type: "string" } },
      required: ["column", "value"],
    },
  },
];

describe("OperatorCanvas", () => {
  it("adds operators, edits parameters, connects nodes, and surfaces server cycle errors", async () => {
    const user = userEvent.setup();
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/projects")) {
        return fakeResponse(200, sampleProjects);
      }
      if (url.endsWith("/operators")) {
        return fakeResponse(200, { operators: sampleOperators });
      }
      if (url.endsWith("/workflows") && init?.method === "POST") {
        return fakeResponse(422, { detail: "workflow graph contains a cycle" });
      }
      return fakeResponse(404, { detail: "not found" });
    });

    const client = new PlatformApiClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    render(React.createElement(OperatorCanvas, { client }));

    await waitFor(() => {
      expect(screen.getByText("Load Sample Table")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Load Sample Table/i }));
    await user.click(screen.getByRole("button", { name: /Filter Rows/i }));

    const colInput = screen.getByLabelText("Parameter column");
    await user.type(colInput, "region");

    await user.selectOptions(screen.getByLabelText("Source node"), "node_1");
    await user.selectOptions(screen.getByLabelText("Target node"), "node_2");
    await user.click(screen.getByRole("button", { name: "Connect" }));

    expect(screen.getByText(/node_1\.table → node_2\.table/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save Workflow" }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/cycle/i);
    });
  });
});
