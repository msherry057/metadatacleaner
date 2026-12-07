export const DEFAULT_TABLE_PAGE_SIZE = 50;

export const TABLE_PAGE_SIZE_OPTIONS = [50, 100, 250] as const;

export interface PaginatedSlice<T> {
  pageItems: T[];
  currentPage: number;
  pageSize: number;
  totalPages: number;
  totalItems: number;
  startIndex: number;
  endIndex: number;
}

export function paginateItems<T>(
  items: readonly T[],
  requestedPage: number,
  requestedPageSize: number = DEFAULT_TABLE_PAGE_SIZE
): PaginatedSlice<T> {
  const safePageSize =
    Number.isFinite(requestedPageSize) && requestedPageSize > 0
      ? Math.floor(requestedPageSize)
      : DEFAULT_TABLE_PAGE_SIZE;
  const totalItems = items.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / safePageSize));
  const currentPage = Math.min(
    totalPages,
    Math.max(1, Number.isFinite(requestedPage) ? Math.floor(requestedPage) : 1)
  );

  if (totalItems === 0) {
    return {
      pageItems: [],
      currentPage: 1,
      pageSize: safePageSize,
      totalPages: 1,
      totalItems: 0,
      startIndex: 0,
      endIndex: 0,
    };
  }

  const zeroStart = (currentPage - 1) * safePageSize;
  const zeroEnd = Math.min(totalItems, zeroStart + safePageSize);

  return {
    pageItems: items.slice(zeroStart, zeroEnd),
    currentPage,
    pageSize: safePageSize,
    totalPages,
    totalItems,
    startIndex: zeroStart + 1,
    endIndex: zeroEnd,
  };
}
