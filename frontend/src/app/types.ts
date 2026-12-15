import type { ApiClient } from '../api/client';
import type { Project, Session } from '../api/types';

export interface PageProps {
  api: ApiClient;
  project: Project;
  session: Session;
  onRefresh: () => void;
  onDirtyChange?: (dirty: boolean) => void;
}
