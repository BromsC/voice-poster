// Lets `node --test tools/shape/` run every tools/shape/*.test.mjs (Node resolves the directory to this file).
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');
(async () => {
  for (const f of fs.readdirSync(__dirname).filter(f => f.endsWith('.test.mjs')).sort()) await import(pathToFileURL(path.join(__dirname, f)).href);
})();
