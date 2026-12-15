import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PlatformApiClient } from "../extension/src/api-client";
import { PlatformApiError, type ProjectSummary } from "../extension/src/connection-client";
import {
  canEditProject,
  filterAuthorizedProjects,
} from "../extension/src/project-access";
import { ProjectBrowser } from "../extension/src/project-browser";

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

const projects: ProjectSummary[] = [
  { id: "p-owner", name: "Sales Analytics", owner_id: "u1", access: "owner" },
  { id: "p-edit", name: "Churn Model", owner_id: "u2", access: "edit" },
  { id: "p-view", name: "Finance Report", owner_id: "u3", access: "view" },
];

describe("project-access helpers", () => {
  it("distinguishes editable and read-only project roles", () => {
    expect(canEditProject("owner")).toBe(true);
    expect(canEditProject("edit")).toBe(true);
    expect(canEditProject("view")).toBe(false);
  });

  it("filters out entries without a valid access role", () => {
    const filtered = filterAuthorizedProjects([
      ...projects,
      { id: "p-bad", name: "Hidden", owner_id: "u9", access: "none" as never },
    ]);
    expect(filtered.map((p) => p.id)).toEqual(["p-owner", "p-edit", "p-view"]);
  });
});

describe("PlatformApiClient", () => {
  it("lists projects and enforces read/write access checks", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse(200, projects));
    const client = new PlatformApiClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    const list = await client.listProjects();
    expect(list).toHaveLength(3);

    await expect(client.requireProjectAccess("p-view", false)).resolves.toBeUndefined();
    await expect(client.requireProjectAccess("p-edit", true)).resolves.toBeUndefined();
    await expect(client.requireProjectAccess("p-view", true)).rejects.toThrow(
      PlatformApiError
    );
    await expect(client.requireProjectAccess("p-missing", false)).rejects.toThrow(
      PlatformApiError
    );
  });
});

describe("ProjectBrowser", () => {
  it("renders only authorized projects and disables mutation for view members", async () => {
    const user = userEvent.setup();
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/projects") && (!init?.method || init.method === "GET")) {
        return fakeResponse(200, projects);
      }
      if (url.endsWith("/projects/p-edit") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body)) as { name: string };
        return fakeResponse(200, {
          id: "p-edit",
          name: body.name,
          owner_id: "u2",
          access: "edit",
        });
      }
      return fakeResponse(404, { detail: "not found" });
    });

    const client = new PlatformApiClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    render(React.createElement(ProjectBrowser, { client }));

    await waitFor(() => {
      expect(screen.getByText("Sales Analytics")).toBeInTheDocument();
    });
    expect(screen.getByText("Churn Model")).toBeInTheDocument();
    expect(screen.getByText("Finance Report")).toBeInTheDocument();
    expect(screen.queryByText("Unauthorized Secret")).not.toBeInTheDocument();

    // Select view-only project: rename button must be disabled.
    await user.click(screen.getByRole("button", { name: /Finance Report/i }));
    const renameBtn = screen.getByRole("button", { name: /Rename project/i });
    expect(renameBtn).toBeDisabled();
    expect(screen.getByText(/Read-only mount/i)).toBeInTheDocument();

    // Select editable project: rename button is enabled and works.
    await user.click(screen.getByRole("button", { name: /Churn Model/i }));
    expect(renameBtn).toBeEnabled();
    const nameInput = screen.getByLabelText("Project name");
    await user.clear(nameInput);
    await user.type(nameInput, "Churn Model v2");
    await user.click(renameBtn);

    await waitFor(() => {
      expect(screen.getByText("Churn Model v2")).toBeInTheDocument();
    });
  });

  it("creates a new project from the UI form", async () => {
    const user = userEvent.setup();
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/projects") && (!init?.method || init.method === "GET")) {
        return fakeResponse(200, projects);
      }
      if (url.endsWith("/projects") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { name: string };
        return fakeResponse(201, {
          id: "p-new",
          name: body.name,
          owner_id: "u1",
          access: "owner",
        });
      }
      return fakeResponse(404, { detail: "not found" });
    });

    const client = new PlatformApiClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    render(React.createElement(ProjectBrowser, { client }));

    await waitFor(() => {
      expect(screen.getByText("Sales Analytics")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("New project name"), "Forecast 2027");
    await user.click(screen.getByRole("button", { name: "Create project" }));

    await waitFor(() => {
      expect(screen.getByText("Forecast 2027")).toBeInTheDocument();
    });
  });
});
