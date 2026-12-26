import { readFileSync } from "node:fs";
export const name = "godot4-ai-toolkit";
export function apply(ctx) {}
export default JSON.parse(readFileSync(new URL("./plugin.json", import.meta.url), "utf8"));
