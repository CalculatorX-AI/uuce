import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const binding = path.join(root, 'sdk/rust/bindings/wasm');
const manifest = ['--manifest-path', path.join(binding, 'Cargo.toml')];
const output = path.resolve(process.argv[2] ?? '.cache/uuce-bindings/wasm');
const cargo = args => execFileSync('cargo', args, {cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit']});
cargo(['build', '--locked', '--release', '--target', 'wasm32-unknown-unknown', ...manifest]);
const {target_directory} = JSON.parse(cargo(['metadata', '--no-deps', '--format-version', '1', ...manifest]));
const binary = path.join(target_directory, 'wasm32-unknown-unknown/release/uuce_wasm.wasm');
mkdirSync(output, {recursive: true});
execFileSync('wasm-bindgen', [binary, '--target', 'web', '--no-typescript', '--out-dir', output], {stdio: 'inherit'});
for (const name of ['index.js', 'node.js', 'package.json']) copyFileSync(path.join(binding, name), path.join(output, name));
copyFileSync(path.join(binding, '../../LICENSE'), path.join(output, 'LICENSE'));
console.log(output);
