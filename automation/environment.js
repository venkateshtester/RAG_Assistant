const fs = require('fs');
const path = require('path');
const { parse } = require('dotenv');

/**
 * Puts BASE_URL and the login details of the chosen environment into process.env.
 * TEST_ENV=uat uses .env.uat; without a name .env is used. The agents have the same rules in
 * src/rag_assistant/environment.py: a named environment takes nothing from another one.
 */
module.exports = function useEnvironment(root = __dirname) {
  const read = (file) => (fs.existsSync(path.join(root, file)) ? parse(fs.readFileSync(path.join(root, file))) : undefined);
  const usual = read('.env') ?? {};
  const own = (usual.TEST_ENV ?? '').trim().toLowerCase();
  const name = (process.env.TEST_ENV || own).trim().toLowerCase();
  if (!name) {
    for (const [key, value] of Object.entries(usual)) process.env[key] ??= value;
    return name;
  }
  if (!/^[a-z0-9][a-z0-9_-]*$/.test(name) || name === 'example') throw new Error(`TEST_ENV is "${name}": use a short name such as dev, sit or uat`);
  const values = read(`.env.${name}`) ?? (own === name ? usual : undefined);
  if (!values && !process.env.BASE_URL) throw new Error(`There are no settings for the environment "${name}": create automation/.env.${name}`);
  for (const [key, value] of Object.entries(values ?? {})) {
    if (key === 'TEST_ENV') continue;
    if (process.env[key] !== undefined && process.env[key] !== value && process.env[key] !== usual[key]) {
      throw new Error(`${key} of the environment "${name}" differs from the variable ${key} of this terminal: remove one of them`);
    }
    process.env[key] = value;
  }
  process.env.TEST_ENV = name;
  return name;
};
