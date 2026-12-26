"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";
import { type AnswerState, EMPTY, readEvents, reduce } from "@/lib/answer";
import type { Info, Source } from "@/lib/types";
import { Answer } from "./answer";
import { SourceDialog } from "./source-dialog";

const MAX_LENGTH = 400;

export function Asker() {
  const [info, setInfo] = useState<Info>({ reports: [], examples: [] });
  const [question, setQuestion] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [asked, setAsked] = useState("");
  const [answer, setAnswer] = useState<AnswerState | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/info", { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : Promise.reject(response.status)))
      .then((data: Info) => setInfo(data))
      .catch(() => {}); // the form still works without the filter and examples
    return () => {
      controller.abort();
      request.current?.abort();
    };
  }, []);

  async function ask(text: string, reports: string[]) {
    const trimmed = text.trim();
    if (trimmed.length < 3) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setAsked(trimmed);
    let state = EMPTY;
    setAnswer(state);
    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: trimmed, reports }),
        signal: controller.signal,
      });
      if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`);
      for await (const event of readEvents(response.body)) {
        state = reduce(state, event);
        setAnswer(state);
      }
      // The connection closed before the server said how it ended.
      if (state.status === "searching" || state.status === "writing") throw new Error("cut off");
    } catch {
      if (!controller.signal.aborted) {
        setAnswer(reduce(state, { type: "unavailable", reason: "error" }));
      }
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask(question, selected);
  }

  function toggle(id: string) {
    setSelected((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  }

  const busy = answer?.status === "searching" || answer?.status === "writing";

  return (
    <>
      <form onSubmit={submit} className="mt-8 rounded-xl border border-line bg-card p-4 sm:p-5">
        <label htmlFor="question" className="font-medium">
          Your question
        </label>
        <textarea
          id="question"
          rows={2}
          maxLength={MAX_LENGTH}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              if (!busy) void ask(question, selected);
            }
          }}
          placeholder="What were Apple’s total net sales?"
          className="mt-2 block w-full resize-y rounded-lg border border-line bg-paper px-3 py-2 text-base placeholder:text-muted"
        />
        {info.reports.length > 0 && (
          <fieldset className="mt-4">
            <legend className="text-sm text-muted">
              {selected.length === 0 ? "Search in all reports, or choose:" : "Search only in:"}
            </legend>
            <div className="mt-2 flex flex-wrap gap-2">
              {info.reports.map((report) => (
                <label
                  key={report.id}
                  title={report.title}
                  className="flex min-h-11 cursor-pointer items-center rounded-lg border border-line px-3 text-sm select-none has-checked:border-accent has-checked:bg-accent-soft has-focus-visible:outline-2 has-focus-visible:outline-accent"
                >
                  <input
                    type="checkbox"
                    className="mr-2 accent-(--accent)"
                    checked={selected.includes(report.id)}
                    onChange={() => toggle(report.id)}
                  />
                  {report.company}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <button
          type="submit"
          disabled={busy || question.trim().length < 3}
          className="mt-4 min-h-11 w-full rounded-lg bg-accent px-5 font-medium text-on-accent disabled:opacity-50 sm:w-auto"
        >
          {busy ? "Working…" : "Ask"}
        </button>
      </form>

      {answer && <Answer question={asked} answer={answer} onOpen={setSource} />}

      {info.examples.length > 0 && (
        <section className="mt-10">
          <h2 className="font-medium">Example questions</h2>
          <ul className="mt-2 divide-y divide-line border-y border-line">
            {info.examples.map((example) => (
              <li key={example}>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setQuestion(example);
                    setSelected([]);
                    void ask(example, []);
                  }}
                  className="min-h-11 w-full py-2 text-left text-accent hover:underline disabled:opacity-50"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <SourceDialog source={source} onClose={() => setSource(null)} />
    </>
  );
}
