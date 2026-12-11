/* 원고 머리말 읽기. YAML 을 닮은 좁은 문법만 받는다.

   ★ scripts/qa/journal_lint.py 의 머리말 읽기와 규칙이 같아야 한다.
     점검(파이썬)이 통과시킨 원고를 사이트(여기)가 다르게 읽으면 점검이 뜻이 없다.
     둘이 같은지는 scripts/tests/frontmatter_cases.json 을 양쪽 시험이 함께 읽어 확인한다.
     한쪽을 고치면 다른 쪽과 그 시험 파일도 같이 고친다.

   받는 꼴
     칸 이름: 값                 따옴표 없이 / "큰따옴표" / '작은따옴표' / true / false
     칸 이름: [하나, 둘]          한 줄 목록
     칸 이름:                    여러 줄 목록. 항목은 글이거나 '칸 이름: 값' 묶음
       - 항목
       - name: 이름
         url: https://...
   받지 않는 것: 여러 줄 글(| >), 닻(& *), 꼬리표(!), 한 줄 묶음({ }), 탭 들여쓰기 */

export class FrontmatterError extends Error {
  /**
   * @param {number} line
   * @param {string} message
   */
  constructor(line, message) {
    super(`${line}째 줄: ${message}`);
    this.name = 'FrontmatterError';
    this.line = line;
    this.reason = message;
  }
}

const KEY_RE = /^([A-Za-z_][A-Za-z0-9_]*):(?:[ \t]+([\s\S]*))?$/;
const PLAIN_BAD_START = '[]{}&*!|>%@`,?';

/** 파이썬 str.strip() 과 같은 범위의 공백만 다듬는다(양쪽 구현을 맞추려고 좁게 잡았다). */
function trim(s) {
  return s.replace(/^[ \t]+|[ \t]+$/g, '');
}
function rtrim(s) {
  return s.replace(/[ \t]+$/g, '');
}
function leadOf(s) {
  const m = /^[ \t]*/.exec(s);
  return m ? m[0] : '';
}

/**
 * @param {string} text
 * @returns {{ fm: Array<[number, string]>, bodyLines: string[], bodyLine: number }}
 */
export function splitFrontMatter(text) {
  let t = text;
  if (t.charCodeAt(0) === 0xfeff) t = t.slice(1);
  t = t.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const lines = t.split('\n');
  if (!lines.length || rtrim(lines[0]) !== '---') {
    throw new FrontmatterError(1, '첫 줄은 --- 여야 합니다(머리말의 시작).');
  }
  let end = -1;
  for (let i = 1; i < lines.length; i += 1) {
    if (rtrim(lines[i]) === '---') {
      end = i;
      break;
    }
  }
  if (end < 0) throw new FrontmatterError(1, '머리말을 닫는 --- 줄이 없습니다.');
  /** @type {Array<[number, string]>} */
  const fm = [];
  for (let i = 1; i < end; i += 1) fm.push([i + 1, lines[i]]);
  return { fm, bodyLines: lines.slice(end + 1), bodyLine: end + 2 };
}

/** 따옴표로 시작하는 값. [값, 닫는 따옴표 뒤에 남은 글] */
function parseQuoted(s, line) {
  const quote = s[0];
  let out = '';
  let i = 1;
  const n = s.length;
  while (i < n) {
    const c = s[i];
    if (quote === '"') {
      if (c === '\\') {
        if (i + 1 < n && (s[i + 1] === '"' || s[i + 1] === '\\')) {
          out += s[i + 1];
          i += 2;
          continue;
        }
        throw new FrontmatterError(line, '큰따옴표 안의 역빗금은 \\" 와 \\\\ 두 가지만 씁니다.');
      }
      if (c === '"') return [out, s.slice(i + 1)];
    } else if (c === "'") {
      if (i + 1 < n && s[i + 1] === "'") {
        out += "'";
        i += 2;
        continue;
      }
      return [out, s.slice(i + 1)];
    }
    out += c;
    i += 1;
  }
  throw new FrontmatterError(line, '따옴표가 닫히지 않았습니다.');
}

function checkPlain(s, line) {
  if (PLAIN_BAD_START.includes(s[0]) || s === '-' || s.startsWith('- ')) {
    throw new FrontmatterError(line, `'${s[0]}' 로 시작하는 값은 따옴표로 감싸 주세요.`);
  }
  if (s.includes(' #')) {
    throw new FrontmatterError(line, "값 안의 ' #' 는 주석으로 읽힐 수 있습니다. 값을 따옴표로 감싸 주세요.");
  }
  if (s.includes(': ') || s.endsWith(':')) {
    throw new FrontmatterError(line, "값 안에 ': ' 이 있습니다. 값을 따옴표로 감싸 주세요.");
  }
  return s;
}

function parseInlineList(s, line) {
  /** @type {string[]} */
  const items = [];
  let i = 1;
  const n = s.length;
  let expectItem = true;
  let closed = false;
  while (i < n) {
    const c = s[i];
    if (c === ' ' || c === '\t') {
      i += 1;
      continue;
    }
    if (c === ']') {
      if (expectItem && items.length) throw new FrontmatterError(line, '목록의 마지막 쉼표 뒤가 비어 있습니다.');
      closed = true;
      i += 1;
      break;
    }
    if (!expectItem) {
      if (c === ',') {
        expectItem = true;
        i += 1;
        continue;
      }
      throw new FrontmatterError(line, '목록의 항목 사이에는 쉼표를 둡니다.');
    }
    if (c === ',') throw new FrontmatterError(line, '목록에 빈 항목이 있습니다.');
    if (c === '"' || c === "'") {
      const [value, rest] = parseQuoted(s.slice(i), line);
      i = n - rest.length;
      items.push(value);
    } else {
      let j = i;
      while (j < n && s[j] !== ',' && s[j] !== ']') j += 1;
      const raw = trim(s.slice(i, j));
      if (raw === '') throw new FrontmatterError(line, '목록에 빈 항목이 있습니다.');
      items.push(checkPlain(raw, line));
      i = j;
    }
    expectItem = false;
  }
  if (!closed) throw new FrontmatterError(line, '목록을 닫는 ] 가 없습니다.');
  const rest = trim(s.slice(i));
  if (rest && !rest.startsWith('#')) throw new FrontmatterError(line, '] 뒤에 글이 더 있습니다.');
  return items;
}

function parseValue(rest, line, allowList) {
  const s = trim(rest || '');
  if (s === '' || s.startsWith('#')) return '';
  if (s[0] === '"' || s[0] === "'") {
    const [value, tailRaw] = parseQuoted(s, line);
    const tail = trim(tailRaw);
    if (tail && !tail.startsWith('#')) throw new FrontmatterError(line, '닫는 따옴표 뒤에 글이 더 있습니다.');
    return value;
  }
  if (s[0] === '[') {
    if (!allowList) throw new FrontmatterError(line, '여기에는 [ ] 목록을 쓸 수 없습니다.');
    return parseInlineList(s, line);
  }
  if (s === 'true') return true;
  if (s === 'false') return false;
  return checkPlain(s, line);
}

/**
 * @param {Array<[number, string]>} fmLines
 * @returns {Record<string, any>}
 */
export function parseFrontMatterLines(fmLines) {
  /** @type {Record<string, any>} */
  const meta = {};
  const has = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
  const n = fmLines.length;
  let i = 0;
  while (i < n) {
    const [lineNo, raw] = fmLines[i];
    const stripped = trim(raw);
    if (stripped === '' || stripped.startsWith('#')) {
      i += 1;
      continue;
    }
    if (leadOf(raw).includes('\t')) {
      throw new FrontmatterError(lineNo, '들여쓰기에 탭을 쓰지 않습니다. 빈칸으로 맞춰 주세요.');
    }
    if (raw[0] === ' ') throw new FrontmatterError(lineNo, '칸 이름은 줄의 맨 앞에서 시작합니다.');
    const m = KEY_RE.exec(rtrim(raw));
    if (!m) throw new FrontmatterError(lineNo, "'칸 이름: 값' 꼴이 아닙니다.");
    const key = m[1];
    const rest = m[2];
    if (has(meta, key)) throw new FrontmatterError(lineNo, `'${key}' 칸이 두 번 나옵니다.`);
    const value = parseValue(rest, lineNo, true);
    const restText = trim(rest || '');
    if (!(restText === '' || restText.startsWith('#'))) {
      meta[key] = value;
      i += 1;
      continue;
    }

    // 값 자리가 비었다(주석만 있어도 빈 것으로 본다). 아래에 '- 항목' 목록이 이어지는지 본다.
    /** @type {any[]} */
    const items = [];
    let dashIndent = -1;
    /** @type {Record<string, any> | null} */
    let current = null;
    let j = i + 1;
    while (j < n) {
      const [subNo, subRaw] = fmLines[j];
      const body = trim(subRaw);
      if (body === '' || body.startsWith('#')) {
        j += 1;
        continue;
      }
      const lead = leadOf(subRaw);
      if (lead.includes('\t')) {
        throw new FrontmatterError(subNo, '들여쓰기에 탭을 쓰지 않습니다. 빈칸으로 맞춰 주세요.');
      }
      const indent = lead.length;
      if (body === '-' || body.startsWith('- ')) {
        if (dashIndent < 0) dashIndent = indent;
        else if (indent !== dashIndent) throw new FrontmatterError(subNo, '목록 항목의 들여쓰기가 서로 다릅니다.');
        const content = trim(body.slice(1));
        if (content === '') throw new FrontmatterError(subNo, "'-' 뒤가 비어 있습니다.");
        const km = KEY_RE.exec(content);
        if (km) {
          current = { [km[1]]: parseValue(km[2], subNo, false) };
          items.push(current);
        } else {
          current = null;
          items.push(parseValue(content, subNo, false));
        }
        j += 1;
        continue;
      }
      if (indent === 0) break; // 다음 칸
      if (current === null || dashIndent < 0 || indent <= dashIndent) {
        throw new FrontmatterError(subNo, "들여쓴 줄을 읽지 못했습니다. '- 항목' 이나 '칸 이름: 값' 꼴로 적어 주세요.");
      }
      const km = KEY_RE.exec(body);
      if (!km) throw new FrontmatterError(subNo, "'칸 이름: 값' 꼴이 아닙니다.");
      if (has(current, km[1])) throw new FrontmatterError(subNo, `'${km[1]}' 칸이 한 항목 안에 두 번 나옵니다.`);
      current[km[1]] = parseValue(km[2], subNo, false);
      j += 1;
    }
    if (items.length) {
      const kinds = new Set(items.map((x) => typeof x === 'object' && x !== null));
      if (kinds.size > 1) throw new FrontmatterError(lineNo, `'${key}' 목록에 글과 묶음이 섞여 있습니다.`);
      meta[key] = items;
    } else {
      meta[key] = '';
    }
    i = j;
  }
  return meta;
}

/**
 * 원고 한 편을 머리말과 본문으로 나눠 읽는다.
 * @param {string} text
 * @returns {{ meta: Record<string, any>, body: string, bodyLine: number }}
 */
export function parseDocument(text) {
  const { fm, bodyLines, bodyLine } = splitFrontMatter(text);
  return { meta: parseFrontMatterLines(fm), body: bodyLines.join('\n'), bodyLine };
}
