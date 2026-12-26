import { type AnswerState, type Block, splitCitations, toBlocks } from "@/lib/answer";
import type { Source } from "@/lib/types";

type Props = {
  question: string;
  answer: AnswerState;
  onOpen: (source: Source) => void;
};

const REASONS = {
  visitor_limit: "You’ve used today’s questions. The limit resets at midnight Pacific time.",
  daily_limit:
    "This free app has reached its daily limit. It resets at midnight Pacific time.",
  error: "Something went wrong and the question couldn’t be answered. Try again in a minute.",
};

export function Answer({ question, answer, onOpen }: Props) {
  const { status, sources, text, saved, removed, reason } = answer;
  const cited = sources.filter((s) =>
    splitCitations(text).some((p) => p.kind === "cite" && p.number === s.number),
  );

  return (
    <section aria-label="Answer" aria-busy={status === "searching" || status === "writing"}>
      <h2 className="mt-10 font-serif text-2xl font-semibold wrap-break-word">{question}</h2>
      <div aria-live="polite" className="mt-3">
        {status === "searching" && <p className="text-muted">Searching the reports…</p>}
        {status === "writing" && !text && (
          <p className="text-muted">Reading {sources.length} passages…</p>
        )}
        {status === "not_found" && (
          <>
            <p className="text-lg font-medium">Not found in these reports</p>
            <p className="mt-1 text-muted">
              The passages found don&rsquo;t answer this. Try naming the company, or using the
              wording a report would use.
            </p>
          </>
        )}
        {status === "unavailable" && reason && (
          <p className="rounded-lg bg-warn-soft px-3 py-2 text-warn">{REASONS[reason]}</p>
        )}
        {saved && (
          <p className="mt-3 text-sm text-muted">
            This is a saved answer from {saved.saved_on}, not a live one.
          </p>
        )}
        {text && (
          <div className="mt-3 space-y-3 text-lg leading-relaxed">
            {groupItems(toBlocks(text)).map((group, i) =>
              group[0].kind === "item" ? (
                <ul key={i} className="list-disc space-y-2 pl-5">
                  {group.map((block, j) => (
                    <li key={j}>
                      <Cited text={block.text} sources={sources} onOpen={onOpen} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p key={i}>
                  <Cited text={group[0].text} sources={sources} onOpen={onOpen} />
                </p>
              ),
            )}
          </div>
        )}
        {status === "done" && removed > 0 && (
          <p className="mt-3 text-sm text-muted">
            {removed === 1 ? "One sentence was" : `${removed} sentences were`} left out because the
            cited page didn&rsquo;t support {removed === 1 ? "it" : "them"}.
          </p>
        )}
      </div>
      {cited.length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-medium text-muted">Sources</h3>
          <ul className="mt-2 divide-y divide-line border-y border-line">
            {cited.map((source) => (
              <li key={source.number}>
                <button
                  type="button"
                  onClick={() => onOpen(source)}
                  className="group w-full py-3 text-left"
                >
                  <span className="font-medium text-accent group-hover:underline">
                    {source.company}, page {source.page}
                  </span>
                  <span className="block text-sm text-muted">{source.section}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function groupItems(blocks: Block[]): Block[][] {
  const groups: Block[][] = [];
  for (const block of blocks) {
    const last = groups.at(-1);
    if (block.kind === "item" && last?.[0].kind === "item") last.push(block);
    else groups.push([block]);
  }
  return groups;
}

function Cited({ text, sources, onOpen }: { text: string } & Pick<Props, "onOpen"> & { sources: Source[] }) {
  return splitCitations(text).map((piece, i) => {
    if (piece.kind === "text") return <span key={i}>{piece.text}</span>;
    const source = sources.find((s) => s.number === piece.number);
    if (!source) return null;
    return (
      <button
        key={i}
        type="button"
        onClick={() => onOpen(source)}
        aria-label={`Open source: ${source.company}, page ${source.page}`}
        className="relative ml-1.5 rounded bg-accent-soft px-1.5 py-0.5 align-baseline text-sm font-medium whitespace-nowrap text-accent after:absolute after:-inset-y-2 after:inset-x-0 hover:underline"
      >
        {source.company} p.&nbsp;{source.page}
      </button>
    );
  });
}
