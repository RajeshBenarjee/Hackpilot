import type { ReactNode } from "react";

/** **bold** and _italic_ inside a line; everything else is plain text (React escapes it). */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|(?<![\w])_[^_]+_(?![\w]))/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i} className="font-semibold">
        {part.slice(2, -2)}
      </strong>
    ) : part.length > 2 && part.startsWith("_") && part.endsWith("_") ? (
      <em key={i} className="text-muted-foreground">
        {part.slice(1, -1)}
      </em>
    ) : (
      part
    ),
  );
}

const cells = (row: string) =>
  row
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());

/** Renders the small Markdown subset the server's report uses: headings, lists, tables, paragraphs. */
export function Markdown({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i] ?? "";
    if (!line.trim()) {
      i++;
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    if (heading) {
      const level = heading[1]?.length ?? 1;
      const body = inline(heading[2] ?? "");
      out.push(
        level === 1 ? (
          <h2 key={i} className="mb-3 text-lg font-semibold">
            {body}
          </h2>
        ) : (
          <h3 key={i} className="mt-6 mb-2 border-b pb-1.5 text-sm font-semibold">
            {body}
          </h3>
        ),
      );
      i++;
      continue;
    }
    if (line.trim().startsWith("|")) {
      const rows: string[] = [];
      while (i < lines.length && (lines[i] ?? "").trim().startsWith("|")) rows.push(lines[i++] ?? "");
      const [head, , ...body] = rows;
      out.push(
        <div key={`t${i}`} className="my-2 overflow-x-auto rounded-lg border">
          <table className="w-full text-[13px]">
            <thead className="bg-sidebar">
              <tr>
                {cells(head ?? "").map((c, j) => (
                  <th key={j} className="px-3 py-1.5 text-left text-xs font-medium text-muted-foreground">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {body.map((r, k) => (
                <tr key={k} className="border-t">
                  {cells(r).map((c, j) => (
                    <td key={j} className="px-3 py-1.5 tabular-nums">
                      {inline(c)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i] ?? "")) items.push((lines[i++] ?? "").replace(/^\s*[-*]\s+/, ""));
      out.push(
        <ul key={`l${i}`} className="my-2 list-disc space-y-1 pl-5 text-[13px]">
          {items.map((it, j) => (
            <li key={j}>{inline(it)}</li>
          ))}
        </ul>,
      );
      continue;
    }
    out.push(
      <p key={i} className="my-2 text-[13px] leading-relaxed text-[#c9cfdc]">
        {inline(line)}
      </p>,
    );
    i++;
  }
  return <div>{out}</div>;
}
