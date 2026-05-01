import DOMPurify from 'dompurify';

/**
 * Render simple markdown to sanitized HTML.
 * Only allows safe tags — no scripts, event handlers, or arbitrary HTML.
 */
export function renderMarkdown(text: string): string {
  const raw = text
    .replace(/### (.*)/g, '<h3 class="text-lg font-semibold text-gray-900 mt-3 mb-1">$1</h3>')
    .replace(/## (.*)/g, '<h2 class="text-xl font-semibold text-gray-900 mt-4 mb-2">$1</h2>')
    .replace(/\*\*(.*?)\*\*/g, '<strong class="text-gray-900">$1</strong>')
    .replace(/\*(.*?)\*/g, '<em class="text-gray-700">$1</em>')
    .replace(/`(.*?)`/g, '<code class="font-mono text-emerald-600 bg-gray-100 px-1 rounded text-xs">$1</code>')
    .replace(/---/g, '<hr class="border-gray-200 my-3" />')
    .replace(/\n/g, '<br />');

  return DOMPurify.sanitize(raw, {
    ALLOWED_TAGS: ['h2', 'h3', 'strong', 'em', 'code', 'hr', 'br', 'p', 'span', 'a'],
    ALLOWED_ATTR: ['class', 'href', 'target', 'rel'],
  });
}
