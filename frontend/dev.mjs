import { createServer, request as httpRequest } from 'node:http';
import { request as httpsRequest } from 'node:https';
import next from 'next';

// Forward Host and Origin together so FastAPI can enforce its cookie-session origin check.
const upstream = new URL(process.env.FASTAPI_ORIGIN || 'http://127.0.0.1:8000');
const forward = upstream.protocol === 'https:' ? httpsRequest : httpRequest;
const hostname = '127.0.0.1';
const port = Number(process.env.PORT || 3000);
const app = next({ dev: true, hostname, port, webpack: true });
await app.prepare();
const handle = app.getRequestHandler();
const server = createServer((req, res) => {
  if (!req.url?.startsWith('/api/')) return handle(req, res);
  const proxy = forward(upstream, {
    method: req.method, path: req.url, headers: req.headers,
  }, (reply) => {
    res.writeHead(reply.statusCode || 502, reply.headers);
    reply.pipe(res);
  });
  proxy.on('error', () => {
    if (!res.headersSent) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ detail: 'The local FastAPI service is unavailable.' }));
    } else {
      res.destroy();
    }
  });
  res.on('close', () => { if (!res.writableEnded) proxy.destroy(); });
  req.pipe(proxy);
});
server.on('upgrade', app.getUpgradeHandler());
server.listen(port, hostname, () => console.log(`Command deck running at http://${hostname}:${port}`));
