/** Readable view of a proposal payload: scalars as a list, lists of records as tables. */

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

function isRecord(v: Json): v is { [key: string]: Json } {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function scalar(v: Json): string {
  if (v === null) return "–";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "object") return Array.isArray(v) ? v.map(scalar).join(", ") : JSON.stringify(v);
  return String(v);
}

function humanize(key: string): string {
  const text = key.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const MAX_ROWS = 25;

function RecordTable({ rows }: { rows: { [key: string]: Json }[] }) {
  const columns = [...new Set(rows.flatMap((r) => Object.keys(r)))].slice(0, 8);
  return (
    <div className="overflow-x-auto rounded-md border">
      <table className="w-full text-xs">
        <thead className="bg-muted/60 text-left text-muted-foreground">
          <tr>
            {columns.map((c) => (
              <th key={c} className="px-2 py-1.5 font-medium">
                {humanize(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, MAX_ROWS).map((r, i) => (
            <tr key={i} className="border-t">
              {columns.map((c) => (
                <td key={c} className="max-w-48 truncate px-2 py-1.5" title={scalar(r[c] ?? null)}>
                  {scalar(r[c] ?? null)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > MAX_ROWS && (
        <p className="border-t px-2 py-1.5 text-xs text-muted-foreground">
          {rows.length - MAX_ROWS} more rows not shown
        </p>
      )}
    </div>
  );
}

export function PayloadView({ payload }: { payload: { [key: string]: unknown } }) {
  const entries = Object.entries(payload as { [key: string]: Json });
  const simple = entries.filter(([, v]) => !Array.isArray(v) && !isRecord(v));
  const nested = entries.filter(([, v]) => Array.isArray(v) || isRecord(v));
  return (
    <div className="space-y-4">
      {simple.length > 0 && (
        <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
          {simple.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-muted-foreground">{humanize(k)}</dt>
              <dd className="break-words">{scalar(v)}</dd>
            </div>
          ))}
        </dl>
      )}
      {nested.map(([k, v]) => (
        <div key={k} className="space-y-1.5">
          <p className="text-sm font-medium">{humanize(k)}</p>
          {Array.isArray(v) && v.every(isRecord) && v.length > 0 ? (
            <RecordTable rows={v as { [key: string]: Json }[]} />
          ) : isRecord(v) ? (
            <PayloadView payload={v} />
          ) : (
            <p className="text-sm">{scalar(v)}</p>
          )}
        </div>
      ))}
    </div>
  );
}
