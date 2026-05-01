import { TextBlock } from './TextBlock';
import { AlertBlock } from './AlertBlock';
import { ChecklistBlock } from './ChecklistBlock';
import { ActionsBlock } from './ActionsBlock';
import { ProgressBlock } from './ProgressBlock';
import { PatientContextBlock } from './PatientContextBlock';
import { PlanBlock } from './PlanBlock';
import { ThinkingBlock } from './ThinkingBlock';
import { CompactCard } from './CompactCard';
import { SuggestionsBlock } from './SuggestionsBlock';
import { SourcesBlock } from './SourcesBlock';
import { ToolCallBlock } from './ToolCallBlock';
import { DiscoveryResultsBlock } from './DiscoveryResultsBlock';
import { PipelineProgressBlock } from './PipelineProgressBlock';

import { Component, type ReactNode } from 'react';

class BlockErrorBoundary extends Component<{ children: ReactNode }, { error: boolean }> {
  state = { error: false };
  static getDerivedStateFromError() { return { error: true }; }
  render() {
    if (this.state.error) return <p className="text-xs text-red-400">Block render error</p>;
    return this.props.children;
  }
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function BlockRenderer({ block, onAction, onSend }: { block: any; onAction: (action: unknown) => void; onSend?: (text: string) => void }) {
  return <BlockErrorBoundary>{renderBlock(block, onAction, onSend)}</BlockErrorBoundary>;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function renderBlock(block: any, onAction: (action: unknown) => void, onSend?: (text: string) => void) {
  switch (block.type) {
    case 'text':
    case 'text_delta':
    case 'text_end':
      return <TextBlock block={block} />;
    case 'thinking':
      return <ThinkingBlock block={block} />;
    case 'alert':
      return <AlertBlock block={block} />;
    case 'card':
      return <CompactCard block={block} />;
    case 'checklist':
      return <ChecklistBlock block={block} onAction={onAction} />;
    case 'actions':
      return <ActionsBlock block={block} onAction={onAction} />;
    case 'progress':
      return <ProgressBlock block={block} />;
    case 'patient_context':
      return <PatientContextBlock block={block} />;
    case 'plan':
      return <PlanBlock block={block} />;
    case 'suggestions':
      return <SuggestionsBlock block={block} onSend={onSend || (() => {})} />;
    case 'sources':
      return <SourcesBlock block={block} />;
    case 'tool_call':
    case 'tool_result':
      return <ToolCallBlock block={block} />;
    case 'discovery_results':
      return <DiscoveryResultsBlock block={block} />;
    case 'pipeline_progress':
      return <PipelineProgressBlock block={block} onComplete={(data) => onAction({ action_id: 'discovery_done', data })} />;
    default:
      // Don't render unknown blocks as JSON — just skip them
      if (block.type === 'meta' || block.type === 'done') return null;
      return <TextBlock block={{ type: 'text', content: JSON.stringify(block) }} />;
  }
}
