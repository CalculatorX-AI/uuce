// Node's fetch does not load a file URL. Read the colocated, packaged WASM once.
import { readFile } from 'node:fs/promises';
import { initialize } from './index.js';

await initialize({ module_or_path: await readFile(new URL('./uuce_wasm_bg.wasm', import.meta.url)) });
export { convertExact, fullSnapshot, Registry } from './index.js';
