import type { AskEvent, SavedAnswer, Source } from "./types";

export type AnswerState = {
  status: "searching" | "writing" | "done" | "not_found" | "unavailable";
  sources: Source[];
  text: string;
  removed: number;
  reason?: "visitor_limit" | "daily_limit" | "error";
  saved?: SavedAnswer;
};

export const EMPTY: AnswerState = { status: "searching", sources: [], text: "", removed: 0 };

/** Work out the next screen state from one server event. */
export function reduce(state: AnswerState, event: AskEvent): AnswerState {
  switch (event.type) {
    case "sources":
      return { ...state, status: "writing", sources: event.sources };
    case "text":
      return { ...state, status: "writing", text: state.text + event.text };
    case "reset":
      return { ...state, text: "" };
    case "not_found":
      return { ...state, status: "not_found", text: "" };
    case "done":
      return { ...state, status: "done", removed: event.removed };
    case "unavailable":
      return { ...EMPTY, status: "unavailable", reason: event.reason };
    case "saved":
      return { ...state, sources: event.answer.sources, text: event.answer.text, saved: event.answer };
  }
}

/** Read server-sent events from a fetch response, whatever way the network splits them. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<AskEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      let end: number;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const line = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (line.startsWith("data: ")) yield JSON.parse(line.slice(6)) as AskEvent;
      }
      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}

export type Piece = { kind: "text"; text: string } | { kind: "cite"; number: number };

/**
 * Split answer text into words and citation buttons: "Sales rose [1, 2]."
 * Punctuation moves in front of the button, so it never wraps onto a line by itself.
 */
export function splitCitations(text: string): Piece[] {
  const pieces: Piece[] = [];
  let last = 0;
  for (const match of text.matchAll(/\s*\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]([.,;:]?)/g)) {
    const before = text.slice(last, match.index) + match[2];
    if (before) pieces.push({ kind: "text", text: before });
    for (const n of match[1].split(",")) pieces.push({ kind: "cite", number: Number(n) });
    last = match.index + match[0].length;
  }
  if (last < text.length) pieces.push({ kind: "text", text: text.slice(last) });
  return pieces;
}

export type Block = { kind: "paragraph" | "item"; text: string };

export function toBlocks(text: string): Block[] {
  return text
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const item = line.match(/^(?:[-*•]|\d+\.)\s+(.*)$/);
      return item ? { kind: "item", text: item[1] } : { kind: "paragraph", text: line };
    });
}
