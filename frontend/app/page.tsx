import { Asker } from "@/components/asker";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-3xl px-4 pt-10 pb-16 sm:px-6 sm:pt-16">
      <h1 className="font-serif text-3xl font-semibold text-balance sm:text-4xl">
        Annual Report Q&amp;A
      </h1>
      <p className="mt-3 max-w-prose text-muted">
        Ask about a company&rsquo;s annual report. Every sentence in the answer links to the page it
        came from.
      </p>
      <Asker />
      <footer className="mt-16 border-t border-line pt-4 text-sm text-muted">
        <p>
          Answers are written by AI and can be wrong, so check the cited page. This is not investment
          advice.
        </p>
        <p className="mt-2">
          Questions are sent to Google Gemini or Groq, and Google may use them to improve its
          products. Don&rsquo;t include personal information.{" "}
          <a className="underline" href="https://github.com/kaustubh0777/annual-report-qa">
            Source code
          </a>
        </p>
      </footer>
    </main>
  );
}
