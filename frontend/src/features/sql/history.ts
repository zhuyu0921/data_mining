export interface QueryHistoryEntry { statement: string; createdAt: string }

const key = (projectId: string) => `dm-workbench:sql-history:${projectId}`;

export function loadHistory(projectId: string): QueryHistoryEntry[] {
  try { return JSON.parse(sessionStorage.getItem(key(projectId)) ?? '[]') as QueryHistoryEntry[]; } catch { return []; }
}

export function saveHistory(projectId: string, statement: string): QueryHistoryEntry[] {
  const entries = [{ statement, createdAt: new Date().toISOString() }, ...loadHistory(projectId).filter((item) => item.statement !== statement)].slice(0, 20);
  sessionStorage.setItem(key(projectId), JSON.stringify(entries));
  return entries;
}
