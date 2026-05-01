import { useEffect, useRef } from 'react';
import { MessageBubble } from './MessageBubble';
import { BlockRenderer } from './blocks/BlockRenderer';
import { QuickActions } from './QuickActions';

interface Citation {
  source: string;
  title: string;
  url?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content?: string;
  blocks?: unknown[];
  citations?: Citation[];
  tier?: string;
  timestamp: Date;
  streaming?: boolean;
}

interface ChatContainerProps {
  messages: ChatMessage[];
  loading: boolean;
  onQuickAction: (query: string) => void;
  onAction: (action: unknown) => void;
  onSend?: (text: string) => void;
}

export function ChatContainer({ messages, loading, onQuickAction, onAction, onSend }: ChatContainerProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="max-w-3xl mx-auto px-4 py-6 flex flex-col gap-4">
        {messages.length === 0 ? (
          <QuickActions onSelect={onQuickAction} />
        ) : (
          messages.map((msg) => {
            if (msg.role === 'user') {
              // Reuse MessageBubble for user messages (content string)
              return (
                <MessageBubble
                  key={msg.id}
                  message={{ ...msg, content: msg.content ?? '' }}
                />
              );
            }

            // Assistant message: render blocks if present
            if (msg.blocks && msg.blocks.length > 0) {
              return (
                <div key={msg.id} className="flex justify-start">
                  <div className="max-w-[90%] w-full">
                    <div className="flex flex-col gap-2 leading-relaxed">
                      {msg.blocks.map((block, i) => (
                        <BlockRenderer
                          key={i}
                          block={block}
                          onAction={onAction}
                          onSend={onSend}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              );
            }

            // Fallback: legacy v1 content string
            return (
              <MessageBubble
                key={msg.id}
                message={{ ...msg, content: msg.content ?? '' }}
              />
            );
          })
        )}
        {loading && (
          <div className="flex justify-start">
            <div className="px-1 py-3">
              <div className="flex gap-1 items-center">
                <span className="w-1.5 h-1.5 bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                <span className="w-1.5 h-1.5 bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                <span className="w-1.5 h-1.5 bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
              </div>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
