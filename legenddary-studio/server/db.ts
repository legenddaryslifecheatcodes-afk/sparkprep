import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { DatabaseSync } from 'node:sqlite';
import { DB_PATH, ensureDataDirs } from './config.js';

ensureDataDirs();

export const db = new DatabaseSync(DB_PATH);
db.exec('PRAGMA journal_mode = WAL;');
db.exec('PRAGMA foreign_keys = ON;');

const schemaPath = fileURLToPath(new URL('./db/schema.sql', import.meta.url));
db.exec(fs.readFileSync(schemaPath, 'utf8'));

// Older databases were created before private demo accounts existed.
const userColumns = db.prepare('PRAGMA table_info(users)').all() as { name: string }[];
if (!userColumns.some((column) => column.name === 'is_demo')) {
  db.exec('ALTER TABLE users ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0;');
}

export type SqlParam = string | number | null;

export function run(sql: string, ...params: SqlParam[]) {
  return db.prepare(sql).run(...params);
}

export function get<T>(sql: string, ...params: SqlParam[]): T | undefined {
  return db.prepare(sql).get(...params) as T | undefined;
}

export function all<T>(sql: string, ...params: SqlParam[]): T[] {
  return db.prepare(sql).all(...params) as T[];
}
