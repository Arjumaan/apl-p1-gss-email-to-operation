import fs from "node:fs/promises";
import { dirname } from "node:path";
import openapiTS, { astToString } from "openapi-typescript";
const url = process.env.OPENAPI_URL || "http://localhost:8000/openapi.json";
const ast = await openapiTS(new URL(url));
const output = process.env.OUTPUT_PATH || "src/api/schema.d.ts";
await fs.mkdir(dirname(output), { recursive: true });
await fs.writeFile(output, astToString(ast));
console.log("Generated " + output + " from " + url);
