// Produce a PNG from the SVG that the workflow is about to save.
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const [svg, preview, modules] = process.argv.slice(2);
const resolve = createRequire(path.resolve(modules, '../package.json'));
const { default: sharp } = await import(pathToFileURL(resolve.resolve('sharp')));
await sharp(svg).png().toFile(preview);
