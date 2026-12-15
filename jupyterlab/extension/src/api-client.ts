import {
  ConnectionClient,
  PlatformApiError,
  type ConnectionClientOptions,
  type ProjectSummary,
} from "./connection-client";
import type { WorkflowSpecPayload } from "./operator-canvas";
import type { OperatorDefinition } from "./operator-palette";
import { canEditProject, filterAuthorizedProjects } from "./project-access";

export interface WorkflowSummary {
  id: string;
  project_id: string;
  name: string;
  version: string;
  spec: WorkflowSpecPayload;
}

export interface PublishedPackageSummary {
  id: string;
  package_id: string;
  version: string;
  display_name: string;
  entry_point: string;
  wheel_sha256: string;
}

export class PlatformApiClient extends ConnectionClient {
  constructor(options: ConnectionClientOptions = {}) {
    super(options);
  }

  override async listProjects(signal?: AbortSignal): Promise<ProjectSummary[]> {
    const raw = await super.listProjects(signal);
    return filterAuthorizedProjects(raw);
  }

  async createProject(name: string): Promise<ProjectSummary> {
    return this.requestJsonPublic<ProjectSummary>("/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  }

  async renameProject(projectId: string, name: string): Promise<ProjectSummary> {
    return this.requestJsonPublic<ProjectSummary>(
      `/projects/${encodeURIComponent(projectId)}`,
      {
        method: "PATCH",
        body: JSON.stringify({ name }),
      }
    );
  }

  async listOperators(signal?: AbortSignal): Promise<OperatorDefinition[]> {
    const response = await this.requestJsonPublic<{
      operators: OperatorDefinition[];
    }>("/operators", { signal });
    return response.operators;
  }

  async createWorkflow(payload: {
    project_id: string;
    name: string;
    spec: WorkflowSpecPayload;
  }): Promise<WorkflowSummary> {
    return this.requestJsonPublic<WorkflowSummary>("/workflows", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listPackages(signal?: AbortSignal): Promise<PublishedPackageSummary[]> {
    return this.requestJsonPublic<PublishedPackageSummary[]>("/packages", {
      signal,
    });
  }

  async publishPackage(
    manifestJson: string,
    wheel: File
  ): Promise<PublishedPackageSummary> {
    const form = new FormData();
    form.append("manifest", manifestJson);
    form.append("wheel", wheel);
    return this.requestJsonPublic<PublishedPackageSummary>("/packages", {
      method: "POST",
      body: form,
    });
  }

  async requireProjectAccess(
    projectId: string,
    write = false
  ): Promise<void> {
    const projects = await this.listProjects();
    const project = projects.find((item) => item.id === projectId);
    if (!project) {
      throw new PlatformApiError(403, `project ${projectId} is not accessible`);
    }
    if (write && !canEditProject(project.access)) {
      throw new PlatformApiError(
        403,
        `project ${projectId} requires edit access`
      );
    }
  }
}
