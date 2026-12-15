import type { ProjectAccess, ProjectSummary } from "./connection-client";

const VALID_ROLES = new Set<ProjectAccess>(["owner", "edit", "view"]);

export function canEditProject(access: ProjectAccess | undefined): boolean {
  return access === "owner" || access === "edit";
}

export function filterAuthorizedProjects(
  projects: ProjectSummary[]
): ProjectSummary[] {
  return projects.filter((project) => VALID_ROLES.has(project.access));
}

export function projectMountPath(projectId: string): string {
  return `/home/jovyan/projects/${projectId}`;
}
