// Compact relative date used in lists ("14:05", "вчера", "3д назад", "5 мар").
export function formatShortDate(dateStr: string): string {
  if (!dateStr) return "";
  const date = new Date(dateStr);
  if (Number.isNaN(date.getTime())) return "";
  const now = new Date();
  const days = Math.floor((now.getTime() - date.getTime()) / 86400000);
  if (days <= 0) {
    return date.toLocaleTimeString("ru", { hour: "2-digit", minute: "2-digit" });
  }
  if (days === 1) return "вчера";
  if (days < 7) return `${days}д назад`;
  return date.toLocaleDateString("ru", { day: "numeric", month: "short" });
}

// Russian plural: plural(5, "чат", "чата", "чатов") → "чатов".
export function plural(n: number, one: string, few: string, many: string): string {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
  return many;
}
