export type Report = {
  id: string;
  company: string;
  ticker: string;
  title: string;
  url: string;
};

export type Source = {
  number: number;
  company: string;
  title: string;
  page: number;
  page_label: string | null;
  section: string;
  kind: "text" | "table";
  text: string;
  url: string;
};

export type SavedAnswer = {
  question: string;
  text: string;
  sources: Source[];
  saved_on: string;
};

export type Info = { reports: Report[]; examples: string[] };

export type AskEvent =
  | { type: "sources"; sources: Source[] }
  | { type: "text"; text: string }
  | { type: "reset" }
  | { type: "not_found"; text: string }
  | { type: "done"; cited: number[]; removed: number }
  | { type: "unavailable"; reason: "visitor_limit" | "daily_limit" | "error" }
  | { type: "saved"; answer: SavedAnswer };
