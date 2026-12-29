import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';

const root = fileURLToPath(new URL('./public/', import.meta.url));
const providers = {
  ollama: { base: process.env.OLLAMA_URL || 'http://127.0.0.1:11434', kind: 'ollama' },
  gateway: { base: process.env.GATEWAY_URL || 'http://127.0.0.1:3001/v1', key: process.env.GATEWAY_API_KEY, kind: 'openai' },
  openai: { base: process.env.OPENAI_BASE_URL || 'https://api.openai.com/v1', key: process.env.OPENAI_API_KEY, kind: 'openai' }
};
const configured = (id) => id !== 'openai' || Boolean(providers.openai.key || process.env.OPENAI_BASE_URL);
const json = (res, code, data) => {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(data));
};
const headers = p => ({ 'Content-Type': 'application/json', ...(p.key ? { Authorization: 'Bearer ' + p.key } : {}) });
function endpoint(p, path) { return p.base.replace(/\/+$/, '') + path; }

async function body(req) {
  const chunks = [];
  let bytes = 0;
  for await (const part of req) {
    bytes += part.length;
    if (bytes > 1_000_000) throw new Error('Request exceeds 1 MB.');
    chunks.push(part);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}
function trustedOrigin(req) {
  const origin = req.headers.origin;
  if (!origin) return true;
  try { return new URL(origin).host === req.headers.host; } catch { return false; }
}

export function makeServer() {
  return createServer(async (req, res) => {
    const url = new URL(req.url, 'http://localhost');
    const pName = url.searchParams.get('provider') || 'ollama';
    try {
      if (url.pathname.startsWith('/api/') && !trustedOrigin(req)) return json(res, 403, { error: 'Cross-origin requests are not allowed.' });
      if (req.method === 'GET' && url.pathname === '/api/health') return json(res, 200, { status: 'ok', providers: Object.keys(providers).filter(configured) });
      if (req.method === 'GET' && url.pathname === '/api/models') {
        const p = providers[pName];
        if (!p || !configured(pName)) return json(res, 400, { error: 'Provider not configured.' });
        const upstream = await fetch(endpoint(p, p.kind === 'ollama' ? '/api/tags' : '/models'), { headers: headers(p), signal: AbortSignal.timeout(7000) });
        if (!upstream.ok) throw new Error('Provider returned HTTP ' + upstream.status);
        const result = await upstream.json();
        const list = p.kind === 'ollama' ? (result.models || []).map(x => x.name) : (result.data || []).map(x => x.id);
        return json(res, 200, { models: list.filter(x => typeof x === 'string') });
      }
      if (req.method === 'POST' && url.pathname === '/api/chat') {
        const data = await body(req);
        const p = providers[data.provider];
        if (!p || !configured(data.provider)) return json(res, 400, { error: 'Provider not configured.' });
        if (typeof data.model !== 'string' || !data.model.trim() || !Array.isArray(data.messages) || data.messages.length > 100 ||
            data.messages.some(m => !['user','assistant'].includes(m?.role) || typeof m.content !== 'string')) {
          return json(res, 400, { error: 'Invalid model or conversation.' });
        }
        const presets = {
          chat: 'You are Menitue, a helpful and honest AI assistant.',
          code: 'You are Menitue, a careful software engineering assistant. Explain and test your approach.',
          think: 'You are Menitue. Give a well-structured answer with concise reasoning and note uncertainties.',
          create: 'You are Menitue, a creative collaborator. Offer original, useful ideas.'
        };
        const messages = [{ role: 'system', content: presets[data.mode] || presets.chat }, ...data.messages];
        const controller = new AbortController();
        res.on('close', () => controller.abort());
        const timer = setTimeout(() => controller.abort(), 180_000);
        try {
          const upstream = await fetch(endpoint(p, p.kind === 'ollama' ? '/api/chat' : '/chat/completions'), {
            method: 'POST', headers: headers(p), body: JSON.stringify({ model: data.model, messages, stream: true }), signal: controller.signal
          });
          if (!upstream.ok) return json(res, 502, { error: 'Provider returned HTTP ' + upstream.status + '. Verify model and configuration.' });
          res.writeHead(200, { 'Content-Type': 'application/x-ndjson; charset=utf-8', 'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no' });
          const decoder = new TextDecoder();
          let pending = '';
          function line(raw) {
            raw = raw.trim();
            if (!raw || raw.startsWith(':')) return;
            if (p.kind === 'openai') {
              if (!raw.startsWith('data:')) return;
              raw = raw.slice(5).trim();
              if (raw === '[DONE]') return;
            }
            let item; try { item = JSON.parse(raw); } catch { return; }
            if (item.error) throw new Error('Provider streaming error.');
            const token = p.kind === 'ollama' ? item.message?.content : item.choices?.[0]?.delta?.content;
            if (typeof token === 'string' && token) res.write(JSON.stringify({ token }) + '\n');
          }
          for await (const chunk of upstream.body) {
            pending += decoder.decode(chunk, { stream: true });
            const lines = pending.split('\n'); pending = lines.pop();
            for (const raw of lines) line(raw);
          }
          pending += decoder.decode(); if (pending) line(pending);
          res.end(JSON.stringify({ done: true }) + '\n');
        } finally { clearTimeout(timer); }
        return;
      }
      if (req.method !== 'GET') return json(res, 405, { error: 'Method not allowed.' });
      const files = { '/': ['index.html','text/html'], '/style.css': ['style.css','text/css'], '/app.js': ['app.js','text/javascript'], '/provider-client.js': ['provider-client.js','text/javascript'] };
      const spec = files[url.pathname];
      if (!spec) return json(res, 404, { error: 'Not found.' });
      res.writeHead(200, { 'Content-Type': spec[1] + '; charset=utf-8', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer' });
      res.end(await readFile(resolve(root, spec[0])));
    } catch (error) {
      if (res.destroyed) return;
      const msg = error?.name === 'AbortError' ? 'Request stopped or timed out.' : 'Unable to connect to AI provider. Check that it is running and configured.';
      if (res.headersSent) return res.end(JSON.stringify({ error: msg }) + '\n');
      json(res, 502, { error: msg });
    }
  });
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.PORT || 8788);
  makeServer().listen(port, '127.0.0.1', () => console.log('Menitue AI → http://127.0.0.1:' + port));
}

