import { describe, expect, it } from "vitest";
import { EMPTY, readEvents, reduce, splitCitations, toBlocks } from "./answer";
import type { AskEvent } from "./types";

function streamOf(text: string, size: number): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size));
      controller.close();
    },
  });
}

describe("readEvents", () => {
  it.each([1, 5, 1000])("handles network pieces of %i bytes", async (size) => {
    const wire = 'data: {"type":"text","text":"€5 [1]."}\n\ndata: {"type":"reset"}\n\n';
    const events: AskEvent[] = [];
    for await (const event of readEvents(streamOf(wire, size))) events.push(event);
    expect(events).toEqual([{ type: "text", text: "€5 [1]." }, { type: "reset" }]);
  });
});

describe("reduce", () => {
  it("starts over when the backup model takes over", () => {
    let state = reduce(EMPTY, { type: "text", text: "Half an ans" });
    state = reduce(state, { type: "reset" });
    state = reduce(state, { type: "text", text: "Full answer [1]." });
    expect(state.text).toBe("Full answer [1].");
  });

  it("clears partial text when the service becomes unavailable", () => {
    const partial = reduce(EMPTY, { type: "text", text: "Half" });
    const state = reduce(partial, { type: "unavailable", reason: "error" });
    expect(state).toMatchObject({ status: "unavailable", text: "", reason: "error" });
  });
});

describe("text formatting", () => {
  it("turns citation markers into pieces", () => {
    expect(splitCitations("Sales rose [1, 2].")).toEqual([
      { kind: "text", text: "Sales rose." },
      { kind: "cite", number: 1 },
      { kind: "cite", number: 2 },
    ]);
  });

  it("recognises list items", () => {
    expect(toBlocks("Intro [1].\n- One [1]\n\n- Two [2]")).toEqual([
      { kind: "paragraph", text: "Intro [1]." },
      { kind: "item", text: "One [1]" },
      { kind: "item", text: "Two [2]" },
    ]);
  });
});
