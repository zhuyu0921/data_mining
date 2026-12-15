import { useEffect, useState } from "react";

import type { SqlResult } from "./connection-client";

export interface SqlResultsProps {
  result: SqlResult | null;
  pageSize?: number;
}

function formatCell(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return String(value);
    }
  }
  return String(value);
}

export function SqlResults({ result, pageSize = 50 }: SqlResultsProps) {
  const [page, setPage] = useState(0);

  const totalRows = result ? Math.max(result.row_count, result.rows.length) : 0;
  const pageCount =
    totalRows === 0 ? 0 : Math.max(1, Math.ceil(totalRows / pageSize));

  useEffect(() => {
    setPage(0);
  }, [result]);

  const safePage = Math.min(page, Math.max(0, pageCount - 1));
  const start = safePage * pageSize;
  const visibleRows = result ? result.rows.slice(start, start + pageSize) : [];

  if (!result) {
    return (
      <div className="sql-workbench-results sql-workbench-results--empty" role="status">
        Run a query to see results.
      </div>
    );
  }

  return (
    <section className="sql-workbench-results" aria-label="Query results">
      <div className="sql-workbench-results__toolbar">
        <span className="sql-workbench-results__count" role="status">
          {totalRows} {totalRows === 1 ? "row" : "rows"}
        </span>
        {result.truncated ? (
          <span className="sql-workbench-results__truncated">
            Preview truncated
          </span>
        ) : null}
        <div className="sql-workbench-results__pager">
          <button
            type="button"
            className="sql-workbench-results__page-button"
            onClick={() => setPage((current) => Math.max(0, current - 1))}
            disabled={safePage === 0}
            aria-label="Previous page"
          >
            Previous
          </button>
          <span aria-live="polite">
            Page {pageCount === 0 ? 0 : safePage + 1} of {pageCount}
          </span>
          <button
            type="button"
            className="sql-workbench-results__page-button"
            onClick={() =>
              setPage((current) => Math.min(pageCount - 1, current + 1))
            }
            disabled={safePage >= pageCount - 1}
            aria-label="Next page"
          >
            Next
          </button>
        </div>
      </div>
      <div className="sql-workbench-results__table-wrap">
        <table className="sql-workbench-results__table">
          <thead>
            <tr>
              {result.columns.map((column) => (
                <th key={column} scope="col">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row, rowIndex) => (
              <tr key={`row-${start + rowIndex}`}>
                {result.columns.map((column, columnIndex) => (
                  <td key={column}>{formatCell(row[columnIndex])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
