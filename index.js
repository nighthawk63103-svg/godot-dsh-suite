import { readFileSync } from "node:fs";
const manifest = JSON.parse(readFileSync(new URL("./plugin.json", import.meta.url), "utf8"));
export default manifest;
