import * as React from "react";

export interface OperatorPort {
  name: string;
  data_type: string;
  required: boolean;
}

export interface OperatorDefinition {
  id: string;
  version: string;
  display_name: string;
  description?: string;
  inputs: OperatorPort[];
  outputs: OperatorPort[];
  parameters: Record<string, unknown>;
}

export interface OperatorPaletteProps {
  operators: OperatorDefinition[];
  onAddOperator: (op: OperatorDefinition) => void;
  disabled?: boolean;
}

export const OperatorPalette: React.FC<OperatorPaletteProps> = ({
  operators,
  onAddOperator,
  disabled = false,
}) => {
  return (
    <aside
      aria-label="Operator palette"
      style={{
        borderRight: "1px solid #d1d5db",
        padding: 10,
        minWidth: 220,
      }}
    >
      <h4 style={{ marginTop: 0 }}>Operators</h4>
      {operators.length === 0 && <p>No operators available.</p>}
      <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {operators.map((op) => (
          <li key={`${op.id}@${op.version}`} style={{ marginBottom: 8 }}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onAddOperator(op)}
              style={{ width: "100%", textAlign: "left", padding: "6px 8px" }}
            >
              <div>
                <strong>{op.display_name}</strong>
              </div>
              <small>
                {op.id}@{op.version}
              </small>
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
};
