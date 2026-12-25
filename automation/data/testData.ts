import raw from './test-data.json';

type Name = keyof typeof raw;

/** Test data by name. Entries with "env" are login details: read from .env, never written in code. */
export const testData = Object.fromEntries(
  Object.entries<{ env?: string; value?: string }>(raw).map(([name, entry]) => {
    const value = entry.env ? process.env[entry.env] : entry.value;
    if (!value) throw new Error(`Test data ${name} is empty: set it in automation/.env`);
    return [name, value];
  }),
) as Record<Name, string>;
