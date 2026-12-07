export function resolveRovingIndex(
  key: string,
  currentIndex: number,
  totalItems: number
): number | null {
  if (totalItems <= 0) {
    return null;
  }
  const normalizedCurrent =
    currentIndex >= 0 && currentIndex < totalItems ? currentIndex : 0;

  switch (key) {
    case "ArrowRight":
    case "ArrowDown":
      return (normalizedCurrent + 1) % totalItems;
    case "ArrowLeft":
    case "ArrowUp":
      return (normalizedCurrent - 1 + totalItems) % totalItems;
    case "Home":
      return 0;
    case "End":
      return totalItems - 1;
    default:
      return null;
  }
}
