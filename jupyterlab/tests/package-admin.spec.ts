import { cleanup, render, screen, waitFor } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  PlatformApiClient,
  type PublishedPackageSummary,
} from "../extension/src/api-client";
import { PackageAdmin } from "../extension/src/package-admin";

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

const samplePackages: PublishedPackageSummary[] = [
  {
    id: "pkg-1",
    package_id: "dm_example_ops.scale_column",
    version: "0.1.0",
    display_name: "Scale Numeric Column",
    entry_point: "dm_example_ops.ops:scale_column",
    wheel_sha256: "a".repeat(64),
  },
];

describe("PackageAdmin", () => {
  it("lists published packages and disables publish controls for non-admins", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse(200, samplePackages));
    const client = new PlatformApiClient({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      navigate: vi.fn(),
    });

    render(React.createElement(PackageAdmin, { client, isAdmin: false }));

    await waitFor(() => {
      expect(screen.getByText("Scale Numeric Column")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Publish Package" })).toBeDisabled();
  });
});
