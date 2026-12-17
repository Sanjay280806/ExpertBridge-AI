/**
 * The words of a question worth marking in a source passage: exact terms such as error codes,
 * commands and file names (found the same way as in backend/app/services/rag/keywords.py), and
 * longer ordinary words.
 */

const TERM =
  /`([^`\n]{2,80})`|(?<![\w-])(--?[A-Za-z][\w-]{1,40})|([A-Za-z0-9]+(?:[_./~:-][A-Za-z0-9]+)+)|([A-Za-z0-9]+)/g;

// Common words that would mark half of every passage.
const COMMON = new Set(
  (
    "about after again also because been before being cannot could does doing done each from " +
    "have having into just like make more most much must need only other over should some such " +
    "than that their them then there these they this those through under until very want what " +
    "when where which while will with would your yours please help thanks know tell show give"
  ).split(" "),
);

const hasDigit = (text: string) => /\d/.test(text);
const hasUpper = (text: string) => /[A-Z]/.test(text);

/** Exact terms first, then ordinary words of four letters or more. Lower-case duplicates dropped. */
export function termsOf(question: string): string[] {
  const found: string[] = [];
  for (const match of question.matchAll(TERM)) {
    // 1: text in backticks, 2: a command option, 3: joined words, 4: a single word.
    const [, quoted, option, joined, word] = match;
    const term = quoted ?? option ?? joined ?? word ?? "";
    if (joined) {
      const special =
        hasDigit(term) ||
        hasUpper(term) ||
        term.includes("_") ||
        (term.includes(".") && term.length >= 6);
      if (!special) {
        // "follow-up": its parts can still be ordinary words.
        for (const part of term.split(/[_./~:-]/)) addWord(found, part);
        continue;
      }
    } else if (word) {
      if (!(
        (hasDigit(term) && term.length >= 3) ||
        (term === term.toUpperCase() && term.length >= 4)
      )) {
        addWord(found, term);
        continue;
      }
    }
    add(found, term);
  }
  return found.slice(0, 20);
}

function addWord(found: string[], word: string) {
  if (word.length >= 4 && !COMMON.has(word.toLowerCase()) && !hasDigit(word)) add(found, word);
}

function add(found: string[], term: string) {
  if (/[A-Za-z0-9]/.test(term) && !found.some((t) => t.toLowerCase() === term.toLowerCase())) {
    found.push(term);
  }
}

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Splits text into parts, each marked when it is one of the terms. Whole words only. */
export function markTerms(text: string, terms: string[]): { text: string; marked: boolean }[] {
  if (terms.length === 0) return [{ text, marked: false }];
  // Longer terms first, so that "CI-E221" wins over "E221".
  const sorted = [...terms].sort((a, b) => b.length - a.length).map(escape);
  const pattern = new RegExp(`(?<![\\w])(${sorted.join("|")})(?![\\w])`, "gi");
  const parts: { text: string; marked: boolean }[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > last) parts.push({ text: text.slice(last, start), marked: false });
    parts.push({ text: match[0], marked: true });
    last = start + match[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), marked: false });
  return parts;
}
