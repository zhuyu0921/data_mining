import { useEffect, useRef, useState } from "react";

import {
  ConnectionClient,
  type ConnectionSummary,
  type DatasetReference,
  type ProjectSummary,
  type SqlResult,
} from "./connection-client";
import { SqlResults } from "./sql-results";

export interface SqlWorkbenchProps {
  client: ConnectionClient;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function toMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

export function sanitizeFilename(name: string): string {
  const cleaned = name
    .replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_")
    .trim()
    .replace(/\.+$/, "");
  const base = cleaned || "query";
  return base.toLowerCase().endsWith(".sql") ? base : `${base}.sql`;
}

export function SqlWorkbench({ client }: SqlWorkbenchProps) {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [connections, setConnections] = useState<ConnectionSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [projectId, setProjectId] = useState("");
  const [connectionId, setConnectionId] = useState("");
  const [statement, setStatement] = useState("");

  const [result, setResult] = useState<SqlResult | null>(null);
  const [executing, setExecuting] = useState(false);
  const [queryError, setQueryError] = useState<string | null>(null);

  const [saveName, setSaveName] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedDataset, setSavedDataset] = useState<DatasetReference | null>(null);

  const [reopenId, setReopenId] = useState("");
  const [reopening, setReopening] = useState(false);
  const [reopenError, setReopenError] = useState<string | null>(null);

  const [showNewConn, setShowNewConn] = useState(false);
  const [connName, setConnName] = useState("");
  const [connEngine, setConnEngine] = useState("sqlite");
  const [connHost, setConnHost] = useState("");
  const [connPort, setConnPort] = useState("");
  const [connDatabase, setConnDatabase] = useState("");
  const [connUsername, setConnUsername] = useState("");
  const [connPassword, setConnPassword] = useState("");
  const [creatingConn, setCreatingConn] = useState(false);
  const [connError, setConnError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    Promise.all([
      client.listProjects(controller.signal),
      client.listConnections(controller.signal),
    ])
      .then(([nextProjects, nextConnections]) => {
        setProjects(nextProjects);
        setConnections(nextConnections);
        setProjectId((current) => current || nextProjects[0]?.id || "");
        setConnectionId((current) => current || nextConnections[0]?.id || "");
      })
      .catch((error: unknown) => {
        if (!isAbortError(error)) {
          setLoadError(toMessage(error));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [client]);

  const selectedProject =
    projects.find((project) => project.id === projectId) ?? null;
  const canEdit =
    selectedProject !== null &&
    (selectedProject.access === "owner" || selectedProject.access === "edit");

  async function handleExecute() {
    if (!canEdit || !projectId || !connectionId) {
      return;
    }
    const controller = new AbortController();
    abortRef.current = controller;
    setExecuting(true);
    setQueryError(null);
    setResult(null);
    try {
      const nextResult = await client.executeSql(
        {
          project_id: projectId,
          connection_id: connectionId,
          statement,
        },
        controller.signal
      );
      setResult(nextResult);
    } catch (error: unknown) {
      if (isAbortError(error)) {
        return;
      }
      setQueryError(toMessage(error));
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setExecuting(false);
    }
  }

  function handleCancel() {
    abortRef.current?.abort();
  }

  async function handleSave() {
    if (!canEdit || !projectId) {
      return;
    }
    const filename = sanitizeFilename(saveName);
    setSaving(true);
    setSaveError(null);
    setSavedDataset(null);
    try {
      const dataset = await client.saveSql(projectId, filename, statement);
      setSavedDataset(dataset);
      setSaveName(dataset.name);
    } catch (error: unknown) {
      setSaveError(toMessage(error));
    } finally {
      setSaving(false);
    }
  }

  async function handleCreateConnection() {
    const trimmedName = connName.trim();
    const trimmedDb = connDatabase.trim();
    if (!trimmedName || !trimmedDb) {
      return;
    }
    setCreatingConn(true);
    setConnError(null);
    try {
      const created = await client.createConnection({
        name: trimmedName,
        engine: connEngine,
        database: trimmedDb,
        host: connEngine === "sqlite" ? null : connHost.trim() || null,
        port:
          connEngine === "sqlite" || !connPort.trim()
            ? null
            : Number(connPort.trim()),
        username: connEngine === "sqlite" ? null : connUsername.trim() || null,
        password: connEngine === "sqlite" ? null : connPassword || null,
      });
      setConnections((prev) => [...prev, created]);
      setConnectionId(created.id);
      setConnName("");
      setConnHost("");
      setConnPort("");
      setConnDatabase("");
      setConnUsername("");
      setConnPassword("");
      setShowNewConn(false);
    } catch (error: unknown) {
      setConnError(toMessage(error));
    } finally {
      setCreatingConn(false);
    }
  }

  async function handleReopen() {
    const datasetId = reopenId.trim();
    if (!datasetId) {
      return;
    }
    setReopening(true);
    setReopenError(null);
    try {
      const [dataset, content] = await Promise.all([
        client.getDataset(datasetId),
        client.getDatasetContent(datasetId),
      ]);
      setStatement(content);
      setSavedDataset(dataset);
      setSaveName(dataset.name);
      setResult(null);
      setQueryError(null);
    } catch (error: unknown) {
      setReopenError(toMessage(error));
    } finally {
      setReopening(false);
    }
  }

  return (
    <div className="sql-workbench">
      <header className="sql-workbench__header">
        <h2 className="sql-workbench__title">SQL Workbench</h2>
        {loadError ? (
          <p className="sql-workbench__load-error" role="alert">
            {loadError}
          </p>
        ) : null}
      </header>

      {loading ? (
        <div className="sql-workbench__loading" role="status">
          Loading projects and connections…
        </div>
      ) : (
        <>
          <div className="sql-workbench__controls">
            <label className="sql-workbench__field">
              <span>Project</span>
              <select
                aria-label="Project"
                value={projectId}
                onChange={(event) => setProjectId(event.target.value)}
                disabled={projects.length === 0}
              >
                {projects.length === 0 ? (
                  <option value="">No projects available</option>
                ) : (
                  projects.map((project) => (
                    <option key={project.id} value={project.id}>
                      {project.name}
                    </option>
                  ))
                )}
              </select>
            </label>

            <label className="sql-workbench__field">
              <span>Connection</span>
              <select
                aria-label="Connection"
                value={connectionId}
                onChange={(event) => setConnectionId(event.target.value)}
                disabled={connections.length === 0}
              >
                {connections.length === 0 ? (
                  <option value="">No connections available</option>
                ) : (
                  connections.map((connection) => (
                    <option key={connection.id} value={connection.id}>
                      {connection.name}
                    </option>
                  ))
                )}
              </select>
            </label>

            <button
              type="button"
              onClick={() => {
                setShowNewConn((v) => !v);
                setConnError(null);
              }}
            >
              {showNewConn ? "Close data source form" : "+ New Data Source"}
            </button>
          </div>

          {showNewConn ? (
            <section
              aria-label="Create data source"
              style={{
                border: "1px solid #d1d5db",
                borderRadius: 6,
                padding: 10,
                marginBottom: 12,
              }}
            >
              <h4 style={{ marginTop: 0 }}>New Data Source (Admin)</h4>
              {connError ? (
                <p role="alert" style={{ color: "#b91c1c" }}>
                  {connError}
                </p>
              ) : null}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                <input
                  aria-label="Data source name"
                  type="text"
                  placeholder="Name (e.g. Demo SQLite)"
                  value={connName}
                  onChange={(e) => setConnName(e.target.value)}
                />
                <select
                  aria-label="Data source engine"
                  value={connEngine}
                  onChange={(e) => setConnEngine(e.target.value)}
                >
                  <option value="sqlite">sqlite</option>
                  <option value="postgres">postgres</option>
                  <option value="gaussdb">gaussdb</option>
                  <option value="mysql">mysql</option>
                  <option value="oracle">oracle</option>
                </select>
                <input
                  aria-label="Data source database"
                  type="text"
                  placeholder={
                    connEngine === "sqlite"
                      ? "SQLite file path"
                      : "Database / service name"
                  }
                  value={connDatabase}
                  onChange={(e) => setConnDatabase(e.target.value)}
                />
                {connEngine !== "sqlite" ? (
                  <>
                    <input
                      aria-label="Data source host"
                      type="text"
                      placeholder="Host"
                      value={connHost}
                      onChange={(e) => setConnHost(e.target.value)}
                    />
                    <input
                      aria-label="Data source port"
                      type="text"
                      placeholder="Port"
                      value={connPort}
                      onChange={(e) => setConnPort(e.target.value)}
                    />
                    <input
                      aria-label="Data source username"
                      type="text"
                      placeholder="Username"
                      value={connUsername}
                      onChange={(e) => setConnUsername(e.target.value)}
                    />
                    <input
                      aria-label="Data source password"
                      type="password"
                      placeholder="Password"
                      value={connPassword}
                      onChange={(e) => setConnPassword(e.target.value)}
                    />
                  </>
                ) : null}
                <button
                  type="button"
                  disabled={
                    creatingConn || !connName.trim() || !connDatabase.trim()
                  }
                  onClick={() => void handleCreateConnection()}
                >
                  {creatingConn ? "Creating…" : "Create data source"}
                </button>
              </div>
            </section>
          ) : null}

          {selectedProject && !canEdit ? (
            <p className="sql-workbench__readonly" role="status">
              This project is read-only. You need edit access to run or save
              queries.
            </p>
          ) : null}

          <label className="sql-workbench__editor-label">
            <span>SQL statement</span>
            <textarea
              className="sql-workbench__editor"
              aria-label="SQL statement"
              value={statement}
              onChange={(event) => setStatement(event.target.value)}
              placeholder="SELECT * FROM …"
              rows={8}
              spellCheck={false}
            />
          </label>

          <div className="sql-workbench__toolbar">
            <button
              type="button"
              className="sql-workbench__button sql-workbench__button--primary"
              onClick={handleExecute}
              disabled={!canEdit || executing || !connectionId}
            >
              Run query
            </button>
            {executing ? (
              <button
                type="button"
                className="sql-workbench__button"
                onClick={handleCancel}
              >
                Cancel
              </button>
            ) : null}
          </div>

          {queryError ? (
            <div className="sql-workbench__error" role="alert">
              {queryError}
            </div>
          ) : null}

          <SqlResults result={result} />

          <section className="sql-workbench__save" aria-label="Saved SQL">
            <h3 className="sql-workbench__subtitle">Saved SQL</h3>
            <div className="sql-workbench__save-controls">
              <label className="sql-workbench__field">
                <span>File name</span>
                <input
                  type="text"
                  aria-label="SQL file name"
                  value={saveName}
                  onChange={(event) => setSaveName(event.target.value)}
                  placeholder="query.sql"
                />
              </label>
              <button
                type="button"
                className="sql-workbench__button"
                onClick={handleSave}
                disabled={!canEdit || saving}
              >
                {saving ? "Saving…" : "Save SQL"}
              </button>
            </div>
            {saveError ? (
              <div className="sql-workbench__error" role="alert">
                {saveError}
              </div>
            ) : null}
            {savedDataset ? (
              <p className="sql-workbench__saved" role="status">
                Saved as {savedDataset.name} (dataset {savedDataset.id}).
              </p>
            ) : null}
          </section>

          <section className="sql-workbench__reopen" aria-label="Reopen saved SQL">
            <h3 className="sql-workbench__subtitle">Reopen saved SQL</h3>
            <div className="sql-workbench__reopen-controls">
              <label className="sql-workbench__field">
                <span>Dataset ID</span>
                <input
                  type="text"
                  aria-label="Saved SQL dataset ID"
                  value={reopenId}
                  onChange={(event) => setReopenId(event.target.value)}
                  placeholder="Paste dataset ID"
                />
              </label>
              <button
                type="button"
                className="sql-workbench__button"
                onClick={handleReopen}
                disabled={reopening || !reopenId.trim()}
              >
                {reopening ? "Loading…" : "Load saved SQL"}
              </button>
            </div>
            {reopenError ? (
              <div className="sql-workbench__error" role="alert">
                {reopenError}
              </div>
            ) : null}
          </section>
        </>
      )}
    </div>
  );
}
