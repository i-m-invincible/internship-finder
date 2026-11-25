const backend = URL.parse(process.env.FASTAPI_ORIGIN ?? '');

if (
  !backend || backend.protocol !== 'https:' ||
  backend.username || backend.password || backend.pathname !== '/' || backend.search || backend.hash
) {
  throw new Error('Set FASTAPI_ORIGIN to the HTTPS origin of the FastAPI service.');
}

export const config = {
  framework: null,
  installCommand: 'npm ci',
  buildCommand: 'npm run build',
  outputDirectory: 'out',
  rewrites: [{ source: '/api/:path*', destination: `${backend.origin}/api/:path*` }],
  headers: [{
    source: '/api/:path*',
    headers: [{ key: 'x-vercel-enable-rewrite-caching', value: '0' }],
  }],
};
