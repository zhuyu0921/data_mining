import * as React from "react";

import type { PlatformApiClient } from "./api-client";
import type { ProjectSummary } from "./connection-client";
import { canEditProject, projectMountPath } from "./project-access";

export interface ProjectBrowserProps {
  client: PlatformApiClient;
}

export const ProjectBrowser: React.FC<ProjectBrowserProps> = ({ client }) => {
  const [projects, setProjects] = React.useState<ProjectSummary[]>([]);
  const [selectedId, setSelectedId] = React.useState<string>("");
  const [newProjectName, setNewProjectName] = React.useState<string>("");
  const [creating, setCreating] = React.useState<boolean>(false);
  const [renameValue, setRenameValue] = React.useState<string>("");
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState<boolean>(true);
  const [saving, setSaving] = React.useState<boolean>(false);

  React.useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setLoading(true);
    client
      .listProjects(controller.signal)
      .then((items) => {
        if (!active) {
          return;
        }
        setProjects(items);
        if (items.length > 0) {
          setSelectedId((prev) => prev || items[0].id);
          setRenameValue((prev) => prev || items[0].name);
        }
        setError(null);
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load projects");
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [client]);

  const selected = projects.find((p) => p.id === selectedId) ?? null;
  const writable = canEditProject(selected?.access);

  const handleSelect = (project: ProjectSummary) => {
    setSelectedId(project.id);
    setRenameValue(project.name);
    setError(null);
  };

  const handleCreate = async () => {
    const trimmed = newProjectName.trim();
    if (!trimmed) {
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const created = await client.createProject(trimmed);
      setProjects((prev) => [...prev, created]);
      setSelectedId(created.id);
      setRenameValue(created.name);
      setNewProjectName("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Create project failed");
    } finally {
      setCreating(false);
    }
  };

  const handleRename = async () => {
    if (!selected || !writable || !renameValue.trim()) {
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const updated = await client.renameProject(selected.id, renameValue.trim());
      setProjects((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      setRenameValue(updated.name);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Rename failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="dm-project-browser" style={{ padding: 12 }}>
      <h3>Shared Projects</h3>
      <div
        style={{
          display: "flex",
          gap: 6,
          marginBottom: 12,
          paddingBottom: 10,
          borderBottom: "1px solid #d1d5db",
        }}
      >
        <input
          aria-label="New project name"
          type="text"
          placeholder="New project name"
          value={newProjectName}
          disabled={creating}
          onChange={(event) => setNewProjectName(event.target.value)}
        />
        <button
          type="button"
          disabled={creating || !newProjectName.trim()}
          onClick={() => void handleCreate()}
        >
          {creating ? "Creating…" : "Create project"}
        </button>
      </div>
      {loading && <p>Loading authorized projects…</p>}
      {error && (
        <div role="alert" style={{ color: "#b91c1c", marginBottom: 8 }}>
          {error}
        </div>
      )}
      {!loading && projects.length === 0 && <p>No accessible projects.</p>}
      <ul style={{ listStyle: "none", padding: 0, margin: "8px 0" }}>
        {projects.map((project) => (
          <li key={project.id} style={{ marginBottom: 6 }}>
            <button
              type="button"
              onClick={() => handleSelect(project)}
              aria-pressed={project.id === selectedId}
              style={{
                width: "100%",
                textAlign: "left",
                padding: "6px 8px",
                fontWeight: project.id === selectedId ? 600 : 400,
              }}
            >
              <span>{project.name}</span>{" "}
              <small>({project.access})</small>
            </button>
          </li>
        ))}
      </ul>

      {selected && (
        <div style={{ borderTop: "1px solid #d1d5db", paddingTop: 10 }}>
          <div>
            <strong>Mount path:</strong> <code>{projectMountPath(selected.id)}</code>
          </div>
          <div style={{ margin: "4px 0 8px" }}>
            {writable ? "Read/write mount" : "Read-only mount (view access)"}
          </div>
          <label htmlFor="dm-project-name-input">Project name</label>
          <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
            <input
              id="dm-project-name-input"
              aria-label="Project name"
              type="text"
              value={renameValue}
              disabled={!writable || saving}
              onChange={(event) => setRenameValue(event.target.value)}
            />
            <button
              type="button"
              disabled={!writable || saving || !renameValue.trim()}
              onClick={() => void handleRename()}
            >
              Rename project
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
