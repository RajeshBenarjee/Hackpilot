import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, Search } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { EmptyState } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

export interface Column<T> {
  key: string;
  header: string;
  /** Value used for sorting and search; defaults to row[key]. */
  value?: (row: T) => string | number | boolean | null | undefined;
  cell?: (row: T) => ReactNode;
  className?: string;
  sortable?: boolean;
}

function read<T>(row: T, col: Column<T>): string | number | boolean | null | undefined {
  if (col.value) return col.value(row);
  return (row as Record<string, unknown>)[col.key] as string | number | undefined;
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  searchPlaceholder,
  toolbar,
  empty = "Nothing here yet.",
  initialSort,
  pageSize = 25,
  initialQuery = "",
  onRowClick,
  exportName,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  searchPlaceholder?: string;
  toolbar?: ReactNode;
  empty?: string;
  initialSort?: { key: string; desc?: boolean };
  pageSize?: number;
  /** Search text to start with (e.g. from a ?q= link). */
  initialQuery?: string;
  /** Makes rows clickable (and keyboard-activatable). */
  onRowClick?: (row: T) => void;
  /** Adds an "Export CSV" button; the file is the filtered, sorted rows. */
  exportName?: string;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [sort, setSort] = useState(initialSort ?? null);
  const [page, setPage] = useState(0);

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    let found = needle
      ? rows.filter((r) => columns.some((c) => String(read(r, c) ?? "").toLowerCase().includes(needle)))
      : rows;
    const col = sort && columns.find((c) => c.key === sort.key);
    if (col && sort) {
      found = [...found].sort((a, b) => {
        const x = read(a, col) ?? "";
        const y = read(b, col) ?? "";
        const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
        return sort.desc ? -order : order;
      });
    }
    return found;
  }, [rows, columns, query, sort]);

  const pages = Math.max(1, Math.ceil(shown.length / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = shown.slice(current * pageSize, (current + 1) * pageSize);

  const exportCsv = () => {
    const cell = (v: unknown) => {
      const text = String(v ?? "");
      return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    };
    const lines = [columns.map((c) => cell(c.header)).join(",")];
    for (const r of shown) lines.push(columns.map((c) => cell(read(r, c))).join(","));
    const url = URL.createObjectURL(new Blob([`${lines.join("\n")}\n`], { type: "text/csv" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `${exportName}.csv` });
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3">
      {(searchPlaceholder || toolbar) && (
        <div className="flex flex-wrap items-center gap-2">
          {searchPlaceholder && (
            <label className="relative w-full max-w-xs">
              <span className="sr-only">{searchPlaceholder}</span>
              <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(0);
                }}
                placeholder={searchPlaceholder}
                className="pl-8"
              />
            </label>
          )}
          {toolbar}
          <span className="ml-auto text-xs text-muted-foreground">
            {shown.length === rows.length ? `${rows.length} rows` : `${shown.length} of ${rows.length}`}
          </span>
          {exportName && (
            <Button variant="outline" size="sm" onClick={exportCsv} disabled={shown.length === 0}>
              <Download /> Export CSV
            </Button>
          )}
        </div>
      )}
      {shown.length === 0 ? (
        <EmptyState title={query ? "No matches" : empty} />
      ) : (
        <div className="overflow-hidden rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                {columns.map((c) => {
                  const active = sort?.key === c.key;
                  return (
                    <TableHead key={c.key} className={c.className} aria-sort={active ? (sort?.desc ? "descending" : "ascending") : undefined}>
                      {c.sortable === false ? (
                        c.header
                      ) : (
                        <button
                          type="button"
                          className="inline-flex items-center gap-1 hover:text-foreground"
                          onClick={() => setSort({ key: c.key, desc: active ? !sort?.desc : false })}
                        >
                          {c.header}
                          {active && (sort?.desc ? <ArrowDown className="size-3" /> : <ArrowUp className="size-3" />)}
                        </button>
                      )}
                    </TableHead>
                  );
                })}
              </TableRow>
            </TableHeader>
            <TableBody>
              {visible.map((row) => (
                <TableRow
                  key={rowKey(row)}
                  className={cn(onRowClick && "cursor-pointer")}
                  tabIndex={onRowClick ? 0 : undefined}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  onKeyDown={
                    onRowClick
                      ? (e) => {
                          if (e.key === "Enter") onRowClick(row);
                        }
                      : undefined
                  }
                >
                  {columns.map((c) => (
                    <TableCell key={c.key} className={cn(c.className)}>
                      {c.cell ? c.cell(row) : String(read(row, c) ?? "")}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {pages > 1 && (
            <div className="flex items-center justify-between gap-2 border-t px-3 py-2 text-xs text-muted-foreground">
              <span className="tabular-nums">
                {current * pageSize + 1}–{Math.min(shown.length, (current + 1) * pageSize)} of {shown.length}
              </span>
              <span className="flex items-center gap-1">
                <Button variant="ghost" size="icon" className="size-7" onClick={() => setPage(current - 1)} disabled={current === 0} aria-label="Previous page">
                  <ChevronLeft />
                </Button>
                <span className="tabular-nums">
                  Page {current + 1} of {pages}
                </span>
                <Button variant="ghost" size="icon" className="size-7" onClick={() => setPage(current + 1)} disabled={current >= pages - 1} aria-label="Next page">
                  <ChevronRight />
                </Button>
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
