// Injects the server-rendered page into dist/index.html. Run after `vite build` and the SSR build.
import { readFileSync, writeFileSync, rmSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const { render } = await import(pathToFileURL(resolve('dist-ssr/entry-server.js')).href)
const file = resolve('dist/index.html')
const html = readFileSync(file, 'utf8')
if (!html.includes('<!--app-->')) throw new Error('dist/index.html has no <!--app--> placeholder')
const body = render()
writeFileSync(file, html.replace('<!--app-->', body))
rmSync('dist-ssr', { recursive: true, force: true })
console.log(`prerendered ${body.length.toLocaleString()} characters into dist/index.html`)
