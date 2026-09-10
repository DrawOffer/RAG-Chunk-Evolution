import { Converter } from "opencc-js/t2cn";

// Presentation only. Never convert packet text before applying its original offsets.
export const simplified = Converter({ from: "t", to: "cn" });
export function sourceSlice(text: string, start = 0, end?: number): string {
  return simplified(Array.from(text).slice(start, end).join(""));
}
