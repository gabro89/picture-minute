// The texts are written in English; ui/lang/ has the other languages, see docs/development.md. The server sends them
// as LANGUAGES: {code: {name, texts}}. Without a translation the English text stays.
const codes = ["en", ...Object.keys(LANGUAGES)];
const language = [localStorage.getItem("language"), ...navigator.languages.map((tag) => tag.slice(0, 2))].find((code) => codes.includes(code)) ?? "en";
const TEXTS = LANGUAGES[language]?.texts ?? {};
const patterns = Object.entries(TEXTS).filter(([key]) => key.includes("{")).map(([key, text]) => ({
  text,
  parts: key.match(/\{\*?\}/g),
  fits: new RegExp(`^${key.split(/\{\*?\}/).map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("(.*)")}$`),
}));

function t(text) {
  if (Object.hasOwn(TEXTS, text)) return TEXTS[text];
  for (const { text: translated, parts, fits } of patterns) {
    const found = fits.exec(text)?.slice(1);
    if (found) {
      let i = 0;
      return translated.replace(/\{\*?\}/g, () => (parts[i] === "{*}" ? t(found[i++]) : found[i++]));
    }
  }
  return text;
}

// Translates what is in the page already. File names are marked with translate="no".
function localise(root) {
  if (language === "en") return;
  const clean = (text) => t(text.trim().replace(/\s+/g, " "));
  for (const element of [root, ...root.querySelectorAll("*")]) {
    if (element.closest('[translate="no"]')) continue;
    for (const name of ["title", "aria-label", "alt", "placeholder"]) {
      if (element.getAttribute(name)) element.setAttribute(name, clean(element.getAttribute(name)));
    }
    for (const node of element.childNodes) {
      if (node.nodeType === Node.TEXT_NODE && node.data.trim()) node.data = node.data.replace(/\S[^]*\S|\S/, () => clean(node.data));
    }
  }
}
document.documentElement.lang = language;
localise(document.body);
