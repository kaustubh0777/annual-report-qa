"use client";

import { useEffect, useRef } from "react";
import type { Source } from "@/lib/types";

export function SourceDialog({ source, onClose }: { source: Source | null; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (source) dialog.current?.showModal();
    else dialog.current?.close();
  }, [source]);

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && onClose()}
      aria-labelledby="source-title"
      className="source rounded-t-2xl bg-card text-ink md:rounded-none"
    >
      {source && (
        <div className="flex max-h-[inherit] flex-col p-5 md:h-full">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 id="source-title" className="font-serif text-xl font-semibold">
                {source.company}, page {source.page}
              </h2>
              <p className="mt-1 text-sm text-muted">
                {source.title}
                {source.page_label && source.page_label !== String(source.page) && (
                  <> (page {source.page} of the PDF, printed as {source.page_label})</>
                )}
              </p>
              <p className="text-sm text-muted">{source.section}</p>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="min-h-11 shrink-0 rounded-lg border border-line px-4 text-sm"
            >
              Close
            </button>
          </div>
          <div className="mt-4 min-h-0 flex-1 overflow-auto border-y border-line py-4 text-[0.95rem]">
            <Passage text={source.text} />
          </div>
          <a
            href={source.url}
            target="_blank"
            rel="noreferrer"
            className="mt-4 flex min-h-11 items-center justify-center rounded-lg bg-accent px-5 font-medium text-on-accent"
          >
            Open the PDF at this page
          </a>
        </div>
      )}
    </dialog>
  );
}

/** Lines holding " | " are table rows; other lines are the report's own text. */
function Passage({ text }: { text: string }) {
  const groups: { table: boolean; lines: string[] }[] = [];
  for (const line of text.split("\n")) {
    const table = line.includes(" | ") || line.startsWith("| ");
    const last = groups.at(-1);
    if (last && last.table === table) last.lines.push(line);
    else groups.push({ table, lines: [line] });
  }
  return groups.map((group, i) =>
    group.table ? (
      <table key={i} className="my-2 w-full border-collapse tabular-nums">
        <tbody>
          {group.lines.map((line, j) => {
            const [label, ...values] = line.replace(/^\| /, " | ").split(" | ");
            return (
              <tr key={j} className="border-b border-line">
                <th scope="row" className="py-1.5 pr-3 text-left font-normal">
                  {label}
                </th>
                {values.map((value, k) => (
                  <td key={k} className="py-1.5 pl-3 text-right whitespace-nowrap">
                    {value}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    ) : (
      <p key={i} className="leading-relaxed whitespace-pre-line">
        {group.lines.join("\n")}
      </p>
    ),
  );
}
