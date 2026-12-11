import { ArrowDown, ArrowUp, Search } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { EmptyState } from "@/components/page";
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
  pageSize = 50,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  searchPlaceholder?: string;
  toolbar?: ReactNode;
  empty?: string;
  initialSort?: { key: string; desc?: boolean };
  pageSize?: number;
}) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState(initialSort ?? null);
  const [limit, setLimit] = useState(pageSize);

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
                onChange={(e) => setQuery(e.target.value)}
                placeholder={searchPlaceholder}
                className="pl-8"
              />
            </label>
          )}
          {toolbar}
          <span className="ml-auto text-xs text-muted-foreground">
            {shown.length === rows.length ? `${rows.length} rows` : `${shown.length} of ${rows.length}`}
          </span>
        </div>
      )}
      {shown.length === 0 ? (
        <EmptyState title={query ? "No matches" : empty} />
      ) : (
        <div className="rounded-lg border bg-card">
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
              {shown.slice(0, limit).map((row) => (
                <TableRow key={rowKey(row)}>
                  {columns.map((c) => (
                    <TableCell key={c.key} className={cn(c.className)}>
                      {c.cell ? c.cell(row) : String(read(row, c) ?? "")}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {shown.length > limit && (
            <button
              type="button"
              className="w-full border-t py-2 text-sm text-primary hover:bg-muted/50"
              onClick={() => setLimit((n) => n + pageSize)}
            >
              Show {Math.min(pageSize, shown.length - limit)} more
            </button>
          )}
        </div>
      )}
    </div>
  );
}
