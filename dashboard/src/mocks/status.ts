export const preview = new Set<string>();
export function isPreview(path: string) {
  return preview.has(path);
}
