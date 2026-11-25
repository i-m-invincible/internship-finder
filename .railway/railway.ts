import { defineRailway, preserve, project, service } from 'railway/iac';

export const partial = 'internship-finder';

export default defineRailway(() =>
  project('internship-finder', {
    resources: [service('internship-finder', {
      healthcheck: '/api/health',
      healthcheckTimeout: 120,
      env: {
        FREE_LAUNCH: '1',
        MIGRATE_ON_START: '1',
        AUTO_INGEST: '1',
        WEB_CONCURRENCY: '1',
        DB_POOL_SIZE: '6',
        DB_MAX_OVERFLOW: '4',
        DB_POOL_TIMEOUT: '10',
        DATABASE_URL: preserve(),
        BROWSER_SESSION_SECRET: preserve(),
        MIGRATION_DATABASE_URL: preserve(),
        FRONTEND_ORIGIN: preserve(),
      },
    })],
  }),
);
