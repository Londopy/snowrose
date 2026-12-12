const PREFIX = "snowrose:";

/** What this browser kept under a name, or the fallback when it kept nothing or keeps nothing. */
export function kept(name, fallback) {
  try {
    const value = localStorage.getItem(PREFIX + name);
    return value == null ? fallback : JSON.parse(value);
  } catch (err) {
    // storage can be switched off, and what is in it can be anything
    if (err instanceof DOMException || err instanceof SyntaxError) return fallback;
    throw err;
  }
}

export function keep(name, value) {
  try {
    localStorage.setItem(PREFIX + name, JSON.stringify(value));
  } catch (err) {
    if (!(err instanceof DOMException)) throw err;
  }
}
