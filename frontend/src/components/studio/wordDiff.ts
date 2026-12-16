export interface DiffSegment {
  type: "same" | "added" | "removed";
  text: string;
}

/**
 * Computes a lightweight word-level diff between original and tailored text
 * using longest common subsequence (LCS) on whitespace-delimited tokens.
 */
export function diffWords(original: string, tailored: string): DiffSegment[] {
  const a = original.trim() ? original.trim().split(/\s+/) : [];
  const b = tailored.trim() ? tailored.trim().split(/\s+/) : [];
  const m = a.length;
  const n = b.length;

  const dp: number[][] = Array.from({ length: m + 1 }, () => Array<number>(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] =
        a[i] === b[j] ? 1 + dp[i + 1][j + 1] : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const segments: DiffSegment[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      segments.push({ type: "same", text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      segments.push({ type: "removed", text: a[i] });
      i++;
    } else {
      segments.push({ type: "added", text: b[j] });
      j++;
    }
  }
  while (i < m) {
    segments.push({ type: "removed", text: a[i++] });
  }
  while (j < n) {
    segments.push({ type: "added", text: b[j++] });
  }
  return segments;
}
