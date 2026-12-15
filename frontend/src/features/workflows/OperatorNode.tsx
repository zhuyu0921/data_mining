import { Handle, Position } from '@xyflow/react';
import type { Operator } from '../../api/types';
import type { OperatorNodeData } from './graph';

export function OperatorNode({ data, selected }: { data: OperatorNodeData; selected?: boolean }) {
  const operator = data.definition as Operator;
  return <article className={`workflow-node${selected ? ' selected' : ''}`}>
    <header><strong>{operator.display_name}</strong><small>{operator.id} · v{operator.version}</small></header>
    <div className="workflow-node-ports">
      <div>{operator.inputs.map((port) => <span className="workflow-port input-port" key={port.name}><Handle type="target" position={Position.Left} id={`in:${port.name}`} />{port.name}<small>{port.data_type}{port.required ? ' · 必需' : ''}</small></span>)}</div>
      <div>{operator.outputs.map((port) => <span className="workflow-port output-port" key={port.name}><Handle type="source" position={Position.Right} id={`out:${port.name}`} />{port.name}<small>{port.data_type}</small></span>)}</div>
    </div>
  </article>;
}
