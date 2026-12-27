import type { Download, Frame, Page } from '@playwright/test';
import { spawnSync } from 'child_process';
import { existsSync, mkdirSync, readFileSync, rmSync } from 'fs';
import path from 'path';

export interface Comparison {
  /** Columns of the page that must match. */
  columns: string[];
  /** The column that identifies a row, such as Order ID. */
  key?: string;
  /** The sheet, when the workbook has several. */
  sheet?: string;
  /** Other names in the file: { Total: 'Amount' } */
  fileNames?: Record<string, string>;
  inOrder?: boolean;
}

interface Answer { result: 'Pass' | 'Fail' | 'Pending'; rows: number; differences: string[]; unclear: string[] }

const START_MS = 10_000; // for a download to begin
const FINISH_MS = 30_000; // and to end
const LOOK_AGAIN_MS = 2_000; // the page may still be loading at the first look

/** The files the application gives in one scenario. The comparison is the agents' own Python code (src/file_check). */
export class Files {
  private waiting: Download[] = [];
  private last = '';

  constructor(private readonly page: Page, private readonly folder: string) {
    rmSync(folder, { recursive: true, force: true }); // no file of an earlier run
    page.context().on('page', (p) => p.on('download', (d) => this.waiting.push(d))); // a new tab may bring the file
    page.on('download', (d) => this.waiting.push(d));
  }

  /** The step gave one new file. Names may also be types such as ".csv". An older file never counts. */
  async arrived(...names: string[]): Promise<void> {
    this.last = '';
    for (const end = Date.now() + START_MS; !this.waiting.length && Date.now() < end; ) await pause(100);
    const [download, ...more] = this.waiting.splice(0);
    if (!download) throw new Error(`Timeout: no download started in ${START_MS / 1000} s`);
    if (more.length) throw new Error(`${more.length + 1} files were downloaded, expected one`);
    const name = download.suggestedFilename();
    if (names.length && !names.some((n) => same(n, name) || (n.startsWith('.') && name.toLowerCase().endsWith(n.toLowerCase()))))
      throw new Error(`the application gave the file ${name}, expected ${names.join(' or ')}`);
    mkdirSync(this.folder, { recursive: true });
    const to = path.resolve(this.folder, path.basename(name).replace(/[^\w. -]/g, '_'));
    const late = new Promise<never>((_, no) => setTimeout(() => no(new Error(`Timeout: ${name} did not finish in ${FINISH_MS / 1000} s`)), FINISH_MS).unref());
    await Promise.race([download.saveAs(to), late]);
    this.last = to;
  }

  /** The file holds what the table on the page shows, the tables inside frames included. */
  async matchesPage(wanted: Comparison): Promise<void> {
    if (!this.last) throw new Error('there is no downloaded file to compare');
    let answer = await this.compare(wanted);
    if (answer.result === 'Fail') {
      await pause(LOOK_AGAIN_MS);
      answer = await this.compare(wanted);
    }
    const file = path.basename(this.last);
    if (answer.result === 'Fail') throw new Error(`expect(file) differs from the page. ${file}:\n${list(answer.differences)}`);
    if (answer.result !== 'Pass') throw new Error(`not certain, a person must look. ${file}:\n${list(answer.unclear)}`);
  }

  /** The file and its list of differences, for the report of a failed scenario. */
  evidence(): string[] {
    return [this.last, this.differences].filter((f) => f && existsSync(f));
  }

  private get differences(): string {
    return path.resolve(this.folder, 'differences.csv');
  }

  private async compare(wanted: Comparison): Promise<Answer> {
    const read = `(${python(['reader'])})()`;
    const pages = [];
    for (const frame of this.page.frames()) if (await visible(frame)) pages.push(await frame.evaluate(read));
    const { date_order: dateOrder = '' } = JSON.parse(readFileSync(path.resolve(__dirname, '../conventions.json'), 'utf8'));
    rmSync(this.differences, { force: true });
    return JSON.parse(python(['compare'], JSON.stringify({ ...wanted, file: this.last, pages, dateOrder, differencesTo: this.differences })));
  }
}

const pause = (ms: number) => new Promise((done) => setTimeout(done, ms));
const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
const list = (lines: string[]) => lines.slice(0, 5).map((l) => `- ${l}`).join('\n') + (lines.length > 5 ? `\n- and ${lines.length - 5} more` : '');

/** A frame counts when it and every frame around it can be seen. */
async function visible(frame: Frame): Promise<boolean> {
  for (let f: Frame | null = frame; f?.parentFrame(); f = f.parentFrame()) if (!(await (await f.frameElement()).isVisible())) return false;
  return true;
}

/** Agent 4 passes its own Python on. Started by hand, uv finds the one of this project. */
function python(args: string[], input = ''): string {
  const own = process.env.FILE_CHECK_PYTHON;
  const [command, ...first] = own ? [own] : ['uv', 'run', '--project', path.resolve(__dirname, '../..'), 'python'];
  const run = spawnSync(command, [...first, '-m', 'file_check', ...args], { input, encoding: 'utf8', timeout: 60_000, maxBuffer: 50_000_000 });
  if (run.error || run.status !== 0)
    throw new Error(`the file comparison (Python) did not run: ${(run.error?.message ?? run.stderr).trim().slice(-300)}. Is uv installed?`);
  return run.stdout;
}
