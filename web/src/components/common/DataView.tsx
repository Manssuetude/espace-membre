import { useMemo, useState, type ReactNode } from "react";
import { cx } from "./cx";
import { Select, TextField } from "./Field";
import { EmptyState, ErrorState, LoadingState } from "./States";
import { compare, normalize, type SortValue } from "./dataSort";

export type { SortValue };
export type SortDirection = "asc" | "desc";

export interface DataColumn<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  /** Makes the column sortable. */
  sortValue?: (row: T) => SortValue;
  /** Adds a filter list for this column; value(row) must be one of the options' values. */
  filter?: { options: { value: string; label: string }[]; value: (row: T) => string; allLabel?: string };
  /** Title of the card on a phone (the first column otherwise). */
  cardTitle?: boolean;
  /** Not shown in the card on a phone. */
  hideOnCard?: boolean;
  /** Classes of the table cell, for example text-right. */
  className?: string;
}

export interface DataViewLabels {
  search: string;
  searchPlaceholder: string;
  sortBy: string;
  ascending: string;
  descending: string;
  results: (count: number) => string;
  noResultTitle: string;
  noResultDescription: string;
}

const defaultLabels: DataViewLabels = {
  search: "Rechercher",
  searchPlaceholder: "Rechercher…",
  sortBy: "Trier par",
  ascending: "croissant",
  descending: "décroissant",
  results: (count) => (count <= 1 ? `${count} résultat` : `${count} résultats`),
  noResultTitle: "Aucun résultat",
  noResultDescription: "Modifiez la recherche ou les filtres.",
};

export interface DataViewProps<T> {
  /** Used in the ids of the search and filter fields. */
  id: string;
  rows: T[];
  columns: DataColumn<T>[];
  getRowId: (row: T) => string;
  /** Enables the search box: the text of a row that the search looks in. */
  searchText?: (row: T) => string;
  initialSort?: { key: string; direction: SortDirection };
  onRowClick?: (row: T) => void;
  loading?: boolean;
  /** Shows the error state in place of the data. */
  error?: ReactNode;
  onRetry?: () => void;
  /** Shown when there is no row at all (not when the filters hide them all). */
  empty?: { title: ReactNode; description?: ReactNode; action?: ReactNode; icon?: ReactNode };
  /** Name of the table for screen readers. */
  caption: string;
  labels?: Partial<DataViewLabels>;
  className?: string;
}

/**
 * One data set, two layouts: a sortable, filterable table from the md breakpoint, a list of
 * cards below it (phone), with the same search, filters and sort. Loading, error and empty
 * states are built in.
 */
export function DataView<T>({
  id,
  rows,
  columns,
  getRowId,
  searchText,
  initialSort,
  onRowClick,
  loading = false,
  error,
  onRetry,
  empty,
  caption,
  labels: labelsProp,
  className,
}: DataViewProps<T>) {
  const labels = { ...defaultLabels, ...labelsProp };
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [sort, setSort] = useState(initialSort);

  const sortable = columns.filter((column) => column.sortValue);
  const filterable = columns.filter((column) => column.filter);
  const titleColumn = columns.find((column) => column.cardTitle) ?? columns[0];

  const visibleRows = useMemo(() => {
    const needle = normalize(query);
    const kept = rows.filter((row) => {
      if (needle && searchText && !normalize(searchText(row)).includes(needle)) return false;
      return filterable.every((column) => {
        const wanted = filters[column.key];
        return !wanted || column.filter!.value(row) === wanted;
      });
    });
    const sortColumn = sort && columns.find((column) => column.key === sort.key);
    if (!sort || !sortColumn?.sortValue) return kept;
    const factor = sort.direction === "asc" ? 1 : -1;
    return [...kept].sort((a, b) => factor * compare(sortColumn.sortValue!(a), sortColumn.sortValue!(b)));
  }, [rows, query, filters, sort, columns, filterable, searchText]);

  const toggleSort = (key: string) =>
    setSort((current) =>
      current?.key === key
        ? { key, direction: current.direction === "asc" ? "desc" : "asc" }
        : { key, direction: "asc" },
    );

  if (error) return <ErrorState description={error} onRetry={onRetry} className={className} />;
  if (loading) return <LoadingState className={className} />;
  if (rows.length === 0 && empty) return <EmptyState {...empty} className={className} />;

  const sortChoice = sort ? `${sort.key}:${sort.direction}` : "";

  return (
    <div className={cx("font-ui", className)}>
      {(searchText || filterable.length > 0 || sortable.length > 0) && (
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {searchText && (
            <TextField
              id={`${id}-search`}
              type="search"
              label={labels.search}
              placeholder={labels.searchPlaceholder}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          )}
          {filterable.map((column) => (
            <Select
              key={column.key}
              id={`${id}-filter-${column.key}`}
              label={column.header}
              placeholder={column.filter!.allLabel ?? "Tous"}
              options={column.filter!.options}
              value={filters[column.key] ?? ""}
              onChange={(event) => setFilters((current) => ({ ...current, [column.key]: event.target.value }))}
            />
          ))}
          {sortable.length > 0 && (
            // The table sorts by its headers; the cards have none, so a phone gets this list.
            <Select
              id={`${id}-sort`}
              className="md:hidden"
              label={labels.sortBy}
              placeholder="—"
              value={sortChoice}
              options={sortable.flatMap((column) => [
                { value: `${column.key}:asc`, label: `${column.header} (${labels.ascending})` },
                { value: `${column.key}:desc`, label: `${column.header} (${labels.descending})` },
              ])}
              onChange={(event) => {
                const [key, direction] = event.target.value.split(":");
                setSort(key ? { key, direction: direction as SortDirection } : undefined);
              }}
            />
          )}
        </div>
      )}

      <p className="mb-2 text-xs text-ui-text-muted" aria-live="polite">
        {labels.results(visibleRows.length)}
      </p>

      {visibleRows.length === 0 ? (
        <EmptyState title={labels.noResultTitle} description={labels.noResultDescription} />
      ) : (
        <>
          <div className="hidden overflow-x-auto rounded-ui border border-ui-border md:block">
            <table className="w-full text-left text-sm" data-testid={`${id}-table`}>
              <caption className="sr-only">{caption}</caption>
              <thead className="bg-ui-surface-muted text-xs uppercase text-ui-text-muted">
                <tr>
                  {columns.map((column) => {
                    const active = sort?.key === column.key;
                    const ariaSort = active ? (sort!.direction === "asc" ? "ascending" : "descending") : undefined;
                    return (
                      <th
                        key={column.key}
                        scope="col"
                        aria-sort={ariaSort}
                        className={cx("px-4 py-2 font-semibold", column.className)}
                      >
                        {column.sortValue ? (
                          <button
                            type="button"
                            onClick={() => toggleSort(column.key)}
                            className="inline-flex min-h-target items-center gap-1 uppercase hover:text-ui-text focus:outline-none focus-visible:ring-2 focus-visible:ring-ui-primary/40"
                          >
                            {column.header}
                            <span aria-hidden="true">{active ? (sort!.direction === "asc" ? "▲" : "▼") : "↕"}</span>
                          </button>
                        ) : (
                          column.header
                        )}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-ui-border bg-ui-surface">
                {visibleRows.map((row) => (
                  <tr
                    key={getRowId(row)}
                    onClick={onRowClick ? () => onRowClick(row) : undefined}
                    className={cx(onRowClick && "cursor-pointer hover:bg-ui-surface-muted")}
                  >
                    {columns.map((column) => (
                      <td key={column.key} className={cx("px-4 py-3 text-ui-text", column.className)}>
                        {column.render(row)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="space-y-3 md:hidden" aria-label={caption} data-testid={`${id}-cards`}>
            {visibleRows.map((row) => {
              const body = (
                <>
                  <div className="font-semibold text-ui-text" data-card-title="">
                    {titleColumn.render(row)}
                  </div>
                  <dl className="mt-2 grid grid-cols-[auto,1fr] gap-x-3 gap-y-1 text-sm">
                    {columns
                      .filter((column) => column !== titleColumn && !column.hideOnCard)
                      .map((column) => (
                        <div key={column.key} className="contents">
                          <dt className="text-ui-text-muted">{column.header}</dt>
                          <dd className="min-w-0 text-ui-text">{column.render(row)}</dd>
                        </div>
                      ))}
                  </dl>
                </>
              );
              return (
                <li key={getRowId(row)} className="rounded-ui border border-ui-border bg-ui-surface">
                  {onRowClick ? (
                    <button
                      type="button"
                      onClick={() => onRowClick(row)}
                      className="block w-full min-h-target p-4 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-ui-primary/40"
                    >
                      {body}
                    </button>
                  ) : (
                    <div className="p-4">{body}</div>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}
